"""Locate native CFG errors and warnings in selected ECUC files without invoking CFG."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path, PureWindowsPath
import re
from typing import Any

from automotive_workbench.cfg_validation import read_cfg_report
from automotive_workbench.davinci_project import project_identity
from automotive_workbench.ecuc_project import MAX_FILE, read_project, sha

VERSION = "cfg-finding-locations-0.1"


def _logged_path(path: Path) -> str:
    value = str(path.resolve())
    # CFG logs Windows paths even when the evidence is inspected from WSL.
    mount = re.fullmatch(r"/mnt/([A-Za-z])/(.+)", value)
    if mount:
        return str(PureWindowsPath(mount[1].upper() + ":/" + mount[2]))
    return value


def _check_log(
    project: Path, report: Path, log: Path, identity: dict[str, Any]
) -> tuple[str, str]:
    with log.open("rb") as stream:
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError("CFG log exceeds 64 MiB")
    lines = data.decode("utf-8-sig").splitlines()

    def field(label: str) -> str:
        pattern = re.compile(r"\bINFO\s+-\s+" + re.escape(label) + r"(.+)$")
        values = [match[1].strip() for line in lines if (match := pattern.search(line))]
        if len(values) != 1 or not values[0]:
            raise ValueError(f"Expected one CFG log field {label}")
        return values[0]

    if (
        field("DaVinci Configurator Console Application ")
        != identity["project_assistant"]
    ):
        raise ValueError("CFG version differs from DPA")
    if field("Package license: ") not in identity["sip_ids"]:
        raise ValueError("CFG package differs from DPA")
    logged = field("Commandline arguments: ")
    for operation in ("validate", "generate"):
        command = (
            f"--project {_logged_path(project)} --{operation} "
            f"--reportFile {_logged_path(report)} --logfile {_logged_path(log)}"
        )
        if logged == command:
            return sha(data), operation
    raise ValueError("CFG command differs from supplied paths or supported operations")


def _index(
    inspection: dict[str, Any], containers: list[dict[str, Any]]
) -> dict[tuple[str, str, str], list[Any]]:
    index: dict[tuple[str, str, str], list[Any]] = defaultdict(list)
    for module in inspection["modules"]:
        index[("moduleConfiguration", module["path"], module["definition"])].append(
            module["source"]
        )
    for container in containers:
        path = container["path"]
        index[("container", path, container["definition"])].append(container["source"])
        # CFG also labels an empty ECUC-REFERENCE-VALUE as "parameter".
        for param in (*container["parameters"], *container["references"]):
            definition = param["definition"]
            name = definition.rsplit("/", 1)[-1]
            # Only singleton parameters at index zero have an unambiguous binding.
            index[("parameter", f"{path}[0:{name}]", definition)].append(
                param["source"]
            )
    return index


def _mcal_snapshot(containers: list[dict[str, Any]]) -> dict[str, Any]:
    """Expose selected declarations without inferring the active EB resource or board."""
    resources = []
    clocks = []
    for container in containers:
        definition = container["definition"]
        if definition.endswith("/Resource/ResourceGeneral"):
            for param in container["parameters"]:
                if param["definition"] == definition + "/ResourceSubderivative":
                    resources.append(
                        {
                            "value": param["value"],
                            "conditional": container["conditional"]
                            or param["conditional"],
                            "source": param["source"],
                        }
                    )
        elif definition.endswith(
            "/Mcu/McuModuleConfiguration/McuClockSettingConfig/McuPeripheralClockConfig"
        ):
            names = [
                p
                for p in container["parameters"]
                if p["definition"] == definition + "/McuPerName"
            ]
            clocks.append(
                {
                    "setting": container["parent"],
                    "names": [p["value"] for p in names],
                    "conditional": container["conditional"]
                    or any(p["conditional"] for p in names),
                    "source": container["source"],
                }
            )
    return {"resources": resources, "peripheral_clocks": clocks}


def _build(project: Path, report: Path, log: Path) -> dict[str, Any]:
    inspection, sources, containers = read_project(project)
    dpa = sources[inspection["project"]]
    identity = project_identity(dpa)
    log_sha, operation = _check_log(project, report, log, identity)
    summary, root = read_cfg_report(report)
    index = _index(inspection, containers)
    findings: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for group in root.findall("ValidationResults/ValidationResultId"):
        for row in group.findall("ValidationResult"):
            severity = row.get("severity")
            if severity not in {"Error", "FatalError", "Warning"}:
                continue
            objects = []
            for ce in row.findall("ErroneousCEs/CE"):
                kind, path, definition = (
                    ce.findtext(k, "").strip() for k in ("Type", "Object", "Definition")
                )
                matches = (
                    index.get((kind, path, definition), [])
                    if path and definition
                    else []
                )
                objects.append(
                    {
                        "type": kind,
                        "object": path,
                        "definition": definition,
                        "source": matches[0] if len(matches) == 1 else None,
                    }
                )
            count = sum(obj["source"] is not None for obj in objects)
            location = (
                "unresolved"
                if not count
                else "located"
                if count == len(objects)
                else "partial"
            )
            target = warnings if severity == "Warning" else findings
            target.append(
                {
                    "origin": group.get("origin"),
                    "id": group.get("id"),
                    "severity": severity,
                    "description": row.findtext("Description", ""),
                    "objects": objects,
                    "location": location,
                }
            )
    return {
        "contract_version": VERSION,
        "operation": operation,
        "status": summary["status"],
        "project_identity": identity,
        "mcal": _mcal_snapshot(containers),
        "ecuc_sources": inspection["sources"],
        "inputs": {
            "project": {"path": str(project.resolve()), "sha256": sha(dpa)},
            "log": {"path": str(log.resolve()), "sha256": log_sha},
            "report": summary["source"],
        },
        "validation_counts": summary["validation_counts"],
        "generation": summary["generation"],
        "locations": dict(Counter(item["location"] for item in findings)),
        "findings": findings,
        "warning_locations": dict(Counter(item["location"] for item in warnings)),
        "warnings": warnings,
        "scope": "Error and warning locations and selected MCAL declarations in the supplied snapshot. Log paths and declarations cannot prove historical file contents, loaded resources or ECU behavior.",
    }


def locate_findings(
    project: Path, report: Path, log: Path, output: Path
) -> dict[str, Any]:
    if (
        output.resolve().is_relative_to(project.resolve().parent)
        or output.resolve() in (log.resolve(), report.resolve())
        or output.is_symlink()
        or (output.exists() and output.stat().st_nlink > 1)
    ):
        raise ValueError("Write findings outside the project and away from input files")
    result = _build(project, report, log)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return result


def verify_findings(path: Path) -> dict[str, Any]:
    saved = json.loads(path.read_bytes())
    try:
        inputs = saved["inputs"]
        project, report, log = (
            Path(inputs[key]["path"]) for key in ("project", "report", "log")
        )
    except (TypeError, KeyError) as exc:
        raise ValueError("Invalid CFG findings inputs") from exc
    expected = _build(project, report, log)
    if json.dumps(saved, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("CFG findings report differs from replayed sources")
    return {
        "status": "passed",
        "cfg_status": expected["status"],
        "locations": expected["locations"],
        "warning_locations": expected["warning_locations"],
    }

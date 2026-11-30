"""Run the frozen AI platform cohort through a local chat or Agent web server."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from automotive_workbench.mcp_evidence_client import validate_endpoint
from automotive_workbench.project_workflow import _pointer

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COHORT = ROOT / "docs/research/ai-platform-agent-cohort-20261112.json"


def _preflight_sources(cohort: dict, output_root: Path) -> dict[str, Path]:
    graph_hash = cohort.get("graph_sha256")
    chunk_ids = set()
    if graph_hash is not None:
        if not re.fullmatch(r"[0-9a-f]{64}", graph_hash):
            raise ValueError("Invalid frozen graph SHA-256")
        graph_raw = (output_root / "knowledge-chat" / "snapshots" / graph_hash / "graph.json").read_bytes()
        if hashlib.sha256(graph_raw).hexdigest() != graph_hash:
            raise ValueError("Frozen graph hash differs from the local snapshot")
        chunk_ids = {item["id"] for item in json.loads(graph_raw)["chunks"]}
    reports: dict[str, Path] = {}
    for case in cohort["cases"]:
        case_id = case["id"]
        tools = case.get("required_tools", [])
        target = case.get("target_chunk_id")
        if target is not None and target not in chunk_ids:
            raise ValueError(f"Frozen target chunk does not exist: {case_id}: {target}")
        if "graph_search" in tools and graph_hash is None:
            raise ValueError(f"Frozen graph is required: {case_id}")
        pointers = case.get("target_report_pointers", [])
        if not case.get("report"):
            if pointers or "project_evidence" in tools:
                raise ValueError(f"Frozen project report is required: {case_id}")
            continue
        report = (output_root / case["report"]).resolve()
        if not report.is_relative_to(output_root):
            raise ValueError(f"Frozen project report is outside the evidence root: {case_id}")
        raw = report.read_bytes()
        expected_sha = case.get("report_sha256", cohort.get("project_report_sha256"))
        if hashlib.sha256(raw).hexdigest() != expected_sha:
            raise ValueError(f"Frozen project report differs: {case_id}")
        document = json.loads(raw)
        for pointer in pointers:
            if not isinstance(pointer, str) or not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
                raise ValueError(f"Invalid frozen report pointer: {case_id}: {pointer}")
            try:
                _pointer(document, pointer)
            except (IndexError, KeyError) as exc:
                raise ValueError(f"Frozen report pointer does not exist: {case_id}: {pointer}") from exc
        reports[case_id] = report
    return reports


def _get(url: str) -> bytes:
    with urlopen(url, timeout=10) as response:
        return response.read(2_000_000)


def _post(url: str, token: str, value: dict) -> dict:
    request = Request(url, data=json.dumps(value, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json",
                               "X-Workbench-Token": token})
    with urlopen(request, timeout=180) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError("Server returned a non-object result")
    return result


def _stream_chat(url: str, token: str, value: dict) -> tuple[dict, float | None]:
    request = Request(url, data=json.dumps(value, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json",
                               "X-Workbench-Token": token})
    first_byte_ms = None
    result = None
    started = time.perf_counter()
    with urlopen(request, timeout=180) as response:
        for line in response:
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("type") == "delta" and first_byte_ms is None:
                first_byte_ms = round((time.perf_counter() - started) * 1000, 1)
            if event.get("type") == "done":
                result = event
    if result is None:
        raise ValueError("Chat stream ended without completion")
    return result, first_byte_ms


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-url")
    parser.add_argument("--mode", choices=("agent", "chat", "stream-chat"))
    parser.add_argument("--cohort", type=Path, default=DEFAULT_COHORT)
    parser.add_argument("--case")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--preflight-only", action="store_true",
                        help="Check frozen sources offline without contacting a server")
    args = parser.parse_args()
    if not args.preflight_only and not (args.server_url and args.mode and args.output):
        parser.error("--server-url, --mode and --output are required to run a cohort")
    cohort_raw = args.cohort.read_bytes()
    cohort = json.loads(cohort_raw)
    case_ids = {item["id"] for item in cohort["cases"]}
    if args.case and args.case not in case_ids:
        parser.error(f"Unknown case {args.case!r}; available: {', '.join(sorted(case_ids))}")
    reports = _preflight_sources(cohort, (ROOT / "output").resolve())
    cohort_sha = hashlib.sha256(cohort_raw).hexdigest()
    if args.preflight_only:
        print(json.dumps({"status": "passed", "cohort_sha256": cohort_sha,
                          "cases": len(case_ids), "project_reports": len(reports)}))
        return
    # Reuse the local URL boundary; the MCP path is only a sentinel for its origin.
    origin = args.server_url.rstrip("/")
    validate_endpoint(origin + "/mcp")
    html = _get(origin + "/").decode("utf-8")
    token_match = re.search(r"const token = '([^']+)';", html)
    if token_match is None:
        raise ValueError("Local chat token is missing")
    token = token_match.group(1)
    state = json.loads(_get(origin + "/api/state"))
    graph_hash = cohort.get("graph_sha256")
    if graph_hash is not None and (state.get("active") or {}).get("graph_sha256") != graph_hash:
        raise ValueError("Active graph differs from frozen cohort")
    results = []
    for case in cohort["cases"]:
        if args.case and case["id"] != args.case:
            continue
        report = reports.get(case["id"])
        session = _post(origin + "/api/session", token, {})["session_id"]
        started = time.perf_counter()
        payload = ({"session_id": session, "goal": case["goal"],
                    "report": str(report) if report else ""} if args.mode == "agent"
                   else {"session_id": session, "question": case["goal"], "mode": "general"})
        if args.mode == "stream-chat":
            payload["request_id"] = str(uuid.uuid4())
            result, first_byte_ms = _stream_chat(origin + "/api/chat/stream", token, payload)
        else:
            result = _post(origin + ("/api/agent/run" if args.mode == "agent" else "/api/chat"),
                           token, payload)
            first_byte_ms = None
        results.append({"case_id": case["id"], "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                        "first_byte_ms": first_byte_ms, "result": result})
    record = {"format": "ai-platform-agent-cohort-run-0.1", "mode": args.mode,
              "server_url": origin, "provider": state.get("provider"), "model": state.get("model"),
              "cohort_sha256": cohort_sha,
              "ran_at": datetime.now(timezone.utc).isoformat(), "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "mode": args.mode,
                      "provider": record["provider"], "cases": [
                          {"id": item["case_id"], "status": item["result"].get("status"),
                           "elapsed_ms": item["elapsed_ms"],
                           "first_byte_ms": item["first_byte_ms"]} for item in results]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""DPA declarations shared by static traces and native validation evidence."""

from typing import Any

from automotive_workbench.ecuc_project import xml


def project_identity(data: bytes) -> dict[str, Any]:
    dpa = xml(data, dpa=True)
    return {
        "project_assistant": dpa.get("Version", "").strip(),
        "derivative": dpa.findtext("Environment/Derivative", "").strip(),
        "compiler": dpa.findtext("Environment/Compiler", "").strip(),
        "target_type": dpa.findtext("Environment/TargetType", "").strip(),
        "sip_ids": sorted(
            (node.text or "").strip()
            for node in dpa.findall("Environment/SipIds/SipId")
        ),
    }

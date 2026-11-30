"""Frozen Agent questions must bind to real sources before model contact."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import run_ai_platform_agent_cohort
from scripts.run_ai_platform_agent_cohort import _preflight_sources


class FrozenCohortSourceTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / "output"
        self.root.mkdir()
        self.graph_hash = self.write("graph.json", b'{"chunks":[{"id":"chunk.valid"}]}')
        snapshot = self.root / "knowledge-chat" / "snapshots" / self.graph_hash
        snapshot.mkdir(parents=True)
        (self.root / "graph.json").rename(snapshot / "graph.json")
        self.passed = self.write("passed.json", b'{"items":[{"status":"passed"}]}')
        self.failed = self.write("failed.json", b'{"items":[{"status":"failed"}]}')

    def write(self, name: str, content: bytes) -> str:
        (self.root / name).write_bytes(content)
        return hashlib.sha256(content).hexdigest()

    def test_project_only_cases_bind_individual_reports_and_pointers(self) -> None:
        cohort = {"cases": [
            {"id": "good", "report": "passed.json", "report_sha256": self.passed,
             "target_report_pointers": ["/items/0/status"]},
            {"id": "bad", "report": "failed.json", "report_sha256": self.failed,
             "target_report_pointers": ["/items/0/status"]},
        ]}
        self.assertEqual(_preflight_sources(cohort, self.root),
                         {"good": self.root / "passed.json", "bad": self.root / "failed.json"})
        cohort["cases"][1]["report"] = "passed.json"
        with self.assertRaisesRegex(ValueError, "report differs: bad"):
            _preflight_sources(cohort, self.root)

    def test_rejects_a_missing_pointer_even_with_matching_report_hash(self) -> None:
        cohort = {"cases": [
            {"id": "bad", "report": "passed.json", "report_sha256": self.passed,
             "target_report_pointers": ["/items/1/status"]},
        ]}
        with self.assertRaisesRegex(ValueError, "pointer does not exist: bad"):
            _preflight_sources(cohort, self.root)

    def test_unknown_target_chunk_stops_before_server_contact(self) -> None:
        cohort_path = self.root / "cohort.json"
        cohort_path.write_text(json.dumps({
            "graph_sha256": self.graph_hash,
            "cases": [{"id": "bad", "goal": "a new question", "report": None,
                       "target_chunk_id": "chunk.absent"}],
        }), encoding="utf-8")
        argv = ["runner", "--server-url", "http://127.0.0.1:8767", "--mode", "agent",
                "--cohort", str(cohort_path), "--output", str(self.root / "result.json")]
        with (patch.object(sys, "argv", argv),
              patch.object(run_ai_platform_agent_cohort, "ROOT", self.root.parent),
              patch.object(run_ai_platform_agent_cohort, "_get",
                           side_effect=AssertionError("server contact before source validation"))):
            with self.assertRaisesRegex(ValueError, "target chunk"):
                run_ai_platform_agent_cohort.main()

    def test_existing_graph_and_single_report_manifest_stays_compatible(self) -> None:
        case = {"id": "combined", "report": "passed.json", "target_chunk_id": "chunk.valid"}
        cohort = {"graph_sha256": self.graph_hash, "project_report_sha256": self.passed, "cases": [case]}
        self.assertEqual(_preflight_sources(cohort, self.root), {"combined": self.root / "passed.json"})
        case["target_chunk_id"] = "chunk.absent"
        with self.assertRaisesRegex(ValueError, "target chunk does not exist: combined"):
            _preflight_sources(cohort, self.root)

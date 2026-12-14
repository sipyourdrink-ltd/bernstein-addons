"""Read-only advice, strict declarations and scoped workflow lookup."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bernstein_org_kit import OrgKitError, next_stage

_SHA = "A1" * 32


class NextStageTests(unittest.TestCase):
    def setUp(self) -> None:
        parser = argparse.ArgumentParser()
        next_stage.register(parser.add_subparsers(dest="cmd", required=True))
        self.parser = parser

    def invoke(self, *args: str) -> str:
        parsed = self.parser.parse_args(["next", *args])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(parsed.handler(parsed), 0)
        return output.getvalue()

    def test_initial_stage_and_manual_digest(self) -> None:
        result = json.loads(self.invoke("code-review-merge", "--json"))
        self.assertFalse(result["receipts_verified"])
        self.assertFalse(result["approvals_verified"])
        self.assertEqual(result["stage_count"], 5)
        self.assertEqual(result["ready_count"], 1)
        self.assertEqual(result["ready"][0]["id"], "draft-change")
        self.assertEqual(result["ready"][0]["role"], "tech-automations")
        self.assertIn("production-change", result["ready"][0]["approval_gates"])
        self.assertEqual(result["waiting_on"]["run-tests"], ["draft-change"])
        self.assertIsNone(result["brief"])

        result = json.loads(
            self.invoke(
                "code-review-merge",
                "--accepted",
                f"draft-change={_SHA}",
                "--json",
            )
        )
        self.assertEqual(result["declared"], {"draft-change": _SHA.lower()})
        self.assertEqual(result["ready_count"], 3)
        self.assertEqual(
            [row["id"] for row in result["ready"]],
            ["review-correctness", "review-security", "run-tests"],
        )
        self.assertEqual(
            result["waiting_on"]["merge"],
            [
                "review-correctness",
                "review-security",
                "run-tests",
            ],
        )

    def test_declarations_can_be_out_of_order(self) -> None:
        result = json.loads(
            self.invoke(
                "document-review",
                "--accepted",
                "review-packet=" + "0" * 64,
                "--accepted",
                f"collect-input={_SHA}",
                "--json",
            )
        )
        self.assertEqual(result["ready_count"], 0)
        self.assertEqual(result["ready"], [])
        self.assertEqual(result["waiting_on"], {})
        self.assertFalse(result["receipts_verified"])

    def test_reject_malformed_or_unknown_declarations(self) -> None:
        for raw in (
            "",
            "collect-input",
            "=" + _SHA,
            "collect-input=",
            "collect-input=" + _SHA[:63],
            "collect-input=" + "g" * 64,
            "collect-input=" + _SHA + "\n",
            "collect-input==" + _SHA,
            "collect-input=" + _SHA + "0",
            "unknown=" + _SHA,
        ):
            with self.subTest(raw=raw), self.assertRaises(OrgKitError):
                self.invoke("document-review", "--accepted", raw)

    def test_reject_duplicates_and_incomplete_ancestors(self) -> None:
        with self.assertRaisesRegex(OrgKitError, "duplicate"):
            self.invoke(
                "document-review",
                "--accepted",
                "collect-input=" + _SHA,
                "--accepted",
                "collect-input=" + "1" * 64,
            )
        with self.assertRaisesRegex(OrgKitError, "run-tests"):
            self.invoke(
                "code-review-merge",
                "--accepted",
                "draft-change=" + _SHA,
                "--accepted",
                "merge=" + _SHA,
            )
        with self.assertRaisesRegex(OrgKitError, "draft-change"):
            self.invoke(
                "code-review-merge",
                "--accepted",
                "review-security=" + _SHA,
                "--accepted",
                "run-tests=" + _SHA,
                "--accepted",
                "merge=" + _SHA,
                "--accepted",
                "review-correctness=" + _SHA,
            )

    def test_workspace_brief_limit_and_no_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "workflows"
            folder.mkdir()
            brief = {
                "inputs": "Synthetic inputs.",
                "deliverable": "Draft for a reader.",
                "blocked_if": "the period is missing.",
            }
            ids = ["d", "c", "b", "a"]
            nodes = {
                key: {
                    "role": "rnd",
                    "depends_on": [],
                    "timeout_seconds": 30,
                    "instruction": f"Inspect part {key}.",
                }
                for key in ids
            }
            nodes["check"] = {
                "role": "tech-automations",
                "depends_on": ids,
                "timeout_seconds": 30,
                "instruction": "Check all parts.",
            }
            wf = {
                "name": "four",
                "brief": brief,
                "completion_nodes": ["check"],
                "nodes": nodes,
            }
            path = folder / "four.json"
            path.write_text(json.dumps(wf), encoding="utf-8")
            before = path.read_bytes()
            with patch(
                "subprocess.Popen", side_effect=AssertionError("unexpected subprocess")
            ):
                text = self.invoke("four", "--workspace", tmp)
                data = json.loads(self.invoke(str(path), "--json", "--limit", "4"))
                with contextlib.chdir(root):
                    (root / "org").mkdir()
                    (root / "org" / "ORG.md").touch()
                    self.assertEqual(self.invoke("four"), text)
            self.assertEqual(data["brief"], brief)
            self.assertEqual(data["ready_count"], 4)
            self.assertEqual([s["id"] for s in data["ready"]], ["a", "b", "c", "d"])
            self.assertIn("Showing 3 of 4", text)
            self.assertIn("Inspect part c.", text)
            self.assertNotIn("Inspect part d.", text)
            self.assertIn("Block if the period is missing.", text)
            self.assertIn("unverified", text)
            self.assertNotIn("--approve-gate", text)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(folder.iterdir()), [path])

    def test_reject_invalid_limit_and_unknown_workspace(self) -> None:
        with self.assertRaisesRegex(OrgKitError, "positive"):
            self.invoke("document-review", "--limit", "0")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(OrgKitError, "workspace"):
                self.invoke(
                    "document-review", "--workspace", str(Path(tmp) / "missing")
                )

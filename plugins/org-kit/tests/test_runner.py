"""Tests for Bernstein adapter discovery, prompt building, gate enforcement, and mock execution."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bernstein_org_kit import OrgKitError
from bernstein_org_kit.compiler import CompileError, compile_workflow, compile_workflow_data
from bernstein_org_kit.kit import init_workspace, show_workflow
from bernstein_org_kit.runner import (
    GateBlockedError,
    build_stage_prompt,
    list_adapters,
    run_stage,
)


class RunnerTests(unittest.TestCase):
    def test_list_adapters_sees_live_bernstein_registry(self) -> None:
        adapters = list_adapters()
        names = {a.name for a in adapters}
        self.assertGreaterEqual(len(adapters), 50)
        for core in ("claude", "codex", "gemini"):
            self.assertIn(core, names)
        self.assertNotIn("mock", names)

        with_mock = list_adapters(include_mock=True)
        mock_row = next(a for a in with_mock if a.name == "mock")
        self.assertTrue(mock_row.available)

    def test_build_stage_prompt_includes_charter_and_predecessor_hashes(self) -> None:
        prompt = build_stage_prompt(
            "code-review-merge",
            "review-correctness",
            objective="Verify patch correctness and edge cases",
            predecessor_hashes={"draft-change": "a" * 64},
        )
        self.assertIn("code-review-merge", prompt)
        self.assertIn("review-correctness", prompt)
        self.assertIn("Verify patch correctness and edge cases", prompt)
        self.assertIn("a" * 64, prompt)
        self.assertIn("Declared Predecessor Artifacts", prompt)
        self.assertIn("## Role Charter", prompt)
        self.assertIn("independent reviewer", prompt)

    @patch("bernstein_org_kit.runner._resolve_adapter")
    def test_preview_requires_a_resolved_stage_role(self, resolve) -> None:
        plan = compile_workflow_data(show_workflow("seed-to-news-draft").data)
        with self.assertRaisesRegex(CompileError, "recompile"):
            run_stage(plan, stage_id="parse-lead", objective="Preview a draft", adapter="mock")
        resolve.assert_not_called()

    def test_preview_requires_current_workspace_policy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td)
            init_workspace(workspace, preset="minimal")
            plan = compile_workflow("document-review", workspace=workspace)
            role = workspace / "roles" / "tech-automations.md"
            charter = role.read_text(encoding="utf-8")
            role.write_text(
                charter.replace("approval_gates: [", "approval_gates: [personal-data, ", 1),
                encoding="utf-8",
            )
            kwargs = dict(
                stage_id="collect-input", objective="Preview headings",
                workspace=workspace, adapter="mock",
            )
            approved = ["production-change", "credentials", "deletion"]
            with patch("bernstein_org_kit.runner._resolve_adapter") as resolve:
                with self.assertRaisesRegex(CompileError, "recompile"):
                    run_stage(plan, approved_gates=approved, **kwargs)
                fresh = compile_workflow("document-review", workspace=workspace)
                with self.assertRaises(GateBlockedError) as blocked:
                    run_stage(fresh, approved_gates=approved, **kwargs)
                self.assertEqual(blocked.exception.missing_gates, ("personal-data",))
                resolve.assert_not_called()
            preview = run_stage(fresh, approved_gates=[*approved, "personal-data"], **kwargs)
            self.assertTrue(preview.dry_run)
            self.assertEqual(preview.plan_hash, fresh["plan_hash"])
            self.assertIn("Human approval gates: personal-data,", preview.prompt)

    def test_run_stage_blocks_missing_human_gates_and_supports_dry_run(self) -> None:
        # draft-change role (tech-automations) has gates: production-change, credentials, deletion
        with self.assertRaises(GateBlockedError) as ctx:
            run_stage(
                "code-review-merge",
                stage_id="draft-change",
                objective="Add health route",
                adapter="claude",
                dry_run=True,
            )
        self.assertEqual(
            set(ctx.exception.missing_gates),
            {"production-change", "credentials", "deletion"},
        )

        # Partial approval still fails closed.
        with self.assertRaises(GateBlockedError) as ctx2:
            run_stage(
                "code-review-merge",
                stage_id="draft-change",
                objective="Add health route",
                adapter="claude",
                approved_gates=["production-change"],
                dry_run=True,
            )
        self.assertEqual(set(ctx2.exception.missing_gates), {"credentials", "deletion"})

        # All required gates explicitly approved -> dry-run preview succeeds without spawning.
        res = run_stage(
            "code-review-merge",
            stage_id="draft-change",
            objective="Add health route",
            adapter="claude",
            approved_gates=["production-change", "credentials", "deletion"],
            dry_run=True,
        )
        self.assertTrue(res.dry_run)
        self.assertEqual(res.adapter, "claude")
        self.assertEqual(res.adapter_class, "ClaudeCodeAdapter")
        self.assertIsNone(res.pid)
        self.assertIsNone(res.log_path)
        self.assertIn("Add health route", res.prompt)

    def test_run_stage_unknown_adapter_fails(self) -> None:
        with self.assertRaises(OrgKitError) as ctx:
            run_stage(
                "document-review",
                stage_id="collect-input",
                objective="Extract headings",
                adapter="not-a-real-adapter",
                approved_gates=["production-change", "credentials", "deletion"],
                dry_run=True,
            )
        self.assertIn("unknown Bernstein adapter", str(ctx.exception))

    def test_run_stage_execute_with_bernstein_mock_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            init_workspace(ws, preset="minimal")
            with self.assertRaises(GateBlockedError):
                run_stage(
                    "document-review",
                    stage_id="collect-input",
                    objective="Extract headings from README",
                    adapter="mock",
                    workspace=ws,
                    dry_run=False,
                    wait=True,
                )
            res = run_stage(
                "document-review",
                stage_id="collect-input",
                objective="Extract headings from README",
                adapter="mock",
                workspace=ws,
                approved_gates=["production-change", "credentials", "deletion"],
                dry_run=False,
                wait=True,
            )
            self.assertFalse(res.dry_run)
            self.assertEqual(res.adapter_class, "MockAgentAdapter")
            self.assertIsNotNone(res.pid)
            self.assertGreater(res.pid or 0, 0)
            self.assertEqual(res.returncode, 0)
            self.assertIsNotNone(res.log_path)
            assert res.log_path is not None
            self.assertTrue(Path(res.log_path).is_file())


if __name__ == "__main__":
    unittest.main()

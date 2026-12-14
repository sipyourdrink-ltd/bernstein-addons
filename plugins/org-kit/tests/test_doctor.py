"""Offline workspace diagnostics exercise only temporary, synthetic files."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bernstein_org_kit import doctor
from bernstein_org_kit.kit import PRESETS, init_workspace


def _snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class DoctorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.ws = self.root / "team"
        self.parser = argparse.ArgumentParser()
        doctor.register(self.parser.add_subparsers(required=True))

    def invoke(self, expected=1):
        before = _snapshot(self.ws)
        args = self.parser.parse_args(["doctor", str(self.ws), "--json"])
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(args.handler(args), expected)
        result = json.loads(stdout.getvalue())
        self.assertEqual(result["ok"], expected == 0)
        self.assertEqual(bool(result["errors"]), expected != 0)
        self.assertEqual(_snapshot(self.ws), before)
        return result

    def test_all_fresh_presets_have_only_local_counts(self):
        for preset in PRESETS:
            with self.subTest(preset=preset):
                self.ws = self.root / preset
                init = init_workspace(self.ws, preset=preset)
                counts = self.invoke(0)["counts"]
                self.assertEqual(counts["roles"], init.role_count)
                self.assertEqual(counts["workflows"], init.workflow_count)
                self.assertEqual(counts["scenarios"] > 0, preset == "full")

    def test_missing_workspace_never_loads_other_policy_or_creates_files(self):
        other = self.root / "other"
        init_workspace(other)
        with patch.dict(
            "os.environ",
            {"BERNSTEIN_ROLE_PACK_HOME": str(other / ".sdd" / "role-pack")},
        ):
            report = self.invoke()
        self.assertFalse(self.ws.exists())
        self.assertEqual(sum(report["counts"].values()), 0)
        self.assertIn("missing local policy", " ".join(report["errors"]))

    def test_missing_workspace_marker_fails_both_formats_without_repair(self):
        init = init_workspace(self.ws, preset="minimal")
        marker = self.ws / "org" / "ORG.md"
        marker.rename(marker.with_suffix(".old"))
        before = _snapshot(self.ws)
        report = self.invoke()
        self.assertEqual(report["counts"]["workflows"], init.workflow_count)
        self.assertIn("org/ORG.md", " ".join(report["errors"]))

        args = self.parser.parse_args(["doctor", str(self.ws)])
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(args.handler(args), 1)
        self.assertIn("org/ORG.md", stdout.getvalue())
        self.assertEqual(_snapshot(self.ws), before)

    def test_skipped_policy_schema_and_scenario_index_surface_together(self):
        init_workspace(self.ws)
        # A legacy catalog without briefs can use its original authoring schema.
        schema = self.ws / "templates" / "workflow.schema.json"
        schema.parent.mkdir()
        schema.write_text('{"properties": {"nodes": {}}}', encoding="utf-8")
        (self.ws / "scenarios.json").write_text('{"scenarios": []}', encoding="utf-8")
        self.invoke(0)
        init_workspace(self.ws, preset="full")
        errors = " ".join(self.invoke()["errors"])
        for needle in (
            "missing active role",
            "incompatible brief schema",
            "missing from the index",
        ):
            self.assertIn(needle, errors)

    def test_no_packaged_role_fallback_and_mismatched_reporting_lines(self):
        init_workspace(self.ws)
        (self.ws / "roles" / "rnd.md").unlink()
        role = self.ws / "roles" / "technical-supervisor.md"
        role.write_text(
            role.read_text(encoding="utf-8").replace(
                "reports_to: cto-tech", "reports_to: missing-lead"
            ),
            encoding="utf-8",
        )
        errors = " ".join(self.invoke()["errors"])
        for needle in (
            "missing local role 'rnd'",
            "no local charter",
            "reports_to",
            "missing-lead",
        ):
            self.assertIn(needle, errors)

    def test_review_grants_and_principals_are_checked_independently(self):
        init_workspace(self.ws)
        policy = self.ws / ".sdd" / "role-pack" / "roles.toml"
        text = re.sub(
            r"^reviews = .*",
            "reviews = []",
            policy.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        text = re.sub(r'^"rnd-1" = .*', "", text, flags=re.MULTILINE)
        policy.write_text(text, encoding="utf-8")
        errors = " ".join(self.invoke()["errors"])
        self.assertIn("no independent reviewer", errors)
        self.assertIn("no principal assigned to 'rnd'", errors)

    def test_conflicting_scenario_ids_and_invalid_references(self):
        init_workspace(self.ws)
        row = {
            "id": "one",
            "workflow": "absent",
            "sop": "absent",
            "title": "T",
            "department": "test",
        }
        (self.ws / "scenarios.json").write_text(
            json.dumps({"scenarios": [row, dict(row, id="ONE"), None]}),
            encoding="utf-8",
        )
        errors = " ".join(self.invoke()["errors"])
        for needle in (
            "unknown local workflow",
            "unknown local SOP",
            "duplicate scenario id",
            "row 3",
        ):
            self.assertIn(needle, errors)

    def test_broken_local_files_do_not_hide_other_diagnostics(self):
        init_workspace(self.ws)
        (self.ws / ".sdd" / "role-pack" / "roles.toml").write_text(
            "[roles.", encoding="utf-8"
        )
        workflow = self.ws / "workflows" / "document-review.json"
        data = json.loads(workflow.read_text(encoding="utf-8"))
        data["nodes"]["collect-input"]["depends_on"] = ["review-packet"]
        workflow.write_text(json.dumps(data), encoding="utf-8")
        (self.ws / "workflows" / "dup.json").write_text(
            '{"name":"a","name":"b"}', encoding="utf-8"
        )
        (self.ws / "scenarios.json").write_text('{"scenarios":{}}', encoding="utf-8")
        errors = " ".join(self.invoke()["errors"])
        for needle in (
            "invalid policy",
            "cycle",
            "duplicate JSON key",
            "expected a scenarios array",
        ):
            self.assertIn(needle, errors)

    def test_readable_mode_points_to_action_without_repairing(self):
        args = self.parser.parse_args(["doctor", str(self.ws)])
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(args.handler(args), 1)
        self.assertIn("fresh workspace", stdout.getvalue())
        self.assertFalse(self.ws.exists())

    def test_missing_template_and_missing_local_sop_roles(self):
        init_workspace(self.ws, preset="full")
        (self.ws / "templates" / "workflow.schema.json").unlink()
        (self.ws / "sops" / "test-doc.md").write_text(
            "---\nid: SOP-DEMO-77\nowner_role: rnd\nparticipants: [ghost]\nworkflow: ghost-flow\n---\n",
            encoding="utf-8",
        )
        errors = " ".join(self.invoke()["errors"])
        self.assertIn("templates/workflow.schema.json", errors)
        self.assertIn("unknown local role 'ghost'", errors)
        self.assertIn("unknown local workflow 'ghost-flow'", errors)

    def test_declared_reviewer_needs_a_mapped_principal(self):
        init_workspace(self.ws)
        policy = self.ws / ".sdd" / "role-pack" / "roles.toml"
        raw = policy.read_text(encoding="utf-8").split("[principals]")[0]
        raw += '[principals]\n"test-worker" = "rnd"\n'
        policy.write_text(raw, encoding="utf-8")
        errors = " ".join(self.invoke()["errors"])
        self.assertIn("no independent reviewer with a principal for 'rnd'", errors)

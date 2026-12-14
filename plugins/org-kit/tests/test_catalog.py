"""The portable catalog must be complete, reproducible and workspace-independent."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from bernstein_org_kit import OrgKitError, cli
from bernstein_org_kit.catalog import build_catalog
from bernstein_org_kit.compiler import compile_workflow
from bernstein_org_kit.kit import role_rows, scenario_rows, sop_rows, workflow_rows
from bernstein_org_kit.rehearse import cases

REV = "d" * 40


class CatalogTests(unittest.TestCase):
    def test_every_doc_and_hash(self):
        data = build_catalog(REV)
        index = json.loads(data["index.json"])
        self.assertEqual(index["mode"], "reference-only")
        self.assertFalse(index["source_verified"])
        self.assertIn(REV, index["source"])
        directory = json.loads(data["departments.json"])
        self.assertEqual(directory["departments"], index["departments"])
        self.assertEqual(
            index["directory_sha256"],
            hashlib.sha256(data["departments.json"]).hexdigest(),
        )
        paths = {"index.json", "departments.json"}
        for group in ("workflows", "roles", "sops", "answers", "departments"):
            for entry in index[group]:
                path = entry["path"]
                self.assertNotIn(path, paths)
                self.assertEqual(path, f"{group}/{entry['id']}.json")
                self.assertEqual(
                    entry["sha256"], hashlib.sha256(data[path]).hexdigest()
                )
                paths.add(path)
        self.assertEqual(set(data), paths)
        self.assertEqual(
            {e["id"] for e in index["roles"]}, {r.role for r in role_rows()}
        )
        self.assertEqual({e["id"] for e in index["sops"]}, {r.id for r in sop_rows()})
        self.assertCountEqual(
            [
                (d["id"], row["workflow"], row["title"])
                for d in index["departments"]
                for row in json.loads(data[d["path"]])["scenarios"]
            ],
            [(s.department, s.workflow, s.title) for s in scenario_rows()],
        )
        practice = cases()
        self.assertEqual(
            {e["id"] for e in index["workflows"]}, {w.name for w in workflow_rows()}
        )
        for row in index["workflows"]:
            slug = row["id"]
            card = json.loads(data[row["path"]])
            plan = compile_workflow(slug)
            self.assertEqual(card["plan_hash"], plan["plan_hash"])
            self.assertEqual(card["brief"], plan.get("brief"))
            self.assertEqual(card["kind"], "brief" if "brief" in plan else "graph")
            self.assertEqual(card["scenarios"], row["scenarios"])
            for stage, full in zip(card["stages"], plan["stages"], strict=True):
                self.assertEqual(stage, {key: full.get(key) for key in stage})
            self.assertEqual(card["case"], practice[slug]["case"])
            answer = json.loads(data[f"answers/{slug}.json"])
            for key in ("gap", "check"):
                self.assertEqual(answer[key], practice[slug][key])
                self.assertNotIn(answer[key], data[row["path"]].decode())

    def test_export_ignores_working_directory_and_refuses_overwrite(self):
        expected = build_catalog(REV)
        with (
            tempfile.TemporaryDirectory() as tmp,
            chdir(tmp),
            redirect_stdout(io.StringIO()),
        ):
            Path("bank-reconciliation").write_text("poison")
            Path("org").mkdir()
            Path("org/ORG.md").write_text("do not include")
            Path("workflows").mkdir()
            Path("workflows/private.json").write_text("do not include")
            cmd = ["export", "bundle", "--source-commit", REV]
            self.assertEqual(cli.run(cmd), 0)
            target = Path("bundle")
            self.assertEqual(
                {
                    p.relative_to(target).as_posix(): p.read_bytes()
                    for p in target.rglob("*.json")
                },
                expected,
            )
            with self.assertRaises(FileExistsError):
                cli.run(cmd)

    def test_require_revision_and_consistent_references(self):
        with self.assertRaises(OrgKitError):
            build_catalog("../HEAD")
        with (
            patch("bernstein_org_kit.catalog.cases", return_value={}),
            self.assertRaises(OrgKitError),
        ):
            build_catalog(REV)
        rows = scenario_rows()
        with (
            patch(
                "bernstein_org_kit.catalog.scenario_rows", return_value=[*rows, rows[0]]
            ),
            self.assertRaises(OrgKitError),
        ):
            build_catalog(REV)

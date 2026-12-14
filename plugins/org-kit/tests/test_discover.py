"""Exercise workflow discovery without adapters, services or an installed console script."""

import argparse
import io
import json
import shlex
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from pathlib import Path

from bernstein_org_kit import OrgKitError, cli
from bernstein_org_kit.discover import register
from bernstein_org_kit.kit import show_workflow


class DiscoverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "test kit"
        self.workflows = self.root / "workflows"
        self.workflows.mkdir(parents=True)
        self.parser = argparse.ArgumentParser(prog="bernstein-org-kit")
        register(self.parser.add_subparsers(required=True))

    def call(self, *words):
        args = self.parser.parse_args(["find", *words])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(args.handler(args), 0)
        return output.getvalue()

    def search(self, *words):
        return json.loads(self.call(*words, "--workspace", str(self.root), "--json"))

    def add(self, name, role="writer-prompter", detail=""):
        item = {
            "name": name,
            "nodes": {
                "prepare": {"role": role, "depends_on": [], "timeout_seconds": 100}
            },
            "completion_nodes": ["prepare"],
        }
        if detail:
            item["brief"] = {
                "inputs": detail,
                "deliverable": "notes.md",
                "blocked_if": "no input",
            }
            item["nodes"]["prepare"]["instruction"] = "Draft the notes."
        (self.workflows / f"{name}.json").write_text(json.dumps(item), encoding="utf-8")

    def scenarios(self, *entries):
        rows = [
            {"workflow": name, "title": title, "department": dept}
            for name, title, dept in entries
        ]
        (self.root / "scenarios.json").write_text(
            json.dumps({"scenarios": rows}), encoding="utf-8"
        )

    def test_rank_by_field_and_best_scenario_once(self):
        self.add("check-news")
        self.add("desk")
        self.add("department")
        self.add("staff", role="news-editor")
        self.add("source", detail="Breaking news")
        self.scenarios(
            ("desk", "An unrelated scenario", "people"),
            ("desk", "Verify a news report", "editorial"),
            ("department", "Check text", "news"),
            ("absent", "News", "news"),
        )
        hits = self.search("news")
        self.assertEqual(
            [r["name"] for r in hits], ["check-news", "desk", "department"]
        )
        self.assertEqual(hits[1]["title"], "Verify a news report")
        longer = self.search("news", "--limit", "8")
        self.assertEqual([r["name"] for r in longer[3:]], ["staff", "source"])
        self.assertEqual(longer[-1]["deliverable"], "notes.md")

    def test_shortcuts_language_and_repeated_terms(self):
        self.add("seed-to-news-draft")
        self.add("ai-review")
        self.add("ai-audit")
        self.add("mobility-review")
        self.add("accessible-form")
        self.add("agent-research")
        self.assertEqual(self.search("НОВОСТИ", "ИИ")[0]["name"], "seed-to-news-draft")
        self.assertEqual(self.search("новости"), self.search("חדשות חדשות"))
        self.assertEqual(self.search("авто")[0]["name"], "mobility-review")
        self.assertEqual(self.search("авто"), self.search("רכב"))
        self.assertEqual(self.search("accessibility"), self.search("נגישות"))
        self.assertEqual(
            self.search("агенты исследование"), self.search("סוכנים", "מחקר")
        )
        self.assertEqual(self.search("ai", "--limit", "1")[0]["name"], "ai-audit")
        self.assertEqual(self.search("REVIEW"), self.search("review"))
        self.assertEqual(self.search("view"), [])

    def test_exact_slug_and_multiword_coverage(self):
        self.add("a-news-draft")
        self.add("news-draft")
        self.add("news")
        self.assertEqual(self.search("news-draft")[0]["name"], "news-draft")
        self.assertEqual(self.search("news", "draft")[0]["name"], "a-news-draft")
        self.assertEqual(self.search("news")[0]["name"], "news")

    def test_workspace_cannot_leak_packaged_index_or_workflows(self):
        self.assertEqual(self.search("code-review-merge"), [])
        self.add("code-review-merge")
        self.assertEqual(self.search("independent"), [])
        (self.root / "org").mkdir()
        (self.root / "org/ORG.md").touch()
        with chdir(self.root):
            self.assertEqual(json.loads(self.call("document", "--json")), [])
            text = self.call("merge")
            self.assertIn("1. code-review-merge", text)
            self.assertIn("1 stage\n", text)
            self.assertEqual(
                shlex.split(text.splitlines()[-1]),
                [
                    "bernstein-org-kit",
                    "workflows",
                    "show",
                    str(self.workflows.resolve() / "code-review-merge.json"),
                    "--workspace",
                    str(self.root.resolve()),
                ],
            )
            self.assertIn("No matching", self.call("nonesuch"))

    def test_external_symlinks_are_not_indexed(self):
        external = self.root.parent / "outside.json"
        external.write_text('{"name": "outside", "nodes": {}}', encoding="utf-8")
        try:
            (self.workflows / "outside.json").symlink_to(external)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.search("outside"), [])

    def test_packaged_lookup_from_plain_directory(self):
        with chdir(self.root.parent):
            result = json.loads(
                self.call("code-review-merge", "--limit", "1", "--json")
            )
        self.assertEqual(
            result[0]["next"], "bernstein-org-kit workflows show code-review-merge"
        )

    def test_packaged_inspection_with_same_named_local_file(self):
        with chdir(self.root):
            slug = "bank-reconciliation"
            Path(slug).write_text(
                show_workflow("document-review").raw_text, encoding="utf-8"
            )
            hit = json.loads(self.call(slug, "--limit", "1", "--json"))[0]
            self.assertEqual(hit["name"], slug)
            command = shlex.split(hit["next"])
            self.assertEqual(command[0], "bernstein-org-kit")
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main([*command[1:], "--json"]), 0)
            self.assertEqual(json.loads(output.getvalue())["name"], slug)

    def test_invalid_requests_and_bad_local_file(self):
        for options in [
            (" ",),
            ("...",),
            ("news", "--limit", "0"),
            ("news", "--limit", "-2"),
        ]:
            with self.subTest(options=options), self.assertRaises(OrgKitError):
                self.search(*options)
        with self.assertRaises(OrgKitError):
            self.call("news", "--workspace", str(self.root / "absent"))
        (self.workflows / "broken.json").write_text("{", encoding="utf-8")
        with self.assertRaises(OrgKitError):
            self.search("news")

"""Run every brief offline, including partial approvals and interrupted joins."""

import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from bernstein_org_kit import OrgKitError, cli
from bernstein_org_kit.compiler import (
    CompileError,
    compile_workflow,
    compile_workflow_data,
    ready_stages,
)
from bernstein_org_kit.kit import role_rows, scenario_rows, show_workflow, workflow_rows
from bernstein_org_kit.roles_toml import build_roles_toml
from bernstein_org_kit.runner import GateBlockedError, run_stage


class BriefTests(unittest.TestCase):
    def test_catalog_contracts(self):
        rows = scenario_rows()
        self.assertEqual(len(rows), len({row.id.casefold() for row in rows}))
        outputs = set()
        for wf in workflow_rows():
            with self.subTest(workflow=wf.name):
                raw = show_workflow(wf.name).data
                if "brief" not in raw:
                    continue
                scenarios = [s for s in rows if s.workflow == wf.name]
                self.assertEqual(len(scenarios), 1)
                self.assertTrue(scenarios[0].title and scenarios[0].department)
                brief = raw["brief"]
                filename = brief["deliverable"].split()[0]
                self.assertNotIn(filename, outputs)
                outputs.add(filename)
                plan = compile_workflow(wf.name)
                stages = plan["stages"]
                self.assertGreaterEqual(len(stages), 4)
                self.assertEqual(plan["completion_nodes"], [stages[-1]["id"]])
                self.assertNotIn(stages[-1]["role"], {s["role"] for s in stages[:-1]})
                self.assertEqual(
                    [s["id"] for s in stages if not s["unblocks"]],
                    plan["completion_nodes"],
                )
                accepted = {}
                for stage in stages:
                    sid = stage["id"]
                    self.assertIn(sid, ready_stages(plan, set(accepted)))
                    deps = {key: accepted[key] for key in stage["depends_on"]}
                    for key in deps:
                        self.assertNotIn(sid, ready_stages(plan, set(accepted) - {key}))
                        self.assertNotEqual(stage["role"], raw["nodes"][key]["role"])
                    gates = stage["approval_gates"]
                    self.assertTrue(gates)
                    kwargs = dict(
                        stage_id=sid,
                        objective=scenarios[0].title,
                        adapter="mock",
                        predecessor_hashes=deps,
                    )
                    with self.assertRaises(GateBlockedError):
                        run_stage(plan, approved_gates=gates[:-1], **kwargs)
                    preview = run_stage(plan, approved_gates=gates, **kwargs)
                    self.assertTrue(preview.dry_run)
                    self.assertIsNone(preview.pid)
                    for text in [
                        raw["nodes"][sid]["instruction"],
                        *brief.values(),
                        *deps.values(),
                    ]:
                        self.assertIn(text, preview.prompt)
                    accepted[sid] = hashlib.sha256(sid.encode()).hexdigest()
                self.assertEqual(ready_stages(plan, set(accepted)), [])
        self.assertGreaterEqual(len(outputs), 105)

    def test_edges_do_not_grant_global_review_authority(self):
        roles = role_rows()
        all_graphs = [show_workflow(w.name).data for w in workflow_rows()]
        legacy = [wf for wf in all_graphs if "brief" not in wf]
        self.assertEqual(len(legacy), 20)
        self.assertEqual(
            build_roles_toml(roles, legacy), build_roles_toml(roles, all_graphs)
        )

    def test_partial_and_invalid_contracts(self):
        original = show_workflow("seed-to-news-draft").data
        for path in [("brief", k) for k in original["brief"]] + [
            ("nodes", "parse-lead", "instruction")
        ]:
            for value in (None, 3, {}, " ", "x" * 2001, "\x00", "\ud800"):
                case = copy.deepcopy(original)
                parent = case
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                with self.assertRaises(CompileError):
                    compile_workflow_data(case)
        for key in ("inputs", "deliverable", "blocked_if"):
            case = copy.deepcopy(original)
            del case["brief"][key]
            with self.assertRaises(CompileError):
                compile_workflow_data(case)
        case = copy.deepcopy(original)
        del case["nodes"]["parse-lead"]["instruction"]
        with self.assertRaises(CompileError):
            compile_workflow_data(case)
        del original["brief"]
        with self.assertRaises(CompileError):
            compile_workflow_data(original)

    def test_identity_tracks_instructions_and_shared_constraints(self):
        raw = show_workflow("seed-to-news-draft").data
        base = compile_workflow_data(raw)
        for field in [raw["brief"], raw["nodes"]["parse-lead"]]:
            key = "instruction" if "instruction" in field else "blocked_if"
            prior = field[key]
            field[key] += " Verify the publication date."
            edited = compile_workflow_data(raw)
            self.assertNotEqual(base["workflow_sha256"], edited["workflow_sha256"])
            self.assertNotEqual(
                base["stages"][0]["stage_sha256"], edited["stages"][0]["stage_sha256"]
            )
            self.assertNotEqual(base["plan_hash"], edited["plan_hash"])
            field[key] = prior

    @patch("bernstein_org_kit.runner._resolve_adapter")
    def test_fail_before_adapter_when_join_evidence_is_invalid(self, resolve):
        plan = compile_workflow("seed-to-news-draft")
        stage = next(s for s in plan["stages"] if s["id"] == "write-news-draft")
        first, second = stage["depends_on"]
        kwargs = dict(
            stage_id=stage["id"],
            objective="Fixture",
            adapter="mock",
            approved_gates=stage["approval_gates"],
        )
        for refs in (
            {},
            {first: "a" * 64},
            {first: "a" * 64, second: "z" * 64},
            {first: "a" * 64, second: "b" * 64, "other": "c" * 64},
        ):
            with self.assertRaisesRegex(OrgKitError, "predecessor"):
                run_stage(plan, dry_run=False, predecessor_hashes=refs, **kwargs)
        with self.assertRaisesRegex(OrgKitError, "predecessor"):
            run_stage(plan, predecessor_hashes={first: "x"}, **kwargs)
        with self.assertRaisesRegex(OrgKitError, "duplicate"):
            cli._parse_predecessors(["same=one", "same=two"])
        stage["instruction"] += " Use different evidence."
        with self.assertRaisesRegex(CompileError, "plan hash mismatch"):
            run_stage(plan, **kwargs)
        resolve.assert_not_called()

    def test_existing_plan_pin(self):
        self.assertEqual(
            compile_workflow("code-review-merge")["plan_hash"],
            "43e52c28a23bd6c749c2d437997b7845efd52e9561a1d1152912379ba6f3c4ed",
        )

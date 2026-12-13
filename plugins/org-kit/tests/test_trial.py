"""Falsifiers for changes to an agent workflow."""

import argparse
import contextlib
import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path

from bernstein_org_kit import OrgKitError, trial


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(
            baseline="a" * 64,
            candidate="b" * 64,
            cases=["short", "disputed"],
            priority="elapsed_ms",
            ceilings=dict(elapsed_ms=200, review_ms=50, cost_microusd=200),
        )
        self.results = dict(
            protocol_sha256=trial.protocol_hash(self.spec),
            rows=[
                dict(
                    plan=self.spec[arm],
                    case=case,
                    passed=True,
                    elapsed_ms=elapsed,
                    review_ms=review,
                    cost_microusd=80,
                )
                for arm, elapsed, review in [
                    ("baseline", 100, 20),
                    ("candidate", 80, 25),
                ]
                for case in self.spec["cases"]
            ],
        )

    def test_paired_permutations_and_exact_ceiling(self):
        before = trial.compare(self.spec, self.results)
        self.assertEqual(before["decision"], "review_candidate")
        self.assertEqual(
            before["candidate_minus_baseline"],
            {"elapsed_ms": -40, "review_ms": 10, "cost_microusd": 0},
        )
        self.assertTrue(before["human_review_required"])
        for order in itertools.permutations(self.results["rows"]):
            self.assertEqual(
                trial.compare(self.spec, dict(self.results, rows=list(order))), before
            )

    def test_speed_cannot_override_quality_or_human_budget(self):
        self.results["rows"][-1].update(passed=False, review_ms=26)
        report = trial.compare(self.spec, self.results)
        self.assertEqual(report["decision"], "hold")
        self.assertEqual(
            report["reasons"], ["failed case disputed", "exceeded review_ms budget"]
        )

    def test_changing_objective_requires_fresh_protocol(self):
        self.spec["priority"] = "review_ms"
        with self.assertRaisesRegex(OrgKitError, "protocol changed"):
            trial.compare(self.spec, self.results)
        self.results["protocol_sha256"] = trial.protocol_hash(self.spec)
        self.assertEqual(trial.compare(self.spec, self.results)["decision"], "hold")

    def test_missing_duplicate_unknown_and_invalid_measurements(self):
        rows = self.results["rows"]
        for bad in [rows[:-1], rows[:-1] + [rows[0]], rows + [rows[-1]]]:
            with self.assertRaises(OrgKitError):
                trial.compare(self.spec, dict(self.results, rows=bad))
        for change in [
            dict(plan="c" * 64),
            dict(case="unexpected"),
            dict(elapsed_ms=-1),
            dict(review_ms=True),
            dict(cost_microusd=1.2),
            dict(passed=1),
            dict(extra=1),
        ]:
            with self.assertRaises(OrgKitError):
                trial.compare(
                    self.spec,
                    dict(self.results, rows=rows[:-1] + [dict(rows[-1], **change)]),
                )

    def test_protocol_guardrails(self):
        for change in [
            dict(candidate="a" * 64),
            dict(cases=["same", "same"]),
            dict(cases=["only"]),
            dict(cases=[[], []]),
            dict(ceilings={}),
            dict(priority="made_up"),
            dict(candidate="bad"),
        ]:
            with self.assertRaises(OrgKitError):
                trial.protocol_hash(dict(self.spec, **change))

    def test_cli_status_and_duplicate_key_refusal(self):
        p = argparse.ArgumentParser()
        trial.register(p.add_subparsers())
        with tempfile.TemporaryDirectory() as tmp:
            spec, measure = Path(tmp) / "protocol.json", Path(tmp) / "results.json"
            spec.write_text(json.dumps(self.spec))
            self.results["rows"][-1]["passed"] = False
            measure.write_text(json.dumps(self.results))
            for rest, status in [([], 0), ([str(measure), "--json"], 2)]:
                args = p.parse_args(["trial", str(spec), *rest])
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(args.handler(args), status)
                self.assertIn(self.results["protocol_sha256"], out.getvalue())
            spec.write_text('{"cases":[],"cases":[]}')
            with self.assertRaisesRegex(OrgKitError, "duplicate"):
                args.handler(args)

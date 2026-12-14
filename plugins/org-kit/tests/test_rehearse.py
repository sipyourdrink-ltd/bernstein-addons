"""Local practice must never reveal its answer key by default or dispatch a job."""

import contextlib
import io
import json
import re
import unittest
from unittest.mock import patch

from bernstein_org_kit import cli
from bernstein_org_kit.kit import workflow_rows
from bernstein_org_kit.rehearse import cases, exercise


class RehearsalTests(unittest.TestCase):
    def test_one_packaged_case_per_workflow(self):
        expected = {item.name for item in workflow_rows()}
        self.assertEqual(set(cases()), expected)
        self.assertEqual(cases("bank-reconciliation").keys(), {"bank-reconciliation"})
        self.assertEqual(cases("*"), {})

    def test_all_fixtures_have_separate_answers(self):
        rows = cases()
        self.assertTrue(
            {"seed-to-news-draft", "bank-reconciliation", "agent-delegation-boundaries"}
            <= rows.keys()
        )
        for key in ("case", "gap", "check"):
            self.assertEqual(len(rows), len({case[key] for case in rows.values()}))
        for name, row in rows.items():
            with self.subTest(name=name):
                before = exercise(name)
                self.assertEqual(set(before), {"workflow", "mode", "question", "case"})
                self.assertNotIn(row["gap"], json.dumps(before, ensure_ascii=False))
                self.assertEqual(exercise(name, reveal=True), {**before, **row})

    @patch("bernstein_org_kit.runner._resolve_adapter")
    def test_cli_preview_reveal_and_errors(self, resolve):
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(["rehearse", "--json"]), 0)
            self.assertEqual(json.loads(stream.getvalue()), sorted(cases()))
        for flags in ([], ["--reveal"]):
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(
                    cli.main(["rehearse", "bank-reconciliation", *flags]), 0
                )
                self.assertEqual("L2 is unmatched" in stream.getvalue(), bool(flags))
        for flags in (["--reveal"], ["unknown"], ["../roles/ceo"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["rehearse", *flags]), 1)
        resolve.assert_not_called()

    def test_shadow_estimate_depends_on_shot_ids_not_file_order(self):
        card = exercise("classical-shadow-reanalysis", reveal=True)
        self.assertIn("uniformly sampled Pauli bases", card["case"])
        bases = re.findall(r"\((\d+), ([XYZ])\)", card["case"])
        outcomes = re.findall(r"\((\d+), ([01])\)", card["case"])
        self.assertEqual([shot for shot, _ in outcomes], ["1", "3", "2"])

        def estimate(bits):
            return sum(
                3 * (1 - 2 * int(bit)) if basis == "Z" else 0
                for (_, basis), bit in zip(bases, bits, strict=True)
            ) / len(bases)

        for rows, expected in [(outcomes, 1), (sorted(outcomes, reverse=True), -1)]:
            by_id = dict(rows)
            self.assertEqual(estimate([bit for _, bit in rows]), expected)
            self.assertEqual(estimate([by_id[shot] for shot, _ in bases]), -1)
        self.assertIn("+1", card["gap"])
        self.assertIn("-1", card["check"])

from __future__ import annotations

import importlib.metadata
import json
import unittest

from _support import WorkspaceCase, run_cli

from bernstein_broadcast import asrun, attest
from bernstein_broadcast.gate import GATE_NAME, BroadcastScheduleGate
from bernstein_broadcast.schedule import read_day


class GateTests(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        # the run directory is self.root: station/, keys/, and schedule/ live under it
        self.priv_key = self.root / "keys" / "station.pem"
        self.jwks = self.root / "keys" / "bernstein-keys.json"
        self.signer = attest.generate_keypair_files(self.priv_key, jwks_out=self.jwks, kid="gate-test-key")
        (self.root / "broadcast.json").write_text(
            json.dumps({"station": "station/station.json", "public_key": "keys/bernstein-keys.json"}),
            encoding="utf-8",
        )
        self.compile(1)
        self.files = ["schedule/index.json", "schedule/2026-01-05.json"]

    def gate(self, files=None):
        result = BroadcastScheduleGate().run(files or self.files, self.root, "title", "description")
        self.assertEqual(result.name, GATE_NAME)
        return result

    def test_passes_on_verified_schedule(self) -> None:
        result = self.gate()
        self.assertEqual(result.status, "pass", result.details)
        self.assertFalse(result.blocked)
        self.assertEqual(result.metadata["checked"], ["schedule"])

    def test_passes_when_no_schedule_file_changed(self) -> None:
        result = self.gate(["README.md", "src/app.py"])
        self.assertEqual(result.status, "pass")

    def test_fails_on_tampered_item(self) -> None:
        self.edit_json(self.out / "2026-01-05.json", lambda d: d["items"][7].update(ref="other"))
        result = self.gate()
        self.assertEqual(result.status, "fail")
        self.assertTrue(result.blocked)
        self.assertIn("2026-01-05: item 7", result.details)

    def test_fails_on_undisclosed_ai_generated_input(self) -> None:
        self.edit_json(self.root / "station" / "catalog.json", lambda c: c["items"]["g01"].update(disclosure=""))
        result = self.gate()
        self.assertEqual(result.status, "fail")
        self.assertIn("'g01'", result.details)

    def test_fails_when_ai_generated_scheduled_item_lost_its_label(self) -> None:
        def strip(d) -> None:
            for it in d["items"]:
                it.pop("disclosure", None)

        self.edit_json(self.out / "2026-01-05.json", strip)
        result = self.gate()
        self.assertEqual(result.status, "fail")
        self.assertIn("without disclosure", result.details)

    def test_fails_on_broken_asrun_chain(self) -> None:
        code, _, err = run_cli(
            "asrun",
            "append",
            "--out",
            str(self.out),
            "--unscheduled",
            "--label",
            "spot",
            "--date",
            "2026-01-05",
            "--start",
            "1",
            "--end",
            "2",
        )
        self.assertEqual(code, 0, err)
        log = self.out / "asrun.jsonl"
        log.write_text(log.read_text(encoding="utf-8").replace('"label":"spot"', '"label":"edited"'), encoding="utf-8")
        result = self.gate(self.files + ["schedule/asrun.jsonl"])
        self.assertEqual(result.status, "fail")
        self.assertIn("asrun.jsonl", result.details)

    def test_fails_without_config(self) -> None:
        (self.root / "broadcast.json").unlink()
        result = self.gate()
        self.assertEqual(result.status, "fail")
        self.assertIn("broadcast.json", result.details)

    def test_fails_when_public_key_omitted_without_opt_in(self) -> None:
        (self.root / "broadcast.json").write_text(json.dumps({"station": "station/station.json"}), encoding="utf-8")
        result = self.gate()
        self.assertEqual(result.status, "fail")
        self.assertTrue(result.blocked)
        self.assertIn("public_key", result.details)

    def test_allows_unpinned_key_with_explicit_opt_in_and_warning(self) -> None:
        (self.root / "broadcast.json").write_text(
            json.dumps({"station": "station/station.json", "allow_unpinned_key": True}),
            encoding="utf-8",
        )
        day = read_day(self.out, "2026-01-05")
        it0 = day["items"][0]
        asrun.append_entry(self.out, self.out / "asrun.jsonl", it0["h"], it0["t"], it0["t"] + it0["d"])
        receipt_rel = "schedule/receipts/2026-01-05.receipt.json"
        attest.attest_day(
            station_path=self.station,
            schedule_dir=self.out,
            day_date="2026-01-05",
            signer=self.signer,
            output_path=self.root / receipt_rel,
        )
        result = self.gate([*self.files, "schedule/asrun.jsonl", receipt_rel])
        self.assertEqual(result.status, "pass", result.details)
        self.assertIn("allow_unpinned_key=true", result.details)
        self.assertTrue(result.metadata["allow_unpinned_key"])

    def test_fails_on_far_future_replay_range(self) -> None:
        self.edit_json(
            self.out / "index.json",
            lambda idx: idx["days"].append({"date": "2099-12-31", "start": 0, "end": 1, "head": "0" * 64}),
        )
        result = self.gate()
        self.assertEqual(result.status, "fail")
        self.assertIn("exceeds maximum", result.details)

    def test_entry_points_are_registered(self) -> None:
        gates = {e.name: e.value for e in importlib.metadata.entry_points(group="bernstein.gates")}
        self.assertEqual(gates[GATE_NAME], "bernstein_broadcast.gate:BroadcastScheduleGate")
        plugins = {e.name for e in importlib.metadata.entry_points(group="bernstein.plugins")}
        self.assertIn("broadcast", plugins)


if __name__ == "__main__":
    unittest.main()

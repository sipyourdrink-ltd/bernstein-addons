from __future__ import annotations

import json
import unittest

from _support import WorkspaceCase, run_cli

from bernstein_broadcast import asrun
from bernstein_broadcast.schedule import ScheduleError, read_day, read_index


class AsRunTests(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        self.compile(1)
        self.day = read_day(self.out, "2026-01-05")
        self.log = self.out / "asrun.jsonl"
        self.genesis = read_index(self.out)["genesis"]

    def append(self, i: int, offset: int = 0):
        it = self.day["items"][i]
        return asrun.append_entry(self.out, self.log, it["h"], it["t"] + offset, it["t"] + offset + it["d"])

    def test_entries_are_chained_and_record_deviation(self) -> None:
        e0, e1 = self.append(0, 2), self.append(1, -3)
        self.assertEqual((e0["deviation_s"], e1["deviation_s"]), (2, -3))
        entries = asrun.read_entries(self.log)
        self.assertEqual([e["seq"] for e in entries], [0, 1])
        self.assertTrue(asrun.chain_status(entries, self.genesis)["ok"])
        self.assertFalse(asrun.chain_status(entries, "0" * 64)["ok"])  # bound to this schedule

    def test_edited_entry_is_detected_at_that_entry(self) -> None:
        for i in range(3):
            self.append(i)
        lines = self.log.read_text(encoding="utf-8").splitlines()
        edited = json.loads(lines[1])
        edited["deviation_s"] = 99
        lines[1] = json.dumps(edited, sort_keys=True, separators=(",", ":"))
        self.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        status = asrun.chain_status(asrun.read_entries(self.log), self.genesis)
        self.assertFalse(status["ok"])
        self.assertEqual(status["first_bad_seq"], 1)

    def test_deleted_entry_is_detected_and_append_is_refused(self) -> None:
        for i in range(3):
            self.append(i)
        lines = self.log.read_text(encoding="utf-8").splitlines()
        self.log.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")
        status = asrun.chain_status(asrun.read_entries(self.log), self.genesis)
        self.assertEqual(status["first_bad_seq"], 1)
        with self.assertRaises(ScheduleError):
            self.append(3)
        code, out, _ = run_cli("reconcile", "2026-01-05", "--station", str(self.station), "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("BROKEN", out)

    def test_unknown_item_hash_is_refused_unless_unscheduled(self) -> None:
        with self.assertRaises(ScheduleError):
            asrun.append_entry(self.out, self.log, "f" * 64, 1, 2)
        e = asrun.append_entry(self.out, self.log, None, 10, 20, label="live announcement", date="2026-01-05")
        self.assertIsNone(e["deviation_s"])

    def test_times_need_an_offset(self) -> None:
        self.assertEqual(asrun.parse_time("2026-01-05T00:00:00Z"), self.day["start"])
        with self.assertRaises(ScheduleError):
            asrun.parse_time("2026-01-05T00:00:00")

    def test_reconcile_counts(self) -> None:
        self.append(0, 0)  # on time
        self.append(1, 30)  # late
        self.append(2, -30)  # early
        # item 3 never logged: missed
        self.append(4, 2)  # within tolerance
        self.append(4, 2)  # duplicate of an item already logged: extra
        asrun.append_entry(self.out, self.log, None, 5, 9, label="unlisted spot", date="2026-01-05")  # extra
        asrun.append_entry(self.out, self.log, None, 5, 9, label="other day", date="2026-01-06")  # other date
        rec = asrun.reconcile(self.out, self.log, "2026-01-05")
        n = len(self.day["items"])
        self.assertEqual(
            rec["counts"],
            {"scheduled": n, "on_time": 2, "late": 1, "early": 1, "missed": n - 4, "extra": 2},
        )
        self.assertEqual(rec["late"][0]["deviation_s"], 30)
        self.assertEqual(rec["missed"][0]["i"], 3)
        self.assertTrue(rec["asrun"]["chain"]["ok"])
        self.assertEqual(rec["asrun"]["entries_for_date"], 6)

    def test_reconcile_json_cli(self) -> None:
        self.append(0, 0)
        code, out, err = run_cli(
            "reconcile", "2026-01-05", "--station", str(self.station), "--out", str(self.out), "--json"
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["counts"]["on_time"], 1)
        self.assertEqual(data["asrun"]["chain"]["ok"], True)

    def test_append_cli(self) -> None:
        it = self.day["items"][0]
        code, out, err = run_cli(
            "asrun",
            "append",
            "--out",
            str(self.out),
            "--item",
            it["h"],
            "--start",
            str(it["t"] + 1),
            "--end",
            str(it["t"] + 1 + it["d"]),
        )
        self.assertEqual(code, 0, err)
        self.assertIn("deviation 1s", out)
        code, _, err = run_cli("asrun", "append", "--out", str(self.out), "--start", "1", "--end", "2")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()

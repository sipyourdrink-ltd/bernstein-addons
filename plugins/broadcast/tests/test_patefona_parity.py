from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from _support import run_cli

from bernstein_broadcast.schedule import (
    ScheduleError,
    audit_schedule,
    compile_days,
    load_inputs,
    read_day,
    verify_schedule,
)


class PatefonaParityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="broadcast-parity-")
        self.root = Path(self._tmp.name).resolve()
        self.st_dir = self.root / "station"
        self.st_dir.mkdir()
        self.addCleanup(self._tmp.cleanup)

        items = {
            "w1": {
                "title": "Clair de Lune (1922)",
                "duration_s": 140,
                "creator": "Debussy",
                "collection": "Suite",
                "origin": "archival",
                "rights_scope": "world",
                "lufs": -18.0,
                "lra": 9.0,
                "outro_type": "long_fade",
                "fade_start": 130.0,
            },
            "w2": {
                "title": "Nocturne Op. 9 (1924)",
                "duration_s": 160,
                "creator": "Chopin",
                "collection": "Nocturnes",
                "origin": "archival",
                "rights_scope": "world",
                "lufs": -19.5,
                "lra": 10.5,
                "outro_type": "short_fade",
                "fade_start": 157.5,
            },
            "w3": {
                "title": "Berceuse in D-Flat (1925)",
                "duration_s": 120,
                "creator": "Faure",
                "collection": "Cradle",
                "origin": "archival",
                "rights_scope": "world",
                "lufs": -20.0,
                "lra": 8.0,
                "outro_type": "cold",
                "fade_start": 119.5,
            },
            "march_loud": {
                "title": "Military Brass Band March (1921)",
                "duration_s": 130,
                "creator": "Sousa",
                "collection": "Parade",
                "origin": "archival",
                "rights_scope": "world",
                "lufs": -12.0,
                "lra": 18.0,
            },
            "eu_only": {
                "title": "Serenade for Strings (1951)",
                "duration_s": 150,
                "creator": "Elgar",
                "collection": "Strings",
                "origin": "archival",
                "rights_scope": "eu",
                "lufs": -17.5,
                "lra": 11.0,
            },
        }
        catalog = {
            "items": items,
            "pools": {
                "night_pool": ["w1", "w2", "w3", "march_loud", "eu_only"],
                "day_pool": ["w1", "w2", "w3", "march_loud", "eu_only"],
            },
        }
        jingles = {
            "jingles": [
                {
                    "id": "id-main",
                    "kind": "station_id",
                    "duration_s": 5.4,
                    "origin": "ai_generated",
                    "disclosure": "Synthetic station announcer",
                },
                {"id": "sw-1", "kind": "sweeper", "duration_s": 3.8, "origin": "synthetic"},
                {"id": "ln-1", "kind": "liner", "duration_s": 4.2, "origin": "synthetic"},
            ]
        }
        time_marks = {
            "marks": [
                {"id": "time:hour", "kind": "time_hour", "dur": 0.6, "origin": "synthetic"},
                {"id": "time:half", "kind": "time_half", "dur": 10.5, "origin": "synthetic"},
                {"id": "time:tick", "kind": "time_tick", "dur": 33.0, "lead_s": 3.0, "origin": "synthetic"},
                {"id": "time:tick_hour", "kind": "time_tick_hour", "dur": 37.0, "lead_s": 7.0, "origin": "synthetic"},
            ]
        }
        station = {
            "station": "patefona-radio",
            "tz": "Europe/Moscow",
            "epoch": "2026-11-29",
            "catalog": "catalog.json",
            "jingles": "jingles.json",
            "select": {"mode": "weighted", "age_pow": 2, "hour": "hard", "daypart": 30.0},
            "rules": {
                "item_rest_min": 60,
                "collection_rest_slots": 1,
                "creator_rest_slots": 1,
                "jingle_rest_min": 15,
                "min_item_s": 40,
                "max_item_s": 600,
                "top_of_hour": True,
                "imaging_gap_s": 480,
                "imaging_min_gap_s": 180,
            },
            "xfade": {
                "item_item": 1.5,
                "item_jingle": 1.0,
                "jingle_item": 0.625,
                "item_tick": 1.5,
                "default": 0.5,
                "outro": True,
            },
            "time_marks": {
                "every_s": 1800,
                "manifest": "time.json",
                "gaps": [15, 45, 90],
                "min_left_s": 130,
                "late_s": 2,
            },
            "clocks": {
                "standard": ["station_id", "item", "item", "sweeper", "item", "liner", "item"],
                "nocturne_clock": ["station_id", "item", "item", "sweeper", "item"],
            },
            "programs": {
                "sleep": {
                    "pools": ["night_pool"],
                    "clock": "nocturne_clock",
                    "night_guard": "nocturne",
                    "wide": {"share": 0.3, "pools": ["*"], "epoch": 20},
                },
                "daytime": {
                    "pools": ["day_pool"],
                    "clock": "standard",
                    "max_item_s": 480,
                    "wide": {"share": "auto", "pools": ["*"], "max": 0.4, "epoch": 20},
                },
            },
            "grid": [
                {"days": "*", "from": "00:00", "to": "06:00", "program": "sleep"},
                {"days": "*", "from": "06:00", "to": "24:00", "program": "daytime"},
            ],
        }
        (self.st_dir / "catalog.json").write_text(json.dumps(catalog, indent=2), encoding="utf-8")
        (self.st_dir / "jingles.json").write_text(json.dumps(jingles, indent=2), encoding="utf-8")
        (self.st_dir / "time.json").write_text(json.dumps(time_marks, indent=2), encoding="utf-8")
        self.station_path = self.st_dir / "station.json"
        self.station_path.write_text(json.dumps(station, indent=2), encoding="utf-8")

    def test_weighted_xfade_timemarks_nocturne_and_rights_scope(self) -> None:
        out_eu = self.root / "sched-eu"
        out_world = self.root / "sched-world"

        inp_eu = load_inputs(self.station_path, rights_scope="all")
        inp_world = load_inputs(self.station_path, rights_scope="world")
        compile_days(inp_eu, out_eu, date(2026, 11, 29), 2)
        compile_days(inp_world, out_world, date(2026, 11, 29), 2)

        problems_eu, checked_eu = verify_schedule(inp_eu, out_eu)
        problems_w, checked_w = verify_schedule(inp_world, out_world)
        self.assertEqual((problems_eu, checked_eu), ([], 2))
        self.assertEqual((problems_w, checked_w), ([], 2))

        day_eu = read_day(out_eu, "2026-11-29")
        day_world = read_day(out_world, "2026-11-29")

        # 1. `world` scope excludes `eu_only`, while `all` admits it
        eu_refs = {it["ref"] for it in day_eu["items"] if it["k"] == "item"}
        world_refs = {it["ref"] for it in day_world["items"] if it["k"] == "item"}
        self.assertIn("eu_only", eu_refs)
        self.assertNotIn("eu_only", world_refs)

        # 2. `nocturne` night_guard blocks `march_loud` during 00:00-06:00
        sleep_refs = {it["ref"] for it in day_eu["items"] if it["p"] == "sleep" and it["k"] == "item"}
        self.assertNotIn("march_loud", sleep_refs)

        # 3. Crossfades sit on 1/16 s binary fractions and `time_hour` / `time_half` bells fire on exact marks
        overlaps = [it["x"] for it in day_eu["items"] if "x" in it]
        self.assertTrue(len(overlaps) > 10)
        for x in overlaps:
            self.assertEqual(float(x) * 16, int(float(x) * 16))
        bells = [it for it in day_eu["items"] if it.get("jk") in ("time_hour", "time_half")]
        self.assertGreaterEqual(len(bells), 20)
        for b in bells:
            dt = datetime.fromtimestamp(b["t"], inp_eu.tz)
            self.assertIn(dt.minute, (0, 30))
            self.assertEqual(dt.second, 0)

        # 4. Habitual-listener audit runs cleanly via Python and CLI
        rep = audit_schedule(inp_eu, out_eu)
        self.assertEqual(rep["days"], 2)
        code, out_txt, err = run_cli("audit", "--station", str(self.station_path), "--out", str(out_eu))
        self.assertEqual(code, 0, err)
        self.assertIn("audit patefona-radio", out_txt)

    def test_time_mark_requires_explicit_origin(self) -> None:
        manifest = self.st_dir / "time.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        del data["marks"][0]["origin"]
        manifest.write_text(json.dumps(data), encoding="utf-8")

        with self.assertRaisesRegex(ScheduleError, "time:hour.*origin"):
            load_inputs(self.station_path)

    def test_path_traversal_in_station_manifest_is_refused(self) -> None:
        bad = json.loads(self.station_path.read_text(encoding="utf-8"))
        bad["catalog"] = "../outside.json"
        bad_path = self.st_dir / "bad-station.json"
        bad_path.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ScheduleError) as ctx:
            load_inputs(bad_path)
        self.assertIn("must stay within", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

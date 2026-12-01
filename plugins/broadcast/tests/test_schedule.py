from __future__ import annotations

import json
import unittest
from datetime import date, datetime

from _support import WorkspaceCase, run_cli

from bernstein_broadcast.demo import EXAMPLE_FILES, example_text, write_example
from bernstein_broadcast.schedule import (
    MAX_REPLAY_DAYS,
    ScheduleError,
    build_day,
    canon,
    day_bounds,
    fresh_state,
    genesis,
    load_inputs,
    pick_item,
    program_at,
    replay,
    sha,
    verify_chain,
    verify_schedule,
)


class DeterminismTests(WorkspaceCase):
    def test_byte_identical_across_runs_and_directories(self) -> None:
        self.compile()
        first = {p.name: p.read_bytes() for p in sorted(self.out.iterdir())}
        self.compile()  # same directory again
        self.assertEqual(first, {p.name: p.read_bytes() for p in sorted(self.out.iterdir())})
        other = self.root / "elsewhere"
        other.mkdir()
        station2 = write_example(other / "copy")
        code, _, err = run_cli("compile", "--station", str(station2), "--out", str(other / "sched"), "--days", "2")
        self.assertEqual(code, 0, err)
        second = {p.name: p.read_bytes() for p in sorted((other / "sched").iterdir())}
        self.assertEqual(first, second)

    def test_chain_links_items_days_and_genesis(self) -> None:
        inp = load_inputs(self.station)
        days = list(replay(inp, date(2026, 1, 7)))
        self.assertEqual(days[0]["prev_head"], genesis(inp))
        for a, b in zip(days, days[1:], strict=False):
            self.assertEqual(b["prev_head"], a["head"])
            self.assertEqual(b["start"], a["end"])
        for d in days:
            self.assertIsNone(verify_chain(d))
        # the genesis binds the inputs and the epoch
        changed = load_inputs(self.station)
        changed.hashes["catalog"] = "0" * 64
        self.assertNotEqual(genesis(changed), genesis(inp))
        changed = load_inputs(self.station)
        changed.station["epoch"] = "2026-01-06"
        self.assertNotEqual(genesis(changed), genesis(inp))

    def test_examples_match_the_package_constants(self) -> None:
        from pathlib import Path

        examples = Path(__file__).resolve().parents[1] / "examples"
        for name in EXAMPLE_FILES:
            self.assertEqual((examples / name).read_text(encoding="utf-8"), example_text(name), name)


class VerifyTests(WorkspaceCase):
    def test_verify_passes_on_fresh_output(self) -> None:
        self.compile()
        code, out, _ = run_cli("verify", "--station", str(self.station), "--out", str(self.out))
        self.assertEqual(code, 0, out)
        self.assertIn("verified: 2 day files", out)

    def test_tampered_item_breaks_verify_at_that_item(self) -> None:
        self.compile()
        path = self.out / "2026-01-06.json"
        self.edit_json(path, lambda d: d["items"][5].update(ref="a01"))
        inp = load_inputs(self.station)
        problems, _ = verify_schedule(inp, self.out)
        self.assertTrue(problems[0].startswith("2026-01-06: item 5 "), problems[0])
        code, out, _ = run_cli("verify", "--station", str(self.station), "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("2026-01-06: item 5 ", out)
        self.assertIn("file chain: item 5 hash mismatch", out)

    def test_forged_chain_is_still_caught_by_recompute(self) -> None:
        self.compile()
        path = self.out / "2026-01-05.json"
        day = json.loads(path.read_text(encoding="utf-8"))
        h = day["prev_head"]
        day["items"][3]["origin"] = "forged"
        for it in day["items"]:
            h = sha(h + canon({k: v for k, v in it.items() if k != "h"}))
            it["h"] = h
        day["head"] = h
        path.write_text(canon(day) + "\n", encoding="utf-8")
        problems, _ = verify_schedule(load_inputs(self.station), self.out)
        self.assertTrue(problems[0].startswith("2026-01-05: item"), problems[0])

    def test_changed_input_fails_verify(self) -> None:
        self.compile()
        self.edit_json(self.root / "station" / "catalog.json", lambda c: c["items"]["a01"].update(duration_s=96))
        code, out, _ = run_cli("verify", "--station", str(self.station), "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("header field 'inputs'", out)

    def test_unlisted_and_missing_files(self) -> None:
        self.compile()
        (self.out / "2026-01-06.json").unlink()
        problems, _ = verify_schedule(load_inputs(self.station), self.out)
        self.assertIn("2026-01-06: day file missing", problems)


class BoundaryTests(WorkspaceCase):
    def test_items_are_contiguous_and_never_cut(self) -> None:
        inp = load_inputs(self.station)
        for d in replay(inp, date(2026, 1, 7)):
            for a, b in zip(d["items"], d["items"][1:], strict=False):
                self.assertEqual(a["t"] + a["d"], b["t"])
            for it in d["items"]:
                if it["k"] == "item":
                    self.assertEqual(it["d"], inp.items[it["ref"]]["duration_s"])
        days = list(replay(inp, date(2026, 1, 7)))
        for a, b in zip(days, days[1:], strict=False):
            self.assertEqual(a["items"][-1]["t"] + a["items"][-1]["d"], b["items"][0]["t"])

    def test_boundaries_are_soft(self) -> None:
        inp = load_inputs(self.station)
        days = list(replay(inp, date(2026, 1, 6)))
        items = [it for d in days for it in d["items"]]
        for prev, it in zip(items, items[1:], strict=False):
            if it["k"] == "jingle" and it["jk"] == "program_intro":
                # the program changed only after the running item ended
                self.assertNotEqual(program_at(inp, datetime.fromtimestamp(prev["t"], inp.tz)), it["p"])
                self.assertEqual(program_at(inp, datetime.fromtimestamp(it["t"], inp.tz)), it["p"])
        # day end: the last item of a day starts before local midnight and may end after it
        for d in days:
            _, midnight = day_bounds(inp, date.fromisoformat(d["date"]))
            self.assertLess(d["items"][-1]["t"], midnight)
            self.assertGreaterEqual(d["end"], midnight)

    def test_every_hour_gets_an_id(self) -> None:
        inp = load_inputs(self.station)
        for d in list(replay(inp, date(2026, 1, 6))):
            hours = {
                datetime.fromtimestamp(it["t"], inp.tz).hour
                for it in d["items"]
                if it["k"] == "jingle" and it["jk"] in ("station_id", "program_intro")
            }
            self.assertEqual(len(hours), 24, d["date"])

    def test_date_override_wins(self) -> None:
        inp = load_inputs(self.station)
        inp.station["grid"].append({"dates": ["2026-12-31"], "from": "23:00", "to": "24:00", "program": "morning"})
        self.assertEqual(program_at(inp, datetime(2026, 12, 31, 23, 30, tzinfo=inp.tz)), "morning")


class RelaxationTests(WorkspaceCase):
    def test_relaxation_is_recorded_on_the_item_and_hashed(self) -> None:
        inp = load_inputs(self.station)
        start = datetime(2026, 1, 5, tzinfo=inp.tz)
        t = int(start.timestamp())
        st = fresh_state()
        st["program"], st["hour"], st["clock_pos"] = "night", 0, 1  # next slot is an item
        for ident in inp.items:
            st["last"]["i:" + ident] = t - 1  # everything just played
        day = build_day(inp, date(2026, 1, 5), st, genesis(inp), t)
        first = day["items"][0]
        self.assertEqual(first["k"], "item")
        self.assertEqual(first["relaxed"], ["item_rest"])
        self.assertIsNone(verify_chain(day))
        tampered = json.loads(canon(day))
        del tampered["items"][0]["relaxed"]
        self.assertIsNotNone(verify_chain(tampered))

    def test_relaxation_order_is_fixed_and_least_severe_first(self) -> None:
        inp = load_inputs(self.station)
        program = inp.station["programs"]["morning"]
        t = 10**9
        # all items rested, but every creator and collection is "recent": nothing passes until relaxed
        st = fresh_state()
        st["recent_creators"] = ["Quartet North", "Maple Duo", "Ivy Trio"]
        st["recent_collections"] = ["Coast", "Rail"]
        inp.station["rules"]["creator_rest_slots"] = 2
        inp.station["rules"]["collection_rest_slots"] = 1
        ident, relaxed = pick_item(inp, st, program, t, "seed")
        self.assertIn(ident, inp.pools["coast_rail"])
        self.assertIn(relaxed, ([], ["creator"], ["collection"], ["creator", "collection"]))

    def test_rules_scale_to_pool_size(self) -> None:
        inp = load_inputs(self.station)
        inp.station["programs"]["solo"] = {"pools": ["solo"], "clock": "standard"}
        inp.catalog["pools"]["solo"] = ["a01"]
        program = inp.station["programs"]["solo"]
        st = fresh_state()
        st["last"]["i:a01"] = 10**9 - 1
        ident, relaxed = pick_item(inp, st, program, 10**9 + 100, "s")
        # one item cannot rest for item_rest_min; the rest shrinks to 70% of the pool duration
        self.assertEqual((ident, relaxed), ("a01", []))


class DisclosureTests(WorkspaceCase):
    def test_ai_generated_catalog_item_without_disclosure_is_refused(self) -> None:
        self.edit_json(self.root / "station" / "catalog.json", lambda c: c["items"]["g01"].update(disclosure="  "))
        code, _, err = run_cli("compile", "--station", str(self.station), "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("'g01'", err)
        self.assertIn("disclosure", err)
        self.assertFalse(self.out.exists())

    def test_ai_generated_jingle_without_disclosure_is_refused(self) -> None:
        def drop(m) -> None:
            for j in m["jingles"]:
                j.pop("disclosure", None)

        self.edit_json(self.root / "station" / "jingles.json", drop)
        with self.assertRaises(ScheduleError) as ctx:
            load_inputs(self.station)
        self.assertIn("'id-b'", str(ctx.exception))

    def test_unknown_origin_is_refused(self) -> None:
        self.edit_json(self.root / "station" / "catalog.json", lambda c: c["items"]["a01"].update(origin="found"))
        with self.assertRaises(ScheduleError) as ctx:
            load_inputs(self.station)
        self.assertIn("'a01'", str(ctx.exception))

    def test_every_scheduled_item_records_origin_and_disclosure(self) -> None:
        inp = load_inputs(self.station)
        days = list(replay(inp, date(2026, 1, 5)))
        seen = set()
        for it in days[0]["items"]:
            self.assertIn(it["origin"], ("archival", "synthetic", "ai_generated"))
            if it["origin"] == "ai_generated":
                self.assertTrue(it["disclosure"].strip())
            seen.add(it["origin"])
        self.assertEqual(seen, {"archival", "synthetic", "ai_generated"})


class CliTests(WorkspaceCase):
    def test_now_and_explain(self) -> None:
        self.compile(1)
        code, out, err = run_cli(
            "now", "--station", str(self.station), "--out", str(self.out), "--at", "2026-01-05T12:00:00Z"
        )
        self.assertEqual(code, 0, err)
        self.assertIn("2026-01-05", out)
        code, out, _ = run_cli(
            "explain", "2026-01-05", "--station", str(self.station), "--out", str(self.out), "--limit", "5"
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 5)

    def test_compile_from_a_later_date_replays_from_the_epoch(self) -> None:
        self.compile(3)
        full = (self.out / "2026-01-07.json").read_bytes()
        other = self.root / "later"
        code, _, err = run_cli(
            "compile", "--station", str(self.station), "--out", str(other), "--from", "2026-01-07", "--days", "1"
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(full, (other / "2026-01-07.json").read_bytes())
        code, _, err = run_cli("compile", "--station", str(self.station), "--out", str(other), "--from", "2025-01-01")
        self.assertEqual(code, 2)

    def test_demo_exits_zero(self) -> None:
        code, _, err = run_cli("demo")
        self.assertEqual(code, 0, err)

    def test_replay_cap_refuses_unbounded_future_dates(self) -> None:
        inp = load_inputs(self.station)
        with self.assertRaises(ScheduleError) as ctx:
            list(replay(inp, date(2028, 6, 1)))
        self.assertIn(str(MAX_REPLAY_DAYS), str(ctx.exception))

        code, _, err = run_cli(
            "compile",
            "--station",
            str(self.station),
            "--out",
            str(self.out),
            "--days",
            str(MAX_REPLAY_DAYS + 1),
        )
        self.assertEqual(code, 2)
        self.assertIn("exceeds maximum", err)


if __name__ == "__main__":
    unittest.main()

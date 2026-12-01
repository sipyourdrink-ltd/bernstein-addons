"""Demo and the example station (also written to ``examples/``). Runs offline in a temporary directory."""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from bernstein_broadcast import asrun, attest
from bernstein_broadcast.schedule import ScheduleError, compile_days, load_inputs, read_day, verify_schedule


def _item(
    title: str,
    dur: int,
    creator: str,
    collection: str,
    origin: str = "archival",
    disclosure: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "title": title,
        "duration_s": dur,
        "creator": creator,
        "collection": collection,
        "origin": origin,
    }
    if disclosure:
        out["disclosure"] = disclosure
    return out


EXAMPLE_CATALOG: dict[str, Any] = {
    "items": {
        "a01": _item("Harbor Lights", 95, "Quartet North", "Coast"),
        "a02": _item("Salt Wind", 120, "Quartet North", "Coast"),
        "a03": _item("Low Tide Waltz", 140, "Maple Duo", "Coast"),
        "a04": _item("Station Clock", 80, "Maple Duo", "Rail"),
        "a05": _item("Night Freight", 160, "Ivy Trio", "Rail"),
        "a06": _item("Signal Green", 110, "Ivy Trio", "Rail"),
        "b01": _item("Paper Boats", 100, "Orchard Band", "Garden"),
        "b02": _item("Late Frost", 130, "Orchard Band", "Garden"),
        "b03": _item("Thread and Needle", 90, "Lark Ensemble", "Garden"),
        "b04": _item("Empty Square", 150, "Lark Ensemble", "Town"),
        "b05": _item("Window Light", 105, "Quartet North", "Town"),
        "s01": _item("Generated Interlude One", 75, "synthetic-engine", "Interludes", "synthetic"),
        "s02": _item("Generated Interlude Two", 85, "synthetic-engine", "Interludes", "synthetic"),
        "g01": _item(
            "Voice Memo Reading",
            115,
            "voice-model",
            "Readings",
            "ai_generated",
            "Read aloud by a synthetic voice; text by the station",
        ),
    },
    "pools": {
        "coast_rail": ["a01", "a02", "a03", "a04", "a05", "a06"],
        "garden_town": ["b01", "b02", "b03", "b04", "b05"],
        "interludes": ["s01", "s02", "g01"],
    },
}

EXAMPLE_JINGLES: dict[str, Any] = {
    "jingles": [
        {"id": "id-a", "kind": "station_id", "duration_s": 5, "origin": "archival"},
        {
            "id": "id-b",
            "kind": "station_id",
            "duration_s": 6,
            "origin": "ai_generated",
            "disclosure": "Announcer voice is synthetic",
        },
        {"id": "sw-a", "kind": "sweeper", "duration_s": 4, "origin": "synthetic"},
        {"id": "intro-night", "kind": "program_intro", "duration_s": 8, "origin": "synthetic", "program": "night"},
    ]
}

EXAMPLE_STATION: dict[str, Any] = {
    "station": "example-station",
    "tz": "UTC",
    "epoch": "2026-01-05",
    "catalog": "catalog.json",
    "jingles": "jingles.json",
    "rules": {
        "item_rest_min": 30,
        "collection_rest_slots": 1,
        "creator_rest_slots": 1,
        "jingle_rest_min": 10,
        "min_item_s": 30,
        "max_item_s": 600,
        "top_of_hour": True,
    },
    "clocks": {
        "standard": ["station_id", "item", "item", "sweeper", "item", "item", "liner", "item"],
        "quiet": ["station_id", "item", "item", "item", "sweeper", "item"],
    },
    "programs": {
        "morning": {"pools": ["coast_rail"], "clock": "standard"},
        "day": {"pools": ["coast_rail", "garden_town", "interludes"], "clock": "standard"},
        "night": {"pools": ["garden_town", "interludes"], "clock": "quiet"},
    },
    "grid": [
        {"days": "*", "from": "00:00", "to": "06:00", "program": "night"},
        {"days": "*", "from": "06:00", "to": "12:00", "program": "morning"},
        {"days": "*", "from": "12:00", "to": "24:00", "program": "day"},
        {"days": ["sat", "sun"], "from": "06:00", "to": "12:00", "program": "day"},
    ],
}

EXAMPLE_FILES = {
    "station.json": EXAMPLE_STATION,
    "catalog.json": EXAMPLE_CATALOG,
    "jingles.json": EXAMPLE_JINGLES,
}


def example_text(name: str) -> str:
    return json.dumps(EXAMPLE_FILES[name], indent=2, ensure_ascii=False) + "\n"


def write_example(directory: Path) -> Path:
    """Write the example station, catalog and jingle manifest; return the station path."""
    directory.mkdir(parents=True, exist_ok=True)
    for name in EXAMPLE_FILES:
        (directory / name).write_text(example_text(name), encoding="utf-8")
    return directory / "station.json"


def run_demo(out=None) -> int:
    def say(msg: str) -> None:
        print(msg, file=out or sys.stdout)

    with tempfile.TemporaryDirectory(prefix="broadcast-demo-") as tmp:
        root = Path(tmp)
        station = write_example(root / "station")
        sched = root / "schedule"
        inp = load_inputs(station)
        days = compile_days(inp, sched, date.fromisoformat(inp.station["epoch"]), 2)
        n = sum(len(d["items"]) for d in days)
        say(f"1. compile 2 days from {days[0]['date']}: {n} items, head {days[-1]['head'][:16]}")
        problems, checked = verify_schedule(inp, sched)
        say(f"2. verify: {checked} day files, {len(problems)} problem(s)")
        if problems:
            return 1
        day = read_day(sched, days[0]["date"])
        ai = [it for it in day["items"] if it.get("origin") == "ai_generated"]
        all_labelled = all(it.get("disclosure") for it in ai)
        say(f"3. disclosure record: {len(ai)} ai_generated item(s) on {day['date']}, all labelled: {all_labelled}")
        log = sched / "asrun.jsonl"
        first, second = day["items"][0], day["items"][1]
        e1 = asrun.append_entry(sched, log, first["h"], first["t"] + 1, first["t"] + 1 + first["d"])
        e2 = asrun.append_entry(sched, log, second["h"], second["t"] + 40, second["t"] + 40 + second["d"])
        say(
            f"4. as-run: item 0 deviation {e1['deviation_s']}s, item 1 deviation {e2['deviation_s']}s, "
            f"chain head {e2['h'][:16]}"
        )
        rec = asrun.reconcile(sched, log, day["date"])
        c = rec["counts"]
        say(
            f"5. reconcile {day['date']}: scheduled {c['scheduled']}, on_time {c['on_time']}, late {c['late']}, "
            f"missed {c['missed']}, extra {c['extra']}; as-run chain ok={rec['asrun']['chain']['ok']}"
        )
        ok = (
            c["on_time"] == 1
            and c["late"] == 1
            and c["missed"] == c["scheduled"] - 2
            and c["extra"] == 0
            and rec["asrun"]["chain"]["ok"]
        )
        # 6. Sign a Bernstein run-receipt/v1 and verify offline (then prove tampered as-run fails)
        priv_key = root / "keys" / "station.pem"
        jwks_path = root / "keys" / "bernstein-keys.json"
        signer = attest.generate_keypair_files(priv_key, jwks_out=jwks_path, kid="demo-station-key")
        receipt_path = sched / "receipts" / f"{day['date']}.receipt.json"
        sealed = attest.attest_day(
            station_path=station, schedule_dir=sched, day_date=day["date"], signer=signer, output_path=receipt_path
        )
        verified = attest.verify_day_receipt(
            receipt_path, public_key_path=jwks_path, schedule_dir=sched, station_path=station
        )
        say(
            f"6. attest {day['date']}: receipt sha256={sealed.receipt_sha256[:16]} "
            f"offline verify={verified.status} (journal={verified.journal_events}, spine={verified.spine_entries})"
        )
        # Tamper one embedded journal slot_aired row and one on-disk as-run row -> both must fail closed
        tampered_doc = json.loads(receipt_path.read_text(encoding="utf-8"))
        tampered_doc["journal"]["events"][2]["deviation_ms"] = 999000
        tampered_receipt_check = attest.verify_day_receipt(
            json.dumps(tampered_doc, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            public_key_path=jwks_path,
        )
        log.write_text(log.read_text(encoding="utf-8").replace('"deviation_s":40', '"deviation_s":0'), encoding="utf-8")
        tampered_disk_check = attest.verify_day_receipt(
            receipt_path, public_key_path=jwks_path, schedule_dir=sched, station_path=station
        )
        tamper_caught = (not tampered_receipt_check.ok) and (not tampered_disk_check.ok)
        say(
            f"7. tamper check: edited receipt status={tampered_receipt_check.status} "
            f"(step={tampered_receipt_check.divergent_step}), edited asrun.jsonl status={tampered_disk_check.status}"
        )
        # 8. A second compile in another directory must be byte identical
        again = root / "again"
        compile_days(inp, again, date.fromisoformat(inp.station["epoch"]), 2)
        same = all(
            (sched / f).read_bytes() == (again / f).read_bytes()
            for f in ("index.json", f"{days[0]['date']}.json", f"{days[1]['date']}.json")
        )
        say(f"8. second compile in another directory: byte identical = {same}")
        if not (ok and verified.ok and tamper_caught and same):
            say("a step did not behave as stated")
            return 1
        say("all steps behaved as stated")
    return 0


def main() -> int:
    try:
        return run_demo()
    except ScheduleError as exc:
        print(f"demo failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

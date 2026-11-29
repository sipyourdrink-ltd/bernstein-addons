"""Command line: bernstein-broadcast.

Exit codes: 0 success, 1 verification mismatch or a broken as-run chain, 2 refused input.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from bernstein_broadcast import asrun
from bernstein_broadcast.schedule import (
    ScheduleError,
    compile_days,
    describe,
    find_at,
    load_inputs,
    read_day,
    verify_schedule,
)


def _common() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--station", type=Path, default=Path("station.json"), help="station file (default: station.json)")
    p.add_argument("--out", type=Path, default=Path("schedule"), help="schedule directory (default: schedule)")
    return p


def _parser() -> argparse.ArgumentParser:
    common = _common()
    p = argparse.ArgumentParser(
        prog="bernstein-broadcast",
        description="Reproducible, hash-chained broadcast schedules with an as-run log.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("compile", parents=[common], help="compile day schedules")
    s.add_argument("--days", type=int, default=7, help="number of days (default 7)")
    s.add_argument("--from", dest="from_", help="first date YYYY-MM-DD (default: the station epoch)")
    sub.add_parser("verify", parents=[common], help="recompute everything and compare byte for byte")
    s = sub.add_parser("now", parents=[common], help="what is on air")
    s.add_argument("--at", help="ISO 8601 time with offset or epoch seconds (default: current time)")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("explain", parents=[common], help="print one day, one line per item")
    s.add_argument("date")
    s.add_argument("--limit", type=int, default=40)
    a = sub.add_parser("asrun", help="as-run log").add_subparsers(dest="asrun_cmd", required=True)
    s = a.add_parser("append", parents=[common], help="record what actually aired")
    s.add_argument("--item", help="scheduled item hash")
    s.add_argument("--start", required=True, help="actual start: epoch seconds or ISO 8601 with offset")
    s.add_argument("--end", required=True, help="actual end")
    s.add_argument("--unscheduled", action="store_true", help="record an item that is not in the schedule")
    s.add_argument("--label", help="description of an unscheduled item")
    s.add_argument("--date", help="schedule date of an unscheduled item")
    s.add_argument("--log", type=Path, help="as-run file (default: <out>/asrun.jsonl)")
    s = sub.add_parser("reconcile", parents=[common], help="compare a scheduled day with the as-run log")
    s.add_argument("date")
    s.add_argument("--tolerance-s", type=int, default=asrun.DEFAULT_TOLERANCE_S, help="start deviation counted as on time")
    s.add_argument("--log", type=Path)
    s.add_argument("--json", action="store_true")
    sub.add_parser("demo", help="compile, verify, log and reconcile the example station in a temporary directory")
    return p


def _compile(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station)
    start = date.fromisoformat(a.from_) if a.from_ else date.fromisoformat(inp.station["epoch"])
    days = compile_days(inp, a.out, start, a.days)
    n = sum(len(d["items"]) for d in days)
    relaxed = sum(1 for d in days for it in d["items"] if it.get("relaxed"))
    print(f"compiled {len(days)} days ({days[0]['date']}..{days[-1]['date']}), {n} items, {relaxed} with relaxed rules; head {days[-1]['head'][:16]}")
    return 0


def _verify(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station)
    problems, checked = verify_schedule(inp, a.out)
    for p in problems:
        print(f"MISMATCH {p}")
    if problems:
        print(f"FAILED: {len(problems)} problem(s), {checked} day files checked; first: {problems[0]}")
        return 1
    print(f"verified: {checked} day files match a fresh recompute from the epoch")
    return 0


def _now(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station)
    at = asrun.parse_time(a.at) if a.at else int(datetime.now(timezone.utc).timestamp())
    day, it = find_at(a.out, at)
    if it is None or day is None:
        raise ScheduleError("nothing scheduled at that time; run compile")
    if a.json:
        print(json.dumps({"date": day["date"], "offset_s": at - it["t"], "item": it}, sort_keys=True))
    else:
        print(day["date"], it["p"], f"+{at - it['t']}s/{it['d']}s", describe(inp, it), f"[origin: {it['origin']}]")
    return 0


def _explain(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station)
    day = read_day(a.out, a.date)
    for it in day["items"][: a.limit]:
        local = datetime.fromtimestamp(it["t"], inp.tz).strftime("%H:%M:%S")
        rel = f"  [relaxed: {','.join(it['relaxed'])}]" if it.get("relaxed") else ""
        tag = f"  [{it['origin']}" + (f": {it['disclosure']}" if it.get("disclosure") else "") + "]"
        print(f"{local} {it['p']:10} {it['d']:5}s {describe(inp, it)}{tag}{rel}")
    return 0


def _append(a: argparse.Namespace) -> int:
    if bool(a.item) == bool(a.unscheduled):
        raise ScheduleError("give either --item HASH or --unscheduled --label TEXT --date DATE")
    log = a.log or a.out / "asrun.jsonl"
    e = asrun.append_entry(
        a.out, log, a.item, asrun.parse_time(a.start), asrun.parse_time(a.end), label=a.label, date=a.date
    )
    dev = "n/a" if e["deviation_s"] is None else f"{e['deviation_s']}s"
    print(f"as-run entry {e['seq']}: {e['item'] or e['label']} deviation {dev}; chain head {e['h'][:16]}")
    return 0


def _reconcile(a: argparse.Namespace) -> int:
    rec = asrun.reconcile(a.out, a.log or a.out / "asrun.jsonl", a.date, a.tolerance_s)
    if a.json:
        print(json.dumps(rec, sort_keys=True, indent=2))
    else:
        c = rec["counts"]
        print(
            f"{rec['date']}: scheduled {c['scheduled']}, on_time {c['on_time']}, late {c['late']}, early {c['early']}, "
            f"missed {c['missed']}, extra {c['extra']}"
        )
        print(f"as-run chain: {'intact' if rec['asrun']['chain']['ok'] else 'BROKEN'} ({rec['asrun']['chain']['detail']})")
        for key in ("late", "early", "missed", "extra"):
            for row in rec[key][:10]:
                print(f"  {key}: {json.dumps(row, sort_keys=True)}")
    return 0 if rec["asrun"]["chain"]["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    try:
        if a.cmd == "demo":
            from bernstein_broadcast.demo import run_demo

            return run_demo()
        handler = {"compile": _compile, "verify": _verify, "now": _now, "explain": _explain, "reconcile": _reconcile}
        if a.cmd == "asrun":
            return _append(a)
        return handler[a.cmd](a)
    except (ScheduleError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

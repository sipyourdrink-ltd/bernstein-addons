"""As-run log: what actually aired, hash-chained, and reconciliation against the schedule.

One JSON object per line in ``asrun.jsonl``. Each entry's hash covers the previous entry
hash; the first entry chains from a value derived from the schedule's genesis hash, so a
log cannot be moved to a different schedule unnoticed.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from bernstein_broadcast.schedule import ScheduleError, canon, num, read_day, read_index, sha, verify_chain

ASRUN_SCHEMA = "broadcast.asrun/1"
DEFAULT_TOLERANCE_S = 5


def asrun_genesis(schedule_genesis: str) -> str:
    return sha(canon({"schema": ASRUN_SCHEMA, "schedule_genesis": schedule_genesis}))


def parse_time(text: str) -> int | float:
    """Epoch seconds (integer or binary-exact float) or ISO 8601 timestamp carrying an offset."""
    text = text.strip()
    if text.lstrip("-").isdigit():
        return int(text)
    try:
        val = float(text)
    except ValueError:
        val = None
    if val is not None:
        if not math.isfinite(val):
            raise ScheduleError(f"time {text!r} must be finite")
        return num(val)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ScheduleError(f"cannot parse time {text!r}; use epoch seconds or ISO 8601 with an offset") from exc
    if dt.tzinfo is None:
        raise ScheduleError(f"time {text!r} has no UTC offset")
    return num(dt.timestamp())


def read_entries(path: Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.is_file():
        return []
    entries = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ScheduleError(f"{path}: line {n} is not JSON ({exc})") from exc
        if not isinstance(row, dict):
            raise ScheduleError(f"{path}: line {n} is not a JSON object")
        entries.append(row)
    return entries


def chain_status(entries: list[dict[str, Any]], schedule_genesis: str) -> dict[str, Any]:
    """Recompute the chain. ``first_bad_seq`` names the first entry that does not verify."""
    h = asrun_genesis(schedule_genesis)
    for n, e in enumerate(entries):
        if not isinstance(e, dict) or "h" not in e:
            return {"ok": False, "entries": len(entries), "first_bad_seq": n, "detail": f"entry {n} has no hash"}
        body = {k: v for k, v in e.items() if k != "h"}
        h = sha(h + canon(body))
        if body.get("seq") != n:
            return {
                "ok": False,
                "entries": len(entries),
                "first_bad_seq": n,
                "detail": f"entry {n}: seq is {body.get('seq')!r}",
            }
        if h != e["h"]:
            return {"ok": False, "entries": len(entries), "first_bad_seq": n, "detail": f"entry {n}: hash mismatch"}
    return {"ok": True, "entries": len(entries), "first_bad_seq": None, "detail": "chain intact"}


def _scheduled_index(out: Path) -> dict[str, dict[str, Any]]:
    """Item hash -> {date, i, t, d, ref} over every day in the index."""
    found: dict[str, dict[str, Any]] = {}
    for d in read_index(out)["days"]:
        for it in read_day(out, d["date"])["items"]:
            found[it["h"]] = {"date": d["date"], "i": it["i"], "t": it["t"], "d": it["d"], "ref": it["ref"]}
    return found


def append_entry(
    out: Path,
    path: Path,
    item_hash: str | None,
    start: int | float,
    end: int | float,
    *,
    label: str | None = None,
    date: str | None = None,
) -> dict[str, Any]:
    """Append one entry. A scheduled item is named by its hash; an unscheduled one needs a label and a date."""
    if end < start:
        raise ScheduleError("actual end is before actual start")
    index = read_index(out)
    entries = read_entries(path)
    status = chain_status(entries, index["genesis"])
    if not status["ok"]:
        raise ScheduleError(f"as-run log is broken, refusing to append: {status['detail']}")
    start_n, end_n = num(float(start)), num(float(end))
    if item_hash:
        sched = _scheduled_index(out).get(item_hash)
        if sched is None:
            raise ScheduleError(
                f"item hash {item_hash} is not in the schedule; use --unscheduled --label --date for an extra item"
            )
        body: dict[str, Any] = {
            "seq": len(entries),
            "date": sched["date"],
            "item": item_hash,
            "label": None,
            "scheduled_start": sched["t"],
            "actual_start": start_n,
            "actual_end": end_n,
            "deviation_s": num(float(start_n) - float(sched["t"])),
        }
    else:
        if not label or not date:
            raise ScheduleError("an unscheduled entry needs a label and a date")
        body = {
            "seq": len(entries),
            "date": date,
            "item": None,
            "label": label,
            "scheduled_start": None,
            "actual_start": start_n,
            "actual_end": end_n,
            "deviation_s": None,
        }
    prev = entries[-1]["h"] if entries else asrun_genesis(index["genesis"])
    entry = dict(body, h=sha(prev + canon(body)))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(canon(entry) + "\n")
    return entry


def reconcile(out: Path, path: Path, day: str, tolerance_s: int | float = DEFAULT_TOLERANCE_S) -> dict[str, Any]:
    """Compare one scheduled day with the as-run entries for that date."""
    index = read_index(out)
    sched_day = read_day(out, day)
    chain_err = verify_chain(sched_day)
    entries = read_entries(path)
    chain = chain_status(entries, index["genesis"])
    mine = [e for e in entries if isinstance(e, dict) and e.get("date") == day]
    by_hash: dict[str, list[dict[str, Any]]] = {}
    extra: list[dict[str, Any]] = []
    scheduled = {it["h"]: it for it in sched_day["items"]}
    for e in mine:
        h = e.get("item")
        if h in scheduled:
            by_hash.setdefault(h, []).append(e)
        else:
            extra.append(
                {
                    "seq": e.get("seq"),
                    "item": h,
                    "label": e.get("label"),
                    "reason": "not in the schedule for this date",
                    "actual_start": e.get("actual_start"),
                }
            )
    missed, late, early = [], [], []
    on_time = 0
    for it in sched_day["items"]:
        got = by_hash.get(it["h"], [])
        ref = {"i": it["i"], "item": it["h"], "ref": it["ref"], "t": it["t"]}
        if not got:
            missed.append(ref)
            continue
        first = got[0]
        dev = num(float(first["actual_start"]) - float(it["t"]))
        if dev > tolerance_s:
            late.append(dict(ref, seq=first["seq"], deviation_s=dev))
        elif dev < -tolerance_s:
            early.append(dict(ref, seq=first["seq"], deviation_s=dev))
        else:
            on_time += 1
        for dup in got[1:]:
            extra.append(
                {
                    "seq": dup.get("seq"),
                    "item": it["h"],
                    "label": None,
                    "reason": "duplicate of an item already logged",
                    "actual_start": dup.get("actual_start"),
                }
            )
    return {
        "date": day,
        "tolerance_s": tolerance_s,
        "schedule": {
            "items": len(sched_day["items"]),
            "head": sched_day["head"],
            "chain": "intact" if chain_err is None else chain_err,
        },
        "asrun": {"entries_for_date": len(mine), "chain": chain},
        "counts": {
            "scheduled": len(sched_day["items"]),
            "on_time": on_time,
            "late": len(late),
            "early": len(early),
            "missed": len(missed),
            "extra": len(extra),
        },
        "missed": missed,
        "late": late,
        "early": early,
        "extra": extra,
    }

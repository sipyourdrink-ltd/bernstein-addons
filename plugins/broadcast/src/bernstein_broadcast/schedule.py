"""Schedule compiler and verifier.

The same station, catalog and jingle manifest always produce byte-identical day files.
Each item hash covers the previous item hash, each day head covers the previous day
head, and a genesis hash binds the three input hashes and the epoch. Nothing here reads
the clock or a random source.

Concepts
- grid: station-local time blocks mapped to a program; later rows override earlier ones;
  a row names weekdays ("mon".."sun" or "*") or exact dates ("2026-12-31").
- program: pools (pool keys, "*" = all) and a clock.
- clock: cyclic list of slot kinds: item, station_id, sweeper, liner, program_intro.
- rules: rest times and separation. When no candidate passes, rules relax in a fixed
  order and the item records which rules were relaxed.
- soft boundaries: a running item is never cut; a block boundary or the top of the hour
  is honoured after the running item ends.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA = "broadcast.schedule/1"
INDEX_SCHEMA = SCHEMA + "+index"
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
ORIGINS = ("archival", "synthetic", "ai_generated")
JINGLE_KINDS = ("station_id", "sweeper", "liner", "program_intro")
SLOT_KINDS = ("item",) + JINGLE_KINDS
# Duration of the built-in synthetic jingle used when the manifest has none of a kind.
SYNTH_DUR = {"station_id": 6, "sweeper": 4, "liner": 8, "program_intro": 7}
RULE_KEYS = (
    "item_rest_min",
    "collection_rest_slots",
    "creator_rest_slots",
    "jingle_rest_min",
    "min_item_s",
    "max_item_s",
    "top_of_hour",
)
# Tried in this order; the first set that leaves a candidate wins (least severe first).
RELAX_SETS: tuple[tuple[str, ...], ...] = (
    (),
    ("creator",),
    ("collection",),
    ("creator", "collection"),
    ("item_rest",),
    ("creator", "item_rest"),
    ("collection", "item_rest"),
    ("creator", "collection", "item_rest"),
)


class ScheduleError(Exception):
    """Inputs or files that the compiler or verifier refuses."""


def canon(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(s: str | bytes) -> str:
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()


# --------------------------------------------------------------------------- inputs


@dataclass
class Inputs:
    station: dict[str, Any]
    catalog: dict[str, Any]
    jingles: list[dict[str, Any]]
    hashes: dict[str, str]
    tz: ZoneInfo = field(init=False)

    def __post_init__(self) -> None:
        try:
            self.tz = ZoneInfo(self.station.get("tz", "UTC"))
        except Exception as exc:  # unknown key or missing tz database
            raise ScheduleError(f"station: unknown time zone {self.station.get('tz')!r}") from exc

    @property
    def items(self) -> dict[str, dict[str, Any]]:
        return self.catalog["items"]

    @property
    def pools(self) -> dict[str, list[str]]:
        return self.catalog["pools"]


def _read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ScheduleError(f"{what} not found: {path}") from exc
    except (OSError, ValueError) as exc:
        raise ScheduleError(f"{what} unreadable: {path}: {exc}") from exc


def load_inputs(station_path: Path) -> Inputs:
    """Read the station file and the catalog and jingle manifest it names, and validate all three."""
    station_path = Path(station_path)
    station = _read_json(station_path, "station file")
    if not isinstance(station, dict):
        raise ScheduleError("station file must hold a JSON object")
    for key in ("station", "epoch", "catalog"):
        if not isinstance(station.get(key), str) or not station[key]:
            raise ScheduleError(f"station: missing string field {key!r}")
    catalog = _read_json(station_path.parent / station["catalog"], "catalog")
    if not isinstance(catalog, dict):
        raise ScheduleError("catalog must hold a JSON object")
    jingles: list[dict[str, Any]] = []
    if station.get("jingles"):
        manifest = _read_json(station_path.parent / station["jingles"], "jingle manifest")
        jingles = manifest.get("jingles", []) if isinstance(manifest, dict) else []
    hashes = {
        "catalog": sha(canon(catalog)),
        "station": sha(canon(station)),
        "jingles": sha(canon(jingles)),
    }
    inp = Inputs(station, catalog, jingles, hashes)
    problems = input_problems(inp)
    if problems:
        raise ScheduleError("; ".join(problems))
    return inp


def disclosure_problems(items: dict[str, Any], jingles: list[Any]) -> list[str]:
    """Origin and disclosure rules for every catalog item and jingle. Each problem names one entry."""
    problems: list[str] = []

    def check(kind: str, ident: str, entry: Any) -> None:
        origin = entry.get("origin") if isinstance(entry, dict) else None
        if origin not in ORIGINS:
            problems.append(f"{kind} {ident!r}: origin must be one of {', '.join(ORIGINS)} (got {origin!r})")
        elif origin == "ai_generated":
            label = entry.get("disclosure")
            if not isinstance(label, str) or not label.strip():
                problems.append(f"{kind} {ident!r}: origin ai_generated requires a non-empty disclosure label")

    for ident in sorted(items):
        check("catalog item", ident, items[ident])
    for j in jingles:
        check("jingle", str(j.get("id")) if isinstance(j, dict) else "?", j)
    return problems


def input_problems(inp: Inputs) -> list[str]:
    """All reasons the inputs cannot be compiled, disclosure first."""
    st, cat = inp.station, inp.catalog
    items, pools = cat.get("items"), cat.get("pools")
    if not isinstance(items, dict) or not isinstance(pools, dict):
        return ["catalog: 'items' and 'pools' must be objects"]
    problems = disclosure_problems(items, inp.jingles)
    for ident, it in sorted(items.items()):
        dur = it.get("duration_s") if isinstance(it, dict) else None
        if not isinstance(dur, int) or isinstance(dur, bool) or dur <= 0:
            problems.append(f"catalog item {ident!r}: duration_s must be a positive integer")
    for key, ids in sorted(pools.items()):
        for ident in ids:
            if ident not in items:
                problems.append(f"pool {key!r}: unknown item {ident!r}")
    for j in inp.jingles:
        if not isinstance(j.get("id"), str) or not j.get("id"):
            problems.append("jingle without a string id")
        if j.get("kind") not in JINGLE_KINDS:
            problems.append(f"jingle {j.get('id')!r}: kind must be one of {', '.join(JINGLE_KINDS)}")
    try:
        date.fromisoformat(st["epoch"])
    except ValueError:
        problems.append(f"station: epoch {st['epoch']!r} is not a YYYY-MM-DD date")
    rules = st.get("rules")
    if not isinstance(rules, dict):
        problems.append("station: 'rules' must be an object")
    else:
        for key in RULE_KEYS:
            if key not in rules:
                problems.append(f"station rules: missing {key!r}")
    for cid, clock in sorted(st.get("clocks", {}).items()):
        if not clock or any(k not in SLOT_KINDS for k in clock):
            problems.append(f"clock {cid!r}: slots must be non-empty and drawn from {', '.join(SLOT_KINDS)}")
    for pid, prog in sorted(st.get("programs", {}).items()):
        if prog.get("clock") not in st.get("clocks", {}):
            problems.append(f"program {pid!r}: unknown clock {prog.get('clock')!r}")
        for key in prog.get("pools", []):
            if key != "*" and key not in pools:
                problems.append(f"program {pid!r}: unknown pool {key!r}")
    for n, row in enumerate(st.get("grid", [])):
        if row.get("program") not in st.get("programs", {}):
            problems.append(f"grid row {n}: unknown program {row.get('program')!r}")
    if not st.get("grid"):
        problems.append("station: 'grid' is empty")
    return problems


# --------------------------------------------------------------------------- state


def fresh_state() -> dict[str, Any]:
    return {
        "last": {},  # "i:<item>" / "j:<jingle>" -> last start (epoch s)
        "recent_collections": [],  # newest last
        "recent_creators": [],
        "clock_pos": 0,
        "program": None,
        "hour": None,  # station-local hour of the last top-of-hour ID
        "n": 0,  # global slot counter (tie-break seed)
    }


def genesis(inp: Inputs) -> str:
    return sha(
        canon({"schema": SCHEMA, "genesis": inp.station["station"], "epoch": inp.station["epoch"], "inputs": inp.hashes})
    )


# --------------------------------------------------------------------------- grid


def hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def program_at(inp: Inputs, local: datetime) -> str:
    minute = local.hour * 60 + local.minute
    wd = WEEKDAYS[local.weekday()]
    iso = local.date().isoformat()
    chosen = None
    for row in inp.station["grid"]:
        days = row.get("days")
        dates = row.get("dates")
        if dates is not None:
            if iso not in dates:
                continue
        elif days != "*" and wd not in (days or []):
            continue
        if hm(row["from"]) <= minute < hm(row["to"]):
            chosen = row["program"]
    if chosen is None:
        raise ScheduleError(f"grid has a hole at {local.isoformat()}")
    return chosen


# --------------------------------------------------------------------------- selection


def tiebreak(seed: str, ref: str) -> str:
    return sha(seed + "|" + ref)


def pool_ids(inp: Inputs, program: dict[str, Any]) -> list[str]:
    keys = program["pools"]
    if keys == ["*"]:
        keys = list(inp.pools)
    seen: set[str] = set()
    out: list[str] = []
    for k in keys:
        for ident in inp.pools.get(k, []):
            if ident not in seen:
                seen.add(ident)
                out.append(ident)
    return out


def pick_item(inp: Inputs, st: dict[str, Any], program: dict[str, Any], t: int, seed: str) -> tuple[str, list[str]]:
    rules = inp.station["rules"]
    cands = []
    for ident in pool_ids(inp, program):
        it = inp.items[ident]
        if not it.get("playable", True) or not (rules["min_item_s"] <= it["duration_s"] <= rules["max_item_s"]):
            continue
        cands.append(ident)
    if not cands:
        raise ScheduleError(f"program has no playable items within the duration limits: {program}")

    # Rules scale to the pool: a small pool cannot rest an item for 5 hours, and a pool with
    # one creator cannot separate creators. The effective values are part of the deterministic output.
    pool_dur = sum(inp.items[i]["duration_s"] for i in cands)
    item_rest = min(rules["item_rest_min"] * 60, int(pool_dur * 0.7))
    n_collections = len({inp.items[i].get("collection") for i in cands})
    n_creators = len({inp.items[i].get("creator") for i in cands})
    c_slots = rules["collection_rest_slots"] if n_collections > rules["collection_rest_slots"] + 1 else 0
    a_slots = rules["creator_rest_slots"] if n_creators > rules["creator_rest_slots"] + 1 else 0
    recent_collections = st["recent_collections"][-c_slots:] if c_slots else []
    recent_creators = st["recent_creators"][-a_slots:] if a_slots else []

    def passes(ident: str, relaxed: tuple[str, ...]) -> bool:
        it = inp.items[ident]
        last = st["last"].get("i:" + ident)
        if "item_rest" not in relaxed and last is not None and t - last < item_rest:
            return False
        if "collection" not in relaxed and it.get("collection") in recent_collections:
            return False
        if "creator" not in relaxed and it.get("creator") in recent_creators:
            return False
        return True

    ok: list[str] = []
    relaxed: tuple[str, ...] = ()
    for relaxed in RELAX_SETS:
        ok = [i for i in cands if passes(i, relaxed)]
        if ok:
            break
    # Least recently played first; never-played first of all; deterministic tie-break.
    ok.sort(key=lambda i: (st["last"].get("i:" + i, -1), tiebreak(seed, i)))
    return ok[0], list(relaxed)


def pick_jingle(inp: Inputs, st: dict[str, Any], kind: str, program_id: str, t: int, seed: str) -> dict[str, Any]:
    rules = inp.station["rules"]
    pool = [
        j
        for j in inp.jingles
        if j["kind"] == kind and (kind != "program_intro" or j.get("program") in (None, program_id))
    ]
    if not pool:
        return {"ref": f"synthetic:{kind}", "d": SYNTH_DUR[kind], "origin": "synthetic"}
    rest = rules["jingle_rest_min"] * 60
    fresh = [j for j in pool if t - st["last"].get("j:" + j["id"], -(10**12)) >= rest] or pool
    fresh.sort(key=lambda j: (st["last"].get("j:" + j["id"], -1), tiebreak(seed, j["id"])))
    j = fresh[0]
    out = {"ref": j["id"], "d": max(1, round(j.get("duration_s", SYNTH_DUR[kind]))), "origin": j["origin"]}
    if j.get("disclosure"):
        out["disclosure"] = j["disclosure"]
    return out


# --------------------------------------------------------------------------- day build


def day_bounds(inp: Inputs, d: date) -> tuple[int, int]:
    start = datetime.combine(d, time(0), inp.tz)
    end = datetime.combine(d + timedelta(days=1), time(0), inp.tz)
    return int(start.timestamp()), int(end.timestamp())


def build_day(inp: Inputs, d: date, st: dict[str, Any], prev_head: str, t: int) -> dict[str, Any]:
    """Fill items from t until the first item that starts at or after local midnight of d+1."""
    rules = inp.station["rules"]
    _, day_end = day_bounds(inp, d)
    items: list[dict[str, Any]] = []
    h = prev_head
    while t < day_end:
        local = datetime.fromtimestamp(t, inp.tz)
        pid = program_at(inp, local)
        program = inp.station["programs"][pid]
        clock = inp.station["clocks"][program["clock"]]
        seed = f"{inp.station['station']}|{st['n']}"
        if pid != st["program"]:
            kind = "program_intro"
            st["program"] = pid
            st["clock_pos"] = 0
            st["hour"] = local.hour  # the intro doubles as the hourly ID
        elif rules["top_of_hour"] and local.hour != st["hour"]:
            kind = "station_id"
            st["hour"] = local.hour
        else:
            kind = clock[st["clock_pos"] % len(clock)]
            st["clock_pos"] += 1
            if kind == "station_id":  # the hourly ID already covers the clock's own ID slot
                kind = clock[st["clock_pos"] % len(clock)]
                st["clock_pos"] += 1
        item: dict[str, Any] = {"t": t, "p": pid}
        if kind == "item":
            ident, relaxed = pick_item(inp, st, program, t, seed)
            cat = inp.items[ident]
            item.update(k="item", ref=ident, d=cat["duration_s"], origin=cat["origin"])
            if cat.get("disclosure"):
                item["disclosure"] = cat["disclosure"]
            if relaxed:
                item["relaxed"] = relaxed
            st["last"]["i:" + ident] = t
            if cat.get("collection"):
                st["recent_collections"] = (st["recent_collections"] + [cat["collection"]])[-8:]
            if cat.get("creator"):
                st["recent_creators"] = (st["recent_creators"] + [cat["creator"]])[-8:]
        else:
            j = pick_jingle(inp, st, kind, pid, t, seed)
            item.update(k="jingle", jk=kind, ref=j["ref"], d=j["d"], origin=j["origin"])
            if "disclosure" in j:
                item["disclosure"] = j["disclosure"]
            if not j["ref"].startswith("synthetic:"):
                st["last"]["j:" + j["ref"]] = t
        st["n"] += 1
        item["i"] = len(items)
        h = sha(h + canon(item))
        item["h"] = h
        items.append(item)
        t += item["d"]
    return {
        "schema": SCHEMA,
        "station": inp.station["station"],
        "date": d.isoformat(),
        "tz": inp.station.get("tz", "UTC"),
        "inputs": inp.hashes,
        "prev_head": prev_head,
        "start": items[0]["t"] if items else t,
        "end": t,
        "items": items,
        "head": h,
        "state": json.loads(canon(st)),
    }


def replay(inp: Inputs, until: date):
    """Yield day dicts from the epoch through `until`, inclusive."""
    d = date.fromisoformat(inp.station["epoch"])
    st, head = fresh_state(), genesis(inp)
    t, _ = day_bounds(inp, d)
    while d <= until:
        day = build_day(inp, d, st, head, t)
        st = json.loads(canon(day["state"]))
        head, t = day["head"], day["end"]
        yield day
        d += timedelta(days=1)


def day_text(day: dict[str, Any]) -> str:
    return canon(day) + "\n"


def index_for(inp: Inputs, days: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema": INDEX_SCHEMA,
        "station": inp.station["station"],
        "epoch": inp.station["epoch"],
        "genesis": genesis(inp),
        "inputs": inp.hashes,
        "days": [{"date": d["date"], "start": d["start"], "end": d["end"], "head": d["head"]} for d in days],
    }


def compile_days(inp: Inputs, out: Path, start: date, count: int) -> list[dict[str, Any]]:
    """Write `count` day files from `start` (replaying from the epoch) and the index."""
    if count < 1:
        raise ScheduleError("--days must be at least 1")
    epoch = date.fromisoformat(inp.station["epoch"])
    if start < epoch:
        raise ScheduleError(f"--from {start} is before the epoch {epoch}")
    last = start + timedelta(days=count - 1)
    out.mkdir(parents=True, exist_ok=True)
    kept = []
    for day in replay(inp, last):
        if date.fromisoformat(day["date"]) >= start:
            (out / f"{day['date']}.json").write_text(day_text(day), encoding="utf-8")
            kept.append(day)
    (out / "index.json").write_text(canon(index_for(inp, kept)) + "\n", encoding="utf-8")
    return kept


# --------------------------------------------------------------------------- verify


def verify_chain(day: dict[str, Any]) -> str | None:
    """Self-check of one day file: recompute each item hash from prev_head. None when intact."""
    h = day["prev_head"]
    for it in day["items"]:
        body = {k: v for k, v in it.items() if k != "h"}
        h = sha(h + canon(body))
        if h != it["h"]:
            return f"item {it['i']} hash mismatch"
    if h != day["head"]:
        return "head mismatch"
    return None


def first_difference(expected: dict[str, Any], actual: Any) -> str:
    """Name the first item (or header field) where a day file differs from a fresh recompute."""
    if not isinstance(actual, dict) or not isinstance(actual.get("items"), list):
        return "not a day file"
    for key in sorted(set(expected) | set(actual)):
        if key in ("items", "state", "head", "end"):
            continue
        if expected.get(key) != actual.get(key):
            return f"header field {key!r}: expected {expected.get(key)!r}, found {actual.get(key)!r}"
    exp_items, act_items = expected["items"], actual["items"]
    for n in range(max(len(exp_items), len(act_items))):
        if n >= len(act_items):
            return f"item {n} missing (file has {len(act_items)} items, expected {len(exp_items)})"
        if n >= len(exp_items):
            return f"item {n} unexpected (file has {len(act_items)} items, expected {len(exp_items)})"
        e, a = exp_items[n], act_items[n]
        if e != a:
            fields = sorted(k for k in set(e) | set(a) if e.get(k) != a.get(k))
            detail = ", ".join(f"{k}: expected {e.get(k)!r}, found {a.get(k)!r}" for k in fields if k != "h")
            return f"item {n} (expected hash {e['h'][:16]}): {detail or 'hash differs'}"
    for key in ("head", "end", "state"):
        if expected.get(key) != actual.get(key):
            return f"day field {key!r} differs"
    return "bytes differ from the canonical form (same content)"


def verify_schedule(inp: Inputs, out: Path) -> tuple[list[str], int]:
    """Recompute from the epoch and compare byte for byte. Returns (problems, day files checked).

    Problems are ordered by date; the first names the first differing item.
    """
    out = Path(out)
    index_path = out / "index.json"
    if not index_path.is_file():
        return [f"{index_path}: not found; run compile first"], 0
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
        listed = [d["date"] for d in index["days"]]
        last = max(date.fromisoformat(x) for x in listed)
    except (ValueError, KeyError, TypeError) as exc:
        return [f"index.json: unreadable or empty ({exc})"], 0
    problems: list[str] = []
    on_disk = {p.stem for p in out.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")}
    unlisted = sorted(on_disk - set(listed))
    expected_days = []
    checked = 0
    for day in replay(inp, last):
        if day["date"] not in listed:
            continue
        expected_days.append(day)
        f = out / f"{day['date']}.json"
        if not f.is_file():
            problems.append(f"{day['date']}: day file missing")
            continue
        checked += 1
        text = f.read_text(encoding="utf-8")
        if text == day_text(day):
            continue
        chain = None
        try:
            actual = json.loads(text)
            diff = first_difference(day, actual)
            if isinstance(actual.get("items"), list):
                chain = verify_chain(actual)
        except (ValueError, KeyError, TypeError) as exc:
            diff = f"unreadable ({exc})"
        note = f" [file chain: {chain}]" if chain else ""
        problems.append(f"{day['date']}: {diff}{note}")
    expected_index = canon(index_for(inp, expected_days)) + "\n"
    if index_path.read_text(encoding="utf-8") != expected_index:
        problems.append("index.json: differs from a fresh recompute (inputs changed or file edited)")
    problems.extend(f"{d}: day file is not listed in index.json" for d in unlisted)
    return problems, checked


# --------------------------------------------------------------------------- lookup


def read_index(out: Path) -> dict[str, Any]:
    p = Path(out) / "index.json"
    if not p.is_file():
        raise ScheduleError(f"{p}: not found; run compile first")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ScheduleError(f"{p}: unreadable ({exc})") from exc


def read_day(out: Path, day: str) -> dict[str, Any]:
    p = Path(out) / f"{day}.json"
    if not p.is_file():
        raise ScheduleError(f"{p}: not found")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ScheduleError(f"{p}: unreadable ({exc})") from exc


def find_at(out: Path, at: int) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    for d in read_index(out)["days"]:
        if d["start"] <= at < d["end"]:
            day = read_day(out, d["date"])
            for it in day["items"]:
                if it["t"] <= at < it["t"] + it["d"]:
                    return day, it
    return None, None


def describe(inp: Inputs, it: dict[str, Any]) -> str:
    if it["k"] == "item":
        title = str(inp.items.get(it["ref"], {}).get("title", it["ref"]))
        return f"item {it['ref']} {title[:70]}"
    return f"{it['jk']} {it['ref']}"

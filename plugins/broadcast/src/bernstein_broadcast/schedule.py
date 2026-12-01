"""Schedule compiler, habitual-listener auditor, and verifier.

The same station, catalog and jingle manifest always produce byte-identical day files.
Each item hash covers the previous item hash, each day head covers the previous day
head, and a genesis hash binds the input hashes and the epoch. Nothing here reads
the clock or a random source.

Concepts
- grid: station-local time blocks mapped to a program; later rows override earlier ones;
  a row names weekdays ("mon".."sun" or "*") or exact dates ("2026-12-31").
- program: pools (pool keys, "*" = all), a clock, optional wide/epoch tier, optional
  min_item_s/max_item_s overrides, and optional night_guard ("anti_jolt" | "nocturne").
- clock: cyclic list of slot kinds: item, station_id, sweeper, liner, program_intro.
- rules: rest times and separation. When no candidate passes, rules relax in a fixed
  order and the item records which rules were relaxed.
- selection: "lru" (default when "select" is absent, preserving byte-identical output
  for legacy stations) or "weighted" (key = -ln(u)/w with u = sha256(seed|id), age
  growth, hour separation, daypart rest, and 7/14-day burn).
- xfade (optional): 1/16 s binary-exact crossfades written into item "t", "x", "xf",
  with optional daypart-aware outro trimming ("outro": true).
- time_marks (optional): exact :00 / :30 bells with fitted lead-in clock ticks.
- rights_scope: "all" (default) or "world" (filters catalog items by rights_scope).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
from collections import defaultdict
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
IMAGING_KINDS = ("sweeper", "liner")
SLOT_KINDS = ("item",) + JINGLE_KINDS
TIME_MARK_KINDS = ("time_hour", "time_half", "time_tick", "time_tick_hour")
RIGHTS_SCOPES = ("all", "world")
NIGHT_GUARDS = ("anti_jolt", "nocturne")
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

MARK_EARLY_S = 0.5
HOUR_SEP_S = 3600
DAYPART_S = 5400
DAYPART_DAYS = 14
AGE_CAP_S = 7 * 86400
XFADE_Q = 16  # 1/16 s binary fractions -> exact IEEE-754 floats and byte-identical replays

SELECT_DEFAULTS: dict[str, Any] = {
    "mode": "weighted",
    "age_pow": 2,
    "hour": "hard",
    "hour_pen": 0.1,
    "burn7": 0.5,
    "burn14": 0.25,
    "daypart": 30.0,
}

YEAR_RE = re.compile(r"(?<!\d)(18[89]\d|19\d\d|20[0-2]\d)(?!\d)")
EPOCH_STEP = 10
EPOCH_MIN_N = 30
MONO_ERA_YEAR = 1930

NIGHT_HARD_DENY_RE = re.compile(
    r"\b("
    r"march(?:es|ing)?|\w*marsch|marcia|marche|марш|"
    r"(?:military|marine|navy|guards|regimental)\s+bands?|sousa|"
    r"hungarian\s+rhapsod\w*|rapsodie\s+hongroise|ungarische\s+rhapsod\w*|friska|"
    r"dies\s+irae|rex\s+tremend\w*|tuba\s+mirum|walk[uü]re|valkyrie|1812|"
    r"semper\s+fidelis|stars\s+and\s+stripes|washington\s+post|el\s+capitan|"
    r"radetzky|r[aá]k[oó]czy|gladiators|festival\s+at\s+baghdad|"
    r"fanfare|bugle|galop|gallop|polka|stomp|quickstep|ragtime|cakewalk|cancan|can-can"
    r")\b",
    re.I,
)
NIGHT_SOFT_DENY_RE = re.compile(
    r"\b("
    r"presto|prestissimo|vivace|allegro\s+con\s+fuoco|allegro\s+con\s+brio|allegro\s+assai|"
    r"molto\s+allegro|allegro\s+molto|allegro\s+vivace|furioso|feroce|con\s+fuoco|"
    r"brass\s+band|cs[aá]rd[aá]s|czardas|sabre\s+dance|bacchanale|totentanz|"
    r"mountain\s+king|william\s+tell\s+overture|light\s+cavalry"
    r")\b",
    re.I,
)
NIGHT_CALM_RE = re.compile(
    r"\b("
    r"adagio|largo|larghetto|lento|grave|andante|andantino|"
    r"nocturne|notturno|berceuse|lullaby|wiegenlied|pavane|gymnop\w*|"
    r"elegy|[eé]l[eé]gie|reverie|r[eê]verie|meditation|clair\s+de\s+lune"
    r")\b",
    re.I,
)
NOCTURNE_DENY_RE = re.compile(
    r"\b("
    r"march(?:es|ing)?|marsch|marcia|marche|марш|patrol|parade|bands?|corps|regiment\w*|military|navy|marine|sousa|"
    r"jazz|blues|fox[\s-]*trot|ragtime|charleston|shimmy|stomp|polka\w*|galop\w*|gallop\w*|cancan|can-can|"
    r"choir\w*|chorus\w*|choral|oratorio\w*|cantata\w*|requiem|opera|operetta|"
    r"trumpet\w*|trombone\w*|cornet\w*|bugle\w*|tuba|brass|timpani|fanfare\w*|"
    r"allegro|presto|prestissimo|vivace|scherzo\w*|overture\w*|ouverture\w*|finale|rondo|capriccio|furioso|feroce"
    r")\b",
    re.I,
)
NOCTURNE_ALLOW_RE = re.compile(
    r"\b("
    r"adagio|adagietto|largo|larghetto|lento|grave|andante|andantino|"
    r"nocturne\w*|notturno\w*|berceuse\w*|lullaby|wiegenlied|cradle\s+song|pavane|gymnop\w*|gnossienne\w*|"
    r"elegy|[eé]l[eé]gie|reverie|r[eê]verie|tr[aä]umerei|dreaming|meditation|m[eé]ditation|"
    r"clair\s+de\s+lune|consolation\w*|arabesque\w*|romance|romanza|pastorale|intermezzo|"
    r"sarabande|menuet\w*|minuet\w*|gavotte|mazurka|pr[eé]ludes?|barcarolle|serenade|s[eé]r[eé]nade|melody|m[eé]lodie"
    r")\b",
    re.I,
)


class ScheduleError(Exception):
    """Inputs or files that the compiler or verifier refuses."""


def canon(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(s: str | bytes) -> str:
    return hashlib.sha256(s.encode("utf-8") if isinstance(s, str) else s).hexdigest()


def atomic_write_text(path: Path, text: str) -> None:
    """Write a randomized sibling temp file (without following symlinks) then atomically replace `path`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _contained_subpath(base_dir: Path, raw_rel: str, label: str) -> Path:
    """Resolve `raw_rel` inside `base_dir` or refuse path traversal / absolute escapes."""
    if not isinstance(raw_rel, str) or not raw_rel.strip():
        raise ScheduleError(f"{label}: path must be a non-empty relative string")
    rel = Path(raw_rel)
    if rel.is_absolute() or ".." in rel.parts:
        raise ScheduleError(f"{label}: path {raw_rel!r} must stay within {base_dir}")
    root = base_dir.resolve()
    resolved = (root / rel).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ScheduleError(f"{label}: path {raw_rel!r} resolves outside {root}") from exc
    return resolved


# --------------------------------------------------------------------------- inputs


@dataclass
class Inputs:
    station: dict[str, Any]
    catalog: dict[str, Any]
    jingles: list[dict[str, Any]]
    hashes: dict[str, str]
    marks: dict[str, dict[str, Any]] = field(default_factory=dict)
    rights_scope: str = "all"
    tz: ZoneInfo = field(init=False)
    cache: dict[Any, Any] = field(init=False, default_factory=dict)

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

    @property
    def advanced_mode(self) -> bool:
        """Whether any Patefona-era extension is active on this station."""
        st = self.station
        if self.rights_scope != "all":
            return True
        if any(k in st for k in ("select", "xfade", "time_marks")):
            return True
        rules = st.get("rules", {})
        if any(k in rules for k in ("imaging_gap_s", "imaging_min_gap_s")):
            return True
        for prog in st.get("programs", {}).values():
            if isinstance(prog, dict) and any(k in prog for k in ("wide", "min_item_s", "max_item_s", "night_guard")):
                return True
        return False


def _read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ScheduleError(f"{what} not found: {path}") from exc
    except (OSError, ValueError) as exc:
        raise ScheduleError(f"{what} unreadable: {path}: {exc}") from exc


def load_inputs(station_path: Path, *, rights_scope: str = "all") -> Inputs:
    """Read the station file and the catalog, jingle, and optional time_marks manifests it names."""
    if rights_scope not in RIGHTS_SCOPES:
        raise ScheduleError(f"rights_scope must be one of {', '.join(RIGHTS_SCOPES)} (got {rights_scope!r})")
    station_path = Path(station_path)
    station = _read_json(station_path, "station file")
    if not isinstance(station, dict):
        raise ScheduleError("station file must hold a JSON object")
    for key in ("station", "epoch", "catalog"):
        if not isinstance(station.get(key), str) or not station[key]:
            raise ScheduleError(f"station: missing string field {key!r}")
    base_dir = station_path.parent
    cat_path = _contained_subpath(base_dir, station["catalog"], "station.catalog")
    raw_catalog = _read_json(cat_path, "catalog")
    if not isinstance(raw_catalog, dict):
        raise ScheduleError("catalog must hold a JSON object")
    catalog = raw_catalog
    if (
        rights_scope == "world"
        and isinstance(raw_catalog.get("items"), dict)
        and isinstance(raw_catalog.get("pools"), dict)
    ):
        filtered_items = {
            k: v
            for k, v in raw_catalog["items"].items()
            if isinstance(v, dict) and v.get("rights_scope", "world") == "world"
        }
        filtered_pools = {
            pk: [i for i in ids if i in filtered_items]
            for pk, ids in raw_catalog["pools"].items()
            if isinstance(ids, list)
        }
        catalog = {**raw_catalog, "items": filtered_items, "pools": filtered_pools}

    jingles: list[dict[str, Any]] = []
    if station.get("jingles"):
        jpath = _contained_subpath(base_dir, station["jingles"], "station.jingles")
        manifest = _read_json(jpath, "jingle manifest")
        jingles = manifest.get("jingles", []) if isinstance(manifest, dict) else []

    hashes: dict[str, str] = {
        "catalog": sha(canon(raw_catalog)),
        "station": sha(canon(station)),
        "jingles": sha(canon(jingles)),
    }
    if rights_scope != "all":
        hashes["rights_scope"] = rights_scope

    marks: dict[str, dict[str, Any]] = {}
    tm = station.get("time_marks")
    if tm is not None:
        if not isinstance(tm, dict) or not isinstance(tm.get("manifest"), str):
            raise ScheduleError("station.time_marks must be an object with a string 'manifest' path")
        mpath = _contained_subpath(base_dir, tm["manifest"], "station.time_marks.manifest")
        mdata = _read_json(mpath, "time_marks manifest")
        entries = mdata.get("marks") if isinstance(mdata, dict) else None
        if not isinstance(entries, list):
            raise ScheduleError("time_marks manifest: 'marks' must be a list")
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("kind") not in TIME_MARK_KINDS:
                raise ScheduleError(f"time_marks manifest: invalid mark entry {entry!r}")
            if not isinstance(entry.get("id"), str) or not entry["id"]:
                raise ScheduleError("time_marks manifest: mark missing string 'id'")
            dur = entry.get("duration_s", entry.get("dur"))
            if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
                raise ScheduleError(f"time_marks mark {entry['id']!r}: duration_s/dur must be positive")
            origin = entry.get("origin", "synthetic")
            if origin not in ORIGINS:
                raise ScheduleError(f"time_marks mark {entry['id']!r}: invalid origin {origin!r}")
            if origin == "ai_generated" and (
                not isinstance(entry.get("disclosure"), str) or not entry["disclosure"].strip()
            ):
                raise ScheduleError(f"time_marks mark {entry['id']!r}: ai_generated requires non-empty disclosure")
            marks[entry["kind"]] = {**entry, "dur": float(dur), "origin": origin}
        missing = {"time_hour", "time_half", "time_tick"} - set(marks)
        if missing:
            raise ScheduleError(f"time_marks manifest lacks {sorted(missing)}")
        hashes["time_marks"] = sha(canon(entries))

    inp = Inputs(station, catalog, jingles, hashes, marks=marks, rights_scope=rights_scope)
    problems = input_problems(inp, raw_catalog=raw_catalog)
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


def input_problems(inp: Inputs, *, raw_catalog: dict[str, Any] | None = None) -> list[str]:
    """All reasons the inputs cannot be compiled, disclosure first."""
    st, cat = inp.station, raw_catalog or inp.catalog
    items, pools = cat.get("items"), cat.get("pools")
    if not isinstance(items, dict) or not isinstance(pools, dict):
        return ["catalog: 'items' and 'pools' must be objects"]
    problems = disclosure_problems(items, inp.jingles)
    for ident, it in sorted(items.items()):
        dur = it.get("duration_s") if isinstance(it, dict) else None
        if not isinstance(dur, int) or isinstance(dur, bool) or dur <= 0:
            problems.append(f"catalog item {ident!r}: duration_s must be a positive integer")
        scope = it.get("rights_scope", "world") if isinstance(it, dict) else "world"
        if scope not in ("world", "eu", "all"):
            problems.append(f"catalog item {ident!r}: rights_scope must be 'world', 'eu', or 'all' (got {scope!r})")
    for key, ids in sorted(pools.items()):
        if not isinstance(ids, list):
            problems.append(f"pool {key!r}: must be a list of item ids")
            continue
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
    sel = st.get("select")
    if sel is not None:
        if not isinstance(sel, dict) or sel.get("mode", "weighted") not in ("lru", "weighted"):
            problems.append("station select: mode must be 'lru' or 'weighted'")
        elif sel.get("hour", "hard") not in ("hard", "soft"):
            problems.append("station select: hour must be 'hard' or 'soft'")
    tm = st.get("time_marks")
    if tm is not None:
        gaps = tm.get("gaps")
        if not isinstance(gaps, list) or not gaps or not all(isinstance(g, (int, float)) and g > 0 for g in gaps):
            problems.append("station time_marks: 'gaps' must be a non-empty list of positive numbers")
        if not isinstance(tm.get("min_left_s", 150), (int, float)) or tm.get("min_left_s", 150) <= 0:
            problems.append("station time_marks: 'min_left_s' must be positive")
    for cid, clock in sorted(st.get("clocks", {}).items()):
        if not clock or any(k not in SLOT_KINDS for k in clock):
            problems.append(f"clock {cid!r}: slots must be non-empty and drawn from {', '.join(SLOT_KINDS)}")
    for pid, prog in sorted(st.get("programs", {}).items()):
        if prog.get("clock") not in st.get("clocks", {}):
            problems.append(f"program {pid!r}: unknown clock {prog.get('clock')!r}")
        for key in prog.get("pools", []):
            if key != "*" and key not in pools:
                problems.append(f"program {pid!r}: unknown pool {key!r}")
        ng = prog.get("night_guard")
        if ng is not None and ng not in NIGHT_GUARDS:
            problems.append(f"program {pid!r}: night_guard must be one of {', '.join(NIGHT_GUARDS)} (got {ng!r})")
    for n, row in enumerate(st.get("grid", [])):
        if row.get("program") not in st.get("programs", {}):
            problems.append(f"grid row {n}: unknown program {row.get('program')!r}")
    if not st.get("grid"):
        problems.append("station: 'grid' is empty")
    return problems


# --------------------------------------------------------------------------- state


def fresh_state(*, advanced: bool = False) -> dict[str, Any]:
    st: dict[str, Any] = {
        "last": {},  # "i:<item>" / "j:<jingle>" -> last start (epoch s)
        "recent_collections": [],  # newest last
        "recent_creators": [],
        "clock_pos": 0,
        "program": None,
        "hour": None,  # station-local hour of the last top-of-hour ID
        "n": 0,  # global slot counter (tie-break seed)
    }
    if advanced:
        st["hist"] = {}
    return st


def genesis(inp: Inputs) -> str:
    return sha(
        canon(
            {"schema": SCHEMA, "genesis": inp.station["station"], "epoch": inp.station["epoch"], "inputs": inp.hashes}
        )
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


# --------------------------------------------------------------------------- selection & tiers


def tiebreak(seed: str, ref: str) -> str:
    return sha(seed + "|" + ref)


def unit(seed: str, ref: str) -> float:
    """Deterministic u in (0, 1) from sha256(seed|ref)."""
    return (int(tiebreak(seed, ref)[:13], 16) + 1) / (16**13 + 1)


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


def item_limits(inp: Inputs, program: dict[str, Any] | None = None) -> tuple[int, int]:
    rules, prog = inp.station["rules"], program or {}
    return int(prog.get("min_item_s", rules["min_item_s"])), int(prog.get("max_item_s", rules["max_item_s"]))


def night_allowed(it: dict[str, Any], mode: str | None) -> bool:
    """Night guards ('anti_jolt' and 'nocturne') over LRA, LUFS, energy, and repertoire keywords."""
    if not mode:
        return True
    lra = it.get("lra")
    lufs = it.get("lufs")
    parts = [it.get("title"), it.get("work"), it.get("creator"), it.get("genre"), it.get("collection")]
    txt = " ".join(str(p or "") for p in parts)
    if mode == "nocturne":
        if lra is not None and float(lra) > 13.5:
            return False
        if lufs is not None and float(lufs) > -14.0:
            return False
        if lufs is not None and lra is not None and float(lufs) > -15.5 and float(lra) < 6.0:
            return False
        if NOCTURNE_DENY_RE.search(txt):
            return False
        return bool(NOCTURNE_ALLOW_RE.search(f"{it.get('title') or ''} {it.get('work') or ''} {it.get('genre') or ''}"))
    if lra is not None and float(lra) > 16.5:
        return False
    if lufs is not None and lra is not None and float(lufs) > -13.5 and float(lra) < 6.0:
        return False
    energy = it.get("energy")
    if energy is not None and float(energy) > 0.65:
        return False
    if it.get("tempo") == "Up" and it.get("mood") in ("Upbeat", "Dramatic"):
        return False
    if NIGHT_HARD_DENY_RE.search(txt):
        return False
    return not (NIGHT_SOFT_DENY_RE.search(txt) and not NIGHT_CALM_RE.search(txt))


def eligible_ids(inp: Inputs, ids: list[str], program: dict[str, Any] | None = None) -> list[str]:
    lo, hi = item_limits(inp, program)
    ng = (program or {}).get("night_guard")
    out: list[str] = []
    for ident in ids:
        it = inp.items.get(ident)
        if not it or not it.get("playable", True) or not (lo <= it["duration_s"] <= hi):
            continue
        if ng and not night_allowed(it, ng):
            continue
        out.append(ident)
    return out


def airtime(inp: Inputs) -> dict[str, tuple[int, int]]:
    if "airtime" not in inp.cache:
        mins: dict[str, int] = defaultdict(int)
        days: dict[str, set[int]] = defaultdict(set)
        ref = date(2001, 1, 1)  # Monday
        for wd in range(7):
            for m in range(1440):
                pid = program_at(inp, datetime.combine(ref + timedelta(days=wd), time(m // 60, m % 60), inp.tz))
                mins[pid] += 1
                days[pid].add(wd)
        inp.cache["airtime"] = {p: (mins[p], len(days[p])) for p in mins}
    return inp.cache["airtime"]


def item_hours_per_day(inp: Inputs, pid: str, mean_dur: float) -> float:
    wk_min, n_days = airtime(inp).get(pid, (0, 1))
    clock = inp.station["clocks"][inp.station["programs"][pid]["clock"]]
    other = sum(SYNTH_DUR.get(k, 0) for k in clock if k != "item")
    ni = clock.count("item")
    frac = ni * mean_dur / (ni * mean_dur + other) if ni else 0.0
    return wk_min / max(n_days, 1) / 60 * frac


def rec_year(it: dict[str, Any]) -> int | None:
    if isinstance(it.get("rec_year"), int):
        return int(it["rec_year"])
    m = YEAR_RE.search(str(it.get("title") or ""))
    if m:
        return int(m.group(1))
    y = it.get("work_year")
    if isinstance(y, int) and y < 1990:
        return y
    if it.get("layout") == "mono" or it.get("ch") == 1:
        return MONO_ERA_YEAR
    return y if isinstance(y, int) else None


def epoch_filter(
    items: dict[str, dict[str, Any]], core: list[str], wide: list[str], years: int
) -> tuple[list[str], int | None, int | None]:
    ys = sorted(y for y in (rec_year(items[i]) for i in core) if y is not None)
    if not ys or not wide:
        return wide, None, None
    mid = ys[len(ys) // 2]
    wy = {i: rec_year(items[i]) for i in wide}
    need = min(len(wide), max(len(core), EPOCH_MIN_N))
    win = years
    while True:
        out = [i for i in wide if wy[i] is None or abs(wy[i] - mid) <= win]
        if len(out) >= need or win >= 200:
            return out, mid, win
        win += EPOCH_STEP


def program_tiers(inp: Inputs, program: dict[str, Any], pid: str | None = None) -> dict[str, Any]:
    key = ("tiers", id(program))
    if key in inp.cache:
        return inp.cache[key]
    if pid is None:
        pid = next((k for k, p in inp.station["programs"].items() if p is program), None)
    core = eligible_ids(inp, pool_ids(inp, program), program)
    wide: list[str] = []
    share = 0.0
    cov = None
    era_mid = era_win = None
    cfg = program.get("wide")
    if core and pid is not None:
        mean_dur = sum(inp.items[i]["duration_s"] for i in core) / len(core)
        cov = item_hours_per_day(inp, pid, mean_dur) / (sum(inp.items[i]["duration_s"] for i in core) / 3600)
    if isinstance(cfg, dict) and core:
        cs = set(core)
        wide = [i for i in eligible_ids(inp, pool_ids(inp, {"pools": cfg.get("pools", ["*"])}), program) if i not in cs]
        if cfg.get("epoch"):
            wide, era_mid, era_win = epoch_filter(inp.items, core, wide, int(cfg["epoch"]))
        s = cfg.get("share", 0)
        if s == "auto":
            wk = cfg.get("week_days", 7)
            s = 0.0 if cov is None or cov * wk <= 1 else min(cfg.get("max", 0.5), 1 - 1 / (wk * cov))
        share = round(float(s), 3) if wide else 0.0
    out = {"core": core, "wide": wide, "share": share, "coverage": cov, "era_mid": era_mid, "era_win": era_win}
    inp.cache[key] = out
    return out


def rule_scale(inp: Inputs, cands: list[str]) -> dict[str, int]:
    rules = inp.station["rules"]
    pool_dur = sum(inp.items[i]["duration_s"] for i in cands)
    n_collections = len({inp.items[i].get("collection") for i in cands})
    n_creators = len({inp.items[i].get("creator") for i in cands})
    return {
        "item_rest": min(rules["item_rest_min"] * 60, int(pool_dur * 0.7)),
        "collection_slots": rules["collection_rest_slots"] if n_collections > rules["collection_rest_slots"] + 1 else 0,
        "creator_slots": rules["creator_rest_slots"] if n_creators > rules["creator_rest_slots"] + 1 else 0,
    }


def rank_ladder(
    inp: Inputs, st: dict[str, Any], cands: list[str], t: float, *, scale: dict[str, int] | None = None
) -> tuple[list[str], list[str]]:
    sc = scale if scale is not None else rule_scale(inp, cands)
    recent_collections = st["recent_collections"][-sc["collection_slots"] :] if sc["collection_slots"] else []
    recent_creators = st["recent_creators"][-sc["creator_slots"] :] if sc["creator_slots"] else []

    def passes(ident: str, relaxed: tuple[str, ...]) -> bool:
        it = inp.items[ident]
        last = st["last"].get("i:" + ident)
        if "item_rest" not in relaxed and last is not None and t - last < sc["item_rest"]:
            return False
        if "collection" not in relaxed and it.get("collection") in recent_collections:
            return False
        return not ("creator" not in relaxed and it.get("creator") in recent_creators)

    ok: list[str] = []
    relaxed: tuple[str, ...] = ()
    for relaxed in RELAX_SETS:
        ok = [i for i in cands if passes(i, relaxed)]
        if ok:
            break
    return ok, list(relaxed)


def is_daytime(inp: Inputs, t: float) -> bool:
    return 6 <= datetime.fromtimestamp(t, inp.tz).hour < 20


def effective_dur(inp: Inputs, ident: str, program: dict[str, Any] | None, is_day: bool) -> int:
    it = inp.items[ident]
    dur = int(it["duration_s"])
    xf = inp.station.get("xfade") or {}
    if not xf.get("outro"):
        return dur
    ot, fs = it.get("outro_type"), it.get("fade_start")
    if ot in ("long_fade", "applause_or_tail") and fs is not None:
        lo, _ = item_limits(inp, program)
        keep = (3.0 if is_day else 5.0) if ot == "long_fade" else (3.5 if is_day else 5.0)
        return min(dur, max(lo, int(round(float(fs) + keep))))
    return dur


def fits_mark(d: float, fit: dict[str, Any], gap: float) -> bool:
    res = fit["r"] - d
    return fit["lead"] <= res <= fit["lead"] + gap or res >= fit["min_left"]


def pick_item(
    inp: Inputs,
    st: dict[str, Any],
    program: dict[str, Any],
    t: float,
    seed: str,
    *,
    pid: str | None = None,
    fit: dict[str, Any] | None = None,
) -> tuple[str, list[str]] | None:
    """Pick the next item for `program`.

    When `station["select"]` is absent and no wide/time_marks feature is active, preserves
    the exact legacy LRU sort (`(last, tiebreak)`) so existing stations compile byte-for-byte.
    """
    tiers = program_tiers(inp, program, pid)
    if not tiers["core"]:
        raise ScheduleError(f"program has no playable items within the duration limits: {program}")
    order = [tiers["core"]]
    if tiers["wide"] and tiers["share"] > 0:
        order = (
            [tiers["wide"], tiers["core"]] if unit(seed, "tier") < tiers["share"] else [tiers["core"], tiers["wide"]]
        )
    is_day = is_daytime(inp, t)

    def tier_best(gap: float | None) -> tuple[int, list[str], list[str]] | None:
        best = None
        for tier_cands in order:
            cands = tier_cands
            if gap is not None and fit is not None:
                cands = [i for i in tier_cands if fits_mark(effective_dur(inp, i, program, is_day), fit, gap)]
                if not cands:
                    continue
            ok_cands, rel = rank_ladder(inp, st, cands, t, scale=rule_scale(inp, tier_cands))
            rank = RELAX_SETS.index(tuple(rel))
            if best is None or rank < best[0]:
                best = (rank, ok_cands, rel)
            if "item_rest" not in rel:
                break
        return best

    if fit is None:
        best = tier_best(None)
    else:
        best = None
        for gap in fit["gaps"]:
            b = tier_best(float(gap))
            if b is not None and "item_rest" not in b[2]:
                best = b
                break
            best = best or b
        if best is None:
            return None
    assert best is not None
    _, ok, relaxed = best

    if "select" not in inp.station:
        ok.sort(key=lambda i: (st["last"].get("i:" + i, -1), tiebreak(seed, i)))
        return ok[0], relaxed

    cfg = {**SELECT_DEFAULTS, **inp.station.get("select", {})}
    hist = st.get("hist") or {}
    yday = t - 86400

    def recent(ident: str) -> list[float]:
        return [x for x in hist.get(ident, ()) if t - x < DAYPART_DAYS * 86400]

    def same_hour_yesterday(ident: str) -> bool:
        return any(abs(x - yday) < HOUR_SEP_S for x in hist.get(ident, ()))

    def daypart_hits(ident: str) -> int:
        n = 0
        for x in recent(ident):
            d = (t - x) % 86400
            if min(d, 86400 - d) < DAYPART_S:
                n += 1
        return n

    if cfg["mode"] == "lru":
        ok.sort(
            key=lambda i: (same_hour_yesterday(i), daypart_hits(i), st["last"].get("i:" + i, -1), tiebreak(seed, i))
        )
        return ok[0], relaxed

    hours = {i: same_hour_yesterday(i) for i in ok}
    if cfg["hour"] == "hard" and not all(hours.values()):
        ok = [i for i in ok if not hours[i]]
    best_key: float | None = None
    chosen_id: str | None = None
    for ident in sorted(ok):
        last = st["last"].get("i:" + ident)
        age_h = (AGE_CAP_S if last is None else min(t - last, AGE_CAP_S)) / 3600
        w = 1.0
        for _ in range(int(cfg["age_pow"])):
            w *= age_h
        if hours[ident]:
            w *= float(cfg["hour_pen"])
        hv = recent(ident)
        n7 = sum(1 for x in hv if t - x < 7 * 86400)
        w /= (
            1
            + float(cfg["daypart"]) * daypart_hits(ident)
            + float(cfg["burn7"]) * n7
            + float(cfg["burn14"]) * (len(hv) - n7)
        )
        key = -math.log(unit(seed, ident)) / max(w, 1e-9)
        if best_key is None or key < best_key:
            best_key, chosen_id = key, ident
    assert chosen_id is not None
    return chosen_id, relaxed


def pick_jingle(inp: Inputs, st: dict[str, Any], kind: str, program_id: str, t: float, seed: str) -> dict[str, Any]:
    rules = inp.station["rules"]
    pool = [
        j
        for j in inp.jingles
        if j["kind"] == kind and (kind != "program_intro" or j.get("program") in (None, program_id))
    ]
    if not pool and kind == "program_intro" and inp.advanced_mode:
        return pick_jingle(inp, st, "station_id", program_id, t, seed)
    if not pool:
        return {"ref": f"synthetic:{kind}", "d": SYNTH_DUR[kind], "pad": 0.0, "origin": "synthetic"}
    rest = rules["jingle_rest_min"] * 60
    fresh = [j for j in pool if t - st["last"].get("j:" + j["id"], -(10**12)) >= rest] or pool
    fresh.sort(key=lambda j: (st["last"].get("j:" + j["id"], -1), tiebreak(seed, j["id"])))
    j = fresh[0]
    raw_dur = float(j.get("duration_s", j.get("dur", SYNTH_DUR[kind])))
    if inp.station.get("xfade"):
        d = max(1, math.ceil(raw_dur - 0.05))
        pad = max(0.0, math.floor((d - raw_dur) * XFADE_Q) / XFADE_Q)
    else:
        d = max(1, round(raw_dur))
        pad = 0.0
    out: dict[str, Any] = {"ref": j["id"], "d": d, "pad": pad, "origin": j["origin"]}
    if j.get("disclosure"):
        out["disclosure"] = j["disclosure"]
    return out


# --------------------------------------------------------------------------- crossfade


def num(x: float) -> int | float:
    return int(x) if float(x).is_integer() else x


def q16(x: float) -> float:
    return math.floor(x * XFADE_Q) / XFADE_Q


def outro_overlap_s(prev: dict[str, Any], kind: str, is_day: bool, fallback: float) -> float:
    ot = prev.get("outro_type")
    if not ot or kind not in ("item", "jingle", "tick"):
        return fallback
    fs = prev.get("fade_start")
    tail = max(0.0, float(prev["d"]) - float(fs)) if fs is not None else fallback
    if ot == "cold":
        x = 0.4 if is_day else 0.625
    elif ot == "short_fade":
        x = min(3.0, max(1.0, tail)) if is_day else min(2.5, max(1.25, tail * 0.85))
    elif ot == "long_fade":
        x = min(3.0, max(2.5, tail)) if is_day else min(3.0, max(2.0, tail))
    elif ot == "applause_or_tail":
        x = 2.0 if is_day else 2.5
    else:
        x = fallback
    if kind == "jingle":
        x = min(x, 1.75)
    elif kind == "tick":
        x = min(x, fallback)
    return x


def _xfade_lookup(cfg: dict[str, Any], prev_k: str, next_k: str) -> float:
    aliases_prev = (prev_k, "music") if prev_k == "item" else (prev_k,)
    aliases_next = (next_k, "music") if next_k == "item" else (next_k,)
    for pk in aliases_prev:
        for nk in aliases_next:
            key = f"{pk}_{nk}"
            if key in cfg:
                return float(cfg[key] or 0.0)
    return float(cfg.get("default", 0.0) or 0.0)


def overlap(
    cfg: dict[str, Any],
    prev: dict[str, Any],
    kind: str,
    d: float,
    t: float,
    boundary: bool,
    is_day: bool = True,
) -> tuple[float, float]:
    x = _xfade_lookup(cfg, prev["k"], kind)
    if cfg.get("outro") and prev["k"] == "item" and prev.get("outro_type"):
        x = outro_overlap_s(prev, kind, is_day, x)
    if x <= 0:
        return 0.0, 0.0
    pad = float(prev.get("pad", 0.0)) if prev["k"] == "jingle" else 0.0
    x += pad
    x = min(x, float(prev["d"]) / 3, float(d) / 3)
    if boundary:
        x = min(x, t - math.floor(t / 60) * 60)
    x = q16(x)
    xf = q16(x - pad) if x - pad >= 1 / XFADE_Q else x
    return x, xf


# --------------------------------------------------------------------------- day build


def day_bounds(inp: Inputs, d: date) -> tuple[int, int]:
    start = datetime.combine(d, time(0), inp.tz)
    end = datetime.combine(d + timedelta(days=1), time(0), inp.tz)
    return int(start.timestamp()), int(end.timestamp())


def mark_tick(inp: Inputs, mark_t: float) -> dict[str, Any]:
    if "time_tick_hour" in inp.marks and datetime.fromtimestamp(mark_t, inp.tz).minute == 0:
        return inp.marks["time_tick_hour"]
    return inp.marks["time_tick"]


def build_day(inp: Inputs, d: date, st: dict[str, Any], prev_head: str, t: int | float) -> dict[str, Any]:
    """Fill items from `t` until the first item that starts at or after local midnight of `d + 1`."""
    rules = inp.station["rules"]
    xf = inp.station.get("xfade") or None
    tm = inp.station.get("time_marks")
    period = int(tm.get("every_s", 1800)) if tm else 0
    gap_s = rules.get("imaging_gap_s")
    gap_min = rules.get("imaging_min_gap_s")
    track_hist = inp.advanced_mode
    _, day_end = day_bounds(inp, d)
    items: list[dict[str, Any]] = []
    h = prev_head
    lead = 0.0
    tick: dict[str, Any] | None = None

    while t < day_end:
        local = datetime.fromtimestamp(t, inp.tz)
        pid = program_at(inp, local)
        program = inp.station["programs"][pid]
        clock = inp.station["clocks"][program["clock"]]
        seed = f"{inp.station['station']}|{st['n']}"
        boundary = True
        kind: str | None = None
        fit: dict[str, Any] | None = None
        forced = False
        mark_t: float | None = None
        mprev = 0

        if tm:
            mprev = int(math.floor(t / period) * period)
            r = mprev + period - t
            tick = mark_tick(inp, mprev + period)
            lead = float(tick.get("lead_s", 0.0))
            if mprev > st.get("mark", -1):
                st["mark"] = mprev
                if t - mprev <= float(tm.get("late_s", 2)):
                    kind, mark_t = "time_mark", float(mprev)
                else:
                    st["mark_miss"] = st.get("mark_miss", 0) + 1
            if kind is None and r < MARK_EARLY_S:
                kind, mark_t = "time_mark", float(mprev + period)
                st["mark"] = int(mark_t)
            elif kind is None and r <= lead + float(tm["gaps"][0]):
                kind = "time_tick"
            elif kind is None:
                fit = {"r": r, "gaps": tm["gaps"], "min_left": float(tm.get("min_left_s", 150)), "lead": lead}

        final = fit is not None and fit["r"] < fit["min_left"] + 30
        if kind is not None:
            pass
        elif pid != st["program"]:
            kind = "program_intro"
            st["program"] = pid
            st["clock_pos"] = 0
            st["hour"] = local.hour
        elif rules["top_of_hour"] and local.hour != st["hour"]:
            kind = "station_id"
            st["hour"] = local.hour
        elif gap_s and not final and t - st.get("jend", t) >= gap_s:
            boundary, forced = False, True
            kind = IMAGING_KINDS[st.get("imgn", 0) % len(IMAGING_KINDS)]
            st["imgn"] = st.get("imgn", 0) + 1
        else:
            boundary = False
            kind = clock[st["clock_pos"] % len(clock)]
            st["clock_pos"] += 1
            if kind == "station_id":
                kind = clock[st["clock_pos"] % len(clock)]
                st["clock_pos"] += 1

        item: dict[str, Any] = {"t": num(t), "p": pid}
        pad = 0.0
        picked: tuple[str, list[str]] | None = None
        cat_meta: dict[str, Any] = {}

        if kind == "item":
            picked = pick_item(inp, st, program, t, seed, pid=pid, fit=fit)
            if picked is None and fit is not None and fit["r"] <= lead + float(fit["gaps"][-1]):
                kind = "time_tick"
            elif picked is None:
                picked = pick_item(inp, st, program, t, seed, pid=pid)

        if kind == "item":
            assert picked is not None
            ident, relaxed = picked
            cat_meta = inp.items[ident]
            is_day = is_daytime(inp, t)
            item.update(k="item", ref=ident, d=effective_dur(inp, ident, program, is_day), origin=cat_meta["origin"])
            if cat_meta.get("disclosure"):
                item["disclosure"] = cat_meta["disclosure"]
            if relaxed:
                item["relaxed"] = relaxed
            st["last"]["i:" + ident] = num(t)
            if track_hist:
                hist = st.setdefault("hist", {})
                hist[ident] = [x for x in hist.get(ident, []) if t - x < DAYPART_DAYS * 86400] + [num(t)]
            if cat_meta.get("collection"):
                st["recent_collections"] = (st["recent_collections"] + [cat_meta["collection"]])[-8:]
            if cat_meta.get("creator"):
                st["recent_creators"] = (st["recent_creators"] + [cat_meta["creator"]])[-8:]
        elif kind in JINGLE_KINDS:
            if not boundary and not forced and gap_min and t - st.get("jend", -gap_min) < gap_min:
                continue
            j = pick_jingle(inp, st, kind, pid, t, seed)
            if fit is not None and not boundary and not forced and not fits_mark(j["d"], fit, float(fit["gaps"][0])):
                continue
            item.update(k="jingle", jk=kind, ref=j["ref"], d=j["d"], origin=j["origin"])
            pad = float(j.get("pad", 0.0))
            if "disclosure" in j:
                item["disclosure"] = j["disclosure"]
            if not j["ref"].startswith("synthetic:"):
                st["last"]["j:" + j["ref"]] = num(t)
        elif kind == "time_mark":
            assert mark_t is not None
            mk = "time_hour" if datetime.fromtimestamp(mark_t, inp.tz).minute == 0 else "time_half"
            m = inp.marks[mk]
            dd = max(1, math.ceil(m["dur"] - 0.05))
            item.update(k="jingle", jk=mk, ref=m["id"], d=dd, origin=m["origin"])
            if m.get("disclosure"):
                item["disclosure"] = m["disclosure"]
            pad = max(0.0, math.floor((dd - m["dur"]) * XFADE_Q) / XFADE_Q)
        elif kind == "time_tick":
            assert tick is not None
            r = mprev + period - t
            item.update(k="jingle", jk="time_tick", ref=tick["id"], d=num(r), origin=tick["origin"])
            if tick.get("disclosure"):
                item["disclosure"] = tick["disclosure"]
        else:
            raise ScheduleError(f"unknown clock slot {kind!r}")

        st["n"] += 1
        if xf is not None:
            prev = st.get("tail")
            is_day = is_daytime(inp, t)
            if kind == "time_tick" and prev and _xfade_lookup(xf, prev["k"], "tick") > 0:
                assert tick is not None
                xt, xta = overlap(xf, prev, "tick", float(item["d"]), float(t), False, is_day)
                max_extra = max(
                    0.0, min(float(t - mprev), float(tick.get("dur", float(item["d"]) + xt)) - float(item["d"]))
                )
                xt = q16(min(xt, max_extra))
                xta = min(xta, xt)
                if xt > 0:
                    item["t"] = num(t - xt)
                    item["d"] = num(item["d"] + xt)
                    item["x"] = num(xt)
                    if xta != xt:
                        item["xf"] = num(xta)
            elif kind not in ("time_mark", "time_tick") and prev:
                x, xa = overlap(xf, prev, item["k"], float(item["d"]), float(t), boundary, is_day)
                if x > 0:
                    item["t"] = num(t - x)
                    item["x"] = num(x)
                    if xa != x:
                        item["xf"] = num(xa)
            tail: dict[str, Any] = {"k": item["k"], "d": item["d"], "pad": pad}
            if xf.get("outro") and item["k"] == "item":
                if cat_meta.get("outro_type"):
                    tail["outro_type"] = cat_meta["outro_type"]
                if cat_meta.get("fade_start") is not None:
                    tail["fade_start"] = cat_meta["fade_start"]
            st["tail"] = tail

        item["i"] = len(items)
        h = sha(h + canon(item))
        item["h"] = h
        items.append(item)
        t = num(item["t"] + item["d"])
        if (gap_s or gap_min) and item["k"] == "jingle" and item.get("jk") != "time_tick":
            st["jend"] = t

    return {
        "schema": SCHEMA,
        "station": inp.station["station"],
        "date": d.isoformat(),
        "tz": inp.station.get("tz", "UTC"),
        "inputs": inp.hashes,
        "prev_head": prev_head,
        "start": items[0]["t"] if items else num(t),
        "end": num(t),
        "items": items,
        "head": h,
        "state": json.loads(canon(st)),
    }


MAX_REPLAY_DAYS = 400


def replay(inp: Inputs, until: date, *, max_days: int = MAX_REPLAY_DAYS):
    """Yield day dicts from the epoch through `until`, inclusive (capped at `max_days`)."""
    d = date.fromisoformat(inp.station["epoch"])
    if until < d:
        raise ScheduleError(f"target date {until} is before the epoch {d}")
    span_days = (until - d).days + 1
    if span_days > max_days:
        raise ScheduleError(
            f"replay span of {span_days} days ({d}..{until}) exceeds maximum ({max_days} days)"
        )
    st, head = fresh_state(advanced=inp.advanced_mode), genesis(inp)
    t: int | float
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
    """Write `count` day files from `start` (replaying from the epoch) and the index atomically."""
    if count < 1:
        raise ScheduleError("--days must be at least 1")
    if count > MAX_REPLAY_DAYS:
        raise ScheduleError(f"--days {count} exceeds maximum ({MAX_REPLAY_DAYS})")
    epoch = date.fromisoformat(inp.station["epoch"])
    if start < epoch:
        raise ScheduleError(f"--from {start} is before the epoch {epoch}")
    last = start + timedelta(days=count - 1)
    if (last - epoch).days + 1 > MAX_REPLAY_DAYS:
        raise ScheduleError(
            f"replay span of {(last - epoch).days + 1} days ({epoch}..{last}) exceeds maximum ({MAX_REPLAY_DAYS} days)"
        )
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    kept = []
    for day in replay(inp, last):
        if date.fromisoformat(day["date"]) >= start:
            atomic_write_text(out / f"{day['date']}.json", day_text(day))
            kept.append(day)
    atomic_write_text(out / "index.json", canon(index_for(inp, kept)) + "\n")
    return kept


# --------------------------------------------------------------------------- habitual-listener audit

WARM_DAYS = 7
WINDOWS_3H = [(h, h + 3) for h in range(0, 24, 3)]
BACKGROUND_WINDOW = (8, 18)


def _window_stats(plays: list[tuple[Any, ...]], lo: float, hi: float, warm: int = WARM_DAYS) -> dict[str, Any]:
    by_day: dict[int, set[str]] = defaultdict(set)
    seq: list[tuple[int, str]] = []
    for _, day_ord, hour, ident, _, _ in plays:
        if lo <= hour < hi:
            by_day[day_ord].add(ident)
            seq.append((day_ord, ident))
    ov = [
        len(by_day[d] & by_day[d + 1]) / len(by_day[d + 1]) for d in sorted(by_day) if d + 1 in by_day and by_day[d + 1]
    ]
    days = sorted({p[1] for p in plays})
    first = days[0] if days else 0
    heard: dict[str, list[int]] = defaultdict(list)
    tot = rep = 0
    for day_ord, ident in seq:
        if day_ord - first < warm:
            heard[ident].append(day_ord)
            continue
        tot += 1
        rep += int(any(day_ord - d <= 7 for d in heard[ident]))
        heard[ident].append(day_ord)
    return {
        "tracks_per_day": len(seq) / max(len(days), 1),
        "overlap": sum(ov) / len(ov) if ov else None,
        "rep7": rep / tot if tot else None,
        "n": tot,
        "rep": rep,
    }


def audit_schedule(inp: Inputs, out: Path) -> dict[str, Any]:
    """Compute pool coverage and habitual-listener repeat KPIs over a compiled schedule directory."""
    index = read_index(out)
    days = [read_day(out, d["date"]) for d in index["days"]]
    plays: list[tuple[Any, ...]] = []
    for d in days:
        for it in d["items"]:
            if it["k"] == "item":
                lt = datetime.fromtimestamp(it["t"], inp.tz)
                plays.append((it["t"], lt.date().toordinal(), lt.hour + lt.minute / 60, it["ref"], it["p"], it["d"]))
    plays.sort()
    pairs: dict[tuple[str, str], int] = defaultdict(int)
    for a, b in zip(plays, plays[1:], strict=False):
        if a[4] == b[4]:
            pairs[(a[3], b[3])] += 1
    tot_pairs = sum(pairs.values())
    pair_rep = sum(c for c in pairs.values() if c > 1) / tot_pairs if tot_pairs else 0.0
    ndays = len({p[1] for p in plays})
    warm = min(WARM_DAYS, max(1, ndays // 2))
    per = [_window_stats(plays, a, b, warm) for a, b in WINDOWS_3H]
    ovs = [w["overlap"] for w in per if w["overlap"] is not None]
    n_tot = sum(w["n"] for w in per)
    rep_tot = sum(w["rep"] for w in per)
    bg = _window_stats(plays, *BACKGROUND_WINDOW, warm)
    return {
        "station": inp.station["station"],
        "rights_scope": inp.rights_scope,
        "days": len(days),
        "item_plays": len(plays),
        "distinct_items": len({p[3] for p in plays}),
        "pairs": tot_pairs,
        "pair_repeat": pair_rep,
        "habitual": {
            "h3_overlap": sum(ovs) / len(ovs) if ovs else None,
            "h3_overlap_max": max(ovs) if ovs else None,
            "h3_rep7": rep_tot / n_tot if n_tot else None,
            "h3_rep7_max": max((w["rep7"] for w in per if w["rep7"] is not None), default=None),
            "bg_overlap": bg["overlap"],
            "bg_rep7": bg["rep7"],
            "warm": warm,
            "days": ndays,
        },
    }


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
    """Recompute from the epoch and compare byte for byte. Returns (problems, day files checked)."""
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
    if not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ScheduleError(f"invalid schedule date {day!r}; expected YYYY-MM-DD")
    try:
        date.fromisoformat(day)
    except ValueError as exc:
        raise ScheduleError(f"invalid schedule date {day!r}: {exc}") from exc
    p = _contained_subpath(Path(out), f"{day}.json", "schedule day")
    if not p.is_file():
        raise ScheduleError(f"{p}: not found")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ScheduleError(f"{p}: unreadable ({exc})") from exc


def find_at(out: Path, at: float) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    for d in read_index(out)["days"]:
        if d["start"] <= at < d["end"]:
            day = read_day(out, d["date"])
            chosen = None
            for it in day["items"]:
                if it["t"] <= at < it["t"] + it["d"]:
                    chosen = it  # when items overlap via xfade, the newer item starting at/before `at` is active
            if chosen is not None:
                return day, chosen
    return None, None


def describe(inp: Inputs, it: dict[str, Any]) -> str:
    if it["k"] == "item":
        title = str(inp.items.get(it["ref"], {}).get("title", it["ref"]))
        return f"item {it['ref']} {title[:70]}"
    return f"{it['jk']} {it['ref']}"

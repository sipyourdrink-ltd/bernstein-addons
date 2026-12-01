"""Quality gate ``broadcast_schedule_verified`` (entry-point group ``bernstein.gates``).

The gate looks at the schedule and receipt files among a task's changed files. A schedule
directory is one that holds an ``index.json`` of the schedule schema. The station file and
pinned operator public key come from ``broadcast.json`` in the run directory:
``{"station": "path/to/station.json", "public_key": "path/to/bernstein-keys.json"}``
(pass explicit ``"allow_unpinned_key": true`` only to opt into trust-on-first-use verification).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bernstein.core.quality.gate_plugins import GatePlugin
from bernstein.core.quality.gate_runner import GateResult

from bernstein_broadcast.asrun import chain_status, read_entries
from bernstein_broadcast.attest import AttestError, verify_day_receipt
from bernstein_broadcast.schedule import (
    INDEX_SCHEMA,
    ScheduleError,
    _contained_subpath,
    load_inputs,
    read_day,
    verify_schedule,
)

GATE_NAME = "broadcast_schedule_verified"
CONFIG_NAME = "broadcast.json"
SCHEDULE_FILE = ("index.json", "asrun.jsonl")


def _result(status: str, details: str, metadata: dict[str, Any] | None = None) -> GateResult:
    return GateResult(
        name=GATE_NAME,
        status=status,  # type: ignore[arg-type]
        required=True,
        blocked=status != "pass",
        cached=False,
        duration_ms=0,
        details=details,
        metadata=metadata or {},
    )


def _is_day_json(name: str) -> bool:
    return len(name) == 15 and name.endswith(".json") and name[:4].isdigit() and name[4] == "-"


def _is_receipt_json(name: str) -> bool:
    return name.endswith(".receipt.json") or name == "run-receipt.json"


def _is_schedule_file(rel: str) -> bool:
    name = Path(rel).name
    return name in SCHEDULE_FILE or _is_day_json(name)


def schedule_dirs(changed_files: list[str], root: Path) -> list[Path]:
    """Directories (relative to root) that hold a changed schedule file and a schedule index."""
    dirs: set[Path] = set()
    for rel in changed_files:
        if _is_schedule_file(rel):
            parent = Path(rel).parent
            index = root / parent / "index.json"
            if index.is_file():
                try:
                    if json.loads(index.read_text(encoding="utf-8")).get("schema") == INDEX_SCHEMA:
                        dirs.add(parent)
                except (ValueError, AttributeError):
                    dirs.add(parent)  # a damaged index in a schedule directory must fail, not be skipped
            elif Path(rel).name != "asrun.jsonl":
                dirs.add(parent)  # day file with no index next to it
    return sorted(dirs)


def receipt_files(changed_files: list[str]) -> list[Path]:
    """Changed `*.receipt.json` files (relative to root)."""
    return sorted({Path(rel) for rel in changed_files if _is_receipt_json(Path(rel).name)})


def check_directory(station: Path, directory: Path, *, rights_scope: str = "all") -> list[str]:
    """Problems for one schedule directory: verification, disclosure of scheduled items, as-run chain."""
    problems: list[str] = []
    inp = load_inputs(station, rights_scope=rights_scope)  # raises ScheduleError, including undisclosed ai_generated
    found, _ = verify_schedule(inp, directory)
    problems.extend(found)
    index_path = directory / "index.json"
    if index_path.is_file():
        try:
            for d in json.loads(index_path.read_text(encoding="utf-8"))["days"]:
                for it in read_day(directory, d["date"])["items"]:
                    if it.get("origin") == "ai_generated" and not str(it.get("disclosure", "")).strip():
                        problems.append(f"{d['date']}: item {it['i']} ({it['ref']}) is ai_generated without disclosure")
            asrun_file = directory / "asrun.jsonl"
            if asrun_file.is_file():
                status = chain_status(
                    read_entries(asrun_file), json.loads(index_path.read_text(encoding="utf-8"))["genesis"]
                )
                if not status["ok"]:
                    problems.append(f"asrun.jsonl: {status['detail']}")
        except (ValueError, KeyError, TypeError, ScheduleError) as exc:
            problems.append(f"schedule files unreadable: {exc}")
    return problems


class BroadcastScheduleGate(GatePlugin):
    @property
    def name(self) -> str:
        return GATE_NAME

    @property
    def required(self) -> bool:
        return True

    def run(self, changed_files: list[str], run_dir: Path, task_title: str, task_description: str) -> GateResult:
        norm = sorted({Path(p).as_posix() for p in changed_files})
        dirs = schedule_dirs(norm, run_dir)
        receipts = receipt_files(norm)
        if not dirs and not receipts:
            return _result(
                "pass",
                "no schedule or receipt files among the changed files (0 checked)",
                {"checked": [], "receipts": []},
            )
        config = run_dir / CONFIG_NAME
        try:
            cfg_data = json.loads(config.read_text(encoding="utf-8"))
            if not isinstance(cfg_data, dict):
                raise TypeError("config must be a JSON object")
            station_rel = cfg_data["station"]
        except (OSError, ValueError, KeyError, TypeError):
            return _result(
                "fail",
                f"schedule/receipt files changed but {CONFIG_NAME} with 'station' was not found in the run directory",
            )
        allow_unpinned = cfg_data.get("allow_unpinned_key") is True
        try:
            station = _contained_subpath(run_dir, station_rel, f"{CONFIG_NAME}.station")
            rights_scope = str(cfg_data.get("rights_scope", "all"))
            pub_key_rel = cfg_data.get("public_key")
            pub_key = (
                _contained_subpath(run_dir, pub_key_rel, f"{CONFIG_NAME}.public_key")
                if isinstance(pub_key_rel, str) and pub_key_rel.strip()
                else None
            )
        except ScheduleError as exc:
            return _result("fail", f"invalid {CONFIG_NAME}: {exc}")

        if pub_key is None and not allow_unpinned:
            return _result(
                "fail",
                f"{CONFIG_NAME} omits required 'public_key' "
                "(set 'public_key' or explicit '\"allow_unpinned_key\": true')",
            )
        if pub_key is not None and not pub_key.is_file():
            return _result("fail", f"invalid {CONFIG_NAME}: public_key file not found at {pub_key_rel}")

        problems: list[str] = []
        for d in dirs:
            try:
                target_dir = _contained_subpath(run_dir, d.as_posix(), "schedule directory")
                found = check_directory(station, target_dir, rights_scope=rights_scope)
            except ScheduleError as exc:
                found = [f"inputs refused: {exc}"]
            problems.extend(f"{d.as_posix()}: {p}" for p in found)

        for r_rel in receipts:
            try:
                r_path = _contained_subpath(run_dir, r_rel.as_posix(), "receipt file")
                sched_dir_guess = r_path.parent.parent if r_path.parent.name == "receipts" else r_path.parent
                has_sched = (sched_dir_guess / "index.json").is_file()
                v = verify_day_receipt(
                    r_path,
                    public_key_path=pub_key,
                    schedule_dir=sched_dir_guess if has_sched else None,
                    station_path=station if station.is_file() else None,
                )
                if not v.ok:
                    problems.append(f"{r_rel.as_posix()}: {v.status}: {'; '.join(v.errors)}")
            except (AttestError, ScheduleError) as exc:
                problems.append(f"{r_rel.as_posix()}: {exc}")

        unpinned_note = (
            " [warning: allow_unpinned_key=true; receipts verified without pinned public_key]"
            if pub_key is None and allow_unpinned
            else ""
        )
        meta = {
            "allow_unpinned_key": bool(pub_key is None and allow_unpinned),
            "checked": [d.as_posix() for d in dirs],
            "receipts": [r.as_posix() for r in receipts],
            "station": station_rel,
        }
        if problems:
            return _result("fail", "schedule/receipt not verified: " + " | ".join(problems), meta)
        return _result(
            "pass",
            f"{len(dirs)} schedule dir(s) and {len(receipts)} receipt(s) verified, all ai_generated items disclosed"
            f"{unpinned_note}",
            meta,
        )

"""Quality gate ``broadcast_schedule_verified`` (entry-point group ``bernstein.gates``).

The gate looks at the schedule files among a task's changed files. A schedule directory is
one that holds an ``index.json`` of the schedule schema. The station file comes from
``broadcast.json`` in the run directory: ``{"station": "path/to/station.json"}``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bernstein.core.quality.gate_plugins import GatePlugin
from bernstein.core.quality.gate_runner import GateResult

from bernstein_broadcast.asrun import chain_status, read_entries
from bernstein_broadcast.schedule import (
    INDEX_SCHEMA,
    ScheduleError,
    disclosure_problems,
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


def _is_schedule_file(rel: str) -> bool:
    name = Path(rel).name
    return name in SCHEDULE_FILE or (len(name) == 15 and name.endswith(".json") and name[:4].isdigit() and name[4] == "-")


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


def check_directory(station: Path, directory: Path) -> list[str]:
    """Problems for one schedule directory: verification, disclosure of scheduled items, as-run chain."""
    problems: list[str] = []
    inp = load_inputs(station)  # raises ScheduleError, including for an undisclosed ai_generated entry
    found, _ = verify_schedule(inp, directory)
    problems.extend(found)
    index_path = directory / "index.json"
    if index_path.is_file():
        try:
            for d in json.loads(index_path.read_text(encoding="utf-8"))["days"]:
                for it in read_day(directory, d["date"])["items"]:
                    if it.get("origin") == "ai_generated" and not str(it.get("disclosure", "")).strip():
                        problems.append(f"{d['date']}: item {it['i']} ({it['ref']}) is ai_generated without disclosure")
            asrun = directory / "asrun.jsonl"
            if asrun.is_file():
                status = chain_status(read_entries(asrun), json.loads(index_path.read_text(encoding="utf-8"))["genesis"])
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
        dirs = schedule_dirs(sorted({Path(p).as_posix() for p in changed_files}), run_dir)
        if not dirs:
            return _result("pass", "no schedule files among the changed files (0 directories)", {"checked": []})
        config = run_dir / CONFIG_NAME
        try:
            station_rel = json.loads(config.read_text(encoding="utf-8"))["station"]
        except (OSError, ValueError, KeyError, TypeError):
            return _result("fail", f"schedule files changed but {CONFIG_NAME} with a 'station' path was not found in the run directory")
        station = run_dir / station_rel
        problems: list[str] = []
        for d in dirs:
            try:
                found = check_directory(station, run_dir / d)
            except ScheduleError as exc:
                found = [f"inputs refused: {exc}"]
            problems.extend(f"{d.as_posix()}: {p}" for p in found)
        meta = {"checked": [d.as_posix() for d in dirs], "station": station_rel}
        if problems:
            return _result("fail", "schedule not verified: " + " | ".join(problems), meta)
        return _result("pass", f"{len(dirs)} schedule directory(ies) verified, all ai_generated items disclosed", meta)

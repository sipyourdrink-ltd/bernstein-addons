"""Bernstein lifecycle hook (entry-point group ``bernstein.plugins``).

The hook only warns. Blocking is the job of the ``broadcast_schedule_verified`` gate.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from bernstein.plugins import hookimpl


class BroadcastPlugin:
    """After a task completes, report on stderr if the workspace's schedule no longer verifies."""

    @hookimpl
    def on_task_completed(self, task_id: str, role: str, result_summary: str) -> None:
        try:
            config = Path.cwd() / "broadcast.json"
            if not config.is_file():
                return
            from bernstein_broadcast.schedule import (
                ScheduleError,
                _contained_subpath,
                load_inputs,
                verify_schedule,
            )

            cwd = Path.cwd()
            data = json.loads(config.read_text(encoding="utf-8"))
            out = _contained_subpath(cwd, str(data.get("schedule", "schedule")), "broadcast.json.schedule")
            if not (out / "index.json").is_file():
                return
            try:
                station = _contained_subpath(cwd, str(data["station"]), "broadcast.json.station")
                rights_scope = str(data.get("rights_scope", "all"))
                problems, _ = verify_schedule(load_inputs(station, rights_scope=rights_scope), out)
            except ScheduleError as exc:
                problems = [f"inputs refused: {exc}"]
            if problems:
                print(f"broadcast: task {task_id}: schedule does not verify: {problems[0]}", file=sys.stderr)
        except Exception as exc:  # a hook must not break the task flow
            print(f"broadcast: on_task_completed: {type(exc).__name__}: {exc}", file=sys.stderr)

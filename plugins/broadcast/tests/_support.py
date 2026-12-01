"""Shared helpers for the unittest suite."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from bernstein_broadcast.cli import main
from bernstein_broadcast.demo import write_example


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class WorkspaceCase(unittest.TestCase):
    """A temporary workspace holding the example station and a compiled two-day schedule."""

    days = 2

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="broadcast-test-")
        self.root = Path(self._tmp.name).resolve()
        self.station = write_example(self.root / "station")
        self.out = self.root / "schedule"
        self.addCleanup(self._tmp.cleanup)

    def compile(self, days: int | None = None) -> None:
        code, _, err = run_cli(
            "compile", "--station", str(self.station), "--out", str(self.out), "--days", str(days or self.days)
        )
        self.assertEqual(code, 0, err)

    def edit_json(self, path: Path, fn) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        fn(data)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

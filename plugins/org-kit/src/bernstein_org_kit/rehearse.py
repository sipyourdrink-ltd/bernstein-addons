"""Offline, two-pass practice with fictional evidence and a hidden answer key."""

from __future__ import annotations

import argparse
import json

from bernstein_org_kit import OrgKitError
from bernstein_org_kit.kit import KIT_ROOT


def cases(workflow: str | None = None) -> dict[str, dict[str, str]]:
    """Read only packaged cases. An exercise is not evidence about a live task."""
    result = {}
    for path in sorted((KIT_ROOT / "rehearsals").glob("*.json")):
        if workflow is not None and path.stem != workflow:
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(row, dict)
            or set(row) != {"case", "gap", "check"}
            or not all(
                isinstance(value, str) and value.strip() for value in row.values()
            )
        ):
            raise OrgKitError(f"invalid rehearsal: {path.name}")
        if not (KIT_ROOT / "workflows" / path.name).is_file():
            raise OrgKitError(f"no workflow for rehearsal: {path.name}")
        result[path.stem] = row
    return result


def exercise(workflow: str, *, reveal: bool = False) -> dict[str, str]:
    row = cases(workflow).get(workflow)
    if row is None:
        raise OrgKitError(
            f"no packaged exercise for {workflow!r}. Run 'rehearse' to list cases."
        )
    card = {
        "workflow": workflow,
        "mode": "synthetic practice only",
        "case": row["case"],
        "question": "What does the record support? Is anything missing? Who should check it?",
    }
    if reveal:
        card.update(gap=row["gap"], check=row["check"])
    return card


def _run(args: argparse.Namespace) -> int:
    if not args.workflow:
        if args.reveal:
            raise OrgKitError("--reveal needs a workflow name")
        names = sorted(cases())
        print(json.dumps(names) if args.json else "\n".join(names))
        return 0
    card = exercise(args.workflow, reveal=args.reveal)
    if args.json:
        print(json.dumps(card, ensure_ascii=False, indent=2))
    else:
        print(
            f"{card['workflow']} · {card['mode']}\n\n{card['case']}\n\n{card['question']}"
        )
        if args.reveal:
            print(f"\nEvidence review\n{card['gap']}\n\nHuman check\n{card['check']}")
        else:
            print(
                f"\nCompare your answer with: bernstein-org-kit rehearse {args.workflow} --reveal"
            )
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "rehearse", help="Practice a packaged workflow on a fictional case."
    )
    parser.add_argument(
        "workflow", nargs="?", help="Packaged workflow to practice. Omit to list."
    )
    parser.add_argument(
        "--reveal", action="store_true", help="Display the finding and review step."
    )
    parser.add_argument(
        "--json", action="store_true", help="Print a JSON card or list."
    )
    parser.set_defaults(handler=_run)

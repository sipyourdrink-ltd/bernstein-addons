"""Read-only workflow advice from operator-declared stage digests."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from bernstein_org_kit import OrgKitError
from bernstein_org_kit.compiler import compile_workflow, ready_stages


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = sub.add_parser(
        "next",
        help="Show the next stages without starting an adapter.",
        description="Preview dependency readiness. No receipts or approvals are verified.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "workflow", help="Workflow name or path to a workflow JSON file."
    )
    parser.add_argument(
        "--accepted",
        action="append",
        default=[],
        metavar="STAGE=SHA256",
        help="Declare a stage and its artifact digest. Repeat for all accepted dependencies.",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        metavar="DIR",
        help="Use role and workflow overrides from this workspace.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=3,
        metavar="N",
        help="Show up to N dependency-ready stages (default 3).",
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit a machine-readable preview."
    )
    parser.set_defaults(handler=_handle)


def _declared(items: list[str], stages: dict[str, dict[str, Any]]) -> dict[str, str]:
    declared: dict[str, str] = {}
    for item in items:
        key, sep, digest = item.partition("=")
        if not sep or not key or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise OrgKitError(
                "--accepted requires STAGE=SHA256 with exactly 64 hex digits"
            )
        if key not in stages:
            raise OrgKitError(f"unknown stage {key!r} in --accepted")
        if key in declared:
            raise OrgKitError(f"duplicate stage {key!r} in --accepted")
        declared[key] = digest.lower()
    # Check after parsing so declaration order never changes the result.
    for key in sorted(declared):
        missing = sorted(set(stages[key]["depends_on"]) - declared.keys())
        if missing:
            raise OrgKitError(f"--accepted {key!r} requires {', '.join(missing)}")
    return declared


def _preview(args: argparse.Namespace) -> dict[str, Any]:
    if args.limit < 1:
        raise OrgKitError("--limit must be positive")
    workspace = args.workspace
    if workspace is not None and not workspace.is_dir():
        raise OrgKitError(f"workspace directory does not exist: {workspace}")
    if workspace is None and (Path.cwd() / "org" / "ORG.md").is_file():
        workspace = Path.cwd()
    plan = compile_workflow(args.workflow, workspace=workspace)
    stages = {s["id"]: s for s in plan["stages"]}
    declared = _declared(args.accepted, stages)
    ready = ready_stages(plan, set(declared))
    waiting = {
        key: sorted(set(stage["depends_on"]) - declared.keys())
        for key, stage in stages.items()
        if key not in declared and key not in ready
    }
    visible = []
    for key in ready[: args.limit]:
        stage = stages[key]
        visible.append(
            {
                "id": key,
                "role": stage["role"],
                "approval_gates": stage["approval_gates"],
                "depends_on": stage["depends_on"],
                "instruction": stage.get("instruction"),
            }
        )
    return {
        "workflow": plan["workflow"],
        "plan_hash": plan["plan_hash"],
        "receipts_verified": False,
        "approvals_verified": False,
        "declared": declared,
        "stage_count": len(stages),
        "ready_count": len(ready),
        "ready": visible,
        "waiting_on": waiting,
        "brief": plan.get("brief"),
    }


def _handle(args: argparse.Namespace) -> int:
    result = _preview(args)
    if args.json:
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0

    total = result["ready_count"]
    print(
        f"{result['workflow']} | {len(result['declared'])}/{result['stage_count']} declared"
        f" | {total} dependency-ready"
    )
    print("Preview only. Receipts and approvals are unverified.")
    if brief := result["brief"]:
        print("Inputs:", brief["inputs"])
        print("Deliverable:", brief["deliverable"])
        print("Block if", brief["blocked_if"])
    for row in result["ready"]:
        gates = ", ".join(row["approval_gates"]) or "none listed"
        print(f"- {row['id']} ({row['role']}) | human gates: {gates}")
        if row["instruction"]:
            print("  " + row["instruction"])
    if len(result["ready"]) < total:
        print(f"Showing {len(result['ready'])} of {total}. Increase --limit for more.")
    if waiting := result["waiting_on"]:
        key = next(iter(waiting))
        print(f"{len(waiting)} waiting | {key} needs {', '.join(waiting[key])}")
    return 0

"""Build a static, read-only distribution from the installed kit, never a workspace."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from bernstein_org_kit import OrgKitError
from bernstein_org_kit.compiler import compile_workflow_data
from bernstein_org_kit.kit import (
    KIT_ROOT,
    role_rows,
    scenario_rows,
    sop_rows,
    workflow_rows,
)
from bernstein_org_kit.rehearse import cases

_REPO = "https://github.com/sipyourdrink-ltd/bernstein-addons"


def _encode(data: object) -> bytes:
    return (
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    ).encode()


def build_catalog(source_commit: str) -> dict[str, bytes]:
    """Return relative JSON paths and exact UTF-8 bytes. The caller declares the revision."""
    if not re.fullmatch("[0-9a-f]{40}", source_commit):
        raise OrgKitError("use a full lowercase source commit SHA")
    source = f"{_REPO}/tree/{source_commit}/plugins/org-kit"
    files: dict[str, bytes] = {}

    def add(group: str, key: str, record: dict[str, Any]) -> dict[str, str]:
        if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]*", key):
            raise OrgKitError(f"invalid catalog ID {key!r}")
        path = f"{group}/{key}.json"
        if path in files:
            raise OrgKitError(f"duplicate catalog record {path}")
        data = files[path] = _encode(record)
        return {"id": key, "path": path, "sha256": hashlib.sha256(data).hexdigest()}

    for group in ("roles", "sops", "workflows", "rehearsals", "scenarios.json"):
        entry = KIT_ROOT / group
        if entry.is_symlink() or (
            entry.is_dir() and any(p.is_symlink() for p in entry.iterdir())
        ):
            raise OrgKitError(f"unexpected symlink in packaged {group}")

    roles = role_rows()
    sops = sop_rows()
    roles_by_name = {r.role: r for r in roles}
    sop_ids = {s.id for s in sops}
    index: dict[str, Any] = {
        "version": 1,
        "license": "Apache-2.0",
        "source": source,
        "source_verified": False,
        "mode": "reference-only",
        "roles": [],
        "sops": [],
        "workflows": [],
        "answers": [],
    }
    for group, items in (("roles", roles), ("sops", sops)):
        for doc in items:
            fields = asdict(doc)
            del fields["path"]
            key = fields["role"] if group == "roles" else fields["id"]
            index[group].append(add(group, key, fields))

    scenarios: dict[str, list[dict[str, Any]]] = {}
    ids: set[str] = set()
    for row in scenario_rows():
        if not row.id or row.id in ids or (row.sop and row.sop not in sop_ids):
            raise OrgKitError(f"check scenario {row.id!r} and its SOP")
        ids.add(row.id)
        scenarios.setdefault(row.workflow, []).append(asdict(row))
    practice = cases()
    graphs = workflow_rows()
    names = {wf.name for wf in graphs}
    if names != set(practice) or names != set(scenarios):
        raise OrgKitError(
            "each workflow needs a practice case and at least one scenario"
        )
    for wf in graphs:
        # A workflow slug can also be a local filename. Never resolve it against cwd.
        raw = json.loads(wf.path.read_text(encoding="utf-8"))
        plan = compile_workflow_data(
            raw, roles_by_name=roles_by_name, require_known_roles=True
        )
        common = {
            "id": wf.name,
            "kind": "brief" if "brief" in plan else "graph",
            "scenarios": scenarios[wf.name],
        }
        exercise = practice[wf.name]
        card = {
            **common,
            "mode": "reference-only",
            "source": source,
            "version": 1,
            "plan_hash": plan["plan_hash"],
            "brief": plan.get("brief"),
            "completion_nodes": plan["completion_nodes"],
            "stages": [
                {
                    k: stage.get(k)
                    for k in (
                        "id",
                        "role",
                        "depends_on",
                        "instruction",
                        "timeout_seconds",
                        "approval_gates",
                    )
                }
                for stage in plan["stages"]
            ],
            "case": exercise["case"],
        }
        index["workflows"].append({**common, **add("workflows", wf.name, card)})
        key = {k: exercise[k] for k in ("gap", "check")}
        index["answers"].append(add("answers", wf.name, {"id": wf.name, **key}))
    # Small entry point for clients that cannot load the whole directory.
    groups: dict[str, list[dict[str, str]]] = {}
    for item in index["workflows"]:
        for situation in item["scenarios"]:
            groups.setdefault(situation["department"], []).append(
                {
                    "workflow": item["id"],
                    "title": situation["title"],
                    "kind": item["kind"],
                    "path": item["path"],
                    "sha256": item["sha256"],
                }
            )
    topics = [
        add("departments", department, {"scenarios": rows})
        for department, rows in sorted(groups.items())
    ]
    files["departments.json"] = _encode(
        {"version": 1, "source": source, "departments": topics}
    )
    index["departments"] = topics
    index["directory_sha256"] = hashlib.sha256(files["departments.json"]).hexdigest()
    files["index.json"] = _encode(index)
    return files


def _export(args: argparse.Namespace) -> int:
    files = build_catalog(args.source_commit)
    target = args.directory
    target.mkdir(exist_ok=False)
    # Write the index last so an interrupted export cannot advertise missing files.
    for path, data in files.items():
        destination = target / path
        destination.parent.mkdir(exist_ok=True)
        with destination.open("xb") as output:
            output.write(data)
    print(target / "index.json")
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "export", help="Export the packaged catalog as read-only JSON data."
    )
    parser.add_argument(
        "directory", type=Path, help="New directory under an existing parent."
    )
    parser.add_argument(
        "--source-commit", required=True, help="Declared full source SHA, not verified."
    )
    parser.set_defaults(handler=_export)

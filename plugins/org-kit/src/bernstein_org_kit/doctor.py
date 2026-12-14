"""Read-only checks for an initialized org-kit workspace, including in-place upgrades."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from bernstein_org_kit.compiler import CompileError, compile_workflow_data
from bernstein_org_kit.kit import parse_frontmatter
from bernstein_role_pack.config import ConfigError, load_config

_POLICY = Path(".sdd/role-pack/roles.toml")
_SCHEMA = Path("templates/workflow.schema.json")


def _unique_object(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
    )
    if not isinstance(value, dict):
        raise TypeError("expected a JSON object")
    return value


def _check_policy(root: Path, managers: dict[str, str], errors: list[str]) -> None:
    # Use this workspace's local policy even if a different pack home is exported.
    try:
        policy = load_config(root / _POLICY.parent)
    except (
        ConfigError,
        OSError,
        ValueError,
        AttributeError,
        TypeError,
        OverflowError,
    ) as exc:
        errors.append(f"{_POLICY}: invalid policy ({exc})")
        return
    if policy is None:
        errors.append(f"{_POLICY}: missing local policy")
        return

    active = set(managers) | {"owner"}
    defined = set(policy.roles)
    assigned = {
        role for principal, role in policy.principals.items() if principal.strip()
    }
    for role in sorted(active - defined):
        errors.append(f"{_POLICY}: missing active role {role!r}")
    for role in sorted(defined - active):
        errors.append(f"{_POLICY}: role {role!r} has no local charter")
    for role in sorted(active & defined):
        if policy.reports_to(role) != managers.get(role):
            errors.append(
                f"{_POLICY}: reports_to for {role!r} disagrees with the local hierarchy"
            )
        if role not in assigned:
            errors.append(f"{_POLICY}: no principal assigned to {role!r}")
        if role != "owner" and not any(
            policy.may_review(peer, role) for peer in (active & assigned) - {role}
        ):
            errors.append(
                f"{_POLICY}: no independent reviewer with a principal for {role!r}"
            )


def _check_template(root: Path, errors: list[str]) -> None:
    # Detect skipped older templates without attempting to implement JSON Schema.
    try:
        schema = _read_json(root / _SCHEMA)
        props = schema["properties"]
        brief = props["brief"]
        fields = {"inputs", "deliverable", "blocked_if"}
        node = props["nodes"]["additionalProperties"]
        if not (
            fields <= set(brief["required"])
            and fields <= set(brief["properties"])
            and "instruction" in node["properties"]
            and "brief" in schema["if"]["required"]
            and "instruction"
            in schema["then"]["properties"]["nodes"]["additionalProperties"]["required"]
        ):
            raise ValueError("incomplete brief or instruction definition")
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        errors.append(f"{_SCHEMA}: missing or incompatible brief schema ({exc})")


def _check_scenarios(
    root: Path, workflows: set[str], briefs: set[str], sops: set[str], errors: list[str]
) -> int:
    path = root / "scenarios.json"
    if not path.exists() and not briefs:
        return 0  # The smaller presets do not install a scenario index.
    try:
        rows = _read_json(path).get("scenarios")
        if not isinstance(rows, list):
            raise TypeError("expected a scenarios array")
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        errors.append(f"{path.name}: {exc}")
        return 0

    seen: set[str] = set()
    linked: set[str] = set()
    for index, row in enumerate(rows):
        label = f"{path.name} row {index + 1}"
        if not isinstance(row, dict) or not all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("id", "title", "department", "workflow")
        ):
            errors.append(
                f"{label}: expected non-empty id, title, department and workflow"
            )
            continue
        key = row["id"].strip().casefold()
        if key in seen:
            errors.append(f"{label}: duplicate scenario id {key!r}")
        seen.add(key)
        name = row["workflow"]
        linked.add(name)
        if name not in workflows:
            errors.append(f"{label}: unknown local workflow {name!r}")
        sop = row.get("sop")
        if sop is not None and (not isinstance(sop, str) or sop.casefold() not in sops):
            errors.append(f"{label}: unknown local SOP {sop!r}")
    unlisted = sorted(briefs - linked)
    if unlisted:
        errors.append(
            f"{path.name}: {len(unlisted)} brief workflow(s) missing from the index, "
            f"including {unlisted[0]!r}. Check for a skipped scenario file."
        )
    return len(rows)


def diagnose(workspace: Path) -> dict[str, Any]:
    """Check local catalog consistency without loading packaged fallback files."""
    root = Path(workspace)
    errors: list[str] = []
    managers: dict[str, str] = {}
    sops: set[str] = set()
    workflows: set[str] = set()
    briefs: set[str] = set()

    if not (root / "org" / "ORG.md").is_file():
        errors.append("org/ORG.md: missing workspace marker")

    for path in sorted((root / "roles").glob("*.md")):
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
            role, manager = meta.get("role"), meta.get("reports_to")
            if not all(isinstance(v, str) and v.strip() for v in (role, manager)):
                raise ValueError("missing role or reports_to in frontmatter")
            if role == "owner" or role in managers:
                raise ValueError(f"reserved or duplicate role {role!r}")
            managers[role] = manager
        except (OSError, ValueError) as exc:
            errors.append(f"roles/{path.name}: {exc}")
    if not managers:
        errors.append("roles/: no local role charters")
    for role, manager in managers.items():
        if manager != "owner" and manager not in managers:
            errors.append(f"roles/: {role!r} reports to missing role {manager!r}")
    for manager, count in Counter(managers.values()).items():
        if count > 7:
            errors.append(f"roles/: {manager!r} has {count} direct reports (maximum 7)")
    _check_policy(root, managers, errors)

    for path in sorted((root / "workflows").glob("*.json")):
        try:
            data = _read_json(path)
            plan = compile_workflow_data(data)
            name = plan["workflow"]
            if name != path.stem:
                raise ValueError(f"workflow name {name!r} differs from file stem")
            workflows.add(name)
            if "brief" in data:
                briefs.add(name)
            for stage in plan["stages"]:
                if stage["role"] not in managers:
                    errors.append(
                        f"workflows/{path.name}: stage {stage['id']!r} needs missing local role {stage['role']!r}"
                    )
        except (CompileError, OSError, ValueError, TypeError, RecursionError) as exc:
            errors.append(f"workflows/{path.name}: {exc}")
    if not workflows:
        errors.append("workflows/: no valid local workflows")
    if briefs:
        _check_template(root, errors)

    for path in sorted((root / "sops").glob("*.md")):
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
            sid = meta.get("id")
            if not isinstance(sid, str) or not sid.strip() or sid.casefold() in sops:
                raise ValueError("missing or duplicate SOP id")
            sops.add(sid.casefold())
            participants = meta.get("participants", ())
            if isinstance(participants, str):
                participants = (participants,)
            for role in (meta.get("owner_role"), *participants):
                if role not in managers:
                    errors.append(f"sops/{path.name}: unknown local role {role!r}")
            wf = meta.get("workflow", "none")
            if not isinstance(wf, str) or (wf != "none" and wf not in workflows):
                raise ValueError(f"unknown local workflow {wf!r}")
        except (OSError, ValueError) as exc:
            errors.append(f"sops/{path.name}: {exc}")

    scenarios = _check_scenarios(root, workflows, briefs, sops, errors)
    return {
        "workspace": str(root),
        "ok": not errors,
        "counts": {
            "roles": len(managers),
            "workflows": len(workflows),
            "scenarios": scenarios,
        },
        "errors": errors,
    }


def _run(args: argparse.Namespace) -> int:
    report = diagnose(args.workspace)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "OK" if report["ok"] else "FAILED"
        counts = ", ".join(f"{v} {k}" for k, v in report["counts"].items())
        print(f"{status} {report['workspace']} ({counts})")
        for message in report["errors"]:
            print(f"- {message}")
        if not report["ok"]:
            print(
                "Compare with a fresh workspace and review changes before updating local policy."
            )
    return 0 if report["ok"] else 1


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "doctor", help="Check a local org-kit workspace without modifying it."
    )
    parser.add_argument(
        "workspace",
        type=Path,
        metavar="WORKSPACE",
        help="Local org-kit workspace to inspect.",
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit a structured diagnostic report."
    )
    parser.set_defaults(handler=_run)

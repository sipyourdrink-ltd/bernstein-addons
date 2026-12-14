"""Compare paired offline trials against a frozen protocol. No deployments or approvals."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from bernstein_org_kit import OrgKitError

METRICS = ("elapsed_ms", "review_ms", "cost_microusd")


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise OrgKitError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise OrgKitError(f"invalid JSON in {path}: {exc}") from None
    if not isinstance(data, dict):
        raise OrgKitError(f"expected an object in {path}")
    return data


def _fields(obj, fields, label):
    if not isinstance(obj, dict) or set(obj) != set(fields):
        raise OrgKitError(f"{label} requires exactly {', '.join(fields)}")


def protocol_hash(doc: dict) -> str:
    """Bind the case roster, two plans, chosen metric and ceilings before the run."""
    _fields(doc, ("baseline", "candidate", "cases", "priority", "ceilings"), "protocol")
    for field in ("baseline", "candidate"):
        if not isinstance(doc[field], str) or not re.fullmatch(
            r"[a-f0-9]{64}", doc[field]
        ):
            raise OrgKitError(f"{field} requires a lowercase SHA-256 plan hash")
    if doc["baseline"] == doc["candidate"]:
        raise OrgKitError("two distinct plans are required")
    cases = doc["cases"]
    if (
        not isinstance(cases, list)
        or len(cases) < 2
        or not all(
            isinstance(s, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", s)
            for s in cases
        )
        or len(cases) != len(set(cases))
    ):
        raise OrgKitError("use at least two distinct lowercase case IDs")
    _fields(doc["ceilings"], METRICS, "ceilings")
    if doc["priority"] not in METRICS or any(
        type(v) is not int or v < 0 for v in doc["ceilings"].values()
    ):
        raise OrgKitError("choose a valid priority and nonnegative integer totals")
    canonical = json.dumps(doc, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def compare(protocol: dict, observations: dict) -> dict[str, Any]:
    digest = protocol_hash(protocol)
    _fields(observations, ("protocol_sha256", "rows"), "observations")
    if observations["protocol_sha256"] != digest:
        raise OrgKitError("protocol changed or results refer to another trial")
    names = {protocol[k]: k for k in ("baseline", "candidate")}
    pending = {(plan, case) for plan in names for case in protocol["cases"]}
    rows = observations["rows"]
    if not isinstance(rows, list) or len(rows) != len(pending):
        raise OrgKitError("expected exactly one observation per plan and case")
    totals = {name: dict.fromkeys(METRICS, 0) for name in names.values()}
    failures = []
    for row in rows:
        _fields(row, ("plan", "case", "passed", *METRICS), "observation")
        key = row["plan"], row["case"]
        if not all(isinstance(v, str) for v in key) or key not in pending:
            raise OrgKitError("unknown or duplicate plan and case pair")
        pending.remove(key)
        if type(row["passed"]) is not bool or any(
            type(row[m]) is not int or row[m] < 0 for m in METRICS
        ):
            raise OrgKitError(
                "expected a boolean outcome and nonnegative integer measurements"
            )
        name = names[row["plan"]]
        if name == "candidate" and not row["passed"]:
            failures.append(row["case"])
        for metric in METRICS:
            totals[name][metric] += row[metric]
    deltas = {m: totals["candidate"][m] - totals["baseline"][m] for m in METRICS}
    priority = protocol["priority"]
    reasons = [f"failed case {case}" for case in sorted(failures)]
    reasons.extend(
        f"exceeded {m} budget"
        for m in METRICS
        if totals["candidate"][m] > protocol["ceilings"][m]
    )
    if deltas[priority] >= 0:
        reasons.append(f"no reduction in {priority}")
    return {
        "protocol_sha256": digest,
        "pairs": len(protocol["cases"]),
        "priority": priority,
        "totals": totals,
        "candidate_minus_baseline": deltas,
        "decision": "hold" if reasons else "review_candidate",
        "reasons": reasons,
        "human_review_required": True,
    }


def _run(args: argparse.Namespace) -> int:
    protocol = _read(args.protocol)
    if args.results is None:
        print(protocol_hash(protocol))
        return 0
    report = compare(protocol, _read(args.results))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{report['decision']} · {report['pairs']} pairs · human review required")
        for reason in report["reasons"]:
            print(f"- {reason}")
        for metric, delta in report["candidate_minus_baseline"].items():
            print(f"{metric}: {delta:+d}")
    return 2 if report["decision"] == "hold" else 0


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "trial", help="Freeze a protocol or compare paired offline measurements."
    )
    p.add_argument(
        "protocol", type=Path, help="JSON protocol with case IDs, hashes and budgets."
    )
    p.add_argument(
        "results",
        type=Path,
        nargs="?",
        help="Paired results. Omit to print the protocol digest.",
    )
    p.add_argument(
        "--json", action="store_true", help="Print a machine-readable comparison."
    )
    p.set_defaults(handler=_run)

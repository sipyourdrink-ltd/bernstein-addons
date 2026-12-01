"""Command line: bernstein-broadcast.

Exit codes: 0 success, 1 verification / attestation / receipt mismatch, 2 refused input.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from bernstein_broadcast import asrun, attest
from bernstein_broadcast.schedule import (
    RIGHTS_SCOPES,
    ScheduleError,
    audit_schedule,
    compile_days,
    describe,
    find_at,
    load_inputs,
    read_day,
    verify_schedule,
)


def _common() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--station", type=Path, default=Path("station.json"), help="station file (default: station.json)")
    p.add_argument("--out", type=Path, default=Path("schedule"), help="schedule directory (default: schedule)")
    p.add_argument(
        "--rights-scope",
        choices=list(RIGHTS_SCOPES),
        default="all",
        help="catalog rights filter: 'all' (default) or 'world'",
    )
    return p


def _parser() -> argparse.ArgumentParser:
    common = _common()
    p = argparse.ArgumentParser(
        prog="bernstein-broadcast",
        description=(
            "Reproducible, hash-chained broadcast schedules, as-run reconciliation, "
            "and Bernstein run-receipt/v1 attestation."
        ),
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("compile", parents=[common], help="compile day schedules")
    s.add_argument("--days", type=int, default=7, help="number of days (default 7)")
    s.add_argument("--from", dest="from_", help="first date YYYY-MM-DD (default: the station epoch)")

    sub.add_parser("verify", parents=[common], help="recompute everything and compare byte for byte")

    s = sub.add_parser("audit", parents=[common], help="compute pool coverage and habitual-listener repeat KPIs")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("now", parents=[common], help="what is on air")
    s.add_argument("--at", help="ISO 8601 time with offset or epoch seconds (default: current time)")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("explain", parents=[common], help="print one day, one line per item")
    s.add_argument("date")
    s.add_argument("--limit", type=int, default=40)

    a = sub.add_parser("asrun", help="as-run log").add_subparsers(dest="asrun_cmd", required=True)
    s = a.add_parser("append", parents=[common], help="record what actually aired")
    s.add_argument("--item", help="scheduled item hash")
    s.add_argument("--start", required=True, help="actual start: epoch seconds or ISO 8601 with offset")
    s.add_argument("--end", required=True, help="actual end")
    s.add_argument("--unscheduled", action="store_true", help="record an item that is not in the schedule")
    s.add_argument("--label", help="description of an unscheduled item")
    s.add_argument("--date", help="schedule date of an unscheduled item")
    s.add_argument("--log", type=Path, help="as-run file (default: <out>/asrun.jsonl)")

    s = sub.add_parser("reconcile", parents=[common], help="compare a scheduled day with the as-run log")
    s.add_argument("date")
    s.add_argument(
        "--tolerance-s", type=float, default=asrun.DEFAULT_TOLERANCE_S, help="start deviation counted as on time"
    )
    s.add_argument("--log", type=Path)
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("keygen", help="generate a local Ed25519 signing keypair and .well-known JWKS")
    s.add_argument("--private-out", type=Path, required=True, help="output path for 0600 PKCS#8 PEM private key")
    s.add_argument("--public-out", type=Path, help="optional output path for PEM public key")
    s.add_argument("--jwks-out", type=Path, help="optional output path for RFC 8037 JWKS JSON")
    s.add_argument("--kid", help="optional key id (default: bcast-<sha256[:16]>)")
    s.add_argument("--force", action="store_true", help="overwrite existing output files")

    s = sub.add_parser("attest", parents=[common], help="sign one broadcast day as a Bernstein run-receipt/v1")
    s.add_argument("date", help="broadcast date YYYY-MM-DD")
    s.add_argument("--key-file", type=Path, help="Ed25519 private key file (0600 PKCS#8 PEM or 32-byte seed)")
    s.add_argument("--key-env", help="env var holding PEM / raw:<hex> / rawb64:<b64> Ed25519 private key")
    s.add_argument("--kid", help="explicit key id override")
    s.add_argument("--log", type=Path, help="as-run file (default: <out>/asrun.jsonl)")
    s.add_argument("--silences", type=Path, help="optional aircheck silences.jsonl to bind")
    s.add_argument(
        "--aircheck", type=Path, action="append", default=[], help="optional Opus/audio aircheck file(s) to bind"
    )
    s.add_argument("--tolerance-s", type=float, default=asrun.DEFAULT_TOLERANCE_S)
    s.add_argument("--require-complete", action="store_true", help="refuse if any scheduled item was missed or extra")
    s.add_argument("--run-id", help="explicit run_id override (default: <station>[-<scope>]-<date>)")
    s.add_argument("--receipt-out", type=Path, help="output receipt path (default: <out>/receipts/<date>.receipt.json)")
    s.add_argument("--json", action="store_true")

    s = sub.add_parser("verify-receipt", help="verify a broadcast run-receipt/v1 offline (plus optional live files)")
    s.add_argument("receipt", type=Path, help="path to <date>.receipt.json")
    s.add_argument("--public-key", type=Path, help="pinned PEM public key or JWK/JWKS JSON")
    s.add_argument("--station", type=Path, help="optional station.json on disk to cross-check against spine")
    s.add_argument("--out", type=Path, help="optional schedule directory on disk to cross-check against spine")
    s.add_argument("--log", type=Path, help="optional asrun.jsonl path override when --out is given")
    s.add_argument("--silences", type=Path, help="optional silences.jsonl on disk to cross-check against spine")
    s.add_argument("--json", action="store_true")

    sub.add_parser("demo", help="compile, verify, log, reconcile, attest, and offline-verify in a temporary directory")
    return p


def _compile(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station, rights_scope=a.rights_scope)
    start = date.fromisoformat(a.from_) if a.from_ else date.fromisoformat(inp.station["epoch"])
    days = compile_days(inp, a.out, start, a.days)
    n = sum(len(d["items"]) for d in days)
    relaxed = sum(1 for d in days for it in d["items"] if it.get("relaxed"))
    print(
        f"compiled {len(days)} days ({days[0]['date']}..{days[-1]['date']}), {n} items, "
        f"{relaxed} with relaxed rules; head {days[-1]['head'][:16]}"
    )
    return 0


def _verify(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station, rights_scope=a.rights_scope)
    problems, checked = verify_schedule(inp, a.out)
    for p in problems:
        print(f"MISMATCH {p}")
    if problems:
        print(f"FAILED: {len(problems)} problem(s), {checked} day files checked; first: {problems[0]}")
        return 1
    print(f"verified: {checked} day files match a fresh recompute from the epoch")
    return 0


def _audit(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station, rights_scope=a.rights_scope)
    report = audit_schedule(inp, a.out)
    if a.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    else:
        h = report["habitual"]
        rep7 = "n/a" if h["h3_rep7"] is None else f"{100 * h['h3_rep7']:.1f}%"
        ov = "n/a" if h["h3_overlap"] is None else f"{100 * h['h3_overlap']:.1f}%"
        print(
            f"audit {report['station']} ({report['days']}d): {report['item_plays']} plays, "
            f"{report['distinct_items']} distinct items, 3h day-over-day overlap {ov}, 7d repeat {rep7}"
        )
    return 0


def _now(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station, rights_scope=a.rights_scope)
    at = asrun.parse_time(a.at) if a.at else int(datetime.now(UTC).timestamp())
    day, it = find_at(a.out, at)
    if it is None or day is None:
        raise ScheduleError("nothing scheduled at that time; run compile")
    if a.json:
        print(json.dumps({"date": day["date"], "offset_s": at - it["t"], "item": it}, sort_keys=True))
    else:
        print(day["date"], it["p"], f"+{at - it['t']}s/{it['d']}s", describe(inp, it), f"[origin: {it['origin']}]")
    return 0


def _explain(a: argparse.Namespace) -> int:
    inp = load_inputs(a.station, rights_scope=a.rights_scope)
    day = read_day(a.out, a.date)
    for it in day["items"][: a.limit]:
        local = datetime.fromtimestamp(it["t"], inp.tz).strftime("%H:%M:%S")
        rel = f"  [relaxed: {','.join(it['relaxed'])}]" if it.get("relaxed") else ""
        tag = f"  [{it['origin']}" + (f": {it['disclosure']}" if it.get("disclosure") else "") + "]"
        print(f"{local} {it['p']:10} {it['d']:5}s {describe(inp, it)}{tag}{rel}")
    return 0


def _append(a: argparse.Namespace) -> int:
    if bool(a.item) == bool(a.unscheduled):
        raise ScheduleError("give either --item HASH or --unscheduled --label TEXT --date DATE")
    log = a.log or a.out / "asrun.jsonl"
    e = asrun.append_entry(
        a.out, log, a.item, asrun.parse_time(a.start), asrun.parse_time(a.end), label=a.label, date=a.date
    )
    dev = "n/a" if e["deviation_s"] is None else f"{e['deviation_s']}s"
    print(f"as-run entry {e['seq']}: {e['item'] or e['label']} deviation {dev}; chain head {e['h'][:16]}")
    return 0


def _reconcile(a: argparse.Namespace) -> int:
    rec = asrun.reconcile(a.out, a.log or a.out / "asrun.jsonl", a.date, a.tolerance_s)
    if a.json:
        print(json.dumps(rec, sort_keys=True, indent=2))
    else:
        c = rec["counts"]
        print(
            f"{rec['date']}: scheduled {c['scheduled']}, on_time {c['on_time']}, late {c['late']}, early {c['early']}, "
            f"missed {c['missed']}, extra {c['extra']}"
        )
        print(
            f"as-run chain: {'intact' if rec['asrun']['chain']['ok'] else 'BROKEN'} ({rec['asrun']['chain']['detail']})"
        )
        for key in ("late", "early", "missed", "extra"):
            for row in rec[key][:10]:
                print(f"  {key}: {json.dumps(row, sort_keys=True)}")
    return 0 if rec["asrun"]["chain"]["ok"] else 1


def _keygen(a: argparse.Namespace) -> int:
    signer = attest.generate_keypair_files(
        a.private_out,
        public_pem_out=a.public_out,
        jwks_out=a.jwks_out,
        kid=a.kid,
        force=a.force,
    )
    print(f"generated Ed25519 keypair kid={signer.kid}: private={a.private_out} (0600)")
    return 0


def _attest(a: argparse.Namespace) -> int:
    signer = attest.resolve_signer(key_file=a.key_file, key_env=a.key_env, kid=a.kid)
    out_receipt = a.receipt_out or (a.out / "receipts" / f"{a.date}.receipt.json")
    sealed = attest.attest_day(
        station_path=a.station,
        schedule_dir=a.out,
        day_date=a.date,
        signer=signer,
        asrun_path=a.log,
        silences_path=a.silences,
        aircheck_files=a.aircheck,
        rights_scope=a.rights_scope,
        tolerance_s=a.tolerance_s,
        require_complete_asrun=a.require_complete,
        run_id=a.run_id,
        output_path=out_receipt,
    )
    if a.json:
        print(
            json.dumps(
                {
                    "date": sealed.date,
                    "journal_head": sealed.journal_head,
                    "key_id": sealed.key_id,
                    "path": str(sealed.receipt_path),
                    "receipt_sha256": sealed.receipt_sha256,
                    "run_id": sealed.run_id,
                    "spine_head": sealed.spine_head,
                },
                sort_keys=True,
                indent=2,
            )
        )
    else:
        print(
            f"attested {sealed.run_id}: sha256={sealed.receipt_sha256[:16]} "
            f"journal={len(sealed.receipt['journal']['events'])} spine={len(sealed.receipt['spine']['entries'])} "
            f"kid={sealed.key_id} -> {sealed.receipt_path}"
        )
    return 0


def _verify_receipt(a: argparse.Namespace) -> int:
    res = attest.verify_day_receipt(
        a.receipt,
        public_key_path=a.public_key,
        schedule_dir=a.out,
        station_path=a.station,
        asrun_path=a.log,
        silences_path=a.silences,
    )
    if a.json:
        print(
            json.dumps(
                {
                    "divergent_step": res.divergent_step,
                    "errors": res.errors,
                    "journal_events": res.journal_events,
                    "key_id": res.key_id,
                    "ok": res.ok,
                    "receipt_sha256": res.receipt_sha256,
                    "run_id": res.run_id,
                    "spine_entries": res.spine_entries,
                    "status": res.status,
                },
                sort_keys=True,
                indent=2,
            )
        )
    elif res.ok:
        print(
            f"verified receipt {res.run_id}: status=ok journal={res.journal_events} "
            f"spine={res.spine_entries} kid={res.key_id} sha256={res.receipt_sha256[:16]}"
        )
    else:
        print(f"FAILED receipt {res.run_id or a.receipt}: status={res.status} errors={'; '.join(res.errors)}")
    return 0 if res.ok else 1


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    try:
        if a.cmd == "demo":
            from bernstein_broadcast.demo import run_demo

            return run_demo()
        if a.cmd == "asrun":
            return _append(a)
        handler = {
            "compile": _compile,
            "verify": _verify,
            "audit": _audit,
            "now": _now,
            "explain": _explain,
            "reconcile": _reconcile,
            "keygen": _keygen,
            "attest": _attest,
            "verify-receipt": _verify_receipt,
        }
        return handler[a.cmd](a)
    except (ScheduleError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

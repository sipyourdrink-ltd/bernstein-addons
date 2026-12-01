"""Attest a reconciled broadcast day as an Ed25519-signed Bernstein `run-receipt/v1`.

A signed receipt produced here is byte-deterministic for fixed inputs and verifies
offline both with `bernstein.core.replay.run_receipt.verify_run_receipt` and with
`mcp.bernstein.run`'s stateless `verify_receipt` / `verify_chain` tools — requiring
zero changes to `bernstein` core or `mcp.bernstein.run`.

Security & Fail-Closed Guarantees
---------------------------------
1. Before signing, `attest_day` verifies the full schedule chain from the station
   epoch (`verify_schedule`), checks every `ai_generated` disclosure, verifies the
   full `asrun.jsonl` hash chain (`asrun.chain_status`), and validates optional
   `silences.jsonl` rows strictly line by line (never skipping a malformed line).
2. Private keys are loaded via explicit `--key-file` (PKCS#8 PEM or 32-byte raw seed)
   or `--key-env VAR` (with best-effort environment scrubbing so child processes never
   inherit the secret). On POSIX systems, `--key-file` refuses group/world-readable
   private keys unless `allow_insecure_permissions=True` is passed explicitly.
3. Offline verification (`verify_day_receipt`) delegates to Bernstein's own
   `verify_run_receipt` (enforcing `schema`, `journal_chain`, `journal_head`,
   `spine_chain`, `spine_head`, `subject_binding`, and `signature` + optional
   out-of-band PEM/JWKS key pinning) and optionally cross-checks the embedded
   artifact digests against live files on disk (`--out` / `--station`).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from bernstein_broadcast import __version__, asrun
from bernstein_broadcast.schedule import (
    ScheduleError,
    atomic_write_text,
    load_inputs,
    read_day,
    read_index,
    verify_schedule,
)

RUN_RECEIPT_SCHEMA_VERSION = "1.1.0"
RUN_RECEIPT_TYPE = "https://bernstein.run/attestations/run-receipt/v1"
RUN_RECEIPT_PAYLOAD_TYPE = "application/vnd.bernstein.run-receipt+json"
HASH_PROFILE_LEGACY = "py-json-v1"
SPINE_V2_DOMAIN = b"bernstein:lineage:v2"
LOADED_EXTENSION_SET_SCHEMA_VERSION = "1.0.0"
PRODUCER_NAME = "bernstein-broadcast"

SIGNING_KEY_FILE_ENV = "BERNSTEIN_BROADCAST_SIGNING_KEY_PATH"
SIGNING_KEY_ENV_VAR = "BERNSTEIN_BROADCAST_SIGNING_KEY_ENV"
SIGNING_KID_ENV = "BERNSTEIN_BROADCAST_SIGNING_KID"

_RUN_ID_SAFE_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_NON_DETERMINISTIC_JOURNAL_FIELDS = frozenset({"ts", "elapsed_s", "index", "prev_hash", "payload_hash", "event_hash"})


class AttestError(ScheduleError):
    """Refusal during key loading, broadcast-day attestation, or receipt verification."""


@dataclass(frozen=True, slots=True)
class BroadcastSigner:
    """Self-validating Ed25519 signer holding no file handles after construction."""

    _private_key: Ed25519PrivateKey
    kid: str

    def sign(self, payload: bytes) -> bytes:
        return self._private_key.sign(payload)

    def public_key(self) -> Ed25519PublicKey:
        return self._private_key.public_key()

    def public_key_jwk(self) -> dict[str, str]:
        raw = self.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        x = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
        return {
            "alg": "EdDSA",
            "crv": "Ed25519",
            "kid": self.kid,
            "kty": "OKP",
            "use": "sig",
            "x": x,
        }

    def public_key_pem(self) -> bytes:
        return self.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )


@dataclass(frozen=True, slots=True)
class AttestedDayReceipt:
    """Signed `run-receipt/v1` for one broadcast day."""

    run_id: str
    date: str
    station: str
    receipt: dict[str, Any]
    receipt_bytes: bytes
    receipt_sha256: str
    journal_head: str
    spine_head: str
    key_id: str
    receipt_path: Path | None = None


@dataclass(frozen=True, slots=True)
class DayReceiptVerifyResult:
    """Outcome of `verify_day_receipt`."""

    ok: bool
    status: str
    run_id: str
    receipt_sha256: str
    journal_events: int = 0
    spine_entries: int = 0
    key_id: str = ""
    divergent_step: int | None = None
    errors: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- key custody & JWKS


def default_kid_for_public_key(public_key: Ed25519PublicKey) -> str:
    """Deterministic key id (`bcast-<16 hex>`) derived from the 32-byte Ed25519 public key."""
    raw = public_key.public_bytes(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
    return "bcast-" + hashlib.sha256(raw).hexdigest()[:16]


def _parse_ed25519_private_bytes(data: bytes, source: str) -> tuple[Ed25519PrivateKey, str | None]:
    header_kid: str | None = None
    stripped = data.lstrip()
    if stripped.startswith(b"#") or stripped.startswith(b"-----BEGIN"):
        lines = data.splitlines(keepends=True)
        pem_lines = []
        for line in lines:
            if line.startswith(b"# kid:"):
                val = line[6:].decode("utf-8", errors="ignore").strip()
                if val:
                    header_kid = val
            else:
                pem_lines.append(line)
        pem_bytes = b"".join(pem_lines)
        try:
            key = serialization.load_pem_private_key(pem_bytes, password=None)
        except (ValueError, TypeError) as exc:
            raise AttestError(f"invalid PEM private key in {source}: {exc}") from exc
        if not isinstance(key, Ed25519PrivateKey):
            raise AttestError(f"private key in {source} is not Ed25519 (got {type(key).__name__})")
        return key, header_kid
    raw = data.strip() if len(data) > 32 else data
    if len(raw) != 32:
        raise AttestError(f"Ed25519 private key in {source} must be PKCS#8 PEM or 32 raw bytes (got {len(raw)} bytes)")
    try:
        return Ed25519PrivateKey.from_private_bytes(raw), None
    except ValueError as exc:
        raise AttestError(f"cannot load raw Ed25519 private key from {source}: {exc}") from exc


def _check_private_key_permissions(path: Path) -> None:
    if os.name != "posix":
        return
    st = path.stat()
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        mode_oct = oct(st.st_mode & 0o777)
        raise AttestError(f"refusing private key {path} with group/world permissions ({mode_oct}); chmod 0600 first")


def load_signer_from_file(
    key_path: Path,
    *,
    kid: str | None = None,
    allow_insecure_permissions: bool = False,
) -> BroadcastSigner:
    path = Path(key_path)
    if not path.is_file():
        raise AttestError(f"signing key file not found: {path}")
    if not allow_insecure_permissions:
        _check_private_key_permissions(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise AttestError(f"cannot read signing key {path}: {exc}") from exc
    priv, header_kid = _parse_ed25519_private_bytes(data, str(path))
    resolved_kid = (kid or "").strip() or header_kid or default_kid_for_public_key(priv.public_key())
    return BroadcastSigner(priv, resolved_kid)


def load_signer_from_env(
    env_var: str,
    *,
    kid: str | None = None,
    scrub_env: bool = True,
) -> BroadcastSigner:
    raw = os.environ.get(env_var)
    if raw is None or not raw.strip():
        raise AttestError(f"signing key env var {env_var!r} is unset or empty")
    stripped = raw.strip()
    if stripped.startswith("raw:"):
        try:
            data = bytes.fromhex(stripped[4:])
        except ValueError as exc:
            raise AttestError(f"env var {env_var!r}: 'raw:' payload is not valid hex") from exc
    elif stripped.startswith("rawb64:"):
        try:
            data = base64.b64decode(stripped[7:], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise AttestError(f"env var {env_var!r}: 'rawb64:' payload is not valid base64") from exc
    else:
        if "\\n" in stripped and "\n" not in stripped:
            stripped = stripped.replace("\\n", "\n")
        data = stripped.encode("utf-8")
    priv, header_kid = _parse_ed25519_private_bytes(data, f"<env:{env_var}>")
    if scrub_env:
        os.environ.pop(env_var, None)
    resolved_kid = (kid or "").strip() or header_kid or default_kid_for_public_key(priv.public_key())
    return BroadcastSigner(priv, resolved_kid)


def resolve_signer(
    *,
    key_file: Path | None = None,
    key_env: str | None = None,
    kid: str | None = None,
    allow_insecure_permissions: bool = False,
) -> BroadcastSigner:
    """Resolve an explicit Ed25519 signer from CLI args or documented env vars."""
    if key_file is not None and key_env is not None:
        raise AttestError("pass either --key-file or --key-env, not both")
    resolved_kid = kid or os.environ.get(SIGNING_KID_ENV, "").strip() or None
    if key_file is not None:
        return load_signer_from_file(key_file, kid=resolved_kid, allow_insecure_permissions=allow_insecure_permissions)
    if key_env is not None:
        return load_signer_from_env(key_env, kid=resolved_kid)
    env_path = os.environ.get(SIGNING_KEY_FILE_ENV, "").strip()
    if env_path:
        return load_signer_from_file(
            Path(env_path), kid=resolved_kid, allow_insecure_permissions=allow_insecure_permissions
        )
    env_var = os.environ.get(SIGNING_KEY_ENV_VAR, "").strip()
    if env_var:
        return load_signer_from_env(env_var, kid=resolved_kid)
    raise AttestError(
        f"no Ed25519 signing key configured; pass --key-file PATH, --key-env VAR, or set {SIGNING_KEY_FILE_ENV}"
    )


def generate_keypair_files(
    private_key_out: Path,
    *,
    public_pem_out: Path | None = None,
    jwks_out: Path | None = None,
    kid: str | None = None,
    force: bool = False,
) -> BroadcastSigner:
    """Generate a local Ed25519 keypair (0600 private PEM + optional public PEM and `.well-known` JWKS)."""
    priv_path = Path(private_key_out)
    for target in (priv_path, public_pem_out, jwks_out):
        if target is not None and Path(target).exists() and not force:
            raise AttestError(f"refusing to overwrite existing key file {target} without --force")
    priv = Ed25519PrivateKey.generate()
    resolved_kid = (kid or "").strip() or default_kid_for_public_key(priv.public_key())
    signer = BroadcastSigner(priv, resolved_kid)
    pem_priv = f"# kid: {resolved_kid}\n".encode() + priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    priv_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(priv_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, pem_priv)
    finally:
        os.close(fd)
    if os.name == "posix":
        os.chmod(priv_path, 0o600)
    if public_pem_out is not None:
        atomic_write_text(Path(public_pem_out), signer.public_key_pem().decode("ascii"))
    if jwks_out is not None:
        jwks_doc = {"keys": [signer.public_key_jwk()]}
        atomic_write_text(Path(jwks_out), json.dumps(jwks_doc, indent=2, sort_keys=True) + "\n")
    return signer


def load_pinned_public_key_pem(path: Path, *, expected_kid: str | None = None) -> bytes:
    """Load an out-of-band public key pin from PEM, single JWK JSON, or `.well-known` JWKS JSON."""
    p = Path(path)
    if not p.is_file():
        raise AttestError(f"public key file not found: {p}")
    raw = p.read_bytes()
    if raw.lstrip().startswith(b"-----BEGIN"):
        try:
            pub = serialization.load_pem_public_key(raw)
        except (ValueError, TypeError) as exc:
            raise AttestError(f"invalid PEM public key in {p}: {exc}") from exc
        if not isinstance(pub, Ed25519PublicKey):
            raise AttestError(f"public key in {p} is not Ed25519")
        return raw
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise AttestError(f"public key file {p} is neither PEM nor JSON JWK/JWKS: {exc}") from exc
    jwk: dict[str, Any] | None = None
    if isinstance(doc, dict) and isinstance(doc.get("keys"), list):
        keys = [k for k in doc["keys"] if isinstance(k, dict) and k.get("kty") == "OKP" and k.get("crv") == "Ed25519"]
        if not keys:
            raise AttestError(f"JWKS {p} contains no OKP/Ed25519 keys")
        if expected_kid:
            matched = [k for k in keys if k.get("kid") == expected_kid]
            if not matched:
                raise AttestError(f"JWKS {p} has no key matching receipt kid {expected_kid!r}")
            jwk = matched[0]
        elif len(keys) == 1:
            jwk = keys[0]
        else:
            raise AttestError(f"JWKS {p} has multiple keys; receipt must carry a matching kid")
    elif isinstance(doc, dict) and doc.get("kty") == "OKP" and doc.get("crv") == "Ed25519":
        jwk = doc
    else:
        raise AttestError(f"JSON key file {p} is neither an OKP/Ed25519 JWK nor a JWKS document")
    x = jwk.get("x")
    if not isinstance(x, str) or not x:
        raise AttestError(f"JWK in {p} is missing string 'x'")
    try:
        pub_bytes = base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
        pub_key = Ed25519PublicKey.from_public_bytes(pub_bytes)
    except ValueError as exc:
        raise AttestError(f"invalid Ed25519 JWK in {p}: {exc}") from exc
    return pub_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


# --------------------------------------------------------------------------- wire helpers (py-json-v1)


def _py_json(obj: Any) -> str:
    """Canonical Python JSON (`ensure_ascii=True`, sorted keys, compact separators) matching `py-json-v1`."""
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dsse_pae(payload_type: str, payload: bytes) -> bytes:
    pt = payload_type.encode("utf-8")
    head = f"DSSEv1 {len(pt)} {payload_type} {len(payload)} ".encode()
    return head + payload


def _to_ms(seconds: int | float) -> int:
    """Convert binary-exact schedule/playout seconds to integer milliseconds for lossless JSON hashing."""
    return int(round(float(seconds) * 1000))


def _append_journal_row(rows: list[dict[str, Any]], event_type: str, payload: dict[str, Any]) -> None:
    """Append one Merkle-chained journal row matching `bernstein.core.replay.journal`."""
    index = len(rows)
    prev_hash = rows[-1]["event_hash"] if rows else ""
    projected = {k: v for k, v in payload.items() if k not in _NON_DETERMINISTIC_JOURNAL_FIELDS}
    projected["event"] = event_type
    payload_hash = _sha256_hex(_py_json(projected).encode("utf-8"))
    preimage = _py_json(
        {
            "event_type": event_type,
            "index": index,
            "payload_hash": payload_hash,
            "prev_hash": prev_hash,
        }
    ).encode("utf-8")
    event_hash = _sha256_hex(preimage)
    row = dict(projected)
    row["index"] = index
    row["prev_hash"] = prev_hash
    row["payload_hash"] = payload_hash
    row["event_hash"] = event_hash
    rows.append(row)


def _append_spine_entry(
    entries: list[dict[str, Any]],
    *,
    artifact_path: str,
    content_sha256_hex: str,
    actor: str,
    step_id: str,
    model: str,
    timestamp: int,
) -> None:
    """Append one v2 `LineageSpine` entry matching `bernstein.core.lineage.spine.compute_entry_hash`."""
    prev_hash = entries[-1]["entry_hash"] if entries else ""
    content_hash = f"sha256:{content_sha256_hex}"
    fields = {
        "actor": actor,
        "artifact_path": artifact_path,
        "content_hash": content_hash,
        "model": model,
        "prev_hash": prev_hash,
        "step_id": step_id,
        "timestamp": int(timestamp),
    }
    raw_fields = json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    entry_hash = "sha256:" + _sha256_hex(SPINE_V2_DOMAIN + raw_fields)
    entries.append(
        {
            "actor": actor,
            "artifact_path": artifact_path,
            "content_hash": content_hash,
            "entry_hash": entry_hash,
            "model": model,
            "prev_hash": prev_hash,
            "step_id": step_id,
            "timestamp": int(timestamp),
            "v": 2,
        }
    )


def _extension_entry_for_plugin() -> tuple[list[dict[str, Any]], str]:
    plugin_file = Path(__file__).resolve()
    digest = "sha256:" + _sha256_hex(plugin_file.read_bytes())
    entry = {
        "content_digest": digest,
        "failure": "",
        "kind": "plugin",
        "loaded": True,
        "name": PRODUCER_NAME,
        "origin": "pkg://bernstein-addons/bernstein-broadcast/" + __version__,
        "source": "bernstein.plugins",
        "version": __version__,
    }
    entries = [entry]
    preimage = _py_json({"entries": entries, "schema_version": LOADED_EXTENSION_SET_SCHEMA_VERSION}).encode("utf-8")
    return entries, "sha256:" + _sha256_hex(preimage)


def _read_silences_strict(silences_path: Path, day_start: float, day_end: float) -> list[dict[str, Any]]:
    """Strictly parse `silences.jsonl` (fail-closed on any corrupt line) and filter to `[day_start, day_end)`."""
    if not silences_path.is_file():
        return []
    matched: list[dict[str, Any]] = []
    for line_no, raw in enumerate(silences_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise AttestError(f"refusing to attest: {silences_path} line {line_no} is not valid JSON ({exc})") from exc
        if not isinstance(row, dict):
            raise AttestError(f"refusing to attest: {silences_path} line {line_no} is not a JSON object")
        epoch = row.get("epoch")
        if not isinstance(epoch, (int, float)) or isinstance(epoch, bool):
            raise AttestError(f"refusing to attest: {silences_path} line {line_no} missing numeric 'epoch'")
        if day_start <= float(epoch) < day_end:
            matched.append(row)
    return matched


def _sanitize_run_id(raw: str) -> str:
    cleaned = _RUN_ID_SAFE_RE.sub("-", raw).strip("-")
    if not cleaned or len(cleaned) > 64:
        cleaned = cleaned[:64].rstrip("-")
    if not cleaned:
        raise AttestError(f"cannot derive a valid Bernstein run_id from {raw!r}")
    return cleaned


# --------------------------------------------------------------------------- attest & verify


def attest_day(
    *,
    station_path: Path,
    schedule_dir: Path,
    day_date: str,
    signer: BroadcastSigner,
    asrun_path: Path | None = None,
    silences_path: Path | None = None,
    aircheck_files: list[Path] | None = None,
    rights_scope: str = "all",
    tolerance_s: int | float = asrun.DEFAULT_TOLERANCE_S,
    require_complete_asrun: bool = False,
    run_id: str | None = None,
    output_path: Path | None = None,
) -> AttestedDayReceipt:
    """Compile-verify, reconcile, and sign one broadcast day into a Bernstein `run-receipt/v1`."""
    try:
        date.fromisoformat(day_date)
    except ValueError as exc:
        raise AttestError(f"invalid broadcast date {day_date!r}; expected YYYY-MM-DD") from exc

    station_path = Path(station_path)
    schedule_dir = Path(schedule_dir)
    inp = load_inputs(station_path, rights_scope=rights_scope)
    sched_problems, _ = verify_schedule(inp, schedule_dir)
    if sched_problems:
        raise AttestError(f"refusing to attest {day_date}: schedule verification failed: {sched_problems[0]}")

    day_doc = read_day(schedule_dir, day_date)
    for it in day_doc["items"]:
        if it.get("origin") == "ai_generated" and not str(it.get("disclosure", "")).strip():
            raise AttestError(f"refusing to attest {day_date}: item {it['i']} ({it['ref']}) lacks disclosure")

    log_path = Path(asrun_path) if asrun_path is not None else (schedule_dir / "asrun.jsonl")
    if not log_path.is_file():
        raise AttestError(f"refusing to attest {day_date}: as-run log not found at {log_path}")
    rec = asrun.reconcile(schedule_dir, log_path, day_date, tolerance_s=tolerance_s)
    if not rec["asrun"]["chain"]["ok"]:
        raise AttestError(f"refusing to attest {day_date}: as-run chain broken ({rec['asrun']['chain']['detail']})")

    all_entries = asrun.read_entries(log_path)
    day_entries = [e for e in all_entries if e.get("date") == day_date]
    if not day_entries:
        raise AttestError(f"refusing to attest {day_date}: as-run log has 0 entries for {day_date}")
    if require_complete_asrun and (rec["counts"]["missed"] > 0 or rec["counts"]["extra"] > 0):
        raise AttestError(
            f"refusing to attest {day_date} with --require-complete: "
            f"missed={rec['counts']['missed']}, extra={rec['counts']['extra']}"
        )

    silence_rows = (
        _read_silences_strict(Path(silences_path), float(day_doc["start"]), float(day_doc["end"]))
        if silences_path is not None
        else []
    )

    station_slug = inp.station["station"]
    scope_suffix = "" if rights_scope == "all" else f"-{rights_scope}"
    resolved_run_id = _sanitize_run_id(run_id or f"{station_slug}{scope_suffix}-{day_date}")
    index_doc = read_index(schedule_dir)
    scheduled_by_hash = {it["h"]: it for it in day_doc["items"]}

    # 1. Build Merkle-chained journal events (integers/strings/booleans only -> lossless across JS/Python).
    journal_rows: list[dict[str, Any]] = []
    ext_entries, ext_digest = _extension_entry_for_plugin()
    _append_journal_row(
        journal_rows,
        "loaded_extension_set",
        {
            "extension_count": len(ext_entries),
            "extension_set_digest": ext_digest,
            "extension_set_schema_version": LOADED_EXTENSION_SET_SCHEMA_VERSION,
            "extensions": ext_entries,
        },
    )
    ai_disclosed_count = sum(1 for it in day_doc["items"] if it.get("origin") == "ai_generated")
    _append_journal_row(
        journal_rows,
        "broadcast_day_opened",
        {
            "ai_generated_items": ai_disclosed_count,
            "catalog_sha256": inp.hashes["catalog"],
            "date": day_date,
            "day_end_ms": _to_ms(day_doc["end"]),
            "day_head": day_doc["head"],
            "day_prev_head": day_doc["prev_head"],
            "day_start_ms": _to_ms(day_doc["start"]),
            "jingles_sha256": inp.hashes["jingles"],
            "rights_scope": rights_scope,
            "schedule_genesis": index_doc["genesis"],
            "scheduled_items": len(day_doc["items"]),
            "station": station_slug,
            "station_sha256": inp.hashes["station"],
            "tz": day_doc["tz"],
        },
    )

    for e in day_entries:
        item_h = e.get("item")
        sched_it = scheduled_by_hash.get(item_h) if isinstance(item_h, str) else None
        if sched_it is not None:
            row_payload: dict[str, Any] = {
                "actual_end_ms": _to_ms(e["actual_end"]),
                "actual_start_ms": _to_ms(e["actual_start"]),
                "asrun_entry_hash": e["h"],
                "asrun_seq": int(e["seq"]),
                "deviation_ms": _to_ms(e["deviation_s"]),
                "item_hash": item_h,
                "kind": sched_it["k"],
                "origin": sched_it["origin"],
                "program": sched_it["p"],
                "ref": sched_it["ref"],
                "scheduled_dur_ms": _to_ms(sched_it["d"]),
                "scheduled_start_ms": _to_ms(sched_it["t"]),
                "slot_index": int(sched_it["i"]),
            }
            if sched_it.get("disclosure"):
                row_payload["disclosure"] = str(sched_it["disclosure"])
            if sched_it.get("relaxed"):
                row_payload["relaxed"] = list(sched_it["relaxed"])
            _append_journal_row(journal_rows, "slot_aired", row_payload)
        else:
            _append_journal_row(
                journal_rows,
                "unscheduled_slot_aired",
                {
                    "actual_end_ms": _to_ms(e["actual_end"]),
                    "actual_start_ms": _to_ms(e["actual_start"]),
                    "asrun_entry_hash": e["h"],
                    "asrun_seq": int(e["seq"]),
                    "label": str(e.get("label") or ""),
                },
            )

    for s_idx, s_ev in enumerate(silence_rows):
        _append_journal_row(
            journal_rows,
            "aircheck_silence",
            {
                "duration_ms": _to_ms(s_ev.get("duration_s", 0)),
                "epoch_ms": _to_ms(s_ev["epoch"]),
                "kind": str(s_ev.get("event") or "silence"),
                "mount": str(s_ev.get("mount") or ""),
                "silence_index": s_idx,
            },
        )

    counts = rec["counts"]
    _append_journal_row(
        journal_rows,
        "broadcast_day_reconciled",
        {
            "asrun_entries_for_date": int(rec["asrun"]["entries_for_date"]),
            "asrun_head": all_entries[-1]["h"],
            "early": int(counts["early"]),
            "extra": int(counts["extra"]),
            "late": int(counts["late"]),
            "missed": int(counts["missed"]),
            "on_time": int(counts["on_time"]),
            "scheduled": int(counts["scheduled"]),
            "silence_events": len(silence_rows),
            "tolerance_ms": _to_ms(tolerance_s),
        },
    )

    if len(journal_rows) > 2000:
        raise AttestError(f"broadcast day {day_date} produced {len(journal_rows)} journal rows (> 2,000 verifier cap)")

    # 2. Build v2 LineageSpine entries over the station inputs, schedule day, as-run log, and aircheck files.
    seal_ts = int(round(float(day_doc["end"])))
    actor = f"station:{station_slug}"
    model = f"{PRODUCER_NAME}/{__version__}"
    spine_entries: list[dict[str, Any]] = []

    station_bytes = station_path.read_bytes()
    catalog_path = (station_path.parent / inp.station["catalog"]).resolve()
    day_file_path = schedule_dir / f"{day_date}.json"
    index_file_path = schedule_dir / "index.json"

    artifacts: list[tuple[str, bytes, str]] = [
        ("station/station.json", station_bytes, "input:station"),
        ("station/catalog.json", catalog_path.read_bytes(), "input:catalog"),
    ]
    if inp.station.get("jingles"):
        jingles_path = (station_path.parent / inp.station["jingles"]).resolve()
        artifacts.append(("station/jingles.json", jingles_path.read_bytes(), "input:jingles"))
    if inp.station.get("time_marks"):
        tm_path = (station_path.parent / inp.station["time_marks"]["manifest"]).resolve()
        artifacts.append(("station/time_marks.json", tm_path.read_bytes(), "input:time_marks"))
    artifacts.extend(
        [
            ("schedule/index.json", index_file_path.read_bytes(), "compile:index"),
            (f"schedule/{day_date}.json", day_file_path.read_bytes(), f"compile:{day_date}"),
            ("schedule/asrun.jsonl", log_path.read_bytes(), f"playout:asrun:{day_date}"),
        ]
    )
    if silences_path is not None and Path(silences_path).is_file():
        artifacts.append(("aircheck/silences.jsonl", Path(silences_path).read_bytes(), f"aircheck:silences:{day_date}"))
    for ac_file in sorted(aircheck_files or (), key=lambda p: Path(p).name):
        ac_p = Path(ac_file)
        if not ac_p.is_file():
            raise AttestError(f"aircheck file not found: {ac_p}")
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", ac_p.name)
        artifacts.append((f"aircheck/{day_date}/{safe_name}", ac_p.read_bytes(), f"aircheck:segment:{safe_name}"))

    for art_path, art_bytes, step_id in artifacts:
        _append_spine_entry(
            spine_entries,
            artifact_path=art_path,
            content_sha256_hex=_sha256_hex(art_bytes),
            actor=actor,
            step_id=step_id,
            model=model,
            timestamp=seal_ts,
        )

    journal_head = journal_rows[-1]["event_hash"]
    spine_head = spine_entries[-1]["entry_hash"]

    # 3. Subject binding & Ed25519 DSSE signature (identical to `bernstein.core.replay.run_receipt`).
    binding_block: dict[str, Any] = {
        "extension_set_digest": ext_digest,
        "journal_event_count": len(journal_rows),
        "journal_head": journal_head,
        "run_id": resolved_run_id,
        "spine_entry_count": len(spine_entries),
        "spine_head": spine_head,
    }
    binding_bytes = _py_json(binding_block).encode("utf-8")
    subject_sha256 = _sha256_hex(binding_bytes)
    signature = signer.sign(_dsse_pae(RUN_RECEIPT_PAYLOAD_TYPE, binding_bytes))
    jwk = signer.public_key_jwk()

    receipt: dict[str, Any] = {
        "journal": {
            "event_count": len(journal_rows),
            "events": journal_rows,
            "head_hash": journal_head,
        },
        "producer": {
            "agent": f"playout:{station_slug}",
            "name": PRODUCER_NAME,
            "version": __version__,
        },
        "receipt_type": RUN_RECEIPT_TYPE,
        "run_id": resolved_run_id,
        "schema_version": RUN_RECEIPT_SCHEMA_VERSION,
        "signing": {
            "alg": "EdDSA",
            "key_id": signer.kid,
            "payload_type": RUN_RECEIPT_PAYLOAD_TYPE,
            "public_key_jwk": jwk,
            "signature_b64": base64.b64encode(signature).decode("ascii"),
        },
        "spine": {
            "entries": spine_entries,
            "entry_count": len(spine_entries),
            "head_hash": spine_head,
        },
        "subject": {
            "digest": {"sha256": subject_sha256},
            "name": f"run-receipt-{resolved_run_id}",
        },
    }
    receipt_bytes = _py_json(receipt).encode("utf-8") + b"\n"
    if len(receipt_bytes) > 1_048_576:
        raise AttestError(f"receipt size {len(receipt_bytes)} bytes exceeds 1 MiB verifier cap")
    receipt_sha256 = _sha256_hex(receipt_bytes)

    written_path: Path | None = None
    if output_path is not None:
        written_path = Path(output_path)
        atomic_write_text(written_path, receipt_bytes.decode("utf-8"))

    return AttestedDayReceipt(
        run_id=resolved_run_id,
        date=day_date,
        station=station_slug,
        receipt=receipt,
        receipt_bytes=receipt_bytes,
        receipt_sha256=receipt_sha256,
        journal_head=journal_head,
        spine_head=spine_head,
        key_id=signer.kid,
        receipt_path=written_path,
    )


def verify_day_receipt(
    receipt_path_or_bytes: Path | bytes,
    *,
    public_key_path: Path | None = None,
    schedule_dir: Path | None = None,
    station_path: Path | None = None,
    asrun_path: Path | None = None,
    silences_path: Path | None = None,
) -> DayReceiptVerifyResult:
    """Verify a broadcast `run-receipt/v1` offline, plus optional live workspace artifact hashes."""
    from bernstein.core.replay.run_receipt import verify_run_receipt

    if isinstance(receipt_path_or_bytes, bytes):
        receipt_bytes = receipt_path_or_bytes
    else:
        p = Path(receipt_path_or_bytes)
        if not p.is_file():
            raise AttestError(f"receipt file not found: {p}")
        receipt_bytes = p.read_bytes()

    try:
        parsed = json.loads(receipt_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        return DayReceiptVerifyResult(
            ok=False,
            status="malformed",
            run_id="",
            receipt_sha256=_sha256_hex(receipt_bytes),
            errors=[f"receipt is not valid JSON: {exc}"],
        )

    canonical_sha = (
        _sha256_hex(_py_json(parsed).encode("utf-8") + b"\n")
        if isinstance(parsed, dict)
        else _sha256_hex(receipt_bytes)
    )
    signing = parsed.get("signing") if isinstance(parsed, dict) else None
    key_id = str((signing or {}).get("key_id") or ((signing or {}).get("public_key_jwk") or {}).get("kid") or "")

    pinned_pem: bytes | None = None
    if public_key_path is not None:
        try:
            pinned_pem = load_pinned_public_key_pem(public_key_path, expected_kid=key_id or None)
        except AttestError as exc:
            return DayReceiptVerifyResult(
                ok=False,
                status="untrusted_key",
                run_id=str(parsed.get("run_id", "")) if isinstance(parsed, dict) else "",
                receipt_sha256=canonical_sha,
                key_id=key_id,
                errors=[str(exc)],
            )

    core = verify_run_receipt(receipt_bytes, public_key_pem=pinned_pem)
    if not core.ok:
        return DayReceiptVerifyResult(
            ok=False,
            status=core.status,
            run_id=core.run_id,
            receipt_sha256=canonical_sha,
            journal_events=core.journal_events,
            spine_entries=core.spine_entries,
            key_id=key_id,
            divergent_step=core.divergent_step,
            errors=list(core.errors),
        )

    # Optional live-workspace cross-check: verify on-disk schedule/asrun/station bytes match the signed spine.
    assert isinstance(parsed, dict)
    spine_map = {
        str(e["artifact_path"]): str(e["content_hash"])
        for e in parsed["spine"]["entries"]
        if isinstance(e, dict) and "artifact_path" in e and "content_hash" in e
    }
    workspace_errors: list[str] = []

    def check_disk(art_key: str, disk_path: Path) -> None:
        expected = spine_map.get(art_key)
        if expected is None:
            workspace_errors.append(f"receipt spine omits expected artifact {art_key!r}")
            return
        if not disk_path.is_file():
            workspace_errors.append(f"artifact {art_key!r} missing on disk at {disk_path}")
            return
        actual = "sha256:" + _sha256_hex(disk_path.read_bytes())
        if actual != expected:
            workspace_errors.append(
                f"artifact {art_key!r} on disk ({actual[:23]}...) differs from signed receipt ({expected[:23]}...)"
            )

    opened = next(
        (e for e in parsed["journal"]["events"] if isinstance(e, dict) and e.get("event") == "broadcast_day_opened"),
        None,
    )
    day_date = str(opened.get("date", "")) if isinstance(opened, dict) else ""

    if station_path is not None:
        st_p = Path(station_path)
        check_disk("station/station.json", st_p)
        if st_p.is_file():
            try:
                st_doc = json.loads(st_p.read_text(encoding="utf-8"))
                if isinstance(st_doc, dict) and isinstance(st_doc.get("catalog"), str):
                    check_disk("station/catalog.json", (st_p.parent / st_doc["catalog"]).resolve())
                if isinstance(st_doc, dict) and isinstance(st_doc.get("jingles"), str):
                    check_disk("station/jingles.json", (st_p.parent / st_doc["jingles"]).resolve())
                if isinstance(st_doc, dict) and isinstance(st_doc.get("time_marks"), dict):
                    tm_rel = st_doc["time_marks"].get("manifest")
                    if isinstance(tm_rel, str):
                        check_disk("station/time_marks.json", (st_p.parent / tm_rel).resolve())
            except ValueError as exc:
                workspace_errors.append(f"station.json unreadable on disk: {exc}")

    if schedule_dir is not None:
        sc_dir = Path(schedule_dir)
        check_disk("schedule/index.json", sc_dir / "index.json")
        if day_date:
            check_disk(f"schedule/{day_date}.json", sc_dir / f"{day_date}.json")
        log_p = Path(asrun_path) if asrun_path is not None else (sc_dir / "asrun.jsonl")
        check_disk("schedule/asrun.jsonl", log_p)
        if log_p.is_file() and (sc_dir / "index.json").is_file():
            try:
                gen = read_index(sc_dir)["genesis"]
                st_chain = asrun.chain_status(asrun.read_entries(log_p), gen)
                if not st_chain["ok"]:
                    workspace_errors.append(f"asrun.jsonl chain broken on disk: {st_chain['detail']}")
            except ScheduleError as exc:
                workspace_errors.append(f"asrun.jsonl invalid on disk: {exc}")
    elif asrun_path is not None:
        check_disk("schedule/asrun.jsonl", Path(asrun_path))

    if silences_path is not None:
        check_disk("aircheck/silences.jsonl", Path(silences_path))

    if workspace_errors:
        return DayReceiptVerifyResult(
            ok=False,
            status="tampered",
            run_id=core.run_id,
            receipt_sha256=canonical_sha,
            journal_events=core.journal_events,
            spine_entries=core.spine_entries,
            key_id=key_id,
            errors=workspace_errors,
        )

    return DayReceiptVerifyResult(
        ok=True,
        status="ok",
        run_id=core.run_id,
        receipt_sha256=canonical_sha,
        journal_events=core.journal_events,
        spine_entries=core.spine_entries,
        key_id=key_id,
    )

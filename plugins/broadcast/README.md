# bernstein-broadcast

![plugin for Bernstein](../../assets/plugin-for-bernstein.svg)

A plugin for [Bernstein](https://pypi.org/project/bernstein/) that compiles deterministic, hash-chained broadcast schedules, reconciles as-run playout logs, enforces AI-origin disclosure, and seals each broadcast day into an Ed25519-signed Bernstein `run-receipt/v1` verifiable offline or at `mcp.bernstein.run`.

It adds five capabilities:

1. **Deterministic schedule compiler & habitual-listener auditor.** Identical station, catalog, jingle, and optional time-mark manifests produce byte-identical `YYYY-MM-DD.json` files chained item by item and day by day from a genesis hash. Supports legacy LRU ordering or Patefona-style weighted daypart draws (`key = -ln(u)/w` from `sha256(seed|id)`), era-matched `wide` tiers, `1/16 s` binary-exact crossfades (`xfade`), exact `:00` / `:30` `time_marks` with fitted clock ticks, `nocturne` / `anti_jolt` LRA/LUFS guards, and `rights_scope` (`all` vs `world`).
2. **Hash-chained as-run log & reconciliation.** `asrun append` records what actually aired (`item` hash, `actual_start`, `actual_end`, `deviation_s`) chained from the schedule's genesis hash; `reconcile DATE` reports `on_time`, `late`, `early`, `missed`, and `extra` slots.
3. **Origin & AI-disclosure gate.** Every catalog item, jingle, and time mark declares `origin` (`archival`, `synthetic`, or `ai_generated`). Any `ai_generated` entry without a non-empty `disclosure` label is refused before compilation or attestation.
4. **Ed25519 `run-receipt/v1` day attestation (`attest` / `verify-receipt`).** Projects a reconciled broadcast day (`slot_aired`, `broadcast_day_reconciled`, optional `aircheck_silence`) into a Merkle-chained Bernstein `EventJournal` and binds `station.json`, `catalog.json`, `YYYY-MM-DD.json`, per-day `schedule/index/YYYY-MM-DD.json`, cumulative `schedule/asrun/YYYY-MM-DD.jsonl` prefix, and optional Opus aircheck segments into a v2 `LineageSpine`, signed over DSSE PAE with an `OKP/Ed25519` key (`0600` PEM file or scrubbed env var). Verifies offline via `bernstein.core.replay.run_receipt.verify_run_receipt` and `mcp.bernstein.run` (`verify_receipt`), remaining append-only stable as future broadcast days are compiled and logged.
5. **Quality gate `broadcast_schedule_verified`.** Blocks unverified schedule edits, undisclosed `ai_generated` items, broken `asrun.jsonl` chains, unpinned gate keys (requiring `public_key` by default unless `"allow_unpinned_key": true` is explicitly configured), and tampered `*.receipt.json` files.

The demo needs no model, no network access, and no configuration.

## Install

This package is not currently published on PyPI. Install directly from GitHub on Python 3.12 or newer using its per-package git tag (`broadcast-v0.1.0`):

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install "bernstein==4.0.1"
pip install "bernstein-broadcast @ git+https://github.com/sipyourdrink-ltd/bernstein-addons@broadcast-v0.1.0#subdirectory=plugins/broadcast"
bernstein-broadcast demo
```

The tag is cut on `main` after review.

## Demo

`bernstein-broadcast demo` compiles two days in a temporary directory, verifies the chain, checks AI-origin disclosures, writes two as-run entries, reconciles the day, signs an Ed25519 `run-receipt/v1`, verifies it offline against the generated JWKS, proves that tampering either the receipt or `asrun.jsonl` fails closed, and checks byte-identical recompilation.

## Command line

```sh
bernstein-broadcast compile [--station station.json] [--out schedule] [--rights-scope all|world] [--days 7] [--from DATE]
bernstein-broadcast verify  [--station station.json] [--out schedule] [--rights-scope all|world]
bernstein-broadcast audit   [--station station.json] [--out schedule] [--rights-scope all|world] [--json]
bernstein-broadcast now     [--station ...] [--out ...] [--at TIME] [--json]
bernstein-broadcast explain DATE [--station ...] [--out ...] [--limit 40]
bernstein-broadcast asrun append [--out ...] (--item HASH | --unscheduled --label TEXT --date DATE) --start TIME --end TIME [--log FILE]
bernstein-broadcast reconcile DATE [--station ...] [--out ...] [--tolerance-s 5] [--log FILE] [--json]
bernstein-broadcast keygen --private-out station.pem [--public-out station.pub.pem] [--jwks-out bernstein-keys.json] [--kid KID]
bernstein-broadcast attest DATE [--station ...] [--out ...] (--key-file station.pem | --key-env VAR) [--silences silences.jsonl] [--aircheck seg.opus ...] [--receipt-out PATH] [--json]
bernstein-broadcast verify-receipt RECEIPT.json [--public-key bernstein-keys.json] [--station station.json] [--out schedule] [--json]
bernstein-broadcast demo
```

Exit codes: `0` success, `1` verification / receipt mismatch or broken chain, `2` refused input or key error.

## Key custody & trust model

- Never commit private keys. `keygen` writes PKCS#8 PEM private keys with `0600` permissions on POSIX, and `attest --key-file` refuses group/world-readable key files. `attest --key-env VAR` reads the key from `os.environ[VAR]` and scrubs `VAR` from the process environment immediately.
- Without `--public-key`, `verify-receipt` checks internal integrity against the embedded JWK (trust-on-first-use), matching `mcp.bernstein.run`. Passing `--public-key <pem-or-jwks>` pins provenance to the operator's out-of-band key (`/.well-known/bernstein-keys.json`). Passing `--station` and `--out` additionally cross-checks live on-disk files against the signed `LineageSpine` digests.

## How it plugs into Bernstein

| Group | Name | Object |
|---|---|---|
| `bernstein.plugins` | `broadcast` | `bernstein_broadcast.plugin:BroadcastPlugin` |
| `bernstein.gates` | `broadcast_schedule_verified` | `bernstein_broadcast.gate:BroadcastScheduleGate` |

Configure `broadcast.json` in the run directory (`public_key` is required by default; set `"allow_unpinned_key": true` only to opt into trust-on-first-use receipt checks):

```json
{"station": "station/station.json", "schedule": "schedule", "public_key": "keys/bernstein-keys.json"}
```

## Tests

```sh
cd plugins/broadcast
python -m unittest discover -s tests -v
```

## Licence

Apache-2.0. See `LICENSE` and `NOTICE` at the repository root.

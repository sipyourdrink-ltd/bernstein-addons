# Changelog

## 0.1.0

- Deterministic schedule compiler (`compile`, `verify`, `audit`, `now`, `explain`): byte-identical day files chained item by item and day by day from a genesis hash, supporting legacy LRU and weighted daypart draws (`-ln(u)/w`), `wide`/`epoch` tiers, `1/16 s` binary-exact crossfades (`xfade`), `:00`/`:30` fitted `time_marks`, `nocturne`/`anti_jolt` LRA/LUFS night guards, and `rights_scope` (`all`/`world`) filtering.
- Hash-chained `asrun.jsonl` (`asrun append`, `reconcile`) bound to the schedule's genesis hash.
- Ed25519 DSSE `run-receipt/v1` day attestation (`keygen`, `attest`, `verify-receipt`) binding the schedule day, reconciled as-run log, input manifests, and optional `silences.jsonl`/Opus aircheck digests — offline-verifiable via `bernstein.core.replay.run_receipt.verify_run_receipt` and `mcp.bernstein.run`.
- Mandatory `origin` (`archival`, `synthetic`, `ai_generated`) and `disclosure` enforcement on every catalog item, jingle, and time mark, plus Bernstein hook `BroadcastPlugin` and gate `broadcast_schedule_verified`.

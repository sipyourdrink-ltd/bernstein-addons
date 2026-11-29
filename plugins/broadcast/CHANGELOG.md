# Changelog

## 0.1.0 — Unreleased

- Add the `bernstein_broadcast` package and console script `bernstein-broadcast` with `compile`, `verify`, `now`, `explain`, `asrun append`, `reconcile` and `demo`.
- Compile day schedules from a station file, a catalog and a jingle manifest. Output is canonical JSON, byte-identical for the same inputs, with item hashes chained through each day, day heads chained across days and a genesis hash that binds the input hashes and the epoch.
- Keep soft block boundaries (a running item is never cut), the top-of-hour ID, relaxation sets tried in a fixed order and recorded on the item, rules scaled to pool size and deterministic tie-breaks.
- `verify` recomputes from the epoch, compares byte for byte, names the first differing item and exits 1 on any mismatch.
- Add a hash-chained as-run log and `reconcile DATE` with missed, late, early and extra items, as-run chain status and JSON output.
- Require `origin` (`archival`, `synthetic`, `ai_generated`) on every catalog item and jingle. Refuse an `ai_generated` entry without a non-empty `disclosure` and record origin and disclosure on each scheduled item.
- Add the quality gate `broadcast_schedule_verified` and a warn-only `on_task_completed` hook.
- Add an example station in `examples/` and offline unittest coverage.

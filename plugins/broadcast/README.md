# bernstein-broadcast

![plugin for Bernstein](../../assets/plugin-for-bernstein.svg)

A plugin for [Bernstein](https://pypi.org/project/bernstein/) that compiles reproducible broadcast schedules. You describe a station: a catalog of items with durations, pools, clocks (cyclic slot lists), a dayparting grid, rest and separation rules and a jingle manifest. The plugin adds four things:

1. A compiler. The same inputs produce byte-identical day files. Each item hash covers the previous item hash, each day head covers the previous day head, and a genesis hash binds the three input hashes and the epoch. `verify` recomputes everything from the inputs and compares byte for byte, so anyone with the inputs can check a published schedule offline.
2. An as-run log. `asrun append` records what actually aired (scheduled item hash, actual start, actual end, deviation in seconds) in a hash-chained file. `reconcile DATE` compares one scheduled day with that log and reports missed, late, early and extra items and the state of the as-run chain.
3. Origin and disclosure. Every catalog item and jingle carries `origin`: `archival`, `synthetic` or `ai_generated`. An `ai_generated` entry needs a non-empty `disclosure` label or `compile` refuses and names it. Each scheduled item records its origin and label, so a day file is a machine-readable disclosure record.
4. A quality gate, `broadcast_schedule_verified`, that passes only if the schedule files a task produced verify against their inputs and every `ai_generated` item is disclosed.

The demo needs no model, no network access and no configuration.

## Install

This package is not currently published on PyPI. Install directly from GitHub on Python 3.12 or newer using its per-package git tag (`broadcast-v0.1.0`):

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install "bernstein==4.0.0"
pip install "bernstein-broadcast @ git+https://github.com/sipyourdrink-ltd/bernstein-addons@broadcast-v0.1.0#subdirectory=plugins/broadcast"
bernstein-broadcast demo
```

The tag is cut on `main` after review.

## Demo

`bernstein-broadcast demo` (or `python -m bernstein_broadcast.demo`) writes the example station to a temporary directory, compiles two days, verifies them, writes two as-run entries, reconciles the first day and compiles again in a second directory to compare bytes. It exits 0 only if every step behaved as stated. Excerpt of a run:

```
1. compile 2 days from 2026-01-05: 2119 items, head 794b7c00f188c2da
2. verify: 2 day files, 0 problem(s)
3. disclosure record: 63 ai_generated item(s) on 2026-01-05, all labelled: True
4. as-run: item 0 deviation 1s, item 1 deviation 40s, chain head eb86aba548a0ddc9
5. reconcile 2026-01-05: scheduled 1060, on_time 1, late 1, missed 1058, extra 0; as-run chain ok=True
6. second compile in another directory: byte identical = True
all steps behaved as stated
```

## Inputs

Three JSON files. The station file names the other two, relative to itself. The copies in `examples/` are the ones the demo uses.

`station.json` (abridged):

```json
{
  "station": "example-station",
  "tz": "UTC",
  "epoch": "2026-01-05",
  "catalog": "catalog.json",
  "jingles": "jingles.json",
  "rules": {"item_rest_min": 30, "collection_rest_slots": 1, "creator_rest_slots": 1,
            "jingle_rest_min": 10, "min_item_s": 30, "max_item_s": 600, "top_of_hour": true},
  "clocks": {"standard": ["station_id", "item", "item", "sweeper", "item", "item", "liner", "item"]},
  "programs": {"morning": {"pools": ["coast_rail"], "clock": "standard"}},
  "grid": [{"days": "*", "from": "06:00", "to": "12:00", "program": "morning"},
           {"days": ["sat", "sun"], "from": "06:00", "to": "12:00", "program": "day"}]
}
```

| Part | Meaning |
|---|---|
| `epoch` | First date of the chain. Every schedule is replayed from here, so `compile --from` a later date gives the same bytes as a run from the epoch. |
| `grid` | Station-local time blocks. A later row overrides an earlier one. A row names `days` (`"*"` or weekdays `mon`..`sun`) or exact `dates`. A time with no row is an error. |
| `programs` | A list of `pools` (`"*"` = all) and a `clock`. |
| `clocks` | Cyclic slot lists drawn from `item`, `station_id`, `sweeper`, `liner`, `program_intro`. |
| `rules` | All seven keys are required. |

`catalog.json` holds `items` (id to `title`, `duration_s`, `origin`, optional `disclosure`, `creator`, `collection`, `playable`) and `pools` (pool key to item ids). `jingles.json` holds `jingles` with `id`, `kind`, `duration_s`, `origin`, optional `disclosure` and, for `program_intro`, an optional `program`. When the manifest has no jingle of a kind, a built-in synthetic one with `origin` `synthetic` and a fixed duration is scheduled as `synthetic:<kind>`.

## Scheduling rules

- A running item is never cut. A block boundary or the top of the hour is honoured after the running item ends; the next day starts where the previous one ended.
- A change of program starts with a `program_intro`, which also counts as the hourly ID. With `top_of_hour` on, the first slot in a new station-local hour is a `station_id`, and the clock's own `station_id` slot is skipped after it.
- An item is picked from the program's pools among those that are playable and inside `min_item_s`..`max_item_s`. Items that fail a rule are dropped: rested less than `item_rest_min` minutes, same `collection` as one of the last `collection_rest_slots` items, same `creator` as one of the last `creator_rest_slots` items.
- Rules scale to the pool. The rest is capped at 70% of the pool's total duration. A separation rule is switched off when the pool has no more than slots + 1 distinct values.
- If no candidate passes, rule sets are relaxed in a fixed order: `creator`; `collection`; `creator`+`collection`; `item_rest`; `creator`+`item_rest`; `collection`+`item_rest`; all three. The first set that leaves a candidate wins and is recorded on the item as `relaxed`.
- Among candidates the least recently played wins, never-played first. Ties are broken by a hash of a per-slot seed and the item id. There is no random source and no clock reading.

## Output

`compile` writes `YYYY-MM-DD.json` per day and `index.json` into the schedule directory (default `schedule/`), in canonical JSON (sorted keys, no spaces, `\n` at the end). A day file holds `inputs` (the three input hashes), `prev_head`, `items`, `head` and the scheduler `state` for the next day. An item holds `i`, `t` (epoch seconds), `d` (seconds), `p` (program), `k` (`item` or `jingle`), `jk` (jingle kind), `ref`, `origin`, optional `disclosure`, optional `relaxed` and `h`.

```
h(item n) = sha256(h(item n-1) + canonical_json(item n without h))
h(item 0) = sha256(prev_head + canonical_json(item 0 without h))
prev_head(day 1) = genesis = sha256(canonical_json({schema, genesis: station, epoch, inputs}))
head(day) = h(last item); prev_head(day d+1) = head(day d)
```

`index.json` lists each day's `start`, `end` and `head`, plus the genesis and input hashes.

## Command line

```
bernstein-broadcast compile [--station station.json] [--out schedule] [--days 7] [--from DATE]
bernstein-broadcast verify  [--station station.json] [--out schedule]
bernstein-broadcast now     [--station ...] [--out ...] [--at TIME] [--json]
bernstein-broadcast explain DATE [--station ...] [--out ...] [--limit 40]
bernstein-broadcast asrun append [--out ...] (--item HASH | --unscheduled --label TEXT --date DATE) --start TIME --end TIME [--log FILE]
bernstein-broadcast reconcile DATE [--station ...] [--out ...] [--tolerance-s 5] [--log FILE] [--json]
bernstein-broadcast demo
```

Times are epoch seconds or ISO 8601 with an offset. Exit codes: `0` success, `1` verification mismatch or a broken as-run chain, `2` refused input (for example an undisclosed `ai_generated` item, an unknown time zone or a grid hole).

`verify` prints one `MISMATCH` line per problem, ordered by date. The first line names the first differing item, for example `2026-01-06: item 5 (expected hash 3fa1...): ref: expected 'b02', found 'a01' [file chain: item 5 hash mismatch]`. It checks that every day file listed in `index.json` equals a fresh recompute, that `index.json` equals a fresh recompute and that no day file is missing from or unlisted in the index. `compile` does not delete old files; delete stale day files yourself or compile into a new directory.

## As-run log

`asrun.jsonl` (default `<out>/asrun.jsonl`) has one entry per line: `seq`, `date`, `item` (scheduled item hash or null), `label`, `scheduled_start`, `actual_start`, `actual_end`, `deviation_s` (actual start minus scheduled start, null for an unscheduled item) and `h`. The first entry chains from a value derived from the schedule's genesis, so a log cannot be attached to a different schedule. `append` refuses to extend a log whose chain is broken and refuses an item hash that is not in the schedule unless `--unscheduled` is given.

`reconcile DATE` reports for that date:

| Class | Meaning |
|---|---|
| `on_time` | Logged, start within `--tolerance-s` of the schedule |
| `late` / `early` | Logged, start more than the tolerance after / before the schedule |
| `missed` | Scheduled, never logged |
| `extra` | Logged for the date but not scheduled, or a repeat of an item already logged |

The report also gives the schedule day's chain state and the as-run chain status (`ok`, entry count, `first_bad_seq`). `--json` prints it all. The exit code is 1 when the as-run chain is broken.

## Origin and disclosure

`origin` is required on every catalog item and jingle and must be `archival`, `synthetic` or `ai_generated`. `compile` and `verify` refuse inputs where an `ai_generated` entry has a missing or blank `disclosure`, naming the entry. `disclosure` is free text chosen by the operator; the plugin does not judge it. The label is copied to each scheduled item. The plugin records what the operator declares; it cannot detect an item that is mislabelled in the catalog.

## How it plugs into Bernstein

Entry points declared in `pyproject.toml`:

| Group | Name | Object |
|---|---|---|
| `bernstein.plugins` | `broadcast` | `bernstein_broadcast.plugin:BroadcastPlugin` |
| `bernstein.gates` | `broadcast_schedule_verified` | `bernstein_broadcast.gate:BroadcastScheduleGate` |

The hook `on_task_completed` only warns on stderr. If `broadcast.json` exists in the current directory and its schedule directory does not verify, it prints the first problem. It never blocks. Bernstein fires plugin hooks only in a trusted workspace (`bernstein trust --workdir DIR`).

The gate looks for schedule files among the changed files: `index.json`, `asrun.jsonl` and `YYYY-MM-DD.json` in a directory that holds a schedule `index.json`. For each such directory it requires that the schedule verifies against the station inputs, that no scheduled item is `ai_generated` without a label, and that `asrun.jsonl`, if present, has an intact chain. The station comes from `broadcast.json` in the run directory:

```json
{"station": "station/station.json", "schedule": "schedule"}
```

`station` is relative to the run directory; `schedule` is used by the hook only. If no changed file is a schedule file the gate passes with nothing to check. If schedule files changed and `broadcast.json` is missing, it fails. Select the gate in Python:

```python
from bernstein.core.quality.gate_pipeline import GatePipelineStep
from bernstein.core.quality.quality_gates import QualityGatesConfig

config = QualityGatesConfig(pipeline=[GatePipelineStep(name="broadcast_schedule_verified", required=True)])
```

## Limits

- Hashes show that files equal a recompute from the inputs. They do not show that the inputs are honest, and anyone who can edit both the inputs and the files can produce a consistent set. Publish the genesis hash and the day heads somewhere you do not control to make later edits visible.
- The as-run log is a plain file. A writer who can rewrite the whole file can rebuild a consistent chain; keep the latest entry hash elsewhere to detect that.
- Day length is local midnight to local midnight, in seconds since the epoch. Time zone rule changes between tzdata versions can change a compiled schedule; `verify` then reports a mismatch.
- A recompute replays from the epoch, so cost grows with the distance from it. One example day has about 1,000 items.
- Disclosure text is not validated beyond being non-empty.
- The gate must be selected in Python. Bernstein 4.0.0 does not accept a plugin gate in `quality_gates.pipeline` of `bernstein.yaml`.
- Tested only against Bernstein 4.0.0 on Python 3.12.

## Tests

```
cd plugins/broadcast
python -m unittest discover -s tests
```

## Licence

Apache-2.0. See `LICENSE` and `NOTICE` at the repository root.

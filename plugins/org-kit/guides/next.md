## Preview the next stages

Run `bernstein-org-kit next code-review-merge` to see the first dependency-ready stage, its role and any human approval gates. For workflows with a brief, the preview also includes required inputs, the expected deliverable, blocking conditions and a task description.

```sh
bernstein-org-kit next code-review-merge
bernstein-org-kit next code-review-merge --limit 1 --json
```

After the actual artifact has independent acceptance, use its SHA-256 digest to model progress. If `DRAFT_SHA256` contains that digest, run the following command.

```sh
bernstein-org-kit next code-review-merge --accepted "draft-change=$DRAFT_SHA256"
```

The next three stages are `review-correctness`, `review-security` and `run-tests`. The merge stage still depends on all three. Repeat `--accepted STAGE=SHA256` for each accepted stage, including its ancestors, in any order. A duplicate stage, unknown ID, malformed digest or missing dependency ends the preview with an error.

Use `--workspace DIR` to select local workflow and role overrides. The default preview lists up to three ready stages. Adjust `--limit N` to change that count. JSON includes the total in `ready_count`, the current plan hash and all unmet direct dependencies in `waiting_on`.

The command reads the graph without executing a stage or saving progress. It checks the shape and consistency of manual declarations only. It cannot verify file contents, independent acceptance or human approvals. Recheck the actual receipts against the current plan before acting.

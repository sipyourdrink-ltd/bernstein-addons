# Test a process change on the same cases

A drafting agent can save time while creating more work for the person checking it. Pick the metric that matters for this trial and cap the other costs **before** anyone sees the candidate results.

## Demonstration

From the plugin directory, run the two commands below. The supplied plan digests and observations are fictional.

```sh
bernstein-org-kit trial guides/trial-protocol.json
bernstein-org-kit trial guides/trial-protocol.json guides/trial-results.json --json
```

The baseline takes 200 ms across the two fixtures. The candidate takes 160 ms, but reviewer effort rises from 40 to 51 ms. Its budget is 50 ms. The second command reports `hold` and exits with status 2 even though the candidate passed both cases and finished sooner.

## Use your own protocol

1. Obtain the `plan_hash` of each compiled workflow. Choose at least two distinct held-out case IDs. Define a fixed rubric, reviewer, control inputs and resource envelope outside the trial. Use a fresh ID for each paired repeat. Retain the actual evidence separately.
2. Freeze the protocol before measuring. Set `priority` to one metric and specify **total candidate ceilings** for all three, in integer units. Record the printed digest with an independent reviewer. Keys are sorted and compactly encoded in JSON for the digest. Array order matters.
3. Record one row for each case and plan, including failures. Use nonnegative integers for wall time in milliseconds, human review effort in person-milliseconds and cost in millionths of a US dollar. Measure elapsed time end to end including review waits. Do not add reviewer effort again. An independent reviewer supplies the boolean `passed` using the same rubric for both arms.
4. Evaluate both arms with the frozen protocol. Inspect `candidate_minus_baseline` and individual rows. The candidate must pass **every** case, remain inside every ceiling and strictly reduce the chosen total. Any failed condition yields `hold`. A malformed protocol or incomplete pairing returns 1. A valid candidate for human review returns 0. The tool never changes a plan, grants rights or merges work.
5. If the priority, rubric or population changes, start another trial with fresh holdouts. Keep the original report. Avoid refining a candidate repeatedly on its test set.

The digest detects a mismatch between the two input files. It cannot prove that results were measured honestly or that the protocol was registered before the trial. Verify the independent record. A small paired example does not establish generalization, statistical significance or deployment safety.

## Design references

- Alex Chernysh (2025), *SYNAPSE: A Framework for AI-Driven Adaptive Software Engineering*, section on adaptive metric selection. We adopt context-specific priorities between trials and keep a fixed comparison within each one. This is a design choice. The prototype's synthetic example does not validate this command.
- Charles I. Jones et al., [*Recursive Self-Improvement and the Pace of AI Progress*](https://www.anthropic.com/research/working-papers/2026-04/recursive-self-improvement-and-the-pace-of-ai-progress.pdf), Anthropic Institute Working Paper 2026-04, December 10, 2026, pp. 5–6. Their discussion of remaining human bottlenecks motivates tracking review separately. Their scenario frequencies describe the chosen parameter grid. This local comparison does not import the paper's projections or infer a probability of improvement.

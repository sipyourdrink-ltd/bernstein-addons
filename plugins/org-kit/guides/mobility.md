# Civilian automated passenger service studies

Use these six workflows to review fictional study exports and mock passenger interactions. They run on synthetic evidence only. Do not connect a vehicle, a dispatch service, a passenger account or a hardware simulator. None of the outputs establishes roadworthiness, service readiness or accessibility for real passengers.

## Choose the question

| Question | Workflow | Evidence to inspect |
|---|---|---|
| Which conditions are missing despite high run counts? | `mobility-domain-coverage` | Required combinations and unique valid cases |
| Can these simulator releases be compared? | `mobility-simulator-comparison` | Scenario, seed, iteration and metric parity |
| Does an accommodation survive a booking edit? | `mobility-booking-access` | Mock selections, resource states and confirmations |
| Does a corrected announcement reach every channel? | `mobility-announcement-parity` | Revision, meaning and latency per channel |
| Does the support request survive a channel switch? | `mobility-help-continuity` | Request ID, context and acknowledgement history |
| Which conclusions exceed the study? | `mobility-claim-boundary` | Claim wording, denominators and exclusions |

## Inspect a case offline

Use an installed copy of the plugin that includes these files. The following commands inspect the packaged graph without executing a model.

```sh
bernstein-org-kit workflows show mobility-domain-coverage
bernstein-org-kit workflows compile mobility-domain-coverage
```

Start with two lighting classes and two weather classes. Four fictional runs cover dry daylight twice, wet daylight once and dry night once. The draft should report three covered combinations out of four and identify wet night as missing. Another dry daylight result leaves that count unchanged. Ask a separate reviewer to trace the missing row to the frozen matrix before accepting the exact report digest. An unresolved coverage gap keeps the completeness claim on hold.

For accessibility work, record the version of each mock screen and transcript. Use the same fictional event ID across text and audio. Check a negative example such as a stale message after a correction, then repeat with the corrected fixture. Human reviewers decide what a later study needs. A policy acknowledgement for previewing a stage conveys no authority to operate a service.

## Design references

- [ASAM OpenODD 1.0.0](https://www.asam.net/standards/detail/openodd/) describes taxonomies and inclusion rules for an operational design domain. The coverage exercise uses an invented, finite matrix.
- [UNECE guidance on automated driving, virtual testing discussion](https://unece.org/sites/default/files/2025-05/Automated%20Driving_Brochure_combined_2e.pdf#page=98) motivates the explicit limitations on simulated evidence.
- [US Department of Transportation Inclusive Design Challenge](https://www.transportation.gov/accessibility/inclusivedesign) motivates passenger-centered accessibility questions.
- [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/) provides reference points for keyboard operation, focus order and status messages in mock web interfaces. The exercises do not constitute a conformance audit.

Try `bernstein-org-kit rehearse mobility-domain-coverage` and then append `--reveal` to compare your answer.

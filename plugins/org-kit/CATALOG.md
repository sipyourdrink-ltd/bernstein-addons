# Workflows by outcome

Choose a scenario, open its graph and inspect the brief before commissioning work. The deliverables below are drafts for independent review. See [how to run a stage](README.md#start-with-an-outcome).

Try a case before running a stage. Replace the workflow name in the example with any name below. Add `--reveal` after you have made your decision.

```sh
bernstein-org-kit rehearse agent-delegation-boundaries
```

## Accessibility

| Situation | Workflow | Draft file |
|---|---|---|
| A dialog opens from a scrolling list beneath a sticky header | [`keyboard-focus-recovery`](src/bernstein_org_kit/kit/workflows/keyboard-focus-recovery.json) | `focus-path.md` |
| A planning board currently requires dragging cards between columns | [`non-drag-task-equivalence`](src/bernstein_org_kit/kit/workflows/non-drag-task-equivalence.json) | `move-parity.csv` |
| An assistant streams partial results and users miss completion or cancellation notices | [`assistive-status-feedback`](src/bernstein_org_kit/kit/workflows/assistive-status-feedback.json) | `status-evidence.md` |

## Agent operations

| Situation | Workflow | Draft file |
|---|---|---|
| A specialist agent upgrades its handoff format while consumers still read the previous version | [`agent-handoff-compatibility`](src/bernstein_org_kit/kit/workflows/agent-handoff-compatibility.json) | `handoff-matrix.json` |
| An agent times out after submitting work and the coordinator has no final receipt | [`uncertain-attempt-reconciliation`](src/bernstein_org_kit/kit/workflows/uncertain-attempt-reconciliation.json) | `attempt-reconciliation.json` |
| Multiple coding agents need a plan for overlapping changes to shared modules | [`parallel-work-scope-plan`](src/bernstein_org_kit/kit/workflows/parallel-work-scope-plan.json) | `work-partitions.json` |
| A long-running task resumes from a summary that may have lost constraints | [`agent-context-compaction-check`](src/bernstein_org_kit/kit/workflows/agent-context-compaction-check.json) | `carryover-check.csv` |
| A branching agent run may use its call allowance before collecting essential results | [`agent-budget-exhaustion`](src/bernstein_org_kit/kit/workflows/agent-budget-exhaustion.json) | `budget-stress.json` |
| Two agents return contradictory conclusions from apparently independent sources | [`agent-result-arbitration`](src/bernstein_org_kit/kit/workflows/agent-result-arbitration.json) | `disagreement-table.md` |
| A fan-out dashboard loses links between parent requests and worker results | [`agent-trace-continuity`](src/bernstein_org_kit/kit/workflows/agent-trace-continuity.json) | `trace-gaps.csv` |

## AI governance

| Situation | Workflow | Draft file |
|---|---|---|
| A planning agent delegates part of an approved task to a specialist | [`agent-delegation-boundaries`](src/bernstein_org_kit/kit/workflows/agent-delegation-boundaries.json) | `delegation.csv` |
| A workflow must pause when an operator cancels an in-flight request | [`human-override-rehearsal`](src/bernstein_org_kit/kit/workflows/human-override-rehearsal.json) | `override-timeline.json` |
| A model retirement notice may affect hidden defaults and fallback routes | [`model-retirement-inventory`](src/bernstein_org_kit/kit/workflows/model-retirement-inventory.json) | `retirement-register.csv` |
| A new assistant adds a cache and changes where conversation metadata is kept | [`inference-retention-map`](src/bernstein_org_kit/kit/workflows/inference-retention-map.json) | `retention-map.csv` |
| A customer journey switches between a human, a bot and a generated summary | [`ai-disclosure-inventory`](src/bernstein_org_kit/kit/workflows/ai-disclosure-inventory.json) | `disclosure-matrix.md` |
| A user disputes the evidence behind an automated recommendation | [`ai-contestability-drill`](src/bernstein_org_kit/kit/workflows/ai-contestability-drill.json) | `appeal-brief.md` |
| A product page describes an assistant as more reliable than its predecessor | [`model-claim-substantiation`](src/bernstein_org_kit/kit/workflows/model-claim-substantiation.json) | `claim-register.md` |

## Astronomy

| Situation | Workflow | Draft file |
|---|---|---|
| Two synthetic light curves disagree after a data-format round trip | [`stellar-time-reference`](src/bernstein_org_kit/kit/workflows/stellar-time-reference.json) | `time-alignment.csv` |
| A simulated star has two plausible counterparts in a catalogue from another epoch | [`stellar-catalogue-associations`](src/bernstein_org_kit/kit/workflows/stellar-catalogue-associations.json) | `candidate-links.csv` |
| An apparent dip in a fictional stellar light curve changes after data cleaning | [`stellar-flux-mask-review`](src/bernstein_org_kit/kit/workflows/stellar-flux-mask-review.json) | `flux-sensitivity.md` |
| A mock image overlay looks aligned at the center but shifted near the corners | [`galaxy-image-registration`](src/bernstein_org_kit/kit/workflows/galaxy-image-registration.json) | `registration-residuals.csv` |
| An exported galaxy spectrum changes shape when plotted on another spectral axis | [`galaxy-spectrum-unit-parity`](src/bernstein_org_kit/kit/workflows/galaxy-spectrum-unit-parity.json) | `spectral-parity.csv` |
| A mock survey release changes a reported galaxy count without a clear explanation | [`astronomy-result-lineage`](src/bernstein_org_kit/kit/workflows/astronomy-result-lineage.json) | `survey-lineage.json` |

## BCI research

| Situation | Workflow | Draft file |
|---|---|---|
| A BCI study information packet offers only one way to ask a question | [`bci-communication-access`](src/bernstein_org_kit/kit/workflows/bci-communication-access.json) | `access-routes.csv` |
| A fictional request stops future data use while earlier records have separate terms | [`bci-withdrawal-scope`](src/bernstein_org_kit/kit/workflows/bci-withdrawal-scope.json) | `withdrawal-scope.csv` |
| A mock BCI outcome diary counts duplicate submissions as separate days | [`bci-diary-completeness`](src/bernstein_org_kit/kit/workflows/bci-diary-completeness.json) | `diary-coverage.csv` |
| A fictional sponsor handoff leaves a gap in promised support | [`bci-poststudy-commitments`](src/bernstein_org_kit/kit/workflows/bci-poststudy-commitments.json) | `support-continuity.md` |
| An assisted communication demo confuses suggested text with confirmed words | [`bci-authorship-provenance`](src/bernstein_org_kit/kit/workflows/bci-authorship-provenance.json) | `attribution-audit.csv` |
| A new BCI research summary lists a reuse purpose absent from the original brief | [`bci-secondary-use-inventory`](src/bernstein_org_kit/kit/workflows/bci-secondary-use-inventory.json) | `reuse-questions.md` |

## Compliance

| Situation | Workflow | Draft file |
|---|---|---|
| A new regulator publication appears to change a control already in use | [`regulatory-change-crosswalk`](src/bernstein_org_kit/kit/workflows/regulatory-change-crosswalk.json) | `rule-delta.md` |

## Data

| Situation | Workflow | Draft file |
|---|---|---|
| A source field changes units while downstream reports still expect the earlier definition | [`dataset-impact-lineage`](src/bernstein_org_kit/kit/workflows/dataset-impact-lineage.json) | `impact-map.csv` |
| Late events need a bounded correction to previously closed time partitions | [`event-time-backfill-plan`](src/bernstein_org_kit/kit/workflows/event-time-backfill-plan.json) | `backfill-plan.json` |
| A dashboard reports current data even though its source stopped updating | [`data-freshness-triage`](src/bernstein_org_kit/kit/workflows/data-freshness-triage.json) | `freshness-timeline.md` |
| Two dashboards show different activation rates for the same period | [`metric-definition-reconciliation`](src/bernstein_org_kit/kit/workflows/metric-definition-reconciliation.json) | `metric-bridge.csv` |
| A queue replay inflates usage totals while some valid events share timestamps | [`duplicate-event-reconciliation`](src/bernstein_org_kit/kit/workflows/duplicate-event-reconciliation.json) | `duplicate-ledger.csv` |
| Offline feature values differ from those available at prediction time | [`feature-time-parity`](src/bernstein_org_kit/kit/workflows/feature-time-parity.json) | `feature-parity.csv` |

## Editorial

| Situation | Workflow | Draft file |
|---|---|---|
| Turn a short JSON lead into a sourced news draft | [`seed-to-news-draft`](src/bernstein_org_kit/kit/workflows/seed-to-news-draft.json) | `news-draft.md` |
| Trace a corrected fact through syndicated formats | [`correction-impact-map`](src/bernstein_org_kit/kit/workflows/correction-impact-map.json) | `correction-map.csv` |
| Check whether a supplied media asset supports its proposed caption | [`media-provenance-brief`](src/bernstein_org_kit/kit/workflows/media-provenance-brief.json) | `media-context.md` |
| Prevent a poll headline from overstating a change | [`poll-reporting-check`](src/bernstein_org_kit/kit/workflows/poll-reporting-check.json) | `poll-brief.md` |
| Prepare a timed literary radio segment from a cited scene | [`audio-cue-sheet`](src/bernstein_org_kit/kit/workflows/audio-cue-sheet.json) | `cue-sheet.csv` |
| Check a translated quotation before it appears in a headline | [`quote-context-review`](src/bernstein_org_kit/kit/workflows/quote-context-review.json) | `quotation-note.md` |

## Education

| Situation | Workflow | Draft file |
|---|---|---|
| Build a classroom exercise for checking an AI answer | [`teacher-ai-practicum`](src/bernstein_org_kit/kit/workflows/teacher-ai-practicum.json) | `practicum.md` |
| Redesign an assignment for declared AI assistance | [`assessment-process-redesign`](src/bernstein_org_kit/kit/workflows/assessment-process-redesign.json) | `assessment-design.md` |
| Replace stale or inaccessible materials in a course reading list | [`course-resource-refresh`](src/bernstein_org_kit/kit/workflows/course-resource-refresh.json) | `reading-list-delta.csv` |

## Engineering

| Situation | Workflow | Draft file |
|---|---|---|
| Two builds of the same revision produce different package digests | [`release-build-reproducibility`](src/bernstein_org_kit/kit/workflows/release-build-reproducibility.json) | `build-comparison.md` |
| An API change preserves the schema but changes pagination and default values | [`consumer-contract-replay`](src/bernstein_org_kit/kit/workflows/consumer-contract-replay.json) | `consumer-impact.json` |
| A small rollout has mixed latency and error signals across regions | [`canary-rollback-decision`](src/bernstein_org_kit/kit/workflows/canary-rollback-decision.json) | `canary-decision.md` |
| A changed-files optimization skips expensive suites on most pull requests | [`ci-test-selection-audit`](src/bernstein_org_kit/kit/workflows/ci-test-selection-audit.json) | `selection-audit.csv` |
| A completed experiment leaves stale feature switches in multiple clients | [`feature-flag-sunset`](src/bernstein_org_kit/kit/workflows/feature-flag-sunset.json) | `flag-sunset.md` |

## Finance

| Situation | Workflow | Draft file |
|---|---|---|
| Large receipts could slip past a payroll week in a rolling cash forecast | [`cash-forecast-stress`](src/bernstein_org_kit/kit/workflows/cash-forecast-stress.json) | `cash-weeks.csv` |
| A statement closing balance differs from the cash ledger | [`bank-reconciliation`](src/bernstein_org_kit/kit/workflows/bank-reconciliation.json) | `bank-bridge.csv` |
| Two subsidiaries report different balances for the same trading relationship | [`intercompany-breaks`](src/bernstein_org_kit/kit/workflows/intercompany-breaks.json) | `intercompany-breaks.csv` |
| A customer disputes an invoice after a metering or pricing change | [`usage-billing-replay`](src/bernstein_org_kit/kit/workflows/usage-billing-replay.json) | `meter-bridge.csv` |
| A processor deposits less than the gross sales dashboard shows | [`payout-batch-bridge`](src/bernstein_org_kit/kit/workflows/payout-batch-bridge.json) | `payout-bridge.csv` |
| Service receipts and invoices span the month-end close | [`period-cutoff-review`](src/bernstein_org_kit/kit/workflows/period-cutoff-review.json) | `cutoff-workpaper.csv` |
| A currency move obscures the operating change in a monthly report | [`fx-variance-bridge`](src/bernstein_org_kit/kit/workflows/fx-variance-bridge.json) | `fx-bridge.csv` |
| A validator update changes which structured invoices pass | [`einvoice-rule-regression`](src/bernstein_org_kit/kit/workflows/einvoice-rule-regression.json) | `validation-delta.json` |
| A requested refund may overlap a partial return or an open dispute | [`refund-exposure-check`](src/bernstein_org_kit/kit/workflows/refund-exposure-check.json) | `refund-exposure.csv` |

## Heritage

| Situation | Workflow | Draft file |
|---|---|---|
| Document a proposed cultural collection for AI reuse | [`collection-reuse-card`](src/bernstein_org_kit/kit/workflows/collection-reuse-card.json) | `reuse-card.md` |
| Reconcile a digitized volume with its IIIF presentation manifest | [`iiif-manifest-parity`](src/bernstein_org_kit/kit/workflows/iiif-manifest-parity.json) | `canvas-diff.csv` |
| Assess OCR before a newspaper archive becomes searchable | [`ocr-sampling-plan`](src/bernstein_org_kit/kit/workflows/ocr-sampling-plan.json) | `ocr-quality.csv` |
| Disambiguate colliding catalogue headings without merging records | [`authority-record-split`](src/bernstein_org_kit/kit/workflows/authority-record-split.json) | `authority-proposals.csv` |
| Prepare exhibit text that preserves disputed provenance | [`exhibit-label-evidence`](src/bernstein_org_kit/kit/workflows/exhibit-label-evidence.json) | `label-draft.md` |
| Reconcile an archive transfer before accepting custody | [`preservation-transfer-check`](src/bernstein_org_kit/kit/workflows/preservation-transfer-check.json) | `fixity-report.csv` |
| Prepare a segment-level access proposal for an oral history | [`oral-history-access-map`](src/bernstein_org_kit/kit/workflows/oral-history-access-map.json) | `access-map.csv` |

## Legal

| Situation | Workflow | Draft file |
|---|---|---|
| An addendum replaces part of a schedule referenced by two order forms | [`contract-amendment-map`](src/bernstein_org_kit/kit/workflows/contract-amendment-map.json) | `clause-lineage.csv` |
| A renewal date approaches while the agreement distinguishes dispatch from receipt | [`renewal-notice-window`](src/bernstein_org_kit/kit/workflows/renewal-notice-window.json) | `notice-calendar.csv` |
| Two exhibits describe the same event on different dates | [`matter-chronology`](src/bernstein_org_kit/kit/workflows/matter-chronology.json) | `event-timeline.csv` |
| A scheduled retention expiry overlaps an active preservation instruction | [`preservation-scope-conflict`](src/bernstein_org_kit/kit/workflows/preservation-scope-conflict.json) | `hold-conflicts.csv` |
| A draft memo contains AI-generated citations and quoted holdings | [`legal-citation-audit`](src/bernstein_org_kit/kit/workflows/legal-citation-audit.json) | `citation-report.md` |

## Localization

| Situation | Workflow | Draft file |
|---|---|---|
| Test localized message bundles before a release | [`locale-message-parity`](src/bernstein_org_kit/kit/workflows/locale-message-parity.json) | `message-parity.json` |
| Review mixed right-to-left and left-to-right product screens | [`bidi-reading-order`](src/bernstein_org_kit/kit/workflows/bidi-reading-order.json) | `bidi-cases.md` |
| Reconcile conflicting terminology after a product rename | [`term-bank-reconciliation`](src/bernstein_org_kit/kit/workflows/term-bank-reconciliation.json) | `term-changes.csv` |
| Review automatic captions against a fixed media edit | [`caption-track-review`](src/bernstein_org_kit/kit/workflows/caption-track-review.json) | `caption-fixes.vtt` |

## Logistics

| Situation | Workflow | Draft file |
|---|---|---|
| A lot was split, repacked and shipped through multiple sites | [`lot-trace-reconstruction`](src/bernstein_org_kit/kit/workflows/lot-trace-reconstruction.json) | `lot-lineage.csv` |
| A shipment file contains conflicting carton counts and destination references | [`shipment-document-check`](src/bernstein_org_kit/kit/workflows/shipment-document-check.json) | `shipment-mismatches.csv` |
| A warehouse count disagrees with the inventory snapshot after a shift change | [`cycle-count-variance`](src/bernstein_org_kit/kit/workflows/cycle-count-variance.json) | `count-bridge.csv` |
| A revised inbound arrival date threatens committed delivery windows | [`inbound-delay-impact`](src/bernstein_org_kit/kit/workflows/inbound-delay-impact.json) | `shortfall-windows.csv` |
| Returned merchandise changes carriers and arrives in several parcels | [`returns-custody-reconciliation`](src/bernstein_org_kit/kit/workflows/returns-custody-reconciliation.json) | `returns-custody.csv` |

## Mathematics

| Situation | Workflow | Draft file |
|---|---|---|
| An automated formalization compiles but may have changed the original theorem | [`theorem-statement-correspondence`](src/bernstein_org_kit/kit/workflows/theorem-statement-correspondence.json) | `statement-correspondence.md` |
| A theorem appears finished while one imported lemma remains provisional | [`proof-assumption-closure`](src/bernstein_org_kit/kit/workflows/proof-assumption-closure.json) | `axiom-closure.csv` |
| A conjecture survives random examples but a small boundary case may contradict it | [`finite-conjecture-witness`](src/bernstein_org_kit/kit/workflows/finite-conjecture-witness.json) | `witness-record.json` |
| A solver reports an impossible Boolean assignment and supplies a proof certificate | [`finite-proof-certificate-replay`](src/bernstein_org_kit/kit/workflows/finite-proof-certificate-replay.json) | `certificate-replay.json` |
| A numerical estimate is being used to support a strict inequality | [`rigorous-bound-review`](src/bernstein_org_kit/kit/workflows/rigorous-bound-review.json) | `bound-ledger.md` |
| Several proof fragments pass separately but fail when assembled into one argument | [`lemma-dependency-replay`](src/bernstein_org_kit/kit/workflows/lemma-dependency-replay.json) | `lemma-build-map.csv` |

## Medtech

| Situation | Workflow | Draft file |
|---|---|---|
| A medical technology brief applies a result to a different product version | [`medtech-claim-trace`](src/bernstein_org_kit/kit/workflows/medtech-claim-trace.json) | `claim-scope.csv` |
| A mock human factors dossier cites the same appendix for several audiences | [`medtech-human-factors-index`](src/bernstein_org_kit/kit/workflows/medtech-human-factors-index.json) | `human-factors-index.csv` |
| A plain-language information sheet drops a qualification from the source | [`medtech-lay-copy-parity`](src/bernstein_org_kit/kit/workflows/medtech-lay-copy-parity.json) | `lay-copy-diff.md` |
| An alternative format loses a limitation carried only by a chart | [`medtech-document-access`](src/bernstein_org_kit/kit/workflows/medtech-document-access.json) | `format-gaps.csv` |
| A mock AI disclosure tells different audiences different things about review | [`medtech-ai-disclosure-map`](src/bernstein_org_kit/kit/workflows/medtech-ai-disclosure-map.json) | `disclosure-map.md` |
| A revised evidence note has stale copies in a documentation library | [`medtech-revision-propagation`](src/bernstein_org_kit/kit/workflows/medtech-revision-propagation.json) | `revision-impact.csv` |

## Mobility

| Situation | Workflow | Draft file |
|---|---|---|
| A synthetic shuttle study reports complete coverage after repeated runs | [`mobility-domain-coverage`](src/bernstein_org_kit/kit/workflows/mobility-domain-coverage.json) | `domain-coverage.csv` |
| Two simulator releases produce different summaries for the same invented journeys | [`mobility-simulator-comparison`](src/bernstein_org_kit/kit/workflows/mobility-simulator-comparison.json) | `release-pairs.json` |
| A mock autonomous shuttle booking loses an accessibility option after editing a trip | [`mobility-booking-access`](src/bernstein_org_kit/kit/workflows/mobility-booking-access.json) | `booking-parity.csv` |
| A simulated shuttle announces a changed stop differently across passenger channels | [`mobility-announcement-parity`](src/bernstein_org_kit/kit/workflows/mobility-announcement-parity.json) | `notice-timeline.csv` |
| A simulated passenger support conversation loses context when switching to text | [`mobility-help-continuity`](src/bernstein_org_kit/kit/workflows/mobility-help-continuity.json) | `help-continuity.md` |
| A summary turns a synthetic passenger study into an unsupported deployment claim | [`mobility-claim-boundary`](src/bernstein_org_kit/kit/workflows/mobility-claim-boundary.json) | `claim-bounds.md` |

## Model evaluation

| Situation | Workflow | Draft file |
|---|---|---|
| A previously resolved agent mistake has returned after a prompt edit | [`agent-failure-regression`](src/bernstein_org_kit/kit/workflows/agent-failure-regression.json) | `regression-case.json` |
| A candidate succeeds once in several attempts but must work consistently on every run | [`repeated-trial-reliability`](src/bernstein_org_kit/kit/workflows/repeated-trial-reliability.json) | `trial-reliability.csv` |
| A model grader upgrade changes pass rates despite unchanged candidate answers | [`grader-calibration`](src/bernstein_org_kit/kit/workflows/grader-calibration.json) | `grader-delta.csv` |
| The assistant cites real documents that do not support its answer | [`retrieval-grounding-audit`](src/bernstein_org_kit/kit/workflows/retrieval-grounding-audit.json) | `grounding-ledger.csv` |
| A lab result may not transfer to tasks phrased like routine user requests | [`evaluation-transfer-gap`](src/bernstein_org_kit/kit/workflows/evaluation-transfer-gap.json) | `transfer-gap.md` |
| New training examples resemble items in the release benchmark | [`evaluation-split-integrity`](src/bernstein_org_kit/kit/workflows/evaluation-split-integrity.json) | `split-overlap.csv` |
| A lower-cost model could serve some task classes without degrading critical outcomes | [`model-route-quality-frontier`](src/bernstein_org_kit/kit/workflows/model-route-quality-frontier.json) | `routing-options.csv` |

## Nonprofit

| Situation | Workflow | Draft file |
|---|---|---|
| Reconcile a grant progress narrative with its indicator definitions | [`grant-outcome-report`](src/bernstein_org_kit/kit/workflows/grant-outcome-report.json) | `grant-progress.md` |
| Check an AI-assisted appeal against authorized use-of-funds claims | [`fundraising-appeal-proof`](src/bernstein_org_kit/kit/workflows/fundraising-appeal-proof.json) | `appeal-review.md` |
| Plan volunteer coverage without assigning people | [`volunteer-service-capacity`](src/bernstein_org_kit/kit/workflows/volunteer-service-capacity.json) | `coverage-options.csv` |

## People

| Situation | Workflow | Draft file |
|---|---|---|
| Identify team training needs after a task changes | [`role-ai-skill-map`](src/bernstein_org_kit/kit/workflows/role-ai-skill-map.json) | `role-skills.csv` |
| Rehearse continuity when a role changes hands | [`handover-rehearsal`](src/bernstein_org_kit/kit/workflows/handover-rehearsal.json) | `handover-gaps.md` |
| Design a first-week practice assignment with no live access | [`onboarding-sandbox-brief`](src/bernstein_org_kit/kit/workflows/onboarding-sandbox-brief.json) | `first-week-lab.md` |
| Test whether a workshop changed a work process | [`training-transfer-evaluation`](src/bernstein_org_kit/kit/workflows/training-transfer-evaluation.json) | `training-evaluation.md` |

## Physics

| Situation | Workflow | Draft file |
|---|---|---|
| Two simulator outputs disagree on which logical qubit carries an excitation | [`quantum-basis-order`](src/bernstein_org_kit/kit/workflows/quantum-basis-order.json) | `basis-order-map.csv` |
| A simulation report confuses whole-system purity with the entropy of one subsystem | [`reduced-state-entropy`](src/bernstein_org_kit/kit/workflows/reduced-state-entropy.json) | `subsystem-entropy.json` |
| A simulated time evolution appears more accurate only because the comparison time changed | [`product-formula-convergence`](src/bernstein_org_kit/kit/workflows/product-formula-convergence.json) | `evolution-convergence.csv` |
| Energy looks stable across tensor-network runs while the target correlation still changes | [`tensor-network-convergence`](src/bernstein_org_kit/kit/workflows/tensor-network-convergence.json) | `sweep-stability.md` |
| A classical-shadow estimate changes after measurement records are reshuffled | [`classical-shadow-reanalysis`](src/bernstein_org_kit/kit/workflows/classical-shadow-reanalysis.json) | `shadow-estimates.csv` |
| A variational calculation claims an energy below the exact finite-model minimum | [`variational-energy-baseline`](src/bernstein_org_kit/kit/workflows/variational-energy-baseline.json) | `variational-gap.csv` |

## Privacy

| Situation | Workflow | Draft file |
|---|---|---|
| A personal data access request spans archived and current systems | [`access-request-coverage`](src/bernstein_org_kit/kit/workflows/access-request-coverage.json) | `search-coverage.csv` |
| A vendor adds a downstream processor or changes a processing location | [`subprocessor-change-trace`](src/bernstein_org_kit/kit/workflows/subprocessor-change-trace.json) | `processor-delta.csv` |
| A proposed feature would reuse existing data for a second purpose | [`privacy-impact-intake`](src/bernstein_org_kit/kit/workflows/privacy-impact-intake.json) | `impact-intake.md` |
| A withdrawal event arrives after a newer import in two downstream tools | [`preference-sync-replay`](src/bernstein_org_kit/kit/workflows/preference-sync-replay.json) | `preference-replay.json` |
| The data catalog lists pipelines missing from the processing register | [`processing-register-drift`](src/bernstein_org_kit/kit/workflows/processing-register-drift.json) | `register-gaps.csv` |

## Procurement

| Situation | Workflow | Draft file |
|---|---|---|
| Three supplier bids use different volume bands and exclude different services | [`bid-scope-comparison`](src/bernstein_org_kit/kit/workflows/bid-scope-comparison.json) | `bid-comparison.csv` |
| A backup supplier may share the same upstream dependency as the incumbent | [`alternate-source-readiness`](src/bernstein_org_kit/kit/workflows/alternate-source-readiness.json) | `source-gaps.md` |
| A service owner needs comparable in-house, outsourced and hybrid operating costs | [`make-buy-cost-model`](src/bernstein_org_kit/kit/workflows/make-buy-cost-model.json) | `service-options.csv` |
| A SaaS renewal quote counts seats differently from the contract | [`saas-seat-true-up`](src/bernstein_org_kit/kit/workflows/saas-seat-true-up.json) | `seat-variance.csv` |
| A supplier requests an increase based on a revised market index | [`indexed-price-check`](src/bernstein_org_kit/kit/workflows/indexed-price-check.json) | `index-calculation.csv` |

## Public service

| Situation | Workflow | Draft file |
|---|---|---|
| Map redacted consultation submissions to policy questions | [`consultation-response-map`](src/bernstein_org_kit/kit/workflows/consultation-response-map.json) | `response-map.csv` |
| Explain a public service change across digital and offline channels | [`accessible-service-notice`](src/bernstein_org_kit/kit/workflows/accessible-service-notice.json) | `service-notice.md` |

## Publishing

| Situation | Workflow | Draft file |
|---|---|---|
| Check an ebook after a print-to-digital conversion | [`ebook-navigation-audit`](src/bernstein_org_kit/kit/workflows/ebook-navigation-audit.json) | `ebook-repairs.csv` |

## Research

| Situation | Workflow | Draft file |
|---|---|---|
| Recheck a manuscript bibliography for post-publication updates | [`citation-status-sweep`](src/bernstein_org_kit/kit/workflows/citation-status-sweep.json) | `citation-flags.csv` |
| Calibrate evidence screening before a literature review | [`review-screening-pilot`](src/bernstein_org_kit/kit/workflows/review-screening-pilot.json) | `screening-pilot.csv` |
| Compare reported analyses with the registered plan | [`preregistration-deviation-map`](src/bernstein_org_kit/kit/workflows/preregistration-deviation-map.json) | `deviation-map.csv` |
| Check manuscript figures against released data tables | [`figure-data-reconciliation`](src/bernstein_org_kit/kit/workflows/figure-data-reconciliation.json) | `figure-checks.csv` |
| Prepare a critical apparatus from conflicting editions | [`archive-source-collation`](src/bernstein_org_kit/kit/workflows/archive-source-collation.json) | `variants.tsv` |

## Sales

| Situation | Workflow | Draft file |
|---|---|---|
| A customer requests service credits after overlapping outages | [`service-credit-review`](src/bernstein_org_kit/kit/workflows/service-credit-review.json) | `service-credit.md` |
| A customer pilot ends with mixed results across success criteria | [`pilot-evidence-review`](src/bernstein_org_kit/kit/workflows/pilot-evidence-review.json) | `pilot-scorecard.md` |
| A proposed deal combines free months, volume discounts and a reseller rebate | [`discount-waterfall`](src/bernstein_org_kit/kit/workflows/discount-waterfall.json) | `deal-waterfall.csv` |
| An order form and the last approved quote disagree before signature | [`quote-to-contract-diff`](src/bernstein_org_kit/kit/workflows/quote-to-contract-diff.json) | `order-discrepancies.csv` |
| A customer requests a managed exit with open invoices and export obligations | [`customer-exit-handoff`](src/bernstein_org_kit/kit/workflows/customer-exit-handoff.json) | `exit-dependencies.md` |

## Original workflows

These graphs also have practice cases. Their original format omits the brief.

- [`ai-governance-review`](src/bernstein_org_kit/kit/workflows/ai-governance-review.json)
- [`audit-evidence-pack`](src/bernstein_org_kit/kit/workflows/audit-evidence-pack.json)
- [`code-review-merge`](src/bernstein_org_kit/kit/workflows/code-review-merge.json)
- [`deprecation-rollout`](src/bernstein_org_kit/kit/workflows/deprecation-rollout.json)
- [`disaster-recovery-drill`](src/bernstein_org_kit/kit/workflows/disaster-recovery-drill.json)
- [`document-review`](src/bernstein_org_kit/kit/workflows/document-review.json)
- [`executive-teammate`](src/bernstein_org_kit/kit/workflows/executive-teammate.json)
- [`finops-spend-audit`](src/bernstein_org_kit/kit/workflows/finops-spend-audit.json)
- [`incident-postmortem`](src/bernstein_org_kit/kit/workflows/incident-postmortem.json)
- [`it-service-desk-request`](src/bernstein_org_kit/kit/workflows/it-service-desk-request.json)
- [`legal-adversarial-review`](src/bernstein_org_kit/kit/workflows/legal-adversarial-review.json)
- [`mcp-plugin-vetting`](src/bernstein_org_kit/kit/workflows/mcp-plugin-vetting.json)
- [`plan-then-execute`](src/bernstein_org_kit/kit/workflows/plan-then-execute.json)
- [`procure-to-pay-3way`](src/bernstein_org_kit/kit/workflows/procure-to-pay-3way.json)
- [`release-pipeline`](src/bernstein_org_kit/kit/workflows/release-pipeline.json)
- [`security-advisory-hotfix`](src/bernstein_org_kit/kit/workflows/security-advisory-hotfix.json)
- [`spec-to-release`](src/bernstein_org_kit/kit/workflows/spec-to-release.json)
- [`support-resolution`](src/bernstein_org_kit/kit/workflows/support-resolution.json)
- [`vendor-security-rfp`](src/bernstein_org_kit/kit/workflows/vendor-security-rfp.json)
- [`zero-downtime-migration`](src/bernstein_org_kit/kit/workflows/zero-downtime-migration.json)

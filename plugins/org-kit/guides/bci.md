# Brain-computer interface research administration

Six paper exercises help teams find gaps in participant-facing documents, evidence logs and handoffs. The `bci-research-coordinator` organizes the evidence. A qualified human investigator and the appropriate ethics, accessibility or privacy reviewer retain decisions.

Use only fictional documents and invented metadata. Exclude real participants, records, recordings, neural signals and equipment. Stop if provenance is unclear. These exercises provide no clinical advice, consent determination or permission to act.

## Review a case

```sh
bernstein-org-kit workflows show bci-diary-completeness
bernstein-org-kit workflows compile bci-diary-completeness
```

For an offline exercise, give one reviewer the fictional case and another the expected evidence gap. Have the first reviewer record what the documents support, what is missing and who must resolve it. Compare the results only after the first draft is frozen. An authorized independent reviewer checks the exact artifact digest. A completed exercise leaves real-world permissions unchanged.

| Workflow | Question for the reviewer | Check before handing off |
|---|---|---|
| `bci-communication-access` | Can someone decline or ask a question without speech or the research interface? | Remove the default reply channel from the mock packet and trace every choice again. |
| `bci-withdrawal-scope` | Which purposes and periods does the request address? | Keep existing records, future collection, analysis and recontact in separate rows. |
| `bci-diary-completeness` | Which scheduled windows have an envelope? | Reconcile windows, duplicates, late records and proxy labels without reading any answers. |
| `bci-poststudy-commitments` | Who covers each promised interval after the fictional handoff? | Compare the end and start dates and show gaps explicitly. |
| `bci-authorship-provenance` | Does a recorded confirmation refer to the quoted revision? | Trace edits and suggestions without inferring intention. |
| `bci-secondary-use-inventory` | Which proposed uses or recipients appear only in the new summary? | Link each proposed purpose and recipient to a source clause or an open question. |

## Worked example

The fictional calendar has four windows, A through D. Four envelopes arrive labelled A, B, B and D. D is marked as a proxy entry. A count of four files hides the missing C window. Three distinct windows have envelopes. The second B adds no coverage. The status of D depends on the supplied reporter rule. Report the unresolved classification to the human investigator and statistician without inferring an outcome.

## Background for facilitators

The links below informed the exercises. They provide context for human reviewers and do not set a universal retention rule or supply study authorization.

- [UNESCO Recommendation on the Ethics of Neurotechnology](https://www.unesco.org/en/legal-affairs/recommendation-ethics-neurotechnology), 2025, section IV.2. The data policy discussion informed the use of invented category labels and separate purpose checks.
- [U.S. Government Accountability Office technology assessment](https://www.gao.gov/products/gao-25-106952), December 2024. Questions about continuing support and data stewardship motivated the handoff and secondary-use exercises.
- [FDA and NIH workshop on BCI outcome assessments](https://www.fda.gov/news-events/fda-meetings-conferences-and-workshops/public-workshop-food-and-drug-administrationnational-institutes-health-joint-workshop-developing), September 2024. Its discussion of different reporting perspectives informed the separation of reporter labels.
- [U.S. Office for Human Research Protections guidance on withdrawal](https://www.hhs.gov/ohrp/regulations-and-policy/guidance/guidance-on-withdrawal-of-subject/index.html), 2010. The distinctions around existing records illustrate why the fictional reviewer keeps several questions open for the responsible human team.

Try `bernstein-org-kit rehearse bci-communication-access` and then append `--reveal` to compare your answer.

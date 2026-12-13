# Medical technology documentation review

These six exercises use fictional, nonpatient documents to rehearse evidence tracing and accessibility review. The `medtech-evidence-editor` identifies discrepancies. A human clinical reviewer and the named specialist decide what each discrepancy means.

Use static, synthetic fixtures only. Stop on real records, patient information, device access, instructions for use or requests for clinical judgment. The output is a draft discrepancy log. It does not establish safety, effectiveness, regulatory status, accessibility conformance or permission to publish.

## Review a case

```sh
bernstein-org-kit workflows show medtech-document-access
bernstein-org-kit workflows compile medtech-document-access
```

Give the reviewer a fictional document and the stated scope. Record document ID, version, disputed passage, affected audience, evidence gap and the next human check. Keep the expected result separate until the reviewer finishes. An authorized independent reviewer verifies the exact artifact digest. Changed copies require fresh review.

| Workflow | Evidence to compare | Review question |
|---|---|---|
| `medtech-claim-trace` | Mock claim and dated evidence summary | Do revision, setting and limitations match? |
| `medtech-human-factors-index` | Dossier index and appendix catalogue | Does the cited appendix cover the listed audience and environment? |
| `medtech-lay-copy-parity` | Source clause and simplified text | Did a qualifier disappear or a new claim appear? |
| `medtech-document-access` | Static web, document and alternative-format views | Can readers find each qualifying note through every supplied route? |
| `medtech-ai-disclosure-map` | Mock policy, version notes and audience FAQs | Is responsibility for review consistent across documents? |
| `medtech-revision-propagation` | Change notice, inventory and review references | Which current copies require a new review and which are intentionally historical? |

## Worked example

A fictional chart carries note Q2 in its visual legend. A text-only table omits the note and a zoomed snapshot crops it. Record two affected routes with their source locations. A missing screenshot for a third route leaves it untested. Keep the clinical meaning of Q2 unchanged. Request separate human checks of legibility and equivalence before the editorial team considers any revision.

## Background for facilitators

The following publications informed the exercise design. They do not substitute for applicable professional review.

- [FDA guidance on human factors documentation](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/content-human-factors-information-medical-device-marketing-submissions), May 2026. The dossier exercise focuses on finding missing references.
- [FDA, Health Canada and MHRA principles for transparency](https://www.fda.gov/medical-devices/super-intelligence-enabled-medical-devices/transparency-machine-learning-enabled-medical-devices-guiding-principles). The disclosure exercise compares audience, context and review responsibility.
- [FDA guidance on patient labeling](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-medical-device-patient-labeling), April 2001. The plain-language exercise checks whether a simplified description preserves the original scope.
- [W3C Web Content Accessibility Guidelines 2.2](https://www.w3.org/TR/WCAG22/) and the [W3C note on non-web documents and software](https://www.w3.org/TR/2025/NOTE-wcag2ict-22-20251211/). Their treatment of alternatives, text resizing and reflow informed the static format comparisons.

Try `bernstein-org-kit rehearse medtech-claim-trace` and then append `--reveal` to compare your answer.

# Observational astronomy with synthetic data

Use this set to rehearse scientific reproducibility checks on fictional stellar and galaxy observations. Every exercise is offline and simulation-only. Keep instrument control, flight operations, live catalogues and real observations outside the workspace. The outputs are workpapers for review by an astronomer. They provide no evidence of a real discovery.

## Choose a comparison

| Question | Workflow | Independent check |
|---|---|---|
| Are the two timestamps the same instant? | `stellar-time-reference` | Known epoch in addition to a round trip |
| Does the other catalogue contain more than one candidate? | `stellar-catalogue-associations` | Reverse row order and retain all plausible pairs |
| Does the apparent dip survive the quality mask? | `stellar-flux-mask-review` | Recalculate a paired comparison with the flagged point restored |
| Are the corners aligned as well as the center? | `galaxy-image-registration` | Independent reference anchors across the field |
| Is integrated flux preserved when changing axes? | `galaxy-spectrum-unit-parity` | Unequal widths and a masked bin |
| Can each count be reproduced from its sources? | `astronomy-result-lineage` | Remove a parent in a disposable copy and retest the claim |

## Try a study offline

With the plugin containing these workflows installed, inspect the graph without starting an adapter.

```sh
bernstein-org-kit workflows show stellar-flux-mask-review
bernstein-org-kit workflows compile stellar-flux-mask-review
```

Use a fictional reference flux of 100 and two measurements of 80 and 100 in the study window. The first carries a synthetic quality flag. Predeclare the arithmetic mean and compute the fractional dip as one minus the window mean divided by the reference. With both rows the dip is 10 percent. With the flagged row excluded it is zero. A report should show both estimates and the sample count for each. A single unqualified dip claim should stay on hold.

Keep the input hash, units, mask definition, row IDs and software versions with the draft. Have an independent reviewer reproduce the result and check the exact digest. A change in a flag definition or source version requires a new review.

## Design references

- [NASA FITS standard](https://fits.gsfc.nasa.gov/fits_standard.html) describes the file format and time-coordinate conventions.
- [ESA Gaia catalogue cross-matching](https://gea.esac.esa.int/archive/documentation/GDR2/Catalogue_consolidation/chap_cu9dr1x/sec_cu9dr1x_implementation/) illustrates why catalogue associations depend on epoch and motion. The drills use fictional thresholds.
- [TESS science data products, light curve table](https://archive.stsci.edu/files/live/sites/mast/files/home/missions-and-data/active-missions/tess/_documents/EXP-TESS-ARC-ICD-TM-0014-Rev-F.pdf#page=37) distinguishes aperture flux, corrected flux and quality flags.
- Astropy documents [pixel and world coordinates](https://docs.astropy.org/en/stable/wcs/index.html) and [spectral equivalencies](https://docs.astropy.org/en/stable/units/equivalencies.html). The simulated spectrum exercise assumes bin-averaged densities with known edges.
- The IVOA endorsed note [Data Origin in the VO](https://www.ivoa.net/Documents/DataOrigin/20260331/EN-data-origin-1.2-20260331.html) motivates source identification and traceability in the mock archive.

Try `bernstein-org-kit rehearse stellar-time-reference` and then append `--reveal` to compare your answer.

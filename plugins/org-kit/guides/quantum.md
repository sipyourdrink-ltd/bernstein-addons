# Quantum simulation reproducibility

These six studies compare numerical results from small classical simulations, synthetic logs or published tables. Use a fixed, local computation budget. No equipment, remote jobs, commercial services or data acquisition are involved. The plugin provides task graphs and review instructions. Supply the necessary offline numerical tools or mark the study blocked.

## Match the workflow to the discrepancy

| Symptom | Workflow | Decisive control |
|---|---|---|
| Excitation appears on different logical bits | `quantum-basis-order` | Asymmetric state with known marginals |
| A pure pair appears to give pure subsystems | `reduced-state-entropy` | Independent reduced spectrum from singular values |
| Finer steps appear more accurate | `product-formula-convergence` | Identical total time and dense reference |
| Energy stabilizes before another observable | `tensor-network-convergence` | Matched dimensions and independent starting states |
| A row sort changes a shadow estimate | `classical-shadow-reanalysis` | Stable pairing of bases and outcomes by shot ID |
| A deterministic trial beats the exact minimum | `variational-energy-baseline` | Matched sectors, state normalization and energy offsets |

## Inspect a case offline

```sh
bernstein-org-kit workflows show classical-shadow-reanalysis --json
bernstein-org-kit workflows compile classical-shadow-reanalysis
```

For one synthetic qubit, estimate Z from three equally weighted records under uniform random local Pauli measurements. The measured bases by shot ID are X, Z, Y. The corresponding bits are 0, 1, 0. With bit 1 mapped to a negative sign, the contributions are 0, −3 and 0. Divide their sum by three to obtain −1. Reordering whole records together preserves the answer. Sorting just the bits and matching by position could silently reverse it.

This tiny fixture checks arithmetic and record alignment. Its three samples do not support a precision claim. Record the sampling design, matched counts, batch assignment and uncertainty separately. The independent reviewer should recompute one batch from the original rows and retain the exact digest of the report under review.

## Design references

- IBM Quantum's [bit-ordering guide](https://quantum.cloud.ibm.com/docs/en/qiskit/bit-ordering) and [quantum information API](https://quantum.cloud.ibm.com/docs/en/api/qiskit/2.3/quantum_info) describe index conventions, partial traces, entropy and purity.
- [PennyLane's product formula reference](https://docs.pennylane.ai/en/stable/code/api/pennylane.TrotterProduct.html) distinguishes a formula error bound from an error measured for one observable.
- The [ITensorMPS convergence guide](https://docs.itensor.org/ITensorMPS/stable/faq/DMRG.html) and a [September 2026 preprint on truncation](https://arxiv.org/abs/2609.16520) motivate controlled comparisons under finite bond limits.
- [PennyLane's ClassicalShadow reference](https://docs.pennylane.ai/en/stable/code/api/pennylane.ClassicalShadow.html) documents pairing outcomes with measurement recipes.
- The [variational principle](https://quantum.cloud.ibm.com/learning/en/courses/quantum-diagonalization-algorithms/vqe) gives the baseline for exact, normalized trial expectations under the same Hamiltonian. Sampled estimates need a separate uncertainty analysis.

Try `bernstein-org-kit rehearse quantum-basis-order` and then append `--reveal` to compare your answer.

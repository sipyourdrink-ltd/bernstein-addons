# Formal mathematics and computational evidence

Use these six exercises to distinguish a well-typed declaration, a checked proof, a faithful mathematical claim and a bounded numerical observation. Start from public statements or invented cases. Replay only supplied synthetic fixtures with trusted tools already present in an isolated local environment. Keep any missing dependency as a blocker. These workflows define evidence requirements and review steps. The plugin does not bundle Lean, a solver or an interval library.

## Choose a check

| Question | Workflow | Evidence to preserve |
|---|---|---|
| Did the formalization change the original claim? | `theorem-statement-correspondence` | Source spans, expanded type and separate implications |
| Does a proved result rely on unfinished work? | `proof-assumption-closure` | Toolchain and import digests, transitive axiom report |
| Is there a small counterexample? | `finite-conjecture-witness` | Exact domain, enumeration order and independently checked witness |
| Does this certificate prove the intended claim? | `finite-proof-certificate-replay` | Negated formula, ordered clauses, certificate and checker result |
| Does a numerical enclosure establish a strict bound? | `rigorous-bound-review` | Finite interval, analytic remainder and signed margin |
| Can proof fragments be assembled without hidden dependencies? | `lemma-dependency-replay` | Import graph, required lemmas and clean replay log |

## Inspect a case offline

```sh
bernstein-org-kit workflows show rigorous-bound-review --json
bernstein-org-kit workflows compile rigorous-bound-review
```

Suppose a report claims a value is strictly below one. An enclosure of the finite part gives [0.96, 0.98] and the omitted tail lies in [0, 0.02]. In exact hundredths, the largest allowed sum is 98 + 2 = 100. The strict claim stays on hold. A tighter justified tail of [0, 0.01] would leave a margin of at least one hundredth.

A reviewer should reproduce that endpoint calculation and check why the tail estimate applies. Record the source expression, precision, enclosure and independent disposition. A revised bound needs a fresh review of the resulting digest.

## Design references

- [Ammanamanchi, Bhat and Biderman, June 2026 preprint](https://arxiv.org/abs/2606.29493) motivates checking whether the formal proposition preserves the intended mathematics.
- [Bai and colleagues, November 2026 preprint](https://arxiv.org/abs/2611.26272) motivates separating dependency extraction, individual formalizations and integration checks.
- The Lean references on [axioms](https://lean-lang.org/doc/reference/latest/Axioms) and [Lake](https://lean-lang.org/doc/reference/latest/Build-Tools-and-Distribution/Lake/) explain transitive assumptions and reproducible project configuration. Record the actual local versions with the run.
- The [Lean LRAT checker](https://lean-lang.org/doc/api/Std/Tactic/BVDecide/LRAT/Checker.html) documents the link between a successful check and the particular clause formula it checks.
- The [FLINT ball arithmetic tutorial](https://flintlib.org/doc/tutorials/numerics/constants.html) illustrates why finite-precision enclosures and mathematical truncation error require separate accounting.

Try `bernstein-org-kit rehearse theorem-statement-correspondence` and then append `--reveal` to compare your answer.

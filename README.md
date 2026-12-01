# Evidence Audit of LLM-Generated Safety Indicators — Reproduction Archive

This archive accompanies the paper *Evidence Audit of LLM-Generated Safety
Indicators Against Their Cited Regulations: String-Level Locatability and
Cross-Record Constraints*. It lets the audit be re-run and every number in the
paper be re-derived, while the confidential engineering data stay protected.

DOI: `[Zenodo DOI inserted on release]`  ·  Source: `https://github.com/whdxcjdl/llm-indicator-evidence-audit`

## What is here

```
data_public/
  released_458_scored.csv        # the 458 source-available records, de-identified
  sources_public/                # the 13 cited regulations (public full texts + manifest)
  reader_queue_labels.csv        # 102 certification-queue records: de-identified reader labels + adjudicated consensus
  reader_relational_labels.csv   # 87 relational-flag pairs: de-identified reader judgments
  regen_reference_library.json   # Doubao regenerated reference library (10 records)
  regen_reference_scored.csv     # its audit result (all tier E1, verbatim)
code/                            # audit and reproduction scripts
prompts/
  doubao_regen_prompt.md         # the exact prompt, inputs, and run log for the regeneration
SHA256SUMS.txt                   # checksums of every file, and of the restricted evidence file
```

## released_458_scored.csv

One row per source-available record, keyed by a random `rid`. Columns:

- `source_lib`, `source_doc`, `matched_article` — library tag and the **public**
  regulation and article the record is matched to.
- `evidence_tier_v2` — the evidence tier (E1–E6).
- `cov_best`, `lcs_ratio`, `jac_best`, `union_cov` — the four similarity scores
  used in the paper.
- **Integer sufficient statistics** (so every score above is recomputed exactly):
  `ngram_evidence`, `ngram_provision`, `ngram_intersection`,
  `ngram_intersection_union`, `n_evidence_norm`, `lcs_chars`, `verbatim`.
    - `cov_best  = ngram_intersection / ngram_evidence`
    - `jac_best  = ngram_intersection / (ngram_evidence + ngram_provision - ngram_intersection)`
    - `union_cov = ngram_intersection_union / ngram_evidence`
    - `lcs_ratio = lcs_chars / n_evidence_norm`
- `article_alignment`, `version_drift_flag`, `cluster_id` — constraint flags and the
  cross-library concept-cluster id.

The raw **evidence strings** are not in this archive. They are available to the
editor and reviewers through a private link, and to researchers on request under
a data-use agreement; the SHA-256 of that restricted file is listed in
`SHA256SUMS.txt` so any later copy can be verified.

## reader_queue_labels.csv and reader_relational_labels.csv

The human-reader audit is released as **labels only** — no evidence strings, no
indicator names, no link to a specific record or regulation, and the rows are
shuffled under fresh ids. This is enough to recompute every reader number in the
paper and nothing more.

- `reader_queue_labels.csv` — the 102 certification-queue records double-coded for
  semantic fidelity. `reader_A` and `reader_B` are the two independent three-level
  labels (`faithful` / `partial` / `reversal`); `adjudicated_final` is the
  two-reader consensus after adjudication (87 faithful, 14 partial, 1 reversal).
- `reader_relational_labels.csv` — the 87 relational-flag pairs, with the reader's
  judgment (`match` / `partial` / `no`).

`code/reader_stats.py` reads these two files and prints the round-1 agreement,
Cohen's kappa and Gwet's AC1 (three-level and binary reversal, with 10,000-sample
bootstrap intervals), the adjudicated consensus (99.0% faithful, one reversal),
and the relational precision with Wilson intervals (87/87, strict 73/87).

## Generation provenance

The three original indicator libraries were produced in a confidential project
through a consumer chat interface; no session export, model version, prompt, or
sampling parameters were recorded, so the original generation is untraceable and
the libraries are treated as unreviewed extractor output. To give a *reproducible*
generation example, `prompts/doubao_regen_prompt.md` records a fresh run on ten
public provisions with the Doubao desktop client (version 2.38.12_win_34704,
29 November 2026, web search and extended thinking off); the client does not
expose the underlying model name or sampling parameters. All ten outputs locate
verbatim in the cited public provision (tier E1).

## Reproducing the scores

`code/build_release_table.py` rebuilds `released_458_scored.csv` from the scoring
pipeline; `code/audit_regen_library.py` re-scores the regenerated library. The
other scripts reproduce the per-comment analyses (locatable-rate intervals,
field output states, leave-one-regulation-out, relational-flag split, coarse
semantic check, BM25 alignment).

## What is not released

Enterprise information — indicator names, formulas, scenarios, inspection
methods, system fields, and any identifiers — is not released in any form.

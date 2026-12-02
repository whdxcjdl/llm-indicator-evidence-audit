# Evidence Audit of LLM-Generated Safety Indicators — Reproduction Archive

This archive accompanies the paper *Evidence Audit of LLM-Generated Safety
Indicators Against Their Cited Regulations: String-Level Locatability and
Cross-Record Constraints*. It lets the audit be re-run and every number in the
paper be re-derived, while the confidential engineering data stay protected.

DOI: https://doi.org/10.5281/zenodo.24734839  ·  Source: `https://github.com/whdxcjdl/llm-indicator-evidence-audit`

## What is here

```
data_public/
  released_458_scored.csv        # the 458 source-available records, de-identified
  sources_public/                # the 13 cited regulations (public full texts + manifest)
  reader_queue_labels.csv        # 102 certification-queue records: de-identified reader labels + adjudicated consensus
  reader_relational_labels.csv   # 87 relational-flag pairs: de-identified reader judgments
  regen_reference_library.json   # Doubao regenerated reference library (10 records)
  regen_reference_scored.csv     # its audit result (all tier E1, verbatim)
  hard_negative_result.json      # aggregate counts of the hard-negative check (no evidence text)
  law_corpus_public.json         # clause corpus of the 45 regulations used by the hard-negative check
code/                            # audit and reproduction scripts
  hard_negatives.py              # constructed hard negatives and their acceptance counts
  compare_statutes_with_official.py  # clause-by-clause check against the official pages
statute_check/                   # official page snapshots, log and summary of the statute check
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

## Hard negatives and the statute check

`code/hard_negatives.py` builds the constructed negatives of Table 9 (negation or modal
flips, subject swaps, number changes, and wrong-file negatives) and reports how many
each acceptance rule lets through. The clause corpus is `data_public/law_corpus_public.json`
(3,384 clauses of 45 regulations: the national-law texts, the public clause list, and the
13 cited regulations, with duplicates removed). The evidence strings are restricted, so
the script is run on the local restricted file:

    python code/hard_negatives.py --evidence <restricted.csv>

The restricted file has an `orig_order` column, the record's position in the original
evidence table. The wrong-file draws depend on this order: with the rows shuffled and the
column absent, the wrong-file count falls to 0 of 126. The aggregate output is in
`data_public/hard_negative_result.json` (counts only).

Result on the 42 verbatim records (accepted / total):

| Negative type | Containment | Containment + token guard |
|---|---|---|
| Negation / modal flip (23) | 23 | 13 |
| Subject swap (18) | 18 | 18 |
| Number change (2) | 2 | 0 |
| Wrong file (126) | 2 | 2 |

These match Table 9 of the paper.

`code/compare_statutes_with_official.py` compares every clause of the Work Safety Law
and the Nuclear Safety Law with the official publication pages. The pages and the log
are in `statute_check/`: 119/119 and 94/94 clauses appear verbatim on the page after
NFKC and whitespace normalisation. The check tests only that the archive does not
differ from the page, not that the page is fully archived.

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

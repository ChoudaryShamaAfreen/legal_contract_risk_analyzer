# Independent annotation review

[Blinded JSONL sample](../reports/legal-review-sample.jsonl) contains 80 items. Its selection covers 25 held-out SFCRD clauses with five per severity, eight licensed templates, eight evidence spans from separate held-out real NDAs, ten original wording challenge cases, and all 29 cases from the new frozen challenge. The new challenge includes explicit supporting excerpts from linked sections. A distinct source agreement is used for each SFCRD/template/NDA excerpt. Sampling is stratified for coverage and is unsuitable for prevalence estimates. Each review is pending. The file contains public or fictional records only.

1. Give the reviewer the [screening rubric](METHODOLOGY.md), the supported category list in `backend/app/config.py`, and the sample without the project labels. Keep the file private until any source-specific review or privacy requirements are resolved.
2. Ask the reviewer to record the relevant party, jurisdiction, categories and severity. When an excerpt is insufficient, record which contract sections or facts are needed. Use the manifest or linked source to obtain missing context.
3. Record evidence using zero-based character offsets into `clause_text`. Use an exclusive end. Leave both offsets blank if the only relevant evidence is in a separate term. Cite that term in the notes.
4. Preserve independent assessments before adjudication. Have a second reviewer assess disagreements and Critical or High cases. Record the final decision with a rationale and distinguish excerpt-level judgments from document-level findings.
5. Compare agreed labels with the existing records by `record_id`. For real NDAs, the project label covers categories and evidence only. Retain resulting expert labels in a separate versioned dataset and keep the independent test partition excluded from model training.

Regenerate the same packet with `python -m scripts.prepare_legal_review`.

After the blind pass, compare the reviewer-selected spans to the project’s [new challenge anchors](../data/evaluation/independent-risk-v3.jsonl) and [observed screening findings](../reports/screening-reliability-v3.json). An anchor records its source section, and each character offset is relative to that section’s original text. Keep reviewer disagreements separate from automatic screening outcomes.

## Final reviewer form

Use the [80-item form](../reports/legal-review-form.jsonl) for a blind first pass. The original packet remains the provenance record. Give each qualified reviewer a separate copy of the form and this protocol. Use the root clause and linked text as the review unit, and record whether the available excerpt is insufficient.

- Enter a reviewer identifier, date, affected party, one or more supported categories, severity and applicable jurisdiction.
- For each supporting excerpt enter its source (`clause` or `linked`), exact text, and zero-based start and exclusive end relative to that source. Enter `[]` for an assessed item without evidence. Leave the field null when unassessed.
- Record a plain-language explanation and, where appropriate, an alternative clause. If more terms or facts are needed, describe them in `missing_context`.
- After both independent passes, share the [model prediction key](../reports/legal-review-model-predictions.jsonl) with the reviewers. Keep the original blind labels. Rate model evidence, explanation, wording and jurisdiction applicability as `correct`, `partial`, `incorrect` or `not_applicable` in the four evaluation fields. Record reasons and any corrections in the form.

Example evidence value where the first six characters of the root clause are “Either”:

```json
[{"source":"clause","start":0,"end":6,"text":"Either"}]
```

```bash
.venv/bin/python -m scripts.final_legal_review score reviewer-a.jsonl --review-b reviewer-b.jsonl
```

The script reports paired coverage, exact category agreement, multilabel Jaccard, severity agreement and Cohen’s kappa, and exact evidence-set agreement. It reports an undefined kappa when both reviewers assign one class throughout. It validates reviewed offsets against the original form. It skips unsigned entries. The key includes LegalBERT category predictions and provisional contextual severity, exact spans, explanations and wording for the second pass. No qualified reviews have been received.

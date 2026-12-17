# ContractGuard AI clause-analysis verification

The supplied fictional Freelance Software Development Agreement produced **12 primary clauses, six metadata entries, and 19 findings**. The updated application loaded LegalBERT v3 and screened the document as a freelancer with India selected. The overall screening result was Critical, with two Critical, six High and four Low clauses. The agreement and the four additional project-authored regression fixtures support development testing. Their labels are provisional screening references.

## Why the old pipeline behaved this way

| Previous segment | Text captured | Cause |
| --- | --- | --- |
| C001 | Title and fictional-use subtitle | The segmenter unconditionally started a segment at offset zero and left the subtitle in that opening block. |
| C002 | Effective date and party introduction | The heading regex treated a leading label followed by a colon as a clause heading. |
| C003–C014 | Original Clauses 1–12 | The numbered headings were recognized, with IDs offset by the two opening blocks. |
| C015 | Client representative and date blanks | The colon rule treated the signature label as a new heading. |
| C016 | Freelancer and date blanks | The same rule treated the second signature label as another heading. |

Extraction used to flatten DOCX into a single synthetic page and discard paragraph references. The current extractor retains the original numbered headings, adds parent section references for nested numbering, and returns text coordinates and source locations. The DOCX upload used paragraph ranges throughout. MongoDB stores extracted metadata on the contract record separately from clause and risk-finding records. This upload produced separate entries for the title, subtitle, effective date, party introduction, and both signature labels.

The payment matcher did not recognize the investor-financing trigger in the balance sentence. Payment was therefore Uncertain with no evidence-backed finding. The scope matcher missed “unlimited additional revisions” and did not compare that clause with the two-round limit. The personal-IP rule fired on one matching phrase. Its evidence and explanation were limited to that hit, leaving the assignment scope, background software, timing and payment dependency unaddressed. The earlier cross-clause checks recognized explicit links for some mechanisms, but did not resolve the cap exception and the related uncapped reimbursement duty together.

The old clause page used predefined rule strings and generic contextual fallbacks from the screening engine. Ollama was used in chat. The updated page shows deterministic interpretations from screened obligations, qualified text and linked findings immediately. On demand, Qwen assembles an explanation using only schema-constrained choices of verified statements and supporting context. The application controls the facts, severity, verbatim quotations, legal-source selection and proposed wording. When the model returns an unsupported response or is unavailable, those deterministic explanations remain visible. Valid output is cached by clause and analysis revision.

## Clause-by-clause comparison

| Clause and DOCX paragraphs | Previous screening | Updated screening and findings |
| --- | --- | --- |
| 1. Scope of work · 4–5 | Low | Low individually. Two revision rounds and delivery within 30 days are quoted in the related scope findings. |
| 2. Fees and payment · 6–7 | Uncertain | High. INR 40,000 total, INR 10,000 on signing, and INR 30,000 due only after investor funding. No final deadline applies, including after acceptance and use. |
| 3. Additional work · 8–9 | Low | High. Unlimited revisions conflict with Clause 1. Extra features can be requested at the same price and deadline. LegalBERT classified the clause as Other, while contextual screening identified the scope risks. |
| 4. Intellectual property · 10–11 | High. One personal-IP finding. | High. Six findings cover unrelated projects, pre-existing software, reusable libraries, excessive assignment scope, immediate transfer and transfer before full payment. |
| 5. Confidentiality · 12–13 | Low | Low. Mutual two-year duty with exceptions for public, independently developed and legally required disclosures. |
| 6. Limitation of liability · 14–15 | Low | High. The INR 40,000 general cap expressly excludes Clause 7. It does not establish an overall maximum. |
| 7. Indemnification · 16–17 | Critical. Open-ended financial exposure. | Critical. The freelancer must reimburse the specified losses, including losses caused solely by the client. The obligation has no stated monetary limit and is excluded from Clause 6. |
| 8. Termination · 19–20 | Medium. One-sided termination. | Critical. The client can keep completed work without paying outstanding fees. Early exit by the freelancer incurs INR 80,000 regardless of reason, twice the stated project fee. |
| 9. Restrictions on other work · 21–22 | Low | High. The restriction covers 24 months after the agreement ends and extends to noncompeting businesses in India. Enforceability requires legal review. |
| 10. Changes to terms · 23–24 | Uncertain | High. The client can change payment terms and project obligations by email without freelancer consent. |
| 11. Dispute resolution · 25–26 | Uncertain | Low. Extraction recognized 30 days of negotiation and a mutually appointed arbitrator. Screening now recognizes the “arbitrator” wording. |
| 12. Acceptance · 27–28 | Low | Low. The client has seven business days to give written acceptance or list defects. |

The baseline JSON is a reproduction from the original screening code with its deterministic category fallback. The live app results used LegalBERT v3. The classifier’s categories and the contextual rule severities are both recorded in the updated JSON.

## Evidence and actual explanations

Each primary and supporting highlight was checked against the uploaded text using its start and end offsets. Examples from the final run include “two rounds of revisions,” “immediately upon creation,” “regardless of whether payment has been received,” “Except for obligations under Clause 7,” and “including losses caused solely by the Client.” Detailed findings include the separate evidence spans, source paragraph numbers, related clauses, financial amounts, suggested wording, provenance, and review notes. [Deterministic analysis](../outputs/contractguard/context-review/analysis-deterministic.json) · [Generated clause findings and exports](../outputs/contractguard/context-review/agreement-report.json)

The following are excerpts from the explanations shown by the live application.

> The ordering party can request revisions without a stated numerical limit. Clause 1 specifies a limited number of revisions.

> The payer can obtain ownership while the provider remains unpaid. The balance of INR 30,000 may remain outstanding while financing is unresolved. The assignment can take effect before the provider collects the full fee. Clause 2 makes payment of INR 30,000 dependent on external funding.

> The general liability limit of INR 40,000 has an exception. Clause 7 imposes reimbursement obligations. The linked reimbursement has no monetary limit.

The IP replacement wording from the app transfers only the commissioned deliverables identified in scope after receipt of full payment, reserves pre-existing technology, reusable libraries and independent projects, and licenses embedded background material only as needed to use those deliverables. The linked chatbot returned original excerpts from Clauses 1 and 3, 2 and 4, and 6 and 7. It abstained when asked for a passport number. [Chat responses and citations](../outputs/contractguard/context-review/live-chat.json)

## Verification

- The Python suite passed 36 tests against a temporary copy of the existing MongoDB setup. It covered upload, extraction, role changes, persistence, exports and new agreement regressions. TypeScript checks and the Vite production build passed.
- Playwright passed 33 checks in Chromium with LegalBERT v3 and Qwen2.5 1.5B. These included the previous browser suite, the supplied DOCX, linked clause navigation, Unicode-safe highlighting, chat, the model provenance label and PDF, CSV and JSON downloads. [Browser results](context-review-browser.json)
- Qwen returned accepted, structured explanations for all six IP findings in a live API run. The initial request took about 4.8 seconds and the cached repeat took about 3 milliseconds in that run. The outage probe used an unreachable local Ollama port and returned the evidence-backed fallback. Validation tests rejected unsupported model text. The machine reported 16 GB of RAM and about 68 GiB free at the start. The existing local models were used. [Ollama run](../outputs/contractguard/context-review/live-ollama.json) · [Fallback run](../outputs/contractguard/context-review/ollama-outage.json)
- Four additional agreements exercise paraphrased service terms, firm payment deadlines, reserved ownership, negotiated changes, student termination and outside-work restrictions, and a missing schedule. The balanced freelancer fixture screened Low; the missing-schedule student fixture remained Uncertain. [Regression agreements](../sample_contracts/context_regression)
- The live verification ran against a disposable copy of the existing MongoDB verification data after the primary database process reached its file-descriptor limit. Existing datasets, trained checkpoints, and published evaluation reports were preserved.

## Frozen cohorts

| Existing cohort | Recheck | Earlier character evidence F1 | Updated character evidence F1 |
| --- | --- | ---: | ---: |
| Independent risk v3, 29 cases | Detected 7/7 Critical and 9/9 High reference cases. No serious false positives. | 0.762 | 0.744 |
| Earlier development regressions, 2 cases | Detected the Critical case and retained the Uncertain case. | 0.705 | 0.705 |
| Earlier mechanisms challenge, 16 cases | Detected 3/3 Critical and 4/4 High cases. No serious false positives. | 0.857 | 0.857 |
| Frozen SFCRD, 510 rows | Hybrid character span recall remained approximately 0.103. | 0.179 | 0.184 |

The 29-case cohort lost some exact and character-span agreement even though serious-risk detection held. The public CUAD and ContractNLI evidence evaluations were rerun separately. Published classifier and RAG results remain available as prior runs. [Frozen screening recheck](context-review-frozen-screening.json) · [Public evidence recheck](context-review-public-evidence.json) · [Prior published results](EXPERIMENTS.md)

## Limitations

Extraction uses document structure and textual cues. Unusual headings, tables, numbering schemes, scanned pages and multipage layouts with irregular headers can still require manual review. DOCX locations refer to source paragraphs. The screening rules recognize combinations of words, obligations and related clauses, and can miss paraphrases or conditions spread across documents. The frozen SFCRD results show low evidence recall on the broader cohort. Ollama assembles checked statements and uses curated references where applicable. The system does not decide enforceability or establish legal accuracy.

[Agreement dashboard](../outputs/contractguard/context-review/10-agreement-dashboard.png) · [IP evidence](../outputs/contractguard/context-review/11-ip-evidence-deterministic.png) · [IP and payment link](../outputs/contractguard/context-review/12-ip-payment-link.png) · [Liability cap exception](../outputs/contractguard/context-review/14-liability-cap-exception.png) · [Ollama explanation](../outputs/contractguard/context-review/15-ip-ollama.png) · [Linked chatbot](../outputs/contractguard/context-review/16-linked-cap-chat.png)

[Previous analysis JSON](../outputs/contractguard/context-review/analysis-before.json) · [Updated PDF](../outputs/contractguard/context-review/agreement-report.pdf) · [Updated CSV](../outputs/contractguard/context-review/agreement-report.csv) · [Updated JSON](../outputs/contractguard/context-review/agreement-report.json)

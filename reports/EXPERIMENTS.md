# ContractGuard AI evaluation

Results below are from runs on 9 December 2026. Individual JSON files include per-category or per-severity precision, recall, F1, support and confusion matrices. The local CPU runs used the same balanced 1,100 training clauses per task, two epochs, two unfrozen final encoder layers, a 112-token window with 24-token overlap, and validation-selected checkpoints. The three new risk models used linked text when available. Historical checkpoints were rescored on the current held-out splits.

## Clause category classification

The common 1,006-row test set contains 510 held-out synthetic clauses, 256 LEDGAR provisions and 240 evidence spans from the separate real NDA test set. The real NDA test measures two mapped labels. Accuracy is exact multi-label set accuracy. Per-cohort macro F1 is calculated over the labels represented by that source, so cohort values have different scopes.

| Model | All macro F1 | Accuracy | Macro precision | Macro recall | Fictional F1 | LEDGAR F1 | Real NDA F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Previous LegalBERT rerun](metrics-legalbert-clause-previous-on-v2.json) | 0.373 | 0.551 | 0.412 | 0.390 | 0.245 | 0.959 | 0.595 |
| [LegalBERT v2](metrics-legalbert-clause-v2.json) | 0.388 | 0.270 | 0.448 | 0.500 | 0.406 | 0.719 | 0.701 |
| [BERT v2](metrics-bert-clause-v2.json) | 0.450 | 0.241 | 0.476 | 0.646 | 0.529 | 0.665 | 0.743 |
| [TF-IDF v2](metrics-baseline-clause-v2.json) | 0.857 | 0.768 | 0.884 | 0.867 | 0.919 | 0.847 | 0.735 |

The previous published LegalBERT score was 0.480 on 282 clauses and a different test mixture. On the common test cohort, LegalBERT v2 improved synthetic and real NDA macro F1 and lost LEDGAR macro F1 and exact-set accuracy. TF-IDF gave the best overall macro F1 in these trials. The new checkpoints remain opt-in.

## Severity screening on 510 provisional SFCRD test clauses

The shared test set includes 22 Critical and 181 High labels. The High/Critical false-negative rate counts a gold High or Critical prediction below High. Critical recall separately requires predicting Critical.

| Model | Macro F1 | Accuracy | Macro precision | Macro recall | Critical recalled | High/Critical false-negative rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Previous LegalBERT pilot rerun](metrics-legalbert-risk-previous-on-v2.json) | 0.085 | 0.271 | 0.054 | 0.200 | 0/22 | 100.0% |
| [LegalBERT v2](metrics-legalbert-risk-v2.json) | 0.882 | 0.886 | 0.871 | 0.897 | 19/22 | 10.3% |
| [BERT v2](metrics-bert-risk-v2.json) | 0.966 | 0.971 | 0.964 | 0.971 | 21/22 | 3.0% |
| [TF-IDF v2](metrics-baseline-risk-v2.json) | 0.990 | 0.992 | 0.994 | 0.986 | 21/22 | 0.5% |
| [Contextual fallback](metrics-contextual-screening-v2.json) | 0.257 | 0.294 | 0.505 | 0.305 | 7/22 | 92.6% |

The earlier 26-clause synthetic set gave contextual F1 of 0.647 and character-overlap evidence F1 of 0.676. On the expanded 510-clause cohort the contextual engine measured 0.013 evidence F1 against provisional authored spans. Evidence-span scoring applies to the contextual engine. Classifier checkpoints predict labels. No expert-reviewed real severity or evidence-span test is available for these screening results. [Historical contextual results](metrics-contextual-screening.json)

## Test on 34 independently worded fictional clauses

This set uses separately authored cases with six Critical and ten High examples, provisional labels and no documented lawyer review.

| Model | Macro F1 | Critical recalled | High/Critical false-negative rate |
| --- | ---: | ---: | ---: |
| Previous LegalBERT pilot | 0.060 | 0/6 | 100.0% |
| LegalBERT v2 | 0.281 | 0/6 | 62.5% |
| BERT v2 | 0.389 | 0/6 | 43.8% |
| TF-IDF v2 | 0.388 | 0/6 | 31.3% |
| Contextual fallback | 0.104 | 0/6 | 100.0% |

The supervised risk model remains disabled. The contextual screening engine continues to surface exact evidence when its rules match. The gap between the two fictional cohorts shows that shared drafting patterns materially limit how the higher scores can be interpreted. Independent review is pending. [Full challenge metrics](independent-wording-evaluation.json) · [Review sample](legal-review-sample.jsonl)

## Knowledge and retrieval

The [retrieval results](retrieval-evaluation.json) compare 12 original and 66 expanded chunks on the same 22 questions. Expected-source Hit@3 increased from 4/22 to 22/22. The assistant found the intended contract heading on all ten fictional queries and the intended knowledge source on nine. All 36 citations passed the structural checks. Check `source_coverage` alongside ranking so that gains from adding missing sources are visible. The response evaluation checks that contract text matches offsets, knowledge text and metadata match the source, citations stay in scope, and answer markers resolve. It checks structural faithfulness. Independent semantic and legal review remains pending. ContractNLI lexical evidence Hit@5 is 0.681 on 1,188 queries from all 123 official test NDAs.

[Live HTTP verification](application-verification.json) records fictional workflow checks. [Colab notebook](../notebooks/contractguard_training.ipynb) provides smoke, local-reproduction and full GPU profiles. The local runs completed. The full Colab run was not executed in this environment.

## Reliability update on 10 December 2026

### Leakage and calibration audit

There were zero exact normalized train–test clause collisions and zero repeated contract identifiers in the two sampled comparisons. Synthetic scenario family IDs stayed in one split. All 484 expansion test clauses reused a generator mechanism represented in training. Each of their closest training clauses had the same label in both tasks. Character n-gram cosine similarity reached 0.80 for 382 clause-training neighbors and 440 severity-training neighbors. Generic LEDGAR lineage is recorded as the same source family across benchmark splits, and the local data lacks originating contract IDs for an underlying document-level duplicate audit. Of the 256 held-out LEDGAR records, 17 had a training neighbor at 0.80 or higher. On the real NDA category sample, four of 240 had a neighbor at that cutoff. [Row-level audit](dataset-quality-audit.json)

Context availability also exposed a severity shortcut. All 238 training, 88 validation, and 81 test rows that received an appended context passage were labeled Uncertain. The wording of the supplementary passages was contract text, but the presence of a supplemental passage itself signaled the label. The expanded severity cohort has 22 Critical and 181 High cases. This source imbalance and mechanism reuse explain why lexical models could do well on the frozen synthetic split while missing independently written Critical cases. The available evidence does not identify the contribution of each factor.

We preserved the original benchmark cohort and published a corrected comparison that excludes the 484 synthetic clauses with matching mechanisms or a 0.80 cosine neighbor. The 26-clause remainder is a sensitivity analysis with limited coverage. The new 29-clause challenge was written and checksum-frozen before the contextual implementation and stayed out of training and rule development. It is project-authored, and the project author also implemented the changes. [Corrected comparison](wording-shift-evaluation.json) · [Frozen challenge](../data/evaluation/independent-risk-v3.jsonl)

### Clause model training

Base LegalBERT and BERT loaded their compatible cached tokenizers and pretrained encoder weights. The loaders reported new classification-head weights only. Clause runs use independent sigmoid labels and masked binary cross entropy for partial publisher mappings. Severity runs use class-weighted multiclass cross entropy. The v2 LegalBERT clause train sample had 1,100 rows, and its two-epoch trial updated two encoder layers. The original 112-token window created additional windows for 147 train and 148 test inputs. No risk input from the frozen split exceeded its window before context was appended. The model keeps overlapping windows and aggregates probabilities at clause level. Evidence coordinates remain in extracted source text.

The v3 trials used 1,400 sampled rows, including mapped CUAD and UNFAIR-ToS training examples, three epochs, a 144-token window with 36-token overlap, batch size 16, and less aggressive positive class weighting. CUAD Liquidated Damages was excluded from auxiliary category training because its assignment to liability is too broad for this use. CUAD training uses positive-only masking because the evidence labels do not exhaustively annotate other categories. UNFAIR-ToS uses its category mapping and native training split. LegalBERT’s four-layer setting selected a lower learning rate and higher weight cap than its two-layer alternative. Validation macro F1 was 0.573 and 0.455 respectively. BERT’s v3 result illustrates that the expanded training regime did not improve all models on the overall test. These trials change multiple factors and do not establish separate causal effects. No CUDA or MPS device was available to PyTorch. The executable Colab workflow is prepared, and the full GPU run is unverified.

| Clause category test | TF-IDF v2 | TF-IDF v3 | BERT v2 | BERT v3 | LegalBERT v2 | LegalBERT v3 | Contextual |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen mixed cohort, 1,006 | 0.857 | 0.861 | 0.450 | 0.414 | 0.388 | 0.618 | |
| Real NDA category sample, 240 | 0.735 | 0.720 | 0.743 | 0.814 | 0.701 | 0.846 | |
| Synthetic subset with distinct wording, 26 | 0.100 | 0.142 | 0.094 | 0.182 | 0.082 | 0.233 | |
| New frozen fictional wording, 29 | 0.092 | 0.175 | 0.048 | 0.152 | 0.067 | 0.184 | 0.604 |

The severity score fell from 0.990 to 0.386 for TF-IDF v2, from 0.966 to 0.186 for BERT v2, and from 0.882 to 0.289 for LegalBERT v2 when evaluated on the 26-clause wording subset. The mixed research results and the small independent wording cohort inform which components the demonstration uses. Contextual screening and linked evidence are the default, with local retrieval for assistant questions. The recommendation at the time used empty checkpoint paths. The final demonstration below enables the validated clause checkpoint. [TF-IDF v3](metrics-baseline-clause-v3.json) · [BERT v3](metrics-bert-clause-v3.json) · [LegalBERT v3](metrics-legalbert-clause-v3.json)

### Critical and High risk

The original six Critical challenge misses came from financial duties the previous patterns did not connect to their scope.

| Original case | Miss in the previous rules |
| --- | --- |
| W01 | Vendor takings and remediation were assigned without a ceiling, without the phrase used by the original liability pattern. |
| W02 | A trainee assumed financing and replacement costs through a personal guarantee. The old training charge pattern expected an explicit charge. |
| W03 | The scholarship recovery combined award clawback and open-ended sponsor losses outside the earlier scholarship vocabulary. |
| W04 | The interpreter funded the customer’s defence and judgment. The clause used payment obligations without the usual indemnity term. |
| W05 | “Final payer” allocated broad recovery and business interruption. The earlier rule did not connect the loss bundle and the absent cap. |
| W06 | The agency’s settlement discretion and ability to debit the developer personally established exposure beyond the fee. The earlier rule did not cover that relationship. |

The contextual update found all six on the original diagnostic challenge. The separate new challenge produced the following results.

| New frozen fictional challenge, 29 clauses | Macro F1 | Critical | High | Serious FN | Serious FP | Uncertain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Previous contextual engine | 0.105 | 0/7 | 0/9 | 16 | 0 | 9/29 |
| Updated contextual engine | **0.617** | **6/7** | **9/9** | **1** | **0** | 8/29 |
| TF-IDF risk v2 | 0.531 | 0/7 | 9/9 | 2 | 2 | 4/29 |
| BERT risk v2 | 0.421 | 0/7 | 6/9 | 5 | 2 | 6/29 |
| LegalBERT risk v2 | 0.439 | 0/7 | 4/9 | 9 | 1 | 5/29 |

Serious false negatives are High or Critical labels predicted below High. Serious false positives are High or Critical predictions on other gold labels. The miss was a scholarship clawback linked to a foundation’s external financing. It surfaced as Uncertain. Another Uncertain liability conflict was lowered to Low because the damage wording did not hit the exposure pattern. The remaining errors involved missing review timeframes, ambiguous revision scope, a fair repayment waiver and a payment provision. [All predictions and per-category scores](screening-reliability-v3.json)

### Evidence coordinates and boundaries

Manually checked spans matched offsets across TXT with CRLF and a non-BMP character, DOCX with nonbreaking spaces, and a two-page PDF. The previous frozen-set character F1 of 0.0133 reproduced when the older engine ran against the same clauses. The evidence evaluation now resolves clauses by location, checks original substrings, handles Unicode token overlap, and supports multiple disjoint and cross-clause anchors. Of 372 annotated evidence cases on the expanded benchmark, 367 used the entire clause as gold. Sparse legacy detections and that granularity mismatch explain the low overlap. The new implementation highlights the specific language and avoids inflating recall by returning the full clause.

| Cohort and metric | Previous contextual | Updated contextual |
| --- | ---: | ---: |
| Frozen SFCRD character F1 | 0.013 | **0.110** |
| Frozen SFCRD token F1 | 0.011 | **0.110** |
| New manual anchors token precision | 0.000 | **0.616** |
| New manual anchors token recall | 0.000 | **0.468** |
| New manual anchors token F1 | 0.000 | **0.532** |
| New manual anchors exact-span F1 | 0.000 | **0.000** |

On 50 held-out CUAD questions, lexical extraction reached token F1 0.033 and an extractive reranker using training-only CUAD examples reached 0.034. On 1,188 official ContractNLI evidence-bearing hypotheses, lexical top-one selection reached token F1 0.290. These are publisher evidence probes and do not evaluate the legal merits of a risk finding. The CUAD reranker remains experimental. Current exact-span boundaries and generalization need improvement. [Public evidence results](public-evidence-v3.json)

### RAG and browser

The 70-vector index maintains 22/22 expected-source Hit@3 on the frozen knowledge questions. In 12 new fictional questions, Ollama with Qwen2.5 1.5B produced a valid ranking for six. The assistant found the expected contract sections on 8/9 answerable questions in the configured Ollama run and 7/9 in the fallback run. Both runs found the target knowledge source in 5/5 cases, abstained on 3/3 questions, and passed all 12 structural citation and jurisdiction checks. No model-generated quote appeared in this run. App-authored text still supplies the explanation. The new tests cover an explicit cap link and negotiation priorities. They do not establish general semantic faithfulness or legal accuracy. [New RAG results](rag-v3.json)

The actual React app passed 24 Playwright checks in Chrome on an isolated MongoDB server. The runs captured eight screenshots. The browser chat session used the fallback, and the separate live local Ollama suite verified provider calls. The full automated suite passed 31 tests. [Browser results](browser-verification.json) · [Application verification](application-verification.json)

## Final demonstration evaluation

### Active model and calibration

The app loads the cached `models/legalbert-clause-v3` checkpoint and fast tokenizer locally. Startup validates the 20 mappings in both directions and checks the multilabel head type. Upload analysis calls the model over overlapping 144-token windows. It stores model categories separately from the contextual findings and identifies the checkpoint on the dashboard and each clause. Empty or unavailable clause checkpoint paths select the deterministic classifier. The runtime suppresses category confidence because the mixed-cohort expected calibration error was 0.152 and representative live-upload calibration is pending. Contextual screening drives severity and the demo leaves the supervised severity path empty. [Category metrics](metrics-legalbert-clause-v3.json) · [Live upload verification](final-application-ollama.json)

| Model or index | Version and provenance |
| --- | --- |
| LegalBERT clause classifier | `models/legalbert-clause-v3`, weights SHA-256 `9aeedd052ad37ea104f6399e56d3a84f81d454e8990c2ae0268804a39b790114` |
| LegalBERT tokenizer | `models/legalbert-clause-v3/tokenizer.json`, SHA-256 `72fe810a8db7035dc0b4cd78ab905405991ab4d010a3b5f8e4fdd4cfaba2427b` |
| Embedding checkpoint | `models/embeddings`, all-MiniLM-L6-v2, weights SHA-256 `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db` |
| FAISS legal source index | 70 matched vectors, generation `14031b59e5ee14aab236b571cd94e20784af8eddaa1cb34c209df311d74d8aa2` |
| Ollama | Runtime `0.12.6`, Qwen2.5 1.5B Instruct `qwen2.5:1.5b` Q4_K_M, model digest `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b` |

### Contextual severity and evidence

In C04, the student's repayment and the foundation's debt to external funders form one conditional exposure. The former engine did not connect the trigger, beneficiary and amount. The updated rule checks award, recipient, financing dependency and repayment together. A cap or qualifying provision can trigger Uncertain. The engine also extends extraction from selected anchors into a bounded proposition and keeps related obligations, exceptions and caps as separate excerpts where applicable. Each excerpt retains its original extracted-text coordinates and page reference. TXT with form feeds, PDF, DOCX, CRLF and non-breaking spaces are covered by the existing offset suite.

| Severity cohort | Cases | Critical | High | Serious FN | Serious FP | Uncertain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original published fictional challenge | 29 | 6/7 | 9/9 | 1 | 0 | 8/29 |
| Current engine on the original set | 29 | 7/7 | 9/9 | 0 | 0 | 8/29 |
| New fictional mechanisms | 16 | 3/3 | 4/4 | 0 | 0 | 4/16 |

All four gold Uncertain cases were flagged on the 16-case set. All five gold Uncertain cases were flagged on the 29-case recheck. The 29-case file and its published outputs are retained. C04 is a development regression, so the 29-case recheck is a diagnostic. The 16-case set was checksum-frozen before the engine was run, with provisionally labeled related and unrelated mechanisms. [Historical results](screening-reliability-v3.json) · [New severity and evidence case details](final-screening-evaluation.json)

| Evidence test | Character P / R / F1 | Token P / R / F1 | Exact-span P / R / F1 | All gold spans matched at IoU ≥ 0.50 |
| --- | --- | --- | --- | --- |
| Frozen SFCRD, 510 clauses, current recheck | 0.888 / 0.099 / 0.179 | 0.884 / 0.097 / 0.175 | 0.022 / 0.005 / 0.009 | — |
| Original 29 cases, current recheck | 0.691 / 0.850 / 0.762 | 0.701 / 0.843 / 0.765 | 0.312 / 0.345 / 0.328 | 4/5 multi-span cases |
| New mechanisms, 16 cases | 0.880 / 0.835 / 0.857 | 0.889 / 0.819 / 0.853 | 0.250 / 0.250 / 0.250 | 4/8 multi-span cases |

Scores are micro-averaged over the union of offsets per case. Token hits use intersecting Unicode token offsets. Exact spans require both boundaries to match. Multi-span detection requires a distinct prediction for each gold span at the stated overlap. No multi-span case had a fully exact predicted set. The frozen SFCRD gold uses complete clauses in 367 of 510 cases, and 0.099 character recall remains a weakness under that gold definition. The fictional mechanism set uses individually selected phrases. Per-category scores and failure examples are in the machine-readable report.

The new F02 finding identified the repayment and linked lack of a cap, but omitted part of the linked financing trigger from its highlighted excerpt. F11 merged two cues into one phrase. F12 included a heading in one linked highlight. The known cohort still missed the evidence for three Medium cases involving missing timeframes or undefined revision scope, and two Low cases remained Uncertain. Multiple linked spans and boundary selection remain priorities.

The public evidence recheck used publisher annotations for 50 held-out CUAD questions and 1,188 evidence-bearing ContractNLI hypotheses across 123 documents. CUAD example-assisted token F1 was 0.034, and the ContractNLI lexical token F1 was 0.290. These diagnostics measure localization on public text. [Public evidence recheck](final-public-evidence-recheck.json)

### Training and review

Formatting alone reached 0.823 severity macro F1 on the frozen 510-clause fictional test. Related context was appended for 311 of 325 sampled Uncertain training clauses and zero of 1,075 other severity clauses. The final Colab profile removes that optional appended input from future severity comparisons. It preserves the curated train, validation and test data. CUDA and MPS were unavailable in local PyTorch. Full GPU training and independent legal evaluation remain pending. [Feature audit](final-training-feature-audit.json) · [Colab workflow](../docs/COLAB_TRAINING.md) · [Independent review form](../docs/ANNOTATION_REVIEW.md)

### Assistant generation and application verification

The final HTTP evaluation called Ollama on 14 of 15 questions and accepted all 14 responses after schema and source checks. It returned 11 substantive answers, including two negotiation drafts, and correctly abstained four times across provider and application controls. The expected fact and abstention checks passed on 12/15. All 15 returned the expected support or abstention and passed structural citation checks. The reading against the fictional contracts identified two materially unsupported answers and four incomplete or overly specific answers among the 11 generated responses. [RAG evaluation](final-rag-evaluation.md)

Both runtime modes completed nine fictional uploads across the required contract and risk scenarios. The active mode evaluated 59 clauses using the loaded LegalBERT model. Upload, chat history, PDF/JSON/CSV export, comparison and deletion passed in both modes. The production frontend build, 31 automated tests and 26 Playwright checks passed. Playwright exercised the original 24 workflows plus active-model labeling and actual negotiation generation. [Application verification](application-verification.json) · [Playwright output](final-browser-verification.json)

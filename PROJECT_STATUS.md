# ContractGuard AI project status

Verified locally on 11 December 2026. The demonstration uses the existing React, FastAPI, MongoDB and GridFS application. The model-enabled app and the fallback app were verified on a disposable MongoDB instance. The primary research database was checked separately.

## Dataset and storage

| Research partition | Agreements or excerpts | Clauses |
| --- | ---: | ---: |
| SFCRD public NDAs | 478 | 5,445 |
| SFCRD licensed templates | 8 | 261 |
| SFCRD fictional agreements | 474 | 3,088 |
| **SFCRD total** | **960** | **8,794** |
| Official real NDA holdout | 123 | 1,374 |
| Original separate fictional challenge | 29 | 29 |
| **Primary MongoDB research total** | **1,112** | **10,197** |

MongoDB also stores 70 legal knowledge records with 70 registered FAISS vectors, 31 dataset sources, six public dataset entries and 29 model or research metric records. The primary instance contained three uploads and three analyses when checked. The [MongoDB verification report](reports/final-mongodb-verification.json) records every collection count. The 16 new fictional cases and two development regressions live outside the training corpus and the primary research collections. [Coverage workbook](outputs/contractguard/dataset-coverage.xlsx) · [Dataset card](docs/DATASET_CARD.md)

## Runtime and screening

| Measure | Prior published result | This pass |
| --- | --- | --- |
| Clause classifier | Default launch selected deterministic rules | Uploaded clauses assessed with `models/legalbert-clause-v3` in model mode |
| LegalBERT category macro F1 | 0.618 mixed and 0.846 real NDA subset | Validated checkpoint loaded locally |
| Original 29-case Critical and High recall | 6/7 Critical, 9/9 High | 7/7 Critical, 9/9 High on a development-informed recheck |
| Separate 16-case Critical and High recall | — | 3/3 Critical, 4/4 High, zero serious errors, 4/16 Uncertain |
| Frozen SFCRD character evidence F1 | 0.110 | 0.179, with character recall of 0.099 |
| Original 29-case token and exact-span F1 | 0.532 and 0.000 | 0.765 and 0.328 on the recheck |
| Separate 16-case character, token and exact F1 | — | 0.857, 0.853 and 0.250 |

The runtime validates the tokenizer and both category mappings. The app displays category provenance by clause and labels deterministic fallback. Contextual screening determines severity. Confidence calibration on representative uploads and independent severity evaluation remain pending. [Runtime and experiment details](reports/EXPERIMENTS.md) · [Case-level evidence and failure report](reports/final-screening-evaluation.json)

## Demonstration and evaluation

The [demo guide](FINAL_DEMO_GUIDE.md) contains the tested commands, model paths and sample agreements. The [application verification report](reports/application-verification.json) records the frontend build, automated tests, browser checks and workflow coverage. The [RAG evaluation](reports/final-rag-evaluation.md) records actual generation, source and answer checks and the outage fallback. The fixed FAISS test retrieved the expected source at rank one and within three on 22/22 questions. [FAISS recheck](reports/final-faiss-evaluation.json)

## Remaining participation

- Run the full Colab GPU profile and download its reports and checkpoint archive. The existing CPU-trained v3 classifier is available for the demo. [Colab instructions](docs/COLAB_TRAINING.md)
- Give the 80 blank reviews to qualified reviewers and keep their first pass blinded. The separate prediction key supports the second pass. [Reviewer protocol](docs/ANNOTATION_REVIEW.md)
- Obtain permission and suitable redactions for any independently sourced executed student or freelancer agreements. No newly inspected source met the reuse and scope criteria for addition.

The fictional evidence and severity metrics do not establish legal accuracy. The final screening engine still misses some deadline and scope language, and exact linked evidence boundaries remain inconsistent. Ollama drafts can omit conditions or infer a stronger obligation than the quoted text supports.

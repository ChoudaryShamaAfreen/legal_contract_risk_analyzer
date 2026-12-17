# ContractGuard AI final demonstration

ContractGuard helps students and freelancers identify consequential contract clauses, trace the wording behind a finding and prepare questions or revisions for negotiation.

## Architecture and modules

| Module | What to demonstrate |
| --- | --- |
| AI Contract Clause Analysis Engine | FastAPI extracts PDF, DOCX or TXT text with clause and page coordinates. The local LegalBERT checkpoint classifies the extracted clauses using 20 category labels. The clause view identifies the classifier and lists its categories. |
| Legal Risk Assessment and Explainability Dashboard | Contextual screening checks who bears an obligation, what triggers it, caps, exceptions and linked provisions. Open findings to inspect exact text and review Uncertain cases. The demo leaves supervised severity disabled. |
| AI Legal Guidance and Negotiation Assistant | Sentence Transformers and FAISS retrieve passages. Ollama generates a plain-language answer or discussion draft using the retrieved contract passages. The app shows exact source excerpts, retrieved legal guidance when relevant, and the answer mode. |

React serves the workspace UI. FastAPI manages analysis, chat, comparison and reports. GridFS stores uploaded file bytes and MongoDB stores extraction, analyses, clause records, findings, chat, report metadata and research records. The legal knowledge collection binds 70 stored chunks to the local FAISS index.

## Launch

Start the existing MongoDB Community service. From the project root, verify the MongoDB research collections and FAISS binding. If the check reports missing legal knowledge or an out-of-date binding, refresh the existing data and index using the commands in the README.

```bash
cd ~/Documents/ContractGuard-AI
.venv/bin/python -m scripts.verify_mongodb_data --model models/embeddings
```

In a separate terminal, start the cached local Ollama server.

```bash
cd ~/Documents/ContractGuard-AI
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS="$PWD/runtime/ollama/models" OLLAMA_NO_CLOUD=1 \
  runtime/ollama/ollama serve
```

Then start the compiled React frontend and FastAPI on the same origin.

```bash
cd ~/Documents/ContractGuard-AI
CLAUSE_MODEL_PATH=models/legalbert-clause-v3 RISK_MODEL_PATH= \
EMBEDDING_MODEL_PATH=models/embeddings LLM_PROVIDER=ollama \
OLLAMA_URL=http://127.0.0.1:11434 OLLAMA_MODEL=qwen2.5:1.5b \
  .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [the app](http://127.0.0.1:8000) and [runtime health](http://127.0.0.1:8000/api/health). The health endpoint reports the loaded clause model and configured provider. The chat answer shows whether generation actually ran. The live verification used an isolated MongoDB instance and a disposable database.

To run with deterministic clause classification and no LLM, use the following command after stopping the previous Uvicorn process.

```bash
cd ~/Documents/ContractGuard-AI
CLAUSE_MODEL_PATH= RISK_MODEL_PATH= EMBEDDING_MODEL_PATH=models/embeddings LLM_PROVIDER=none \
  .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

## Demonstration sequence

1. Upload [the internship example](sample_contracts/internship-risky.txt) as a student with India selected. Open the clause view and confirm **LegalBERT · legalbert-clause-v3**. Ask “What does section 74 of the Indian Contract Act say about the exit penalty?” Open the contract excerpt and the separately labeled legal-source excerpt.
2. Upload [the linked contractor example](sample_contracts/final_demo/contractor-linked.txt) as a freelancer. Open the Uncertain liability finding and follow its linked cap. Ask “How many days does the client have to pay an invoice after accepting work?” Ask “Rewrite the invoice deadline as a balanced alternative clause.” Inspect the mode, quoted payment terms and proposed written extension procedure.
3. Upload [the scholarship example](sample_contracts/final_demo/scholarship-funding.txt) as a student. Show the Critical finding and follow the link from the fellow’s repayment obligation to the sponsor’s external financing clause.
4. Open [the ambiguous ownership example](sample_contracts/final_demo/ambiguous.txt), [the mutual NDA example](sample_contracts/final_demo/nda.txt) or [the low-risk services example](sample_contracts/final_demo/low-risk.txt) to demonstrate different screening outcomes. Try an unanswerable question about a passport number.
5. Compare [the risky freelance agreement](sample_contracts/freelance-risky.txt) with [the balanced revision](sample_contracts/freelance-balanced.txt). Download a report. Reopen the analysis from history and delete a disposable upload.

## Results to present

- SFCRD contains 960 agreements and 8,794 usable clauses. It combines 478 public NDAs, eight licensed templates and 474 fictional agreements. The complete MongoDB research partitions contain 1,112 agreement or excerpt records and 10,197 clauses.
- LegalBERT v3 category macro F1 is **0.618** on the 1,006-row frozen mixed cohort and **0.846** on the 240-span, two-label real NDA subset. Live confidence scores are withheld because calibration on representative uploads is pending.
- In the 16-case fictional evaluation, contextual screening detected **3/3 Critical** and **4/4 High** cases. Evidence F1 was **0.857** by character, **0.853** by token and **0.250** by exact span. The older SFCRD recheck achieved **0.179** character F1 with low recall.
- FAISS retrieved the expected source in its first three results on **22/22** fixed knowledge questions. On 15 fictional questions, the app accepted 14/14 Ollama calls, generated two negotiation drafts and passed 12/15 expected fact and abstention checks. [RAG evaluation](reports/final-rag-evaluation.md)

[Dashboard screenshot](outputs/contractguard/final-browser/02-student-dashboard.png) · [Linked evidence](outputs/contractguard/final-browser/08-linked-cap-evidence.png) · [Negotiation screenshot](outputs/contractguard/final-browser/09-negotiation.png)

The evidence and severity cases are project-authored. Cross-clause answers can omit conditions or scope even with valid citations. Full GPU training and independent legal review remain pending. [Research findings](docs/RESEARCH_FINDINGS.md) · [Full evaluation](reports/EXPERIMENTS.md) · [Reviewer protocol](docs/ANNOTATION_REVIEW.md)

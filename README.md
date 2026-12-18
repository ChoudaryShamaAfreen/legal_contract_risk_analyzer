# ContractGuard AI

An explainable English-language contract screening workspace for students and freelancers. Upload PDF, DOCX or TXT, confirm your role and jurisdiction, review exact flagged text, compare versions and export a report. The assistant retrieves original clauses and relevant guidance. ContractGuard supports legal awareness and negotiation. Seek professional legal advice for enforceability or signing decisions.

## Run locally

A fresh clone can run with Python 3.12, MongoDB Community Server, Node.js 22+, and pnpm 11. The base app uses deterministic screening and lexical retrieval. MongoDB stores analyses and supplies the bundled research data and legal sources.

### Windows PowerShell

Install MongoDB Community Server and choose **Install MongoD as a Service** in the installer. If the service is stopped, run `Start-Service MongoDB` in an Administrator PowerShell. [MongoDB Windows installation](https://www.mongodb.com/docs/manual/tutorial/install-mongodb-on-windows/)

From the cloned repository root, run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m scripts.import_datasets_to_mongodb
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

If the import cannot reach MongoDB, check that the local service is running and that `MONGODB_URI` in `.env` points to it. For the default local URI, check with `Test-NetConnection localhost -Port 27017`. The importer initializes the database itself.

### macOS and Linux

Start [MongoDB Community Server](https://www.mongodb.com/docs/manual/installation/) and run these commands from the repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
python -m scripts.import_datasets_to_mongodb
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Frontend

In a second terminal on either platform, run:

```text
cd frontend
pnpm install --frozen-lockfile
pnpm dev --host 127.0.0.1
```

Open [the workspace](http://localhost:5173) and choose **Try a sample**. Use the [health endpoint](http://127.0.0.1:8000/api/health) to check the database and active classifier. Restart the backend after changing `.env`.

For a production build served by Uvicorn, run `pnpm --dir frontend build` from the root and open [port 8000](http://localhost:8000).

### Optional full research dataset

The first import seeds the bundled synthetic and public template records, frozen challenge and legal source library. If the ContractNLI archive is available, it also imports those records. The full research counts and manifest verification require that archive. Review the [ContractNLI terms](https://stanfordnlp.github.io/contract-nli/) before downloading it:

```bash
python -m scripts.download_datasets --only contract_nli --accept-contract-nli-terms
python -m scripts.import_datasets_to_mongodb --require-contract-nli
python -m scripts.verify_mongodb_data
```

On Windows, use `.\.venv\Scripts\python.exe` for each `python` command if your virtual environment is inactive.

### Local LegalBERT and semantic retrieval

The repository ignores `models/`, `runtime/`, and `vector_store/` because they hold model artifacts, machine-local runtime files and generated indexes. For the fine-tuned classifier, copy `models/legalbert-clause-v3/` from the training machine or obtain the inference ZIP from the project owner. For distribution through GitHub, the owner can attach the ZIP to a release. Regular GitHub Git pushes block individual files larger than 100 MiB. [GitHub large-file limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github) · [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)

From a Windows clone root, extract the inference ZIP after placing it beside the README:

```powershell
Expand-Archive .\legalbert-clause-v3-inference.zip -DestinationPath .\models
```

The ZIP must contain `legalbert-clause-v3/config.json`, model weights, and tokenizer files. The download script's `base` target is the public pretrained model used for training. The fine-tuned v3 checkpoint comes from the project owner.

To enable embeddings, run the following after seeding MongoDB. The index builder creates `vector_store/` from the local database's legal sources:

```bash
python -m pip install -r requirements-ml.txt
python -m scripts.download_models embeddings
python -m scripts.build_knowledge_index --model models/embeddings
```

Install `requirements-ml.txt` for trained classification as well. Set the corresponding path in `.env` once the model files are present:

```dotenv
EMBEDDING_MODEL_PATH=models/embeddings
CLAUSE_MODEL_PATH=models/legalbert-clause-v3
RISK_MODEL_PATH=
```

The default engine checks role, obligation, scope, monetary limits, exceptions and linked terms. It shows exact supporting excerpts and uses Uncertain when qualifying terms cannot be resolved. Leave supervised severity disabled. The trained severity models missed all seven provisional Critical cases in the original 29-case frozen challenge. The trained models and retrieval scorecards are in the [evaluation report](reports/EXPERIMENTS.md). On this Mac the models ran on CPU. The training scripts also support CUDA and MPS when PyTorch reports a compatible device.

### Optional providers and OCR

- Set `LLM_PROVIDER=openai` with `OPENAI_API_KEY`, or `LLM_PROVIDER=gemini` with `GEMINI_API_KEY`. Set the corresponding model identifier for your account. For each answer, the user can consent to sending the question and retrieved excerpts for evidence ranking.
- Install and start Ollama for your operating system, then run `ollama pull qwen2.5:1.5b`. The Mac binary in `runtime/` is machine-specific. On Windows install [Ollama for Windows](https://docs.ollama.com/windows). Set `LLM_PROVIDER=ollama` and `OLLAMA_MODEL=qwen2.5:1.5b`. Set `OLLAMA_URL=http://127.0.0.1:11434`. Ollama generates plain-language answers and negotiation drafts from retrieved contract passages. The app validates structured output and displays exact citations, uncertainty and fallback usage. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- Set `OCR_ENABLED=1` after installing Tesseract and its English language data. Set `TESSDATA_PREFIX` if PyMuPDF cannot locate the data. OCR processes PDF pages with no extracted text.

### MongoDB, Compass and Docker

Set these values in `.env`.

```dotenv
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=contractguard_ai
```

Open MongoDB Compass, connect to the same URI, refresh the connection, and select `contractguard_ai`. For example, filter `dataset_clauses` by `{"data_origin":"synthetic"}` or inspect `legal_knowledge` for `vector_id`, `index_generation` and `embedding_model_version`. Use a read-only database user for inspection on shared deployments. [Connect with Compass](https://www.mongodb.com/docs/compass/connect/)

```bash
docker compose up --build
```

Open [the Docker workspace](http://localhost:8000). Compose starts its own MongoDB Community instance and seeds research records. The default Compass port for that instance is 27018. It binds to loopback and stores data in a named volume. Set `COMPOSE_MONGODB_URI` to use an external MongoDB deployment from the app container. The default image uses deterministic classification and lexical retrieval. To use local mounted models in the container, build with `INSTALL_ML=1` and set `CLAUSE_MODEL_PATH` and `EMBEDDING_MODEL_PATH` to paths relative to the project root. Use one application worker per database.

Compose seeds the bundled records on a fresh clone. Its data mount also exposes the optional ContractNLI archive once you download it into `data/public_datasets/contract_nli/`; restart the app service to import those records.

### MongoDB Atlas

Create a database user scoped to the project database and authorize the app host's IP address or private network in Atlas. Set `MONGODB_URI` to the Atlas `mongodb+srv://` connection string in `.env` and keep `MONGODB_DATABASE=contractguard_ai`. Run the same initialization, import and verification commands. Keep MongoDB credentials in environment configuration and keep the local FAISS files on the application host. [Atlas connection setup](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/)

To migrate development research data, point `.env` at Atlas and rerun the source imports. For an authorized full migration, take a private dump from the local database, point `.env` at Atlas, restore the archive into an empty target database, and rebuild the FAISS file on the target app host. The archive can contain uploaded contracts, user records and chat history. [MongoDB Database Tools](https://www.mongodb.com/docs/database-tools/)

## Data and reproducibility

```bash
python -m scripts.download_datasets
# Read https://stanfordnlp.github.io/contract-nli/ and accept its terms before running this command.
python -m scripts.download_datasets --only contract_nli --accept-contract-nli-terms
python -m scripts.collect_contracts
python -m scripts.generate_synthetic_data --seed 27 --count 90
python -m scripts.generate_expanded_sfcrd --seed 81 --repetitions 8
python -m scripts.preprocess_datasets
python -m scripts.audit_public_benchmarks
python -m scripts.validate_datasets
python -m scripts.import_datasets_to_mongodb
python -m scripts.verify_mongodb_data
python -m scripts.generate_coverage_report
```

The workbook generator uses Node.js and the Codex spreadsheet artifact runtime. For a runtime installed in another location set `CG_ARTIFACT_NODE_MODULES` to its node_modules directory. The generated workbook is already included in `outputs/contractguard/`. SFCRD is in `data/processed/` as JSONL, CSV and Parquet. The separate benchmark projections preserve source labels and official split assignments. If a provider is configured, `python -m scripts.generate_llm_supplement --confirm-synthetic-only` creates a fictional draft for the review UI. These drafts carry prompts and provisional labels and stay unassigned to a model split. Rerun the MongoDB import after generating a draft to make it available in the review UI.

## Database export, backup and restore

To export a public collection or the complete SFCRD dataset from MongoDB, run the following commands.

```bash
python -m scripts.export_mongodb_data --collection dataset_sources --output mongo-export/sources.json
python -m scripts.export_mongodb_data --training --output mongo-export
SFCRD_PATH=mongo-export/sfcrd.jsonl python -m training.train_baseline --task risk
```

The training export includes clause and complete contract JSONL files. Local files remain the default training input. The public export tool allows only research collections. It excludes reviewer session data and user uploads.

Install the MongoDB Database Tools on the operator's machine for private backups. Pause application writes and research imports before taking a backup. The script uses a protected temporary configuration file for the connection URI. Archive files have private permissions and can contain uploaded agreements. Keep them in restricted storage. Restore selects only the named source database and requires an empty destination with a different name.

```bash
python -m scripts.backup_mongodb dump backups/contractguard.archive.gz --include-private
python -m scripts.backup_mongodb restore backups/contractguard.archive.gz \
  --source-database contractguard_ai --target-database contractguard_restore
MONGODB_DATABASE=contractguard_restore python -m scripts.build_knowledge_index
MONGODB_DATABASE=contractguard_restore python -m scripts.verify_mongodb_data --model models/embeddings
```

The authoritative legal chunks and their vector mappings are in MongoDB. FAISS files are rebuilt from them on the application host. Use `FAISS_INDEX_DIR` to choose where to store versioned files. Rebuild after changing legal text, the embedding model or restoring to a new host.

## Train and evaluate

Use the cached datasets, prepared split and ML requirements. These commands reproduce the local trial budgets. If you use a different budget, checkpoint or window, give the run a new name.

```bash
python -m scripts.download_models base bert-base embeddings
for task in clause risk; do
  context=()
  if [ "$task" = risk ]; then context=(--context); fi
  python -m training.train_baseline --task "$task" --expanded --name "baseline-$task-v2" \
    --train-budget 1100 --benchmark-per-label 32 "${context[@]}"
  for model in bert legalbert; do
    base=models/base
    if [ "$model" = bert ]; then base=models/bert-base; fi
    python -m training.train_transformer --task "$task" --expanded --name "$model-$task-v2" \
      --base "$base" --train-budget 1100 --benchmark-per-label 32 --epochs 2 --batch-size 16 \
      --max-length 112 --stride 24 --lr 0.00006 --trainable-layers 2 --threads 2 \
      --resume --local-files-only "${context[@]}"
  done
done
CLAUSE_MODEL_PATH= RISK_MODEL_PATH= python -m training.evaluate_models --screening-only --name contextual-screening-v2
python -m training.evaluate_challenge
EMBEDDING_MODEL_PATH=models/embeddings LLM_PROVIDER=none python -m training.evaluate_retrieval
python -m scripts.prepare_legal_review
python -m scripts.import_datasets_to_mongodb
```

The [Colab notebook](notebooks/contractguard_training.ipynb) can use a persistent Drive workspace for cached artifacts and checkpoints. It includes an inexpensive smoke profile and a full GPU profile. Read the [dataset card](docs/DATASET_CARD.md) and [evaluation report](reports/EXPERIMENTS.md) for cohort definitions and limitations.

## Final-year demonstration

Use the [final demo guide](FINAL_DEMO_GUIDE.md) for the verified launch commands, recommended fictional contracts and demonstration sequence. The complete mode loads `models/legalbert-clause-v3`, contextual severity screening, the registered MiniLM FAISS index and local Ollama `qwen2.5:1.5b`. The fallback command enables FAISS with deterministic classification and no LLM. The guide includes the model-enabled and fallback commands.

Reuse the registered MongoDB/FAISS bindings. If the database or index is missing, initialize from the cached project artifacts.

```bash
.venv/bin/python -m scripts.import_datasets_to_mongodb
.venv/bin/python -m scripts.build_knowledge_index --model models/embeddings
.venv/bin/python -m scripts.verify_mongodb_data --model models/embeddings
```

[Project status](PROJECT_STATUS.md) · [Experiments](reports/EXPERIMENTS.md) · [Research findings](docs/RESEARCH_FINDINGS.md) · [Colab training workflow](docs/COLAB_TRAINING.md)

## Reproduce the final evaluations

```bash
.venv/bin/python -m scripts.validate_datasets
.venv/bin/python -m training.audit_training_features
.venv/bin/python -m training.evaluate_final_screening
.venv/bin/python -m training.evaluate_final_application http://127.0.0.1:8000 ollama
.venv/bin/python -m scripts.final_legal_review prepare
```

Point the HTTP evaluation at a disposable database. Start the fallback mode on a second port and pass `none` in place of `ollama` to run the comparison. Keep the historical v3 reports for comparison. Use fresh run names to train further checkpoints. Training settings and export steps are in the [Colab guide](docs/COLAB_TRAINING.md).

## Verify the project

Install the ML requirements before running the complete test suite. Tests create and remove uniquely named disposable MongoDB databases. Use `MONGODB_TEST_URI` to choose a separate test server. The tests use local model checkpoints when available.

```bash
python -m pytest -q
python -m scripts.make_demo_report
python -m scripts.verify_mongodb_data --model models/embeddings
pnpm --dir frontend build
```

For browser verification, start a separate test app with a disposable MongoDB database and then run `node scripts/verify_browser.mjs`. Install Playwright in an operator-owned test environment or point `PLAYWRIGHT_MODULE` at an installed package. Set `CG_CHROME_PATH` to an installed Chrome executable if using system Chrome. `CG_BROWSER_URL` defaults to the local test port 8001. The suite uses fictional uploads and tests deletion. Set `CG_BROWSER_EXPECT_MODEL='LegalBERT · legalbert-clause-v3'` for two additional runtime and generation checks on the complete app. Set `CG_BROWSER_REPORT` and `CG_BROWSER_ARTIFACTS` to preserve earlier results and screenshots. [Final browser report](reports/final-browser-verification.json)

- [Project status](PROJECT_STATUS.md)
- [Architecture and privacy](docs/ARCHITECTURE.md)
- [Methodology and severity rubric](docs/METHODOLOGY.md)
- [Dataset card](docs/DATASET_CARD.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [Independent annotation review packet](docs/ANNOTATION_REVIEW.md)
- [Dataset coverage workbook](outputs/contractguard/dataset-coverage.xlsx)
- [Sample analysis report](output/pdf/sample-contract-analysis.pdf)
# legal_contract_risk_analyzer

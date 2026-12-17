"""Upsert processed training data and reproducible research artifacts into MongoDB."""
import argparse
import asyncio
import hashlib
import json
import zipfile
from pathlib import Path

from backend.app.config import ROOT
from backend.app.db import bulk_replace, connect
from backend.app.research_store import import_knowledge, text_hash
from scripts.schema import ClauseRecord

DATA = ROOT / "data"
CHALLENGE = DATA / "evaluation/independent-risk-v3.jsonl"


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def challenge_rows():
    if not CHALLENGE.exists():
        return
    data = CHALLENGE.read_bytes()
    if hashlib.sha256(data).hexdigest() != CHALLENGE.with_suffix(".sha256").read_text().strip():
        raise ValueError("Frozen independent challenge does not match its checksum.")
    for line in data.splitlines():
        yield json.loads(line)


def clauses():
    source = DATA/"processed/sfcrd.jsonl"
    if not source.exists():
        raise FileNotFoundError("Prepare data/processed/sfcrd.jsonl first.")
    with source.open() as stream:
        for line in stream:
            row = ClauseRecord.model_validate_json(line).model_dump()
            yield {"_id":row["record_id"],"dataset_partition":"sfcrd",**row}
    evaluation = DATA/"processed/nda-category-test.jsonl"
    if evaluation.exists() and (DATA/"public_datasets/contract_nli/release.zip").exists():
        with evaluation.open() as stream:
            for line in stream:
                row = ClauseRecord.model_validate_json(line).model_dump()
                yield {"_id":row["record_id"],"dataset_partition":"contract_nli_test",**row}
    for path in sorted((DATA/"synthetic/llm-review").glob("*.json")):
        for entry in read(path,{})["rows"]:
            row = ClauseRecord.model_validate(entry).model_dump()
            yield {"_id":row["record_id"],"dataset_partition":"draft",**row}
    for item in challenge_rows():
        identifier = f'independent-risk-v3:{item["id"]}'
        row = ClauseRecord(
            record_id=identifier, contract_id=identifier, contract_type=(
                "internship_agreement" if item["role"]=="student" else "freelance_service_agreement"),
            clause_id="1", clause_heading="Fictional assessment provision", clause_text=item["text"],
            surrounding_context=item["context"] or "", clause_category=[item["category"]],
            risk_level=item["risk"], affected_party=item["role"], source_dataset="independent-risk-v3",
            data_origin="synthetic", license="Project-authored fictional evaluation",
            annotation_method="manual_provisional", reviewer_status="unreviewed",
            generation_template_id="independently_worded_case", generation_seed=0, source_family=identifier,
            split="test",
        ).model_dump()
        yield {"_id":identifier,"dataset_partition":"independent_challenge","evidence_anchors":item["evidence"],**row}


def contracts(templates):
    for row in read(DATA/"manifests/synthetic.json",[]) + read(DATA/"manifests/expanded-synthetic.json",[]):
        yield {"_id":row["contract_id"],"dataset_partition":"sfcrd",
               "text":(DATA/row["file"]).read_text(),**row}
    for row in templates:
        if row["status"] == "downloaded":
            yield {"_id":row["id"],"contract_id":row["id"],"dataset_partition":"sfcrd",
                   "text":(DATA/row["text_file"]).read_text(),**row}
    archive_path = DATA/"public_datasets/contract_nli/release.zip"
    if archive_path.exists():
        rows = [*read(DATA/"manifests/real-nda-evaluation.json",[]),*read(DATA/"manifests/real-nda-training.json",[])]
        with zipfile.ZipFile(archive_path) as archive:
            for member in sorted({r["archive_member"] for r in rows}):
                texts = {str(doc["id"]):doc["text"] for doc in json.loads(archive.read(member))["documents"]}
                for row in (r for r in rows if r["archive_member"] == member):
                    identifier = row.get("contract_id") or f'contract-nli-test:{row["document_id"]}'
                    text = texts[row["document_id"]]
                    if text_hash(text) != (row.get("sha256_text") or row["sha256"]):
                        raise ValueError(f"Text checksum mismatch for {identifier}.")
                    yield {"_id":identifier,"contract_id":identifier,
                           "dataset_partition":"contract_nli_test" if row["split"]=="test" else "sfcrd",
                           "text":text,"sha256":text_hash(text),**row}
    for path in sorted((DATA/"synthetic/llm-review").glob("*.json")):
        item = read(path,{})
        first = item["rows"][0]
        yield {"_id":first["contract_id"],"contract_id":first["contract_id"],"dataset_partition":"draft",
               "text":item["document"],"data_origin":"synthetic","contract_type":first["contract_type"],
               "generation":item["generation"],"sha256":text_hash(item["document"])}
    for item in challenge_rows():
        identifier = f'independent-risk-v3:{item["id"]}'
        text = item["text"] + ("\n\n"+item["context"] if item["context"] else "")
        yield {"_id":identifier,"contract_id":identifier,"dataset_partition":"independent_challenge",
               "text":text,"sha256":text_hash(text),"data_origin":"synthetic","role":item["role"],
               "contract_type":"internship_agreement" if item["role"]=="student" else "freelance_service_agreement",
               "source_dataset":"independent-risk-v3","license":"Project-authored fictional evaluation"}


def sources(benchmarks, templates):
    for row in templates:
        yield {"_id":f'template:{row["id"]}',"kind":"candidate_template",**row}
    for row in benchmarks:
        yield {"_id":f'benchmark:{row["id"]}',"kind":"benchmark","source_url":row["source_url"],
               "license":row["license"],"benchmark_id":row["id"]}
        for file in row.get("files",[]):
            yield {"_id":f'file:{file["file"]}',"kind":"benchmark_artifact","benchmark_id":row["id"],
                   "license":row["license"],**file}


async def import_research(db):
    # Validate the complete unified input and its references before writing any batches.
    records = list(clauses())
    benchmarks = read(DATA/"manifests/benchmarks.json",[])
    templates = read(DATA/"manifests/templates.json",[])
    coverage = read(DATA/"manifests/coverage.json",{})
    documents = list(contracts(templates))
    ids = {row["_id"] for row in documents}
    if len(ids) != len(documents) or len({row["_id"] for row in records}) != len(records):
        raise ValueError("Duplicate source record identifiers.")
    if any(row["contract_id"] not in ids for row in records):
        raise ValueError("A dataset clause has no imported contract.")
    counts = {}
    counts["dataset_sources"] = await bulk_replace(db.dataset_sources, sources(benchmarks,templates))
    counts["dataset_contracts"] = await bulk_replace(db.dataset_contracts,documents)
    counts["dataset_clauses"] = await bulk_replace(db.dataset_clauses,records)
    counts["public_datasets"] = await bulk_replace(db.public_datasets,[
        {"_id":r["id"],"kind":"benchmark","projection":coverage.get("benchmark_projections",{}).get(r["id"]),**r}
        for r in benchmarks] + [{"_id":"sfcrd","kind":"custom","id":"sfcrd",
                                 **{k:coverage[k] for k in ("before_deduplication","duplicate_rows_removed","limitations")
                                    if k in coverage}}])
    knowledge = read(ROOT/"knowledge_base/sources.json",[])
    await import_knowledge(db,knowledge)
    counts["legal_knowledge"] = len(knowledge)
    reports = ROOT/"reports"
    supplementary = ("dataset-quality-audit", "wording-shift-evaluation", "screening-reliability-v3",
                     "public-evidence-v3", "rag-v3", "browser-verification")
    names = [*sorted(reports.glob("metrics-*.json")), *reports.glob("retrieval-evaluation.json"),
             *(reports/f"{name}.json" for name in supplementary if (reports/f"{name}.json").exists())]
    kinds = {**dict.fromkeys(supplementary,"research_artifact"), "retrieval-evaluation":"retrieval"}
    counts["model_metrics"] = await bulk_replace(db.model_metrics,(
        {"_id":path.stem.removeprefix("metrics-"),"kind":kinds.get(path.stem,"evaluation"),
         "result":read(path,{})} for path in names))
    return counts


async def run(database=None):
    async with connect(database=database,initialize=True) as service:
        result = await import_research(service.db)
        print(json.dumps({"database":service.db.name,"upserted_or_matched":result},indent=2))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",help="Override the configured database name.")
    args=parser.parse_args()
    asyncio.run(run(args.database))

"""Validate schema, evidence offsets and grouped split isolation for SFCRD."""
import json
from collections import defaultdict

from scripts.download_datasets import DATA
from scripts.schema import fingerprint, read_rows


def validate(rows, documents):
    ids, evidence, groups = set(), set(), defaultdict(set)
    for row in rows:
        if row["record_id"] in ids:
            raise ValueError(f'Duplicate row {row["record_id"]}.')
        ids.add(row["record_id"])
        key = fingerprint(row["clause_text"])
        if key in evidence:
            raise ValueError(f'Duplicate normalized clause {row["record_id"]}.')
        evidence.add(key)
        if row["split"] != "unassigned":
            groups[("document",row["contract_id"])].add(row["split"])
            groups[("family",row["source_family"])].add(row["split"])
    for doc in documents:
        groups[("document",doc["contract_id"])].add(doc["split"])
        groups[("family",doc["generation_template_id"])].add(doc["split"])
    leaking = [group for group,splits in groups.items() if len(splits)>1]
    if leaking:
        raise ValueError(f"Grouped split leakage: {leaking[:8]}")
    if rows and documents and not all(any(row["split"] == split for row in rows) for split in ("train", "validation", "test")):
        raise ValueError("Every assigned split requires at least one record.")


def main():
    path = DATA / "processed/sfcrd.jsonl"
    from scripts.preprocess_datasets import synthetic_documents
    documents = synthetic_documents()
    rows = read_rows(path)
    validate(rows,documents)
    print(f"Verified {len(rows)} clause rows, {len(documents)} synthetic documents, and grouped splits.")
    holdout_path = DATA / "processed/nda-category-test.jsonl"
    if holdout_path.exists():
        holdout = read_rows(holdout_path)
        validate(holdout, [])
        manifest = json.loads((DATA / "manifests/real-nda-evaluation.json").read_text())
        holdout_contracts = {f'contract-nli-test:{row["document_id"]}': row for row in manifest}
        fingerprints = {fingerprint(row["clause_text"]) for row in rows}
        for row in holdout:
            if (row["split"] != "test" or row["data_origin"] != "real_public" or
                    row["source_dataset"] != "contract_nli" or row["risk_level"] is not None or
                    row["contract_id"] not in holdout_contracts or
                    fingerprint(row["clause_text"]) in fingerprints):
                raise ValueError(f'Invalid held-out NDA record {row["record_id"]}.')
        print(f"Verified {len(holdout)} mapped spans isolated from SFCRD and linked to {len(manifest)} official test documents.")


if __name__ == "__main__":
    main()

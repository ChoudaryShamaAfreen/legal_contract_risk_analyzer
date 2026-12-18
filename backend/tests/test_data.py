import asyncio
import json

import pytest
from pydantic import ValidationError

from scripts.download_datasets import DATA
from scripts.preprocess_datasets import deduplicate
from scripts.schema import ClauseRecord, read_rows
from scripts.validate_datasets import validate


@pytest.fixture(scope="module")
def corpus():
    return read_rows(DATA / "processed/sfcrd.jsonl")


def test_schema_and_verified_split(corpus):
    validate(corpus,json.loads((DATA/"manifests/synthetic.json").read_text()))
    sample = next(row for row in corpus if row["evidence_span"])
    with pytest.raises(ValidationError,match="offsets"):
        ClauseRecord.model_validate({**sample,"evidence_start":-1})
    assert all(row["source_url"] is None for row in corpus if row["data_origin"]=="synthetic")


def test_deduplication_and_leakage(corpus):
    first = next(row for row in corpus if row["split"]=="train")
    duplicate = {**first,"record_id":"different","split":"test"}
    assert len(deduplicate([first,duplicate])) == 1
    leak = {**duplicate,"clause_text":"completely independent clause with the same contract family"}
    with pytest.raises(ValueError,match="leakage"):
        validate([first,leak],[])


def test_fresh_checkout_research_rows_have_parent_contracts(tmp_path, monkeypatch):
    from scripts import import_datasets_to_mongodb as importer

    monkeypatch.setattr(importer, "CONTRACT_NLI_ARCHIVE", tmp_path / "release.zip")
    templates = importer.read(importer.DATA / "manifests/templates.json", [])
    contract_ids = {row["_id"] for row in importer.contracts(templates, include_contract_nli=False)}
    rows = list(importer.clauses(include_contract_nli=False))
    assert rows and all(row["contract_id"] in contract_ids for row in rows)
    assert all(row["source_dataset"] != "contract_nli" for row in rows)
    with pytest.raises(FileNotFoundError, match="ContractNLI archive is missing"):
        asyncio.run(importer.import_research(None, require_contract_nli=True))

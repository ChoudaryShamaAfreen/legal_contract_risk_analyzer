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

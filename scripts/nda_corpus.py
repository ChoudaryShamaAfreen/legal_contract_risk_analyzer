"""Project publisher-annotated ContractNLI evidence without deriving risk labels."""
import hashlib
import json
import zipfile
from collections import defaultdict

from scripts.download_datasets import BENCHMARKS, DATA
from scripts.schema import ClauseRecord, fingerprint

# Leave ambiguous no-solicitation/survival spans unmapped rather than equating them
# with a restriction on competition or the procedure for termination.
CONFIDENTIALITY = {"1","2","3","4","5","7","8","10","11","12","13","16","17","20"}


def project_ndas():
    path = DATA / "public_datasets/contract_nli/release.zip"
    if not path.exists():
        return [], [], []
    with zipfile.ZipFile(path) as archive:
        payload = {split:json.loads(archive.read(f"contract-nli/{member}.json"))
                   for split,member in (("train","train"),("validation","dev"),("test","test"))}
    docs, selected, held_out = [], [], []
    seen_documents, seen_spans = set(), set()
    _, license_name, url, _ = BENCHMARKS["contract_nli"]
    # Holdout-first duplicate ownership ensures no shared exact contract/span crosses a split.
    for split in ("test","validation","train"):
        member = {"test":"test","validation":"dev","train":"train"}[split]
        for doc in payload[split]["documents"]:
            if not doc.get("url") or fingerprint(doc["text"]) in seen_documents:
                continue
            seen_documents.add(fingerprint(doc["text"]))
            identifier = f'contract-nli-{split}:{doc["id"]}'
            if split != "test":
                docs.append({"contract_id":identifier,"document_id":str(doc["id"]),"contract_type":"nda",
                             "data_origin":"real_public","split":split,"archive_member":f"contract-nli/{member}.json",
                             "document_type":doc["document_type"],"source_url":doc["url"],"dataset_url":url,
                             "title":doc["file_name"].strip(),"license":license_name,
                             "sha256":hashlib.sha256(doc["text"].encode()).hexdigest()})
            mapped = defaultdict(set)
            for key, annotation in doc["annotation_sets"][0]["annotations"].items():
                if annotation["choice"] not in {"Entailment","Contradiction"}:
                    continue
                number = key.split("-")[-1]
                if number not in CONFIDENTIALITY | {"15"}:
                    continue
                for index in annotation["spans"]:
                    mapped[index].add((key,annotation["choice"],
                                       "intellectual_property" if number=="15" else "confidentiality"))
            for index, tags in sorted(mapped.items()):
                start,end = doc["spans"][index]
                clause = doc["text"][start:end].strip()
                key = fingerprint(clause)
                if key in seen_spans or len(clause.split()) < 7:
                    continue
                seen_spans.add(key)
                row = ClauseRecord(
                    record_id=f"{identifier}:{index}",contract_id=identifier,contract_type="nda",clause_id=str(index),
                    clause_heading="Publisher evidence span",clause_text=clause,
                    surrounding_context=doc["text"][max(0,start-200):min(end+200,len(doc["text"]))],
                    clause_category=sorted({tag[2] for tag in tags}),
                    evidence_span=clause,evidence_start=0,evidence_end=len(clause),
                    source_dataset="contract_nli",source_url=doc["url"],license=license_name,
                    original_label=sorted(f"{name}:{choice}" for name,choice,_ in tags),
                    source_family=identifier,annotation_method="publisher_evidence_mapped",
                    reviewer_status="unreviewed",data_origin="real_public",split=split,
                ).model_dump()
                (held_out if split=="test" else selected).append(row)
    referenced={row["contract_id"] for row in selected}
    return [doc for doc in docs if doc["contract_id"] in referenced], selected, held_out

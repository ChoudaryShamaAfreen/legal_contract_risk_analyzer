"""Evaluate contextual screening, evidence offsets and contract retrieval."""
import argparse
import csv
import json
import re
import time
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np

from backend.app.analysis import screen
from backend.app.config import LEVELS, ROOT
from backend.app.extraction import extract
from backend.app.retrieval import answer, ranked
from scripts.download_datasets import DATA, save_json
from scripts.schema import read_rows
from scripts.preprocess_datasets import synthetic_documents
from training.common import measures, publish, sfcrd_path, targets

QUESTIONS = [
    ("freelance-risky.txt","Is there any unlimited liability clause?","Liability","G-liability"),
    ("freelance-risky.txt","Can the client refuse to pay me?","Payment","G-payment"),
    ("freelance-risky.txt","Can the client own my personal projects?","Deliverable Ownership","G-ip"),
    ("freelance-risky.txt","Can the client terminate without notice?","Termination","G-exit"),
    ("internship-risky.txt","What are my working hours?","Working Hours","G-scope"),
    ("internship-risky.txt","Will the company pay a stipend?","Stipend","G-payment"),
    ("internship-risky.txt","What are my confidentiality obligations?","Confidentiality","G-nda"),
    ("freelance-balanced.txt","How do the parties resolve disputes?","Dispute Resolution","G-disputes"),
]


def union_span(spans):
    return {i for start,end in spans for i in range(start,end)}


def evaluate_screening():
    rows = [r for r in read_rows(sfcrd_path())
            if r["split"] == "test" and r["risk_level"] and r["data_origin"] == "synthetic"]
    docs = {}
    manifest={item["contract_id"]:item for item in synthetic_documents()}
    predictions = []
    gold_count = found_count = overlap = 0
    started = time.perf_counter()
    for row in rows:
        cid = row["contract_id"]
        if cid not in docs:
            info=manifest[cid]
            path=DATA/info["file"]
            document=extract(path.name,path.read_bytes())
            student_types={"internship_agreement","internship_offer_letter","placement_agreement","scholarship_agreement",
                           "training_agreement","employment_bond","research_ip_agreement"}
            role=info.get("role") or ("student" if row["contract_type"] in student_types else "freelancer")
            docs[cid] = screen(document,path.name,role,row["contract_type"],"Unconfirmed")
        analysis = docs[cid]
        index = analysis["text"].find(row["clause_text"])
        if index<0:
            raise ValueError(f"Evidence text unavailable in source for {row['record_id']}.")
        stop = index + len(row["clause_text"])
        clause = next((c for c in analysis["clauses"] if c["start"] <= index and c["end"] >= stop),None)
        predictions.append(clause["severity"] if clause else "Uncertain")
        truth = union_span([(index+row["evidence_start"],index+row["evidence_end"])]) if row["evidence_span"] else set()
        predicted = union_span([(max(index,f["evidence"]["start"]),min(stop,f["evidence"]["end"]))
                                for f in clause["findings"]]) if clause else set()
        overlap += len(truth & predicted)
        gold_count += len(truth)
        found_count += len(predicted)
    elapsed = time.perf_counter()-started
    levels = list(LEVELS)
    fake_probabilities = np.eye(len(levels))[np.array([levels.index(p) for p in predictions])]
    metrics = measures(rows,levels,"risk",targets(rows,levels,"risk"),fake_probabilities)
    for group in metrics.values():
        # A rule output has a categorical severity, with no calibrated probabilities.
        group.pop("calibration_bins")
        group.pop("expected_calibration_error")
    precision, recall = overlap/max(1,found_count), overlap/max(1,gold_count)
    return {"model":"Contextual screening","task":"risk","train_records":0,"evaluation_contracts":len(docs),
            "inference_ms_per_clause":elapsed*1000/len(rows),"results":metrics,
            "evidence_character_precision":precision,"evidence_character_recall":recall,
            "evidence_character_f1":2*precision*recall/(precision+recall) if precision+recall else 0.0,
            "annotation_limit":"Provisional held-out synthetic evidence. Rules and corpus were developed for the same domain."}


def evaluate_assistant():
    exact = cite_total = gold_clause = gold_knowledge = supported = 0
    started = time.perf_counter()
    details = []
    for name,q,heading,guidance in QUESTIONS:
        path=ROOT/"sample_contracts"/name
        doc=extract(name,path.read_bytes())
        a=screen(doc,name,"student" if "internship" in name else "freelancer","auto","Unconfirmed")
        reply=answer(q,a)
        gold_clause += any(c["title"] == heading for c in reply["citations"])
        gold_knowledge += any(c["id"] == guidance for c in reply["citations"])
        for c in reply["citations"]:
            cite_total += 1
            if c.get("clause_id"):
                exact += a["text"][c["start"]:c["end"]] == c["text"]
            else:
                from backend.app.retrieval import sources
                exact += any(t["id"] == c["id"] and t["text"] == c["text"] for t in sources())
        ids = {c["id"] for c in reply["citations"]}
        spans = re.findall(r"\[([\w-]+)\]",reply["answer"])
        supported += bool(spans) and all(span in ids for span in spans)
        details.append({"question":q,"sample":name,"mode":reply["mode"],"citations":sorted(ids),
                        "expected_clause":heading,"expected_knowledge":guidance})
    n = len(QUESTIONS)
    return {"question_count":n,"contract_recall_at_2":gold_clause/n,"knowledge_recall_at_2":gold_knowledge/n,
            "citation_integrity":exact/max(1,cite_total),"faithfulness_proxy_citation_alignment":supported/n,
            "seconds":time.perf_counter()-started,"details":details,
            "limit":"Citation alignment checks resolvable IDs and exact quotes. Semantic faithfulness and legal correctness need separate human review."}


def evaluate_nli(limit):
    path = DATA / "public_datasets/contract_nli/release.zip"
    if not path.exists():
        return None
    with zipfile.ZipFile(path) as archive:
        data=json.loads(archive.read("contract-nli/test.json"))
    n=covered=0
    classes=Counter()
    for doc in data["documents"][:limit or None]:
        items=[{"id":str(i),"text":doc["text"][start:end]} for i,(start,end) in enumerate(doc["spans"])]
        for key,annotation in doc["annotation_sets"][0]["annotations"].items():
            if not annotation["spans"]:
                continue
            query=data["labels"][key]["hypothesis"]
            hits = {int(row["id"]) for row, *_ in ranked(query,items,5,semantic=False)}
            covered += bool(set(annotation["spans"]) & hits)
            n += 1
            classes[annotation["choice"]] += 1
    return {"official_split":"test","documents":len(data["documents"][:limit or None]),
            "evidence_queries":n,"choices":dict(classes),"lexical_hit_recall_at_5":covered/max(1,n)}


def evaluate_legalbench():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score

    directory=DATA/"public_datasets/legalbench_contract_qa"
    if not all((directory/f"{split}.tsv").exists() for split in ("train","test")):
        return None
    splits={}
    for split in ("train","test"):
        with (directory/f"{split}.tsv").open(encoding="utf-8",newline="") as stream:
            splits[split]=list(csv.DictReader(stream,delimiter="\t"))
    vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True)
    train,test=splits["train"],splits["test"]
    combined=lambda rows:[row["question"]+" "+row["text"] for row in rows]
    classifier=LogisticRegression(class_weight="balanced",random_state=27).fit(
        vectorizer.fit_transform(combined(train)),[row["answer"] for row in train])
    predicted=classifier.predict(vectorizer.transform(combined(test)))
    truth=[row["answer"] for row in test]
    return {"task":"contract_qa","model":"TF-IDF + Logistic Regression","train_records":len(train),
            "test_records":len(test),"accuracy":accuracy_score(truth,predicted),
            "macro_f1":f1_score(truth,predicted,average="macro"),
            "scope":"Official task split used as a small relevance baseline."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nli-documents",type=int,default=0,help="Limit the official test split for a smoke run.")
    parser.add_argument("--name",default="contextual-screening")
    parser.add_argument("--screening-only",action="store_true")
    args=parser.parse_args()
    publish(args.name,evaluate_screening())
    if args.screening_only:
        return
    result={"assistant":evaluate_assistant(),"contract_nli":evaluate_nli(args.nli_documents),
            "legalbench_contract_qa":evaluate_legalbench()}
    save_json(ROOT/"reports/retrieval-evaluation-legacy.json",result)
    print({k:v for k,v in result["assistant"].items() if k not in {"details","limit"}})


if __name__=="__main__":
    main()

"""Evaluate frozen severity and evidence references with offset integrity checks."""
import argparse
import hashlib
import json
import os
import re
from collections import Counter, defaultdict

import joblib
import numpy as np
from sklearn.metrics import f1_score
import torch

from backend.app.analysis import predict, screen
from backend.app.config import LEVELS, ROOT
from backend.app.extraction import extract
from scripts.download_datasets import DATA, save_json
from scripts.preprocess_datasets import synthetic_documents
from scripts.schema import read_rows

from training.common import challenge_model_text, measures, publish


def evidence_metrics(samples):
    """Micro-average character and intersecting Unicode-token precision/recall."""
    totals = defaultdict(Counter)
    for text, expected, predicted in samples:
        gold = {(start, end) for start, end in expected}
        found = {(start, end) for start, end in predicted}
        if any(not 0 <= start < end <= len(text) for start, end in gold | found):
            raise ValueError("Evidence offsets outside extracted text.")
        def chars(spans):
            return {i for left, right in spans for i in range(left, right)}
        def tokens(spans):
            return {idx for idx, m in enumerate(re.finditer(r"\w+(?:['’]\w+)*",text))
                    if any(left < m.end() and right > m.start() for left, right in spans)}
        for name, transform in (("exact", set), ("token", tokens), ("character", chars)):
            expected_items, found_items = transform(gold), transform(found)
            totals[name].update(gold=len(expected_items), predicted=len(found_items),
                                true_positive=len(expected_items & found_items))
    return {name: {**counts, "precision":counts["true_positive"]/max(1,counts["predicted"]),
                   "recall":counts["true_positive"]/max(1,counts["gold"]),
                   "f1":2*counts["true_positive"]/max(1,counts["gold"]+counts["predicted"])}
            for name, counts in totals.items()}


def spans(document, findings):
    found = set()
    for finding in findings:
        for item in (finding["evidence"], *finding.get("supporting_evidence", [])):
            left, right = item["start"], item["end"]
            if document["text"][left:right] != item["text"]:
                raise ValueError("Incorrect prediction offset.")
            found.add((left, right))
    return found


def challenge(path, suffix="v2"):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    labels = list(LEVELS)
    expected = np.array([labels.index(r["risk"]) for r in rows])
    cohorts = [{"data_origin": "synthetic", "source_dataset": path.stem} for _ in rows]
    evaluate = {}
    for method in ("legacy", "hybrid"):
        observed, items, details = [], [], []
        for row in rows:
            role = row.get("role", "student" if row.get("type") in {
                "internship_agreement","internship_offer_letter","placement_agreement","scholarship_agreement",
                "training_agreement","employment_bond","research_ip_agreement"} else "freelancer")
            heading = (row["category"].replace("_"," ").title()
                       if path.stem == "independent-wording" else "Agreement Provision")
            text = f"1. {heading}\n" + row["text"]
            if row.get("context"):
                text += "\n\n2. Additional Term\n" + row["context"]
            doc = extract(row["id"]+".txt", text.encode())
            result = screen(doc, row["id"], role, row.get("type","other"), "Unconfirmed", screening=method)
            root = result["clauses"][0]
            predicted = spans(doc, root["findings"])
            observed.append(labels.index(root["severity"]))
            details.append({"id":row["id"], "category":row["category"], "gold":row["risk"], "predicted":root["severity"],
                            "rules":[f["rule"] for f in root["findings"]], "explanation":root["explanation"],
                            "evidence":[text[start:end] for start,end in sorted(predicted)]})
            if "evidence" in row:
                gold = []
                for anchor in row["evidence"]:
                    reference = next(c for c in doc["clauses"] if c["section"] == str(anchor["section"]))
                    offset = reference["text"].index(anchor["text"]) + reference["start"]
                    gold.append((offset, offset + len(anchor["text"])))
                items.append((text,gold,predicted))
        evaluate[method] = summarize(cohorts, labels, expected, np.array(observed), rows)
        evaluate[method].update(details=details, evidence=evidence_metrics(items))
    for name in (f"{family}-risk-{suffix}" for family in ("baseline","bert","legalbert")):
        trial = ROOT/"models"/name
        if name.startswith("baseline"):
            if not trial.with_suffix(".joblib").is_file():
                continue
            model = joblib.load(trial.with_suffix(".joblib"))
            inputs = [challenge_model_text(r,name) for r in rows]
            predicted = model["classifier"].predict(model["vectorizer"].transform(inputs))
        elif (trial/"config.json").is_file():
            predicted = []
            for row in rows:
                text = challenge_model_text(row,name)
                scores = predict(text, str(trial), multilabel=False)
                predicted.append(labels.index(max(scores,key=scores.get)))
        else:
            continue
        evaluate[name] = summarize(cohorts, labels, expected, np.array(predicted), rows)
    return {"records":len(rows),"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"results":evaluate}


def summarize(cohorts, labels, expected, observed, rows):
    result = measures(cohorts, labels, "risk", expected, np.eye(len(labels))[observed])["all"]
    result.pop("calibration_bins")
    result.pop("expected_calibration_error")
    serious = np.isin(expected, [0,1])
    flagged = np.isin(observed, [0,1])
    result.update(high_recall=result["per_label"]["High"]["recall"],
                  uncertainty_coverage=float((observed == labels.index("Uncertain")).mean()),
                  serious_false_negatives=sum(serious & ~flagged).item(),
                  serious_false_positives=sum(~serious & flagged).item(),
                  per_category={key:{"records":len(idx),"macro_f1":float(f1_score(expected[idx], observed[idx],
                                                        labels=sorted(set(expected[idx])|set(observed[idx])),
                                                        average="macro",zero_division=0))}
                                for key in sorted({r["category"] for r in rows})
                                if (idx:=[i for i,r in enumerate(rows) if r["category"]==key])},
                  failures=[{"id":r["id"],"expected":labels[g],"predicted":labels[p]}
                            for r,g,p in zip(rows,expected,observed) if g!=p])
    return result


def frozen_evidence():
    rows = [r for r in read_rows(DATA/"processed/sfcrd.jsonl") if r["split"]=="test" and r["risk_level"]]
    manifest = {item["contract_id"]:item for item in synthetic_documents()}
    results = {}
    for mode in ("legacy","hybrid"):
        acquired, items, prediction = {}, [], []
        for row in rows:
            cid = row["contract_id"]
            if cid not in acquired:
                metadata = manifest[cid]
                path = DATA/metadata["file"]
                doc = extract(path.name, path.read_bytes())
                student_types = {"internship_agreement","internship_offer_letter","placement_agreement","scholarship_agreement",
                                 "training_agreement","employment_bond","research_ip_agreement"}
                role = metadata.get("role") or ("student" if row["contract_type"] in student_types else "freelancer")
                acquired[cid] = screen(doc,path.name,role,
                                       row["contract_type"],"Unconfirmed",screening=mode)
            result = acquired[cid]
            section = str(int(row["clause_id"][1:])) if row["clause_id"][1:].isdigit() else None
            needle = row["clause_text"]
            candidates = [c for c in result["clauses"] if needle in c["text"]]
            if not candidates:
                raise ValueError(f"No exact evidence source for {row['record_id']}")
            if len(candidates) > 1:
                candidates = [c for c in candidates if section == c["section"]]
            if len(candidates) != 1:
                raise ValueError(f"Ambiguous evidence source for {row['record_id']}")
            clause = candidates[0]
            start = clause["start"] + clause["text"].index(needle)
            end = start + len(needle)
            gold = [(row["evidence_start"],row["evidence_end"])] if row["evidence_span"] else []
            matching = [(max(start,left)-start,min(end,right)-start) for left,right in spans(result,clause["findings"])
                        if left < end and right > start]
            items.append((needle,gold,matching))
            prediction.append(LEVELS.index(clause["severity"]))
        expected = np.array([LEVELS.index(row["risk_level"]) for row in rows])
        metric = measures(rows,list(LEVELS),"risk",expected,np.eye(len(LEVELS))[prediction])["all"]
        results[mode] = {"risk":metric,"evidence":evidence_metrics(items)}
    return {"records":len(rows),"full_clause_gold":sum(bool(r["evidence_span"]==r["clause_text"]) for r in rows),
            "previously_published":.013307804591382153,"results":results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-suffix",default="v2",help="Suffix of the fitted severity checkpoints to score.")
    args=parser.parse_args()
    torch.set_num_threads(2)
    os.environ.update(CLAUSE_MODEL_PATH="", RISK_MODEL_PATH="", LLM_PROVIDER="none")
    path = DATA/"evaluation/independent-risk-v3.jsonl"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == path.with_suffix(".sha256").read_text().strip()
    results = {"original_wording_challenge":challenge(DATA/"evaluation/independent-wording.jsonl",args.run_suffix),
               "frozen_new_wording_challenge":challenge(path,args.run_suffix),"frozen_sfcrd":frozen_evidence()}
    output = "screening-reliability-v3" if args.run_suffix=="v2" else f"screening-reliability-{args.run_suffix}"
    save_json(ROOT/"reports"/f"{output}.json",results)
    frozen = results["frozen_sfcrd"]["results"]["hybrid"]
    publish("contextual-screening-v3", {
        "model":"Contextual screening with linked evidence", "task":"risk", "train_records":0,
        "results":{"all":frozen["risk"],"synthetic":frozen["risk"]},
        "evidence":frozen["evidence"],
    })
    for key, cohort in results.items():
        for name, values in cohort["results"].items():
            risk=values.get("risk",values)
            print(key, name, round(risk["macro_f1"],3), risk["critical_recall"],
                  round(values.get("evidence",{}).get("token",{}).get("f1",0),3))


if __name__=="__main__":
    main()

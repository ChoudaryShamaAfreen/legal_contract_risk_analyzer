import json
import os
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix, f1_score,
                             multilabel_confusion_matrix)

from backend.app.config import CATEGORIES, LEVELS, ROOT
from scripts.download_datasets import DATA, save_json
from scripts.preprocess_datasets import LEDGAR
from scripts.schema import fingerprint, read_rows

REPORTS = ROOT / "reports"


def sfcrd_path():
    return Path(os.getenv("SFCRD_PATH",str(DATA/"processed/sfcrd.jsonl")))


def model_text(row, context=False):
    if context and row["related_clause_ids"] and row["surrounding_context"]:
        return row["clause_text"] + " [SEP] " + " ".join(row["surrounding_context"].split()[:45])
    return row["clause_text"]


def challenge_model_text(row, model_name):
    settings = ROOT/"models"/model_name/"training_config.json"
    if settings.is_file():
        include_context = json.loads(settings.read_text()).get("context",False)
    else:
        report = REPORTS/f"metrics-{model_name}.json"
        include_context = report.is_file() and json.loads(report.read_text()).get("config",{}).get("context",False)
    context = row.get("context")
    return model_text({"clause_text":row["text"],"related_clause_ids":["2"] if context else [],
                       "surrounding_context":context},include_context)


def pooled_sample(rows, size, key, seed):
    if not size or len(rows)<=size:
        return rows
    groups=defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    rng=random.Random(seed)
    for samples in groups.values():
        rng.shuffle(samples)
    selected=[]
    while len(selected)<size:
        for group in sorted(groups):
            if groups[group]:
                selected.append(groups[group].pop())
                if len(selected)==size:
                    break
    return selected


def data(task, limit=0, seed=27, benchmark_limit=None, *, expanded=False,
         train_budget=0, real_test_limit=240, auxiliary_per_label=0):
    labels = list(CATEGORIES if task == "clause" else LEVELS)
    sfcrd = read_rows(sfcrd_path())
    rows = [r for r in sfcrd if r["split"] != "unassigned" and
            (r["clause_category"] if task == "clause" else r["risk_level"])]
    benchmark = DATA / "processed/benchmarks/ledgar.jsonl"
    if task == "clause" and benchmark.is_file() and benchmark_limit != 0:
        observed = {fingerprint(r["clause_text"]):r["split"] for r in rows}
        sample = {}
        for row in read_rows(benchmark):
            if not row["clause_category"]:
                continue
            key = fingerprint(row["clause_text"])
            if key in observed and observed[key] != row["split"]:
                continue
            observed[key] = row["split"]
            sample.setdefault((row["split"],row["clause_category"][0]),[]).append(row)
        rng = random.Random(seed)
        for group in sample.values():
            rng.shuffle(group)
            rows.extend(group[:benchmark_limit] if benchmark_limit is not None else group)
    if expanded and task=="clause":
        path=DATA/"processed/nda-category-test.jsonl"
        if path.exists():
            candidates=read_rows(path)
            # Exclude matching boilerplate from included LEDGAR or SFCRD training and validation.
            reserved={fingerprint(row["clause_text"]) for row in candidates}
            rows=[row for row in rows if row["split"]=="test" or
                  fingerprint(row["clause_text"]) not in reserved]
            rows+=pooled_sample(candidates,real_test_limit,
                                lambda row:tuple(row["clause_category"]),seed)
    if task == "clause" and auxiliary_per_label:
        seen = {fingerprint(row["clause_text"]) for row in rows}
        for source in ("cuad", "unfair_tos"):
            path = DATA / f"processed/benchmarks/{source}.jsonl"
            candidates = []
            for row in read_rows(path):
                if not row["clause_category"] or row["original_label"] == "Liquidated Damages":
                    continue
                if source == "cuad" and not cuad_training_contract(row["contract_id"]):
                    continue
                if source == "unfair_tos" and row["split"] != "train":
                    continue
                key = fingerprint(row["clause_text"])
                if key not in seen:
                    seen.add(key)
                    candidates.append({**row, "split": "train"})
            classes = {tuple(r["clause_category"]) for r in candidates}
            selected = pooled_sample(candidates, auxiliary_per_label * len(classes),
                                     lambda r: tuple(r["clause_category"]), seed)
            rows.extend(selected)
    if train_budget:
        train=[row for row in rows if row["split"]=="train"]
        target=(lambda row: row["risk_level"]) if task=="risk" else (
            lambda row:(row["source_dataset"],tuple(row["clause_category"])))
        rows=[row for row in rows if row["split"]!="train"]+pooled_sample(train,train_budget,target,seed)
    if limit:
        rng = random.Random(seed)
        selected = []
        for split in ("train","validation","test"):
            group = [r for r in rows if r["split"] == split]
            rng.shuffle(group)
            selected.extend(group[:limit])
        rows = selected
    return {key:[r for r in rows if r["split"]==key] for key in ("train","validation","test")}, labels


def cuad_training_contract(contract_id):
    """Reserve a document-level fifth of CUAD for downstream evidence evaluation."""
    return int(contract_id.rsplit("-", 1)[-1]) % 5 != 0


def targets(rows, labels, task):
    if task == "risk":
        return np.array([labels.index(r["risk_level"]) for r in rows],dtype=np.int64)
    return np.array([[category in r["clause_category"] for category in labels] for r in rows],dtype=np.float32)


def validation_threshold(actual, probabilities):
    observed = actual.sum(axis=0) > 0
    if not observed.any():
        return .5
    candidates = [round(float(value),2) for value in np.arange(.30,.76,.05)]
    return max(candidates,key=lambda threshold: (
        f1_score(actual[:,observed],probabilities[:,observed] >= threshold,average="macro",zero_division=0),
        -abs(threshold-.5)))


def measures(rows, labels, task, y, probabilities, threshold=.5):
    multilabel = task == "clause"
    outputs = probabilities >= threshold if multilabel else probabilities.argmax(axis=1)
    if multilabel:
        other = labels.index("other")
        substantive = outputs.copy()
        substantive[:,other] = False
        outputs[:,other] = outputs[:,other] & ~substantive.any(axis=1)
        blank = np.logical_not(outputs.any(axis=1))
        outputs[blank, labels.index("other")] = True
    report = {}
    groups = {"all":list(range(len(rows)))}
    for origin in ("real_public","public_template","synthetic"):
        selected = [i for i,r in enumerate(rows) if r["data_origin"] == origin]
        if selected:
            groups[origin] = selected
    if multilabel:
        for name, category in (("real_target_nda","contract_nli"),("benchmark_ledgar","ledgar")):
            selected=[i for i,row in enumerate(rows) if row["source_dataset"]==category]
            if selected:
                groups[name]=selected
    for origin, idx in groups.items():
        actual, pred, scores = y[idx], outputs[idx], probabilities[idx]
        active = np.arange(len(labels))
        if task == "clause" and origin == "benchmark_ledgar":
            active = np.array([i for i, label in enumerate(labels) if label in set(LEDGAR.values())])
        if task=="clause" and origin=="real_target_nda":
            active=np.array([labels.index(label) for label in labels if label in {"confidentiality","intellectual_property"}])
        if multilabel:
            actual, pred, scores = actual[:,active], pred[:,active], scores[:,active]
        names = [labels[i] for i in active]
        mapping = np.arange(len(names))
        details = classification_report(actual,pred,labels=mapping,target_names=names,output_dict=True,zero_division=0)
        correct = (actual == pred).reshape(-1)
        confidence = (np.where(pred, scores, 1-scores) if multilabel else scores.max(axis=1)).reshape(-1)
        bins = []
        for low in np.arange(0,1,.1):
            mask = (confidence >= low) & (confidence < low+.1 if low < .89 else confidence <= 1)
            if mask.any():
                bins.append({"from":round(float(low),1),"n":int(mask.sum()),
                             "mean_confidence":float(confidence[mask].mean()),"observed_accuracy":float(correct[mask].mean())})
        item = {"records":len(idx),"accuracy":float(accuracy_score(actual,pred)),
                "macro_f1":details["macro avg"]["f1-score"],"weighted_f1":details["weighted avg"]["f1-score"],
                "precision":details["macro avg"]["precision"],"recall":details["macro avg"]["recall"],
                "per_label":{label:details[label] for label in names},"labels":names,
                "confusion_matrix":(multilabel_confusion_matrix(actual,pred,labels=mapping) if multilabel else
                                    confusion_matrix(actual,pred,labels=mapping)).tolist(),
                "calibration_bins":bins,
                "expected_calibration_error":sum(b["n"]*abs(b["observed_accuracy"]-b["mean_confidence"]) for b in bins)/len(correct)}
        if not multilabel:
            crit = actual == labels.index("Critical")
            high = np.isin(actual, [labels.index("High"), labels.index("Critical")])
            item["critical_recall"] = float((pred[crit] == labels.index("Critical")).mean()) if crit.any() else None
            item["high_risk_false_negative_rate"] = float((~np.isin(pred[high],[labels.index("Critical"),labels.index("High")])).mean()) if high.any() else None
        report[origin] = item
    return report


def publish(name, metadata):
    save_json(REPORTS / f"metrics-{name}.json",metadata)
    print(name, json.dumps({"test":metadata["results"]["all"]["records"],"macro_f1":metadata["results"]["all"]["macro_f1"]}))

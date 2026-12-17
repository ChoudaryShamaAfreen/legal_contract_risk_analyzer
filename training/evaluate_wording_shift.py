"""Compare category and severity checkpoints after excluding shared synthetic mechanisms."""
import json

import joblib
import numpy as np
import torch

from backend.app.analysis import screen
from backend.app.config import ROOT
from backend.app.extraction import extract
from scripts.download_datasets import DATA, save_json
from training.common import data, measures, model_text, targets
from training.train_transformer import windows
from transformers import AutoModelForSequenceClassification, AutoTokenizer


def classifier_scores(name, rows, labels, task):
    path = ROOT/"models"/name
    if name.startswith("baseline"):
        loaded = joblib.load(path.with_suffix(".joblib"))
        context = task == "risk"
        scores = loaded["classifier"].predict_proba(loaded["vectorizer"].transform(
            [model_text(row,context) for row in rows]))
        if task == "risk":
            result = np.zeros((len(rows),len(labels)))
            result[:,loaded["classifier"].classes_] = scores
            return result, .5
        return scores, loaded["threshold"]
    tokenizer = AutoTokenizer.from_pretrained(path,local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(path,local_files_only=True).eval()
    window, stride = model.config.contractguard_window, model.config.contractguard_stride
    inputs = windows(tokenizer,rows,labels,task,window,stride,task=="risk")
    grid = [[] for _ in rows]
    multi = task == "clause"
    with torch.inference_mode():
        for left in range(0,len(inputs),16):
            batch = inputs[left:left+16]
            prediction = model(**tokenizer.pad([item[0] for item in batch],return_tensors="pt")).logits
            scores = prediction.sigmoid() if multi else prediction.softmax(-1)
            for row,score in zip(batch,scores.numpy(),strict=True):
                grid[row[3]].append(score)
    return np.array([(.7*np.max(items,axis=0)+.3*np.mean(items,axis=0)) if multi else
                     np.mean(items,axis=0) for items in grid]), model.config.contractguard_threshold


def score(rows, labels, task, values, threshold):
    return measures(rows,labels,task,targets(rows,labels,task),values,threshold)["all"]


def challenge_rows():
    rows = []
    for line in (DATA/"evaluation/independent-risk-v3.jsonl").read_text().splitlines():
        row = json.loads(line)
        rows.append({**row,"source_dataset":"independent-risk-v3","data_origin":"synthetic",
                     "clause_text":row["text"],"clause_category":[row["category"]],"risk_level":row["risk"],
                     "related_clause_ids":["2"] if row.get("context") else [],"surrounding_context":row["context"] or ""})
    return rows


def main():
    torch.set_num_threads(2)
    overlap = json.loads((ROOT/"reports/dataset-quality-audit.json").read_text())
    challenge = challenge_rows()
    output = {}
    for task in ("clause","risk"):
        split, labels = data(task,benchmark_limit=32,expanded=True,train_budget=1100)
        synthetic = [r for r in split["test"] if r["data_origin"]=="synthetic"]
        excluded = {row["record"] for row in overlap[task]["nearest_neighbors"]
                    if row["same_mechanism"] or row["similarity"] >= .80}
        keep = [i for i,row in enumerate(synthetic) if row["record_id"] not in excluded]
        names = [f"{family}-{task}-v2" for family in ("baseline","bert","legalbert")]
        if task == "clause":
            names.extend(name for name in ("baseline-clause-v3","bert-clause-v3","legalbert-clause-v3","legalbert-clause-v3-tuning")
                         if (ROOT/"models"/name/"config.json").exists() or (ROOT/"models"/(name+".joblib")).exists())
        metrics = {}
        for name in names:
            values, threshold = classifier_scores(name,synthetic+challenge,labels,task)
            n = len(synthetic)
            metrics[name] = {
                "original_synthetic":score(synthetic,labels,task,values[:n],threshold),
                "wording_disjoint_subset":score([synthetic[i] for i in keep],labels,task,values[keep],threshold),
                "frozen_new_wording":score(challenge,labels,task,values[n:],threshold),
            }
        if task == "clause":
            predicted = []
            for row in challenge:
                text = "1. Agreement Provision\n" + row["text"]
                if row["context"]:
                    text += "\n\n2. Additional Term\n"+row["context"]
                result = screen(extract(row["id"]+".txt",text.encode()),row["id"],row["role"],"other","Unconfirmed")
                predicted.append([int(label in result["clauses"][0]["categories"]) for label in labels])
            metrics["contextual_hybrid"] = {"frozen_new_wording":score(challenge,labels,task,np.array(predicted),.5)}
        output[task] = {"excluded_shared_or_near_count":len(synthetic)-len(keep),"runs":metrics}
        for name, trial in metrics.items():
            print(name,{key:round(val["macro_f1"],3) for key,val in trial.items()},flush=True)
    save_json(ROOT/"reports/wording-shift-evaluation.json",output)


if __name__ == "__main__":
    main()

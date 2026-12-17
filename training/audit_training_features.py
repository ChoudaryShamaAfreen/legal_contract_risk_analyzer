"""Measure how much formatting and optional context alone predict the frozen labels."""
import json
import re

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score

from backend.app.config import ROOT
from scripts.download_datasets import save_json
from training.common import data, model_text, targets


def features(text):
    words = re.findall(r"\w+",text)
    return [len(text),len(words),sum(char.isupper() for char in text),sum(char.isdigit() for char in text),
            *[text.count(char) for char in "\n;:,!?()[]’'\"$₹-"],bool(re.match(r"^\d+\.",text)),
            bool(re.search(r"\bsection \d+",text,re.I))]


def audit(task):
    config = json.loads((ROOT/"models/legalbert-clause-v3/training_config.json").read_text())
    splits, labels = data(task, expanded=True,benchmark_limit=config["benchmark_per_label"],
                          train_budget=config["train_budget"],real_test_limit=config["real_test_limit"],
                          auxiliary_per_label=config["auxiliary_per_label"] if task=="clause" else 0)
    train, test = splits["train"],splits["test"]
    y_train,y_test = targets(train,labels,task),targets(test,labels,task)
    results = {}
    for mode in ("format_only","format_and_context_presence","majority"):
        def row_features(row):
            text = row["clause_text"]
            values = features(text)
            if mode == "format_and_context_presence":
                combined = model_text(row,context=True)
                values.extend([combined!=text,len(combined)-len(text)])
            return values
        if mode == "majority":
            most = (y_train.mean(axis=0)>=.5).astype(int) if task=="clause" else np.bincount(y_train).argmax()
            predicted = np.broadcast_to(most,y_test.shape)
        else:
            model = RandomForestClassifier(n_estimators=120,max_depth=8,min_samples_leaf=4,random_state=27,n_jobs=2)
            model.fit([row_features(r) for r in train],y_train)
            predicted = model.predict([row_features(r) for r in test])
        subgroup = [i for i,row in enumerate(test) if row["data_origin"]=="synthetic"]
        results[mode] = {"all":{"accuracy":accuracy_score(y_test,predicted),
                                 "macro_f1":f1_score(y_test,predicted,average="macro",zero_division=0)},
                          "synthetic":{"accuracy":accuracy_score(y_test[subgroup],predicted[subgroup]),
                                       "macro_f1":f1_score(y_test[subgroup],predicted[subgroup],average="macro",zero_division=0)}}
    markers = re.compile(r"\[SEP\]|\b(?:risk (?:level|label)|clause (?:label|category))\s*[:=]",re.I)
    return {"train":len(train),"test":len(test),"per_split_text_markers":{
        name:sum(bool(markers.search(r["clause_text"])) for r in rows) for name,rows in splits.items()},
        "related_context_by_train_severity":{
            label:{"present":sum(r["risk_level"]==label and model_text(r,True)!=r["clause_text"] for r in train),
                   "total":sum(r["risk_level"]==label for r in train)} for label in labels
        } if task=="risk" else None,"results":results}


if __name__ == "__main__":
    report = {task:audit(task) for task in ("clause","risk")}
    save_json(ROOT/"reports/final-training-feature-audit.json",report)
    print(json.dumps(report,indent=2))

"""Evaluate independently worded fictional risk scenarios, separate from training."""
import argparse
import json
import os

import joblib
import numpy as np
import torch

from backend.app.analysis import predict, screen
from backend.app.config import LEVELS, ROOT
from backend.app.extraction import extract
from scripts.download_datasets import save_json
from training.common import challenge_model_text, measures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-suffix", default="v2", help="Suffix of the expanded model checkpoint names.")
    args = parser.parse_args()
    torch.set_num_threads(2)
    rows=[json.loads(line) for line in (ROOT/"data/evaluation/independent-wording.jsonl").read_text().splitlines()]
    labels=list(LEVELS)
    samples=[{"data_origin":"synthetic","source_dataset":"independent_wording"} for _ in rows]
    gold=np.array([labels.index(row["risk"]) for row in rows])
    study={}
    for variable in ("CLAUSE_MODEL_PATH","RISK_MODEL_PATH"):
        os.environ.pop(variable,None)
    plain=[]
    student_types = {"internship_agreement", "internship_offer_letter", "placement_agreement",
                     "scholarship_agreement", "training_agreement", "employment_bond", "research_ip_agreement"}
    for row in rows:
        raw="1. "+row["category"].replace("_"," ").title()+"\n"+row["text"]
        if row.get("context"):
            raw+="\n\n2. Annex\n"+row["context"]
        document=extract(row["id"]+".txt",raw.encode())
        role = "student" if row["type"] in student_types else "freelancer"
        assessed=screen(document,row["id"],role,row["type"],"Unconfirmed")
        plain.append(labels.index(assessed["clauses"][0]["severity"]))
    study["contextual"]=measures(samples,labels,"risk",gold,np.eye(len(labels))[plain])["all"]
    runs = [f"{model}-risk-{args.run_suffix}" for model in ("legalbert", "bert", "baseline")]
    for run in ("legalbert-risk-pilot", *runs):
        checkpoint=ROOT/"models"/run
        if run.startswith("baseline"):
            loaded=joblib.load(checkpoint.with_suffix(".joblib"))
            vectorizer, classifier=loaded["vectorizer"],loaded["classifier"]
            inputs=[challenge_model_text(row,run) for row in rows]
            values=classifier.predict_proba(vectorizer.transform(inputs))
            scores=np.zeros((len(rows),len(labels)))
            scores[:,classifier.classes_]=values
        else:
            if not (checkpoint/"config.json").exists():
                continue
            scores=[]
            for row in rows:
                estimates=predict(challenge_model_text(row,run),str(checkpoint),multilabel=False)
                scores.append([estimates[label] for label in labels])
            scores=np.array(scores)
        study[run]=measures(samples,labels,"risk",gold,scores)["all"]
    # A deterministic rule output has no probability claim.
    study["contextual"].pop("expected_calibration_error",None)
    study["contextual"].pop("calibration_bins",None)
    name = "independent-wording-evaluation" if args.run_suffix == "v2" else f"independent-wording-{args.run_suffix}"
    save_json(ROOT/"reports"/f"{name}.json",{
        "records":len(rows),"description":"Separately authored fictional clauses with provisional labels and no training reuse.",
        "results":study})
    print({name:(round(report["macro_f1"],3), report["critical_recall"]) for name,report in study.items()})


if __name__=="__main__":
    main()

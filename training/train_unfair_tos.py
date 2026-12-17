"""Evaluate a separate detector for official UNFAIR-ToS label categories."""
import time
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, multilabel_confusion_matrix
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import MultiLabelBinarizer

from backend.app.config import ROOT
from scripts.download_datasets import DATA
from scripts.schema import read_rows
from training.common import publish


def main():
    path=DATA/"processed/benchmarks/unfair_tos.jsonl"
    if not path.exists():
        raise SystemExit("Download and preprocess UNFAIR-ToS first.")
    rows=read_rows(path)
    train=[r for r in rows if r["split"]=="train"]
    test=[r for r in rows if r["split"]=="test"]
    vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,max_features=55000)
    encoding=MultiLabelBinarizer()
    targets=encoding.fit_transform([r["original_label"] for r in train])
    classifier=OneVsRestClassifier(LogisticRegression(class_weight="balanced",max_iter=800,random_state=27))
    start=time.perf_counter()
    classifier.fit(vectorizer.fit_transform([r["clause_text"] for r in train]),targets)
    elapsed=time.perf_counter()-start
    before=time.perf_counter()
    actual=encoding.transform([r["original_label"] for r in test])
    predicted=classifier.predict(vectorizer.transform([r["clause_text"] for r in test]))
    milliseconds=(time.perf_counter()-before)*1000/len(test)
    names=list(encoding.classes_)
    details=classification_report(actual,predicted,target_names=names,output_dict=True,zero_division=0)
    result={"records":len(test),"accuracy":accuracy_score(actual,predicted),"macro_f1":details["macro avg"]["f1-score"],
            "weighted_f1":details["weighted avg"]["f1-score"],"precision":details["macro avg"]["precision"],
            "recall":details["macro avg"]["recall"],"labels":names,"per_label":{label:details[label] for label in names},
            "confusion_matrix":multilabel_confusion_matrix(actual,predicted).tolist()}
    output=ROOT/"models"/"unfair-tos-baseline.joblib"
    output.parent.mkdir(exist_ok=True)
    joblib.dump({"vectorizer":vectorizer,"model":classifier,"label_encoder":encoding},output)
    publish("unfair-tos-baseline",{"model":"TF-IDF + logistic regression","task":"UNFAIR-ToS detection",
            "train_records":len(train),"train_seconds":elapsed,"inference_ms_per_clause":milliseconds,
            "results":{"all":result,"real_public":result},
            "scope":"Consumer terms-of-service benchmark using original annotations. Severity labels are independent."})


if __name__=="__main__":
    main()

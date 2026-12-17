"""Train TF-IDF + logistic regression on the same prepared data splits."""
import argparse
import time

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier

from backend.app.config import ROOT
from training.common import data, measures, model_text, publish, targets, validation_threshold


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=("clause","risk"),default="clause")
    parser.add_argument("--limit",type=int,default=0)
    parser.add_argument("--benchmark-per-label",type=int,default=0)
    parser.add_argument("--seed",type=int,default=27)
    parser.add_argument("--name")
    parser.add_argument("--expanded",action="store_true")
    parser.add_argument("--train-budget",type=int,default=0)
    parser.add_argument("--real-test-limit",type=int,default=240)
    parser.add_argument("--context",action="store_true")
    parser.add_argument("--auxiliary-per-label",type=int,default=0)
    args = parser.parse_args()
    splits, labels = data(args.task,args.limit,args.seed,args.benchmark_per_label,
                          expanded=args.expanded,train_budget=args.train_budget,real_test_limit=args.real_test_limit,
                          auxiliary_per_label=args.auxiliary_per_label)
    train, test = splits["train"],splits["test"]
    if not train or not test:
        raise SystemExit("Prepare nonempty training and test splits first.")
    vectorizer = TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,max_features=65000)
    classifier = LogisticRegression(max_iter=800,class_weight="balanced",random_state=args.seed)
    if args.task == "clause":
        classifier = OneVsRestClassifier(classifier)
    start = time.perf_counter()
    X = vectorizer.fit_transform([model_text(r,args.context) for r in train])
    classifier.fit(X,targets(train,labels,args.task))
    threshold = .5
    if args.task == "clause" and splits["validation"]:
        validation = splits["validation"]
        threshold = validation_threshold(targets(validation,labels,args.task),
                                         classifier.predict_proba(vectorizer.transform([model_text(r,args.context) for r in validation])))
    elapsed = time.perf_counter()-start
    start = time.perf_counter()
    values = classifier.predict_proba(vectorizer.transform([model_text(r,args.context) for r in test]))
    if args.task == "risk":
        aligned = np.zeros((len(test),len(labels)))
        aligned[:,classifier.classes_] = values
        values = aligned
    latency = time.perf_counter()-start
    name = args.name or f"baseline-{args.task}"
    path = ROOT / "models" / f"{name}.joblib"
    path.parent.mkdir(exist_ok=True)
    joblib.dump({"classifier":classifier,"vectorizer":vectorizer,"labels":labels,"threshold":threshold},path)
    publish(name,{"model":"TF-IDF + Logistic Regression","task":args.task,"config":vars(args),
             "train_records":len(train),"validation_records":len(splits["validation"]),
             "train_seconds":elapsed,"inference_ms_per_clause":latency*1000/len(test),
             "validation_selected_threshold":threshold,
             "results":measures(test,labels,args.task,targets(test,labels,args.task),values,threshold)})


if __name__ == "__main__":
    main()

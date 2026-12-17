"""Measure exact, document, family and approximate wording overlap on frozen cohorts."""
import json
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from scripts.download_datasets import DATA, save_json
from scripts.schema import canonical, fingerprint
from training.common import REPORTS, data, model_text


def nearest(train, test):
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, dtype=np.float32)
    base = vectorizer.fit_transform([canonical(row["clause_text"]) for row in train])
    candidates = vectorizer.transform([canonical(row["clause_text"]) for row in test])
    scores, indices = [], []
    for start in range(0, len(test), 64):
        matches = (candidates[start:start+64] @ base.T).toarray()
        best = matches.argmax(axis=1)
        scores.extend(matches[np.arange(len(best)), best].tolist())
        indices.extend(best.tolist())
    return scores, indices


def audit(task):
    splits, labels = data(task, benchmark_limit=32, expanded=True, train_budget=1100)
    train, test = splits["train"], splits["test"]
    scores, indices = nearest(train, test)
    training_keys = {key: {row[key] for row in train} for key in ("source_family", "contract_id")}
    mechanism = {row["generation_template_id"] for row in train if row["source_dataset"] == "SFCRD expansion"}
    fingerprints = {fingerprint(row["clause_text"]) for row in train}
    rows = []
    for row, score, index in zip(test, scores, indices):
        neighbor = train[index]
        same_label = (row["risk_level"] == neighbor["risk_level"] if task == "risk"
                      else row["clause_category"] == neighbor["clause_category"])
        rows.append({"record": row["record_id"], "source": row["source_dataset"],
                     "label": row["risk_level"] if task == "risk" else row["clause_category"],
                     "closest_training_record": neighbor["record_id"], "similarity": score,
                     "same_label": same_label,
                     "same_mechanism": row["source_dataset"] == "SFCRD expansion" and row["generation_template_id"] in mechanism,
                     "exact": fingerprint(row["clause_text"]) in fingerprints})
    groups = {}
    for name in sorted({row["source"] for row in rows}):
        group = [row for row in rows if row["source"] == name]
        groups[name] = {"records": len(group), "exact": sum(row["exact"] for row in group),
                        "similarity_ge_080": sum(row["similarity"] >= .80 for row in group),
                        "similarity_ge_090": sum(row["similarity"] >= .90 for row in group),
                        "shared_generator_mechanism": sum(row["same_mechanism"] for row in group),
                        "nearest_training_same_label": sum(row["same_label"] for row in group)}
    overlap = {key: sorted({r[key] for r in test} & value) for key, value in training_keys.items()}
    return {"groups": groups, "cross_split_identifiers": overlap,
            "split_sources": {key: dict(Counter(r["source_dataset"] for r in value)) for key, value in splits.items()},
            "split_labels": {key: dict(Counter(label for r in value for label in (
                [r["risk_level"]] if task == "risk" else r["clause_category"]))) for key, value in splits.items()},
            "risk_context_present": {key: sum(model_text(r, True) != r["clause_text"] for r in value)
                                     for key, value in splits.items()} if task == "risk" else {},
            "nearest_neighbors": rows}


def main():
    result = {task: audit(task) for task in ("clause", "risk")}
    save_json(REPORTS/"dataset-quality-audit.json", result)
    print(json.dumps({task: row["groups"] for task, row in result.items()}, indent=2))


if __name__ == "__main__":
    main()

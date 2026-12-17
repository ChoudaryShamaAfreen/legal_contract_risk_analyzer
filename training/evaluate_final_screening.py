"""Evaluate current screening without overwriting the published frozen results."""
import hashlib
import json
import os
from collections import defaultdict

from backend.app.analysis import screen
from backend.app.config import ROOT
from backend.app.extraction import extract
from scripts.download_datasets import save_json
from training.evaluate_reliability import evidence_metrics, frozen_evidence, spans


def linked_metrics(samples):
    multi = [(gold, predicted) for _, gold, predicted in samples if len(gold) > 1]

    def covered(gold, predicted):
        def match(index, available):
            if index == len(gold):
                return True
            left, right = gold[index]
            for span in available:
                start, end = span
                overlap = max(0, min(right, end) - max(left, start))
                if overlap / (max(right, end) - min(left, start)) >= .5 and match(index + 1, available - {span}):
                    return True
            return False

        return match(0, set(predicted))

    return {"cases":len(multi), "exact_set_matches":sum(set(gold) == predicted for gold,predicted in multi),
            "all_gold_matched_at_iou_50":sum(covered(gold, predicted) for gold,predicted in multi)}


def cohort(path, reused):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == path.with_suffix(".sha256").read_text().strip()
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    by_category = defaultdict(list)
    details = []
    for row in rows:
        raw = "1. Agreement Provision\n" + row["text"]
        if row.get("context"):
            raw += "\n\n2. Additional Term\n" + row["context"]
        doc = extract(row["id"]+".txt",raw.encode())
        result = screen(doc,row["id"],row["role"],row.get("type","other"),"Unconfirmed")
        root = result["clauses"][0]
        found = spans(doc, root["findings"])
        gold = []
        for anchor in row["evidence"]:
            source = next(c for c in doc["clauses"] if c["section"] == str(anchor["section"]))
            assert source["text"].count(anchor["text"]) == 1
            start = source["start"] + source["text"].index(anchor["text"])
            gold.append((start,start+len(anchor["text"])))
        by_category[row["category"]].append((doc["text"],gold,found))
        facts = {"id":row["id"],"category":row["category"],"expected":row["risk"],"predicted":root["severity"],
                 "rules":[item["rule"] for item in root["findings"]],
                 "gold":[{"start":left,"end":right,"text":doc["text"][left:right]} for left,right in gold],
                 "predictions":[{"start":left,"end":right,"text":doc["text"][left:right]} for left,right in sorted(found)]}
        details.append(facts)

    serious = {"Critical","High"}
    samples = [item for items in by_category.values() for item in items]
    return {"reused_during_development":reused,"sha256":digest,"records":len(rows),
            "risk":{**{label.lower():{"detected":sum(r["expected"]==r["predicted"]==label for r in details),
                                      "total":sum(r["expected"]==label for r in details)} for label in ("Critical","High")},
                    "serious_false_negatives":sum(r["expected"] in serious and r["predicted"] not in serious for r in details),
                    "serious_false_positives":sum(r["expected"] not in serious and r["predicted"] in serious for r in details),
                    "uncertain":sum(r["predicted"]=="Uncertain" for r in details),
                    "gold_uncertain_detected":sum(r["expected"]==r["predicted"]=="Uncertain" for r in details),
                    "gold_uncertain":sum(r["expected"]=="Uncertain" for r in details)},
            "evidence":evidence_metrics(samples),"multiple_spans":linked_metrics(samples),
            "by_category":{name:{"cases":len(items),"evidence":evidence_metrics(items),
                                 "multiple_spans":linked_metrics(items)} for name,items in sorted(by_category.items())},
            "details":details}


def main():
    os.environ.update(CLAUSE_MODEL_PATH="",RISK_MODEL_PATH="",LLM_PROVIDER="none")
    evaluation = ROOT/"data/evaluation"
    result = {
        "known_frozen_recheck":cohort(evaluation/"independent-risk-v3.jsonl",True),
        "development_regressions":cohort(evaluation/"evidence-development.jsonl",True),
        "new_challenge":cohort(evaluation/"final-mechanisms.jsonl",False),
        "frozen_sfcrd_recheck":frozen_evidence(),
        "annotation_scope":"Project-authored fictional severity and evidence. C04 and the earlier published results were visible during development. The new challenge was written and checksummed before running the updated engine."
    }
    save_json(ROOT/"reports/final-screening-evaluation.json",result)
    for name, values in result.items():
        if isinstance(values,dict) and "risk" in values:
            print(name, values["risk"], {k:round(v["f1"],3) for k,v in values["evidence"].items()})


if __name__ == "__main__":
    main()

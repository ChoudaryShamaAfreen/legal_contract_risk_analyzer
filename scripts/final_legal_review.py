"""Prepare blinded review forms and compare completed reviews by record ID."""
import argparse
import json
import os
from collections import Counter
from pathlib import Path

from backend.app.analysis import clause_runtime, screen
from backend.app.config import CATEGORIES, LEVELS, ROOT

PACKET = ROOT/"reports/legal-review-sample.jsonl"
FORM = ROOT/"reports/legal-review-form.jsonl"
KEY = ROOT/"reports/legal-review-model-predictions.jsonl"


def rows(path):
    result = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if row["record_id"] in result:
            raise ValueError(f"Repeated ID {row['record_id']}")
        result[row["record_id"]] = row
    return result


def write(path, data):
    path.write_text("".join(json.dumps(row,ensure_ascii=False)+"\n" for row in data))


def prepare():
    os.environ.update(CLAUSE_MODEL_PATH="models/legalbert-clause-v3",RISK_MODEL_PATH="",LLM_PROVIDER="none")
    assert clause_runtime()["status"] == "loaded"
    forms, keys = [], []
    for row in rows(PACKET).values():
        primary = row["clause_text"]
        context = row.get("surrounding_context") or ""
        linked_start = len(primary) + 2
        clauses = [{"id":"C001","heading":"Provision","section":"1","text":primary,"start":0,
                    "end":len(primary),"page":None,"related":["C002"] if context else []}]
        if context:
            clauses.append({"id":"C002","heading":"Related terms","section":"2","text":context,
                            "start":linked_start,"end":linked_start+len(context),"page":None,"related":[]})
        doc = {"text":primary + ("\n\n" + context if context else ""),"warnings":[],"clauses":clauses}
        contract = row["contract_type"]
        role = "student" if contract in {
            "internship_agreement","internship_offer_letter","placement_agreement","training_agreement",
            "employment_bond","scholarship_agreement","research_ip_agreement"
        } else "freelancer"
        root = screen(doc,"review.txt",role,contract,"Unconfirmed")["clauses"][0]
        review = dict.fromkeys(("reviewer","reviewed_on","perspective","categories","severity","evidence",
                               "explanation","corrected_explanation","evidence_correctness","explanation_correctness",
                               "negotiation_quality","alternative_wording","applicable_jurisdiction",
                               "jurisdiction_applicability","missing_context","notes"))
        form = {key:row[key] for key in ("record_id","contract_type","data_origin","source_dataset","source_url","license")}
        form.update(clause_text=primary,linked_text=context,review=review)
        forms.append(form)

        excerpts = []
        for finding in root["findings"]:
            for span in (finding["evidence"],*finding.get("supporting_evidence",[])):
                for source, base, text in (("clause",0,primary),("linked",linked_start,context)):
                    start, end = span["start"]-base, span["end"]-base
                    if 0 <= start < end <= len(text):
                        excerpts.append({"source":source,"start":start,"end":end,"text":span["text"]})
                        break
        by_coords = {(x["source"],x["start"],x["end"]):x for x in excerpts}
        keys.append({"record_id":row["record_id"],"classifier":root["classifier"],"categories":root["classifier_categories"],
                     "severity":root["severity"],"perspective":role,"evidence":list(by_coords.values()),
                     "explanation":root["explanation"],"findings":[{k:f[k] for k in ("rule","severity","explanation","alternative")}
                                                                    for f in root["findings"]]})
    if len(forms) != 80:
        raise ValueError("The original review packet changed size.")
    write(FORM,forms)
    write(KEY,keys)
    print(f"Prepared {len(forms)} blank reviews and a separate model prediction key.")


def agreement(left, right, *, kappa=False):
    if not left:
        return {"items":0,"agreement":None}
    n = len(left)
    observed = sum(x==y for x,y in zip(left,right))/n
    result = {"items":n,"agreement":observed}
    if kappa:
        expected = sum(left.count(label)*right.count(label) for label in set(left+right))/(n*n)
        result["cohen_kappa"] = (observed-expected)/(1-expected) if expected < 1 else None
    return result


def score(primary, predicted, forms):
    paired = [(review,predicted[key],forms[key]) for key,review in primary.items() if key in predicted]
    severity = [(x["severity"],y["severity"]) for x,y,_ in paired if x["severity"] and y["severity"]]
    categories = [(set(x["categories"]),set(y["categories"])) for x,y,_ in paired
                  if x["categories"] is not None and y["categories"] is not None]
    expected, actual = [], []
    for x,y,form in paired:
        if x["evidence"] is not None and y["evidence"] is not None:
            for review, items in ((x,expected),(y,actual)):
                anchors = set()
                for span in review["evidence"]:
                    text = form[{"clause":"clause_text","linked":"linked_text"}[span["source"]]]
                    start, end = span["start"], span["end"]
                    if not 0 <= start < end <= len(text) or text[start:end] != span["text"]:
                        raise ValueError(f"Evidence phrase or offsets do not match {form['record_id']}.")
                    anchors.add((span["source"],start,end))
                items.append(anchors)
    quality = {}
    for name in ("evidence_correctness","explanation_correctness","negotiation_quality",
                 "jurisdiction_applicability"):
        ratings = [(x[name],y[name]) for x,y,_ in paired if x.get(name) and y.get(name)]
        quality[name] = {"review_a_ratings":dict(Counter(x[name] for x,_,_ in paired if x.get(name))),
                         "reviewer_agreement":agreement([x for x,_ in ratings],[y for _,y in ratings])}
    return {"paired_records":len(paired),
            "severity":agreement([x for x,_ in severity],[y for _,y in severity],kappa=True),
            "category":{**agreement([x for x,_ in categories],[y for _,y in categories]),
                        "mean_jaccard":sum(len(x&y)/len(x|y) if x|y else 1 for x,y in categories)/len(categories)
                                       if categories else None},
            "exact_evidence_set":agreement(expected,actual),
            "quality_ratings":quality}


def reviews(path, forms):
    data = {}
    for key,row in rows(path).items():
        if key not in forms:
            raise ValueError(f"Unknown record {key}.")
        review = row["review"]
        if not review["reviewer"] or not review["reviewed_on"]:
            continue
        if review["severity"] and review["severity"] not in LEVELS:
            raise ValueError(f"Unknown severity for {key}.")
        if review["categories"] is not None and not set(review["categories"]) <= set(CATEGORIES):
            raise ValueError(f"Unknown category for {key}.")
        data[key] = review
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command",required=True)
    commands.add_parser("prepare")
    comparison = commands.add_parser("score")
    comparison.add_argument("review_a",type=Path)
    comparison.add_argument("--review-b",type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    else:
        forms = rows(FORM)
        primary = reviews(args.review_a,forms)
        if not primary:
            parser.error("No completed reviews with reviewer and date.")
        result = {"review_a_vs_model":score(primary,rows(KEY),forms)}
        if args.review_b:
            second = reviews(args.review_b,forms)
            result["review_b_vs_model"] = score(second,rows(KEY),forms)
            result["reviewer_agreement"] = score(primary,second,forms)
        print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()

"""Prepare a blinded, provenance-labeled sample for independent review."""
import json
import random
from collections import Counter

from backend.app.config import LEVELS, ROOT, TYPES
from scripts.schema import read_rows

DATA = ROOT/"data"


def select(candidates, limit, seen, categories):
    pool = list(candidates)
    chosen = []
    while len(chosen) < limit:
        remaining = [row for row in pool if row["contract_id"] not in seen]
        if not remaining:
            break
        row = min(remaining, key=lambda r: sum(categories[k] for k in r["clause_category"]))
        chosen.append(row)
        seen.add(row["contract_id"])
        categories.update(row["clause_category"])
    return chosen


def main():
    rows = list(read_rows(DATA/"processed/sfcrd.jsonl"))
    random.Random(82).shuffle(rows)
    ndas = list(read_rows(DATA/"processed/nda-category-test.jsonl"))
    sample = []
    seen, categories = set(), Counter()
    for level in LEVELS:
        sample += select(
            (r for r in rows if r["data_origin"] == "synthetic" and r["split"] == "test" and r["risk_level"] == level),
            5, seen, categories,
        )
    template_count = len({r["contract_id"] for r in rows if r["data_origin"]=="public_template"})
    sample += select((r for r in rows if r["data_origin"] == "public_template"), template_count, seen, categories)
    for category in ("intellectual_property", "confidentiality"):
        sample += select((r for r in ndas if category in r["clause_category"]), 4, seen, categories)
    challenge = [json.loads(line) for line in (DATA/"evaluation/independent-wording.jsonl").read_text().splitlines()]
    extra = [r for r in challenge if r["risk"] == "Critical"]
    for level in (level for level in LEVELS if level != "Critical"):
        extra.append(next(r for r in challenge if r["risk"] == level))
    for row in extra:
        sample.append({"record_id": row["id"], "contract_id": row["id"], "contract_type": row["type"],
                       "clause_text": row["text"], "surrounding_context": row.get("context"),
                       "data_origin": "synthetic", "source_dataset": "independent_wording", "split": "challenge",
                       "related_clause_ids": [], "license": "Project-authored fictional text"})
    frozen = [json.loads(line) for line in (DATA/"evaluation/independent-risk-v3.jsonl").read_text().splitlines()]
    for row in frozen:
        sample.append({"record_id": row["id"], "contract_id": row["id"], "contract_type": (
                       "internship_agreement" if row["role"]=="student" else "freelance_service_agreement"),
                       "clause_text": row["text"], "surrounding_context": row["context"], "data_origin":"synthetic",
                       "source_dataset":"independent-risk-v3", "split":"frozen_challenge",
                       "related_clause_ids":["2"] if row["context"] else [], "license":"Project-authored fictional evaluation"})
    random.Random(29).shuffle(sample)
    fields = ("record_id", "contract_id", "contract_type", "clause_text", "surrounding_context", "related_clause_ids",
              "data_origin", "source_dataset", "source_url", "license", "jurisdiction", "split")
    output = ROOT/"reports/legal-review-sample.jsonl"
    with output.open("w") as stream:
        for row in sample:
            view = {key: row.get(key) for key in fields}
            view["contract_type_display_name"] = TYPES.get(row["contract_type"])
            view["review"] = {"status": "pending", "reviewer": None, "reviewed_on": None, "applicable_jurisdiction": None,
                              "perspective": None, "categories": None, "severity": None, "evidence_start": None,
                              "evidence_end": None, "context_needed": None, "notes": None}
            stream.write(json.dumps(view, ensure_ascii=False)+"\n")
    expected = 43 + template_count + len(frozen)
    assert len(sample) == expected, f"Expected {expected} review items, found {len(sample)}."
    print(f"Wrote {len(sample)} items with pending reviews to {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

"""Summarize cached benchmark units, native labels and current SFCRD mappings."""
import csv
import json
import zipfile
from collections import Counter, defaultdict

from scripts.download_datasets import DATA, save_json


def record(counts, row):
    for label in row["clause_category"]:
        counts["mapped_categories"][label] += 1
    labels = row["original_label"]
    counts["original_labels"].update(labels if isinstance(labels,list) else [labels or "Unlabeled"])
    counts["splits"][row["split"]] += 1
    counts["mapped_rows"] += bool(row["clause_category"])


def main():
    manifest=json.loads((DATA/"manifests/benchmarks.json").read_text())
    report={}
    for dataset in manifest:
        key=dataset["id"]
        counts=report[key]={"source":dataset["source_url"],"license":dataset["license"],
                            "raw_units":dataset["records"],"mapped_rows":0,
                            "splits":Counter(),"mapped_categories":Counter(),"original_labels":Counter()}
        projected=DATA/"processed/benchmarks"/f"{key}.jsonl"
        if projected.exists():
            with projected.open() as stream:
                for line in stream:
                    record(counts,json.loads(line))
        elif key=="contract_nli":
            with zipfile.ZipFile(DATA/"public_datasets/contract_nli/release.zip") as archive:
                for split in ("train","dev","test"):
                    payload=json.loads(archive.read(f"contract-nli/{split}.json"))
                    counts["splits"][split]=len(payload["documents"])
                    counts["hypotheses"]=len(payload["labels"])
                    for doc in payload["documents"]:
                        counts["original_labels"].update(row["choice"] for row in doc["annotation_sets"][0]["annotations"].values())
        elif key=="legalbench_contract_qa":
            for split in ("train","test"):
                path=DATA/"public_datasets"/key/f"{split}.tsv"
                with path.open(newline="") as stream:
                    for row in csv.DictReader(stream,delimiter="\t"):
                        counts["splits"][split]+=1
                        counts["original_labels"][row["answer"]]+=1
        counts["projected_units"]=sum(counts["splits"].values())
    save_json(DATA/"manifests/benchmark-audit.json",report)
    print({name:(row["raw_units"],row["projected_units"],len(row["original_labels"])) for name,row in report.items()})


if __name__=="__main__":
    main()

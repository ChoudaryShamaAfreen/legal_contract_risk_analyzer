"""Fetch pinned benchmark artifacts and inspect their actual schemas and counts."""
import argparse
import csv
import hashlib
import json
import os
import shutil
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from backend.app.config import ROOT

DATA = ROOT / "data"
SPLITS = ("train", "validation", "test")
LEX_REV = "c23fdff1a6bf74e0e1a71cb86f1e781d37da888c"
CUAD_REV = "a3c393f5d103fd0c516374e4fdff676c8176dcb1"
LEGALBENCH_REV = "daec8237410aa23e3faf4bc41ad8b3a7e1696826"
BENCHMARKS = {
    "cuad": ("The Atticus Project", "CC BY 4.0", "https://huggingface.co/datasets/theatticusproject/cuad",
             {"release.json": f"https://huggingface.co/datasets/theatticusproject/cuad/resolve/{CUAD_REV}/CUAD_v1/CUAD_v1.json"}),
    **{key: ("LexGLUE / CoastalCPH", "CC BY 4.0 repository tag; review underlying terms before redistribution",
             "https://huggingface.co/datasets/coastalcph/lex_glue",
             {f"{split}.parquet": f"https://huggingface.co/datasets/coastalcph/lex_glue/resolve/{LEX_REV}/{key}/{split}-00000-of-00001.parquet"
              for split in SPLITS}) for key in ("ledgar", "unfair_tos")},
    "contract_nli": ("Hitachi America / Stanford NLP", "CC BY 4.0 and publisher download terms",
                     "https://stanfordnlp.github.io/contract-nli/",
                     {"release.zip": "https://stanfordnlp.github.io/contract-nli/resources/contract-nli.zip"}),
    "legalbench_contract_qa": ("Stanford Hazy Research", "CC BY 4.0 for contract_qa task",
                              "https://hazyresearch.stanford.edu/legalbench/tasks/contract_qa.html",
                              {f"{split}.tsv": f"https://huggingface.co/datasets/nguha/legalbench/resolve/{LEGALBENCH_REV}/data/contract_qa/{split}.tsv"
                               for split in ("train", "test")}),
}


def fetch(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    sidecar = target.with_suffix(target.suffix + ".metadata.json")
    if target.exists() and sidecar.exists():
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        if metadata["source_url"] == url and metadata["sha256"] == file_hash(target):
            return metadata
    temp = target.with_suffix(target.suffix + ".part")
    try:
        request = urllib.request.Request(url, headers={"User-Agent":"ContractGuardAI academic research/1.0"})
        with urllib.request.urlopen(request, timeout=35) as response, temp.open("wb") as out:
            shutil.copyfileobj(response, out)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    metadata = {"source_url":url, "downloaded_at":datetime.now(timezone.utc).isoformat(),
                "sha256":file_hash(target), "bytes":target.stat().st_size}
    save_json(sidecar, metadata)
    return metadata


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".part")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, path)


def inspect(key, path):
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq
        table = pq.ParquetFile(path)
        return {"unit": "provisions" if key == "ledgar" else "sentences", "records": table.metadata.num_rows,
                "schema": {f.name: str(f.type) for f in table.schema_arrow}}
    if path.suffix == ".tsv":
        with path.open(encoding="utf-8", newline="") as file:
            rows = csv.DictReader(file, delimiter="\t")
            return {"unit":"examples","records":sum(1 for _ in rows),"schema":rows.fieldnames}
    if key == "contract_nli":
        with zipfile.ZipFile(path) as archive:
            splits = {}
            for name in archive.namelist():
                if Path(name).stem in {"train","dev","test"} and name.endswith(".json"):
                    data = json.loads(archive.read(name))
                    splits[Path(name).stem] = len(data["documents"])
            if not splits:
                raise ValueError("No official split files were found in the archive.")
            return {"unit":"NDA documents","records":sum(splits.values()),"splits":splits,
                    "schema":["labels","documents","spans","annotation_sets"]}
    data = json.loads(path.read_text(encoding="utf-8"))["data"]
    questions = [q for doc in data for paragraph in doc["paragraphs"] for q in paragraph["qas"]]
    return {"unit":"question records","records":len(questions),"documents":len(data),
            "positive_spans":sum(len(q["answers"]) for q in questions),
            "schema":["title","paragraphs","context","qas","answers","answer_start"]}


def acquire_benchmark(key, accepted_nli):
    org, license_name, url, files = BENCHMARKS[key]
    result = {"id":key,"title":key,"organization":org,"source_url":url,"license":license_name,
              "data_origin":"real_public","jurisdiction":None,"files":[],"records":0,"status":"downloaded"}
    if key == "contract_nli" and not accepted_nli:
        return {**result,"status":"terms_require_acceptance",
                "reason":"Read publisher terms and rerun with --accept-contract-nli-terms if you accept."}
    for name, file_url in files.items():
        path = DATA / "public_datasets" / key / name
        artifact = {"file":str(path.relative_to(ROOT)),"source_url":file_url}
        try:
            artifact.update(fetch(file_url, path))
            artifact.update(inspect(key, path), status="inspected")
            result["records"] += artifact["records"]
        except Exception as error:
            artifact.update(status="failed", reason=f"{type(error).__name__}: {error}")
            result["status"] = "partial" if result["records"] else "failed"
        result["files"].append(artifact)
    if result["records"] and result["status"] == "failed":
        result["status"] = "partial"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accept-contract-nli-terms", action="store_true", help="Accept the terms at the publisher download page.")
    parser.add_argument("--only", action="append", choices=BENCHMARKS)
    args = parser.parse_args()
    path = DATA / "manifests/benchmarks.json"
    previous = {r["id"]:r for r in json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {}
    keys = [k for k in (args.only or BENCHMARKS)
            if not (k == "contract_nli" and previous.get(k, {}).get("records") and not args.accept_contract_nli_terms)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in pool.map(lambda key: acquire_benchmark(key, args.accept_contract_nli_terms), keys):
            previous[row["id"]] = row
            print(row["id"], row["status"], row["records"])
    save_json(path, [previous[k] for k in BENCHMARKS if k in previous])


if __name__ == "__main__":
    main()

"""Build SFCRD and separate benchmark projections with original labels."""
import argparse
import csv
import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from backend.app.config import CATEGORIES
from scripts.collect_contracts import extract_template
from scripts.download_datasets import BENCHMARKS, DATA, SPLITS, save_json
from scripts.schema import ClauseRecord, canonical, fingerprint

LEDGAR = {
    "Amendments":"contract_modification","Modifications":"contract_modification","Arbitration":"dispute_resolution",
    "Consent To Jurisdiction":"dispute_resolution","Governing Laws":"dispute_resolution","Jurisdictions":"dispute_resolution",
    "Submission To Jurisdiction":"dispute_resolution","Venues":"dispute_resolution","Confidentiality":"confidentiality",
    "Base Salary":"compensation_and_stipend","Indemnifications":"indemnification","Indemnity":"indemnification",
    "Intellectual Property":"intellectual_property","Payments":"payment_terms","Fees":"payment_terms","Terminations":"termination",
}
UNFAIR = {"Limitation of liability":"liability","Unilateral termination":"termination","Unilateral change":"contract_modification",
          "Choice of law":"dispute_resolution","Jurisdiction":"dispute_resolution","Arbitration":"dispute_resolution"}
CUAD = {"Cap On Liability":"liability","Uncapped Liability":"liability","Liquidated Damages":"liability",
        "Non-Compete":"non_compete","Exclusivity":"exclusivity","Governing Law":"dispute_resolution",
        "Termination For Convenience":"termination","Renewal Term":"automatic_renewal","Notice Period To Terminate Renewal":"automatic_renewal",
        "Ip Ownership Assignment":"intellectual_property","Joint Ip Ownership":"intellectual_property",
        "License Grant":"intellectual_property"}


def save_rows(path, rows, complete=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".jsonl.part")
    with temp.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    temp.replace(path)
    if complete and rows:
        with path.with_suffix(".csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(ClauseRecord.model_fields))
            writer.writeheader()
            writer.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in row.items()} for row in rows)
        parquet_rows = [{**row,"original_label":([row["original_label"]] if isinstance(row["original_label"],str)
                                                  else row["original_label"])} for row in rows]
        pq.write_table(pa.Table.from_pylist(parquet_rows), path.with_suffix(".parquet"))


def grams(text):
    words = canonical(text).split()
    return set(zip(words, words[1:], words[2:]))


def deduplicate(rows, similarity=.88, *, retained=(), blocked=()):
    seen = {fingerprint(row["clause_text"]) for row in blocked}
    gram_sets = []
    index = defaultdict(set)
    output = []
    order = {"train":0,"validation":1,"test":2,"unassigned":3}
    # Preserve legacy records with stable IDs and screen new records against them.
    for row in [*retained,*sorted(rows,key=lambda r:order[r["split"]])]:
        key = fingerprint(row["clause_text"])
        if key in seen:
            continue
        tokens = grams(row["clause_text"])
        candidates = set().union(*(index[token] for token in tokens)) if tokens else set()
        if any(min(len(tokens),len(gram_sets[i])) / max(len(tokens),len(gram_sets[i])) >= similarity and
               len(tokens & gram_sets[i]) / len(tokens | gram_sets[i]) >= similarity for i in candidates):
            continue
        seen.add(key)
        for token in tokens:
            index[token].add(len(gram_sets))
        gram_sets.append(tokens)
        output.append(row)
    return sorted(output,key=lambda row:row["record_id"])


def benchmark_record(key, identifier, contract, split, text, labels, category, **extras):
    return ClauseRecord(record_id=identifier,contract_id=contract,contract_type="other",clause_id=identifier,
                        clause_heading=" / ".join(labels) if isinstance(labels,list) else labels,
                        clause_text=text,clause_category=category,source_dataset=key,
                        source_url=BENCHMARKS[key][2],license=BENCHMARKS[key][1],original_label=labels,
                        annotation_method="original_dataset_labels_mapped",data_origin="real_public",
                        reviewer_status="unreviewed",source_family=key,split=split,**extras).model_dump()


def project_benchmarks():
    counts = {}
    for key, mapping in (("ledgar",LEDGAR),("unfair_tos",UNFAIR)):
        projected = []
        for split in SPLITS:
            path = DATA / "public_datasets" / key / f"{split}.parquet"
            if not path.exists():
                continue
            table = pq.read_table(path)
            fields = json.loads(table.schema.metadata[b"huggingface"])["info"]["features"]
            field = "label" if key == "ledgar" else "labels"
            if key == "ledgar":
                names = fields[field]["names"]
            else:
                metadata = fields[field]
                while "names" not in metadata:
                    metadata = metadata["feature"]
                names = metadata["names"]
            for i, item in enumerate(table.to_pylist()):
                if not item["text"].strip():
                    continue
                raw = item[field]
                labels = names[raw] if isinstance(raw,int) else [names[ix] for ix in raw]
                categories = sorted({mapping[k] for k in ([labels] if isinstance(labels,str) else labels) if k in mapping})
                identifier = f"{key}-{split}-{i}"
                projected.append(benchmark_record(key,identifier,identifier,split,item["text"],labels,categories))
        if projected:
            save_rows(DATA / "processed" / "benchmarks" / f"{key}.jsonl",projected)
            counts[key] = {"projected":len(projected),"mapped":sum(bool(r["clause_category"]) for r in projected)}
    path = DATA / "public_datasets/cuad/release.json"
    if path.exists():
        rows = []
        for i, doc in enumerate(json.loads(path.read_text())["data"]):
            for paragraph in doc["paragraphs"]:
                context = paragraph["context"]
                for question in paragraph["qas"]:
                    label = question["id"].rsplit("__",1)[-1]
                    for j, span in enumerate(question["answers"]):
                        text, start = span["text"], span["answer_start"]
                        if not text.strip() or context[start:start+len(text)] != text:
                            continue
                        rid = f'CUAD-{question["id"]}-{j}'
                        rows.append(benchmark_record("cuad",rid,f"CUAD-{i}","unassigned",text,label,
                                                     [CUAD[label]] if label in CUAD else [],
                                                     evidence_span=text,evidence_start=0,evidence_end=len(text),
                                                     surrounding_context=context[max(0,start-160):start+len(text)+160]))
        save_rows(DATA / "processed/benchmarks/cuad.jsonl", rows)
        counts["cuad"] = {"projected":len(rows),"mapped":sum(bool(r["clause_category"]) for r in rows)}
    return counts


def template_rows():
    path = DATA / "manifests/templates.json"
    if path.exists():
        for row in json.loads(path.read_text()):
            if row["status"] != "downloaded":
                continue
            file = DATA / row["file"]
            document = extract_template(file)
            for c in document["clauses"]:
                yield ClauseRecord(record_id=f'{row["id"]}-{c["id"]}',contract_id=row["id"],contract_type=row["contract_type"],
                                   clause_id=c["id"],clause_heading=c["heading"],clause_text=c["text"],
                                   related_clause_ids=c["related"],jurisdiction=row["jurisdiction"],source_url=row["source_url"],
                                   source_dataset=row["organization"],annotation_method="unannotated_template",
                                   data_origin="public_template",license=row["license"],reviewer_status="unreviewed",
                                   source_family=row["organization"],split="unassigned").model_dump()


def real_evaluation_cohort():
    path = DATA / "public_datasets/contract_nli/release.zip"
    if not path.exists():
        return []
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if Path(n).name == "test.json")
        cohort = json.loads(archive.read(name))["documents"]
    return [{"document_id":str(d["id"]),"contract_type":"nda","source":"ContractNLI","archive_member":name,
             "split":"test","data_origin":"real_public","document_type":d.get("document_type"),
             "source_url":d.get("url"),"title":d.get("file_name","").strip(),"jurisdiction":None,
             "organization":"Hitachi America / Stanford NLP","dataset_url":BENCHMARKS["contract_nli"][2],
             "sha256_text":hashlib.sha256(d["text"].encode()).hexdigest(),
             "downloaded_at":json.loads(path.with_suffix(".zip.metadata.json").read_text()).get("downloaded_at"),
             "extraction_status":"publisher_extracted","license":BENCHMARKS["contract_nli"][1],
             "risk_annotation":None} for d in cohort]


def coverage(rows, raw, benchmark_counts, cohort, nda_docs, nda_test):
    grouped = lambda key: dict(Counter(row[key] for row in rows))
    documents = synthetic_documents()
    categories = Counter(label for row in rows for label in row["clause_category"])
    return {"documents":dict(Counter(doc["data_origin"] for doc in documents) +
                             Counter({origin:len({row["contract_id"] for row in rows if row["data_origin"] == origin})
                                      for origin in ("public_template","real_public")})),
            "contract_documents_by_type":dict(Counter(doc["contract_type"] for doc in documents)
                    + Counter({kind:len({row["contract_id"] for row in rows if row["data_origin"]!="synthetic" and
                                        row["contract_type"]==kind}) for kind in {row["contract_type"] for row in rows}})),
            "real_nda_test_evidence_spans":len(nda_test),
            "real_nda_non_test_by_split":dict(Counter(row["split"] for row in nda_docs)),
            "clause_records":len(rows),"before_deduplication":len(raw),"duplicate_rows_removed":len(raw)-len(rows),
            "origin":grouped("data_origin"),"split":grouped("split"),"contract_types":grouped("contract_type"),
            "clause_categories":dict(categories),"unobserved_categories":sorted(set(CATEGORIES)-categories.keys()),
            "risk_levels":dict(Counter(r["risk_level"] or "Unlabeled" for r in rows)),
            "review_status":grouped("reviewer_status"),"benchmark_projections":benchmark_counts,
            "separate_real_nda_eval_documents":len(cohort),
            "limitations":["Risk labels are provisional synthetic annotations.",
                           "Template clauses have no risk or category annotation.",
                           "ContractNLI tests reasoning and evidence, with no severity labels.",
                           "Student contracts with explicit redistribution permission are scarce.",
                           "Synthetic case families are held apart by scenario, but share authored clause mechanisms.",
                           "The real target-domain cohort covers NDAs and supplies category and evidence annotations rather than severity."]}


def synthetic_documents():
    result = []
    for name in ("synthetic.json","expanded-synthetic.json"):
        path = DATA/"manifests"/name
        if path.exists():
            result.extend(json.loads(path.read_text()))
    return result


def main():
    from scripts.nda_corpus import project_ndas
    from scripts.schema import read_rows

    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-benchmarks",action="store_true")
    args=parser.parse_args()
    counts_path=DATA/"manifests/coverage.json"
    cached=json.loads(counts_path.read_text()).get("benchmark_projections",{}) if counts_path.exists() else {}
    projections=DATA/"processed/benchmarks"
    counts=(cached if not args.refresh_benchmarks and cached and all(
        (projections/f"{key}.jsonl").exists() for key in ("ledgar","unfair_tos","cuad")) else project_benchmarks())
    nda_docs,nda_rows,nda_test=project_ndas()
    templates=list(template_rows())
    legacy=read_rows(DATA/"synthetic/annotations.jsonl")+[
        row for row in templates if row["contract_id"] in {"common_paper_psa","common_paper_nda"}]
    expanded=DATA/"synthetic/expanded-annotations.jsonl"
    fresh=(read_rows(expanded) if expanded.exists() else []) + nda_rows + [
        row for row in templates if row["contract_id"] not in {"common_paper_psa","common_paper_nda"}]
    rows=deduplicate(fresh,retained=deduplicate(legacy),blocked=nda_test)
    used={row["contract_id"] for row in rows}
    nda_docs=[doc for doc in nda_docs if doc["contract_id"] in used]
    save_rows(DATA/"processed/sfcrd.jsonl",rows,complete=True)
    save_rows(DATA/"processed/nda-category-test.jsonl",nda_test)
    save_json(DATA/"manifests/real-nda-training.json",nda_docs)
    cohort=real_evaluation_cohort()
    save_json(DATA/"manifests/real-nda-evaluation.json",cohort)
    filings=[r for r in cohort if r["document_type"] in {"sec-text","sec-html"}]
    save_json(DATA/"real_contracts/manifest.json",filings)
    result=coverage(rows,legacy+fresh,counts,cohort,nda_docs,nda_test)
    result["held_out_sec_nda_documents"]=len(filings)
    save_json(counts_path,result)
    print(json.dumps({key:result[key] for key in ("documents","clause_records","origin","split","risk_levels",
                                                    "real_nda_test_evidence_spans")},indent=2))


if __name__=="__main__":
    main()

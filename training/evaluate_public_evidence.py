"""Audit extractive evidence against publisher spans on held-out public documents."""
import json
import re
import zipfile
from collections import defaultdict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from backend.app.config import ROOT
from backend.app.retrieval import ranked
from scripts.download_datasets import DATA, save_json
from scripts.preprocess_datasets import CUAD
from scripts.schema import read_rows
from training.common import cuad_training_contract
from training.evaluate_reliability import evidence_metrics

FOCUS = {"Cap On Liability","Uncapped Liability","Ip Ownership Assignment","Non-Compete","Termination For Convenience"}
SENTENCE = re.compile(r"\S[^\n]{2,270}?(?:[.;](?=\s)|(?=\n|$)|(?<=\S)(?=\s.{240}))")


def candidates(text):
    return [{"id":str(i),"text":match[0],"start":match.start(),"end":match.end()}
            for i,match in enumerate(SENTENCE.finditer(text)) if len(match[0].split())>=4]


def choose(question, items, similarity):
    values = {item["id"]:score for item,score,_ in ranked(question,items,len(items),semantic=False)}
    if not values and similarity is None:
        return []
    scored = [(item,max(0.,values.get(item["id"],0.))/max(1.,max(values.values(),default=0.)) +
               (similarity[index] * .7 if similarity is not None else 0))
              for index,item in enumerate(items)]
    if not scored:
        return []
    top, score = max(scored,key=lambda pair:pair[1])
    return [(top["start"],top["end"])] if score>.08 else []


def cuad():
    references=defaultdict(list)
    for row in read_rows(DATA/"processed/benchmarks/cuad.jsonl"):
        if row["original_label"] in FOCUS and cuad_training_contract(row["contract_id"]):
            references[row["original_label"]].append(row["clause_text"])
    vectorizer=TfidfVectorizer(ngram_range=(1,2),min_df=2,sublinear_tf=True,max_features=35000)
    vectorizer.fit([text for group in references.values() for text in group])
    prototypes={key:vectorizer.transform(texts) for key,texts in references.items()}
    counts=defaultdict(int)
    results=defaultdict(list)
    raw=json.loads((DATA/"public_datasets/cuad/release.json").read_text())
    for index, document in enumerate(raw["data"]):
        if cuad_training_contract(f"CUAD-{index}"):
            continue
        for paragraph in document["paragraphs"]:
            text=paragraph["context"]
            valid = [q for q in paragraph["qas"] if q["id"].split("__")[-1] in FOCUS and q["answers"]]
            if not valid:
                continue
            items=candidates(text)
            if not items:
                continue
            embedded=vectorizer.transform([r["text"] for r in items])
            for question in valid:
                label=question["id"].split("__")[-1]
                if counts[label]>=10:
                    continue
                gold=[]
                for span in question["answers"]:
                    start=span["answer_start"]
                    end=start+len(span["text"])
                    if text[start:end]==span["text"]:
                        gold.append((start,end))
                if not gold:
                    continue
                similarities=np.asarray((embedded @ prototypes[label].T).max(axis=1).toarray()).ravel()
                results["lexical"].append((text,gold,choose(question["question"],items,None)))
                results["cuad_example_assisted"].append((text,gold,choose(question["question"],items,similarities)))
                counts[label]+=1
    return {"questions":dict(counts),"metrics":{key:evidence_metrics(rows) for key,rows in results.items()}}


def contract_nli():
    with zipfile.ZipFile(DATA/"public_datasets/contract_nli/release.zip") as release:
        source=json.loads(release.read("contract-nli/test.json"))
    examples=[]
    for document in source["documents"]:
        text=document["text"]
        items=[{"id":str(i),"text":text[start:end],"start":start,"end":end}
               for i,(start,end) in enumerate(document["spans"])]
        for key,annotation in document["annotation_sets"][0]["annotations"].items():
            if annotation["spans"]:
                gold=[document["spans"][i] for i in annotation["spans"]]
                spans=choose(source["labels"][key]["hypothesis"],items,None)
                examples.append((text,gold,spans))
    return {"documents":len(source["documents"]),"hypotheses":len(examples),"metrics":evidence_metrics(examples)}


if __name__=="__main__":
    results={"cuad":cuad(),"contract_nli":contract_nli(),
             "scope":"Published evidence localization on public commercial contracts. The comparison does not score student contract risk."}
    save_json(ROOT/"reports/public-evidence-v3.json",results)
    print("CUAD",results["cuad"]["questions"],{k:round(v["token"]["f1"],3) for k,v in results["cuad"]["metrics"].items()})
    print("ContractNLI",results["contract_nli"]["hypotheses"],round(results["contract_nli"]["metrics"]["token"]["f1"],3))

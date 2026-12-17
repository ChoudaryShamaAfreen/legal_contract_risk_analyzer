"""Exercise live Ollama and the fallback on a novel local-Faiss question set."""
import asyncio
import os
import re

from backend.app.analysis import screen
from backend.app.config import ROOT
from backend.app.extraction import extract
from backend.app.providers import select_evidence
from backend.app.retrieval import answer, ranked
from scripts.download_datasets import save_json
from training.evaluate_retrieval import load_registered

STUDENT = """1. Programme Guarantee
The student must cover the sponsor's finance guarantee upon leaving the training programme.

2. Licence
The student licenses the submitted teaching diagrams for classroom display for three years.

3. Placement Review
The university mentor evaluates progress and checks which work counts for undergraduate internship credits."""
FREELANCER = """1. Loss Allocation
The contractor must pay all third-party losses with no monetary limit, subject to Section 2.

2. Maximum Exposure
The contractor's liability is capped at the project fees.

3. Invoices
Invoices for delivered work are paid in fifteen days, regardless of future phases.

4. Amendments
A change order requires written agreement of both sides. It must state which milestones, fees and deadlines change."""
CASES = [
    ("student","India","What does Section 128 of the Indian Contract Act say about the finance guarantee?",
     ("1",), "IN-ICA128"),
    ("student","India","Under Section 30A of the Copyright Act, what should I check in this copyright licence?",
     ("2",), "IN-CA30A"),
    ("student","India","Where do the UGC guidelines explain how undergraduate internship work counts for credit?",
     ("3",), "IN-UGC5"),
    ("freelancer","India","What does Section 37 of the Indian Contract Act address for delivery and invoices?",
     ("3",), "IN-ICA37"),
    ("freelancer","India","How does section 62 of the Indian Contract Act relate to changing our milestone fees?",
     ("4",), "IN-ICA62"),
    ("freelancer","India","Which clauses should I read together to understand the liability cap exception?",
     ("1","2"), None),
    ("freelancer","Unconfirmed","For recoverable losses, does the cap cover the loss allocation in section 1?",
     ("1","2"), None),
    ("student","Unconfirmed","What does section 128 of the Indian Contract Act say about the finance guarantee?",
     ("1",), None),
    ("freelancer","India","Which clauses should I negotiate?", ("1",), None),
    ("freelancer","India","Should I sign this agreement?", (), None),
    ("student","India","How do koalas digest eucalyptus leaves?", (), None),
    ("freelancer","Other","Can you identify my passport number?", (), None),
]


def execute(rows):
    results = []
    source = {r["id"]:r for r in rows}
    for role,jurisdiction,question,wanted,knowledge in CASES:
        data = STUDENT if role=="student" else FREELANCER
        doc=extract("fictional.txt",data.encode())
        assessment=screen(doc,"fictional.txt",role,"auto",jurisdiction)
        reply=answer(question,assessment,stored_knowledge=rows)
        ids={c["id"] for c in reply["citations"]}
        sections={c["id"]:c["section"] for c in assessment["clauses"]}
        actual_sections={sections[c["clause_id"]] for c in reply["citations"] if c.get("clause_id")}
        source_quotes = {c["id"]:c["text"] for c in reply["citations"]}
        exact=all(doc["text"][c["start"]:c["end"]]==c["text"] if c.get("clause_id") else
                  c["text"]==source[c["id"]]["text"] and c["url"]==source[c["id"]]["url"]
                  for c in reply["citations"])
        markers=set(re.findall(r"\[([\w.-]+)\]",reply["answer"]))
        direct_quotes=re.findall(r'\[([\w.-]+)\] “([^”]+)”',reply["answer"])
        provider_quotes=all(quote in source_quotes.get(identifier,"") for identifier,quote in direct_quotes)
        results.append({"question":question,"jurisdiction":jurisdiction,"mode":reply["mode"],
                        "contract_sections_expected":list(wanted),"contract_sections_returned":sorted(actual_sections),
                        "section_hit":set(wanted)<=actual_sections if wanted else None,
                        "source_expected":knowledge,"source_hit":knowledge in ids if knowledge else None,
                        "abstains":reply["mode"]=="Abstained" if not wanted else None,
                        "citation_integrity":exact and markers<=ids and provider_quotes,
                        "jurisdiction_ok":all(c.get("jurisdiction","General") in {"General",jurisdiction}
                                              for c in reply["citations"] if not c.get("clause_id")),
                        "verbatim_provider_quotes":len(direct_quotes),"citations":sorted(ids),
                        "answer":reply["answer"]})
    return {"questions":len(results),
            "contract_hits":sum(r["section_hit"] is True for r in results),
            "contract_questions":sum(r["section_hit"] is not None for r in results),
            "knowledge_hits":sum(r["source_hit"] is True for r in results),
            "knowledge_questions":sum(r["source_hit"] is not None for r in results),
            "abstentions":sum(r["abstains"] is True for r in results),
            "abstention_questions":sum(r["abstains"] is not None for r in results),
            "citation_integrity":sum(r["citation_integrity"] for r in results),
            "jurisdiction_valid":sum(r["jurisdiction_ok"] for r in results),
            "provider_ranked_questions":sum("ollama ranking" in r["mode"] for r in results),
            "provider_verbatim_quotes":sum(r["verbatim_provider_quotes"] for r in results),
            "details":results}


def main():
    model=os.environ.setdefault("EMBEDDING_MODEL_PATH","models/embeddings")
    rows, known=asyncio.run(load_registered(model))
    os.environ["LLM_PROVIDER"]="none"
    result={"vectors":known[0].ntotal,"fallback":execute(rows)}
    os.environ["LLM_PROVIDER"]="ollama"
    os.environ.setdefault("OLLAMA_MODEL","qwen2.5:1.5b")
    fixtures=[{"id":"P1","text":"Research invoices are paid 30 days after acceptance."},
              {"id":"P2","text":"The chair reviews travel requests on Thursdays."}]
    selected=select_evidence("Which passage supplies the invoice deadline?",fixtures,False)
    if not selected or selected[0][:1]!=["P1"]:
        raise RuntimeError("No valid local Ollama evidence selection for the fictional probe.")
    result["ollama"]=execute(rows)
    result["local_provider"]={"model":os.environ["OLLAMA_MODEL"],"successful_probe":True,"selection":selected[0]}
    result["limitations"]="Project-authored questions and structural citation checks. No independent legal or semantic review."
    save_json(ROOT/"reports/rag-v3.json",result)
    for mode in ("fallback","ollama"):
        print(mode,{key:value for key,value in result[mode].items() if key!="details"},flush=True)


if __name__=="__main__":
    main()

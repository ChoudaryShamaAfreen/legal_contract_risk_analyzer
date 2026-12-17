"""Generate optional fictional scenario variations for human annotation review."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from backend.app.config import LEVELS, TYPES
from backend.app.providers import request_json
from scripts.download_datasets import DATA, save_json
from scripts.schema import ClauseRecord

POLICY = """Generate one complete, fictional English contract for research.
Use only placeholder party names and omit URLs, legal citations and real entities.
Use realistic differences in obligations. Include parties, definitions, scope, payment
or award terms, confidentiality, ownership, liability, indemnity, exit, dispute
process and signatures. Include fair terms, at least one one-sided term and one
exception or cross-reference. Return one JSON object with a clauses array. Each
item has heading, text, category (one taxonomy name), severity (one allowed label
or null), evidence (an exact contiguous substring for flagged provisions or null),
explanation and suggestion. Legal risk labels are provisional. Use no signing advice."""
MAX_CLAUSES = 25


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type",choices=TYPES,default="internship_agreement")
    parser.add_argument("--scenario",default="A fixed-term engagement with a cross-reference limiting a broad obligation.")
    parser.add_argument("--seed",type=int,default=27,help="Recorded scenario seed. External model sampling may vary.")
    parser.add_argument("--confirm-synthetic-only",action="store_true",help="Confirm the scenario contains fictional context only.")
    args=parser.parse_args()
    if not args.confirm_synthetic_only:
        parser.error("Confirm the scenario is synthetic before sending it to the configured model.")
    from backend.app.config import CATEGORIES
    payload={"type":TYPES[args.type],"scenario":args.scenario,"seed":args.seed,
             "taxonomy":list(CATEGORIES),"levels":list(LEVELS),"max_clauses":MAX_CLAUSES}
    provenance={"system":POLICY,"payload":payload,"provider":os.getenv("LLM_PROVIDER","none"),
                "openai_model":os.getenv("OPENAI_MODEL","gpt-4o-mini"),
                "gemini_model":os.getenv("GEMINI_MODEL","gemini-2.5-flash"),
                "ollama_model":os.getenv("OLLAMA_MODEL","llama3.2")}
    key=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest()[:14]
    directory=DATA/"synthetic/llm-review"
    directory.mkdir(exist_ok=True)
    target=directory/(key+".json")
    if target.exists():
        print(f"Existing generation {key} is ready for review.")
        return
    result=request_json(POLICY,payload,True)
    if not result:
        raise SystemExit("The configured provider did not return JSON. Use the deterministic generator or check provider configuration.")
    response,provider=result
    clauses=response.get("clauses",[])
    if not isinstance(clauses,list) or not 9<=len(clauses)<=MAX_CLAUSES:
        raise SystemExit("Generation did not return a complete set of clauses.")
    rows=[]
    for i,clause in enumerate(clauses,1):
        text=clause["text"]
        span=clause.get("evidence") or None
        start=text.find(span) if span else None
        row=ClauseRecord(record_id=f"LLM-{key}-{i:03}",contract_id=f"LLM-{key}",contract_type=args.type,
                         clause_id=f"CL_{i:03}",clause_heading=clause["heading"],clause_text=text,
                         clause_category=[clause["category"]],risk_level=clause.get("severity"),
                         evidence_span=span,evidence_start=start,evidence_end=start+len(span) if span else None,
                         plain_english_explanation=clause.get("explanation"),negotiation_suggestion=clause.get("suggestion"),
                         source_dataset="SFCRD",data_origin="synthetic",license="Provider output; review applicable terms",
                         annotation_method="provisional_llm",reviewer_status="unreviewed",
                         generation_template_id=f"llm-scenario-{key}",generation_seed=args.seed,
                         source_family=f"llm-scenario-{key}",split="unassigned")
        rows.append(row.model_dump())
    text=TYPES[args.type].upper()+"\n\n"+"\n\n".join(f'{i}. {r["clause_heading"]}\n{r["clause_text"]}' for i,r in enumerate(rows,1))
    save_json(target,{"generation":provenance,"provider":provider,"document":text,"rows":rows})
    print(f"Saved {len(rows)} provisional rows in {target.relative_to(DATA)}.")


if __name__=="__main__":
    main()

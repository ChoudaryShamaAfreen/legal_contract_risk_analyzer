"""Create target-domain fictional pilot documents from authored scenario mechanisms."""
from __future__ import annotations

import argparse
import hashlib
import json
import random

from backend.app.config import CATEGORIES, TYPES
from scripts.download_datasets import DATA, save_json
from scripts.expanded_scenarios import SCENARIOS
from scripts.expanded_terms import TERMS
from scripts.schema import ClauseRecord

STUDENT = {"internship_agreement","internship_offer_letter","training_agreement","employment_bond",
           "placement_agreement","scholarship_agreement","research_ip_agreement"}
COMMON = ("confidentiality","liability","indemnification","termination","dispute_resolution",
          "scope_of_work","contract_modification","data_privacy","other")
COMMERCIAL = ("payment_terms","intellectual_property","ownership_of_deliverables","refund_policy",
              "exclusivity","automatic_renewal","non_compete")
OPTIONS = {
    "nda": ("intellectual_property","non_compete","exclusivity","automatic_renewal"),
    "scholarship_agreement": ("scholarship_obligations","compensation_and_stipend","working_hours","refund_policy",
                              "intellectual_property","employment_bond"),
    "employment_bond": ("employment_bond","compensation_and_stipend","working_hours","non_compete","exclusivity"),
}
NOTES = {
    "Low": "The wording provides a stated boundary or mutually applicable process.",
    "Medium": "Check the limits or missing procedural details before accepting.",
    "High": "Review the one-sided obligation and negotiate a meaningful limit.",
    "Critical": "Escalate the stated uncapped financial exposure for independent review.",
    "Uncertain": "Resolve the cited section or conflicting term before reaching a view.",
}
CONTEXT = {
    "liability":"Total liability is limited to direct losses and may not exceed paid project fees.",
    "payment_terms":"Undisputed invoices remain payable on accepted completion, irrespective of the general schedule.",
    "intellectual_property":"Each side keeps its pre-existing tooling. Permissions to use submitted materials do not transfer ownership.",
    "ownership_of_deliverables":"Ownership in the identified final work passes only after the agreed price clears.",
    "termination":"Either side may terminate on written notice, preserving amounts already earned.",
}


def split_for(index):
    return "test" if index%6==4 else ("validation" if index%6==5 else "train")


def generate(seed, repetitions):
    rng = random.Random(seed)
    records, manifest = [], []
    output = DATA/"synthetic/expanded"
    output.mkdir(parents=True,exist_ok=True)
    for index,(kind,organisation,work,asset,exposure,programme) in enumerate(SCENARIOS):
        family = f"expanded-use-case-{index:02d}"
        split = split_for(index)
        role = "student" if kind in STUDENT else "freelancer"
        options = OPTIONS.get(kind,
            ("compensation_and_stipend","working_hours","intellectual_property","ownership_of_deliverables",
             "employment_bond","exclusivity","non_compete") if role=="student" else COMMERCIAL)
        if kind=="nda":
            base = tuple(c for c in COMMON if c!="scope_of_work") + options
        else:
            base = COMMON + options
        for repetition in range(repetitions):
            identifier = f"EXP-{index:02d}-{repetition:02d}"
            selected = list(base)
            rng.shuffle(selected)
            clauses = []
            for number,category in enumerate(selected,1):
                candidates = TERMS[category]
                rotation=(repetition+index+number)%len(candidates)
                severity,template=candidates[rotation]
                # Every referred section is present in the parent agreement.
                reference=len(selected)+number
                text=template.format(work=work,asset=asset,exposure=exposure,programme=programme,
                                     days=rng.choice([7,14,21,30]),ref=reference)
                clauses.append((category,severity,text,reference,rotation))
            references = {}
            for category,severity,text,reference,_ in clauses:
                if severity=="Uncertain":
                    if (reference+repetition)%3==0:
                        references[reference]="This section is reserved for the attachment to be agreed at signature."
                    else:
                        references[reference]=CONTEXT.get(category,
                            f"The parties must agree in writing before imposing additional obligations concerning {asset}.")
            heading = lambda cat: cat.replace("_"," ").title()
            lines=[f"{TYPES[kind].upper()}\nFictional scenario for annotation.\n",
                   f"Between the fictional {organisation} and the {role}. The engagement covers {work}."]
            for number,(category,_,text,_,_) in enumerate(clauses,1):
                lines.append(f"{number}. {heading(category)}\n{text}")
            for reference,text in sorted(references.items()):
                lines.append(f"{reference}. Additional Schedule\n{text}")
            full_text="\n\n".join(lines)+"\n"
            path=output/f"{identifier}.txt"
            if not path.exists() or path.read_text()!=full_text:
                path.write_text(full_text,encoding="utf-8")
            manifest.append({"contract_id":identifier,"contract_type":kind,"data_origin":"synthetic",
                "role":role,"file":str(path.relative_to(DATA)),"sha256":hashlib.sha256(full_text.encode()).hexdigest(),
                "split":split,"generation_template_id":family,"generation_seed":seed})
            for number,(category,severity,text,reference,variant) in enumerate(clauses,1):
                span=text if severity!="Low" else None
                # Context contains only related contract wording, never the expected label.
                records.append(ClauseRecord(
                    record_id=f"{identifier}-{number:02d}",contract_id=identifier,contract_type=kind,
                    clause_id=f"C{number:03d}",clause_heading=heading(category),clause_text=text,
                    surrounding_context=references.get(reference,""),
                    related_clause_ids=[f"C{reference:03d}"] if reference in references else [],
                    clause_category=[category],risk_level=severity,risk_type=category,
                    affected_party=role,evidence_span=span,evidence_start=0 if span else None,
                    evidence_end=len(span) if span else None,plain_english_explanation=NOTES[severity],
                    source_dataset="SFCRD expansion",license="Project-authored synthetic pilot",
                    annotation_method="authored_mechanism_provisional",data_origin="synthetic",
                    reviewer_status="automatically_annotated",generation_template_id=f"{category}-{variant}",
                    generation_seed=seed,source_family=family,split=split,
                ).model_dump())
    return manifest, records


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=81)
    parser.add_argument("--repetitions",type=int,default=8)
    args=parser.parse_args()
    manifest,rows=generate(args.seed,args.repetitions)
    save_json(DATA/"manifests/expanded-synthetic.json",manifest)
    path=DATA/"synthetic/expanded-annotations.jsonl"
    with path.with_suffix(".part").open("w") as stream:
        for row in rows:
            stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    path.with_suffix(".part").replace(path)
    print(f"{len(manifest)} fictional agreements, {len(rows)} pre-dedup clauses.")


if __name__=="__main__":
    main()

"""Compose clause explanations with a closed vocabulary of checked claims."""
from typing import Literal

from pydantic import ConfigDict, create_model

from .providers import compose_clause_explanation
from .retrieval import ranked

GUIDANCE_TOPICS = {
    "contract_modification":{"IN-ICA62"}, "termination":{"IN-ICA73","IN-ICA74"},
    "non_compete":{"IN-ICA27"}, "payment_terms":{"IN-ICA29"},
    "intellectual_property":{"IN-CA17","IN-CA18","IN-CA19"},
    "indemnification":{"IN-ICA124","IN-ICA125"}, "liability":{"IN-ICA73","IN-ICA124","IN-ICA125"},
}


def evidence_for(analysis, clause, finding, by_id):
    spans = [{**finding["evidence"],"clause_id":clause["id"]}, *finding.get("supporting_evidence", [])]
    verified = []
    for span in spans:
        owner = by_id.get(span["clause_id"])
        start, end = span["start"],span["end"]
        if not owner or not owner["start"] <= start < end <= owner["end"] or analysis["text"][start:end] != span["text"]:
            return []
        if span not in verified:
            verified.append(span)
    return verified


def explain_clause(analysis, clause, sources):
    by_id = {c["id"]:c for c in analysis["clauses"]}
    related = set(clause["related"])
    packets, choices, source_lists = [], [], []
    for index, finding in enumerate(clause["findings"], 1):
        evidence = evidence_for(analysis,clause,finding,by_id)
        if not evidence:
            return []
        related.update(span["clause_id"] for span in evidence if span["clause_id"] != clause["id"])
        topic = finding["category"]
        eligible = [s for s in sources if s.get("jurisdiction") == analysis["jurisdiction"]
                    and s.get("annotation_status") == "source_checked"
                    and s.get("id") in GUIDANCE_TOPICS.get(topic,set())
                    and s.get("url","").startswith("https://")]
        guidance = [
            {key:value for key,value in row.items()
             if key in {"id","title","section","url","text","jurisdiction","annotation_status"}}
            for row,_,_ in ranked(finding.get("title") or topic,eligible,1,semantic=False)
        ]
        fact = finding["explanation"]
        impact = finding["consequence"]
        candidates = {"meaning":f"{fact} {impact}"}
        if impact != fact:
            candidates["impact"] = f"{impact} {fact}"
        choices.append(candidates)
        source_lists.append(guidance)
        packets.append({"id":f"f{index}","rule":finding["rule"],"severity":finding["severity"],
                        "evidence":evidence,"leads":candidates,"financial":finding.get("financial_exposure",[]),
                        "negotiation":finding["suggestion"],"replacement":finding["alternative"],
                        "source_library":guidance})
    options = create_model("ClauseChoices", __config__=ConfigDict(extra="forbid"), **{
        f"f{i}":(Literal[tuple(leads)],...) for i,leads in enumerate(choices,1)
    })
    output = create_model("ClauseExplanation", __config__=ConfigDict(extra="forbid"), choices=(options,...))
    payload = {key:analysis[key] for key in ("role","contract_type","jurisdiction")}
    payload.update(clause={key:clause.get(key) for key in ("heading","section","text","categories","terms")},
                   related=[{key:by_id[id].get(key) for key in ("id","heading","section","text","terms")}
                            for id in sorted(related) if id in by_id],
                   findings=packets)
    if len(clause["text"]) > 8000 or sum(len(item["text"]) for item in payload["related"]) > 8000:
        return []
    result = compose_clause_explanation(payload,output)
    if not result:
        return []
    draft, model = result
    return [{"explanation":leads[getattr(draft.choices,f"f{i}")],"provenance":"ollama",
             "explanation_model":model,"legal_sources":guidance}
            for i,(leads,guidance) in enumerate(zip(choices,source_lists),1)]

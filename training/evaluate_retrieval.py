"""Compare legal retrieval on a fixed query set and verify citation integrity."""
import asyncio
import json
import os
import re

from backend.app.analysis import screen
from backend.app.config import ROOT
from backend.app.db import connect
from backend.app.extraction import extract
from backend.app.knowledge_index import registered_index
from backend.app.retrieval import answer, ranked, sources
from scripts.download_datasets import save_json
from training.evaluate_models import QUESTIONS, evaluate_legalbench, evaluate_nli

ORIGINAL_IDS = {
    "G-payment", "G-liability", "G-ip", "G-exit", "G-nda", "G-scope", "G-disputes",
    "IN-ICA73", "IN-ICA74", "IN-CA19", "IN-ACA7", "IN-SRA20",
}
KNOWLEDGE_QUESTIONS = [
    ("India", "What does section 74 of the Indian Contract Act say about an exit penalty?", "IN-ICA74"),
    ("India", "What should a signed copyright assignment under section 19 specify?", "IN-CA19"),
    ("India", "What does section 7 of the Arbitration and Conciliation Act require in writing?", "IN-ACA7"),
    ("India", "Section 20 of the Specific Relief Act on arranging replacement performance", "IN-SRA20"),
    ("India", "What does section 27 of the Indian Contract Act say about a restraint on my trade?", "IN-ICA27"),
    ("India", "Can one side alter a contract? How does section 62 of the Indian Contract Act address alteration?", "IN-ICA62"),
    ("India", "What does section 29 of the Indian Contract Act say about uncertain promises?", "IN-ICA29"),
    ("India", "What does section 125 of the Indian Contract Act cover if an indemnity holder is sued?", "IN-ICA125"),
    ("India", "Who first owns the copyright under section 17 when someone commissions work?", "IN-CA17"),
    ("India", "What authorship rights does section 57 of the Copyright Act cover after an assignment?", "IN-CA57"),
    ("India", "Under section 20 of the Arbitration Act, who sets the seat if the parties did not agree?", "IN-ACA20"),
    ("India", "What does section 12 of the Arbitration Act say about impartiality and disclosure?", "IN-ACA12"),
    ("India", "How does the Apprentices Act section 13 address a statutory apprentice's stipend?", "IN-AA13"),
    ("India", "Where does the AICTE internship policy describe a synopsis agreed with my mentor and supervisor?", "IN-AICTE9.3"),
    ("India", "Where do the UGC guidelines describe undergraduate internship credits and duration?", "IN-UGC5"),
    ("India", "What does section 14 of the Specific Relief Act say about personal qualifications?", "IN-SRA14"),
    ("General", "What should I check in a scholarship clawback or repayment formula?", "G-scholarship"),
    ("General", "How should I handle contradictory terms between a schedule and the contract?", "G-conflict"),
    ("General", "What is background IP and what can I reuse in my portfolio?", "G-background"),
    ("General", "How can I check the renewal interval and when to give notice?", "G-renewal"),
    ("General", "How do the Common Paper independent contractor terms handle a statement of work?", "T-CONTRACTOR"),
    ("General", "How do Common Paper design partnership terms handle rights to pilot feedback?", "T-DESIGN"),
]


def knowledge_evaluation(rows, semantic, known=None):
    details = []
    for jurisdiction, question, wanted in KNOWLEDGE_QUESTIONS:
        scoped = [row for row in rows if row["jurisdiction"] in {"General", jurisdiction}]
        hits = [row["id"] for row, _, _ in ranked(question, scoped, 3, semantic=semantic, known=known)]
        if set(hits) - {row["id"] for row in scoped}:
            raise ValueError("Retrieved a citation outside the jurisdiction scope.")
        details.append({"question": question, "jurisdiction": jurisdiction, "expected": wanted, "hits": hits})
    n = len(details)
    return {"queries": n,
            "source_coverage": sum(q["expected"] in {row["id"] for row in rows} for q in details)/n,
            "hit_at_1": sum(q["expected"] in q["hits"][:1] for q in details)/n,
            "hit_at_3": sum(q["expected"] in q["hits"] for q in details)/n,
            "details": details}


def assistant_evaluation(rows):
    reference = {r["id"]: r for r in rows}
    details = []
    exact = citations = 0
    for name, question, heading, wanted in QUESTIONS + [
        ("freelance-risky.txt", "What does section 124 of the Indian Contract Act say about indemnity?", "Liability", "IN-ICA124"),
        ("internship-risky.txt", "What does the Apprentices Act section 13 say about stipend?", "Stipend", "IN-AA13"),
    ]:
        path = ROOT/"sample_contracts"/name
        jurisdiction = "India" if wanted.startswith("IN-") else "Unconfirmed"
        role = "student" if name.startswith("internship") else "freelancer"
        analysis = screen(extract(name, path.read_bytes()), name, role, "auto", jurisdiction)
        reply = answer(question, analysis, stored_knowledge=rows)
        returned = reply["citations"]
        ids = {c["id"] for c in returned}
        for item in returned:
            if item.get("clause_id"):
                valid = analysis["text"][item["start"]:item["end"]] == item["text"]
            else:
                original = reference[item["id"]]
                valid = original["jurisdiction"] in {"General", jurisdiction} and all(
                    item.get(key) == original.get(key)
                    for key in ("text", "title", "jurisdiction", "section", "url", "source_date")
                )
            exact += valid
            citations += 1
        markers = re.findall(r"\[([\w.-]+)\]", reply["answer"])
        details.append({"question": question, "sample": name, "mode": reply["mode"], "citations": sorted(ids),
                        "contract_hit": any(c["title"] == heading for c in returned),
                        "knowledge_hit": wanted in ids, "resolvable_markers": bool(markers) and set(markers) <= ids})
    n = len(details)
    return {"queries": n, "contract_hit_at_2": sum(q["contract_hit"] for q in details)/n,
            "knowledge_hit_at_2": sum(q["knowledge_hit"] for q in details)/n,
            "citation_integrity": exact/max(citations, 1), "citations_checked": citations,
            "marker_alignment": sum(q["resolvable_markers"] for q in details)/n, "details": details}


async def load_registered(model_path):
    async with connect() as service:
        rows = await service.db.legal_knowledge.find({}).sort("_id").to_list()
    provenance = {row["id"]: row for row in sources()}
    if len(rows) != len(provenance) or any(
        any(row.get(key) != value for key, value in provenance[row["id"]].items()) for row in rows
    ):
        raise ValueError("MongoDB knowledge differs from the project source manifest.")
    if not (known := registered_index(rows, model_path)):
        raise ValueError("No synchronized MongoDB/FAISS index. Rebuild it first.")
    return rows, known


def main():
    model = os.environ.setdefault("EMBEDDING_MODEL_PATH", "models/embeddings")
    rows, known = asyncio.run(load_registered(model))
    initial = [row for row in sources() if row["id"] in ORIGINAL_IDS]
    assistant = {"original": assistant_evaluation(initial), "expanded": assistant_evaluation(rows)}
    expanded = assistant["expanded"]
    result = {
        "original_chunks": len(initial), "expanded_chunks": len(rows), "registered_vectors": known[0].ntotal,
        "knowledge": {
            "original_lexical": knowledge_evaluation(initial, False),
            "expanded_lexical": knowledge_evaluation(rows, False),
            "original_hybrid": knowledge_evaluation(initial, True, None),
            "expanded_hybrid": knowledge_evaluation(rows, True, known),
        },
        "assistant": {
            "question_count": expanded["queries"], "contract_recall_at_2": expanded["contract_hit_at_2"],
            "knowledge_recall_at_2": expanded["knowledge_hit_at_2"], "citation_integrity": expanded["citation_integrity"],
            "limit": "Project-authored demo questions with exact citation checks. Legal review is pending.",
        },
        "assistant_comparison": assistant,
        "contract_nli": evaluate_nli(0),
        "legalbench_contract_qa": evaluate_legalbench(),
        "limitations": "Small project-authored source queries, many with explicit section references. "
                       "Citation checks cover offsets, metadata and resolvable citations. Independent legal "
                       "accuracy and semantic faithfulness have not been assessed.",
    }
    save_json(ROOT/"reports/retrieval-evaluation.json", result)
    print({name: (round(metrics["hit_at_1"], 3), round(metrics["hit_at_3"], 3))
           for name, metrics in result["knowledge"].items()})
    for name, metrics in assistant.items():
        print(name, {key: value for key, value in metrics.items() if key != "details"})


if __name__ == "__main__":
    main()

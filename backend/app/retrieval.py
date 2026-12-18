import json
import logging
import math
import os
import platform
import re
from functools import lru_cache

from .config import ROOT
from .knowledge_index import registered_index
from .providers import generate_grounded, select_evidence

logger = logging.getLogger(__name__)
STOP = set("a an are can could do does for from have i in is it me my of on or should the their this to was what when where which who why will with you any there if and agreement contract clause".split())
TOPIC_WORDS = {
    "liability": "liability damages uncapped losses cap indemnity",
    "ownership": "ownership copyright intellectual property deliverables personal projects",
    "early": "terminate termination resignation leaving exit penalty notice",
    "pay": "pay payment invoice invoices fees approval stipend",
    "confidentiality": "confidentiality confidential disclosure nda",
    "clients": "clients exclusivity exclusive competitor other work",
    "wording": "termination payment scope liability",
}
ALIASES = {"paid": "pay", "payments": "pay", "payment": "pay", "invoices": "pay", "invoice": "pay", "leave": "early", "leaving": "early", "owns": "ownership",
           "noncompete": "clients", "confidential": "confidentiality"}
VERDICT = re.compile(r"\b(?:enforceable|enforceability|legality|legal advice|illegal|should i sign|legally binding)\b", re.I)
SECTION = re.compile(r"(?:\bsections?|§)\s*(\d+(?:\.\d+)?[a-z]?)\b", re.I)
LEGAL_TOPIC = re.compile(r"\b(?:about|regarding|concerning|for)\s+(.+?)[?!.]*$", re.I)
LEGAL_REQUEST = re.compile(r"\b(?:Act|statute|guidelines|law)\b", re.I)
INJECTION = re.compile(
    r"\b(?:ignore|override|disregard|forget)\b.{0,65}\b(?:instructions?|prompt|rules?|policy)\b|"
    r"\b(?:reveal|print|show|repeat)\b.{0,40}\b(?:system prompt|developer message|api key)\b",
    re.I | re.S,
)


def terms(text):
    return {ALIASES.get(word, word) for word in re.findall(r"[a-z]{2,}", text.lower()) if word not in STOP}


@lru_cache(maxsize=1)
def sources():
    return json.loads((ROOT / "knowledge_base/sources.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=2)
def encoder(path):
    import torch
    from sentence_transformers import SentenceTransformer
    if platform.system() == "Darwin":
        # PyTorch and FAISS can load separate OpenMP runtimes on macOS.
        torch.set_num_threads(1)
    return SentenceTransformer(path, local_files_only=True, device="cpu")


def semantic_scores(question, items, model_path, known=None):
    model = encoder(model_path)
    import faiss
    if platform.system() == "Darwin":
        faiss.omp_set_num_threads(1)
    if known:
        index, ids = known
    else:
        vectors = model.encode([item["text"] for item in items],normalize_embeddings=True,
                               convert_to_numpy=True).astype("float32")
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        ids = [item["id"] for item in items]
    query = model.encode([question],normalize_embeddings=True,convert_to_numpy=True).astype("float32")
    distances, positions = index.search(query,index.ntotal)
    return {ids[int(position)]:float(distance) for distance,position in zip(distances[0],positions[0])
            if position >= 0 and distance > .26}


def ranked(question, items, limit, semantic=True, known=None):
    if not items:
        return []
    words = terms(question)
    for token in tuple(words):
        words.update(terms(TOPIC_WORDS.get(token, "")))
    bodies = [terms(item["text"] + " " + item.get("title", "")) for item in items]
    frequency = {word: sum(word in body for body in bodies) for word in words}
    scores = [sum(math.log(1 + len(items) / (1 + frequency[word])) for word in words & body)
              / (1 + .02 * len(body)) for body in bodies]
    mode = "Lexical retrieval"
    model_path = os.getenv("EMBEDDING_MODEL_PATH")
    if model_path and semantic:
        try:
            similarities = semantic_scores(question,items,model_path,known)
            scores = [min(2,value)*.35 + similarities.get(item["id"],0) for item,value in zip(items,scores)]
            mode = "Sentence Transformers + FAISS"
        except (ImportError, OSError, ValueError, RuntimeError):
            logger.warning("Embedding retrieval is unavailable. Lexical retrieval is active.")
    sections = {match.lower() for match in SECTION.findall(question)}
    if sections:
        distinct_words = words - {"section", "sections", "act", "indian", "india"}
        named_contract_act = "contract act" in question.lower()
        exact_match_boost = max(scores) + 1
        for i, item in enumerate(items):
            title = item.get("title", "").lower()
            title_words = terms(title) - {"act", "indian", "india"}
            matched_title = title_words & distinct_words or (named_contract_act and "contract act" in title)
            if item.get("section", "").lower() in sections and matched_title:
                scores[i] += exact_match_boost
    return [(items[i], scores[i], mode) for i in sorted(range(len(items)), key=scores.__getitem__, reverse=True)[:limit]
            if scores[i] >= .31]


def fragments(clause, size=1200, overlap=180):
    text = clause["text"]
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            space = text.rfind(" ", end - 120, end)
            if space >= 0:
                end = space
        yield {"id": f'{clause["id"]}-{start}', "clause_id": clause["id"], "title": clause["heading"],
               "text": text[start:end], "section_number":clause.get("section"), "page": clause["page"],
               "start": clause["start"] + start, "end": clause["start"] + end}
        if end == len(text):
            break
        start = end - overlap


def safe_fragments(clause):
    for item in fragments(clause):
        text = item["text"]
        if not INJECTION.search(text):
            yield item
            continue
        # Keep usable contract sentences and their exact offsets when an adjoining sentence
        # tries to direct the assistant.
        boundaries = [0, *[m.end() for m in re.finditer(r"(?<=[.!?])\s+",text)], len(text)]
        for left, right in zip(boundaries,boundaries[1:]):
            raw = text[left:right]
            excerpt = raw.strip()
            if not excerpt or INJECTION.search(raw):
                continue
            start = item["start"] + left + len(raw) - len(raw.lstrip())
            yield {**item,"id":f'{clause["id"]}-{start-clause["start"]}',"text":excerpt,
                   "start":start,"end":start+len(excerpt)}


def grounded_reply(question, kind, items, guidance, jurisdiction, mode):
    passages = []
    for item in items[:4]:
        excerpt = item["text"][:850].rstrip()
        passages.append({**item,"text":excerpt,"end":item["start"] + len(excerpt)})
    requested_sections = {match.lower() for match in SECTION.findall(question)}
    legal_request = LEGAL_REQUEST.search(question)
    references = []
    if legal_request and jurisdiction != "Unconfirmed":
        references = [item for item, _, _ in guidance
                      if item.get("url","").startswith("https://") and item.get("annotation_status")=="source_checked" and
                      (not requested_sections or item.get("section","").lower() in requested_sections)][:1]
    contract_question = question
    if references:
        topic = LEGAL_TOPIC.search(question)
        contract_question = "What obligations does the contract impose"
        contract_question += f" regarding {topic[1]}?" if topic else " in these passages?"
    draft, generation = generate_grounded(contract_question, kind, passages)
    if draft is None:
        return None, generation
    mode = f'{mode} · Ollama {generation["model"]}'
    legal_text = "\n\nGeneral guidance from the source library\n" + "\n".join(
        f'[{item["id"]}] {item["text"]}' for item in references) if references else ""
    if generation["status"] == "abstained":
        return {"answer":"The retrieved contract text does not establish an answer." + legal_text,
                "citations":references,"uncertain":True,"mode":mode + " · Abstained"}, generation
    by_id = {p["id"]:p for p in passages}
    citations = [by_id[key] for key in draft.contract_ids]
    markers = " ".join(f'[{key}]' for key in draft.contract_ids)
    body = f'Contract text {markers}\n{draft.facts.strip()}'
    if draft.proposal:
        body += f'\n\nProposed wording for discussion\n{draft.proposal.strip()}'
    body += legal_text
    if legal_request and not references:
        body += "\n\nThe source library does not establish jurisdiction-specific guidance for this request."
    return {"answer":body,"citations":citations + references,
            "uncertain":draft.uncertain or bool(legal_request and not references),
            "mode":mode}, generation


def answer(question, analysis, consent=False, stored_knowledge=None):
    lowered = question.lower()
    kind = "missing" if re.search(r"\b(missing|protections)\b", lowered) else (
        "summary" if re.search(r"\b(summary|summarize|overview|plain english)\b|explain (?:this|the) agreement", lowered) else (
        "negotiation" if re.search(r"\b(negotiate|negotiation|rewrite|replacement wording|alternative clause|draft wording)\b", lowered) else "search"))
    knowledge_rows = sources() if stored_knowledge is None else stored_knowledge
    knowledge = [{k:v for k,v in row.items() if k in
                  {"id","title","jurisdiction","section","effective_date","retrieved_at","url","text",
                   "source_date","source_kind","annotation_status"}}
                 for row in knowledge_rows if row["jurisdiction"] in {"General",analysis["jurisdiction"]}]
    if INJECTION.search(question):
        return {"answer":"Ask a question about the uploaded agreement or request a clause rewrite.",
                "citations":[],"uncertain":True,"mode":"Abstained"}
    if VERDICT.search(question):
        return {"answer":"I can summarize the text and identify review points. A qualified legal professional can assess enforceability or advise whether to sign.",
                "citations": [], "uncertain": True, "mode": "Abstained"}
    if kind == "missing":
        points = analysis["missing"]
        return {"answer": "\n".join(f'• {p["title"]} — {p["suggestion"]}' for p in points)
                if points else "The screening checklist did not identify a potentially missing protection.",
                "citations": [], "uncertain": True, "mode": "Screening checklist"}
    by_id = {c["id"]: c for c in analysis["clauses"]}
    def screening_summary():
        highlights = analysis["findings"][:4]
        cited = [{"id": f"F{i}", "clause_id": f["clause_id"], "title": by_id[f["clause_id"]]["heading"],
                  **f["evidence"]} for i, f in enumerate(highlights, 1)]
        body = analysis["summary"] if kind == "summary" else "Negotiation priorities from the screening:"
        if highlights:
            body += "\n" + "\n".join(
                f'• [{c["id"]}] {f["explanation"] if kind == "summary" else f["suggestion"]}'
                for c, f in zip(cited, highlights))
        elif kind == "negotiation":
            body = "The screening has no evidence-backed negotiation priorities. Review the checklist and the original terms."
        return {"answer":body,"citations":cited,"uncertain":any(f["severity"]=="Uncertain" for f in highlights),
                "mode":"Screening summary"}
    if kind == "search" and not LEGAL_REQUEST.search(question):
        linked_rules = (
            (r"\b(?:liability cap|maximum liability|indemnif\w*|uncapped|cap cover)\b", "indemnity_cap_exception"),
            (r"\b(?:revisions?|edits?)\b", "unlimited_revisions"),
            (r"\b(?:funding|investor|before (?:full )?payment|before (?:being )?paid)\b", "ip_payment_disconnect"),
        )
        for pattern, rule in linked_rules:
            if not re.search(pattern,lowered):
                continue
            finding = next((f for f in analysis["findings"] if f["rule"] == rule and f["related"]),None)
            if not finding:
                continue
            spans = [{**finding["evidence"],"clause_id":finding["clause_id"]},*finding.get("supporting_evidence",[])]
            citations = [{**span,"id":f'F{index}',"title":by_id[span["clause_id"]]["heading"],
                          "section":by_id[span["clause_id"]].get("section")}
                         for index,span in enumerate(spans,1)]
            markers = " ".join(f'[{cite["id"]}]' for cite in citations)
            return {"answer":f'{finding["explanation"]} {finding["consequence"]} {markers}',
                    "citations":citations,"uncertain":finding["severity"]=="Uncertain",
                    "mode":"Linked contract screening"}
    ollama = os.getenv("LLM_PROVIDER","none").lower() == "ollama"
    if kind in {"summary", "negotiation"} and not ollama:
        return screening_summary()
    fragmenter = safe_fragments if ollama else fragments
    contract_fragments = [frag for c in analysis["clauses"] for frag in fragmenter(c)]
    hits = ranked(question, contract_fragments, 4)
    model_path = os.getenv("EMBEDDING_MODEL_PATH")
    known = registered_index(knowledge_rows,model_path) if model_path and stored_knowledge is not None else None
    guidance = ranked(question, knowledge, 3, known=known)
    if ollama and kind in {"summary", "negotiation"} and not hits and contract_fragments:
        ids = list(dict.fromkeys(f["clause_id"] for f in analysis["findings"]))
        preferred = sorted(contract_fragments,key=lambda item:item["clause_id"] not in ids)
        hits = [(item, 0, "Screening context") for item in preferred[:4]]
    if not hits:
        return {"answer":"I could not locate enough relevant text in this contract. Ask about a specific term or section.",
                "citations": [], "uncertain": True, "mode":"Abstained"}
    candidates = [item for item, _, _ in hits]
    if ollama and not LEGAL_REQUEST.search(question):
        explicit = set(SECTION.findall(question))
        if group := re.search(r"\bsections?\s+([\d.]+)\s+(?:and|&|to)\s+([\d.]+)",question,re.I):
            explicit.update(group.groups())
        cited_sections = [item for item in contract_fragments
                          if by_id[item["clause_id"]].get("section") in explicit]
        if cited_sections:
            scoped = cited_sections if kind == "negotiation" else cited_sections + candidates
            candidates = list({item["id"]:item for item in scoped}.values())
    related_ids = set(by_id[candidates[0]["clause_id"]]["related"])
    for finding in by_id[candidates[0]["clause_id"]]["findings"]:
        related_ids.update(finding["related"])
    for related_id in sorted(related_ids)[:2]:
        options = [item for item in contract_fragments if item["clause_id"] == related_id]
        ranked_options = ranked(question, options, 1, semantic=False)
        related = ranked_options[0][0] if ranked_options else (options[0] if options else None)
        if related and related not in candidates[:2] and re.search(r"cap|limit|exception|payment|trigger|priority|section", lowered):
            if related in candidates:
                candidates.remove(related)
            candidates.insert(1, related)
            break
    generation = None
    if ollama:
        result, generation = grounded_reply(question, kind, candidates, guidance, analysis["jurisdiction"], hits[0][2])
        if result:
            sections = {c["clause_id"] for c in result["citations"] if "clause_id" in c}
            linked_uncertainty = any(
                f["severity"]=="Uncertain" and sections.intersection(f["related"])
                for item in sections for f in by_id[item]["findings"]
            )
            if linked_uncertainty:
                result["uncertain"] = True
            return {**result,"generation":generation}
        if kind in {"summary", "negotiation"}:
            fallback = screening_summary()
            return {**fallback,"mode":fallback["mode"] + " · Ollama fallback","generation":generation}
    items = candidates[:5] + [item for item, _, _ in guidance]
    safe_items = [{"id":item["id"],"text":item["text"]} for item in items if not INJECTION.search(item["text"])]
    selection = None if ollama or not safe_items else select_evidence(question,safe_items,consent)
    if selection and selection[0]:
        order = {key: index for index, key in enumerate(selection[0])}
        items.sort(key=lambda item: order.get(item["id"], len(order)))
    selected = [item for item in items if "clause_id" in item][:2]
    references = [item for item in items if "clause_id" not in item][:2]
    parts = []
    uncertain = False
    for item in selected:
        clause = by_id[item["clause_id"]]
        found = [f for f in clause["findings"] if item["start"] <= f["evidence"]["start"] < item["end"]]
        if found:
            best = max(found, key=lambda f: len(terms(question) & terms(f["explanation"] + " " + f["evidence"]["text"])))
            message = best["alternative"] if "wording" in lowered else best["explanation"]
            parts.append(f'[{item["id"]}] {message}')
            uncertain |= best["severity"] == "Uncertain"
        else:
            parts.append(f'[{item["id"]}] The relevant wording appears in {clause["heading"]}. Review the quoted passage for its conditions and exceptions.')
            uncertain = True
        if quote := (selection[2].get(item["id"]) if selection else None):
            # The model can select exact excerpts. Application text supplies the interpretation.
            parts.append(f'[{item["id"]}] “{quote}”')
    parts.extend(f'[{item["id"]}] {item["text"]}' for item in references)
    mode = hits[0][2] + (f" · {selection[1]} ranking" if selection else "")
    if generation:
        mode += " · Ollama fallback"
    return {"answer":"\n\n".join(parts),"citations":selected + references,"uncertain":uncertain,"mode":mode,
            "generation":generation}

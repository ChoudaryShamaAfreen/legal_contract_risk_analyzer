import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path

from .config import CATEGORIES, LEVELS, ROOT, TYPES
from .context_risk import Passage, contextual_findings
from .service_risks import AMOUNT, DEADLINE, DURATION, propositions, service_findings

logger = logging.getLogger(__name__)
TOPICS = dict(zip(CATEGORIES, [
    r"intellectual property|copyright|patents?|pre-existing|personal projects",
    r"confidential|non-disclosure|\bnda\b", r"payments?|invoices?|fees|net \d+",
    r"liability|liable|damages", r"indemnif|indemnity|hold harmless", r"terminat|resign|notice to end",
    r"non.?compet|competitor", r"exclusiv|other clients", r"employment bond|training (?:costs|charges|fee)|exit penalty",
    r"disput|arbitrat|mediati|governing law|jurisdiction", r"scope|deliverables|services|revisions|completion",
    r"amend|modif|change order", r"refund", r"renew", r"privacy|personal data|data protection",
    r"working hours|hours per week|weekly schedule", r"stipend|compensation|salary|unpaid",
    r"scholarship|grant repayment", r"ownership|title to|deliverables.{0,30}transfer", r"(?!)",
]))
CAP = re.compile(r"(?:aggregate |total )?liability.{0,65}?(?:shall |will |is )?(?:(?:not exceed|capped at|limited to) (?!no |nothing)|cap of )[^.\n;]{2,85}", re.I)
CAVEAT = re.compile(r"\b(?:except|unless|subject to|provided that|notwithstanding|despite)\b", re.I)
NEGATION = re.compile(r"(?:\b(?:no|not|never|neither)\b|\b(?:exclude[sd]?|prohibit[sd]?)\b)[^.!?;]{0,32}$", re.I)
SUBJECT = re.compile(r"\b(either party|each party|neither party|both parties|freelancer|contractor|consultant|intern|student|recipient|client|company|organizer|sponsor)\s+(?:alone\s+)?(?:shall|will|must|may|can|is|agrees to|assumes?)\b", re.I)
PARTIES = re.compile(r"\b(?:between|by and between)\s+([^\n;]{2,100}?)\s+(?:and|&)\s+([^\n;]{2,100}?)(?=[.;\n]|$)", re.I)
SAFE = {
    "liability": CAP,
    "payment_terms": re.compile(r"(?:within|due in) \d{1,2} (?:calendar |business )?days|net \d+", re.I),
    "termination": re.compile(r"(?:either|each) party.{0,70}?(?:notice|terminate)", re.I),
    "intellectual_property": re.compile(r"retains? (?:all |its |their )?(?:pre-existing|background|personal|independent)|exclud(?:es?|ing) (?:all )?(?:pre-existing|background|personal)", re.I),
    "confidentiality": re.compile(r"publicly (?:available|known)|required by law|independently developed|subject to (?:the (?:stated )?)?confidentiality(?: duties)?\b", re.I),
    "ownership_of_deliverables": re.compile(r"(?:after|upon) (?:receipt of )?(?:full|cleared) payment|retains? (?:pre-existing|independent|background)", re.I),
    "dispute_resolution": re.compile(r"mediation|arbitrat\w*|courts? (?:of|in)", re.I),
}


@lru_cache(maxsize=1)
def rules():
    path = Path(os.getenv("RISK_RULES_PATH") or Path(__file__).with_name("rules.json"))
    return [(key, category, severity, re.compile(pattern, re.I | re.S), explanation, consequence, suggestion, alternative)
            for key, category, severity, pattern, explanation, consequence, suggestion, alternative
            in json.loads(path.read_text(encoding="utf-8"))]


def normalize(text):
    return re.sub(r"\s+", " ", text).strip()


@lru_cache(maxsize=2)
def checkpoint(path: str):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    return (AutoTokenizer.from_pretrained(path, local_files_only=True),
            AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True).eval())


def predict(text, path, multilabel=True):
    import torch
    tokenizer, model = checkpoint(path)
    window = min(getattr(model.config,"contractguard_window",512),model.config.max_position_embeddings)
    overlap = min(getattr(model.config,"contractguard_stride",96),window-3)
    windows = tokenizer(normalize(text), max_length=window, stride=overlap,
                        truncation=True, return_overflowing_tokens=True, padding=True, return_tensors="pt")
    windows.pop("overflow_to_sample_mapping")
    chunks = []
    with torch.inference_mode():
        for index in range(0, len(windows["input_ids"]), 8):
            logits = model(**{k: v[index:index + 8] for k, v in windows.items()}).logits
            chunks.append(logits.sigmoid() if multilabel else logits.softmax(dim=-1))
    probabilities = torch.cat(chunks)
    scores = (.7 * probabilities.max(dim=0).values + .3 * probabilities.mean(dim=0) if multilabel
              else probabilities.mean(dim=0)).tolist()
    return {model.config.id2label[i]: value for i, value in enumerate(scores)}


def classify(text):
    path = clause_model_path()
    if path:
        try:
            _, model = clause_checkpoint(path)
            scores = predict(text, path)
            threshold = getattr(model.config,"contractguard_threshold",.5)
            labels = [key for key in sorted(scores, key=scores.get, reverse=True) if scores[key] >= threshold and key != "other"]
            return labels or ["other"], None, clause_model_name(path)
        except (ImportError, OSError, ValueError, RuntimeError, KeyError):
            logger.warning("Clause checkpoint could not be loaded. Deterministic classification is active.")
    return rule_categories(text), None, "Deterministic fallback"


def rule_categories(text):
    labels = [key for key, pattern in TOPICS.items() if re.search(pattern, normalize(text), re.I)]
    return labels or ["other"]


def clause_model_path():
    value = os.getenv("CLAUSE_MODEL_PATH")
    return str((ROOT / value).resolve()) if value else None


def clause_model_name(path):
    version = Path(path).name
    family = "LegalBERT" if version.startswith("legalbert-") else "Transformer"
    return f"{family} · {version}"


@lru_cache(maxsize=2)
def clause_checkpoint(path):
    import torch

    torch.set_num_threads(max(1, int(os.getenv("CLAUSE_MODEL_THREADS", "2"))))
    tokenizer, model = checkpoint(path)
    config = model.config
    if (not tokenizer.is_fast or config.problem_type != "multi_label_classification"
            or config.num_labels != len(CATEGORIES)
            or config.id2label != dict(enumerate(CATEGORIES))
            or config.label2id != {label: idx for idx, label in enumerate(CATEGORIES)}):
        raise ValueError("Invalid clause checkpoint tokenizer or label mapping.")
    return tokenizer, model


def clause_runtime():
    path = clause_model_path()
    if path:
        try:
            clause_checkpoint(path)
            return {"classifier": clause_model_name(path), "version": Path(path).name, "status": "loaded"}
        except (ImportError, OSError, ValueError, RuntimeError, KeyError):
            logger.warning("Unable to initialize clause checkpoint", exc_info=True)
    return {"classifier": "Deterministic fallback", "version": None,
            "status": "unavailable" if path else "fallback"}


def contract_type(text):
    opening = text[:500].lower()
    for kind, title in TYPES.items():
        if title.lower() in opening:
            return kind
    for pattern, kind in ((r"\bnda\b|nondisclosure", "nda"), (r"\bintern(?:ship)?\b", "internship_agreement"),
                          (r"scholarship", "scholarship_agreement"), (r"freelanc", "freelance_service_agreement"),
                          (r"contractor", "independent_contractor_agreement")):
        if re.search(pattern, opening):
            return kind
    return "other"


def party_for(text, position, rule, role):
    if rule in {"personal_ip", "ip_before_payment", "approval_payment", "completed_work", "late_payment",
                "one_sided_termination", "unilateral_changes", "completion_discretion", "research_rights"}:
        return "student" if role in {"student", "organizer"} else "freelancer"
    subjects = list(SUBJECT.finditer(text[:position + 1]))
    if not subjects:
        return role if role in {"student", "freelancer"} else "unconfirmed"
    subject = subjects[-1][1].lower()
    if "party" in subject or "parties" in subject:
        return "both"
    if subject in {"contractor", "freelancer", "consultant"}:
        return "freelancer"
    if subject in {"intern", "student"}:
        return "student"
    if subject in {"company", "client", "organizer", "sponsor"}:
        return "organizer" if role in {"student", "organizer"} else "client"
    return "recipient"


def evidence(clause, match):
    return {key:value for key,value in Passage(clause,match.start(),match.end()).quote().items() if key != "clause_id"}


def assess(clause, clauses, role):
    text = clause["text"]
    findings = []
    for key, category, level, pattern, explanation, consequence, suggestion, alternative in rules():
        for match in pattern.finditer(text):
            sentence_start = max(text.rfind(mark, 0, match.start()) for mark in ".!?;\n") + 1
            prefix = text[sentence_start:match.start()]
            # Restrictive constructions like "shall not work" are the evidence itself.
            if NEGATION.search(prefix) and not re.search(r"\b(?:capped|limited) to\b", prefix, re.I):
                continue
            affected = party_for(text, match.start(), key, role)
            related = set(clause["related"])
            reason = f'The wording “{match[0]}” supports this finding. {explanation}'
            if key == "uncapped_liability":
                caps = [c for c in clauses if CAP.search(c["text"])]
                if caps:
                    related.update(c["id"] for c in caps if c["id"] != clause["id"])
                    level = "Uncertain"
                    reason = "The agreement contains both uncapped wording and limiting language. Check who and what each provision covers."
                    explanation = "A liability cap may narrow or conflict with this exposure."
                elif affected == "unconfirmed":
                    level = "Uncertain"
                    reason = "The wording suggests an uncapped obligation, but the responsible party is unclear."
            tail = re.split(r"[.!?;\n]", text[match.end():], maxsplit=1)[0]
            if CAVEAT.search(prefix + " " + tail) and level != "Uncertain":
                level = "Uncertain"
                reason = "An exception or precedence phrase may qualify this obligation. Review its scope."
            if affected not in {role, "both", "recipient", "unconfirmed"} and level in {"High", "Critical"}:
                level = "Medium"
                reason += " The identified burden falls on the other side from the selected role."
            findings.append({"clause_id": clause["id"], "category": category, "severity": level,
                             "rule": key, "evidence": evidence(clause, match), "explanation": explanation,
                             "consequence": consequence, "suggestion": suggestion, "alternative": alternative,
                             "reason": reason, "affected_party": affected, "related": sorted(related),
                             "confidence": clause["confidence"]})
            break
    return findings


def enrich(finding, clause):
    finding.setdefault("title", finding["rule"].replace("_"," ").capitalize())
    finding.setdefault("provenance","deterministic")
    spans = [finding["evidence"], *finding.get("supporting_evidence", [])]
    finding.setdefault("obligations", list(dict.fromkeys(span["text"] for span in spans)))
    finding.setdefault("financial_exposure", [])
    finding.setdefault("uncertainty", "Review the precedence of the cited terms and any incorporated documents."
                       if finding["severity"] == "Uncertain" else None)
    if finding["reason"].startswith("The highlighted terms"):
        finding["reason"] = "The finding relies on " + " and ".join(f'“{span["text"]}”' for span in spans) + "."
    if finding["consequence"].startswith("The allocation of cost"):
        finding["consequence"] = finding["explanation"] + f' The {finding["affected_party"]} should review how the quoted terms apply before relying on them.'


def contract_terms(clause):
    terms = []
    for provision in propositions(clause):
        for kind, pattern in (("amount",AMOUNT),("deadline",DEADLINE),("duration",DURATION)):
            for match in re.finditer(pattern, provision.text, re.I):
                if kind == "duration" and any(t["kind"] == "deadline" and
                        t["start"] <= clause["start"] + provision.start + match.start() < t["end"] for t in terms):
                    continue
                quote = provision.span(match).quote()
                terms.append({**quote,"kind":kind,"context":provision.text})
    return terms


def protections(kind, clauses):
    body = " ".join(normalize(c["text"]) for c in clauses)
    required = [
        ("Dispute process", r"arbitration|mediation|courts? (?:of|in)|dispute resolution",
         "Specify how disagreements escalate and which forum will hear them."),
        ("Notice and exit", r"(?:terminat|end this agreement).{0,95}notice|notice.{0,95}terminat",
         "Ask for a written notice period and obligations on exit."),
    ]
    if kind in {"freelance_service_agreement", "independent_contractor_agreement", "consulting_agreement", "software_agreement", "design_agreement"}:
        required += [
            ("Payment deadline", r"(?:within|due in) \d+ (?:calendar |business )?days|\bnet \d+|\binvoices?.{0,50}\bdue (?:on|by)\b",
             "Specify a due date measured from invoice or delivery."),
            ("Change control", r"change orders?|(?:both parties|mutual).{0,45}(?:approve|consent|agree).{0,45}(?:changes|amendments)",
             "Ask for written approval of changes to price, delivery dates or scope."),
            ("Liability cap", CAP, "Ask how maximum liability is calculated and which exceptions apply."),
        ]
    if kind in {"internship_agreement", "internship_offer_letter", "placement_agreement"}:
        required += [
            ("Stipend amount and timing", r"(?:stipend|compensation).{0,35}(?:[₹$]|INR |Rs\.? )\s*\d|unpaid internship|internship is unpaid",
             "Confirm whether a stipend is offered and document amount, due date and expenses."),
            ("Completion criteria", r"completion criteria|completion requires|certificate.{0,55}after.{0,30}(?:objectives|submitted|complete)",
             "List required hours, reports or deliverables and when the certificate is issued."),
        ]
    if kind == "nda":
        required.append(("Confidentiality exceptions", SAFE["confidentiality"], "List public information, prior knowledge and required disclosure exceptions."))
    return [{"title": title, "suggestion": text, "severity": "Uncertain"} for title, pattern, text in required
            if not (re.search(pattern, body, re.I) if isinstance(pattern, str) else pattern.search(body))]


def overall(clauses):
    severities = {c["severity"] for c in clauses}
    return next((level for level in ("Critical", "High", "Medium", "Uncertain", "Low") if level in severities), "Uncertain")


def screen(document, name, role, kind, jurisdiction, *, screening="hybrid"):
    text = document["text"]
    clauses = [dict(item) for item in document["clauses"]]
    if not kind or kind == "auto":
        kind = contract_type(text)
    for clause in clauses:
        clause["categories"], clause["confidence"], clause["classifier"] = classify(clause["text"])
        clause["classifier_categories"] = clause["categories"].copy()
    by_id = {clause["id"]: dict(clause) for clause in clauses}
    all_findings = []
    provision_index = {c["id"]: list(propositions(c)) for c in clauses} if screening == "hybrid" else {}
    for clause in clauses:
        findings = assess(clause, clauses, role)
        if screening == "hybrid":
            context = contextual_findings(clause, by_id, role)
            service = service_findings(clause, provision_index, role)
            if any(f["rule"] == "uncapped_financial_exposure" for f in context):
                service = [f for f in service if f["rule"] != "uncapped_financial_exposure" or f["related"]]
            replaced = {
                "unlimited_revisions":{"unlimited_revisions"},
                "unrelated_project_ownership":{"personal_ip","unrelated_work_transfer"},
                "ip_payment_disconnect":{"ip_before_payment"},
                "external_funding_payment":{"approval_payment"},
                "use_before_final_payment":{"completed_work_at_risk","completed_work"},
                "termination_unpaid_work":{"completed_work_at_risk","completed_work","one_sided_termination"},
                "early_exit_fixed_charge":{"exit_charge_scope"},
                "broad_post_contract_restriction":{"future_work","outside_work_restriction"},
                "change_without_agreement":{"unilateral_changes","retrospective_changes"},
                "uncapped_financial_exposure":{"uncapped_financial_exposure","broad_claim_costs"},
            }
            superseded = set().union(*(replaced.get(f["rule"],set()) for f in service))
            context = [f for f in context if f["rule"] not in superseded] + service
            findings = [f for f in findings if f["rule"] not in superseded]
            if any(f["rule"] == "linked_exposure_review" for f in context):
                for finding in findings:
                    if finding["category"] in {"liability", "indemnification"} and finding["severity"] == "Critical":
                        finding["severity"] = "Uncertain"
                        finding["reason"] = "A separate limiting term may qualify the underlying obligation."
            findings.extend(context)
            findings.sort(key=lambda item: LEVELS.index(item["severity"]))
            if context:
                topics = [finding["category"] for finding in context if finding["category"] != "other"]
                if topics:
                    clause["categories"] = list(dict.fromkeys(
                        [category for category in clause["categories"] if category != "other"] + topics))
        by_evidence = {}
        for finding in findings:
            by_evidence.setdefault((finding["rule"],finding["evidence"]["start"]),finding)
        findings = list(by_evidence.values())
        for finding in findings:
            enrich(finding, clause)
        if screening == "hybrid":
            clause["terms"] = contract_terms(clause)
        clause["findings"] = findings
        clause["related"] = sorted(set(clause["related"]) | {r for finding in findings for r in finding["related"]})
        clause["severity"] = overall(findings) if findings else "Low"
        clause["explanation"] = findings[0]["explanation"] if findings else (
            "The screening found no material issue in the identified obligations. This is a screening result.")
        if not findings and screening == "hybrid" and provision_index[clause["id"]]:
            first = provision_index[clause["id"]][0].text
            if len(first) <= 260:
                clause["explanation"] = f'The provision states “{first}” The screening found no material issue in this wording.'

        screening_topics = rule_categories(clause["text"])
        if not findings and any(c in SAFE for c in screening_topics) and not any(
                c in SAFE and SAFE[c].search(clause["text"]) for c in screening_topics):
            clause["severity"] = "Uncertain"
            clause["explanation"] = "This clause needs context to assess its practical effect."
        risk_path = os.getenv("RISK_MODEL_PATH")
        if risk_path:
            try:
                scores = predict(clause["text"], risk_path, multilabel=False)
                signal = max(scores, key=scores.get)
                clause["risk_model"] = {"label": signal, "confidence": round(scores[signal], 4)}
                if not findings and signal in {"Medium", "High", "Critical"} and scores[signal] >= .65:
                    clause["severity"] = "Uncertain"
                    clause["explanation"] = "The provisional risk model flagged this clause for review. The screening rules did not identify a supporting span."
            except (ImportError, OSError, ValueError, RuntimeError, KeyError):
                logger.warning("Risk model is unavailable.")
        all_findings.extend(findings)
    screened_by_id = {clause["id"]:clause for clause in clauses}
    for clause in clauses:
        for related_id in tuple(clause["related"]):
            related_clause = screened_by_id.get(related_id)
            if related_clause and clause["id"] not in related_clause["related"]:
                related_clause["related"].append(clause["id"])
    counts = {level: sum(c["severity"] == level for c in clauses) for level in LEVELS}
    missing = protections(kind, clauses)
    flags = sorted(all_findings, key=lambda item: LEVELS.index(item["severity"]))
    warnings = list(document["warnings"])
    if jurisdiction == "Unconfirmed":
        warnings.append("Governing jurisdiction is unconfirmed. General contract screening was applied.")
    match = PARTIES.search(text[:1800])
    classifiers = sorted({clause["classifier"] for clause in clauses})
    return {"name": name, "role": role, "contract_type": kind, "jurisdiction": jurisdiction,
            "parties": [part.strip() for part in match.groups()] if match else [],
            "metadata":document.get("metadata",[]),
            "clauses": clauses, "counts": counts, "overall": overall(clauses),
            "findings": flags, "missing": missing, "warnings": warnings, "text": text,
            "classifier": " + ".join(classifiers) if classifiers else "Deterministic fallback",
            "summary": f"{TYPES[kind]} screened from the {role} perspective. "
                       f"{len(clauses)} clauses, {len(flags)} evidence-backed findings, "
                       f"and {len(missing)} protections to verify."}

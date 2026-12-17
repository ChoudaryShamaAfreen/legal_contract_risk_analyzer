"""Evidence-backed obligation screening with scope and cross-reference checks."""
import re
from dataclasses import dataclass


def expression(pattern):
    return re.compile(pattern, re.I)


EXPOSURE = expression(
    r"\b(?:liabilit\w*|liable|exposure|damages?|loss(?:es)?|lost (?:revenue|receipts|profits|takings)|"
    r"judg(?:e)?ments?|defen[cs]e|settle(?:ment)?s?|claims?|payouts?|remediation|recovery|recover(?:y)?|"
    r"replacement (?:costs|training)|third.part\w+|consequential|amounts claimed|business interruption)\b"
)
TRANSFER = expression(
    r"\b(?:responsib(?:le|ility)|liable|shall (?:pay|be met)|must (?:pay|fund|cover|reimburse|bear)|"
    r"pay(?:able|s)? by|pay(?:able)? (?:from|out of)|satisfied from|own funds|personally|final payer|"
    r"debit|indemnif\w*|hold harmless|bears?|assume|entitled to (?:recover|call back)|"
    r"(?:can|may) (?:settle|recover|invoice|charge)|required to reimburse)\b"
)
OPEN = expression(
    r"\b(?:uncapped|unlimited|without (?:monetary )?(?:a )?(?:limit|ceiling)|no (?:monetary )?(?:"
    r"maximum|cap|limit|ceiling)(?:\s+(?:on|to)\s+\w+)?|no monetary limit|"
    r"however large|whatever (?:sum|amount|it later spends|their value)|at any amount|"
    r"unrestricted as to amount|(?:ceiling|cap) .{0,65}?(?:does not|shall not|will not) "
    r"(?:apply|govern|cover)|(?:outside|beyond) (?:any|the|all) (?:stated |agreed )?"
    r"(?:cap|limit|fee)|all sums (?:it|they) promises?)\b"
)
CAP = expression(
    r"\b(?:cap(?:ped)? at|limited to|(?:shall |will )?not exceed|no more than|up to)\s+"
    r"(?:the |a |an )?[^.!?;\n]{2,85}"
)
EXCLUDED = expression(
    r"\b(?:does not|shall not|will not) (?:apply|govern|cover)|"
    r"\b(?:excluded from|outside) (?:the |any )?(?:liability )?(?:cap|ceiling)\b|"
    r"\b(?:cap|ceiling) (?:excludes|excepts)\b"
)
EXCEPTION = expression(r"\b(?:subject to|unless|except|notwithstanding|takes priority|prevails)\b")
AWARD = expression(r"\b(?:scholarship|bursar\w*|studentship|fellowship|award|grant)\b")
RECIPIENT = expression(r"\b(?:student|scholar|fellow|learner|recipient|trainee|awardee|grantee)\b")
FUNDING = expression(r"\b(?:bank|lender|funders?|donor|insurer|creditor|funding shortfall|outstanding debt)\b")
REPAY = expression(r"\b(?:repay(?:ment)?|reimburse(?:ment)?|return|recover|claw back|charge)\b")
REPAY_DENIED = expression(r"\b(?:never|no duty|no obligation|not (?:required|liable)|without any obligation)\b")
CONDITION = expression(r"\b(?:if|when|upon|following)\b")
FULL_AWARD = expression(r"\b(?:entire|full|all)\s+(?:the\s+)?(?:award|bursary|grant|scholarship)\b")
DEFINED_AMOUNT = expression(r"\b(?:amount|sum|calculation)\b.{0,38}\b(?:defined|determined|calculated)\b")
TIMING_SUBJECT = expression(r"\b(?:(?:No )?(?:rights|ownership) transfers?|transfers?|payable|pay each)\b")
FAULT_EXCEPTION = expression(r"\b(?:whether or not|even if|regardless of)\b")
NO_EXPOSURE = expression(
    r"\b(?:no|never|not|neither (?:side|party))\s+(?:\w+\s+){0,4}"
    r"(?:unlimited liability|uncapped|liable|liability|indemnif\w*)\b"
)
LENDER = expression(
    r"\b(?:personal guarant\w+|outstanding (?:financ\w+|facility|debt)|step into .{0,45} as borrower|"
    r"entire .{0,35} outstanding facility|balance of .{0,25} facility)\b"
)
EXIT = expression(r"\b(?:depart\w*|withdra\w*|leav\w*|exit|resign\w*|on termination|on cancellation|ends?)\b")
MISSING = expression(
    r"\b(?:(?:missing|unattached) (?:annex|schedule)|(?:annex|schedule|attachment|rider|register)\b"
    r".{0,35}?(?:not included|is missing|not attached|does not accompany|is omitted))\b"
)
MONEY = expression(r"\b(?:pay\w*|fee\w*|compensation|stipend|allowance|invoice\w*|earned|released)\b")
EARNED = expression(r"\b(?:accepted|approved|completed|delivered|previously approved|already|publication|in use|finished)\b")
WITHHOLD = expression(
    r"\b(?:earns nothing|owes no fee|retain the entire|forfeit\w*|withh\w*|pay nothing|no payment|"
    r"payment .{0,35}? only if|(?:not payable|earns no\w*|nothing is due) until|hold earned)\b"
)
PROPERTY = expression(r"\b(?:rights?|copyright|ownership|title|inventions?|patents?)\b")
TAKE = expression(r"\b(?:transfer\w*|pass(?:es)?|tak(?:es?|ing)|obtains?|own\w*|assign\w*|acquir\w*)\b")
UNRELATED = expression(
    r"\b(?:personal projects|side projects|unrelated|pre.existing|created independently|"
    r"outside (?:the |this )?(?:placement|work|engagement)|devised at home|earlier work)\b"
)
RESERVE = expression(r"\b(?:retains?|keeps?|excludes?|remain with|does not transfer)\b")
OUTSIDE_WORK = expression(r"\b(?:other|outside|unrelated|compet\w+|every|any|all)\s+"
                          r"(?:paid |new |other )?(?:work|commission\w*|jobs?|client\w*|projects?|assignments?|business\w*)\b")
RESTRICT = expression(r"\b(?:must (?:refuse|decline|turn down)|may not (?:accept|work|take)|"
                      r"cannot (?:take|work|accept)|may block|barred|prohibited|keep .{0,25} clear)\b")
AFTER = expression(r"\b(?:after (?:the project|leaving|termination|expir\w*|delivery)|following termination)\b")
STUDENT = expression(r"\b(?:intern\w*|trainee|student|participant|scholarship|learner)\b")
WORKER = expression(r"\b(?:contractor|freelancer|consultant|developer|designer|writer|editor|provider|"
                    r"translator|interpreter|contributor|engineer|advis[oe]r|illustrator)\b")
BENEFICIARY = expression(r"\b(?:company|client|sponsor|customer|publisher|host|organisation|organization|venue|buyer|gallery)\b")
PAY_AFTER = expression(r"\b(?:after (?:the entire|the whole|final)|until .{0,40}?(?:clears|funding|paid|receives)|"
                       r"within \d+ (?:business |calendar )?days|on (?:delivery|receipt)|upon (?:delivery|payment))\b")
AUX_POLICIES = (
    ("retrospective_changes", "contract_modification", r"\b(?:change|rewrit\w*|post|set|adjust)\w*\b.{0,80}\b(?:price|rate\w*|fee\w*)\b",
     r"\b(?:already (?:worked|delivered|undertaken)|retroactiv\w*|previously completed|without (?:consent|approval))\b",
     "One party can change the price applied to work already performed.", "Keep rates fixed for completed work and require written agreement for future changes."),
    ("unfunded_callouts", "working_hours", r"\b(?:must|require\w*)\b.{0,75}\b(?:report|reachab\w*|on call|remain|respond)\b",
     r"\b(?:after .{0,30}(?:shift\w*|hours)|whenever (?:called|requested)|no (?:extra |additional )?allowance|without .{0,24}(?:pay|allowance))\b",
     "The placement creates a material obligation outside scheduled hours.", "Define scheduled hours, exceptions, and compensation for extra work."),
    ("full_refund_after_use", "refund_policy", r"\b(?:claw back|recover|refund|return)\b.{0,65}\b(?:full|whole|entire|all)\b",
     r"\b(?:already provided|accepted|keeps?|continue using|uses?|independently usable)\b",
     "The customer can recover the full price while retaining the work.", "Limit repayment to the affected milestone and give a reasonable opportunity to remedy defects."),
    ("exit_charge_scope", "employment_bond", r"\b(?:pay|owes?|charge|repay|return)\b",
     r"\b(?:regardless of the reason|for any reason|even if|without (?:deduct\w*|prorat\w*)|"
     r"any amount .* later spends|does not decrease)\b",
     "The charge can remain payable even when training is incomplete or the departure is outside the person's control.",
     "Limit any recovery to documented, declining training costs with exceptions for illness and termination by the host."),
)


@dataclass(frozen=True)
class Passage:
    clause: dict
    start: int
    end: int

    def quote(self):
        absolute = self.clause["start"] + self.start
        location = next((item for item in self.clause.get("locations",[])
                         if item["start"] <= absolute < item["end"]), self.clause)
        return {"clause_id": self.clause["id"], "text": self.clause["text"][self.start:self.end],
                "start": self.clause["start"] + self.start, "end": self.clause["start"] + self.end,
                "page": location.get("page"), "paragraph":location.get("paragraph")}


@dataclass(frozen=True)
class Anchor:
    left: int
    right: int
    text: str

    def start(self):
        return self.left

    def end(self):
        return self.right

    def __getitem__(self, index):
        if index != 0:
            raise IndexError(index)
        return self.text


def passage(clause, *matches):
    start = min(hit.start() for hit in matches)
    end = max(hit.end() for hit in matches)
    return Passage(clause, start, end)


def nearby(first, second, distance=210):
    return first is not None and second is not None and abs(first.start()-second.start()) <= distance


def first_match(pattern, text):
    normalized = re.sub(r"\s+", " ", text)
    match = pattern.search(normalized)
    if match is None or normalized == text:
        return match
    mapping = [i for unit in re.finditer(r"\s+|\S", text)
               for i in (range(unit.start(), unit.end()) if not unit[0].isspace() else [unit.start()])]
    return Anchor(mapping[match.start()], mapping[match.end()-1] + 1, match[0])


def proposition(clause, span, *, lead=False, comma=False, limit=160):
    """Extend a risk anchor within a proposition and retain the source coordinates."""
    text = clause["text"]
    left, right = span.start, span.end
    breaks = r"[!?;]|\.(?!\d)|\n[ \t]*\r?\n"
    if comma:
        breaks += r"|,\s+(?=including|subject to|except|unless)"
    if lead:
        before = list(re.finditer(breaks, text[:left]))
        candidate = before[-1].end() if before else text.find("\n") + 1
        if 0 <= left - candidate <= 65:
            left = candidate
    end = re.search(breaks, text[right:right + limit + 1])
    if end and right + end.start() - left <= limit:
        right += end.start()
    elif not end and len(text) - left <= limit:
        right = len(text)
    while left < right and text[left].isspace():
        left += 1
    while right > left and text[right - 1].isspace():
        right -= 1
    return Passage(clause, left, right)


def financial_dependency(clause, linked, role):
    if role not in {"student", "organizer"}:
        return None
    text = clause["text"]
    repayment = first_match(REPAY, text)
    if not repayment or REPAY_DENIED.search(text) or MISSING.search(text):
        return None
    sources = [clause, *linked]
    if not any(AWARD.search(c["text"]) for c in sources):
        return None
    if not (RECIPIENT.search(text) or AWARD.search(text)):
        return None
    financing = [c for c in sources if FUNDING.search(c["text"])]
    if not financing:
        return None
    limits = [(c, hit) for c in sources if (hit := first_match(CAP, c["text"]))]
    trigger = first_match(CONDITION, text)
    financing_scope = next((c for c in financing if OPEN.search(c["text"])), None)
    if financing_scope:
        severity = "Uncertain" if limits or EXCEPTION.search(text) else "Critical"
    elif FULL_AWARD.search(text) and trigger and not limits:
        severity = "High"
    elif DEFINED_AMOUNT.search(text) or EXCEPTION.search(text) or (not limits and (trigger or linked)):
        severity = "Uncertain"
    else:
        return None
    primary = proposition(clause, passage(clause, repayment))
    extra = []
    if trigger and trigger.start() < primary.start:
        comma = text.find(",", trigger.start(), primary.start)
        if comma > trigger.start():
            extra.append(Passage(clause, trigger.start(), comma))
    for other in linked:
        support = first_match(OPEN, other["text"]) or first_match(FUNDING, other["text"])
        if support:
            extra.append(proposition(other, passage(other, support), lead=True))
    extra.extend(passage(c, hit) for c, hit in limits)
    return severity, primary, extra


def contextual_findings(clause, by_id, role):
    text = clause["text"]
    linked = [by_id[key] for key in clause["related"] if key in by_id]
    observations = []

    def add(key, category, severity, primary, explanation, suggestion, extra=()):
        item = primary.quote()
        extras = [p.quote() for p in extra if p != primary]
        affected = ("student" if STUDENT.search(text) and not WORKER.search(text)
                    else "freelancer" if WORKER.search(text) and not STUDENT.search(text) else role)
        if role in {"client", "organizer"} and affected == role and BENEFICIARY.search(text):
            affected = "student" if role == "organizer" else "freelancer"
        if role not in {affected, "other"} and severity in {"High", "Critical"}:
            severity = "Medium"
        observations.append({"clause_id":clause["id"], "category":category, "severity":severity, "rule":key,
                             "evidence":{k:v for k,v in item.items() if k != "clause_id"},
                             "supporting_evidence":extras, "explanation":explanation,
                             "consequence":"The allocation of cost, rights or time may be material to the selected party.",
                             "suggestion":suggestion, "alternative":suggestion,
                             "reason":"The highlighted terms support the screening result. Review linked provisions for scope.",
                             "affected_party":affected, "related":sorted({p.clause["id"] for p in extra if p.clause != clause} |
                                                                        set(clause["related"])),
                             "confidence":None})

    matches = lambda *patterns: [first_match(pattern, text) for pattern in patterns]
    exposure, transfer, open_amount, cap, exclusion = matches(EXPOSURE, TRANSFER, OPEN, CAP, EXCLUDED)
    linked_caps = [(c, hit) for c in linked if (hit := first_match(CAP, c["text"]))]
    negated = first_match(NO_EXPOSURE, text)
    has_limit = cap is not None or bool(linked_caps)
    broad = nearby(exposure, transfer) and open_amount and (nearby(exposure, open_amount) or nearby(transfer, open_amount))
    dependency = financial_dependency(clause, linked, role)
    if dependency:
        severity, primary, extra = dependency
        add("third_party_award_repayment", "scholarship_obligations", severity, primary,
            "The participant may owe money because of how the award is funded. "
            + ("The obligation can extend beyond the award to external financing costs." if severity == "Critical"
               else "The repayment trigger and amount need review."),
            "Keep external financing costs with the sponsor and limit any recovery to documented unspent funds.", extra)
    elif broad and not negated:
        indemnity = re.search(r"indemnif|defen[cs]e|judg(?:e)?ment|settle|hold harmless", text, re.I)
        category = "indemnification" if indemnity else "liability"
        limit = passage(clause, cap) if cap else (passage(*linked_caps[0]) if linked_caps else None)
        scope_unresolved = has_limit and not exclusion
        obligation = proposition(clause, passage(clause, transfer, exposure), comma=True)
        support = [obligation]
        qualifier = first_match(EXCEPTION if scope_unresolved else FAULT_EXCEPTION, text)
        if qualifier and qualifier.start() >= obligation.end:
            if scope_unresolved and limit and limit.clause != clause:
                support[0] = proposition(clause, passage(clause, transfer, exposure, qualifier))
            else:
                support.append(proposition(clause, passage(clause, qualifier)))
        if limit and scope_unresolved:
            support.append(proposition(limit.clause, limit, comma=True))
        add("linked_exposure_review" if scope_unresolved else "uncapped_financial_exposure", category,
            "Uncertain" if scope_unresolved else "Critical", passage(clause, open_amount),
            "A limiting term and an apparently open-ended obligation may both apply." if scope_unresolved else
            "A payment or loss obligation appears to have no defined maximum.",
            "Set an aggregate cap and identify which losses, parties and exceptions it covers.",
            support)
    elif nearby(exposure, transfer) and not cap and not negated and re.search(
            r"third.part|defen[cs]e|judg(?:e)?ment|settle", text, re.I) and re.search(
            r"\ball\b|\bevery\b|\bany\b", text, re.I):
        add("broad_claim_costs", "indemnification", "High", passage(clause, exposure, transfer),
            "The scope of the duty to fund claims or proceedings is broad and a local monetary boundary is unclear.",
            "Set a cap, limit payment to claims caused by the responsible party and specify settlement control.")

    lender, leave = matches(LENDER, EXIT)
    if nearby(lender, leave) and not REPAY_DENIED.search(text):
        add("financing_on_departure", "employment_bond", "Critical", proposition(clause, passage(clause, lender), comma=True),
            "Leaving may transfer an outstanding financing obligation to the participant.",
            "Remove the financing guarantee and agree a defined, documented maximum.",
            [passage(clause, leave)])

    money, earned, withheld = matches(MONEY, EARNED, WITHHOLD)
    if nearby(withheld, earned):
        add("completed_work_at_risk", "compensation_and_stipend" if STUDENT.search(text) or role == "student" else "payment_terms",
            "High", proposition(clause, passage(clause, withheld), comma=True),
            "Payment for completed or accepted work may be withheld.",
            "Make earned amounts payable by a fixed date and preserve them after cancellation.",
            [passage(clause, earned)] if abs(withheld.start()-earned.start()) > 65 else [])

    property_right, takes, unrelated, reserve = matches(PROPERTY, TAKE, UNRELATED, RESERVE)
    if nearby(property_right, takes) and nearby(takes, unrelated) and not reserve:
        add("unrelated_work_transfer", "intellectual_property", "High", proposition(clause, passage(clause, takes, unrelated)),
            "The assignment appears to reach work outside the agreed project.",
            "Limit ownership to specified paid deliverables and list excluded background and independent work.")

    restriction, work = matches(RESTRICT, OUTSIDE_WORK)
    if nearby(restriction, work) and not re.search(r"\bonly .{0,25}\bconflict\b", text, re.I):
        add("outside_work_restriction", "non_compete" if AFTER.search(text) else "exclusivity", "High",
            proposition(clause, passage(clause, restriction, work)), "The restriction appears to cover work outside the project.",
            "Limit the provision to defined conflicts, with a short duration and a clear affected scope.")

    missing = first_match(MISSING, text)
    if missing and (EXCEPTION.search(text) or re.search(r"depends|govern|described|according", text, re.I)):
        category = next((c for c in clause["categories"] if c != "other"), "other")
        caveat = first_match(EXCEPTION, text)
        missing_span = (passage(clause, caveat, missing) if caveat and nearby(caveat, missing, 95)
                        and not re.search(r"[.!?;]", text[caveat.end():missing.start()]) else passage(clause, missing))
        add("missing_exception_terms", category, "Uncertain", proposition(clause, missing_span),
            "The provision depends on material that is missing or unavailable.",
            "Obtain the referenced terms and clarify which terms prevail before reaching a conclusion.")
    elif EXCEPTION.search(text):
        timing = first_match(PAY_AFTER, text)
        for other in linked:
            other_timing = first_match(PAY_AFTER, other["text"])
            if timing and other_timing and timing[0].lower() != other_timing[0].lower() and (
                    money and MONEY.search(other["text"]) or property_right and PROPERTY.search(other["text"])):
                category = "ownership_of_deliverables" if property_right else "payment_terms"
                prior = first_match(TIMING_SUBJECT, text[:timing.start()])
                local = passage(clause, prior, timing) if nearby(prior, timing, 50) else passage(clause, timing)
                add("linked_timing_conflict", category, "Uncertain", proposition(clause, local, comma=True),
                    "The linked clauses appear to use different triggers. Their order of priority needs review.",
                    "Identify the controlling clause and agree a single trigger.",
                    [proposition(other, passage(other, other_timing), lead=True, comma=True)])
                break

    for key, category, obligation, amplifier, explanation, suggestion in AUX_POLICIES:
        first, second = matches(expression(obligation), expression(amplifier))
        denied = first and re.search(r"\b(?:neither party|no party|may not|shall not|cannot)\b[^.!?;]{0,35}$",
                                     text[:first.start()],re.I)
        if nearby(first, second) and not denied and (key != "exit_charge_scope" or leave):
            add(key, category, "High", proposition(clause, passage(clause, first, second),
                comma=key in {"full_refund_after_use", "exit_charge_scope"}), explanation, suggestion)
    return observations

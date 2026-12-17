"""Evaluate qualified obligations against other provisions in the same agreement."""
import re
from dataclasses import dataclass

from .context_risk import Passage

AMOUNT = r"(?:(?:INR|USD|EUR|GBP|AUD|CAD|Rs\.?|₹|\$|€|£)\s*\d[\d,]*(?:\.\d{1,2})?|\d+(?:\.\d+)?\s*(?:%|percent)(?!\w))"
DURATION = r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fourteen|thirty)\s+(?:(?:business|working|calendar)\s+)?(?:days?|weeks?|months?|years?)\b"
DEADLINE = rf"\b(?:within|no later than|due in)\s+{DURATION}|\bnet\s+\d+\b|\b(?:due|payable)\s+(?:on|by)\s+\d+\s+\w+"
NO_DUE = r"\b(?:no\s+(?:(?:final|fixed|outside|firm)\s+)?(?:payment\s+)?(?:deadline|due date)|(?:no|without) (?:an? )?(?:fixed|firm) (?:date|time limit))\b"
PAYMENT = r"\b(?:fees?|pay(?:able|ment|s)?|invoices?|stipend|balance|compensation|instal?l?ments?)\b"
EXTERNAL = r"\b(?:investors?|financ(?:ing|e)|funding|funds? from|outside capital|lenders?|financiers?|third[ -]party (?:approval|funding|financing|funds|payment)|external grant|backers?|sponsor(?:ship)?)\b"
GATE = r"\b(?:only (?:after|once|when|if|on)|until|conditional (?:on|upon)|contingent (?:on|upon)|depends on|subject to|triggered by|requires? (?:the )?.{0,32}approval)\b"
ACCEPTED = r"\b(?:accept\w*|signs? off|deploy\w*|us(?:e|es|ing)|productive use)\b"
REVISION = r"\b(?:revisions?|edits?|rework|iterations?|rounds? of changes|changes to (?:the )?(?:design|work))\b"
NO_LIMIT = r"\b(?:unlimited|as many|any number|however many|without (?:a )?limit|no (?:upper )?(?:limit|ceiling)|uncapped|as often as)\b"
LIMITED_REVISION = r"\b(?:up to |at most |only )?(?:\d+|one|two|three|four|five|six)\s+(?:rounds?\s+(?:of\s+)?)?" + REVISION
FEATURE = r"\b(?:(?:new|extra|additional|further) (?:functions?|features?|deliverables?|modules?|tasks?|work)|expanded scope)\b"
NO_FEE = r"\b(?:without (?:increasing|raising|adjusting) (?:the )?(?:agreed )?(?:fee|price|rate)|at (?:the )?(?:same|original) (?:price|fee|rate)|(?:included in|covered by) the (?:same|original|existing) (?:price|fee)|(?:no|without) (?:any )?(?:extra|additional|further) (?:charge|fee|compensation|pay)|at no (?:extra )?cost)\b"
NO_TIME = r"\b(?:without (?:.{0,55} and )?extend(?:ing)? (?:the )?(?:delivery )?(?:date|deadline|schedule)|or extending (?:the )?(?:delivery )?(?:date|deadline)|(?:deadline|delivery date|schedule) (?:stays|remains|is) (?:fixed|unchanged|the same)|no (?:extension|more time)|without (?:any )?(?:extension|extra time)|original due date still applies)\b"
IP = r"\b(?:IP|intellectual property|copyright|ownership|title|proprietary rights|inventions?|code|software|libraries)\b"
TAKE = r"\b(?:shall belong|belongs? to|vests?|takes title|becomes? (?:the |its )?.{0,35}property|assigns?|(?:is|are) assigned|transfers?|owns?|acquires?)\b"
PREPAY = r"\b(?:regardless of (?:whether )?(?:full )?(?:payment(?: (?:has been|was|is) (?:made|received|paid))?|.{0,20}(?:pays?|paid))|before (?:receipt of )?(?:full |final |any )?payment|whether or not (?:.{0,30})?(?:paid|pays|payment)|even if (?:.{0,25})?(?:unpaid|not paid|has not paid))\b"
IMMEDIATE = r"\b(?:immediately(?: (?:upon|on|at) (?:creation|signature|signing|delivery))?|(?:as soon as|upon|on|at) (?:creation|signature|signing|delivery)|as (?:it|they) (?:is|are) (?:written|created|produced))\b"
CAP = r"\b(?:aggregate |total |overall |general )?liability\b.{0,85}?\b(?:limited to|capped at|not exceed|cap of|ceiling of|at most)\b"
CAP_EXCEPTION = r"\b(?:except(?: for)?|exclud(?:es?|ing)|does not (?:apply to|cover|limit)|outside (?:the|any) cap|carve[sd]? out|do(?:es)? not count toward)\b"
INDEMNITY = r"\b(?:reimburse\w*|indemnif\w*|hold harmless|cover\w*|repay\w*|make good)\b"
LOSS = r"\b(?:loss(?:es)?|claims?|damages?|lost profits?|defen[cs]e costs?)\b"
NO_CAP = r"\b(?:uncapped|unlimited|no (?:monetary |financial |dollar )?(?:limit|cap|ceiling)|(?:no|without) (?:a |any )?(?:financial |monetary )?(?:cap|ceiling)|whatever (?:the )?(?:amount|cost))\b"
SOLE_FAULT = r"\b(?:(?:including )?loss(?:es)? )?(?:caused solely by|caused entirely by|arise solely from|even when only|even if only|sole (?:fault|negligence) of|entirely (?:the fault|the doing) of)\s+(?:the )?(?:client|customer|sponsor|company|host|organizer|institution|buyer|agency)\b"
EXIT = r"\b(?:terminat\w*|cancel\w*|ends? (?:the|this) (?:contract|agreement|engagement)|walks? away|leav\w* early|withdraw\w*)\b"
UNPAID = r"\b(?:without pay(?:ing|ment)|without settling|no (?:outstanding )?(?:fees?|payment) (?:is|are|will be) due|owes? nothing|forfeit\w*|no (?:further |other )?payment|need not pay)\b"
COMPLETED = r"\b(?:completed|accepted|delivered|finished|earned|already (?:done|performed)|work to date)\b"
NO_CONSENT = r"\b(?:without (?:the )?(?:(?:other party|freelancer|student|contractor)(?:'s|’s) )?(?:consent|approval|agreement|signature)|(?:consent|approval|agreement|signature) (?:is|shall be) not (?:required|needed|necessary)|unilateral\w*|need not (?:agree|sign)|without asking)\b"
CHANGE = r"\b(?:chang\w*|revis\w*|amend\w*|modify|modifies|set new|replace)\b.{0,65}\b(?:terms|obligations|scope|rates?|fees?|prices?|schedule|stipend|deliverables)\b"
POST = r"\b(?:after|following|from) (?:.{0,24}?(?:ends?|expir\w*|termination|completion|delivery|ceases?)|(?:leaving|departure))\b"
BAR = r"\b(?:shall not|must not|may not|cannot|barred from|prohibited from|forbidden to|must turn down|may work exclusively)\b"
MARKET = r"\b(?:any (?:other )?(?:business(?:es)?|clients?|employers?|compan(?:y|ies)|customer\w*)|(?:all|every) (?:\w+ )?(?:clients?|employers?|business(?:es)?|engagements?)|non[ -]?compet\w*|do not compete)\b"
DIRECTION = r"\b(?:work|services?|undertake|accept|provide|consult|offer|join|employment|serve)\b"
QUALIFIED = r"\b(?:retain\w*|exclud\w*|remain\w* with|except(?: for)?|do(?:es)? not (?:transfer|assign)|reserved to)\b"


@dataclass(frozen=True)
class Provision:
    clause: dict
    start: int
    end: int

    @property
    def text(self):
        return self.clause["text"][self.start:self.end]

    def match(self, pattern):
        return re.search(pattern, self.text, re.I | re.S)

    def span(self, match=None):
        return Passage(self.clause, self.start + match.start(), self.start + match.end()) if match else Passage(
            self.clause, self.start, self.end)


def propositions(clause):
    text = clause["text"]
    heading = re.match(r"[^\n]+\n+", text)
    start = heading.end() if heading and clause["heading"] in heading[0] and clause["heading"] != "Provision" else 0
    # Numbered inline headings leave their text in place so links and amounts retain exact coordinates.
    boundaries = re.finditer(r"(?<=[.!?;])(?=\s|$)|\n[ \t]*\r?\n", text[start:])
    left = start
    for right in [*(start + hit.start() for hit in boundaries), len(text)]:
        raw = text[left:right]
        value = raw.strip()
        if value:
            yield Provision(clause, left + len(raw) - len(raw.lstrip()), left + len(raw.rstrip()))
        left = right


def any_match(provisions, *patterns):
    return next((p for p in provisions if all(p.match(pattern) for pattern in patterns)), None)


def positions(provisions, pattern):
    return [p.span(hit) for p in provisions for hit in re.finditer(pattern, p.text, re.I | re.S)]


def location(clause):
    return f'Clause {clause["section"]}' if clause.get("section") else clause["heading"]


def service_findings(clause, provisions_by_id, role):
    provisions = provisions_by_id[clause["id"]]
    elsewhere = [p for key, values in provisions_by_id.items() if key != clause["id"] for p in values]
    observations = []
    affected = "student" if (role in {"student", "organizer"} or
                             re.search(r"\b(?:student|intern|trainee|scholar|awardee)\b",clause["text"],re.I)) else "freelancer"

    def add(key, title, category, severity, primary, why, consequence, negotiation, alternative,
            *, support=(), financial=(), uncertainty=None):
        quotes = [span.quote() for span in support if span != primary]
        primary_quote = primary.quote()
        exposures = list(dict.fromkeys(span.quote()["text"] for span in financial))
        observations.append({
            "clause_id":clause["id"], "category":category, "severity":(
                "Medium" if severity in {"High","Critical"} and role in {"client","organizer"} else severity),
            "rule":key, "title":title, "evidence":{k:v for k,v in primary_quote.items() if k != "clause_id"},
            "supporting_evidence":quotes, "explanation":why, "reason":why, "consequence":consequence,
            "suggestion":negotiation, "alternative":alternative, "affected_party":affected,
            "related":list(dict.fromkeys(quote["clause_id"] for quote in quotes if quote["clause_id"] != clause["id"])),
            "confidence":None, "financial_exposure":exposures, "uncertainty":uncertainty,
            "provenance":"deterministic", "obligations":list(dict.fromkeys([primary_quote["text"], *(q["text"] for q in quotes)])),
        })

    payment_risk(provisions, elsewhere, add)
    revision_risk(provisions, elsewhere, add)
    property_risk(provisions, elsewhere, add)
    liability_risk(clause, provisions, elsewhere, add)
    exit_and_control_risk(provisions, elsewhere, add)
    return observations


def funding_condition(provisions):
    return next((p for p in provisions if p.match(PAYMENT) and p.match(EXTERNAL) and p.match(GATE)
                 and not p.match(r"\b(?:not|never|independent of|regardless of)\s+(?:be\s+)?(?:conditional|contingent|subject|depend|whether|funding)")
                 and not p.match(r"\b(?:reimburse|repay|claw back)\b")), None)


def payment_risk(provisions, elsewhere, add):
    category = "payment_terms"
    gate = funding_condition(provisions)
    money = positions(provisions, AMOUNT)
    terms = [p.span() for p in provisions if p.match(PAYMENT) and (p.match(AMOUNT) or p.match(DEADLINE))]
    proposal = ("The client shall pay the stated advance on signing and the outstanding balance within an agreed "
                "number of days after receipt of a valid invoice for the deliverables. Payment is independent of third-party funding.")
    if gate:
        exposed = positions([gate], AMOUNT)
        amount = f' of {exposed[0].quote()["text"]}' if exposed else ""
        add("external_funding_payment","Payment depends on outside funding",category,"High",gate.span(),
            f"The clause makes payment{amount} conditional on an outside financing event.",
            f"The provider may have to carry the unpaid balance{amount} while the payer waits for financing.",
            "Make the balance due on a fixed schedule independent of external funding.",proposal,
            support=terms,financial=exposed)
    no_due = any_match(provisions, NO_DUE)
    fixed = any_match([*provisions, *elsewhere], PAYMENT, DEADLINE)
    if no_due or (gate and not fixed):
        anchor = no_due or gate
        add("final_payment_deadline_missing","No firm final-payment deadline",category,"High" if gate else "Uncertain",
            anchor.span(), "The clause expressly leaves final payment without a deadline." if no_due else
            "The financing trigger sets an event but the screening found no outside due date tied to payment.",
            "The provider cannot schedule collection from this wording if the payment trigger never occurs.",
            "Add an outside due date measured from invoice or delivery.",proposal,
            support=[gate.span()] if gate else (),financial=positions([gate],AMOUNT) if gate else (),
            uncertainty="Check whether an incorporated payment schedule supplies an outside date." if not no_due else None)
    acceptance = any_match(provisions, ACCEPTED, r"\b(?:even if|regardless|despite|without|while)\b") if gate or no_due else None
    if acceptance:
        add("use_before_final_payment","Use or acceptance does not trigger final payment",category,"High",acceptance.span(),
            "The wording leaves the payment condition in place even when the payer accepts or uses the work.",
            "The payer can receive the benefit of the deliverable while the provider still waits for payment.",
            "Make acceptance or commercial use start the final payment clock.",proposal,
            support=[gate.span()] if gate else (), financial=positions([gate],AMOUNT) if gate else ())
    if not gate and (stipend := any_match(provisions,r"\bstipend\b",r"\b(?:clearance|review|approval)\b")):
        review = any_match(provisions,r"\b(?:does not (?:give|set|specify)|no)\b.{0,28}\b(?:deadline|due date)\b.{0,35}\b(?:review|approval|clearance)\b")
        if review:
            add("stipend_review_timing","Stipend clearance has no review deadline","compensation_and_stipend","Uncertain",
                review.span(), "The stipend depends on review or clearance and the contract leaves the review date open.",
                "A delayed review may delay payment of the stipend.", "Set a review deadline and a stipend due date.",
                "The host shall complete the required review and pay earned stipends by the agreed dates.",
                support=[stipend.span()])
    if not gate and not no_due and not any_match(provisions, PAYMENT, DEADLINE):
        final_balance = any_match(provisions, PAYMENT, r"\b(?:final|outstanding|remaining|balance)\b", AMOUNT)
        if final_balance and not fixed and not final_balance.match(
                r"\b(?:on|upon|at|after|when|once) (?:delivery|acceptance|signing|receipt|completion)\b"):
            add("final_payment_deadline_missing","Final balance has no identified due date",category,"Uncertain",
                final_balance.span(),"The clause states a balance and the screening found no firm payment date for it.",
                "The parties may disagree about when the outstanding balance should be paid.",
                "State when the final invoice becomes payable.",proposal,financial=positions([final_balance],AMOUNT),
                uncertainty="Check any separate invoices or schedules incorporated into the agreement.")


def revision_risk(provisions, elsewhere, add):
    unlimited = any_match(provisions, REVISION, NO_LIMIT)
    changes = any_match(provisions, FEATURE)
    category = "scope_of_work"
    proposal = ("The included revision rounds are those specified in the scope. Additional revisions or features "
                "require a written change order agreed by both parties that sets the added fees and revised delivery date.")
    if unlimited and not unlimited.match(r"\b(?:no unlimited|not entitled to unlimited|(?:neither|no) party may (?:order|request|require)|(?:may not|must not|shall not) (?:order|request|require|provide)|will not provide|does not include unlimited)\b"):
        limit = any_match(elsewhere, LIMITED_REVISION)
        support = [limit.span(limit.match(LIMITED_REVISION))] if limit else []
        add("unlimited_revisions","Unlimited revisions",category,"High",unlimited.span(unlimited.match(NO_LIMIT)),
            "The party ordering the work can request revisions without a stated numerical limit."
            + (f" {location(limit.clause)} specifies a limited number of revisions." if limit else ""),
            "The provider could be asked to repeat work beyond the rounds priced into the engagement."
            + (" The two provisions leave room for disagreement over which limit applies." if limit else ""),
            "Set one binding revision limit and state which clause controls additional rounds.",proposal,support=support)
    if changes and (unpaid := any_match(provisions, NO_FEE)):
        add("unpaid_scope_expansion","Extra features at the original price",category,"High",unpaid.span(unpaid.match(NO_FEE)),
            "The ordering party can request additional features or work while keeping the original fee.",
            "The provider could absorb the labor cost of work outside the agreed scope.",
            "Require written approval of the scope and fee before starting extra work.",proposal,
            support=[changes.span(changes.match(FEATURE))])
    if (changes or unlimited) and (deadline := any_match(provisions, NO_TIME)):
        timing = any_match(elsewhere, DURATION, r"\b(?:deliver\w*|complet\w*|deadline)\b")
        add("scope_expansion_fixed_deadline","Extra work without more delivery time",category,"High",deadline.span(deadline.match(NO_TIME)),
            "The clause permits more work while leaving the original delivery deadline in place.",
            "The provider may have to absorb the extra workload on the original schedule and risk missing the deadline.",
            "Agree the delivery impact alongside each scope change.",proposal,
            support=[p.span(p.match(FEATURE) or p.match(REVISION) or p.match(DURATION))
                     for p in [changes or unlimited, timing] if p])


def property_risk(provisions, elsewhere, add):
    assignment = any_match(provisions, IP, TAKE)
    if not assignment or assignment.match(r"\b(?:may not|shall not|does not|will not)\s+(?:own|assign|transfer|acquire)\b"):
        return
    category = "intellectual_property"
    proposal = ("Ownership of commissioned deliverables identified in the agreed scope transfers upon receipt "
                "of full payment. The provider retains all pre-existing technology, reusable libraries and "
                "independent projects. The client receives a license to embedded background material solely as needed to use those deliverables.")
    scopes = (
        ("unrelated_project_ownership","Ownership of unrelated projects",r"\b(?:unrelated personal projects|(?:personal|side|independent) (?:projects|work)|(?:work|projects?) (?:outside|unrelated to) (?:the |this )?(?:project|engagement))\b",
         "The ownership claim extends to independent work outside the commissioned project.",
         "The provider could face a claim over unrelated projects created during the engagement."),
        ("background_software_ownership","Ownership of pre-existing software",r"\b(?:pre[ -]existing|background|existing|previously (?:written|developed)|prior) (?:reusable )?(?:software(?: libraries)?|code|tools?|technology|components?|materials?|work|IP)\b",
         "The assignment includes software or materials developed before the engagement.",
         "The provider could lose the ability to license tools it brought to the project."),
        ("reusable_library_ownership","Ownership of reusable libraries",r"\b(?:reusable|shared|general[ -]purpose|common) (?:software )?(?:libraries|toolkits?|modules?|components?|frameworks?|utilities)\b",
         "The assignment reaches reusable components rather than only client-specific work.",
         "The client could claim control over components the provider relies on for other engagements."),
        ("excessive_ip_scope","Ownership beyond commissioned deliverables",r"\b(?:all|every|any and all) (?:.{0,25}?)?(?:intellectual property|IP|inventions?|software|works?|code|creations?)\b.{0,65}?\b(?:created|developed|made|produced)\b.{0,45}?\b(?:during|while|throughout)\b.{0,30}?(?:agreement|term|engagement|placement|contract)",
         "The ownership test is when the work is created, which can extend beyond the deliverables the client commissioned.",
         "Work produced during the engagement can become disputed even if it was outside the agreed scope."),
    )
    ownership = assignment.span(assignment.match(TAKE))
    inclusions = [assignment]
    if assignment in provisions:
        next_index = provisions.index(assignment) + 1
        if next_index < len(provisions) and provisions[next_index].match(
                r"^(?:(?:this|the assignment|the transfer|the claim)\s+)?(?:includes?|covers?|extends to)\b"):
            inclusions.append(provisions[next_index])
    for key,title,pattern,why,effect in scopes:
        scope = any_match(inclusions,pattern)
        if not scope:
            continue
        target = scope.match(pattern)
        prefix = scope.text[max(0,target.start()-75):target.start()]
        suffix = scope.text[target.end():target.end()+65]
        if re.search(QUALIFIED,prefix,re.I) or re.match(r"\s+(?:are |is )?(?:excluded|remain|belong to the (?:provider|freelancer|student))",suffix,re.I):
            continue
        add(key,title,category,"High",scope.span(target),why,effect,
            "Limit assignment to commissioned deliverables and reserve background and independent IP.",proposal,support=[ownership])
    immediate = assignment.match(IMMEDIATE)
    payment = assignment.match(PREPAY)
    gate = funding_condition(elsewhere)
    if immediate and (payment or gate or not re.search(r"\bdelivery\b",immediate[0],re.I)):
        add("immediate_ip_transfer","Ownership transfers immediately",category,"High",assignment.span(immediate),
            "The assignment takes effect on the stated creation, signing or delivery trigger.",
            "The provider gives up ownership when the trigger occurs, reducing leverage to resolve outstanding obligations.",
            "Make transfer take effect after full payment for the identified deliverables.",proposal,support=[ownership])
    if payment or (immediate and gate and not assignment.match(r"\b(?:after|upon) (?:receipt of )?(?:full|final|cleared) payment\b")):
        amounts = positions([gate],AMOUNT) if gate else []
        balance = f' of {amounts[0].quote()["text"]}' if amounts else ""
        relation = f" {location(gate.clause)} makes payment{balance} dependent on external funding." if gate else ""
        add("ip_payment_disconnect","Ownership can transfer before full payment",category,"High",
            assignment.span(payment or immediate),
            "The assignment can take effect before the provider collects the full fee." + relation,
            "The payer can obtain ownership while the provider remains unpaid." +
            (f" The balance{balance} may remain outstanding while financing is unresolved." if gate else ""),
            "Tie the assignment to receipt of full payment and preserve ownership until then.",proposal,
            support=[ownership, *([gate.span()] if gate else [])],financial=amounts)


def liability_risk(clause, provisions, elsewhere, add):
    cap = any_match(provisions, CAP)
    exception = any_match([*provisions, *elsewhere], CAP_EXCEPTION,r"\b(?:indemnif|clause|section|article|reimburse)")
    if exception and exception.clause != clause:
        exception = None
    duty = any_match(provisions, INDEMNITY, LOSS)
    no_cap = any_match(provisions, NO_CAP) if duty else None
    other_duties = [p for p in elsewhere if p.match(INDEMNITY) and p.match(LOSS)]
    allowed = set(clause["related"])
    if exception:
        allowed.update(p.clause["id"] for p in other_duties if exception.match(r"\bindemnif\w*\b"))
    proposal = ("Each party is responsible for losses to the extent caused by its own acts or omissions. "
                "Any indemnity is limited to defined third-party claims, is subject to the agreed aggregate liability cap, "
                "and excludes losses caused solely by the party seeking reimbursement.")
    if cap and exception:
        linked = [p for p in other_duties if p.clause["id"] in allowed]
        linked_ids = {p.clause["id"] for p in linked}
        unlimited = next((p for p in elsewhere if p.clause["id"] in linked_ids and p.match(NO_CAP)),None)
        caps = positions([cap],AMOUNT)
        amount = f' of {caps[0].quote()["text"]}' if caps else ""
        add("indemnity_cap_exception","General liability cap excludes another obligation","liability",
            "High" if linked else "Uncertain",exception.span(exception.match(
                CAP_EXCEPTION + r".{0,75}?(?:\b(?:clause|section|article)\s+\d+(?:\.\d+)*|\bindemnif\w*\b)") or exception.match(CAP_EXCEPTION)),
            f"The general liability limit{amount} has an exception."
            + (f" {location(linked[0].clause)} imposes reimbursement obligations." if linked else "")
            + (" The linked reimbursement has no monetary limit." if unlimited else ""),
            f"The general cap{amount} cannot be read as a ceiling on all exposure.",
            "Bring indemnification within the stated aggregate cap or agree a specific sublimit.",proposal,
            support=[cap.span(cap.match(CAP)), *caps, *(p.span() for p in linked[:1]), *([unlimited.span()] if unlimited else [])],
            financial=caps,uncertainty=None if linked else "Confirm the scope of the excluded provision.")
    if not duty:
        return
    fault = duty.match(SOLE_FAULT)
    if fault and not re.search(QUALIFIED,duty.text[max(0,fault.start()-35):fault.start()],re.I):
        add("client_fault_indemnity","Reimbursement for losses caused solely by the client","indemnification","Critical",duty.span(fault),
            "The reimbursement obligation expressly includes losses caused solely by the party seeking repayment.",
            "The provider could have to fund losses even when it did not contribute to them.",
            "Allocate losses according to fault and exclude the client's own losses where the provider has no responsibility.",
            proposal,support=[duty.span(duty.match(INDEMNITY)), *([no_cap.span()] if no_cap else [])])
    if not no_cap or no_cap.match(r"\b(?:never|shall not be|is not|not be) (?:uncapped|unlimited)\b"):
        return
    linked_cap = next((p for p in elsewhere if clause["id"] in p.clause["related"]
                      and p.match(CAP) and p.match(CAP_EXCEPTION)),None)
    if not linked_cap:
        linked_cap = next((p for p in elsewhere if p.match(CAP) and p.match(CAP_EXCEPTION)
                           and p.match(r"\bindemnif\w*\b")),None)
    if not linked_cap and clause["related"] and any(any_match([p],CAP) for p in elsewhere
                                                       if p.clause["id"] in clause["related"]):
        return  # The existing precedence check handles an unresolved referenced cap.
    if not linked_cap and (general := any_match(elsewhere,CAP)):
        add("indemnity_cap_precedence","Unclear application of the general liability cap","indemnification","Uncertain",
            no_cap.span(),"The reimbursement provision states that it has no monetary limit while another clause contains a general cap.",
            "The interaction between the general cap and this reimbursement duty is unresolved.",
            "State expressly whether the cap applies and identify the controlling provision.",proposal,
            support=[duty.span(),general.span()],financial=positions([general],AMOUNT),
            uncertainty="Review the cap, precedence language, and any incorporated schedules together.")
        return
    extra = [duty.span()]
    if linked_cap:
        extra.append(linked_cap.span())
    add("uncapped_financial_exposure","Indemnification without a monetary limit","indemnification","Critical",
        no_cap.span(), "The provider must reimburse the stated types of loss and the clause sets no monetary limit."
        + (f" {location(linked_cap.clause)} excludes the reimbursement obligation from the general cap." if linked_cap else ""),
        "The reimbursement exposure can exceed the contract fee and has no stated contractual maximum.",
        "Apply a defined aggregate cap and cover only specified losses caused by the provider.",proposal,support=extra)


def exit_and_control_risk(provisions, elsewhere, add):
    exit_term = any_match(provisions,EXIT)
    proposal = ("Either party may terminate on written notice. The client shall pay for work completed through "
                "termination and reimburse pre-approved non-cancellable costs. No fixed early-exit charge applies.")
    unpaid = any_match(provisions,UNPAID,COMPLETED)
    if exit_term and unpaid:
        add("termination_unpaid_work","Termination can leave completed work unpaid","termination","Critical",unpaid.span(),
            "The termination language permits withholding payment for work that has already been performed.",
            "The provider could lose the outstanding fees earned before termination.",
            "Preserve amounts earned through termination and condition retention of deliverables on payment.",proposal)
    charge = next((p for p in provisions if p.match(EXIT) and p.match(AMOUNT) and
                   p.match(r"\b(?:must pay|shall pay|owes?|penalty|charge|exit fee|is due|levy)\b") and
                   not p.match(r"\b(?:no (?:exit )?(?:fee|penalty)|(?:may|shall) not charge|(?:does not|need not) pay)\b")),None)
    if charge:
        figures = positions([charge],AMOUNT)
        amount = figures[0].quote()["text"]
        project = any_match(elsewhere,r"\b(?:total (?:project )?fee|contract (?:value|price)|project price|total compensation)\b",AMOUNT)
        comparison = positions([project],AMOUNT) if project else []
        total = comparison[0].quote()["text"] if comparison else None
        risk = "Critical" if total and above_contract_value(amount,total) else "High"
        amount_obligation = charge.match(r"\b(?:must pay|shall pay|owes?|penalty|charge|exit fee|is due|levy)\b.{0,155}")
        add("early_exit_fixed_charge","Fixed charge for early termination","termination",risk,charge.span(amount_obligation),
            f"The early exit clause charges {amount}." + (f" The stated project fee is {total}." if total else ""),
            "The charge can make leaving financially costly." +
            (f" The stated charge exceeds the {total} project fee." if risk == "Critical" else ""),
            "Remove the fixed charge or limit recovery to documented, proportionate costs with defined exceptions.",
            proposal,support=[charge.span(charge.match(EXIT)),*comparison],financial=[*figures,*comparison])
    restriction = any_match(provisions,POST,BAR,MARKET,DIRECTION)
    if restriction and not restriction.match(r"\b(?:conflicts? only|only (?:as to|direct|actual)|may freely|restriction does not apply)\b"):
        duration = restriction.match(DURATION)
        period = f" for {duration[0]}" if duration else ""
        prohibited = restriction.match(BAR + r".{0,125}?" + MARKET)
        add("broad_post_contract_restriction","Broad restriction on work after the agreement","non_compete","High",
            restriction.span(prohibited),f"The agreement bars the provider from working across the stated market{period} after it ends.",
            f"The restriction could reduce the provider's ability to earn income from other clients{period}.",
            "Remove the post-contract restriction or define a narrow, time-limited conflict protection.",
            "After this agreement ends, the provider may work for other clients, subject to the confidentiality duties in this agreement.",
            support=[restriction.span(mark) for mark in (duration,restriction.match(POST)) if mark],
            uncertainty="Obtain jurisdiction-specific advice on enforceability and scope.")
    change = any_match(provisions,CHANGE)
    unilateral = any_match(provisions,NO_CONSENT) if change else None
    if unilateral and unilateral.match(r"\b(?:neither party|no party|may not|shall not|cannot)\b"):
        return
    if change and unilateral:
        add("change_without_agreement","One party can change terms without consent","contract_modification","High",
            unilateral.span(unilateral.match(NO_CONSENT)),
            "The clause grants one side power to change commercial or performance terms without the other side's agreement.",
            "The provider may face changed payment terms or obligations after committing to the engagement.",
            "Make each change effective only after both parties agree in writing.",
            "A change to scope, payment, schedule or other terms is effective only in a written amendment approved by both parties.",
            support=[change.span()])


def above_contract_value(amount, total):
    def parts(value):
        match = re.fullmatch(r"([^\d]+?)\s*([\d,]+(?:\.\d+)?)", value)
        return (match[1].casefold(), float(match[2].replace(",",""))) if match else (None, 0)
    currency, charge = parts(amount)
    total_currency, contract = parts(total)
    return bool(currency and currency == total_currency and charge > contract)

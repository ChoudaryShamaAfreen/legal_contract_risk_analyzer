"""Produce fictional agreements with independently assigned provisional annotations."""
import argparse
import hashlib
import json
import random
import re
from pathlib import Path

from backend.app.config import TYPES
from scripts.download_datasets import DATA, save_json

# Each scenario changes the allocation of obligations. Templates have no law labels.
PAIR = {
    "liability": ("Liability", [
        ("Each party's total liability shall not exceed the fees paid under this agreement.", "Low", None),
        ("The Freelancer assumes unlimited liability for all direct and indirect losses, regardless of fault.", "Critical", "unlimited liability"),
        ("The Contractor bears uncapped liability, subject to Section {cap}.", "Uncertain", "uncapped liability"),
        ("Neither party is subject to unlimited liability. Total liability is capped at INR {fee}.", "Low", None),
        ("The Student is liable for all losses regardless of fault. The Organizer is liable only for fees received.", "Critical", "liable for all losses regardless of fault"),
        ("For accidental loss, each side bears up to INR {fee}. Losses outside the engagement must be borne by the party that caused them.", "Low", None),
        ("The receiving party accepts responsibility for all consequential and indirect damages without any monetary limit.", "High", "without any monetary limit"),
        ("Both sides must bear their own lost income and other indirect losses. Any remaining claim is limited to the agreed fee.", "Low", None),
        ("The Consultant's liability is uncapped. Any liability is subject to a cap of INR {fee}.", "Uncertain", "liability is uncapped"),
        ("For equipment damage, liability is limited to the lesser of repair cost or the stated deposit.", "Low", None),
    ], "Set a mutual cap and check any exclusions."),
    "payment_terms": ("Payment", [
        ("The Client shall pay invoices within {days} calendar days after receipt, with reasons for disputed amounts provided in writing.", "Low", None),
        ("Payment is conditional on the Client's sole approval and may be deferred indefinitely.", "High", "Payment is conditional on the Client's sole approval"),
        ("The Client shall pay undisputed invoices within 90 days of receipt.", "High", "within 90 days"),
        ("An upfront deposit is due on commencement. The balance falls due within {days} business days of delivery.", "Low", None),
        ("There will be no payment for work completed if the Client cancels the engagement.", "High", "no payment for work completed"),
        ("The first milestone is billed after the kickoff, the second on acceptance. Client pays each invoice within {days} days.", "Low", None),
        ("The Client may offset expenses it determines are related, without documenting or capping the deductions.", "Medium", "without documenting or capping the deductions"),
        ("The fee is INR {fee}. The Client may hold only the disputed invoice item pending written reconciliation.", "Low", None),
        ("Fees are subject to undefined approval. Another attachment describes a review process but is missing from this agreement.", "Uncertain", "Fees are subject to undefined approval"),
        ("Client releases the first instalment before work and the remainder on the dated milestones in the signed schedule.", "Low", None),
    ], "Define objective acceptance, invoice deadlines and payment for completed work."),
    "intellectual_property": ("Intellectual Property", [
        ("Each party retains its pre-existing intellectual property. Only the deliverables listed in the written scope transfer.", "Low", None),
        ("The Company shall own all projects developed by the Intern, including independent personal projects.", "High", "including independent personal projects"),
        ("The Client receives ownership of the final deliverables before full payment.", "High", "before full payment"),
        ("Only listed work product is assigned. Assignment becomes effective after full payment. The Contractor retains background code.", "Low", None),
        ("The Sponsor owns all research, including independent research produced before the project.", "High", "including independent research produced before the project"),
        ("The Student keeps prior inventions and grants a limited internal evaluation licence to the final prototype.", "Low", None),
        ("The assignment covers projects developed during the term. It is subject to an exceptions schedule that has not been attached.", "Uncertain", "subject to an exceptions schedule"),
        ("The Company may use the report internally. The researcher retains copyright and may publish results after a confidentiality review.", "Low", None),
        ("The Client reserves the right to include unlisted deliverables within the assignment at its sole discretion.", "High", "unlisted deliverables within the assignment"),
        ("The Contractor grants a limited licence for the specific campaign, while retaining templates and tooling for future work.", "Low", None),
    ], "List assigned work, preserve background rights and link transfer to payment."),
    "termination": ("Termination", [
        ("Either party can terminate with {days} days' written notice. Fees earned to date remain payable.", "Low", None),
        ("The Client may terminate without notice and return access credentials immediately.", "Medium", "Client may terminate without notice"),
        ("The Organizer may terminate at any time. The Student remains committed for the full term.", "High", "Student remains committed for the full term"),
        ("A party alleging a material breach will give written notice and a {days}-day cure period before terminating.", "Low", None),
        ("Early termination triggers a penalty of INR {fee}.", "High", "Early termination triggers a penalty"),
        ("The engagement ends on the specified date. Both sides may extend it by signed consent.", "Low", None),
        ("The Client may pause the agreement indefinitely, during which the Contractor must remain available.", "Medium", "must remain available"),
        ("On ending the contract, the parties agree on access revocation and documented handover. Accrued obligations survive.", "Low", None),
        ("This section allows immediate termination except where the rules of an attached programme otherwise apply.", "Uncertain", "except where the rules of an attached programme otherwise apply"),
        ("An affected party may end the contract after documented repeated missed milestones and ten business days' warning.", "Low", None),
    ], "Agree on mutual notice, cure and payment for accrued work."),
    "confidentiality": ("Confidentiality", [
        ("Confidential information excludes publicly available information and disclosures required by law.", "Low", None),
        ("The Contractor must treat all information, including publicly available information, as confidential.", "Medium", "including publicly available information"),
        ("The Student shall not disclose project materials to any regulator.", "High", "shall not disclose project materials to any regulator"),
        ("Recipients may share marked confidential material with professional advisers under duties of confidence.", "Low", None),
        ("All information exchanged shall remain confidential forever.", "Medium", "All information exchanged shall remain confidential forever"),
        ("Two years after disclosure, confidentiality ends for ordinary materials. Trade secrets remain protected while eligible.", "Low", None),
        ("The agreement refers to confidential material in a register that neither side has completed.", "Uncertain", "a register that neither side has completed"),
        ("Recipients may independently build similar tools if they do not use the other side's secrets.", "Low", None),
        ("The Student must obtain permission before seeking advice, including for an unrelated academic complaint.", "High", "including for an unrelated academic complaint"),
        ("At exit, each side returns the other's confidential materials. Legally required archival copies remain protected.", "Low", None),
    ], "Define covered information, a term and specific disclosure exceptions."),
    "scope_of_work": ("Scope of Work", [
        ("The work includes {task}, with two revision rounds. New work requires written change orders.", "Low", None),
        ("The Contractor shall provide unlimited revisions at the same fee until the Client is satisfied.", "High", "unlimited revisions"),
        ("The Intern receives a certificate at the discretion of the Company after submitting the assignment.", "Medium", "at the discretion"),
        ("The scope covers {task}. Completion requires a signed checklist and a final delivery meeting.", "Low", None),
        ("The Contractor shall perform any work requested by the Client without additional fees.", "High", "any work requested by the Client without additional fees"),
        ("A change order records the scheduling and cost impact before the worker accepts any additional request.", "Low", None),
        ("The deliverables will be described later in an unsigned work order.", "Uncertain", "described later in an unsigned work order"),
        ("The Organizer provides materials and workspace access before the participant starts the defined project.", "Low", None),
        ("The Client may refuse acceptance for any reason until a replacement is produced at the contractor's expense.", "High", "for any reason"),
        ("The participant delivers {task}. Acceptance is limited to the written quality checklist.", "Low", None),
    ], "Identify deliverables and price scope changes before performing them."),
}

EXTRAS = {
    "indemnification": ("Indemnity", "The Contractor shall indemnify the Client against all claims, including claims caused solely by the Client.", "all claims", "Limit indemnity to claims caused by the responsible party."),
    "exclusivity": ("Other Clients", "The Freelancer shall not work with any other clients during this contract, regardless of conflict.", "shall not work with any other clients", "Limit exclusivity to actual conflicts."),
    "non_compete": ("Future Work", "The Intern shall not work for any competitor for twelve months after completion.", "shall not work for any competitor", "Discuss removal or a narrower restriction."),
    "employment_bond": ("Training Charges", "The Intern must pay a mandatory training fee of INR {fee} before participation begins.", "mandatory training fee", "Ask the organizer to cover required training."),
    "contract_modification": ("Changes", "The Company may modify the agreement at any time without consent.", "without consent", "Require mutual written agreement."),
    "refund_policy": ("Refunds", "The Freelancer must refund all fees on demand after delivery.", "refund all fees on demand", "Tie refunds to prepaid unperformed work."),
    "automatic_renewal": ("Renewal", "This agreement automatically renews for six months unless the Contractor gives 90 days notice.", "automatically renews", "Require both parties to confirm renewal."),
    "data_privacy": ("Personal Data", "The Organizer may share the Student's personal data with any commercial partner for unrelated purposes.", "with any commercial partner", "Define specific purposes and recipients."),
    "working_hours": ("Working Hours", "The Intern must work 65 hours per week and attend unscheduled weekend calls.", "work 65 hours per week", "Agree on reasonable hours and time off."),
    "compensation_and_stipend": ("Stipend", "The stipend is to be determined at the Company's discretion.", "to be determined", "State the amount and dates in writing."),
    "scholarship_obligations": ("Scholarship", "The Student shall repay the entire scholarship if they withdraw, even for documented hardship.", "repay the entire scholarship", "Add prorating and hardship exceptions."),
    "ownership_of_deliverables": ("Deliverable Ownership", "Ownership of the editable files is transferred upon creation regardless of payment.", "regardless of payment", "Transfer ownership after payment."),
}
EXTRA_BALANCED = {
    "indemnification": ("Mutual Indemnity", "Each party will handle third-party claims caused by its own breach of confidentiality, up to the agreed cap."),
    "exclusivity": ("Other Clients", "The Freelancer may work with other clients and must disclose only a specific conflict involving this project."),
    "non_compete": ("Future Employment", "The Intern may take employment with a competitor after leaving. The duty to protect confidential material survives."),
    "employment_bond": ("Training Costs", "The Company pays for compulsory training. The Intern owes no repayment for leaving after completing the handover."),
    "contract_modification": ("Amendments", "A change to services or fees takes effect only when both parties sign a written amendment."),
    "refund_policy": ("Unused Deposit", "After cancellation, the Client receives a refund of the prepaid balance for work that was cancelled and never performed."),
    "automatic_renewal": ("Renewal", "The initial term expires on the stated date. The Organizer sends a new offer before any renewal takes effect."),
    "data_privacy": ("Personal Data", "Only the programme administrator may access the Student's application data, and will delete it after processing the final assessment."),
    "working_hours": ("Weekly Schedule", "The Intern's schedule is reviewed with the faculty mentor and limited to 20 hours per week during term."),
    "compensation_and_stipend": ("Stipend", "The Organization pays a stipend of INR {fee} on the final working day of each month and reimburses approved transit costs."),
    "scholarship_obligations": ("Award Eligibility", "If the Student withdraws, the unused portion returns to the fund after a written hardship review. Prior earned amounts remain with the recipient."),
    "ownership_of_deliverables": ("Background Assets", "The Client receives the listed exported files on cleared payment. The Contractor reserves reusable templates and tooling."),
}
EXTRA_CONDITIONAL = {
    "indemnification": ("Indemnity", "The receiving party covers claims relating to breaches by its subcontractors. The scope depends on a schedule of subcontractor activities that has not been provided.", "schedule of subcontractor activities"),
    "exclusivity": ("Other Work", "Projects listed in the client's conflict register are exclusive for the duration. No conflict register accompanies this agreement.", "No conflict register accompanies this agreement"),
    "non_compete": ("Restricted Services", "Restrictions on competing services apply in the locations listed in Appendix B. The supplied contract does not contain Appendix B.", "locations listed in Appendix B"),
    "employment_bond": ("Cost Recovery", "The training costs to be repaid are determined by a schedule of expenses. The schedule does not state actual charges or allowable deductions.", "schedule of expenses"),
    "contract_modification": ("Work Order Changes", "The project lead may amend any deliverable approved in a change register. The agreement does not name the person who approves register entries.", "does not name the person who approves"),
    "refund_policy": ("Refund Calculations", "The refundable amount follows the formula in the separate pricing sheet, which the client has not supplied.", "separate pricing sheet"),
    "automatic_renewal": ("Renewal Notice", "The term renews under the notice policy in the account portal. Neither the notice window nor a copy of the policy appears here.", "notice policy in the account portal"),
    "data_privacy": ("Data Sharing", "The parties may disclose personal data to purposes described in a data schedule. No version or date identifies the applicable schedule.", "purposes described in a data schedule"),
    "working_hours": ("Working Hours", "The Student will follow the placement timetable. No maximum or timetable is provided in the signed sections.", "No maximum or timetable is provided"),
    "compensation_and_stipend": ("Allowance", "The training allowance will follow the annual student grant schedule. The applicable grant schedule is unavailable.", "applicable grant schedule is unavailable"),
    "scholarship_obligations": ("Eligibility Review", "Eligibility depends on a programme handbook and its repayment annex. This copy does not identify the edition that applies.", "does not identify the edition"),
    "ownership_of_deliverables": ("Deliverable Ownership", "Title passes as described in the statement of work, but the ownership field in the supplied statement is blank.", "ownership field in the supplied statement is blank"),
}
TASKS = ["a usability study", "an inventory dashboard", "a fieldwork summary", "a prototype search interface",
         "an onboarding guide", "a specimen inventory", "a design system", "a translation pack",
         "a forecasting brief", "an accessibility audit", "a lab safety guide", "a data migration"]


def generate(seed, count):
    rng = random.Random(seed)
    kinds = ["internship_agreement","freelance_service_agreement","independent_contractor_agreement","nda",
             "scholarship_agreement","employment_bond","research_ip_agreement","consulting_agreement",
             "software_agreement","training_agreement"]
    directory = DATA / "synthetic"
    directory.mkdir(exist_ok=True)
    rows = []
    manifest = []
    for i in range(count):
        family = i % 10
        kind = kinds[(i + i // 10 * 3) % len(kinds)]
        split = "train" if family in {0,1,3,5,6,7,9} else "validation" if family == 2 else "test"
        role = "student" if kind in {"internship_agreement","scholarship_agreement","employment_bond",
                                    "research_ip_agreement","training_agreement"} else "freelancer"
        cid = f"SYN-{i+1:04}"
        params = {"fee":rng.randrange(10, 120)*1000,"days":rng.choice([10,14,21,28,30]),
                  "task":TASKS[(i//10+family)%len(TASKS)], "cap":8}
        snippets = [
            ("Parties", f"This agreement is between Fictional Organization {i+1} and Sample Participant {i+1}. The Participant is the {'Intern or Student' if role == 'student' else 'Contractor or Freelancer'}.", "other", None, None, None, []),
            ("Definitions and Term", f"Project means {params['task']}. The term is {rng.randint(2, 12)} months from the effective date on the signature page.", "other", None, None, None, []),
        ]
        for category, (heading, variants, suggestion) in PAIR.items():
            slot = (family + list(PAIR).index(category)*3) % len(variants)
            text, level, span = variants[slot]
            if category == "liability" and "Section" in text:
                params["cap"] = 9
            if (category == "payment_terms" and kind == "nda") or (category == "termination" and family == 8 and i % 3 == 2):
                continue
            if category == "scope_of_work" and kind == "nda":
                text, level, span = "The parties exchange information solely to evaluate a proposed engagement.", "Low", None
            snippets.append((heading, text.format(**params), category, level, span, suggestion, []))
        if any("subject to Section" in text for _,text,*_ in snippets):
            cap_section = len(snippets) + 1
            snippets = [(h,re.sub(r"Section \d+",f"Section {cap_section}",t),c,l,e,s,
                         [f"CL_{cap_section:03}"] if "subject to Section" in t else related)
                        for h,t,c,l,e,s,related in snippets]
            snippets.append(("Liability Exception","Despite any other term, project liability is capped at the fees actually paid, except for deliberate wrongdoing.",
                             "liability","Low",None,"Confirm the cap applies to the same party and obligation.",[]))
        extras = list(EXTRAS.items())
        j = (i*5+i//10) % len(extras)
        for extra_index, (key, (heading, text, span, suggestion)) in enumerate([extras[j], extras[(j+3) % len(extras)]]):
            if kind == "nda" and key in {"working_hours","compensation_and_stipend","refund_policy","scholarship_obligations"}:
                continue
            if role == "freelancer" and key in {"working_hours","compensation_and_stipend","scholarship_obligations","employment_bond"}:
                continue
            style = (i // 10 + family + extra_index) % 3
            if style == 0:
                heading, text = EXTRA_BALANCED[key]
                level, span = "Low", None
            elif style == 1:
                heading, text, span = EXTRA_CONDITIONAL[key]
                level = "Uncertain"
            else:
                level = "High" if key not in {"automatic_renewal","compensation_and_stipend"} else "Medium"
            snippets.append((heading,text.format(**params),key,level,span,suggestion,[]))
        if family != 5:
            snippets.append(("Disputes","Representatives will attempt to settle disputes in writing before proposing mediation. The parties will record any agreed procedure in writing.",
                             "dispute_resolution","Low",None,"Agree on a procedure and forum.",[]))
        snippets.append(("Signatures","Organizer or Client: ______________  Date: __________\nParticipant: ______________  Date: __________",
                         "other",None,None,None,[]))
        title = TYPES[kind].upper()
        text = title + "\n\n" + "\n\n".join(f"{k}. {item[0]}\n{item[1]}" for k,item in enumerate(snippets,1)) + "\n"
        path = directory / f"{cid}.txt"
        path.write_text(text,encoding="utf-8")
        manifest.append({"contract_id":cid,"contract_type":kind,"title":title,"data_origin":"synthetic",
                         "file":str(path.relative_to(DATA)),"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                         "split":split,"generation_template_id":f"scenario-v1-{family}","generation_seed":seed})
        for k,(heading,body,category,risk,span,suggestion,related) in enumerate(snippets,1):
            position = body.find(span) if span else None
            assert position != -1, (category,span,body)
            labels = [category]
            if category == "intellectual_property" and "deliverables" in body:
                labels.append("ownership_of_deliverables")
            rows.append({
                "record_id":f"{cid}-{k:03}","contract_id":cid,"contract_type":kind,"clause_id":f"CL_{k:03}",
                "clause_heading":heading,"clause_text":body,
                "surrounding_context":" ".join(item[1] for item in snippets[max(0,k-2):k+1] if item[1] != body),
                "related_clause_ids":related,"clause_category":labels,"risk_level":risk,
                "risk_type":category.replace("_"," ") if risk in {"Critical","High","Medium","Uncertain"} else None,
                "affected_party":role if risk not in {None,"Low"} else None,
                "evidence_span":span,"evidence_start":position,"evidence_end":position+len(span) if span else None,
                "plain_english_explanation":f"This section affects {heading.lower()}. {suggestion}" if risk not in {None,"Low"} else None,
                "potential_consequences":f"The {role} may have less flexibility or face additional obligations under this term." if risk in {"Critical","High","Medium"} else None,
                "negotiation_suggestion":suggestion,"suggested_alternative_clause":None,
                "source_dataset":"SFCRD","original_label":risk,"annotation_method":"provisional_template",
                "data_origin":"synthetic","license":"Project-authored synthetic research material",
                "reviewer_status":"automatically_annotated","generation_template_id":f"scenario-v1-{family}",
                "generation_seed":seed,"source_family":f"scenario-v1-{family}","split":split,
            })
    return rows, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=27)
    parser.add_argument("--count",type=int,default=90)
    args = parser.parse_args()
    path = DATA / "synthetic/annotations.jsonl"
    state = DATA / "manifests/generation.json"
    recipe = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    query = {"seed":args.seed,"count":args.count,"recipe_sha256":recipe,
             "method":"deterministic_template_composition","llm_prompt":None}
    if not 1 <= args.count <= 5000:
        parser.error("Choose 1–5000 synthetic documents.")
    if path.exists() and state.exists() and json.loads(state.read_text()) == query and \
            len(list((DATA/"synthetic").glob("SYN-*.txt"))) == args.count:
        print("Synthetic corpus is current.")
        return
    rows, manifest = generate(args.seed,args.count)
    temp = path.with_suffix(".jsonl.part")
    with temp.open("w",encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    temp.replace(path)
    expected = {row["contract_id"] for row in manifest}
    for old in (DATA/"synthetic").glob("SYN-*.txt"):
        if old.stem not in expected:
            old.unlink()
    save_json(DATA / "manifests/synthetic.json",manifest)
    save_json(state,query)
    print(f"{len(manifest)} synthetic documents and {len(rows)} raw rows")


if __name__ == "__main__":
    main()

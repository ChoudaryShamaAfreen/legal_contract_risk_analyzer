import io

import pymupdf
from docx import Document

from backend.app.analysis import screen
from backend.app.config import ROOT
from backend.app.explanations import explain_clause
from backend.app.extraction import extract
from backend.app.providers import compose_clause_explanation
from backend.app.retrieval import answer


def review(sample, role="freelancer"):
    path = ROOT / "sample_contracts/context_regression" / sample
    return screen(extract(path.name,path.read_bytes()),path.name,role,"auto","India")


def test_titles_nested_sections_and_signature_obligations():
    doc = Document()
    doc.add_paragraph("Creative Services Contract",style="Title")
    doc.add_paragraph("Internal review copy",style="Subtitle")
    doc.add_paragraph("Effective date: 2 May 2026. This agreement is between A (Client) and B (Designer).")
    doc.add_paragraph("The designer shall protect files received before signature.")
    doc.add_paragraph("1. Work")
    doc.add_paragraph("The designer will deliver the files.")
    doc.add_paragraph("1.1. Handover")
    doc.add_paragraph("The designer will archive the files.")
    doc.add_paragraph("Handover Inventory",style="List Number")
    doc.add_paragraph("Signature: ______")
    doc.add_paragraph("The client agrees to reimburse any outstanding expenses upon signing.")
    doc.sections[0].header.paragraphs[0].text = "Internal distribution"
    buffer = io.BytesIO()
    doc.save(buffer)
    result = extract("review.docx",buffer.getvalue())
    clauses = result["clauses"]
    assert any(c["section"] == "1.1" and c["parent_section"] == "1" for c in clauses)
    assert any(c["section"] == "1" and c["heading"] == "Handover Inventory" for c in clauses)
    assert all(c["page"] is None and c["paragraph"] for c in clauses)
    assert {m["kind"] for m in result["metadata"]} == {"title","subtitle","effective_date","parties","signature_label","header"}
    assert any("before signature" in c["text"] for c in clauses)
    assert any("upon signing" in c["text"] for c in clauses)
    assert all(result["text"][c["start"]:c["end"]]==c["text"] for c in clauses)


def test_pdf_continuation_and_repeated_furniture():
    doc = pymupdf.open()
    for i, content in enumerate([
        "1. Invoice\nThe provider shall invoice when work ships.",
        "The client must pay within 30 days.\n2. Term\nThe term lasts one year.",
    ],1):
        page = doc.new_page()
        page.insert_text((50,35),"Workshop services")
        page.insert_text((50,80),content)
        page.insert_text((50,780),f"Page {i} of 2")
    result = extract("review.pdf",doc.tobytes())
    assert [c["section"] for c in result["clauses"]] == ["1","2"]
    assert result["clauses"][0]["page_end"] == 2
    assert {m["kind"] for m in result["metadata"]} == {"header","page_number"}


def test_paraphrased_risks_link_to_original_evidence():
    result = review("freelancer-museum.txt")
    by_rule = {f["rule"]:f for f in result["findings"]}
    assert result["clauses"][0]["severity"] == "Low"
    assert {"external_funding_payment","final_payment_deadline_missing","unlimited_revisions",
            "unpaid_scope_expansion","scope_expansion_fixed_deadline","unrelated_project_ownership",
            "background_software_ownership","ip_payment_disconnect","indemnity_cap_exception",
            "client_fault_indemnity","uncapped_financial_exposure"} <= by_rule.keys()
    assert "USD 5,000" in by_rule["ip_payment_disconnect"]["financial_exposure"]
    assert by_rule["unlimited_revisions"]["related"] == ["C001"]
    assert by_rule["indemnity_cap_exception"]["related"] == ["C006"]
    for finding in by_rule.values():
        for span in [finding["evidence"],*finding.get("supporting_evidence",[])]:
            assert result["text"][span["start"]:span["end"]] == span["text"]
    chat = answer("What is the maximum liability and does the cap cover indemnification?",result)
    assert {cite["section"] for cite in chat["citations"]} == {"5","6"}
    assert "USD 7,500" in chat["answer"] and "no monetary limit" in chat["answer"]


def test_fair_ambiguous_and_student_provisions():
    fair = review("freelancer-balanced.txt")
    assert fair["overall"] == "Low"
    assert not fair["findings"]
    ambiguous = review("student-ambiguous.txt","student")
    assert ambiguous["overall"] == "Uncertain"
    student = review("student-placement.txt","student")
    assert {"external_funding_payment","termination_unpaid_work","early_exit_fixed_charge",
            "broad_post_contract_restriction","change_without_agreement"} <= {f["rule"] for f in student["findings"]}


def test_clause_explanation_cannot_add_amounts_citations_or_verdicts(monkeypatch):
    result = review("freelancer-museum.txt")
    clause = result["clauses"][3]

    def invention(payload,schema):
        assert payload["clause"]["text"] == clause["text"]
        assert any(link["section"] == "2" for link in payload["related"])
        return schema.model_validate({"choices":{
            finding["id"]:"You will receive USD 99 tomorrow under a statute." for finding in payload["findings"]
        }})

    import httpx
    from unittest.mock import Mock
    from pydantic import ValidationError

    previous = compose_clause_explanation
    def mocked(payload,schema):
        try:
            invention(payload,schema)
        except ValidationError:
            return None
        raise AssertionError("Unverified model text passed the output schema.")
    monkeypatch.setattr("backend.app.explanations.compose_clause_explanation",mocked)
    assert explain_clause(result,clause,[]) == []
    assert all(f["provenance"] == "deterministic" for f in clause["findings"])
    monkeypatch.setattr("backend.app.explanations.compose_clause_explanation",previous)
    monkeypatch.setenv("LLM_PROVIDER","ollama")
    monkeypatch.setattr("backend.app.providers.httpx.Client.post", Mock(return_value=httpx.Response(
        200,request=httpx.Request("POST","http://localhost"),
        json={"message":{"content":'{"choices":{"f1":"invented claim"}}'}})))
    assert explain_clause(result,clause,[]) == []

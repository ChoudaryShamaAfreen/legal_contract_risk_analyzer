from io import BytesIO

import pymupdf
import pytest
from docx import Document

from backend.app.analysis import screen
from backend.app.extraction import extract
from training.evaluate_reliability import evidence_metrics


MAIN = "The contractor must pay all third-party losses with no monetary limit, subject to Section 2."
CAP = "The contractor's liability is capped at the project fees."


def documents(kind, main=MAIN, cap=CAP):
    headings = ("1. Loss Allocation", "2. Maximum Exposure")
    if kind == "txt":
        text = f"{headings[0]}\r\n📝 {main}\f{headings[1]}\r\n{cap}"
        return text.encode("utf-8-sig")
    if kind == "docx":
        doc = Document()
        doc.add_heading(headings[0], 1)
        doc.add_paragraph(main.replace("all third-party", "all\u00a0third-party"))
        doc.add_heading(headings[1], 1)
        doc.add_paragraph(cap)
        output = BytesIO()
        doc.save(output)
        return output.getvalue()
    with pymupdf.open() as pdf:
        for heading, text in zip(headings, (main,cap)):
            pdf.new_page().insert_textbox((50,50,540,180),heading+"\n"+text,fontsize=12)
        return pdf.tobytes()


@pytest.mark.parametrize("extension,second_page",[("txt",2),("docx",None),("pdf",2)])
def test_linked_evidence_offsets_and_unicode(extension,second_page):
    name = f"linked.{extension}"
    parsed = extract(name,documents(extension))
    result = screen(parsed,name,"freelancer","independent_contractor_agreement","India")
    finding = next(f for f in result["findings"] if f["rule"]=="linked_exposure_review")
    assert finding["severity"] == "Uncertain"
    assert len(finding["supporting_evidence"]) == 2
    assert finding["evidence"]["text"] == "no monetary limit"
    linked = finding["supporting_evidence"][1]
    assert linked["page"] == second_page
    assert linked["clause_id"] != finding["clause_id"]
    assert linked["clause_id"] in finding["related"]
    for item in [finding["evidence"], *finding["supporting_evidence"]]:
        assert parsed["text"][item["start"]:item["end"]] == item["text"]
        clause = next(c for c in parsed["clauses"] if c["start"] <= item["start"] < item["end"] <= c["end"])
        assert item["page"] == clause["page"]
        assert item["text"] != clause["text"]


def test_manual_evidence_scores_handle_overlap_and_multiple_spans():
    scores = evidence_metrics([("pay direct losses now", [(0,3),(11,17)],[(0,3),(11,15)])])
    assert scores["exact"]["f1"] == .5
    assert scores["token"]["f1"] == 1
    assert scores["character"]["precision"] == 1
    assert scores["character"]["recall"] == 7/9


def test_unlimited_language_that_expressly_denies_liability():
    name = "narrow.txt"
    doc = extract(name,b"1. Liability\nThe contractor has no unlimited liability. Liability is capped at the total commission fee.")
    result = screen(doc,name,"freelancer","independent_contractor_agreement","India")
    assert not any(item["severity"]=="Critical" for item in result["findings"])


def test_provider_uses_only_exact_attributable_excerpts(monkeypatch):
    from backend.app.providers import select_evidence

    snippet = {"id":"C1","text":"The project invoice is payable within 30 calendar days."}
    proposed = {"ids":["C1"],"excerpts":{"C1":"payable within 30 calendar days"}}
    monkeypatch.setattr("backend.app.providers.request_json",lambda *args:(proposed,"ollama"))
    assert select_evidence("When must an invoice be paid?",[snippet],False)[2] == proposed["excerpts"]
    proposed["excerpts"]["C1"] = "payable within 90 calendar days"
    assert select_evidence("When must an invoice be paid?",[snippet],False)[2] == {}

import csv
import io
import json
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .config import DISCLAIMER, LEVELS, TYPES

NAVY = colors.HexColor("#10213A")
BLUE = colors.HexColor("#2D55A3")


def safe_csv(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def clause_location(clause):
    if clause.get("page"):
        end = clause.get("page_end")
        return f'pages {clause["page"]}–{end}' if end and clause["page"] != end else f'page {clause["page"]}'
    if clause.get("paragraph"):
        end = clause.get("paragraph_end")
        return f'paragraphs {clause["paragraph"]}–{end}' if end and clause["paragraph"] != end else f'paragraph {clause["paragraph"]}'
    return ""


def report(analysis, fmt, knowledge=None):
    by_id = {clause["id"]:clause for clause in analysis["clauses"]}
    def label(clause):
        return f'Clause {clause["section"]} · {clause["heading"]}' if clause.get("section") else clause["heading"]

    if fmt == "json":
        return json.dumps(analysis, indent=2, ensure_ascii=False).encode(), "application/json"
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Clause", "Page", "Severity", "Category", "Rule", "Evidence", "Start", "End", "Explanation", "Consequence", "Negotiation", "Suggested wording", "Section", "Location", "Supporting evidence", "Amounts", "Provenance", "Related clauses", "Reason", "Review needed"])
        for clause in analysis["clauses"]:
            for finding in clause["findings"] or [{}]:
                evidence = finding.get("evidence", {})
                row = [clause["heading"], clause["page"], finding.get("severity", clause["severity"]),
                       finding.get("category", ", ".join(clause["categories"])), finding.get("rule"),
                       evidence.get("text"), evidence.get("start"), evidence.get("end"),
                       finding.get("explanation", clause["explanation"]), finding.get("consequence"),
                       finding.get("suggestion"), finding.get("alternative"), clause.get("section"), clause_location(clause),
                       "\n".join(f'{label(by_id[span["clause_id"]])} · {span["text"]}'
                                 for span in finding.get("supporting_evidence",[]) if span["clause_id"] in by_id),
                       ", ".join(finding.get("financial_exposure",[])), finding.get("provenance","deterministic"),
                       ", ".join(label(by_id[id]) for id in finding.get("related",[]) if id in by_id),
                       finding.get("reason"), finding.get("uncertainty")]
                writer.writerow([safe_csv(value) for value in row])
        return buffer.getvalue().encode("utf-8-sig"), "text/csv"
    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    styles["Title"].textColor = NAVY
    styles["Title"].alignment = 0
    styles["Heading2"].textColor = BLUE
    styles["BodyText"].leading = 15
    story = []
    def p(value, style="BodyText"):
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style])
    story.extend([p("CONTRACTGUARD AI", "Heading2"), p("Contract screening report", "Title"),
                  p(analysis["name"], "Heading2"), p(f'{TYPES[analysis["contract_type"]]}  ·  {analysis["role"].title()}  ·  {analysis["jurisdiction"]}'),
                  p(f'Classifier: {analysis["classifier"]}'), Spacer(1, 6*mm),
                  p(f'Overall screening risk  ·  {analysis["overall"]}', "Heading2"), p(analysis["summary"])])
    table = Table([list(LEVELS), [analysis["counts"][level] for level in LEVELS]], colWidths=[32*mm]*5, hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),NAVY),("TEXTCOLOR",(0,0),(-1,0),colors.white),
                               ("BACKGROUND",(0,1),(-1,1),colors.HexColor("#EDF3FB")),("ALIGN",(0,0),(-1,-1),"CENTER"),
                               ("TOPPADDING",(0,0),(-1,-1),9),("BOTTOMPADDING",(0,0),(-1,-1),9)]))
    story.extend([Spacer(1, 4*mm), table, Spacer(1, 4*mm), p("Evidence-backed findings", "Heading2")])
    if not analysis["findings"]:
        story.append(p("The configured screening rules found no evidence-backed risks."))
    for finding in analysis["findings"]:
        e = finding["evidence"]
        clause = by_id[finding["clause_id"]]
        location = clause_location(clause)
        heading = " · ".join(part for part in (finding["severity"],finding.get("title") or
                              finding["category"].replace("_"," ").title(),label(clause),location) if part)
        provenance = f'Ollama {finding.get("explanation_model")}' if finding.get("provenance") == "ollama" else "Deterministic screening"
        supporting = [p(f'{label(by_id[span["clause_id"]])} · “{span["text"]}”')
                      for span in finding.get("supporting_evidence", []) if span["clause_id"] in by_id]
        story.append(KeepTogether([
            p(heading,"Heading3"), p(f'“{e["text"]}”'), *supporting, p(finding["explanation"]),
            p(f'Why it was flagged · {finding["reason"]}'), p(f'Consequence · {finding["consequence"]}'),
            *([p("Relevant amounts · " + ", ".join(finding["financial_exposure"]))] if finding.get("financial_exposure") else []),
            p(f'Negotiation · {finding["suggestion"]}'), p(f'Suggested wording · {finding["alternative"]}'),
            *([p("Review needed · " + finding["uncertainty"])] if finding.get("uncertainty") else []),
            p("Explanation source · " + provenance), Spacer(1, 2*mm)]))
    story.append(p("Potentially missing protections", "Heading2"))
    story.extend([p(f'{item["title"]}: {item["suggestion"]}') for item in analysis["missing"]] or [p("No gaps appeared on the configured checklist.")])
    story.append(p("Scope and sources", "Heading2"))
    story.extend([p(warning) for warning in analysis["warnings"]])
    story.append(p("Risk level is the highest supported screening severity across the clauses. Uncertain flags may require human review."))
    published = {row["id"]:row for row in (knowledge or []) if row.get("id") and row.get("url")
                 and row.get("annotation_status") == "source_checked"
                 and row.get("jurisdiction") == analysis["jurisdiction"]}
    cited = dict.fromkeys(source["id"] for finding in analysis["findings"]
                          for source in finding.get("legal_sources",[]) if source["id"] in published)
    if cited:
        references = [
            f'<link href={quoteattr(published[key]["url"])} color="#2D55A3">'
            f'{escape(published[key]["title"])} · section {escape(published[key]["section"])}</link>'
            for key in cited
        ]
        story.append(p("Legal sources cited for review", "Heading3"))
        story.append(Paragraph(" · ".join(references),styles["BodyText"]))
    story.append(p(DISCLAIMER))
    def footer(canvas, doc):
        canvas.setFillColor(NAVY)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(19*mm, 12*mm, "ContractGuard AI  /  Contract screening")
        canvas.drawRightString(doc.pagesize[0]-19*mm, 12*mm, str(doc.page))
    SimpleDocTemplate(buffer, leftMargin=19*mm, rightMargin=19*mm, topMargin=18*mm, bottomMargin=20*mm).build(
        story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue(), "application/pdf"

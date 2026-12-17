"""Collect the licensed template corpus and track public sources excluded from ingestion."""
import argparse
import json
from html import unescape
import re
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from backend.app.extraction import extract
from scripts.download_datasets import DATA, fetch, save_json

SOURCES = [
    {"id":"bonterms_nda", "organization":"Bonterms", "title":"Bonterms Mutual NDA 1.0",
     "contract_type":"nda", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://bonterms.com/download-center/mutual-nda",
     "download_url":"https://bonterms.com/wp-content/uploads/2021/09/Bonterms-Mutual-NDA-Cover-Page-Version-1.pdf",
     "extension":".pdf"},
    {"id":"bonterms_cover", "organization":"Bonterms", "title":"Bonterms Mutual NDA 1.0 cover page",
     "contract_type":"nda", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://bonterms.com/download-center/mutual-nda",
     "download_url":"https://bonterms.com/wp-content/uploads/2022/02/Bonterms-MutualNDA-Cover-Page-Version-1.pdf",
     "extension":".pdf"},
    {"id":"bonterms_psa", "organization":"Bonterms", "title":"Bonterms Professional Services Agreement 1.2",
     "contract_type":"freelance_service_agreement", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://bonterms.com/download-center/professional-services-agreement",
     "download_url":"https://bonterms.com/wp-content/uploads/2023/07/Bonterms-Professional-Services-Agreement-PSA-Version-1.2.pdf",
     "extension":".pdf"},
    {"id":"bonterms_psa_github", "organization":"Bonterms", "title":"Bonterms Professional Services Agreement 1.2",
     "contract_type":"freelance_service_agreement", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://github.com/Bonterms/Professional-Services-Agreement/blob/a31fc2a697900e32a0105a6eb469cb4def067e31/README.md",
     "download_url":"https://raw.githubusercontent.com/Bonterms/Professional-Services-Agreement/a31fc2a697900e32a0105a6eb469cb4def067e31/Professional-Services-Agreement%20V1.2.md",
     "extension":".md"},
    {"id":"bonterms_nda_github", "organization":"Bonterms", "title":"Bonterms Mutual NDA 1.0",
     "contract_type":"nda", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://github.com/Bonterms/Mutual-NDA/blob/1b6e3a67176d47bbb89633bd4ec2be2c32d6cacf/README.md",
     "download_url":"https://raw.githubusercontent.com/Bonterms/Mutual-NDA/1b6e3a67176d47bbb89633bd4ec2be2c32d6cacf/Mutual-NDA.md",
     "extension":".md"},
    {"id":"common_paper_psa", "organization":"Common Paper", "title":"Common Paper Professional Services Agreement",
     "contract_type":"freelance_service_agreement", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://github.com/CommonPaper/PSA",
     "download_url":"https://raw.githubusercontent.com/CommonPaper/PSA/3fb650a72d229f6d6e6d64abebae5e83c6699535/psa.md",
     "extension":".md"},
    {"id":"common_paper_nda", "organization":"Common Paper", "title":"Common Paper Mutual NDA",
     "contract_type":"nda", "jurisdiction":None, "license":"CC BY 4.0",
     "source_url":"https://github.com/CommonPaper/mutual-nda",
     "download_url":"https://raw.githubusercontent.com/CommonPaper/mutual-nda/2a3068b6c0ab6015c440f541d5b215bc3ac2f4cb/Mutual-NDA.md",
     "extension":".md"},
    {"id":"aicte", "organization":"AICTE / NIELIT", "title":"AICTE Internship Policy and synopsis",
     "contract_type":"internship_agreement","jurisdiction":"India","license":"Template redistribution terms unconfirmed",
     "source_url":"https://nielit.gov.in/haridwar/haridwar/haridwar/haridwar/sites/default/files/headquarter/pdf/AICTE%20Internship%20Policy.pdf"},
    {"id":"michigan", "organization":"University of Michigan", "title":"Internship Training Agreement",
     "contract_type":"internship_agreement","jurisdiction":None,"license":"Redistribution terms unconfirmed",
     "source_url":"https://global.umich.edu/international-collaborations/templates-and-forms/"},
    {'id': 'common_paper', 'organization': 'Common Paper / OpenAgreements', 'title': 'Common Paper Independent Contractor Agreement', 'contract_type': 'independent_contractor_agreement', 'jurisdiction': None, 'license': 'CC BY 4.0', 'source_url': 'https://github.com/open-agreements/open-agreements/tree/a02356e3459bb6675368bfb3c11ffa6f9638bb3f/templates/common-paper-cc-by-4.0/common-paper-independent-contractor-agreement', 'download_url': 'https://raw.githubusercontent.com/open-agreements/open-agreements/a02356e3459bb6675368bfb3c11ffa6f9638bb3f/templates/common-paper-cc-by-4.0/common-paper-independent-contractor-agreement/template.docx', 'extension': '.docx'},
    {'id': 'common_paper_oneway', 'organization': 'Common Paper / OpenAgreements', 'title': 'Common Paper One-Way NDA', 'contract_type': 'nda', 'jurisdiction': None, 'license': 'CC BY 4.0', 'source_url': 'https://github.com/open-agreements/open-agreements/tree/a02356e3459bb6675368bfb3c11ffa6f9638bb3f/templates/common-paper-cc-by-4.0/common-paper-one-way-nda', 'download_url': 'https://raw.githubusercontent.com/open-agreements/open-agreements/a02356e3459bb6675368bfb3c11ffa6f9638bb3f/templates/common-paper-cc-by-4.0/common-paper-one-way-nda/template.docx', 'extension': '.docx'},
    {'id': 'common_paper_dpa', 'organization': 'Common Paper', 'title': 'Common Paper Data Processing Agreement', 'contract_type': 'software_agreement', 'jurisdiction': None, 'license': 'CC BY 4.0', 'source_url': 'https://github.com/CommonPaper/DPA', 'download_url': 'https://raw.githubusercontent.com/CommonPaper/DPA/9f1c40d3fb0bb900397a919d058a9c0870f6b0f0/DPA.md', 'extension': '.md'},
    {'id': 'common_paper_design-partner-agreement', 'organization': 'Common Paper', 'title': 'Common Paper Design Partner Agreement', 'contract_type': 'design_agreement', 'jurisdiction': None, 'license': 'CC BY 4.0', 'source_url': 'https://github.com/CommonPaper/Design-Partner-Agreement', 'download_url': 'https://raw.githubusercontent.com/CommonPaper/Design-Partner-Agreement/ab676a7a4b68ae84f1cfdba9f49a514d3aaa6694/design-partner-agreement.md', 'extension': '.md'},
    {'id': 'startup_india_trainee', 'organization': 'Startup', 'title': 'Startup India Trainee Agreement', 'contract_type': 'training_agreement', 'jurisdiction': 'India', 'license': 'Publicly viewable. Redistribution permission for the form was not established.', 'source_url': 'https://www.startupindia.gov.in/content/dam/invest-india/Templates/public/Tools_templates/internal_templates/startup_trainee_agreement_sample.pdf'},
    {'id': 'aptransco_bond', 'organization': 'APTRANSCO', 'title': 'APTRANSCO internship confidentiality and indemnity form', 'contract_type': 'employment_bond', 'jurisdiction': 'India', 'license': 'Publicly viewable. Redistribution permission for the form was not established.', 'source_url': 'https://aptransco.gov.in/aptransco-internship-policy.pdf'},
    {"id":"edgar", "organization":"SEC EDGAR", "title":"Company-filed contract exhibits",
     "contract_type":"independent_contractor_agreement","jurisdiction":None,"license":"Verify third-party licenses and redact personal identifiers",
     "source_url":"https://www.sec.gov/edgar/search/","data_origin":"real_public"},
]


def extract_template(path):
    if path.suffix != ".md":
        return extract(path.name,path.read_bytes())
    text = unescape(re.sub(r"</?span\b[^>]*>", "", path.read_text()))
    text = re.sub(r"(?m)^#+[ \t]+", "", text).replace("**", "")
    section = None
    lines = []
    for line in text.splitlines():
        match = re.match(r"^(\s*)(\d+)\. (.*)", line)
        if match and not match[1]:
            section = match[2]
        elif match and section:
            line = f"{section}.{match[2]} {match[3]}"
        lines.append(line)
    return extract(path.with_suffix(".txt").name,"\n".join(lines).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached-only",action="store_true",help="Refresh counts for cached artifacts without network access.")
    parser.add_argument("--only", action="append", choices=[row["id"] for row in SOURCES])
    args = parser.parse_args()
    manifest = DATA / "manifests/templates.json"
    prior = {r["id"]:r for r in json.loads(manifest.read_text())} if manifest.exists() else {}
    rows = []
    for source in SOURCES:
        if args.only and source["id"] not in args.only and source["id"] in prior:
            rows.append(prior[source["id"]])
            continue
        row = {"data_origin":"public_template",**source,"extraction_status":"excluded","status":"excluded","records":0}
        if "download_url" in row:
            details = None
            name = row["id"] + row["extension"]
            path = DATA / "templates" / name
            if (args.cached_only or (args.only and row["id"] not in args.only)) and (not path.exists() or prior.get(row["id"],{}).get("status")!="downloaded"):
                rows.append(prior.get(row["id"], row))
                continue
            try:
                url = row["download_url"]
                if args.cached_only:
                    details = json.loads(path.with_suffix(path.suffix+".metadata.json").read_text())
                else:
                    host = urlparse(url)
                    robot = RobotFileParser(f"{host.scheme}://{host.netloc}/robots.txt")
                    robot.read()
                    if not robot.can_fetch("ContractGuardAI",url):
                        raise ValueError("robots.txt does not allow collection.")
                    details = fetch(url,path)
                document = extract_template(path)
                text_path = path.with_suffix(".txt")
                text_path.write_text(document["text"], encoding="utf-8")
                row.update({k:v for k,v in details.items() if k != "source_url"},
                           extraction_status="extracted",status="downloaded",records=len(document["clauses"]),
                           file=str(path.relative_to(DATA)), text_file=str(text_path.relative_to(DATA)))
            except Exception as error:
                row.update(extraction_status="failed",status="failed",reason=f"{type(error).__name__}: {error}")
                if details and details.get("source_url") == row["download_url"]:
                    row.update({k:v for k,v in details.items() if k != "source_url"})
                    if path.suffix == ".pdf" and not path.read_bytes().startswith(b"%PDF-"):
                        path.unlink(missing_ok=True)
                        path.with_suffix(".pdf.metadata.json").unlink(missing_ok=True)
        else:
            row["reason"] = row["license"]
        rows.append(row)
        print(row["id"], row["status"], row["records"])
    save_json(DATA / "manifests/templates.json", rows)


if __name__ == "__main__":
    main()

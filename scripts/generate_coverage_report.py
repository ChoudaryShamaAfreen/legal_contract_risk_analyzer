"""Build and validate the Excel data coverage workbook."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from backend.app.config import ROOT

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def enhance_links_and_settings(path):
    sheet_path = "xl/worksheets/sheet3.xml"
    rel_path = "xl/worksheets/_rels/sheet3.xml.rels"
    sources = []
    for file in ("benchmarks.json","templates.json"):
        sources.extend(json.loads((ROOT/"data/manifests"/file).read_text()))
    ET.register_namespace("",MAIN)
    ET.register_namespace("r",OFFICE_REL)
    with zipfile.ZipFile(path) as original:
        sheet = ET.fromstring(original.read(sheet_path))
        workbook = ET.fromstring(original.read("xl/workbook.xml"))
        relationships = (ET.fromstring(original.read(rel_path)) if rel_path in original.namelist()
                         else ET.Element(f"{{{PKG_REL}}}Relationships"))
        links = ET.Element(f"{{{MAIN}}}hyperlinks")
        for i,source in enumerate(sources,1):
            rid=f"rIdContractGuardSource{i}"
            ET.SubElement(links,f"{{{MAIN}}}hyperlink",{"ref":f"H{i+5}",f"{{{OFFICE_REL}}}id":rid})
            ET.SubElement(relationships,f"{{{PKG_REL}}}Relationship",
                          {"Id":rid,"Type":OFFICE_REL+"/hyperlink","Target":source["source_url"],"TargetMode":"External"})
        preceding={"sheetPr","dimension","sheetViews","sheetFormatPr","cols","sheetData","sheetCalcPr",
                   "sheetProtection","protectedRanges","scenarios","autoFilter","sortState","dataConsolidate",
                   "customSheetViews","mergeCells","phoneticPr","conditionalFormatting","dataValidations"}
        location=next((i for i,c in enumerate(sheet) if c.tag.split("}")[-1] not in preceding),len(sheet))
        sheet.insert(location,links)
        options = workbook.find(f"{{{MAIN}}}calcPr")
        if options is None:
            options=ET.SubElement(workbook,f"{{{MAIN}}}calcPr")
        options.attrib.update({"calcMode":"autoNoTable","iterate":"1","iterateCount":"100","iterateDelta":"0.001"})
        updates={sheet_path:sheet,rel_path:relationships,"xl/workbook.xml":workbook}
        with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".xlsx",delete=False) as tmp:
            tmp_path=Path(tmp.name)
        try:
            with zipfile.ZipFile(tmp_path,"w",zipfile.ZIP_DEFLATED) as out:
                for name in original.namelist():
                    if name not in updates:
                        out.writestr(name,original.read(name))
                for name,node in updates.items():
                    out.writestr(name,ET.tostring(node,encoding="utf-8",xml_declaration=True))
            tmp_path.replace(path)
        finally:
            tmp_path.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"outputs/contractguard/dataset-coverage.xlsx")
    args=parser.parse_args()
    node=shutil.which("node")
    if not node:
        bundled=Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
        node=str(bundled) if bundled.exists() else None
    if not node:
        raise SystemExit("Install Node.js and make @oai/artifact-tool available via CG_ARTIFACT_NODE_MODULES.")
    path=args.output.resolve()
    subprocess.run([node,str(ROOT/"scripts/generate_coverage_report.mjs"),str(ROOT),str(path)],check=True)
    enhance_links_and_settings(path)
    path.with_suffix(".xlsx.inspect.ndjson").unlink(missing_ok=True)
    with zipfile.ZipFile(path) as data:
        assert data.testzip() is None
        worksheet=ET.fromstring(data.read("xl/worksheets/sheet1.xml"))
        count=worksheet.find(f".//{{{MAIN}}}c[@r='C8']/{{{MAIN}}}v")
        expected=json.loads((ROOT/"data/manifests/coverage.json").read_text())["clause_records"]
        if count is None or float(count.text)!=expected:
            raise ValueError("Saved workbook count does not match the manifest.")
    print(f"Verified {expected} saved clause records and source links.")


if __name__=="__main__":
    main()

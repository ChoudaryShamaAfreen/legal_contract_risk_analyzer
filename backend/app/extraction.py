import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .config import MAX_BYTES, MAX_TEXT

NUMBERED = re.compile(
    r"^(?:(?:section|article|clause)\s+)?(?P<number>\d{1,3}(?:\.\d{1,3})*(?:\([a-zivx]+\))*)"
    r"(?:[.)]|[ \t]*[-:])?[ \t]+(?P<body>\S.*)$", re.I
)
NESTED = re.compile(r"^\((?P<number>[a-zivx]+|\d+)\)\s+(?P<body>\S.*)$", re.I)
REFERENCE = re.compile(r"\b(?:sections?|clauses?|articles?)\s+(\d{1,3}(?:\.\d{1,3})*(?:\([a-zivx]+\))*)", re.I)
OPERATIVE = re.compile(
    r"\b(?:shall|must|may(?!\s+\d)|will|agrees? to|is (?:required|liable|entitled|prohibited)|"
    r"are (?:required|liable|entitled)|(?:fees?|payments?) (?:are|is) due|"
    r"(?:is|are) (?:excluded|permitted|payable|due)|(?:remains?|retains?|acknowledges?|grants?|consents?|waives?|undertakes?|appoints?)|takes effect)\b", re.I
)
SIGNATURE = re.compile(
    r"^(?:for and on behalf of .+|signed by .+|signatures?|witness(?:es)?|"
    r"(?:client(?: representative)?|freelancer|contractor|student|sponsor|name|date|"
    r"title|signed|signature|witness|authori[sz]ed signatory)\s*:\s*(?:[^.!?]+)?)$", re.I
)
DATE = re.compile(r"^(?:effective(?: date)?|dated|date of agreement|agreement date|as of)\b", re.I)
PARTIES_LINE = re.compile(r"^(?:this .{0,60}?(?:agreement|contract)|agreement|contract)\s+(?:is |made |entered )*(?:into )?(?:by and )?between\b|^(?:between|and between|parties)\s*[: ]", re.I)
PAGE = re.compile(r"^(?:page\s+\d+(?:\s+of\s+\d+)?|[-–— ]*\d+[-–— ]*)$", re.I)
ADDRESS = re.compile(r"^(?:(?:(?:client|freelancer|contractor|registered|mailing)\s+)?address\s*:|\d+\s+.+\b(?:road|street|avenue|lane|drive|boulevard)\b)", re.I)
TITLE = re.compile(r"\b(?:agreement|contract|terms of (?:service|engagement)|memorandum of understanding|offer letter|nda)\b", re.I)
INTRO = re.compile(r"^(?:whereas|recitals?|background|introduction|in witness whereof|the parties (?:agree|hereby agree) as follows)\b", re.I)
SUBTITLE = re.compile(r"^(?:fictional|sample|draft|for (?:application|discussion|review|testing)|version|template)\b", re.I)


def safe_name(value: str) -> str:
    name = Path(value.replace("\\", "/")).name
    path = Path(name)
    stem = re.sub(r"[^\w. ()-]", "_", path.stem).strip(" .") or "contract"
    return stem[:110] + path.suffix.lower()


def pdf_pages(data: bytes) -> list[str]:
    if not data.startswith(b"%PDF-"):
        raise ValueError("The file does not have a valid PDF signature.")
    try:
        import pymupdf
    except ImportError:
        if not shutil.which("pdftotext"):
            raise ValueError("Install PyMuPDF for PDF extraction.") from None
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "contract.pdf"
            path.write_bytes(data)
            result = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                    capture_output=True, timeout=20, check=True)
            return result.stdout.decode().removesuffix("\f").split("\f")
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass or doc.page_count > 200:
            raise ValueError("Provide an unlocked PDF with at most 200 pages.")
        pages = []
        for page in doc:
            text = page.get_text(sort=True)
            if not text.strip() and os.getenv("OCR_ENABLED") == "1":
                text = page.get_text(textpage=page.get_textpage_ocr(language="eng", dpi=150))
            pages.append(text)
        return pages


def docx_numbering(doc):
    from docx.oxml.ns import qn

    root = doc.part.numbering_part.element
    abstracts = {item.get(qn("w:abstractNumId")):item for item in root.findall(qn("w:abstractNum"))}
    definitions = {item.get(qn("w:numId")):item for item in root.findall(qn("w:num"))}
    counters = {}

    def attr(element, name):
        child = element.find(qn(f"w:{name}")) if element is not None else None
        return child.get(qn("w:val")) if child is not None else None

    def label(paragraph):
        candidates = [paragraph._p.pPr]
        if paragraph.style:
            candidates.append(paragraph.style.element.find(qn("w:pPr")))
        props = next((item.numPr for item in candidates if item is not None and item.numPr is not None),None)
        if props is None or props.numId is None:
            return None
        num_id = str(props.numId.val)
        definition = definitions.get(num_id)
        abstract = abstracts.get(attr(definition,"abstractNumId"))
        if abstract is None:
            return None
        level = props.ilvl.val if props.ilvl is not None else 0
        levels = {int(item.get(qn("w:ilvl"))):item for item in abstract.findall(qn("w:lvl"))}
        if level not in levels or attr(levels[level],"numFmt") in {"bullet","none"}:
            return None
        overrides = {int(item.get(qn("w:ilvl"))):item for item in definition.findall(qn("w:lvlOverride"))}
        counts = counters.setdefault(num_id,{})
        counts[level] = counts.get(level, int(attr(overrides.get(level),"startOverride") or
                                             attr(levels[level],"start") or "1")-1) + 1
        for key in list(counts):
            if key > level:
                del counts[key]

        def render(hit):
            depth = int(hit[1])-1
            value = counts.get(depth,int(attr(levels.get(depth),"start") or "1"))
            fmt = attr(levels.get(depth),"numFmt")
            if fmt in {"lowerLetter","upperLetter"} and 1 <= value <= 26:
                return chr((96 if fmt == "lowerLetter" else 64)+value)
            if fmt in {"lowerRoman","upperRoman"} and 1 <= value <= 3999:
                roman = ""
                for size,symbol in ((1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),(100,"C"),(90,"XC"),
                                    (50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")):
                    count,value = divmod(value,size)
                    roman += symbol * count
                return roman.lower() if fmt == "lowerRoman" else roman
            return str(value)

        pattern = attr(levels[level],"lvlText") or f"%{level+1}"
        visible = re.sub(r"%([1-9])",render,pattern).strip().rstrip(".")
        visible = re.sub(r"^(?:section|article|clause)\s+","",visible,flags=re.I)
        return visible.rstrip(")") if not visible.startswith("(") else visible

    return label


def docx_blocks(data: bytes):
    from docx import Document
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 1500 or sum(item.file_size for item in entries) > 30 * 1024 * 1024:
            raise ValueError("The expanded DOCX is too large.")
        if "word/document.xml" not in archive.namelist():
            raise ValueError("The archive is not a DOCX document.")
    doc = Document(io.BytesIO(data))
    blocks = []
    list_label = docx_numbering(doc)
    for item in doc.iter_inner_content():
        if hasattr(item, "text"):
            blocks.append((item.text, item.style.name if item.style else "", list_label(item)))
        else:
            for row in item.rows:
                blocks.extend((paragraph.text, paragraph.style.name if paragraph.style else "", list_label(paragraph))
                              for cell in row.cells for paragraph in cell.paragraphs)
    furniture = []
    visited = set()
    for section in doc.sections:
        for kind in ("header", "footer"):
            for part in (getattr(section, kind), getattr(section, "first_page_" + kind),
                         getattr(section, "even_page_" + kind)):
                if part.is_linked_to_previous or part.part.partname in visited:
                    continue
                visited.add(part.part.partname)
                furniture.extend({"kind":kind,"text":p.text,"start":None,"end":None,
                                  "page":None,"paragraph":None}
                                 for p in part.paragraphs if p.text.strip())
    return blocks, furniture


def docx_text(data: bytes) -> str:
    blocks, _ = docx_blocks(data)
    return "\n\n".join(text for text, _, _ in blocks)


def extract(name: str, data: bytes) -> dict:
    suffix = Path(name).suffix.lower()
    if suffix not in {".pdf", ".docx", ".txt"}:
        raise ValueError("Upload a PDF, DOCX or UTF-8 TXT file.")
    if not data or len(data) > MAX_BYTES:
        raise ValueError("The file is empty or exceeds the size limit.")
    blocks, furniture = None, []
    try:
        if suffix == ".pdf":
            pages = pdf_pages(data)
        elif suffix == ".docx":
            blocks, furniture = docx_blocks(data)
            pages = ["\n\n".join(value for value, _, _ in blocks)]
        else:
            pages = data.decode("utf-8-sig").split("\f")
    except ValueError:
        raise
    except Exception:
        raise ValueError("The document could not be read. Check its format or password protection.") from None
    if len(pages) > 200:
        raise ValueError("Provide at most 200 pages.")
    text = "\n\f\n".join(pages)
    if len(text) > MAX_TEXT:
        raise ValueError("The extracted text exceeds the character limit.")
    if len(re.findall(r"[^\W\d_]", text)) < 15 or "\x00" in text:
        raise ValueError("No usable contract text was found. Scanned PDFs may need OCR.")
    warnings = []
    if suffix == ".pdf" and any(not page.strip() for page in pages):
        warnings.append("One or more pages have no extracted text. Review the original for scans or omitted content.")
    if len(re.findall(r"\b\w+\b", text)) < 45:
        warnings.append("The document is short and may be incomplete.")
    clauses, metadata = structure(pages, suffix == ".pdf" or len(pages) > 1, blocks, pdf=suffix == ".pdf")
    if len(clauses) > 1500:
        raise ValueError("The document contains more than 1,500 segments. Upload it in smaller parts.")
    if not clauses:
        warnings.append("No contractual clauses were identified in the extracted text.")
    return {"text":text,"clauses":clauses,"metadata":metadata + furniture,"warnings":warnings}


EXTRACTION_VERSION = 2


def structure(pages, has_pages, blocks=None, *, pdf=False):
    lines = []
    if blocks is not None:
        offset = 0
        for paragraph, (value, style, label) in enumerate(blocks, 1):
            for match in re.finditer(r"[^\r\n]+", value):
                lines.append((match[0], offset + match.start(), None, paragraph, style, False, None, label if match.start() == 0 else None))
            offset += len(value) + 2
    else:
        offset, paragraph = 0, 0
        for page, value in enumerate(pages, 1):
            matches = list(re.finditer(r"[^\r\n]+", value))
            matches = [m for m in matches if m[0].strip()]
            previous = 0
            for index, match in enumerate(matches):
                blank = bool(re.search(r"\n[ \t\r]*\n", value[previous:match.start()]))
                if index == 0 or blank:
                    paragraph += 1
                edge = "header" if index == 0 else "footer" if index == len(matches)-1 else None
                lines.append((match[0], offset + match.start(), page if has_pages else None,
                              paragraph, "", blank, edge if pdf else None, None))
                previous = match.end()
            offset += len(value) + 3
    text = "\n\f\n".join(pages)
    repeated = {}
    for value, _, page, _, _, _, edge, _ in lines:
        if edge and not OPERATIVE.search(value) and not NUMBERED.match(value.strip()):
            repeated.setdefault((edge,value.strip()), set()).add(page)
    clauses, metadata = [], []
    current = None
    main = None

    for value, position, page, paragraph, style, blank, edge, auto_label in lines:
        stripped = value.strip()
        if not stripped:
            continue
        start = position + len(value) - len(value.lstrip())
        end = start + len(stripped)
        number = NUMBERED.match(stripped)
        nested = NESTED.match(stripped) if main and not number else None
        operative = OPERATIVE.search(stripped)
        style = style.casefold()
        kind = None
        if not number and not nested and not auto_label:
            if len(repeated.get((edge,stripped), ())) > 1:
                kind = edge
            elif PAGE.fullmatch(stripped):
                kind = "page_number"
            elif not operative and SIGNATURE.fullmatch(stripped) and (clauses or "_" in stripped or ":" not in stripped):
                kind = "signature_label"
            elif not operative and ADDRESS.match(stripped):
                kind = "address"
            elif not clauses and current is None and not operative:
                if DATE.match(stripped):
                    kind = "effective_date"
                elif PARTIES_LINE.match(stripped) or re.match(
                        r"^(?:client|freelancer|contractor|student|sponsor)\s*:",stripped,re.I):
                    kind = "parties"
                elif style == "subtitle" or SUBTITLE.match(stripped):
                    kind = "subtitle"
                elif style == "title" or (len(stripped) <= 120 and TITLE.search(stripped) and not PARTIES_LINE.match(stripped)):
                    kind = "title"
                elif INTRO.match(stripped) or (stripped.endswith((".",":")) and not re.match(r"^[A-Z][A-Za-z &/-]+:",stripped)):
                    kind = "introductory_text"
        if kind:
            # Keep distinct metadata fields even when an author puts the date and parties in one paragraph.
            pieces = [(kind, start, end)]
            if kind == "effective_date" and (party := re.search(r"(?<=[.!?])\s+(?=This (?:agreement|contract)\b)", stripped,re.I)):
                if PARTIES_LINE.match(stripped[party.end():]):
                    pieces = [(kind,start,start+party.start()),("parties",start+party.end(),end)]
            for label, left, right in pieces:
                metadata.append({"kind":label,"text":text[left:right],"start":left,"end":right,
                                 "page":page,"paragraph":paragraph})
            if kind not in {"header","footer","page_number"}:
                current = None
            continue

        match = number or nested
        section = match["number"] if match else auto_label
        parent = None
        if nested or (auto_label and auto_label.startswith("(") and main):
            parent, section = main, f"{main}({section.strip('(').strip(')')})"
        elif section:
            parent = section.rsplit(".",1)[0] if "." in section else section.split("(",1)[0] if "(" in section else None
            if parent is None:
                main = section
        body = match["body"] if match else stripped
        label, separator, inline = body.partition(":")
        titled = (style.startswith("heading") or
                  (not operative and len(body) <= 95 and (body.isupper() or
                   (current is None and not body.endswith((".", "!", "?"))))) or
                  (bool(separator and inline.strip()) and len(label) <= 55 and not OPERATIVE.search(label)))
        heading = label if separator and len(label) <= 70 else body
        if section and (OPERATIVE.search(heading) or len(heading) > 95):
            heading = ""
        paragraph_break = current and paragraph != current["paragraph_end"] and (blocks is not None or blank)
        if section or titled or current is None or (paragraph_break and not current["section"] and OPERATIVE.search(current["text"])):
            current = {"id":f"C{len(clauses)+1:03}","section":section,"parent_section":parent,
                       "heading":heading[:95].strip() if section or titled else "",
                       "text":text[start:end],"start":start,"end":end,"page":page,"page_end":page,
                       "paragraph":paragraph,"paragraph_end":paragraph,"related":[],
                       "locations":[{"start":start,"end":end,"page":page,"paragraph":paragraph}]}
            clauses.append(current)
        else:
            current.update(text=text[current["start"]:end], end=end, page_end=page, paragraph_end=paragraph)
            previous = current["locations"][-1]
            if previous["paragraph"] == paragraph and previous["page"] == page:
                previous["end"] = end
            else:
                current["locations"].append({"start":start,"end":end,"page":page,"paragraph":paragraph})

    sections = {c["section"]: c["id"] for c in clauses if c["section"]}
    for clause in clauses:
        clause["related"] = sorted({sections[s] for s in REFERENCE.findall(clause["text"])
                                    if s in sections and sections[s] != clause["id"]})
        if not clause["heading"]:
            clause["heading"] = "Provision" if clause["section"] else clause["text"].splitlines()[0][:72]
    return clauses, metadata


def segment(pages: list[str], has_pages: bool = True) -> list[dict]:
    return structure(pages, has_pages)[0]

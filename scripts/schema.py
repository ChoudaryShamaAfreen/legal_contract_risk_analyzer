import hashlib
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from backend.app.config import CATEGORIES, LEVELS


class ClauseRecord(BaseModel):
    record_id: str
    contract_id: str
    contract_type: str
    clause_id: str
    clause_heading: str
    clause_text: str = Field(min_length=1)
    surrounding_context: str = ""
    related_clause_ids: list[str] = Field(default_factory=list)
    clause_category: list[str] = Field(default_factory=list)
    risk_level: str | None = None
    risk_type: str | None = None
    affected_party: str | None = None
    evidence_span: str | None = None
    evidence_start: int | None = None
    evidence_end: int | None = None
    plain_english_explanation: str | None = None
    potential_consequences: str | None = None
    negotiation_suggestion: str | None = None
    suggested_alternative_clause: str | None = None
    jurisdiction: str | None = None
    source_url: str | None = None
    source_dataset: str
    original_label: str | list[str] | None = None
    annotation_method: str
    data_origin: Literal["real_public","public_template","synthetic"]
    license: str
    reviewer_status: Literal["unreviewed","automatically_annotated","human_reviewed","legally_reviewed"]
    annotation_confidence: float | None = Field(default=None, ge=0, le=1)
    generation_template_id: str | None = None
    generation_seed: int | None = None
    source_family: str
    split: Literal["train","validation","test","unassigned"]

    @model_validator(mode="after")
    def consistent(self):
        if not set(self.clause_category) <= set(CATEGORIES):
            raise ValueError("Unknown category.")
        if self.risk_level and self.risk_level not in LEVELS:
            raise ValueError("Unknown severity.")
        if self.evidence_span is not None:
            if (self.evidence_start is None or self.evidence_end is None or
                    not 0 <= self.evidence_start < self.evidence_end <= len(self.clause_text) or
                    self.clause_text[self.evidence_start:self.evidence_end] != self.evidence_span):
                raise ValueError("Evidence offsets do not match the exact text.")
        elif self.evidence_start is not None or self.evidence_end is not None:
            raise ValueError("Evidence offsets require evidence.")
        if self.data_origin == "synthetic" and (self.source_url or not self.generation_template_id or self.generation_seed is None):
            raise ValueError("Synthetic records require local generation metadata.")
        if self.data_origin != "synthetic" and not self.source_url:
            raise ValueError("Public records require provenance.")
        return self


def canonical(text):
    text = re.sub(r"^\d+(?:\.\d+)*[.)]\s*", "", text)
    text = re.sub(r"\b\d+(?:[,.-]\d+)*\b", "#", text.lower())
    return " ".join(re.findall(r"[a-z]+|#", text))


def fingerprint(text):
    return hashlib.sha256(canonical(text).encode()).hexdigest()


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        return [ClauseRecord.model_validate_json(line).model_dump() for line in stream if line.strip()]

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .config import CATEGORIES, TYPES

Severity = Literal["Critical", "High", "Medium", "Low", "Uncertain"]
Role = Literal["student", "freelancer", "client", "organizer", "other"]
Jurisdiction = Literal["Unconfirmed", "India", "Other"]


class Options(BaseModel):
    role: Role = "freelancer"
    contract_type: str = "auto"
    jurisdiction: Jurisdiction = "Unconfirmed"

    @field_validator("contract_type")
    @classmethod
    def valid_type(cls, value):
        if value not in TYPES and value != "auto":
            raise ValueError("Choose a supported contract type.")
        return value


class ContractSummary(BaseModel):
    id: str
    name: str
    created: datetime
    status: Literal["uploaded", "extracting", "analyzing", "complete", "failed"]
    error: str | None
    progress: int
    options: Options
    overall: Severity | None
    counts: dict[str, int] | None
    duplicate_of: str | None = None


class Evidence(BaseModel):
    text: str
    start: int
    end: int
    page: int | None
    paragraph: int | None = None


class SupportingEvidence(Evidence):
    clause_id: str


class Finding(BaseModel):
    clause_id: str
    category: str
    severity: Severity
    rule: str
    evidence: Evidence
    supporting_evidence: list[SupportingEvidence] = Field(default_factory=list)
    explanation: str
    consequence: str
    suggestion: str
    alternative: str
    reason: str
    affected_party: str
    related: list[str]
    confidence: float | None
    title: str | None = None
    financial_exposure: list[str] = Field(default_factory=list)
    obligations: list[str] = Field(default_factory=list)
    uncertainty: str | None = None
    provenance: Literal["deterministic", "ollama"] = "deterministic"
    explanation_model: str | None = None
    legal_sources: list[dict] = Field(default_factory=list)


class ContractTerm(SupportingEvidence):
    kind: Literal["amount", "duration", "deadline"]
    context: str


class Metadata(BaseModel):
    kind: str
    text: str
    start: int | None
    end: int | None
    page: int | None
    paragraph: int | None


class SourceLocation(BaseModel):
    start: int
    end: int
    page: int | None
    paragraph: int | None


class Clause(BaseModel):
    id: str
    section: str | None
    heading: str
    text: str
    start: int
    end: int
    page: int | None
    related: list[str]
    parent_section: str | None = None
    page_end: int | None = None
    paragraph: int | None = None
    paragraph_end: int | None = None
    locations: list[SourceLocation] | None = None
    terms: list[ContractTerm] = Field(default_factory=list)
    categories: list[str]
    classifier_categories: list[str] | None = None
    confidence: float | None
    classifier: str
    findings: list[Finding]
    severity: Severity
    explanation: str
    risk_model: dict | None = None


class MissingProtection(BaseModel):
    title: str
    suggestion: str
    severity: Severity


class Analysis(Options):
    name: str
    parties: list[str]
    metadata: list[Metadata] = Field(default_factory=list)
    clauses: list[Clause]
    counts: dict[str, int]
    overall: Severity
    findings: list[Finding]
    missing: list[MissingProtection]
    warnings: list[str]
    text: str
    classifier: str
    summary: str


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=1200, pattern=r"\S")
    external_consent: bool = False


class Citation(BaseModel):
    id: str
    title: str
    text: str
    clause_id: str | None = None
    page: int | None = None
    start: int | None = None
    end: int | None = None
    jurisdiction: str | None = None
    section: str | None = None
    url: str | None = None
    effective_date: str | None = None
    retrieved_at: str | None = None
    source_date: str | None = None
    source_kind: str | None = None
    annotation_status: str | None = None


class Answer(BaseModel):
    answer: str
    citations: list[Citation]
    uncertain: bool
    mode: str
    generation: dict | None = None


class ChatEntry(Answer):
    question: str


class CompareRequest(BaseModel):
    original_id: str
    revised_id: str


class Review(BaseModel):
    clause_category: list[str] = Field(min_length=1, max_length=len(CATEGORIES))
    risk_level: Severity | None
    plain_english_explanation: str = Field(max_length=4000)
    decision: Literal["approved", "rejected"]

    @field_validator("clause_category")
    @classmethod
    def valid_categories(cls, value):
        if not set(value) <= set(CATEGORIES):
            raise ValueError("Unknown category.")
        return list(dict.fromkeys(value))

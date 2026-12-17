import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

TYPES = {
    "internship_agreement": "Internship agreement",
    "internship_offer_letter": "Internship offer letter",
    "placement_agreement": "Placement agreement",
    "training_agreement": "Training agreement",
    "employment_bond": "Employment bond",
    "freelance_service_agreement": "Freelance services agreement",
    "independent_contractor_agreement": "Independent contractor agreement",
    "nda": "Non-disclosure agreement",
    "scholarship_agreement": "Scholarship agreement",
    "research_ip_agreement": "Research and intellectual property agreement",
    "consulting_agreement": "Consulting agreement",
    "software_agreement": "Software development agreement",
    "design_agreement": "Design and content agreement",
    "other": "Other agreement",
}
CATEGORIES = (
    "intellectual_property", "confidentiality", "payment_terms", "liability",
    "indemnification", "termination", "non_compete", "exclusivity",
    "employment_bond", "dispute_resolution", "scope_of_work", "contract_modification",
    "refund_policy", "automatic_renewal", "data_privacy", "working_hours",
    "compensation_and_stipend", "scholarship_obligations", "ownership_of_deliverables",
    "other",
)
LEVELS = ("Critical", "High", "Medium", "Low", "Uncertain")
DISCLAIMER = "Contract screening for awareness and negotiation. Seek professional legal advice for decisions about enforceability or signing."
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
MAX_TEXT = int(os.getenv("MAX_CONTRACT_CHARS", "300000"))
ROLES = ("student", "freelancer", "client", "organizer", "other")
JURISDICTIONS = ("Unconfirmed", "India", "Other")

MONGODB_DEFAULT_URI = "mongodb://localhost:27017"
MONGODB_DEFAULT_DATABASE = "contractguard_ai"

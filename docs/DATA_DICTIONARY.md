# SFCRD clause dictionary

The stable schema is `scripts/schema.py`. JSONL retains each object and its list fields. CSV stores lists as JSON strings. Parquet uses typed columns and represents original labels as lists to support multi-label publisher evidence and earlier scalar labels. Missing values mean the applicable source or annotation does not supply the field.

| Field | Definition |
| --- | --- |
| `record_id`, `contract_id`, `clause_id` | Row, agreement and section identifiers. |
| `contract_type`, `clause_heading`, `clause_text` | Agreement type, extracted heading and text. |
| `surrounding_context`, `related_clause_ids` | Nearby text and explicitly related sections. |
| `clause_category` | List of supported taxonomy labels. Empty means no mapped label. |
| `risk_level`, `risk_type`, `affected_party` | Provisional severity, issue type and side that bears the consequences. |
| `evidence_span`, `evidence_start`, `evidence_end` | Exact substring and zero-based, half-open Unicode character offsets within `clause_text`. |
| `plain_english_explanation`, `potential_consequences` | Annotation text and practical effect, when available. |
| `negotiation_suggestion`, `suggested_alternative_clause` | Proposed negotiation priority and wording, when available. |
| `jurisdiction`, `source_url`, `source_dataset`, `license` | Source metadata; fictional examples have no external source links. |
| `original_label`, `annotation_method`, `annotation_confidence` | Publisher or provisional label, annotation method and optional confidence. |
| `data_origin` | `real_public`, `public_template` or `synthetic`. |
| `reviewer_status` | `unreviewed`, `automatically_annotated`, `human_reviewed` or `legally_reviewed`. |
| `generation_template_id`, `generation_seed` | Synthetic recipe and seed. Generation prompts and options are in manifests and draft metadata. |
| `source_family`, `split` | Leakage prevention group and assigned train, validation, test or unassigned split. |

Benchmark labels and mapping dictionaries are preserved in `scripts/preprocess_datasets.py`. Label mappings apply only to supported source labels. UNFAIR-ToS annotations encode benchmark unfairness types. ContractNLI annotations describe entailment, contradiction and absence. Neither uses the SFCRD severity scale.

The research database uses `dataset_partition` to distinguish SFCRD, official ContractNLI test evidence and unassigned drafts. The dataset files retain source documentation and exact evidence offsets. [Coverage and provenance](DATASET_CARD.md)

# Student and Freelancer Contract Risk Dataset

SFCRD supports English-language clause classification, evidence extraction and provisional risk review. The dataset combines licensed templates, publisher-labeled NDA evidence and fictional student and freelance agreements. [Coverage manifest](../data/manifests/coverage.json) · [Excel workbook](../outputs/contractguard/dataset-coverage.xlsx)

## Composition

| Origin | SFCRD agreements | Usable SFCRD clauses | Labels |
| --- | ---: | ---: | --- |
| Real public NDAs | 478 | 5,445 | Publisher evidence mapped to confidentiality and intellectual property |
| Licensed Common Paper and Bonterms templates | 8 | 261 | Template text with no reviewed severity annotation |
| Fictional agreements | 474 | 3,088 | Draft category, risk and evidence annotations where available |
| **Total** | **960** | **8,794** | |
| Separate official ContractNLI test | 123 | 1,374 | Held-out mapped publisher evidence with no severity labels |
| Separate frozen wording challenge | 29 fictional excerpts | 29 | Provisional severity, source categories, and manually selected evidence anchors |

The source pool contained 607 ContractNLI NDAs. SFCRD uses 417 official training and 61 development documents after exact document deduplication and reserves the full official 123-document test cohort, including 47 SEC filing-derived documents. Mapped spans come from entailed or contradicted publisher hypotheses. Their purpose is category/evidence evaluation. The release carries CC BY 4.0 and publisher download terms. [ContractNLI release and terms](https://stanfordnlp.github.io/contract-nli/) · [Koreeda and Manning, 2021](https://aclanthology.org/2021.findings-emnlp.164/)

The 474 fictional agreements include 90 legacy drafts and 384 new agreements in 48 scenario families. The additional families cover pay, unpaid work, scholarship eligibility and clawbacks, employment bonds, IP assignment, portfolio rights, confidentiality, unequal terms, conditional exceptions and contradictions across linked sections. Each family stays within one split. Families share some drafting mechanisms, which can lead to overoptimistic model results. Deduplication removed 3,933 of 12,727 candidate rows. The frozen synthetic audit found that the 484 expansion test clauses all reused a drafting mechanism present in training. Exact held-out NDA evidence overlaps are blocked from training and validation. The audit measures approximate wording overlap using character n-gram cosine similarity. [Dataset quality audit](../reports/dataset-quality-audit.json)

The six Common Paper sources are the Professional Services Agreement, Mutual NDA, Independent Contractor Agreement, One-Way NDA, Data Processing Agreement and Design Partner Agreement. This pass added two CC BY 4.0 Bonterms forms from pinned publisher repositories. The Professional Services Agreement and Mutual NDA contributed 97 raw and 93 usable clauses. The pinned source, version, digest and extraction count are in the manifest. [Bonterms PSA license](https://github.com/Bonterms/Professional-Services-Agreement/blob/a31fc2a697900e32a0105a6eb469cb4def067e31/README.md) · [Bonterms Mutual NDA license](https://github.com/Bonterms/Mutual-NDA/blob/1b6e3a67176d47bbb89633bd4ec2be2c32d6cacf/README.md) Startup India trainee and APTRANSCO internship forms, university materials and an AICTE synopsis were excluded from the contract training corpus because redistribution permission was unconfirmed. No licensed corpus of individually executed student agreements was acquired. [Template source manifest](../data/manifests/templates.json) · [Common Paper standards](https://commonpaper.com/standards/)

The search also reviewed the Indian National Overseas Scholarship scheme and publicly visible student intellectual-property and university research materials. Their source pages did not establish redistribution rights for the relevant contract forms. [Scholarship scheme](https://nosmsje.gov.in/nosmsje/public/images/Scheme-guidelines-2025-26.pdf) · [Student IP example](https://www.fire.org/sites/default/files/2021/01/22161552/FIRE-Letter-to-Department-of-Education-Free-Speech-Hotline-re-Babson-College-January-21-2021.pdf#page=156) · [UC Berkeley agreement templates](https://globalengagement.berkeley.edu/agreement-templates)

## Coverage

The SFCRD split contains 6,834 train, 1,189 validation, 510 test and 261 unassigned clauses. Severity coverage is 145 Critical, 1,099 High, 523 Medium, 768 Low, 538 Uncertain and 5,721 unlabeled. The coverage manifest records all 14 contract types and all 20 supported categories. Confidentiality has the largest category count at 5,114 and scholarship obligations have 21. Clause categories can overlap. Real documents are concentrated in NDAs. [Full type and category distributions](../data/manifests/coverage.json)

## Benchmark audit

| Benchmark | Local source units | Prepared units | Original labels |
| --- | ---: | ---: | --- |
| CUAD | 510 contracts and 20,910 questions | 13,823 positive spans, 3,881 mapped to project categories | 41 review categories |
| LEDGAR | 80,000 provisions | 80,000 rows, 15,787 mapped to project categories | 100 provision labels |
| UNFAIR-ToS | 9,414 sentences | 9,414 rows, 850 mapped to project categories | 8 unfairness categories |
| ContractNLI | 607 NDAs | 607 documents, 17 hypotheses, 6,819 admitted mapped spans across SFCRD and held-out evaluation | 3 inference outcomes |
| LegalBench `contract_qa` | 88 examples | 8 official train and 80 test examples | 2 answers |

Original labels, processed counts, licenses and source splits are recorded in the audit. LEDGAR contributes a stratified category-classification cohort. CUAD, UNFAIR-ToS and LegalBench preserve their native labels and tasks. LegalBench licensing varies by task, and this project retains the CC BY 4.0 `contract_qa` task. LexGLUE has a CC BY 4.0 repository tag. Consult underlying benchmark terms before redistribution. [Full benchmark audit](../data/manifests/benchmark-audit.json) · [CUAD](https://huggingface.co/datasets/theatticusproject/cuad) · [LexGLUE](https://huggingface.co/datasets/coastalcph/lex_glue) · [LegalBench](https://hazyresearch.stanford.edu/legalbench/tasks/contract_qa.html)

The separately authored 29-excerpt challenge was checksum-frozen before the risk changes and kept outside SFCRD and all training splits. Its labels and evidence are provisional. The project author also implemented the screening update. Independent legal review remains pending. The 80-item blinded packet includes context, provenance and reviewer fields. [Review protocol](ANNOTATION_REVIEW.md) · [Measured evaluation](../reports/EXPERIMENTS.md)

## Final evaluation and residual shortcuts

The final pass validates all 8,794 rows and the grouped source splits. It also validates 1,374 held-out evidence spans from 123 official ContractNLI test documents. The 16 new fictional mechanisms and the two development regressions remain outside SFCRD, model training and the existing MongoDB research counts. The 16-case set was checksummed before running the updated screening engine. Its authorship and labels are project-side. [Final evaluation cases](../data/evaluation/final-mechanisms.jsonl) · [Development regressions](../data/evaluation/evidence-development.jsonl)

The formatting-only audit found no literal label-field or `[SEP]` markers in the sampled clause fields. Formatting alone reached 0.823 macro F1 on the 510 fictional severity rows. The optional context input was present for 311 of 325 sampled Uncertain training rows and zero of 1,075 other severity rows. The deployed LegalBERT category model uses plain clause text. Future severity research in the Colab notebook uses clause text. Repeated mechanisms and length/punctuation cues can still inflate results. [Training feature audit](../reports/final-training-feature-audit.json)

Additional source checks located model contracts and student publication forms. No newly inspected executed student or freelance agreement had verified reuse permission for the contract text and suitable scope. No new executed agreements were added. [New York City freelance sample](https://www.nyc.gov/assets/dca/downloads/pdf/workers/Model-Contract-Freelance.pdf) · [University of Ottawa publication agreement](https://www.uottawa.ca/library/sites/g/files/bhrskd381/files/2024-06/uottawa-student-agreement-oer-and-cc-licence-on-coursework.pdf)

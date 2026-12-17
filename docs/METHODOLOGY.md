# Methodology

## Severity rubric

| Level | Screening definition |
| --- | --- |
| Critical | Explicit, potentially severe and uncapped exposure on the selected side or both sides, without an apparent limiting provision. |
| High | A material transfer of cost, compensation, work opportunity or ownership supported by the wording. |
| Medium | A meaningful imbalance, discretionary obligation, or adverse term primarily affecting the other side in the selected review. |
| Low | No material issue found by the configured checks in that clause. |
| Uncertain | Relevant evidence is limited, ambiguous, conflicting or qualified by another provision. |

A clause is counted once at its highest supported severity. The document uses the maximum of Critical, High and Medium, then Uncertain, then Low. Missing protections are separate checklist observations. Classifier confidence describes a category signal. Confidence and severity measure different things.

## Contextual screening

The system checks how the obligation, responsible party, monetary exposure, negation, scope and explicit exceptions interact. It preserves exact excerpts and checks explicitly linked sections for limits and conflicting timing. An apparent conflict between a cap and an uncapped obligation is marked Uncertain with linked clauses. Rule findings always carry exact offsets into the extracted contract. The supervised severity signal may request human review without asserting a specific factual risk. Supported protections and disclosed gaps depend on contract type. The user confirms governing jurisdiction before the assistant can retrieve Indian legal sources. The same screening rubric applies across jurisdiction choices.

## Classification and evaluation

Fine-tuned LegalBERT and general BERT use a multi-label head for the taxonomy. Each long input is split into overlapping token windows. Inference aggregates 70% max and 30% mean probabilities for clause categories. The optional severity classifier averages window probabilities. Training weights minority classes and masks unsupported categories in publisher-labeled NDA and LEDGAR rows in its loss. Validation selects a prediction threshold and best checkpoint. Baselines use TF-IDF unigram and bigram features and class-balanced logistic regression on the same configured splits. All evaluation JSON contains recorded sample sizes and per-class metrics.

For clause classification the expanded test reports a reproducible LEDGAR sample, grouped SFCRD synthetic holdout and additional real NDA evidence cohort. Real NDA category scores cover two labels. Multi-label accuracy is exact label-set accuracy. Cohort macro F1 depends on the labels evaluated in each cohort. The contextual evidence metric compares character sets with provisional synthetic spans. The differently worded challenge tests screening away from the recurring SFCRD drafting patterns. The real NDA annotations support evidence retrieval and category evaluation. Risk prevalence and severity remain unverified on real contracts. [Measured results](../reports/EXPERIMENTS.md)

## Retrieval and citation integrity

Sentence Transformers encodes overlapping contract fragments and 70 knowledge records. FAISS scores normalized embeddings. The lexical score uses common contract terms and gives priority to a matching statute and explicitly requested section. Knowledge retrieval is scoped to the confirmed jurisdiction and general guidance. The local lexical fallback works with the base installation. The assistant cites exact contract passages or source-traceable paraphrases and can abstain on irrelevant questions or signing verdicts.

The comparison evaluates 12 original and 70 current chunks on the same 22 questions. Ten fictional assistant queries test expected top-two passages and references, exact text and offsets, resolvable citations, and jurisdiction. ContractNLI separately measures lexical evidence Hit@5 over the official test documents. These checks measure retrieval and structural citation integrity. Independent semantic faithfulness review is pending. [Retrieval scorecard](../reports/retrieval-evaluation.json)

## Reusable sources

The indexed knowledge includes 48 Indian statutory summaries, five official internship guidance summaries, four CC BY 4.0 template summaries and 13 project-authored checklists. The legal and policy summaries link to their original provisions. Enactment or release dates, access dates and effective dates have separate fields. An unknown date is blank. Template provenance is licensed and project-authored checklists received editorial review. Independent legal review of those checklists is pending. [Indexed source manifest](../knowledge_base/sources.json)

- [Indian Contract Act](https://www.indiacode.nic.in/bitstream/123456789/2187/2/A187209.pdf) and [Specific Relief Act](https://www.indiacode.nic.in/bitstream/123456789/1583/7/A1963-47.pdf)
- [Copyright Act](https://www.indiacode.nic.in/bitstream/123456789/1367/5/a1957-14.pdf) and [Arbitration and Conciliation Act](https://upload.indiacode.nic.in/showfile?actid=AC_CEN_3_46_00004_199626_1517807323919&filename=a1996-26.pdf&type=actfile)
- [AICTE Internship Policy](https://aicte-qa.aicte-india.org/sites/default/files/Aicte%20Internship%20Policy-%2002.04.2019.pdf) and [UGC internship guidelines](https://www.ugc.gov.in/pdfnews/2051511_Internship-Research-Internship-Guidelines.pdf)

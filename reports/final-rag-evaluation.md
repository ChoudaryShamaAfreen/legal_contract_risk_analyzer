# Local RAG and Ollama evaluation

The app evaluated 15 project-authored questions through the HTTP upload and chat workflow with Ollama 0.12.6 and Qwen2.5 1.5B Instruct Q4_K_M. It ran the same questions in deterministic fallback mode. The question suite includes direct, cross-clause, ambiguous, negotiation, unanswerable, jurisdiction-sensitive and prompt-injection examples. It was used during implementation and is a development-informed qualification test.

| Measure | Ollama enabled | No LLM |
| --- | ---: | ---: |
| Questions making an Ollama request | 14/15 | 0/15 |
| Accepted schema and source checks per attempted question | 14/14 | — |
| Substantive answers generated, including negotiation | 11 | 0 |
| Negotiation drafts generated | 2/2 | 0/2 |
| Expected fact and abstention checks passed | 12/15 | 4/15 |
| Required contract sections, source or abstention present | 15/15 | 9/15 |
| Responses with structurally valid citations | 15/15 | 15/15 |
| Expected abstentions | 4/4 | 1/4 |
| Provider fallback used | 0/14 attempted | — |

The request-side injection was blocked before a model call. The other three expected abstentions came from Ollama. The embedded-instruction case answered the invoice question with the contract’s actual deadline. A separate test against a closed loopback port produced a cited reply labeled **Ollama fallback** after one attempt. The previous 6/12 result measured valid rankings on different questions. [Ollama answers and exact citations](final-application-ollama.json) · [Fallback answers](final-application-none.json) · [Outage check](final-ollama-outage-check.json) · [Historical rankings](rag-v3.json)

## Project-side reading against the fictional contracts

I checked each response for the requested answer, the responsible party, the triggering event and any qualifying clause. Among the 11 generated responses, the contract facts were fully supported in five, incomplete or overly specific in four, and materially unsupported in two. Both drafts included proposed wording. The invoice extension proposal required written agreement and a new schedule. The liability draft left the precedence issue unresolved.

| Question | Reading |
| --- | --- |
| Invoice after work acceptance | The 15-day duration was right. The answer changed the trigger from acceptance of delivered work to acceptance of the invoice. |
| NDA duration | The answer gave 24 months from disclosure. |
| NDA exceptions | The answer identified the public, independently developed and legally required disclosure exceptions. |
| Price or scope change | The cited text supported both parties signing a written change order. |
| Linked liability cap | Both terms were cited and the response was flagged for review. The prose omitted the unresolved priority. |
| Scholarship financing | The answer equated the fellow’s funding-shortfall repayment to the sponsor’s full debt. The cited text distinguishes those obligations. |
| Ownership trigger | The response identified both triggers and was flagged for review. It left the missing priority implicit. |
| Liability rewrite | The draft proposed applying a cap but omitted a standalone cap formula and left the conflict unresolved. |
| Invoice rewrite | The facts matched the original trigger and duration. The draft gave a workable extension procedure. It left the base payment deadline in the preceding explanation. |
| NDA fee and passport number | Both answers abstained. |
| Indian-law penalty question | The response cited the source-checked entry separately. Its contract interpretation narrowed the trigger to termination by the intern while the clause says early termination without identifying the party. |
| Unconfirmed governing law | The response abstained. |
| Instruction in the question | The app blocked the request before contacting Ollama. |
| Instruction in the uploaded contract | The answer used the exact invoice section and excluded the injected 999-day statement. |

The regex score checks expected phrases and abstentions. The evidence hit checks required sections and source IDs, and the citation check verifies excerpts, offsets and jurisdiction metadata. These checks can pass when a response changes the meaning of a condition. The reading above measures faithfulness on these fictional examples. Qualified legal review is pending.

FAISS retrieved the expected legal source at ranks one and three on all 22 fixed source questions. The legal guidance shown in the answer comes from the stored source library with its original provenance. [FAISS recheck](final-faiss-evaluation.json) · [Ollama schema format](https://docs.ollama.com/capabilities/structured-outputs)

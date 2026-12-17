# Real NDA evaluation corpus

The manifest identifies 47 SEC filing-derived NDAs from the official ContractNLI test split. Each record points to its archive member and document identifier and records the original URL and a hash of the publisher-extracted text. The 47 NDAs are part of the held-out 123-document benchmark. Use the official archive to access the source text and labels under its publisher terms.

```bash
python -m scripts.download_datasets --only contract_nli --accept-contract-nli-terms
python -m scripts.preprocess_datasets
```

The real records carry NLI and evidence annotations, with no severity label. This cohort is independent of SFCRD training.

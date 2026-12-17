"""Fetch public model weights with local cache verification."""
import argparse
from concurrent.futures import ThreadPoolExecutor

from backend.app.config import ROOT
from scripts.download_datasets import fetch

MODELS={
    "base":("nlpaueb/legal-bert-base-uncased","15b570cbf88259610b082a167dacc190124f60f6",
            ["config.json","tokenizer_config.json","vocab.txt","pytorch_model.bin"]),
    "bert-base":("google-bert/bert-base-uncased","86b5e0934494bd15c9632b12f734a8a67f723594a",
                 ["config.json","tokenizer_config.json","tokenizer.json","vocab.txt","model.safetensors"]),
    "embeddings":("sentence-transformers/all-MiniLM-L6-v2","main",
                  ["config.json","config_sentence_transformers.json","modules.json","sentence_bert_config.json",
                   "tokenizer.json","tokenizer_config.json","special_tokens_map.json","vocab.txt",
                   "model.safetensors","1_Pooling/config.json"]),
}


def download(name, refresh):
    repo, revision, files=MODELS[name]
    for file in files:
        path = ROOT/"models"/name/file
        if path.exists() and path.stat().st_size and not refresh:
            continue
        fetch(f"https://huggingface.co/{repo}/resolve/{revision}/{file}",path)
    print(f"Available at models/{name}",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets",nargs="*",metavar="MODEL",help="base, bert-base, or embeddings")
    parser.add_argument("--refresh",action="store_true",help="Check pinned files against the acquisition cache.")
    args=parser.parse_args()
    unknown=set(args.targets)-MODELS.keys()
    if unknown:
        parser.error("Unknown models: "+", ".join(sorted(unknown)))
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda name:download(name,args.refresh),args.targets or MODELS))


if __name__=="__main__":
    main()

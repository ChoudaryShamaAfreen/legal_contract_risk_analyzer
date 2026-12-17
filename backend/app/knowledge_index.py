"""Versioned FAISS files with explicit MongoDB chunk-to-vector bindings."""
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

from .config import ROOT


def directory():
    return Path(os.getenv("FAISS_INDEX_DIR",str(ROOT/"vector_store")))


@lru_cache(maxsize=16)
def file_digest(path, size, modified):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def model_version(path):
    path=Path(path).resolve()
    digest=hashlib.sha256()
    names=("model.safetensors","pytorch_model.bin","config.json","modules.json","tokenizer.json",
           "tokenizer_config.json","vocab.txt","1_Pooling/config.json")
    files=[path/name for name in names if (path/name).is_file()]
    if not files:
        raise ValueError("No local embedding model files were found.")
    for item in files:
        stat=item.stat()
        digest.update(item.relative_to(path).as_posix().encode())
        digest.update(file_digest(item,stat.st_size,stat.st_mtime_ns).encode())
    return f"{path.name}:{digest.hexdigest()}"


def generation_for(rows, version):
    contents=[[row["id"],hashlib.sha256(row["text"].encode()).hexdigest()] for row in sorted(rows,key=lambda r:r["id"])]
    return hashlib.sha256(json.dumps([version,contents],separators=(",",":")).encode()).hexdigest()


def registered_index(rows, path):
    if not rows or any("vector_id" not in row for row in rows):
        return None
    try:
        version=model_version(path)
        generation=generation_for(rows,version)
        if any(row.get("embedding_model_version")!=version or row.get("index_generation")!=generation for row in rows):
            return None
        ordered=sorted(rows,key=lambda row:row["vector_id"])
        if [row["vector_id"] for row in ordered]!=list(range(len(rows))):
            return None
        index_path=directory()/f"knowledge-{generation}.faiss"
        stat=index_path.stat()
        index=load_index(index_path,stat.st_mtime_ns)
        return (index,[row["id"] for row in ordered]) if index.ntotal==len(rows) else None
    except (OSError,ImportError,KeyError,TypeError,RuntimeError,ValueError):
        return None


@lru_cache(maxsize=4)
def load_index(path, modified):
    import faiss
    return faiss.read_index(str(path))

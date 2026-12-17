"""Rebuild the public FAISS index from MongoDB legal_knowledge records."""
import argparse
import asyncio
import os
import tempfile

from pathlib import Path

from pymongo import UpdateOne

from backend.app.db import connect
from backend.app.knowledge_index import directory, generation_for, model_version, registered_index
from backend.app.retrieval import encoder


def write_index(rows, model, generation):
    vectors=encoder(model).encode([r["text"] for r in rows],normalize_embeddings=True,
                                  convert_to_numpy=True).astype("float32")
    import faiss
    index=faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    target=directory()
    target.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target,suffix=".part",delete=False) as stream:
        temporary=Path(stream.name)
    try:
        faiss.write_index(index,str(temporary))
        os.replace(temporary,target/f"knowledge-{generation}.faiss")
    finally:
        temporary.unlink(missing_ok=True)


async def rebuild(db, model, *, force=False):
    rows=await db.legal_knowledge.find({}).sort("_id").to_list()
    if not rows:
        return 0
    if not force and registered_index(rows,model):
        return len(rows)
    version=model_version(model)
    generation=generation_for(rows,version)
    await asyncio.to_thread(write_index,rows,model,generation)
    # Remove old bindings to avoid uniqueness conflicts when chunk order changes.
    # During this interval retrieval safely builds a scoped in-memory index.
    await db.legal_knowledge.update_many({},{"$unset":{"vector_id":"","index_generation":"","embedding_model_version":""}})
    await db.legal_knowledge.bulk_write([
        UpdateOne({"_id":row["_id"],"text":row["text"]},{"$set":{
            "vector_id":position,"index_generation":generation,"embedding_model_version":version}})
        for position,row in enumerate(rows)
    ],ordered=True)
    if not registered_index(await db.legal_knowledge.find({}).to_list(),model):
        raise RuntimeError("Knowledge changed during rebuild. Rerun to publish the updated index.")
    return len(rows)


async def run(args):
    async with connect(database=args.database) as service:
        n=await rebuild(service.db,args.model,force=args.force)
        print(f"Verified FAISS bindings for {n} legal knowledge chunks in {service.db.name}.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",default="models/embeddings")
    parser.add_argument("--database")
    parser.add_argument("--force",action="store_true")
    args=parser.parse_args()
    asyncio.run(run(args))

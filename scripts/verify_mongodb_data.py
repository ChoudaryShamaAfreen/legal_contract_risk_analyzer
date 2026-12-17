"""Check live research data, references and FAISS bindings."""
import argparse
import asyncio
import json
from pathlib import Path

from backend.app.db import BUCKET, INDEXES, connect
from backend.app.knowledge_index import registered_index
from backend.app.research_store import dataset_insights
from scripts.import_datasets_to_mongodb import DATA, challenge_rows


async def verify(db, model=None):
    expected=set(INDEXES)|{f"{BUCKET}.files",f"{BUCKET}.chunks"}
    actual=set(await db.list_collection_names())
    if missing:=expected-actual:
        raise ValueError(f"Missing collections: {sorted(missing)}")
    counts={name:await db[name].count_documents({}) for name in sorted(expected)}
    for name, definitions in INDEXES.items():
        indexes=await db[name].index_information()
        for keys,unique,*_ in definitions:
            if not any(index["key"]==keys and index.get("unique",False)==unique for index in indexes.values()):
                raise ValueError(f"Missing expected index: {name} {keys}")
    orphaned=await db.dataset_clauses.aggregate([
        {"$lookup":{"from":"dataset_contracts","localField":"contract_id","foreignField":"_id","as":"parent"}},
        {"$match":{"parent.0":{"$exists":False}}},{"$limit":1}])
    if await orphaned.to_list():
        raise ValueError("At least one dataset clause has no dataset contract.")
    coverage=(await dataset_insights(db))["coverage"]
    original=json.loads((DATA/"manifests/coverage.json").read_text())
    for key in ("clause_records","origin","clause_categories","risk_levels","split"):
        if coverage[key]!=original[key]:
            raise ValueError(f"Stored coverage does not match the processed manifest for {key}.")
    if (DATA/"public_datasets/contract_nli/release.zip").exists():
        for key in ("separate_real_nda_eval_documents","held_out_sec_nda_documents"):
            if coverage[key]!=original[key]:
                raise ValueError(f"Stored real contract coverage does not match {key}.")
    challenge_count = sum(1 for _ in challenge_rows())
    for name in ("dataset_contracts","dataset_clauses"):
        if await db[name].count_documents({"dataset_partition":"independent_challenge"}) != challenge_count:
            raise ValueError(f"Independent challenge coverage differs in {name}.")
    vectors=None
    if model:
        rows=await db.legal_knowledge.find({}).to_list()
        index=registered_index(rows,model)
        if not index:
            raise ValueError("No synchronized FAISS index for this database and model.")
        vectors=index[0].ntotal
    return {"database":db.name,"counts":counts,"sfcrd_clauses":coverage["clause_records"],
            "held_out_nda_documents":coverage["separate_real_nda_eval_documents"],
            "independent_challenge_records":challenge_count,"faiss_vectors":vectors}


async def run(args):
    async with connect(database=args.database) as service:
        print(json.dumps(await verify(service.db,args.model),indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database")
    parser.add_argument("--model",help="Check FAISS with the specified local embedding checkpoint.")
    asyncio.run(run(parser.parse_args()))

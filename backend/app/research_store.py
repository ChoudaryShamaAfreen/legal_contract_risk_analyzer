"""Database-backed public research data and dashboard aggregations."""
import hashlib

from .config import CATEGORIES
from .db import document_fields


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def import_knowledge(db, rows):
    for row in rows:
        identifier = row["id"]
        # Preserve index bindings while the embedded text is unchanged.
        previous = await db.legal_knowledge.find_one({"_id":identifier}, {"text":1})
        vectors = {"$unset":{"index_generation":"","vector_id":"","embedding_model_version":""}} if (
            previous and previous["text"] != row["text"]) else {}
        document_id = f'{row["jurisdiction"]}:{row["title"]}'
        await db.legal_knowledge.update_one({"_id":identifier},{"$set":{
            **row,"chunk_id":identifier,"document_id":document_id,"text_sha256":text_hash(row["text"])
        },**vectors},upsert=True)


async def distribution(collection, field, match=None, *, expand=False, default="Unlabeled"):
    pipeline = [{"$match":match}] if match else []
    if expand:
        pipeline.append({"$unwind":f"${field}"})
    pipeline.extend([{"$group":{"_id":{"$ifNull":[f"${field}",default]},"n":{"$sum":1}}},
                     {"$sort":{"_id":1}}])
    return {row["_id"]:row["n"] async for row in await collection.aggregate(pipeline)}


async def dataset_insights(db):
    sfcrd = {"dataset_partition":"sfcrd"}
    rows = db.dataset_clauses
    categories = await distribution(rows,"clause_category",sfcrd,expand=True)
    stats = await db.public_datasets.find_one({"_id":"sfcrd"}, {"_id":0})
    details = [document_fields(row) async for row in db.public_datasets.find({"kind":"benchmark"}).sort("_id")]
    source_rows = [document_fields(row) async for row in db.dataset_sources.find({"kind":"candidate_template"}).sort("_id")]
    # Count distinct reviewed records, while preserving the original annotation provenance.
    reviewed = await db.annotation_reviews.distinct("record_id")
    reviewed_count = await rows.count_documents({**sfcrd,"_id":{"$in":reviewed}})
    review_status = await distribution(rows,"reviewer_status",sfcrd)
    projection = {row["id"]:row["projection"] for row in details if row.get("projection")}
    origin = await distribution(rows,"data_origin",sfcrd)
    coverage = {
        "documents":await distribution(db.dataset_contracts,"data_origin",{"dataset_partition":"sfcrd"}),
        "clause_records":sum(origin.values()), "origin":origin,
        "split":await distribution(rows,"split",sfcrd),
        "contract_types":await distribution(rows,"contract_type",sfcrd),
        "clause_categories":categories, "unobserved_categories":sorted(set(CATEGORIES)-categories.keys()),
        "risk_levels":await distribution(rows,"risk_level",sfcrd),
        "risk_categories":await distribution(rows,"risk_type",{**sfcrd,"risk_type":{"$type":"string"}}),
        "review_status":review_status, "reviewed_records":reviewed_count,
        "review_decisions":await distribution(db.annotation_reviews,"review.decision"),
        "separate_real_nda_eval_documents":await db.dataset_contracts.count_documents({"dataset_partition":"contract_nli_test"}),
        "held_out_sec_nda_documents":await db.dataset_contracts.count_documents({
            "dataset_partition":"contract_nli_test","document_type":{"$in":["sec-text","sec-html"]}}),
        "benchmark_projections":projection,
        **{field:stats[field] for field in ("before_deduplication","duplicate_rows_removed","limitations")
           if stats and field in stats},
    }
    return {"coverage":coverage,"benchmarks":details,"sources":source_rows}


async def model_insights(db):
    records = {row["_id"]:row["result"]
               async for row in db.model_metrics.find({"kind":{"$ne":"research_artifact"}}).sort("_id")}
    retrieval = records.pop("retrieval-evaluation",{})
    return {"evaluations":records,"retrieval":retrieval}

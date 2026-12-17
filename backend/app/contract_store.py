"""Persist private contract data and assemble the existing API response shape."""
import hashlib
import logging
import os
import uuid
from datetime import timedelta

from fastapi import HTTPException
from gridfs.errors import NoFile
from pymongo import ReturnDocument

from .config import LEVELS
from .db import BUCKET, bulk_replace, utcnow
from .extraction import EXTRACTION_VERSION
from .schemas import ContractSummary

logger = logging.getLogger(__name__)
PROGRESS = {"uploaded":10, "extracting":30, "analyzing":65, "complete":100, "failed":100}
EXTRACT_FIELDS = ("id", "section", "heading", "text", "start", "end", "page", "related",
                  "page_end", "paragraph", "paragraph_end", "parent_section", "locations")


def owner_filter(contract_id, user_id):
    return {"_id": contract_id, "user_id": user_id}


async def owned(db, contract_id, user_id):
    row = await db.contracts.find_one({**owner_filter(contract_id, user_id),
                                      "status": {"$in": list(PROGRESS)}})
    if row is None:
        raise HTTPException(404, "Contract not found.")
    return row


def summary(row, analysis=None):
    return ContractSummary(
        id=row["_id"], name=row["name"], created=row["created"], options=row["options"],
        status=row["status"], error=row.get("error"), progress=PROGRESS[row["status"]],
        overall=analysis["overall"] if analysis else None, counts=analysis["counts"] if analysis else None,
        duplicate_of=row.get("duplicate_of"),
    )


async def history(db, user_id, offset, limit, filters):
    scope={"user_id":user_id,"status":{"$in":list(PROGRESS)},**filters}
    rows = await db.contracts.find(scope,
                                   {"text": 0}).sort([("created", -1), ("_id", -1)]).skip(offset).limit(limit).to_list()
    analysis = {a["_id"]: a async for a in db.contract_analyses.find(
        {"user_id": user_id, "_id": {"$in": [row["_id"] for row in rows]}}, {"counts":1, "overall":1,"revision":1})}
    return [summary(row, found if (found := analysis.get(row["_id"])) and
                    row["status"] == "complete" and found["revision"] == row["revision"] else None) for row in rows]


async def store_upload(service, user_id, name, data, options):
    db = service.db
    contract_id = str(uuid.uuid4())
    sha256 = hashlib.sha256(data).hexdigest()
    row = {"_id":contract_id, "user_id":user_id, "name":name, "created":utcnow(),
           "status":"uploading", "options":options, "sha256":sha256, "size_bytes":len(data),
           "contract_type":options["contract_type"], "jurisdiction":options["jurisdiction"],
           "revision":0, "file_id":contract_id}
    async with service.lock_contracts(contract_id,f"{user_id}:{sha256}"):
        previous=await db.contracts.find_one({"user_id":user_id,"sha256":sha256,
                                              "status":{"$in":list(PROGRESS)}},{"_id":1},sort=[("created",1)])
        if previous:
            row["duplicate_of"]=previous["_id"]
        await db.contracts.insert_one(row)
        try:
            await service.uploads.upload_from_stream_with_id(
                contract_id, name, data, metadata={"contract_id":contract_id,"user_id":user_id,"sha256":sha256})
            await db.contracts.update_one(owner_filter(contract_id,user_id), {"$set":{"status":"uploaded"}})
        except Exception:
            await cascade_delete(service, row)
            raise
    row["status"] = "uploaded"
    return summary(row)


async def original_bytes(service, row):
    try:
        async with await service.uploads.open_download_stream(row["file_id"]) as stream:
            return await stream.read()
    except NoFile as error:
        raise ValueError("The original upload is unavailable.") from error


async def clear_review(db, row, *, keep_extraction):
    scope = {"contract_id":row["_id"], "user_id":row["user_id"]}
    for name in ("risk_findings", "chat_messages", "chat_sessions", "generated_reports"):
        await db[name].delete_many(scope)
    await db.contract_analyses.delete_one(owner_filter(row["_id"],row["user_id"]))
    await db.contract_comparisons.delete_many({"user_id":row["user_id"], "$or":[
        {"original_id":row["_id"]},{"revised_id":row["_id"]}]})
    if keep_extraction:
        await db.contract_clauses.update_many(scope, {"$unset":{"screening":"","categories":""}})
    else:
        await db.contract_clauses.delete_many(scope)


async def cascade_delete(service, row):
    db = service.db
    scope = owner_filter(row["_id"], row["user_id"])
    await db.contracts.update_one(scope, {"$set":{"status":"deleting"}})
    await clear_review(db,row,keep_extraction=False)
    # The file ID is reserved before upload. These deletes also clear chunks from interrupted uploads.
    await db[f"{BUCKET}.files"].delete_one({"_id":row["file_id"],"metadata.user_id":row["user_id"]})
    await db[f"{BUCKET}.chunks"].delete_many({"files_id":row["file_id"]})
    await db.contracts.delete_one(scope)


async def cleanup(service, *, startup=False):
    db = service.db
    cutoff = utcnow() - timedelta(days=max(1,int(os.getenv("RETENTION_DAYS","30"))))
    query = {"$or":[{"created":{"$lt":cutoff}},{"status":"deleting"}]}
    if startup:
        query["$or"].append({"status":"uploading"})
    async for row in db.contracts.find(query, {"_id":1,"user_id":1,"file_id":1}):
        async with service.lock_contracts(row["_id"]):
            current = await db.contracts.find_one({**query,**owner_filter(row["_id"],row["user_id"])})
            if current:
                await cascade_delete(service,current)
    if startup:
        await db.contracts.update_many({"status":{"$in":["extracting","analyzing","updating"]}},
            {"$set":{"status":"failed","error":"Analysis was interrupted. Retry from this contract."}})


async def save_extraction(db, row, document):
    await db.contract_clauses.delete_many({"contract_id":row["_id"],"user_id":row["user_id"]})
    await bulk_replace(db.contract_clauses, (
        {"_id":f'{row["_id"]}:{clause["id"]}', "contract_id":row["_id"], "user_id":row["user_id"],
         "clause_id":clause["id"], "position":position, **clause}
        for position,clause in enumerate(document["clauses"])))
    await db.contracts.update_one(owner_filter(row["_id"],row["user_id"]),
        {"$set":{"text":document["text"],"extraction_warnings":document["warnings"],
                 "metadata":document["metadata"],"extraction_version":EXTRACTION_VERSION}})


async def extraction(db, row):
    if "text" not in row:
        raise HTTPException(409, "Extraction is pending.")
    cursor = db.contract_clauses.find({"contract_id":row["_id"],"user_id":row["user_id"]}).sort("position")
    return {"text":row["text"],"warnings":row["extraction_warnings"],"metadata":row.get("metadata",[]),
            "clauses":[{field:clause.get(field) for field in EXTRACT_FIELDS} async for clause in cursor]}


async def risk_counts(db, scope):
    grouped = await db.contract_clauses.aggregate([
        {"$match":{**scope,"screening.severity":{"$in":list(LEVELS)}}},
        {"$group":{"_id":"$screening.severity","count":{"$sum":1}}},
    ])
    return {**dict.fromkeys(LEVELS,0), **{item["_id"]:item["count"] async for item in grouped}}


async def save_analysis(db, row, extracted_clauses, result):
    contract_id, user_id, revision = row["_id"],row["user_id"],row["revision"]
    scope = {"contract_id":contract_id,"user_id":user_id}
    await db.risk_findings.delete_many(scope)
    await bulk_replace(db.contract_clauses, (
        {"_id":f'{contract_id}:{clause["id"]}', **scope, "clause_id":clause["id"], "position":position,
         **{field:clause.get(field) for field in EXTRACT_FIELDS if field != "related"},
         # Extraction references stay available for reanalysis.
         "related":raw["related"], "categories":clause["categories"],
         "screening":{k:v for k,v in clause.items() if k not in EXTRACT_FIELDS and k != "findings"}
                     | {"related":clause["related"]}}
        for position,(clause,raw) in enumerate(zip(result["clauses"],extracted_clauses,strict=True))))
    await bulk_replace(db.risk_findings, (
        {"_id":f"{contract_id}:{revision}:{position}",**scope,"revision":revision,"position":position,**finding}
        for position,finding in enumerate(result["findings"])))
    counts = await risk_counts(db,scope)
    payload = {k:v for k,v in result.items() if k not in {"text","clauses","findings","counts","metadata"}}
    await db.contract_analyses.replace_one({"_id":contract_id},
        {"_id":contract_id,"user_id":user_id,"revision":revision,"created":utcnow(),"counts":counts,**payload},upsert=True)
    await db.contracts.update_one(owner_filter(contract_id,user_id), {"$set":{
        "status":"complete","error":None,"contract_type":result["contract_type"]}})


async def completed(db, row):
    if row["status"] != "complete":
        raise HTTPException(409, "Complete the contract analysis first.")
    contract_id, user_id, revision = row["_id"],row["user_id"],row["revision"]
    scope = {"contract_id":contract_id,"user_id":user_id}
    stored = await db.contract_analyses.find_one(
        {**owner_filter(contract_id,user_id),"revision":revision}, {"_id":0,"user_id":0,"revision":0,"created":0})
    if not stored:
        raise HTTPException(409, "The contract analysis changed. Try again.")
    findings = [item async for item in db.risk_findings.find(
        {**scope,"revision":revision},{"_id":0,"user_id":0,"contract_id":0,"revision":0,"position":0}).sort("position")]
    by_clause = {}
    for finding in findings:
        by_clause.setdefault(finding["clause_id"],[]).append(finding)
    clauses = []
    async for item in db.contract_clauses.find(scope).sort("position"):
        clause_findings = by_clause.get(item["clause_id"],[])
        generated = item.get("explanation_cache", {})
        if generated.get("revision") == revision:
            for finding, patch in zip(clause_findings, generated["patches"], strict=True):
                finding.update(patch)
        clauses.append({**{field:item.get(field) for field in EXTRACT_FIELDS},**item["screening"],
                        "findings":clause_findings})
    return {**stored,"text":row["text"],"metadata":row.get("metadata",[]),"clauses":clauses,"findings":findings}


async def claim(db, row):
    return await db.contracts.find_one_and_update(
        {**owner_filter(row["_id"],row["user_id"]),"status":{"$in":["uploaded","failed"]}},
        {"$set":{"status":"extracting","error":None},"$inc":{"revision":1}},
        return_document=ReturnDocument.AFTER)

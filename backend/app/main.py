import asyncio
import hashlib
import json
import logging
import os
import secrets
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from . import contract_store as contracts
from .analysis import clause_runtime, screen
from .compare import compare
from .config import CATEGORIES, DISCLAIMER, JURISDICTIONS, LEVELS, MAX_BYTES, ROLES, ROOT, TYPES
from .db import connect, document_fields, utcnow
from .extraction import EXTRACTION_VERSION, extract, safe_name
from .explanations import explain_clause
from .reports import report
from .research_store import dataset_insights, distribution, model_insights
from .retrieval import answer
from .schemas import Analysis, Answer, ChatEntry, CompareRequest, ContractSummary, Finding, Options, Question, Review

logger = logging.getLogger(__name__)
COOKIE = "contractguard_session"


async def retention_loop(service):
    while True:
        await asyncio.sleep(3600)
        try:
            await contracts.cleanup(service)
        except PyMongoError:
            logger.warning("Contract retention cleanup could not complete.")


@asynccontextmanager
async def lifespan(app):
    async with connect(initialize=True) as service:
        app.state.mongo = service
        app.state.clause_runtime = await asyncio.to_thread(clause_runtime)
        await contracts.cleanup(service,startup=True)
        task = asyncio.create_task(retention_loop(service))
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="ContractGuard AI", version="1.0", description=DISCLAIMER, lifespan=lifespan)


def mongo(request: Request):
    return request.app.state.mongo


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc):
    errors = [{"field":".".join(map(str,error["loc"])),"message":error["msg"]} for error in exc.errors()]
    return JSONResponse(status_code=422,content={"detail":errors})


@app.exception_handler(PyMongoError)
async def unavailable(_request, _error):
    logger.warning("MongoDB operation failed.")
    return JSONResponse(status_code=503,content={"detail":"The database is temporarily unavailable."})


@app.get("/api/health")
async def health(service=Depends(mongo)):
    await service.ping()
    return {"status":"ok","database":"mongodb","max_upload_mb":MAX_BYTES//(1024*1024),
            "clause_runtime":app.state.clause_runtime,"risk_engine":"Contextual screening",
            "supervised_severity_signal":bool(os.getenv("RISK_MODEL_PATH")),
            "llm_provider":os.getenv("LLM_PROVIDER","none"),
            "ollama_model":os.getenv("OLLAMA_MODEL","llama3.2") if os.getenv("LLM_PROVIDER")=="ollama" else None}


@app.get("/api/config")
def config():
    return {"types":TYPES,"roles":ROLES,"jurisdictions":JURISDICTIONS,"categories":CATEGORIES,
            "levels":LEVELS,"disclaimer":DISCLAIMER,"max_upload_mb":MAX_BYTES//(1024*1024),
            "local_explanations":os.getenv("LLM_PROVIDER","none").lower()=="ollama",
            "external_provider":os.getenv("LLM_PROVIDER") if os.getenv("LLM_PROVIDER") in {"openai","gemini"} else None}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@app.post("/api/session")
async def create_session(response: Response, session_token: str | None = Cookie(default=None,alias=COOKIE),
                         service=Depends(mongo)):
    users = service.db.users
    if session_token and len(session_token)==43 and await users.find_one({"_id":digest(session_token)},{"_id":1}):
        return {"active":True}
    token = secrets.token_urlsafe(32)
    await users.insert_one({"_id":digest(token),"created":utcnow(),"authentication":"local_session"})
    response.set_cookie(COOKIE,token,httponly=True,samesite="strict",secure=os.getenv("COOKIE_SECURE")=="1",
                        path="/",max_age=max(1,int(os.getenv("RETENTION_DAYS","30")))*86400)
    return {"active":True}


async def owner(session_token: str | None = Cookie(default=None,alias=COOKIE), service=Depends(mongo)):
    if session_token and len(session_token)==43:
        identity=digest(session_token)
        if await service.db.users.find_one({"_id":identity},{"_id":1}):
            return identity
    raise HTTPException(401,"Start a local session first.")


@app.get("/api/contracts",response_model=list[ContractSummary])
async def history(identity: str = Depends(owner),offset: int = Query(0,ge=0),limit: int = Query(100,ge=1,le=100),
                  contract_type: str | None = None,jurisdiction: str | None = None,status: str | None = None,
                  service=Depends(mongo)):
    fields={"contract_type":(contract_type,{"auto",*TYPES}),"jurisdiction":(jurisdiction,JURISDICTIONS),
            "status":(status,contracts.PROGRESS)}
    filters={}
    for field,(value,allowed) in fields.items():
        if value is not None:
            if value not in allowed:
                raise HTTPException(422,f"Choose a supported {field}.")
            filters[field]=value
    return await contracts.history(service.db,identity,offset,limit,filters)


@app.get("/api/contract-statistics")
async def statistics(identity: str = Depends(owner),service=Depends(mongo)):
    scope={"user_id":identity,"status":{"$in":list(contracts.PROGRESS)}}
    return {"total":await service.db.contracts.count_documents(scope),
            "by_type":await distribution(service.db.contracts,"contract_type",scope),
            "by_status":await distribution(service.db.contracts,"status",scope)}


@app.post("/api/contracts",status_code=201,response_model=ContractSummary)
async def upload(file: UploadFile = File(...),role: str = Form("freelancer"),contract_type: str = Form("auto"),
                 jurisdiction: str = Form("Unconfirmed"),identity: str = Depends(owner),service=Depends(mongo)):
    try:
        opts=Options(role=role,contract_type=contract_type,jurisdiction=jurisdiction)
        name=safe_name(file.filename or "contract")
        if Path(name).suffix not in {".pdf",".docx",".txt"}:
            raise HTTPException(415,"Upload a PDF, DOCX or TXT contract.")
        blob=await file.read(MAX_BYTES+1)
    except ValidationError:
        raise HTTPException(422,"Check the role, contract type and jurisdiction selections.") from None
    finally:
        await file.close()
    if not blob:
        raise HTTPException(422,"The file is empty.")
    if len(blob)>MAX_BYTES:
        raise HTTPException(413,"The upload exceeds the configured file-size limit.")
    return await contracts.store_upload(service,identity,name,blob,opts.model_dump())


@app.get("/api/contracts/{contract_id}",response_model=ContractSummary)
@app.get("/api/contracts/{contract_id}/progress",response_model=ContractSummary)
async def state(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    async with service.lock_contracts(contract_id):
        row=await contracts.owned(service.db,contract_id,identity)
        result=await service.db.contract_analyses.find_one(
            {**contracts.owner_filter(contract_id,identity),"revision":row["revision"]},{"counts":1,"overall":1}
        ) if row["status"]=="complete" else None
        return contracts.summary(row,result)


@app.get("/api/contracts/{contract_id}/extraction")
async def extraction(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    async with service.lock_contracts(contract_id):
        return await contracts.extraction(service.db,await contracts.owned(service.db,contract_id,identity))


@app.patch("/api/contracts/{contract_id}/options",response_model=ContractSummary)
async def change_options(contract_id: str,options: Options,identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    scope=contracts.owner_filter(contract_id,identity)
    async with service.lock_contracts(contract_id):
        row=await contracts.owned(db,contract_id,identity)
        if row["status"] in {"extracting","analyzing"}:
            raise HTTPException(409,"Analysis is in progress.")
        await db.contracts.update_one(scope,{"$set":{"status":"updating"}})
        try:
            await contracts.clear_review(db,row,keep_extraction=True)
            updated={"options":options.model_dump(),"status":"uploaded","error":None,
                     "jurisdiction":options.jurisdiction,"contract_type":options.contract_type}
            await db.contracts.update_one(scope,{"$set":updated})
        except PyMongoError:
            await db.contracts.update_one(scope,{"$set":{"status":"failed","error":"Updating review settings failed."}})
            raise
        return contracts.summary({**row,**updated})


async def run_analysis(service, row):
    db=service.db
    contract_id=row["_id"]
    scope=contracts.owner_filter(contract_id,row["user_id"])
    gate={**scope,"revision":row["revision"]}
    phase="extracting"
    try:
        reuse = "text" in row and row.get("extraction_version") == EXTRACTION_VERSION
        if reuse:
            document=await contracts.extraction(db,row)
        else:
            raw=await contracts.original_bytes(service,row)
            document=await asyncio.to_thread(extract,row["name"],raw)
        async with service.lock_contracts(contract_id):
            if not await db.contracts.find_one({**gate,"status":phase},{"_id":1}):
                return
            if not reuse:
                await contracts.save_extraction(db,row,document)
            await db.contracts.update_one(gate,{"$set":{"status":"analyzing"}})
        phase="analyzing"
        opts=row["options"]
        result=await asyncio.to_thread(screen,document,row["name"],opts["role"],opts["contract_type"],opts["jurisdiction"])
        async with service.lock_contracts(contract_id):
            if await db.contracts.find_one({**gate,"status":phase},{"_id":1}):
                await contracts.save_analysis(db,row,document["clauses"],result)
    except Exception as error:
        message=str(error) if phase=="extracting" and isinstance(error,ValueError) else "Analysis failed. Try again."
        logger.warning("Contract processing failed during %s.",phase)
        async with service.lock_contracts(contract_id):
            await db.contracts.update_one({**gate,"status":phase},{"$set":{"status":"failed","error":message[:250]}})


@app.post("/api/contracts/{contract_id}/analysis",status_code=202,response_model=ContractSummary)
async def analyze(contract_id: str,jobs: BackgroundTasks,identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    async with service.lock_contracts(contract_id):
        row=await contracts.owned(db,contract_id,identity)
        claimed=await contracts.claim(db,row)
        if claimed:
            jobs.add_task(run_analysis,service,claimed)
            return contracts.summary(claimed)
        result=await db.contract_analyses.find_one(contracts.owner_filter(contract_id,identity)) if row["status"]=="complete" else None
        return contracts.summary(row,result)


async def completed(service,contract_id,identity):
    db=service.db
    row=await contracts.owned(db,contract_id,identity)
    return await contracts.completed(db,row),row["revision"]


@app.get("/api/contracts/{contract_id}/analysis",response_model=Analysis)
async def analysis(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    async with service.lock_contracts(contract_id):
        result,_=await completed(service,contract_id,identity)
        return result


@app.get("/api/contracts/{contract_id}/clauses")
async def clauses(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    return (await analysis(contract_id,identity,service))["clauses"]


@app.get("/api/contracts/{contract_id}/findings")
async def findings(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    return (await analysis(contract_id,identity,service))["findings"]


@app.get("/api/contracts/{contract_id}/missing")
async def missing(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    return (await analysis(contract_id,identity,service))["missing"]


async def current_revision(db,contract_id,identity,revision):
    row=await contracts.owned(db,contract_id,identity)
    if row["revision"]!=revision or row["status"]!="complete":
        raise HTTPException(409,"The analysis changed. Try again.")


@app.post("/api/contracts/{contract_id}/clauses/{clause_id}/explanation",response_model=list[Finding])
async def clause_explanation(contract_id: str,clause_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    db = service.db
    generation_lock = service.explanation_locks[hash((contract_id,clause_id)) % len(service.explanation_locks)]
    async with generation_lock:
        async with service.lock_contracts(contract_id):
            snapshot, revision = await completed(service,contract_id,identity)
        clause = next((item for item in snapshot["clauses"] if item["id"] == clause_id), None)
        if not clause:
            raise HTTPException(404,"Clause not found.")
        if not clause["findings"] or all(f.get("provenance") == "ollama" for f in clause["findings"]):
            return clause["findings"]
        source_rows = await db.legal_knowledge.find({
            "jurisdiction":snapshot["jurisdiction"],"annotation_status":"source_checked"
        }).to_list()
        patches = await asyncio.to_thread(explain_clause,snapshot,clause,source_rows)
        async with service.lock_contracts(contract_id):
            await current_revision(db,contract_id,identity,revision)
            if patches:
                await db.contract_clauses.update_one(
                    {"contract_id":contract_id,"user_id":identity,"clause_id":clause_id},
                    {"$set":{"explanation_cache":{"revision":revision,"patches":patches}}})
        return [dict(finding, **patch) for finding, patch in zip(clause["findings"],patches,strict=True)] if patches else clause["findings"]


@app.post("/api/contracts/{contract_id}/chat",response_model=Answer)
async def chat(contract_id: str,body: Question,identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    async with service.lock_contracts(contract_id):
        snapshot,revision=await completed(service,contract_id,identity)
    knowledge=await db.legal_knowledge.find({}).to_list()
    question=body.question.strip()
    result=await asyncio.to_thread(answer,question,snapshot,body.external_consent,knowledge)
    async with service.lock_contracts(contract_id):
        await current_revision(db,contract_id,identity,revision)
        session_id=f"{contract_id}:{revision}"
        fields={"session_id":session_id,"contract_id":contract_id,"user_id":identity,"revision":revision}
        await db.chat_sessions.update_one({"_id":session_id},{"$setOnInsert":{
            "contract_id":contract_id,"user_id":identity,"revision":revision,"created":utcnow()}},upsert=True)
        await db.chat_messages.insert_one({"_id":str(uuid.uuid4()),**fields,"created":utcnow(),
                                           "question":question,"response":result})
    return result


@app.get("/api/contracts/{contract_id}/chat",response_model=list[ChatEntry])
async def chat_history(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    async with service.lock_contracts(contract_id):
        row=await contracts.owned(db,contract_id,identity)
        messages=await db.chat_messages.find({
            "session_id":f'{contract_id}:{row["revision"]}',"user_id":identity},
            {"question":1,"response":1}).sort([("created",-1),("_id",-1)]).limit(100).to_list()
    return [{"question":item["question"],**item["response"]} for item in reversed(messages)]


@app.post("/api/comparison")
async def comparison(body: CompareRequest,identity: str = Depends(owner),service=Depends(mongo)):
    ids=(body.original_id,body.revised_id)
    db=service.db
    async with service.lock_contracts(*ids):
        before,first=await completed(service,ids[0],identity)
        after,second=await completed(service,ids[1],identity)
    result=await asyncio.to_thread(compare,before,after)
    changes=[{**change,"before":change["before"]["id"] if change["before"] else None,
              "after":change["after"]["id"] if change["after"] else None} for change in result["changes"]]
    async with service.lock_contracts(*ids):
        await current_revision(db,ids[0],identity,first)
        await current_revision(db,ids[1],identity,second)
        await db.contract_comparisons.update_one({"user_id":identity,"original_id":ids[0],"revised_id":ids[1]},
            {"$set":{"original_revision":first,"revised_revision":second,"created":utcnow(),
                     "result":{**result,"changes":changes}}},upsert=True)
    return result


@app.get("/api/contracts/{contract_id}/report")
async def download(contract_id: str,format: str = Query("pdf",pattern="^(pdf|csv|json)$"),
                   identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    async with service.lock_contracts(contract_id):
        snapshot,revision=await completed(service,contract_id,identity)
    knowledge=await db.legal_knowledge.find({"jurisdiction":"India"}).to_list() if (
        format=="pdf" and snapshot["jurisdiction"]=="India") else []
    data,mime=await asyncio.to_thread(report,snapshot,format,knowledge)
    async with service.lock_contracts(contract_id):
        await current_revision(db,contract_id,identity,revision)
        await db.generated_reports.update_one({"contract_id":contract_id,"revision":revision,"format":format},
            {"$set":{"user_id":identity,"created":utcnow(),"size_bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
                     "storage":"generated_on_request","storage_ref":f"/api/contracts/{contract_id}/report?format={format}"}},
            upsert=True)
    return Response(data,media_type=mime,headers={"Content-Disposition":f'attachment; filename="contractguard-report.{format}"',
                                                  "Cache-Control":"no-store"})


@app.delete("/api/contracts/{contract_id}",status_code=204)
async def remove(contract_id: str,identity: str = Depends(owner),service=Depends(mongo)):
    async with service.lock_contracts(contract_id):
        # A retry can resume an interrupted cascade.
        row=await service.db.contracts.find_one(contracts.owner_filter(contract_id,identity))
        if not row:
            raise HTTPException(404,"Contract not found.")
        await contracts.cascade_delete(service,row)
    return Response(status_code=204)


@app.get("/api/insights/datasets")
async def datasets(service=Depends(mongo)):
    return await dataset_insights(service.db)


@app.get("/api/insights/models")
async def models(service=Depends(mongo)):
    runtime = app.state.clause_runtime
    return {**await model_insights(service.db),"active_checkpoint":runtime["status"]=="loaded",
            "clause_runtime":runtime}


def public_clause(row):
    return {k:v for k,v in document_fields(row).items() if k!="dataset_partition"}


EDITABLE_ANNOTATIONS = {"data_origin":"synthetic","dataset_partition":{"$ne":"independent_challenge"}}


@app.get("/api/reviews")
async def reviews(offset: int = Query(0,ge=0),limit: int = Query(12,ge=1,le=100),identity: str = Depends(owner),
                  service=Depends(mongo)):
    db=service.db
    rows=await db.dataset_clauses.find(EDITABLE_ANNOTATIONS).sort("record_id").skip(offset).limit(limit+1).to_list()
    batch=rows[:limit]
    edits={row["record_id"]:row["review"] async for row in db.annotation_reviews.find(
        {"user_id":identity,"record_id":{"$in":[item["record_id"] for item in batch]}})}
    return {"records":[{**public_clause(row),"review":edits.get(row["record_id"])} for row in batch],
            "has_more":len(rows)>limit}


@app.get("/api/reviews/export")
async def export_reviews(identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    edits={row["record_id"]:row["review"] async for row in db.annotation_reviews.find({"user_id":identity})}
    lines=[json.dumps({**public_clause(record),"reviewer_status":"human_reviewed",
                       "review":edits[record["record_id"]]},ensure_ascii=False)
           async for record in db.dataset_clauses.find(
               {"_id":{"$in":list(edits)},**EDITABLE_ANNOTATIONS}).sort("record_id")]
    return Response("\n".join(lines)+("\n" if lines else ""),media_type="application/x-ndjson",
                    headers={"Content-Disposition":'attachment; filename="reviewed-sfcrd.jsonl"'})


@app.put("/api/reviews/{record_id}")
async def save_review(record_id: str,review: Review,identity: str = Depends(owner),service=Depends(mongo)):
    db=service.db
    if not await db.dataset_clauses.find_one({"_id":record_id,**EDITABLE_ANNOTATIONS},{"_id":1}):
        raise HTTPException(404,"Synthetic record not found.")
    values=review.model_dump()
    await db.annotation_reviews.update_one({"user_id":identity,"record_id":record_id},
        {"$set":{"review":values,"updated":utcnow()}},upsert=True)
    return {"record_id":record_id,"reviewer_status":"human_reviewed",**values}


@app.middleware("http")
async def response_headers(request, call_next):
    origin = request.headers.get("origin")
    allowed_origin = os.getenv("APP_ORIGIN")
    expected_origin = f"{request.url.scheme}://{request.headers.get('host','')}"
    if request.method not in {"GET","HEAD","OPTIONS"} and origin and origin not in {expected_origin, allowed_origin}:
        return JSONResponse({"detail":"This request must come from the workspace origin."}, status_code=403)
    maximum = MAX_BYTES + 128 * 1024
    if request.method == "POST" and request.url.path == "/api/contracts":
        length = request.headers.get("content-length")
        if not length or not length.isdecimal():
            return JSONResponse({"detail":"Provide a bounded upload with Content-Length."},status_code=411)
        if int(length) > maximum:
            return JSONResponse({"detail":"The upload exceeds the configured file-size limit."},status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/sample-contracts/{name}")
def sample(name: str):
    allowed = {"internship-balanced.txt","internship-risky.txt","freelance-balanced.txt","freelance-risky.txt"}
    if name not in allowed:
        raise HTTPException(404,"Sample is unavailable.")
    return FileResponse(ROOT / "sample_contracts" / name, media_type="text/plain", filename=name)

# The production image bundles the compiled SPA under the same origin as the API.
dist = ROOT / "frontend/dist"
if (dist / "index.html").is_file():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

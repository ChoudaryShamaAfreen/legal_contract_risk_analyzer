from contextlib import contextmanager

import pytest

import pymupdf
from fastapi.testclient import TestClient

from backend.app.config import ROOT
from backend.app.main import app


pytestmark=pytest.mark.usefixtures("mongo_test_env")


@contextmanager
def other_session(client):
    first=client.cookies.get("contractguard_session")
    client.cookies.clear()
    client.post("/api/session")
    try:
        yield client
    finally:
        client.cookies.clear()
        client.cookies.set("contractguard_session",first)


def start(client, name="freelance-risky.txt"):
    uploaded = client.post("/api/contracts",files={"file":(name,(ROOT/"sample_contracts"/name).read_bytes(),"text/plain")})
    assert uploaded.status_code == 201, uploaded.text
    contract = uploaded.json()["id"]
    response = client.post(f"/api/contracts/{contract}/analysis")
    assert response.status_code == 202, response.text
    progress = client.get(f"/api/contracts/{contract}/progress")
    assert progress.json()["status"] == "complete", progress.text
    return contract


def test_upload_analysis_report_history_and_delete():
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/openapi.json").status_code == 200
        assert client.get("/api/contracts").status_code == 401
        assert client.post("/api/session").json()["active"]
        contract = start(client)
        path=f"/api/contracts/{contract}"
        analysis = client.get(path+"/analysis")
        assert analysis.json()["overall"] == "Critical"
        assert client.get(path+"/extraction").json()["text"]
        assert client.get(path+"/findings").json()
        assert client.get(path+"/missing").json()
        for fmt in ("json","pdf","csv"):
            report = client.get(path+"/report",params={"format":fmt})
            assert report.status_code == 200 and f"report.{fmt}" in report.headers["content-disposition"]
            if fmt == "pdf":
                doc = pymupdf.open(stream=report.content,filetype="pdf")
                assert "Contract screening report" in "".join(p.get_text() for p in doc)
        result = client.post(path+"/chat",json={"question":"Is there any unlimited liability clause?"})
        assert result.status_code == 200 and result.json()["citations"]
        assert len(client.get(path+"/chat").json()) == 1
        with other_session(client) as other:
            assert other.get(path+"/analysis").status_code == 404
            assert other.get(path+"/report").status_code == 404
            assert other.delete(path).status_code == 404
            assert other.get("/api/contracts").json() == []
        assert client.delete(path).status_code == 204
        assert client.get(path+"/chat").status_code == 404
        assert client.get("/api/contracts").json() == []


def test_comparison_and_correcting_role():
    with TestClient(app) as client:
        client.post("/api/session")
        first, second = start(client), start(client,"freelance-balanced.txt")
        result=client.post("/api/comparison",json={"original_id":first,"revised_id":second})
        assert result.status_code == 200
        assert result.json()["before_severity"] == "Critical"
        assert "uncapped_liability" in {key for row in result.json()["changes"] for key in row["potentially_resolved"]}
        options = {"role":"client","contract_type":"independent_contractor_agreement","jurisdiction":"India"}
        path=f"/api/contracts/{first}"
        assert client.patch(path+"/options",json=options).json()["status"] == "uploaded"
        client.post(path+"/analysis")
        result = client.get(path+"/analysis").json()
        assert all(result[key] == value for key,value in options.items())


def test_bad_upload_origin_and_options():
    with TestClient(app) as client:
        assert client.post("/api/session",headers={"Origin":"https://external.invalid"}).status_code == 403
        client.post("/api/session")
        assert client.post("/api/contracts",files={"file":("bad.exe",b"dummy")}).status_code == 415
        invalid=client.post("/api/contracts",files={"file":("sample.txt",b"dummy")},data={"jurisdiction":"unknown"})
        assert invalid.status_code == 422


def test_annotation_workflow_and_isolation():
    with TestClient(app) as client:
        client.post("/api/session")
        rows = client.get("/api/reviews").json()["records"]
        row = rows[0]
        result = client.put("/api/reviews/"+row["record_id"],json={"clause_category":["other"],"risk_level":"Uncertain",
                            "plain_english_explanation":"Needs human review.","decision":"rejected"})
        assert result.status_code == 200
        assert result.json()["reviewer_status"] == "human_reviewed"
        assert "Needs human review." in client.get("/api/reviews/export").text
        with other_session(client) as other:
            assert other.get("/api/reviews/export").text == ""


def test_storage_dashboard_and_cascade():
    import hashlib

    with TestClient(app) as client:
        client.post("/api/session")
        original=start(client)
        revised=start(client,"freelance-balanced.txt")
        prefix=f"/api/contracts/{original}"
        assert client.post(prefix+"/chat",json={"question":"What does unlimited liability mean?"}).is_success
        assert client.get(prefix+"/report").is_success
        assert client.post("/api/comparison",json={"original_id":original,"revised_id":revised}).is_success
        actual=client.get(prefix+"/analysis").json()

        async def verify_storage():
            from backend.app.contract_store import original_bytes, risk_counts
            from backend.app.db import BUCKET
            service=app.state.mongo
            db=service.db
            row=await db.contracts.find_one({"_id":original})
            expected=(ROOT/"sample_contracts/freelance-risky.txt").read_bytes()
            assert row["sha256"]==hashlib.sha256(expected).hexdigest()
            assert await original_bytes(service,row)==expected
            assert await db[f"{BUCKET}.chunks"].count_documents({"files_id":original})>0
            assert await db.risk_findings.count_documents({"contract_id":original})==len(actual["findings"])
            assert await risk_counts(db,{"contract_id":original,"user_id":row["user_id"]})==actual["counts"]
            assert await db.chat_sessions.count_documents({"contract_id":original})==1
            assert await db.chat_messages.count_documents({"contract_id":original})==1
            assert await db.generated_reports.count_documents({"contract_id":original})==1
            assert await db.contract_comparisons.count_documents({"original_id":original,"revised_id":revised})==1

        client.portal.call(verify_storage)
        stats=client.get("/api/contract-statistics").json()
        assert stats["total"]==2 and stats["by_status"]=={"complete":2}
        assert len(client.get("/api/contracts",params={"status":"complete","limit":1,"offset":1}).json())==1
        assert client.get("/api/contracts",params={"jurisdiction":"India"}).json()==[]
        with other_session(client):
            assert client.get("/api/contract-statistics").json()["total"]==0
            assert client.get(prefix+"/extraction").status_code==404

        assert client.delete(prefix).status_code==204

        async def verify_deleted():
            from backend.app.db import BUCKET
            db=app.state.mongo.db
            for collection in ("contract_clauses","risk_findings","chat_sessions","chat_messages","generated_reports"):
                assert not await db[collection].count_documents({"contract_id":original})
            for collection in ("contracts","contract_analyses",f"{BUCKET}.files"):
                assert not await db[collection].count_documents({"_id":original})
            assert not await db[f"{BUCKET}.chunks"].count_documents({"files_id":original})
            assert not await db.contract_comparisons.count_documents({"original_id":original})
            assert await db.contracts.count_documents({"_id":revised})==1
            assert await db.dataset_clauses.count_documents({"dataset_partition":"sfcrd"})>0

        client.portal.call(verify_deleted)


def test_gridfs_pdf_and_docx_storage():
    from io import BytesIO

    from docx import Document

    text="1. Payment terms\nThe client must pay the contractor within thirty days."
    pdf=pymupdf.open()
    pdf.new_page().insert_text((50,80),text)
    document=Document()
    document.add_paragraph(text)
    docx=BytesIO()
    document.save(docx)

    with TestClient(app) as client:
        client.post("/api/session")
        for name,data in (("upload.pdf",pdf.tobytes()),("upload.docx",docx.getvalue())):
            row=client.post("/api/contracts",files={"file":(name,data)}).json()
            prefix="/api/contracts/"+row["id"]
            assert client.post(prefix+"/analysis").status_code==202
            assert "thirty days" in client.get(prefix+"/extraction").json()["text"]
            async def stored(identifier=row["id"]):
                from backend.app.contract_store import original_bytes
                service=app.state.mongo
                return await original_bytes(service,await service.db.contracts.find_one({"_id":identifier}))
            assert client.portal.call(stored)==data


def test_duplicate_hash_matches_are_owner_scoped():
    data=(ROOT/"sample_contracts/freelance-risky.txt").read_bytes()

    def upload(client,name):
        response=client.post("/api/contracts",files={"file":(name,data)})
        assert response.status_code==201
        return response.json()

    with TestClient(app) as client:
        client.post("/api/session")
        first=upload(client,"original.txt")
        second=upload(client,"renamed.txt")
        assert first["duplicate_of"] is None
        assert second["id"]!=first["id"] and second["duplicate_of"]==first["id"]
        with other_session(client):
            assert upload(client,"same.txt")["duplicate_of"] is None

import pytest
from fastapi.testclient import TestClient

from backend.app.config import ROOT
from backend.app.knowledge_index import registered_index
from backend.app.main import app
from scripts.build_knowledge_index import rebuild
from scripts.export_mongodb_data import export_collection, export_training
from scripts.import_datasets_to_mongodb import import_research
from scripts.verify_mongodb_data import verify

pytestmark=pytest.mark.usefixtures("mongo_test_env")


def test_import_is_idempotent_and_dashboard_uses_mongo(tmp_path):
    with TestClient(app) as client:
        async def check():
            db=app.state.mongo.db
            before=await verify(db)
            await import_research(db)
            await import_research(db)
            assert before==await verify(db)
            counts=await export_training(db,tmp_path)
            assert counts["sfcrd.jsonl"]==before["sfcrd_clauses"]
            assert counts["sfcrd-contracts.jsonl"]==await db.dataset_contracts.count_documents({"dataset_partition":"sfcrd"})
            with pytest.raises(ValueError,match="Only public"):
                await export_collection(db,"contracts",tmp_path/"private.json")
            sample=await db.dataset_clauses.find_one({"dataset_partition":"sfcrd","risk_level":"Low"})
            await db.dataset_clauses.update_one({"_id":sample["_id"]},{"$set":{"risk_level":"High"}})
            return sample

        before=client.get("/api/insights/datasets").json()["coverage"]
        sample=client.portal.call(check)
        after=client.get("/api/insights/datasets").json()["coverage"]
        assert after["risk_levels"]["High"]==before["risk_levels"]["High"]+1
        assert len(client.get("/api/insights/models").json()["evaluations"])>0
        assert len((tmp_path/"sfcrd.jsonl").read_text().splitlines())==before["clause_records"]
        async def restore():
            await app.state.mongo.db.dataset_clauses.replace_one({"_id":sample["_id"]},sample)
        client.portal.call(restore)


def test_faiss_rebuild_after_knowledge_delete(monkeypatch):
    model=ROOT/"models/embeddings"
    if not model.is_dir():
        pytest.skip("The optional local embedding model is unavailable.")
    monkeypatch.setenv("EMBEDDING_MODEL_PATH",str(model))
    with TestClient(app) as client:
        async def check():
            db=app.state.mongo.db
            size=await rebuild(db,str(model))
            original=await db.legal_knowledge.find({}).to_list()
            try:
                assert registered_index(original,str(model))[0].ntotal==size
                removed=original[0]
                await db.legal_knowledge.delete_one({"_id":removed["_id"]})
                assert registered_index(await db.legal_knowledge.find({}).to_list(),str(model)) is None
                assert await rebuild(db,str(model))==size-1
                active=registered_index(await db.legal_knowledge.find({}).to_list(),str(model))
                assert active and removed["id"] not in active[1] and active[0].ntotal==size-1
            finally:
                await import_research(db)
                await rebuild(db,str(model))
        client.portal.call(check)
        assert client.get("/api/health").json()["database"]=="mongodb"

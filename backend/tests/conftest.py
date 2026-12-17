import asyncio
import os
import uuid

import pytest
from pymongo.errors import ServerSelectionTimeoutError

from backend.app.db import connect
from scripts.import_datasets_to_mongodb import import_research


@pytest.fixture(scope="module")
def mongo_test_database():
    database="contractguard_test_"+uuid.uuid4().hex
    uri=os.getenv("MONGODB_TEST_URI","mongodb://localhost:27017")

    async def setup():
        async with connect(uri,database,initialize=True) as service:
            return await import_research(service.db)

    async def teardown():
        async with connect(uri,database) as service:
            await service.client.drop_database(database)

    try:
        asyncio.run(setup())
    except ServerSelectionTimeoutError:
        pytest.fail("MongoDB integration tests require a reachable local server or MONGODB_TEST_URI.",pytrace=False)
    try:
        yield uri,database
    finally:
        asyncio.run(teardown())


@pytest.fixture
def mongo_test_env(mongo_test_database,monkeypatch,tmp_path):
    uri,database=mongo_test_database
    monkeypatch.setenv("MONGODB_URI",uri)
    monkeypatch.setenv("MONGODB_DATABASE",database)
    monkeypatch.setenv("FAISS_INDEX_DIR",str(tmp_path/"vectors"))
    monkeypatch.setenv("COOKIE_SECURE","0")
    monkeypatch.setenv("LLM_PROVIDER","none")
    monkeypatch.delenv("CLAUSE_MODEL_PATH",raising=False)
    monkeypatch.delenv("RISK_MODEL_PATH",raising=False)
    monkeypatch.delenv("EMBEDDING_MODEL_PATH",raising=False)

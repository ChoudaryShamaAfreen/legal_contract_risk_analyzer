"""Application MongoDB connection, indexes and shared persistence helpers."""

import asyncio
import os
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime, timezone
from itertools import islice

from gridfs import AsyncGridFSBucket
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, ReplaceOne
from pymongo.errors import AutoReconnect, CollectionInvalid

from .config import MONGODB_DEFAULT_DATABASE, MONGODB_DEFAULT_URI

BUCKET = "contract_uploads"
DEFAULT_URI = MONGODB_DEFAULT_URI
DEFAULT_DATABASE = MONGODB_DEFAULT_DATABASE


def utcnow():
    return datetime.now(timezone.utc)


def key(*fields):
    return [(field, ASCENDING) for field in fields]


INDEXES = {
    "users": [(key("created"), False)],
    "contracts": [
        ([("user_id", ASCENDING), ("created", DESCENDING), ("_id", DESCENDING)], False),
        (key("user_id", "sha256"), False), (key("contract_type", "jurisdiction"), False),
        (key("created"), False), (key("status"), False),
    ],
    "contract_clauses": [(key("contract_id", "clause_id"), True),
                         (key("contract_id", "position"), False), (key("categories"), False)],
    "risk_findings": [(key("contract_id", "revision", "clause_id", "rule", "evidence.start"), True),
                      (key("contract_id", "revision", "position"), False), (key("severity", "category"), False)],
    "contract_analyses": [(key("user_id", "created"), False), (key("overall"), False)],
    "chat_sessions": [(key("contract_id", "revision"), True), (key("user_id", "created"), False)],
    "chat_messages": [([("session_id", ASCENDING), ("created", DESCENDING), ("_id", DESCENDING)], False),
                      (key("contract_id"), False)],
    "public_datasets": [(key("status"), False)],
    "dataset_contracts": [(key("data_origin", "contract_type"), False), (key("sha256"), False),
                          (key("jurisdiction"), False)],
    "dataset_clauses": [(key("record_id"), True), (key("contract_id", "clause_id"), False),
                        (key("data_origin", "record_id"), False), (key("clause_category"), False),
                        (key("risk_level", "risk_type"), False), (key("dataset_partition", "split"), False)],
    "dataset_sources": [(key("source_url"), False), (key("sha256"), False)],
    "annotation_reviews": [(key("user_id", "record_id"), True), (key("record_id"), False),
                           (key("updated"), False)],
    "legal_knowledge": [(key("document_id", "chunk_id"), True), (key("jurisdiction"), False),
                        (key("vector_id"), True, {"partialFilterExpression":{"vector_id":{"$exists":True}}})],
    "model_metrics": [(key("kind"), False)],
    "generated_reports": [(key("contract_id", "revision", "format"), True), (key("user_id", "created"), False)],
    "contract_comparisons": [(key("user_id", "original_id", "revised_id"), True), (key("revised_id"), False),
                             (key("original_id"), False)],
}


class MongoDatabase:
    def __init__(self, uri=None, database=None):
        self.client = AsyncMongoClient(uri or os.getenv("MONGODB_URI", DEFAULT_URI),
                                       serverSelectionTimeoutMS=4000, timeoutMS=15000, tz_aware=True,
                                       appname="ContractGuardAI")
        self.db = self.client[database or os.getenv("MONGODB_DATABASE", DEFAULT_DATABASE)]
        self.uploads = AsyncGridFSBucket(self.db, bucket_name=BUCKET)
        # Standalone Community Server runs the application as one writer process.
        self._locks = tuple(asyncio.Lock() for _ in range(64))
        self.explanation_locks = tuple(asyncio.Lock() for _ in range(16))

    async def ping(self):
        await self.db.command("ping")

    async def initialize(self):
        for attempt in range(3):
            try:
                await self._ensure_collections()
                return
            except AutoReconnect:
                if attempt == 2:
                    raise
                await asyncio.sleep(.2 * (attempt + 1))

    async def _ensure_collections(self):
        await self.ping()
        existing = set(await self.db.list_collection_names())
        for name in (*INDEXES, f"{BUCKET}.files", f"{BUCKET}.chunks"):
            if name not in existing:
                try:
                    await self.db.create_collection(name)
                except CollectionInvalid:
                    pass
        for name, indexes in INDEXES.items():
            for fields, unique, *options in indexes:
                await self.db[name].create_index(fields, unique=unique, **(options[0] if options else {}))
        await self.db[f"{BUCKET}.files"].create_index(key("filename", "uploadDate"))
        await self.db[f"{BUCKET}.chunks"].create_index(key("files_id", "n"), unique=True)

    async def close(self):
        await self.client.close()

    @asynccontextmanager
    async def lock_contracts(self, *ids):
        indices = sorted({hash(identifier) % len(self._locks) for identifier in ids})
        async with AsyncExitStack() as stack:
            for index in indices:
                await stack.enter_async_context(self._locks[index])
            yield


@asynccontextmanager
async def connect(uri=None, database=None, *, initialize=False):
    service = MongoDatabase(uri, database)
    try:
        if initialize:
            await service.initialize()
        else:
            await service.ping()
        yield service
    finally:
        await service.close()


async def bulk_replace(collection, records, batch_size=500):
    """Use deterministic identifiers to converge on one record per source row."""
    iterator = iter(records)
    count = 0
    while batch := list(islice(iterator, batch_size)):
        operations = [ReplaceOne({"_id": doc["_id"]}, doc, upsert=True) for doc in batch]
        await collection.bulk_write(operations, ordered=False)
        count += len(batch)
    return count


def document_fields(document):
    """Strip the internal identifier. Public APIs carry stable string identifiers explicitly."""
    return {key: value for key, value in document.items() if key != "_id"}

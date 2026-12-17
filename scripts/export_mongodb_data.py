"""Export public research data from the application database."""
import argparse
import asyncio
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from bson.json_util import dumps

from backend.app.db import connect, document_fields

PUBLIC_COLLECTIONS=("public_datasets","dataset_contracts","dataset_clauses","dataset_sources","legal_knowledge","model_metrics")


@contextmanager
def atomic_output(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as stream:
        temp=Path(stream.name)
        try:
            yield stream
            stream.close()
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)


async def export_collection(db,name,path):
    if name not in PUBLIC_COLLECTIONS:
        raise ValueError("Only public research collections can be exported by this tool.")
    count=0
    with atomic_output(path) as stream:
        stream.write("[")
        async for row in db[name].find({}).sort("_id"):
            stream.write((",\n" if count else "\n")+dumps(row,ensure_ascii=False))
            count+=1
        stream.write("\n]\n")
    return count


async def export_training(db,directory):
    counts={}
    for collection,filename in (("dataset_clauses","sfcrd.jsonl"),("dataset_contracts","sfcrd-contracts.jsonl")):
        counts[filename]=0
        with atomic_output(directory/filename) as stream:
            async for row in db[collection].find({"dataset_partition":"sfcrd"}).sort("_id"):
                record=document_fields(row)
                record.pop("dataset_partition")
                stream.write(dumps(record,ensure_ascii=False)+"\n")
                counts[filename]+=1
    return counts


async def run(args):
    async with connect(database=args.database) as service:
        if args.training:
            result=await export_training(service.db,args.output)
        else:
            result={args.collection:await export_collection(service.db,args.collection,args.output)}
        print(json.dumps(result,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--collection",choices=PUBLIC_COLLECTIONS)
    group.add_argument("--training",action="store_true")
    parser.add_argument("--output",type=Path,required=True,help="JSON path for a collection, directory for --training.")
    parser.add_argument("--database")
    asyncio.run(run(parser.parse_args()))

"""Initialize ContractGuard collections and indexes in the configured database."""
import argparse
import asyncio

from backend.app.db import connect


async def run(database):
    async with connect(database=database,initialize=True) as service:
        names=sorted(await service.db.list_collection_names())
        print(f"{service.db.name}: {len(names)} collections")
        print("\n".join(names))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database")
    asyncio.run(run(parser.parse_args().database))

"""Create private MongoDB archives and restore into a new database."""
import argparse
import asyncio
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from backend.app.db import DEFAULT_DATABASE, DEFAULT_URI, connect


def run_tool(tool, uri, flags):
    if not shutil.which(tool):
        raise SystemExit(f"Install MongoDB Database Tools and put {tool} on PATH.")
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",suffix=".yaml") as config:
        config.write("uri: "+json.dumps(uri)+"\n")
        config.flush()
        result=subprocess.run([tool,f"--config={config.name}",*flags],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if result.returncode:
        raise SystemExit(f"{tool} failed (exit {result.returncode}). Check the archive, database access and tools version.")


def backup(path,database,uri):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        raise SystemExit("Choose a new backup path.")
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".archive") as output:
        run_tool("mongodump",uri,[f"--db={database}",f"--archive={output.name}","--gzip"])
        # Publish without replacing an existing archive.
        os.link(output.name,path)


async def restore(path,source,target,uri):
    if source==target:
        raise SystemExit("Choose a new target database name.")
    if any(not 1<=len(name.encode("utf-8"))<=63 or "*" in name for name in (source,target)):
        raise SystemExit("Provide explicit MongoDB database names of at most 63 UTF-8 bytes.")
    if not path.is_file():
        raise SystemExit("Backup archive not found.")
    async with connect(uri=uri,database=target) as service:
        if await service.db.list_collection_names():
            raise SystemExit("Choose an empty target database.")
    await asyncio.to_thread(run_tool,"mongorestore",uri,[
        f"--archive={path}","--gzip","--stopOnError",f"--nsInclude={source}.*",
        f"--nsFrom={source}.*",f"--nsTo={target}.*"])
    async with connect(uri=uri,database=target) as service:
        if not await service.db.list_collection_names():
            raise SystemExit("No collections were restored. Check the archive's source database name.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="command",required=True)
    dump=modes.add_parser("dump")
    dump.add_argument("archive",type=Path)
    dump.add_argument("--include-private",action="store_true",help="Acknowledge the archive can contain user uploads and session data.")
    recovered=modes.add_parser("restore")
    recovered.add_argument("archive",type=Path)
    recovered.add_argument("--source-database",default=DEFAULT_DATABASE)
    recovered.add_argument("--target-database",required=True)
    args=parser.parse_args()
    uri=os.getenv("MONGODB_URI",DEFAULT_URI)
    if args.command=="dump":
        if not args.include_private:
            dump.error("A full backup may contain private documents. Use --include-private, or use export_mongodb_data for public data.")
        backup(args.archive,os.getenv("MONGODB_DATABASE",DEFAULT_DATABASE),uri)
        print(f"Private backup saved to {args.archive}.")
    else:
        asyncio.run(restore(args.archive,args.source_database,args.target_database,uri))
        print(f"Restored into {args.target_database}. Rebuild the FAISS index on this host.")

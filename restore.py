"""Check all BB2678 ZIPs, extract without overwriting, then check every file (Python 3.10+)."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
import zipfile

BASE = Path(__file__).resolve().parent
ROOT = "BB2678_StoneJetty_ObliqueSwell"

def require(ok, label):
    if not ok:
        raise SystemExit("Verification failed: " + str(label))

def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            sha.update(block)
    return sha.hexdigest()

def restore(folder, dest, check_only):
    index = json.loads((BASE / "release.json").read_text(encoding="utf-8"))
    rows = index["archives"]
    require(index["project"] == ROOT and len(rows) == 10, "release.json")
    target = dest / ROOT
    if not check_only:
        require(not target.exists() and not target.is_symlink(), "choose a new destination")
    listed = (BASE / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    require(listed == [r["sha256"]+"  "+r["name"] for r in rows], "SHA256SUMS")
    for i,r in enumerate(rows,1):
        name = r["name"]
        require(re.fullmatch(f"BB2678_{i:02d}_[A-Za-z0-9_-]+[.]zip",name), name)
        part = folder / name
        require(part.is_file() and part.stat().st_size == r["bytes"], name+" missing or wrong size")
    for r in rows:
        require(digest(folder / r["name"]) == r["sha256"],r["name"])
        print("SHA-256 OK",r["name"],flush=True)
    if check_only:
        return
    dest.mkdir(exist_ok=True,parents=True)
    require(shutil.disk_usage(dest).free > index["extracted_bytes"]+64*2**20, "free space")
    target.mkdir()
    seen = set()
    total = 0
    for r in rows:
        with zipfile.ZipFile(folder / r["name"]) as arc:
            require(len(arc.infolist()) == r["files"],r["name"])
            for info in arc.infolist():
                n = info.filename
                bits = n.split("/")
                require(bits[0] == ROOT and len(bits)>1 and
                        all(re.fullmatch(r"[\w.-]+",b) and b not in (".","..") for b in bits),n)
                p = dest.joinpath(*bits)
                require(target in p.resolve().parents and n.casefold() not in seen,n)
                seen.add(n.casefold())
                total += info.file_size
                require(total <= index["extracted_bytes"],n)
                p.parent.mkdir(parents=True,exist_ok=True)
                with arc.open(info) as src, p.open("xb") as out:
                    shutil.copyfileobj(src,out,2**20)
                require(p.stat().st_size == info.file_size,n)
        print("Extracted",r["files"],r["name"],flush=True)
    require(len(seen)==index["file_count"] and total==index["extracted_bytes"],"file count or size")
    manifest = target / "manifest.json"
    require(digest(manifest)==index["manifest_sha256"],"manifest.json")
    print("Manifest SHA-256",index["manifest_sha256"],flush=True)
    files = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    require({(ROOT+"/"+r["path"]).casefold() for r in files}==seen-{(ROOT+"/manifest.json").casefold()} and len(files)+1==len(seen),"manifest coverage")
    for row in files:
        path = target / row["path"]
        require(target in path.resolve().parents and path.stat().st_size == row["bytes"] and digest(path)==row["sha256"], row["path"])
    print("Verified",len(seen),"files,",total,"bytes including manifest.json",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, help="Directory containing the 10 ZIP files")
    parser.add_argument("destination",type=Path,nargs="?",default=Path("restored"),help="Parent of the restored project")
    parser.add_argument("--check-only",action="store_true",help="Verify ZIP checksums only")
    args=parser.parse_args()
    restore(args.archives.resolve(),args.destination.resolve(),args.check_only)

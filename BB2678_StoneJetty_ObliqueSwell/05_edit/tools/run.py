"""Standalone local bake and rendering driver. All products are in fresh paths."""
from pathlib import Path
import sys,os,shutil,time,subprocess,json,re,datetime,concurrent.futures
W=Path(__file__).resolve().parent
ROOT=W.parents[1]
BL=os.environ.get("BLENDER",r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe")
def log(*s):print(datetime.datetime.now().isoformat(timespec='seconds'),*s,flush=True)
def launch(rd,label,script,threads,*args):
    temp=rd/"temp"/label
    temp.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TEMP=str(temp),TMP=str(temp),BLENDER_USER_RESOURCES=str(rd/"userdata"))
    cmd=[BL,"-b","--factory-startup","--disable-autoexec","-t",str(threads),"--python-exit-code","11","-P",str(W/script),"--",*map(str,args)]
    start=time.perf_counter()
    path=rd/(label+".log")
    with path.open("xb") as f:
        log("start",label)
        rc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,env=env).returncode
    elapsed=time.perf_counter()-start
    log("exit",label,rc,round(elapsed,2))
    if rc or b"Blender quit" not in path.read_bytes():
        raise RuntimeError(path.read_bytes()[-1800:].decode(errors="replace"))
def main():
    action,tag,*args=sys.argv[1:]
    assert re.fullmatch("[A-Za-z0-9_-]+",tag)
    rd=ROOT/"scratch/production"/tag
    assert __debug__ and shutil.disk_usage(ROOT).free>10*2**30
    if action=="bake":
        assert shutil.disk_usage(ROOT).free>56*2**30
        rd.mkdir(parents=True,exist_ok=False)
        shutil.copyfile(W/(tag+".json"),rd/"config.json")
        def solve(c):
            launch(rd,"bake_"+c,"p13_scene.py",10,"--case",c,"--out",rd/c,"--config",rd/"config.json","--bake")
            log("bytes",c,sum(p.stat().st_size for p in (rd/c).rglob("*") if p.is_file()))
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(solve,"AB"))
        for c in "AB":
            launch(rd,"scan_"+c,"p13_scan.py",6,rd,c)
    else:
        label,script,*rest=args
        assert re.fullmatch(r"[a-zA-Z0-9_-]+",label) and script in ("look","verify","capture")
        launch(rd,label,script+".py",8,rd,*rest)
if __name__=="__main__":main()

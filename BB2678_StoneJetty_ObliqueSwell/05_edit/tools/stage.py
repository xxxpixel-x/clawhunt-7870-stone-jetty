"""Prepare an independent project folder, then render only explicitly missing frames."""
from pathlib import Path
import sys,shutil,json,os,struct,time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import ROOT,launch,log
PATTERNS=('config/config_{:04}.uni','data/fluid_data_{:04}.vdb','mesh/fluid_mesh_{:04}.bobj.gz','particles/fluid_particles_{:04}.vdb')
BOARDS=(64,112,144,146,157,185,200,224,264,280,296,312,352,380,384)
WINDOWS=((136,163),(280,312),(374,384))
BFRAMES=sorted(set(BOARDS)|{i for first,last in WINDOWS for i in range(first,last+1)})
def stage(rd,pack,c):
    src=rd/c/'blendcache_jetty'
    target=pack/"03_cache"/c
    assert json.loads((rd/c/"run.json").read_text())['last']==384
    files=[Path(pattern.format(f)) for f in range(1,385) for pattern in PATTERNS]
    assert all((src/p).stat().st_size for p in files)
    size=sum((src/p).stat().st_size for p in files)
    free=shutil.disk_usage(rd).free
    log(c,'cache bytes',size,'free',free)
    assert free>size+20*2**30
    # Leave source and project fully independent by default.
    target.mkdir(parents=True,exist_ok=False)
    for p in files:
        (target/p).parent.mkdir(exist_ok=True)
        if os.environ.get("LINK_LOCAL_BAKE")=="1":
            os.link(src/p,target/p)
        else:shutil.copyfile(src/p,target/p)
    launch(rd,"coverage_"+c,"look.py",6,rd,"coverage",c,pack/"02_assets"/("Density_"+c))
def project(rd,pack,c):
    (pack/"01_project").mkdir(exist_ok=True)
    launch(rd,"project_"+c,"look.py",6,rd,"make",c,pack)
def shoot(rd,pack,c,label,frames):
    target=pack/"04_render/shot_01" if c=='A' else rd/"control"
    pending=[]
    for f in frames:
        path=target/f"jetty_{f:04}.png"
        if path.exists():
            with path.open('rb') as fp:
                assert struct.unpack(">IIBB",fp.read(26)[16:26])==(1920,1080,16,2)
                fp.seek(-12,2)
                assert fp.read()[4:8]==b"IEND"
        else:
            assert not path.with_suffix('.part.png').exists()
            pending.append(f)
    if pending:
        log(c,'frames pending',len(pending))
        assert shutil.disk_usage(rd).free>12*2**30
        launch(rd,label+"_"+c,"capture.py",14,rd,pack,"main",c,*pending)
if __name__=="__main__":
    action,tag,dest,*args=sys.argv[1:]
    assert tag.isalnum()
    rd=ROOT/"scratch/production"/tag
    pack=Path(dest).resolve()
    assert ROOT in pack.parents and pack!=rd
    if action=="stage":
        for c in args[0]:stage(rd,pack,c)
    if action=="project":
        for c in args[0]:project(rd,pack,c)
    if action=="check":
        launch(rd,args[0],"capture.py",6,rd,pack,"check","AB",1,144,192,296,384)
    if action=="test":
        shoot(rd,pack,"A",args[0],[146,200,296,384,64,1,192])
    if action=="render":
        for c in args[0]:shoot(rd,pack,c,args[1],range(1,385))
    if action=="windows":
        shoot(rd,pack,"B",args[0],BFRAMES)

"""Scan connected liquid, cross-sections and backtraced material in one low-res pair."""
import csv
import hashlib
import itertools
import json
from pathlib import Path
import sys
import time

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from transport import Cache, C, S, DECK, audit, cap, inside, local, mac

TARGETS = (280,296,312)
FIRST = 72
SHIFTS = list(itertools.product((0.,-.25,.25),repeat=2))
ROOT = Path(__file__).resolve().parents[2]


def gate(c,split_deck=False):
    # Vertical plane n=0 from the lower tank wall to 2 m past the submerged head.
    # The section is sampled every .0625 m along s, at each cell-centre height.
    z = c.z[1:-1]
    s,z = np.meshgrid(np.arange((-11+c.dx)/C+.03125,3.2,.0625),z)
    s,z = s.ravel(),z.ravel()
    p = np.column_stack((-S*s,C*s,z))
    q = c.indices(p)
    phi,obs,flags = c.quality(p)
    wet = (phi<0)&(obs>0)&((flags&1)!=0)&((flags&2)==0)
    i,j,k = q.astype(int).T
    connected = wet & c.body[i,j,k-1]
    gap = s-cap(z)
    core = (gap<=-c.dx)&(z<=DECK-c.dx)
    nose = (gap>=0)&(gap<2)&(z<DECK)
    top = (s<=.55)&(z>DECK)
    u,v = mac(c.v,q,(0,1)).T
    flux = (C*u+S*v)*(.0625*c.dx*c.ds)  # m^3 during one playback frame
    if split_deck:
        return s[top&wet],z[top&wet],flux[top&wet]
    out = {"core_wet":int(np.count_nonzero(core&wet)),
           "near_solid_wet":int(np.count_nonzero(wet&(gap<0)&(z<=DECK)&~core)),
           "over_wet":int(np.count_nonzero(top&wet)),
           "over_max_s":float(np.max(s[top&wet],initial=-16)),
           "over_min_s":float(np.min(s[top&wet],initial=16))}
    for label,mask in [("nose",nose&connected),("detached_nose",nose&wet&~connected),
                       ("over",top&wet),("over_head",top&wet&(s>=-4)),("core",core&wet),
                       ("edge",wet&(gap<0)&(z<=DECK)&~core)]:
        out[label+"_plus"] = np.maximum(flux[mask],0).sum()
        out[label+"_minus"] = np.minimum(flux[mask],0).sum()
    # Independent all-cell test within the entire collision envelope, one grid
    # spacing inside every face. Do not mistake extrapolated negative phi for water.
    a,b,d = np.nonzero((c.flags[:,:,1:np.searchsorted(c.z,DECK,side="right")]&1)!=0)
    n,r = local(c.x[a,b],c.y[a,b])
    h = c.z[d+1]
    interior = inside(abs(n)+c.dx,r+c.dx,h+c.dx)
    out["solid_fluid_flags"] = int(interior.sum())
    out["solid_wet_cells"] = int(c.wet[a[interior],b[interior],d[interior]+1].sum())
    return out


def heights(c):
    k = c.body.sum(axis=2)
    i,j = np.indices(k.shape)
    f0 = c.phi[i,j,k]
    f1 = c.phi[i,j,k+1]
    h = c.o[2]+(k+.5+np.clip(-f0/np.maximum(f1-f0,1e-5),0,1))*c.dx
    h[k==0] = np.nan
    n,s = local(c.x,c.y)
    wind = (n>-2.3)&(n<-1.26)&(s>-4)&(s<.3)
    ref = (c.x>-5)&(c.x<-4)&(c.y>1)&(c.y<6)
    wall = (c.x>10)&(c.x<11.5)&(c.y>1)&(c.y<6)
    return dict(wind95=np.nanpercentile(h[wind],95),upstream=np.nanmean(h[ref]),
                old_wall=np.nanmean(h[wall]))


def faces(c):
    # Uniform horizontal quadrature every 0.1 m on four vertical faces, direct
    # MAC interpolation at each depth. Only bottom-connected water is counted.
    rows = [dict(frame=c.frame,dx=dx,dy=dy) for dx,dy in SHIFTS]
    for axis,name,pos,sign in [(1,"south",.5,1),(1,"north",1.5,-1),
                               (0,"west",1.8,1),(0,"east",3.2,-1)]:
        start,count = (1.8,14) if axis==1 else (.5,10)
        xy = np.zeros((len(SHIFTS),count,2))
        xy[:,:,axis] = pos
        xy[:,:,1-axis] = start+(np.arange(count)+.5)*.1
        xy += np.array(SHIFTS)[:,None,:]
        z = c.z[1:-1]
        p = np.column_stack((np.repeat(xy.reshape(-1,2),len(z),axis=0),
                             np.tile(z,len(SHIFTS)*count)))
        q = c.indices(p)
        phi,obs,flags = c.quality(p)
        wet = ((phi<0)&(obs>0)&((flags&1)!=0)&((flags&2)==0)).reshape(len(rows),count,-1)
        bulk = np.logical_and.accumulate(wet,axis=2)
        # Water-equivalent thickness of the top 0.5 m, including fractional cells.
        top = np.clip((.5/c.dx)-(bulk.sum(axis=2)[:,:,None]-np.arange(1,len(z)+1)),0,1)*bulk
        speed = mac(c.v,q,(axis,)).reshape(bulk.shape)*sign*c.speed
        for region,w in [("upper",top),("full",bulk)]:
            area = w.sum(axis=(1,2))*.1*c.dx
            flow = (w*speed).sum(axis=(1,2))*.1*c.dx
            if np.min(area)<=0:
                raise ValueError(f"empty {c.frame} {name}")
            for i,row in enumerate(rows):
                key = region+"_"+name
                row[key] = flow[i]/area[i]
                row[key+"_q"] = flow[i]
                row[key+"_area"] = area[i]
    return rows


class Paths:
    """Uniform final volume samples. Backstep using the f velocity for f -> f+1."""
    def __init__(self,c):
        self.end = c.frame
        x = 1.85+np.arange(14)*.1
        # Use midpoints within each band, with no samples on Y=.5 or 1.5.
        y = np.concatenate([lo+(np.arange(n)+.5)*width/n for lo,width,n in
                            [(-.25,.75,8),(.5,1.,10),(1.5,.75,8)]])
        z = -2.35+np.arange(35)*.1
        p = np.stack(np.meshgrid(x,y,z,indexing="ij"),axis=-1).reshape(-1,3)
        i,j,k = c.indices(p).astype(int).T
        phi,obs,flags = c.quality(p)
        ok = (phi<0)&(obs>0)&((flags&1)!=0)&c.body[i,j,k-1]
        self.p = p[ok]
        assert len(self.p)>1000
        self.history = np.empty((self.end-FIRST+1,len(self.p),3),"f")
        self.support = np.zeros(self.history.shape[:2],np.uint8)
        self.save(c)

    def save(self,c):
        t = c.frame-FIRST
        self.history[t] = self.p
        phi,obs,flags = c.quality(self.p)
        n,s = local(*self.p[:,:2].T)
        proxy = inside(n,s,self.p[:,2])
        # Distinct reasons are retained even if the trajectory later returns to water.
        self.support[t] = ((phi>=0).astype("B") + 2*(obs<=0) + 4*((flags&2)!=0)
                           + 8*((flags&1)==0) + 16*proxy + 32*(self.p[:,2]>=DECK))

    def step(self,c):
        q = c.indices(self.p)
        mid = q-.5*c.dt*mac(c.v,q)
        assert ((mid>=.5)&(mid<c.dims-1)).all()
        self.p -= c.ds*mac(c.v,mid)
        self.save(c)

    def export(self,path):
        with (path/f"paths_{self.end}.npz").open("xb") as fp:
            np.savez(fp,p=self.history,support=self.support,first=FIRST,end=self.end)


def surface_samples(p):
    z = p[:,2]
    _,col = np.unique(np.rint(p[:,:2]*100).astype("i"),axis=0,return_inverse=True)
    highest = np.full(col.max()+1,-np.inf)
    np.maximum.at(highest,col,z)
    return z>highest[col]-.49


def follow(c,seed,path):
    # Forward diagnostic on the two original bands. Retain the indexes for
    # linkage to the independent F280 -> F72 backwards integration.
    start = seed.history[-1].astype(float)
    ids = np.flatnonzero(surface_samples(start))
    p = start[ids]
    positions,errors = [],[]
    for f in range(280,c.meta["end"]+1):
        c.read(f)
        phi,obs,flags = c.quality(p)
        n,s = local(*p[:,:2].T)
        errors.append((phi>=0)|(obs<=0)|((flags&1)==0)|((flags&2)!=0)|
                      (c.active&inside(n,s,p[:,2]))|(p[:,2]>=DECK))
        positions.append(p.copy())
        q = c.indices(p)
        mid = q+.5*c.dt*mac(c.v,q)
        assert ((mid>=.5)&(mid<c.dims-1)).all()
        p += c.ds*mac(c.v,mid)
    with (path/"forward.npz").open("xb") as fp:
        np.savez(fp,p=np.asarray(positions,"f"),unsupported=errors,ids=ids)


def write_csv(path,rows):
    with path.open("x",newline="",encoding="utf8") as fp:
        w = csv.DictWriter(fp,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run(src,out,cases="AB"):
    if not __debug__ or (ROOT/"scratch/codex").resolve() not in out.parents:
        raise ValueError("Use a new path below scratch/codex")
    assert cases in ("A","B","AB")
    out.mkdir(parents=True,exist_ok=cases!="AB")
    start = time.monotonic()
    inputs = []
    for case in cases:
        c = Cache(src/case)
        path = out/case
        path.mkdir()
        info,cal = audit(c)
        inputs.append(info)
        if len(inputs)==2:
            assert inputs[0]==inputs[1], [k for k in info if inputs[0][k]!=info[k]]
        waves,series,paths = [],[],[]
        for frame in range(c.meta["end"],0,-1):
            c.read(frame)
            waves.append(dict(frame=frame,**heights(c),**gate(c)))
            if 280<=frame<=312:
                series.extend(faces(c))
            if frame>=FIRST:
                for p in paths:
                    p.step(c)
            if frame in TARGETS:
                paths.append(Paths(c))
            if frame%40==0:
                print(case,frame,round(time.monotonic()-start,1),"s",flush=True)
        for p in paths:
            p.export(path)
        follow(c,paths[-1],path)
        write_csv(path/"sections.csv",waves[::-1])
        write_csv(path/"faces.csv",series[::-1])
        meta = dict(cache=c.meta,calibration=cal,dx=c.dx,dt=c.dt,ds=c.ds,speed=c.speed,
                    max_clock_error=max(c.clock_errors),solver_digest=hashlib.sha256(
                    json.dumps(info,sort_keys=True).encode()).hexdigest())
        (path/"audit.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
    print("Paired solver inputs matched" if cases=="AB" else f"Scanned {cases}",
          round(time.monotonic()-start,1),"s",flush=True)
    return inputs


if __name__=="__main__":
    run(*(Path(k).resolve() for k in sys.argv[sys.argv.index("--")+1:]))

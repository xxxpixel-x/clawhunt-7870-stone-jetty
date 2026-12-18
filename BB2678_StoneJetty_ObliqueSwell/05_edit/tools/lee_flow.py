"""Flux-weighted south face histories, plus mutual-neighbour foam diagnostics."""
import sys,itertools
from pathlib import Path
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from wake_report import table,C,S


def outlet(root,key):
    rows=[]
    with np.load(root/"south"/(key+".npz")) as f:
        p,w,t,flags=[f[v] for v in ("p","w","t","support")]
    assert np.isfinite(p).all() and (w>0).all()
    for r in table(root/"south"/(key+".csv")):
        date=int(r["frame"])
        i=date-72
        sel=t==date
        assert sel.sum()==r["samples"] and np.isclose(w[sel].sum(),r["outward"])
        row=dict(side=key,frame=date,outward=float(r["outward"]),inward=float(r["inward"]),samples=int(sel.sum()))
        if not sel.any():
            rows.append(row)
            continue
        a,b=p[:,sel],flags[:,sel]
        wt=w[sel]/w[sel].sum()
        active=key.endswith("A")
        ok=(b[:i+1]&(63 if active else 47)).max(0)==0
        forward=(b[i:]&(63 if active else 47)).max(0)==0
        x,y,z=a.transpose(2,0,1)
        n=C*x+S*y
        hit=(n[:i]<0)&(n[1:i+1]>=0)&np.maximum.accumulate(n[:i]<=-.5,axis=0)
        h,jj=hit.argmax(0),np.arange(len(wt))
        t0=np.where(hit.any(0),-n[h,jj]/np.maximum(n[h+1,jj]-n[h,jj],1e-8),0)
        def cross(v):
            return v[h,jj]*(1-t0)+v[h+1,jj]*t0
        gap=cross(C*y-S*x)-np.interp(cross(z),[-.04,.33,.82,.87],[1.17,.87,.87,.55])
        gate=ok&hit.any(0)&(gap>=0)&(gap<2)
        def frac(mask):
            return float(wt[mask].sum())
        def mean(u,mask):
            return float(np.average(u[mask],weights=wt[mask])) if mask.any() else None
        j=min(i+32,len(y)-1)
        supported32=(b[i:j+1]&(63 if active else 47)).max(0)==0
        row.update(back=frac(ok),gate=frac(gate),turn=frac(gate&(cross(y)-y[i]>=.5)),
                   always_lee=frac(ok&(n[:i+1].min(0)>0)),
                   ever_north=frac(ok&(y[:i+1].max(0)>1.5)),
                   x72=mean(x[0],ok),y72=mean(y[0],ok),z72=mean(z[0],ok),
                   x0=mean(x[i],ok),z0=mean(z[i],ok),to_frame=71+len(y),
                   forward=frac(forward),dy=mean(y[-1]-y[i],forward),dx=mean(x[-1]-x[i],forward),
                   south0=frac(forward&(y[i:].min(0)<0)),
                   back_in=frac(forward&(y[i+1:].max(0,initial=-1)>.5)),
                   north_return=frac(forward&(y[i+1:].max(0,initial=-1)>1.5)),
                   next_frame=72+j,support32=frac(supported32),dy32=mean(y[j]-y[i],supported32))
        rows.append(row)
    return rows


def neighbours(a,b):
    # Enumerate all pairs within 24 mm via eight corners of the enclosing cube.
    # For each point in a return nearest and second distance (clipped to 24 mm).
    h=.024
    mult=np.array([1000000,1000,1])
    def index(x):
        return np.floor(x/(2*h)).astype(int)@mult
    bins=index(b)
    order=bins.argsort()
    bins=bins[order]
    offsets=np.array(list(itertools.product((-h,h),repeat=3)))
    targets=index(a[:,None]+offsets).ravel()
    lo=np.searchsorted(bins,targets)
    counts=np.searchsorted(bins,targets,"right")-lo
    ai=np.repeat(np.arange(len(lo)),counts)
    bi=order[lo[ai]+np.arange(len(ai))-(np.cumsum(counts)-counts)[ai]]
    ai//=8
    d=np.linalg.norm(a[ai]-b[bi],axis=1)
    take=d<h
    d,ai,bi=d[take],ai[take],bi[take]
    best=np.full(len(a),h)
    second=best.copy()
    idx=np.full(len(a),-1,int)
    np.minimum.at(best,ai,d)
    winner=d==best[ai]
    idx[ai[winner]]=bi[winner]
    rest=idx[ai]!=bi
    np.minimum.at(second,ai[rest],d[rest])
    return idx,best,second


def foam(root,key):
    result=[]
    with np.load(root/"tracks"/key/"foam.npz") as data:
        for first in ([280,352] if "384" in data else [280]):
            a=data[str(first)][:,:3].astype(float)
            x,y,z=a.T
            ids=np.flatnonzero((x>=1.8)&(x<3.2)&(y>=.5)&(y<1.5))
            start=a[ids]
            initial=len(ids)
            assert initial
            ref=start
            for f in range(first+1,first+33):
                b=data[str(f)][:,:3].astype(float)
                nxt,d,alt=neighbours(a[ids],b)
                # Require mutual nearest and a margin to both runners-up.
                rev,rd,other=neighbours(b[nxt],a)
                keep=(nxt>=0)&(rev==ids)&(d<.018)&(alt-d>.004)&(other-rd>.004)
                ref,ids=ref[keep],nxt[keep]
                assert len(ids)==len(set(ids))
                delta=b[ids]-ref
                result.append(dict(side=key,first=first,frame=f,initial=initial,continuous=len(ids),
                    along=int(((delta[:,0]>0)&(delta[:,1]<0)).sum()),
                    med_x=float(np.median(delta[:,0])) if len(ids) else None,
                    med_y=float(np.median(delta[:,1])) if len(ids) else None,
                    med_length_xy=float(np.median(np.linalg.norm(delta[:,:2],axis=1))) if len(ids) else None))
                a=b
    return result

"""Use system Python + NumPy/Pillow. No new bakes, renders or changes to the inputs."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TESTS = ("base","downstream","coarse")
DATES = (280,296,312)
C,S = np.cos(np.deg2rad(35)),np.sin(np.deg2rad(35))


def trace(p,w,active,first=72):
    """First forward crossing after reaching the upstream half-metre plane."""
    x,y,z = p.transpose(2,0,1)
    n = C*x+S*y
    s = C*y-S*x
    hit = (n[:-1]<0)&(n[1:]>=0)&np.maximum.accumulate(n[:-1]<=-.5,axis=0)
    t,j = hit.argmax(0),np.arange(x.shape[1])
    ratio = -n[t,j]/np.maximum(n[t+1,j]-n[t,j],1e-8)
    ratio[~hit.any(0)] = 0
    def crossing(a):
        return a[t,j]*(1-ratio)+a[t+1,j]*ratio
    gap = crossing(s)-np.interp(crossing(z),[-.04,.33,.82,.87],[1.17,.87,.87,.55])
    # B has no physical pier. Test the same virtual crossing and deck height.
    ok = (w & (63 if active else 47)).max(0)==0
    open_gate = hit.any(0)&(gap>=0)&(gap<2.)
    dy = crossing(y)-y[-1]
    peak = np.where(np.arange(len(x))[:,None]>=t+1,y,-100).max(0)-y[-1]
    turn = open_gate&(dy>=.5)
    route = ok&turn
    toe_limit = (1.59-.55)*S+1.17*C
    wind = ((n>-2.3)&(n<-1.26)&(s>-4)&(s<.3)).any(0)
    _,col = np.unique(np.rint(p[-1,:,:2]*100).astype("i"),axis=0,return_inverse=True)
    highest = np.full(col.max()+1,-np.inf)
    np.maximum.at(highest,col,z[-1])
    upper = z[-1]>highest[col]-.49
    box = (y[-1]>.5)&(y[-1]<1.5)
    stats = {}
    for label,mask in (("full",box),("upper",box&upper)):
        def count(m):
            return int((mask&m).sum())
        a = (first+t+ratio)[mask&route]
        stats[label] = dict(samples=int(mask.sum()),supported=count(ok),gate=count(ok&open_gate),
            turn=count(route),ratio=float(count(route)/mask.sum()),post_peak=count(ok&open_gate&(peak>=.5)),
            drop025=count(ok&open_gate&(dy>=.25)),drop075=count(ok&open_gate&(dy>=.75)),
            unsupported_turn=count(turn&~ok),wind_then_turn=count(wind&route),
            from_outside_toe_shadow=count(route&(crossing(y)>toe_limit)&(y[-1]<toe_limit)),
            at_deck=count((w&32).any(0)),solid=count((w&(22 if active else 6)).any(0)),
            crossing_frame_p10_50_90=np.percentile(a,[10,50,90]).tolist() if len(a) else [])
    return stats,dict(route=route,valid=ok,gate=ok&open_gate,box=box,top=upper,wind=wind,
                      crossing_frame=np.where(hit.any(0),first+t+ratio,np.nan))


def both_faces(a,b,layer):
    def one(records):
        assert np.array_equal(np.sort(records["frame"]),np.arange(280,313))
        u,v = [records[layer+"_"+face] for face in ("south","north")]
        net = sum(records[layer+"_"+k+"_q"] for k in ("north","south","east","west"))
        return dict(both=int(((u>.02)&(v>.02)).sum()),south=float(u.mean()),north=float(v.mean()),
                    net_4faces_m3_playback_s=float(net.mean()))
    a,b = one(a),one(b)
    delta = a["south"]+a["north"]-b["south"]-b["north"]
    return dict(A=a,B=b,delta=delta,passed=a["both"]>=17 and delta>.05)


def table(path):
    a = np.genfromtxt(path,names=True,delimiter=",")
    assert np.isfinite(a.view("f8")).all()
    return a


def gate_stats(d):
    a = table(d/"sections.csv")
    assert np.array_equal(a["frame"],np.arange(1,len(a)+1)) and len(a)>=312
    h = a[:312]
    b = h[h["over_wet"]>0]
    keys = ("nose_plus","nose_minus","detached_nose_plus","core_plus","edge_plus","core_minus",
            "edge_minus","over_plus","over_minus","over_head_plus","solid_fluid_flags","solid_wet_cells")
    return dict(wind95_f160=float(h["wind95"][159]),wind_peak_f=int(h["wind95"][:200].argmax()+1),
        wind_peak_z=float(h["wind95"][:200].max()),old_wall_f312=float(h["old_wall"][-1]),
        incident_peak_z=float(h["upstream"][:120].max()),incident_peak_f=int(h["upstream"][:120].argmax()+1),
        nose_peak_f=int(h["nose_plus"].argmax()+1),
        over_frames=[int(b["frame"].min()),int(b["frame"].max())] if len(b) else [],
        over_s=[float(b["over_min_s"].min()),float(b["over_max_s"].max())] if len(b) else [],
        all_cache_over_head=float(a["over_head_plus"].sum()),all_cache_solid_flags=int(a["solid_fluid_flags"].sum()),
        **{k:float(h[k].sum()) for k in keys})


def separation(d,labels):
    # Compare identical, continuously supported cohorts at the start and end of
    # each interval. Report minimum sampled 3-D separation, not a parcel boundary.
    with np.load(d/"forward.npz") as f:
        p,errors,ids = f["p"],f["unsupported"],f["ids"]
    out = {}
    assert len(p) in (33,105) and np.isfinite(p).all()
    for length in sorted({33,len(p)}):
        ok = ~errors[:length].any(0)
        north = ok&(p[0,:,1]>1.5)
        south = ok&(p[0,:,1]<.5)
        assert min(north.sum(),south.sum())>10
        m = dict(north=int(north.sum()),south=int(south.sum()),
                 north_turn=int((north&labels["route"][ids]).sum()),
                 north_gate=int((north&labels["gate"][ids]).sum()),
                 dropped=int((~ok&((p[0,:,1]>1.5)|(p[0,:,1]<.5))).sum()))
        series = []
        for t in range(length):
            a,b = p[t,north],p[t,south]
            dist2 = sum((a[:,axis,None]-b[None,:,axis])**2 for axis in range(3))
            series.append(float(np.sqrt(dist2.min())))
            m[str(t+280)] = dict(centroid_gap_y=float(a[:,1].mean()-b[:,1].mean()),
                                 minimum_3d=series[-1])
        m["minimum_3d"] = min(series)
        m["minimum_frame"] = 280+int(np.argmin(series))
        out[str(279+length)] = m
    return out


def describe(src):
    result = {}
    for name in TESTS:
        item = result[name] = {}
        faces = []
        for case in "AB":
            d = src/name/case
            meta = json.loads((d/"audit.json").read_text(encoding="utf8"))
            assert meta["cache"]["case"]==case
            faces.append(table(d/"faces.csv"))
            r = item[case] = dict(audit=meta,gate=gate_stats(d),paths={})
            for f in DATES:
                with np.load(d/f"paths_{f}.npz") as raw:
                    p,w = raw["p"],raw["support"]
                    assert int(raw["first"])==72 and len(p)==f-71
                    assert np.isfinite(p).all() and p.shape[:2]==w.shape
                stats,labels = trace(p,w,case=="A")
                r["paths"][str(f)] = stats
                if f==280:
                    r["separation"] = separation(d,labels)
        assert item["A"]["audit"]["solver_digest"]==item["B"]["audit"]["solver_digest"]
        item["faces"] = {}
        for layer in ("upper","full"):
            rows = []
            for x in (0,-.25,.25):
                for y in (0,-.25,.25):
                    a,b = [t[(t["dx"]==x)&(t["dy"]==y)] for t in faces]
                    rows.append(dict(dx=x,dy=y,**both_faces(a,b,layer)))
            item["faces"][layer] = dict(center=rows[0],pass_count=sum(t["passed"] for t in rows),boxes=rows)
            def passed(f):
                a,b = [item[k]["paths"][str(f)][layer]["ratio"] for k in "AB"]
                return a>=.05 and a-b>=.05
            item["paths_pass_"+layer] = sum(map(passed,DATES))>=2
        print(name, "faces (upper, full)",*[item["faces"][z]["pass_count"] for z in ("upper","full")],
              "paths (upper, full)",item["paths_pass_upper"],item["paths_pass_full"])
    return result


def controls():
    # Synthetic world paths, including a straight crossing, air, solid and overtopping.
    n = np.array([-1.,-.1,.1,2.3])
    y = np.array([2.3,2.,1.9,.9])
    x = (n-S*y)/C
    p = np.stack([x,y,np.full(4,-.1)],axis=1)[:,None].repeat(6,axis=1)
    p[:,1,1] = .9
    p[:,5,1] = [1.,.75,.7,.6]  # below the cap at the crossing
    p[:,5,0] = (n-S*p[:,5,1])/C
    w = np.zeros((4,6),np.uint8)
    w[2,2],w[1,3],w[3,4] = 1,4,32
    assert trace(p,w,True)[1]["route"].tolist()==[True,False,False,False,False,False]
    # Same-pair and weak opposite-sign controls cannot pass.
    data = np.zeros(33,[(k,"f8") for k in ["frame","upper_north","upper_south"]+
                         ["upper_"+k+"_q" for k in ("north","south","east","west")]])
    data["frame"] = np.arange(280,313)
    data["upper_north"] = data["upper_south"] = .1
    assert not both_faces(data,data,"upper")["passed"]
    weak = data.copy()
    weak["upper_south"] = .01
    assert not both_faces(weak,data,"upper")["passed"]
    assert both_faces(data,weak,"upper")["passed"]


def main(run,base,output):
    if not __debug__ or (ROOT/"scratch/codex").resolve() not in output.parents:
        raise ValueError("Use normal Python and a new path under scratch/codex")
    controls()
    stats = describe(run/"scan")
    foam = {}
    for case in "AB":
        with (base/case/"particles.csv").open() as fp:
            rows = list(csv.DictReader(fp))
        assert [int(r["frame"]) for r in rows]==list(range(1,385))
        num,den = [sum(int(r[k]) for r in rows[191:240]) for k in ("lee_advected","lee_foam")]
        foam[case] = dict(num=num,den=den,ratio=num/den)
    stats["foam"] = foam
    stats["reference_sha256"] = hashlib.sha256((base/"CHECKSUMS.sha256").read_bytes()).hexdigest()
    output.mkdir(parents=True,exist_ok=False)
    (output/"report.json").write_text(json.dumps(stats,indent=2,allow_nan=False),encoding="utf8")
    with (output/"paths.csv").open("x",newline="",encoding="utf8") as fp:
        writer = None
        for test in TESTS:
            for case in "AB":
                for frame,results in stats[test][case]["paths"].items():
                    for layer,row in results.items():
                        rec = dict(test=test,case=case,frame=frame,layer=layer,**row)
                        if writer is None:
                            writer = csv.DictWriter(fp,fieldnames=list(rec))
                            writer.writeheader()
                        writer.writerow(rec)
    print("Controls OK. Reference",stats["reference_sha256"])


if __name__=="__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))

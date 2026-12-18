"""Read evaluated liquid vertices in world space and compare identical frames and windows."""
import bpy, json, csv, sys
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture import open_shot
import foam
root=Path(sys.argv[-2]).resolve()
out=Path(sys.argv[-1]).resolve()
assert __debug__ and bpy.app.background
C,S=np.cos(np.deg2rad(35.)),np.sin(np.deg2rad(35.))
rows=[dict(frame=f) for f in range(1,385)]
for c in "AB":
    s,dom,atlas=open_shot(root,c)
    with (root/'03_cache/analysis'/c/'sections.csv').open() as fp:
        p95={int(r['frame']):float(r['wind95']) for r in csv.DictReader(fp)}
    for row in rows:
        f=row['frame']
        s.frame_set(f)
        foam.check(dom,atlas,f)
        ev=dom.evaluated_get(bpy.context.evaluated_depsgraph_get())
        v=np.empty((len(ev.data.vertices),3),'f')
        ev.data.vertices.foreach_get('co',v.ravel())
        m=np.asarray(ev.matrix_world)
        assert np.allclose(m[:3,:3],np.eye(3)) and np.isfinite(v).all()
        x,y,z=(v+m[:3,3]).T
        n,t=C*x+S*y,-S*x+C*y
        region=(n>-2.3)&(n<-1.26)&(t>-4)&(t<.3)
        assert region.any() and len(v)>50000
        row[c]=dict(mesh_max_z_m=float(z.max()),windward_max_z_m=float(z[region].max()),
                    windward_connected_p95_m=p95[f],mesh_vertices=len(v),region_vertices=int(region.sum()))
        if f%48==0:print('Measured',c,f,flush=True)
keys=('mesh_max_z_m','windward_max_z_m','windward_connected_p95_m')
for row in rows:row['A_minus_B']={k:row['A'][k]-row['B'][k] for k in keys}
def peak(side,key):
    row=max(rows,key=lambda r:r[side][key])
    return dict(frame=row['frame'],value_m=row[side][key])
summary={c:{k:peak(c,k) for k in keys} for c in ('A','B','A_minus_B')}
info=dict(method='Evaluated FLIP liquid mesh vertices in world metres, excluding spray and foam particles. Whole-tank extrema can include wall reflections. Connected p95 uses the VDB interface in sections.csv. Compare A and B at the same frame.',
          region='n=x*cos(35 deg)+y*sin(35 deg), t=-x*sin(35 deg)+y*cos(35 deg), -2.30<n<-1.26 and -4<t<0.30 m',
          frames=384,fps=24,peak=summary,same_frame=rows)
with out.open('x',encoding='utf8') as fp:json.dump(info,fp,indent=2,allow_nan=False)
print(json.dumps(summary),flush=True)

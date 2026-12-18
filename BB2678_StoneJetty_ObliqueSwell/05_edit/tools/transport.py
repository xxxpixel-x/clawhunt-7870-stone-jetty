"""Blender 4.2 p04 diagnostics. Grid samples are in index space, positions in scene metres."""
import gzip
import itertools
import json
from pathlib import Path
import sys

import numpy as np
try:
    import openvdb
except ImportError:
    import pyopenvdb as openvdb

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_scene import serialize
from fields import surface

C, S = np.cos(np.deg2rad(35)), np.sin(np.deg2rad(35))
DECK = 1.84
# (height, half-width, head) verified against each saved collision proxy.
TIERS = np.array([[-3.10,1.59,1.17],[-.04,1.59,1.17],[.33,1.36,.87],
                  [.82,1.36,.87],[.87,1.24,.55],[DECK,1.24,.55]])


def local(x,y):
    return C*x+S*y, -S*x+C*y


def cap(z):
    return np.interp(z,TIERS[:,0],TIERS[:,2])


def inside(n,s,z):
    """Stepped, chamfered prism including the portion outside the tank at the root."""
    w = np.interp(z,TIERS[:,0],TIERS[:,1])
    return ((z <= DECK) & (z >= -3.1) & (s>=-16) & (abs(n) <= w)
            & (s <= cap(z) - np.maximum(0.,abs(n)-w+.55)*(.52/.55)))


def interp(a,q):
    """Linear interpolation at fractional index q (N x 3). Caller bounds points."""
    lower = q.astype(np.int32)
    x,y,z = lower.T
    i,j,k = (q-lower).T
    lo = (1-j)*((1-k)*a[x,y,z]+k*a[x,y,z+1])+j*((1-k)*a[x,y+1,z]+k*a[x,y+1,z+1])
    hi = (1-j)*((1-k)*a[x+1,y,z]+k*a[x+1,y,z+1])+j*((1-k)*a[x+1,y+1,z]+k*a[x+1,y+1,z+1])
    return (1-i)*lo+i*hi


def mac(velocity,q,axes=(0,1,2)):
    """q measured from the low corner. Component i is on the low face along i."""
    return np.column_stack([interp(velocity[...,i], q-.5+np.eye(3)[i]*.5) for i in axes])


class Cache:
    def __init__(self,folder):
        self.folder = folder
        self.meta = m = json.loads((folder/"run.json").read_text(encoding="utf8"))
        assert m["case"] == folder.name and m["enabled"] == (folder.name=="A")
        assert m["end"] == m["last"] >= 312 and m["mode"]=="smoke" and m["fps"]==24
        assert all(m[k] for k in ("data","mesh","particles"))
        self.root = folder/m["cache"]
        self.o = np.asarray(m["origin"])
        self.dx = m["domain"][0]/m["resolution"]
        self.dims = np.rint(np.asarray(m["domain"])/self.dx).astype(int)
        assert np.allclose(self.dims*self.dx,m["domain"])
        assert np.allclose(self.o,[-12,-11,-2.666667])
        # Empirical check below against FLIP displacements, not Blender's particle.velocity.
        self.dt = m["scale"]*2.5/m["fps"]
        self.ds = self.dt*self.dx
        self.speed = self.ds*m["fps"]
        self.active = m["enabled"]
        self.clock_errors = []
        self.z = self.o[2]+(np.arange(self.dims[2])+.5)*self.dx
        grids = {g.name:g for g in openvdb.readAllGridMetadata(str(self.path(160)))}
        for k in ("velocity","phi","flags","phi_obstacle"):
            g = grids[k]
            assert np.allclose(g.transform.voxelSize(), self.dx)
            assert np.array_equal(g.metadata["file_base_resolution"],self.dims)
            assert np.allclose(g.transform.indexToWorld((0,0,0)),0)
        assert grids["velocity"].gridClass == "staggered"
        self.x,self.y = np.meshgrid(*[self.o[i]+(np.arange(n)+.5)*self.dx
                                     for i,n in enumerate(self.dims[:2])],indexing="ij")

    def path(self,f):
        return self.root/f"data/fluid_data_{f:04}.vdb"

    def read(self,f):
        cfg = gzip.decompress((self.root/f"config/config_{f:04}.uni").read_bytes())
        assert len(cfg)==204 and np.array_equal(np.frombuffer(cfg,"<i4")[1:4],self.dims)
        fl = np.frombuffer(cfg,"<f4")
        # Observed in Blender 4.2.23. f[49] grows by ~0.030208/frame.
        assert np.allclose(fl[6:9]+fl[33:36],self.o,atol=1e-5)
        self.clock_errors.append(abs(float(fl[49])-f*self.dt))
        assert self.clock_errors[-1]<.001
        def get(k):
            a = np.empty((*self.dims,3) if k=="velocity" else self.dims,np.int32 if k=="flags" else np.float32)
            grid=openvdb.read(str(self.path(f)),k)
            grid.copyToArray(a)
            if not np.isfinite(a).all():
                raise ValueError((k,f))
            return a
        self.phi,self.obs,self.flags,self.v = map(get,("phi","phi_obstacle","flags","velocity"))
        self.wet = (self.phi<0)&(self.obs>0)&((self.flags&1)!=0)&((self.flags&2)==0)
        self.body = np.logical_and.accumulate(self.wet[:,:,1:],axis=2)
        self.frame = f

    def indices(self,p):
        return (p-self.o)/self.dx

    def quality(self,p):
        q = self.indices(p)
        assert ((q>=.5)&(q<self.dims-1)).all()
        return interp(self.phi,q-.5),interp(self.obs,q-.5),self.flags[tuple(q.astype(int).T)]


def flip_positions(scene,f):
    import bpy
    scene.frame_set(f)
    ev = bpy.data.objects["Sea_FLIP"].evaluated_get(bpy.context.evaluated_depsgraph_get())
    ps = next(s for s in ev.particle_systems if s.settings.type=="FLIP")
    a = np.empty((len(ps.particles),3),"f")
    ps.particles.foreach_get("location",a.ravel())
    assert len(a)>10000 and np.isfinite(a).all()
    return a


def nearest_error(x,b):
    """Nearest within 0.025 m via eight half-bin probes. No particle ID assumed."""
    def bins(a):
        return np.floor((a+[12,11,3])/.05).astype(int) @ np.array([1000000,1000,1])
    k = bins(b)
    idx = k.argsort()
    k,b = k[idx],b[idx]
    _,counts = np.unique(k,return_counts=True)
    best = np.full(len(x),np.inf)
    delta = np.zeros_like(x)
    for d in itertools.product((-.025,.025),repeat=3):
        h = bins(x+np.array(d))
        start = np.searchsorted(k,h)
        for offset in range(int(counts.max())):
            j = np.minimum(start+offset,len(k)-1)
            diff = b[j]-x
            e = np.sum(diff**2,axis=1)
            m = (h==k[j])&(e<best)
            best[m],delta[m] = e[m],diff[m]
    return np.sqrt(best),delta


def calibration(scene,c,f):
    c.read(f)
    x = flip_positions(scene,f)
    b = flip_positions(scene,f+1)
    x = x[(abs(x[:,0])<6)&(abs(x[:,1])<5)&(x[:,2]>-2)]
    u = mac(c.v,c.indices(x))
    m = np.linalg.norm(u,axis=1)>1
    x,u = x[m],u[m]
    # Fit with a search centred on the unmoved points as an independent check.
    d0,delta = nearest_error(x,b)
    ok = d0<.012
    fit = np.median(np.sum(delta[ok]*u[ok],1)/np.sum(u[ok]**2,1))
    d1,_ = nearest_error(x+u*c.ds,b)
    d2,_ = nearest_error(x+u*(c.meta["scale"]/24),b)
    assert abs(fit/c.ds-1)<.04 and np.median(d1)<.001 and np.median(d1)<np.median(d2)
    return dict(frame=f,count=len(x),fit_points=int(ok.sum()),fit_m=float(fit),expected_m=c.ds,
                still_median_m=float(np.median(d0)),advected_median_m=float(np.median(d1)),
                advected_within_1mm=float(np.mean(d1<.001)),scale_over_fps_median_m=float(np.median(d2)))


def audit(c):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(c.folder/"jetty.blend"),load_ui=False)
    scene = bpy.context.scene
    assert bpy.app.build_hash.decode()==c.meta["build"]and bpy.app.version[:2] == (4, 2)
    assert scene.render.fps==24 and scene.frame_end==c.meta["end"]
    scene.frame_set(1)
    ob = bpy.data.objects["Sea_FLIP"]
    settings = ob.modifiers["FLIP"].domain_settings
    assert np.allclose(np.min([tuple(ob.matrix_world @ v.co) for v in ob.data.vertices],axis=0),c.o)
    assert Path(bpy.path.abspath(settings.cache_directory)).resolve()==c.root
    assert settings.time_scale==c.meta["scale"] and settings.resolution_max==c.meta["resolution"]
    obj = bpy.data.objects["StoneJetty_Effector"]
    assert obj.modifiers["EFFECTOR"].effector_settings.use_effector==c.active
    ref = [(x*C-y*S,y*C+x*S,z) for z,w,h in TIERS for x,y in
           [(-w,-16),(w,-16),(w,h-.52),(w-.55,h),(.55-w,h),(-w,h-.52)]]
    assert np.allclose([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices],ref,atol=1.e-5)
    inputs = {}
    for o in scene.objects:
        for mod in o.modifiers:
            if mod.type!="FLUID":
                continue
            config = serialize(getattr(mod,mod.fluid_type.lower()+"_settings"))
            if o==obj:
                config.pop("use_effector")
            inputs[o.name] = [list(map(list,o.matrix_world)),[list(v.co) for v in o.data.vertices],config]
            if o.animation_data and o.animation_data.action:
                a = o.animation_data
                inputs[o.name].append([[curve.data_path,curve.array_index,
                    [[list(k.co),list(k.handle_left),list(k.handle_right),k.interpolation] for k in curve.keyframe_points]]
                    for curve in a.action.fcurves])
    assert len(inputs)==5
    old = c.folder/"fields.npz"
    if old.exists():
        with np.load(old) as data:
            assert np.array_equal(data["x"],c.x) and np.array_equal(data["y"],c.y)
            z,uv = data["z"],data["uv"]
            for f in (1,160,216,296,312):
                _,_,h,v = surface(c.path(f),c.meta)
                assert np.array_equal(h,z[f-1],equal_nan=True) and np.array_equal(v,uv[f-1],equal_nan=True)
    calibration_rows = [calibration(scene,c,f) for f in (160,216)]
    print(c.folder.name,calibration_rows,flush=True)
    return inputs,calibration_rows

"""Render directly from saved projects and verify scene dependencies in a fresh process."""
from pathlib import Path
import sys,bpy,json,time,numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import look,foam

def open_shot(pack,c):
    file=pack/"01_project"/(c+"_North_Channel.blend")
    bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False,use_scripts=False)
    s=bpy.context.scene
    dom=bpy.data.objects["Sea_FLIP"]
    d=dom.modifiers["FLIP"].domain_settings
    assert d.has_cache_baked_mesh and d.has_cache_baked_data and d.has_cache_baked_particles
    assert (d.cache_frame_start,d.cache_frame_end,d.cache_frame_pause_data)==(1,384,384)
    assert d.resolution_max==112 and d.mesh_scale==3
    assert d.cache_directory.startswith("//")
    assert Path(bpy.path.abspath(d.cache_directory)).resolve()==(pack/"03_cache"/c).resolve()
    assert not bpy.data.libraries
    for path in bpy.utils.blend_paths():
        target=Path(bpy.path.abspath(path)).resolve()
        assert path.startswith("//") and pack in target.parents
        if target.name=="blendcache_"+file.stem:
            # Synthesized by Blender for native fluid particle systems. No external point cache.
            assert not any(p.point_cache.use_external for p in dom.particle_systems)
        else:
            assert target.exists(),path
    assert bpy.data.collections["01 | Headworks"].hide_render==(c=="B")
    assert bpy.data.objects["StoneJetty_Effector"].modifiers["EFFECTOR"].effector_settings.use_effector==(c=="A")
    assert (s.frame_start,s.frame_end,s.render.fps,s.render.fps_base)==(1,384,24,1.)
    assert (s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage)==(1920,1080,100)
    assert s.render.image_settings.color_depth=="16" and s.render.image_settings.color_mode=='RGB'
    assert s.camera.animation_data and s.camera.data.type=="PERSP"
    print("Project",file.name,dict(engine=s.render.engine,spp=s.cycles.samples,scale=d.mesh_scale,objects=len(s.objects),camera=[list(r) for r in s.camera.matrix_world],lens_mm=s.camera.data.lens,cache=d.cache_directory),flush=True)
    return s,dom,pack/"02_assets"/("Density_"+c)

def verify(pack,c,frames):
    s,dom,atlas=open_shot(pack,c)
    poses=[]
    for f in frames:
        s.frame_set(f)
        poses.append([list(r) for r in s.camera.matrix_world])
        foam.check(dom,atlas,f)
        ev=dom.evaluated_get(bpy.context.evaluated_depsgraph_get())
        pts={ps.settings.type:len(ps.particles) for ps in ev.particle_systems}
        assert pts["FLIP"]>10000
        if f>100:assert min(pts["SPRAY"],pts["FOAM"])>0
        print("Verified",c,f,pts,flush=True)
    if frames[0]==1 and frames[-1]==384:
        assert abs(np.linalg.norm(np.array(poses[0])[:3,3]-np.array(poses[-1])[:3,3])-4.05)<.001
    return poses

if __name__=='__main__':
    assert __debug__ and bpy.app.background and bpy.app.version[:2] == (4, 2)
    root,base,mode,c,*raw=sys.argv[sys.argv.index("--")+1:]
    pack=Path(base).resolve()
    frames=list(map(int,raw))
    if mode=="check":
        assert verify(pack,"A",frames)==verify(pack,"B",frames)
    else:
        s,dom,atlas=open_shot(pack,c)
        if mode=="main":out=pack/"04_render/shot_01" if c=="A" else Path(root)/"control"
        else:out=Path(root)/mode
        look.take(s,c,out,frames,atlas)

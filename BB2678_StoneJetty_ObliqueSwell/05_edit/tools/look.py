"""North Channel. Native editable Mantaflow/Cycles setup, no autoexec or handlers."""
import bpy, numpy as np
from pathlib import Path
import time,json,sys,hashlib,struct
HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from finish_scene import finish
from tide_scene import CAMS,fit,style
from tide_shots import CAMERA,filter_sky
from tide_wet import blocks,cloud
from p13_scan import apply_deck_masonry_offset
from review import device
import foam
from mathutils import Vector
import math

def dolly(s):
    """The camera travels on a straight rail. A keyed aim bone follows the lee."""
    cam=s.camera
    cam.name="North Channel | Dolly"
    cam.data.type="PERSP"
    cam.data.lens=68.
    cam.data.sensor_width=36.
    cam.data.sensor_fit='HORIZONTAL'
    target=Vector((1.18,-.25,.80))
    a=math.radians(68)
    tilt=math.radians(31)
    direction=Vector((-math.sin(a)*math.cos(tilt),math.cos(a)*math.cos(tilt),math.sin(tilt)))
    rot=(-direction).to_track_quat('-Z','Y')
    cam.rotation_euler=rot.to_euler()
    bpy.ops.object.armature_add(enter_editmode=False,location=target)
    rig=bpy.context.object
    rig.name="Shot 01 | Aim control"
    rig.show_in_front=True
    rig.hide_render=True
    bone=rig.pose.bones[0]
    bone.name="Lee aim"
    con=cam.constraints.new("TRACK_TO")
    con.target=rig
    con.subtarget=bone.name
    con.track_axis='TRACK_NEGATIVE_Z'
    con.up_axis='UP_Y'
    for frame,dist in [(1,24.7),(384,20.65)]:
        cam.location=target+direction*dist
        cam.keyframe_insert(data_path='location', frame=frame, group="Push in")
    for frame,x in [(1,0.),(114,0.),(290,.48),(384,.52)]:
        bone.location.x=x
        bone.keyframe_insert(data_path='location',frame=frame,group="Follow the current")
    for ob in (cam,rig):
        for curve in ob.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation="BEZIER"
                key.handle_left_type=key.handle_right_type="AUTO_CLAMPED"
            curve.update()
    s.frame_set(1)

def wetness(src):
    # Contact memory is an ordinary animated object property. Preserve it on save.
    with np.load(src) as arc:
        assert np.allclose(arc['coords'],cloud(),atol=1.e-5)
        data=arc['wet']
    i=0
    for ob in blocks():
        j=i+len(ob.data.vertices)
        a=data[:,i:j].mean(1)
        i=j
        ob.color[3]=0.
        if a.max()<.001: continue
        for f in [*range(1,385,3),384]:
            ob.color[3]=float(a[f-1])
            ob.keyframe_insert(data_path='color',index=3,frame=f,group='Wash and dry')
    assert i==data.shape[1]
    for mat in {ob.data.materials[0] for ob in blocks()}:
        t=mat.node_tree
        shader=t.nodes["Principled BSDF"]
        attr=t.nodes.new("ShaderNodeObjectInfo")
        attr.location=(-200,1100)
        attr.label="Recent water contact"
        for i,(key,factor) in enumerate([("Base Color",.43),("Roughness",.46)]):
            dst=shader.inputs[key]
            src=dst.links[0].from_socket
            m=t.nodes.new("ShaderNodeMixRGB")
            m.blend_type="MULTIPLY"
            m.location=(40,920-200*i)
            m.inputs[2].default_value=(factor,factor,factor,1.)
            t.links.new(attr.outputs["Alpha"],m.inputs[0])
            t.links.new(src,m.inputs[1])
            t.links.new(m.outputs[0],dst)

def create(src,c,project=None,atlas=None,partial=False):
    meta=json.loads((src/c/"run.json").read_text())
    cfg=json.loads(((src if partial else src/c)/"config.json").read_text())
    bpy.ops.wm.open_mainfile(filepath=str(src/c/"jetty.blend"),load_ui=False,use_scripts=False)
    bpy.context.preferences.filepaths.save_version=0
    s=bpy.context.scene
    dom=bpy.data.objects["Sea_FLIP"]
    d=dom.modifiers["FLIP"].domain_settings
    assert Path(bpy.path.abspath(d.cache_directory)).resolve()==(src/c/meta['cache']).resolve()
    assert partial or (d.has_cache_baked_data and d.has_cache_baked_mesh and d.has_cache_baked_particles)
    assert bpy.data.objects['StoneJetty_Effector'].modifiers['EFFECTOR'].effector_settings.use_effector==(c=="A")
    finish()
    fit()
    apply_deck_masonry_offset(cfg['deck_profile'])
    CAMS.update(CAMERA)
    filter_sky()
    s.world.node_tree.nodes["Tide sky"].inputs[1].default_value=-.101
    if c=="A" and not partial:wetness(src/"contact.npz")
    style(s,dom,meta,"frame","side",0.,.016)
    dolly(s)
    if atlas:
        foam.attach(dom,atlas,project is not None)
        foam.material(dom)
    for system in dom.particle_systems:
        ps=system.settings
        if ps.type not in ("FOAM","SPRAY"):continue
        ps.size_random=.84 if ps.type=='FOAM' else .79
        m=ps.instance_object.data.materials[-1]
        bs=m.node_tree.nodes['Principled BSDF']
        bs.inputs['Emission Strength'].default_value=.6
        bs.inputs['Transmission Weight'].default_value=.12
        bs.inputs['Roughness'].default_value=.35
    s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=1920,1080,100
    s.render.image_settings.file_format="PNG"
    s.render.image_settings.color_depth="16"
    s.render.image_settings.color_mode="RGB"
    s.render.image_settings.compression=28
    s.render.use_persistent_data=True
    s.cycles.device="GPU"
    s.cycles.samples=96
    s.cycles.use_adaptive_sampling=True
    s.cycles.adaptive_threshold=.135
    s.cycles.adaptive_min_samples=4
    s.cycles.use_denoising=True
    s.cycles.denoiser='OPENIMAGEDENOISE'
    s.cycles.denoising_use_gpu=False
    s.cycles.denoising_prefilter='FAST'
    s.cycles.transparent_max_bounces=16
    s.cycles.sample_clamp_indirect=5.
    s.cycles.use_animated_seed=False
    s.view_settings.exposure=.24
    s.render.fps_base=1.
    s.render.filepath="//../rerender/"+c+"/jetty_"
    s.render.use_overwrite=False
    s.frame_set(146)
    s.timeline_markers.clear()
    for f,key in [(1,"Still water"),(64,"Approach"),(144,"Run-up"),(162,"Head"),(222,"Return flow"),(296,"Lee"),(384,"Residual swell")]:
        s.timeline_markers.new(key,frame=f)
    s.name="North Channel | "+c
    if project:
        cache=project.parent.parent/"03_cache"/c
        assert (cache/'data/fluid_data_0384.vdb').is_file()
        d.cache_directory="//../03_cache/"+c
        bpy.ops.object.select_all(action="DESELECT")
        s.camera.select_set(True)
        bpy.context.view_layer.objects.active=s.camera
        bpy.data.orphans_purge(do_recursive=True)
        bpy.context.preferences.filepaths.file_preview_type="NONE"
        print("Remap",d.cache_directory,d.has_cache_baked_data,d.has_cache_baked_mesh,d.has_cache_baked_particles,flush=True)
        assert not project.exists()
        assert "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(project),relative_remap=False,compress=True)
        assert Path(bpy.path.abspath(d.cache_directory)).resolve()==cache.resolve()
    return s

def take(s,c,out,frames,atlas=None):
    gpu=device(s,"OPTIX")
    out.mkdir(exist_ok=True,parents=True)
    dom=bpy.data.objects['Sea_FLIP']
    print(gpu,dict(samples=s.cycles.samples,resolution=s.render.resolution_x,depth=s.render.image_settings.color_depth),flush=True)
    for f in frames:
        file=out/f"jetty_{f:04d}.png"
        if file.exists():raise FileExistsError(file)
        t=time.perf_counter()
        s.frame_set(f)
        if atlas: foam.check(dom,atlas,f)
        ev=dom.evaluated_get(bpy.context.evaluated_depsgraph_get())
        nv=len(ev.data.vertices)
        npart={ps.settings.type:len(ps.particles) for ps in ev.particle_systems}
        assert nv>50000 and npart['FLIP']>10000
        s.render.filepath=str(file.with_suffix(".part.png"))
        assert "FINISHED" in bpy.ops.render.render(write_still=True)
        tmp=Path(s.render.filepath)
        with tmp.open('rb') as fp:
            width,height=tuple(x*s.render.resolution_percentage//100 for x in (s.render.resolution_x,s.render.resolution_y))
            assert struct.unpack(">IIBB",fp.read(26)[16:26])==(width,height,16,2)
        tmp.rename(file)
        print('FRAME',json.dumps(dict(side=c,f=f,width=width,height=height,sec=round(time.perf_counter()-t,3),size=file.stat().st_size,vertices=nv,particles=npart)),flush=True)

if __name__=='__main__':
    assert __debug__ and bpy.app.background and bpy.app.version[:2] == (4, 2)
    folder,mode,c,*args=sys.argv[sys.argv.index("--")+1:]
    rd=Path(folder)
    if mode=="make":
        pack=Path(args[0]).resolve()
        create(rd,c,pack/"01_project"/(c+"_North_Channel.blend"),pack/"02_assets"/("Density_"+c))
    elif mode=="coverage":
        bpy.ops.wm.open_mainfile(filepath=str(rd/c/"jetty.blend"),load_ui=False,use_scripts=False)
        foam.generate(bpy.context.scene,Path(args[0]).resolve(),range(1,385))
    else:
        src=rd if mode in ("test","partial") else Path(args.pop(0)).resolve()
        name=args.pop(0)
        atlas=rd/(name+"_density")
        bpy.ops.wm.open_mainfile(filepath=str(src/c/"jetty.blend"),load_ui=False,use_scripts=False)
        frames=list(map(int,args))
        foam.generate(bpy.context.scene,atlas,sorted(set([1]+frames)))
        s=create(src,c,atlas=atlas,partial=mode=="partial")
        take(s,c,rd/name,frames,atlas)

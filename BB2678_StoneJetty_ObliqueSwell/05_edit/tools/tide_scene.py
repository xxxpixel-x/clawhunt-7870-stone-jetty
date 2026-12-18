"""Fixed orthographic cameras and dry masonry fit, applied in memory to W only."""
import math
from mathutils import Vector
import bpy
from build_scene import THETA

# yaw from the head toward the incident side, depression, width, aim
AIM=(1.3,-.65,1.4)
CAMS={"axis":(16,35,12.6,AIM),"mid":(30,35,12.6,AIM),"oblique":(43,35,12.6,AIM),
      "steep":(30,41,12.6,AIM),"tight":(30,35,11.6,AIM)}
SUN={"turn":(1.,.42,-1.15),"side":(.32,1.,-.90)}


def apply_camera(scene,meta,name):
    if name not in CAMS:
        from gap_views import camera
        return camera(scene,meta,name)
    yaw,down,w,target=CAMS[name]
    a=THETA+math.radians(yaw)
    vec=Vector((-math.sin(a),math.cos(a),math.tan(math.radians(down))))
    ob=scene.camera
    ob.location=Vector(target)+vec*18
    ob.rotation_euler=(-vec).to_track_quat("-Z","Y").to_euler()
    ob.data.ortho_scale=w


def fit():
    col=bpy.data.collections["01 | Headworks"]
    # Hidden B is excluded from dependency-graph transform evaluation. Evaluate
    # its static transforms without enabling rendering or the collision modifier.
    hidden=col.hide_viewport
    assert hidden==col.hide_render
    if hidden:
        col.hide_viewport=False
        bpy.context.view_layer.update()
    try:
        return fit_upper()
    finally:
        col.hide_viewport=hidden
        bpy.context.view_layer.update()
        assert col.hide_render==hidden


def fit_upper():
    # Same cross-section in every frame. Map exposed upper flanks to within
    # the 1.24 m proxy. Retain inner edge of coping, paving, wear and all joints.
    n=Vector((math.cos(THETA),math.sin(THETA),0))
    objects=[]
    for ob in bpy.data.collections["01 | Headworks"].objects:
        if ob.name.split(".")[0] not in {"Ashlar","Coping","Cutwater corner","Nose","Cap corner","Cap end"}:
            continue
        if ob.location.z<.87:
            continue
        objects.append(ob)
    assert objects
    def width():
        return max(abs(n.dot(ob.matrix_world@v.co)) for ob in objects for v in ob.data.vertices)
    before=width()
    assert 1.24<before<1.6,before
    # Continuous, monotone, preserve nominal .84 m inner seam and match crest half-width.
    factor=(1.205-.84)/(before-.84)
    moved=0
    for ob in objects:
        inv=ob.matrix_world.inverted().to_3x3()
        for v in ob.data.vertices:
            x=n.dot(ob.matrix_world@v.co)
            if abs(x)>.84:
                v.co-=inv@n*math.copysign((abs(x)-.84)*(1-factor),x)
                moved+=1
        ob.data.update()
    bpy.context.view_layer.update()
    assert abs(width()-1.205)<1e-4
    return dict(before=before,after=width(),factor=factor,objects=len(objects),vertices=moved)


def style(s,dom,meta,cam,light,foam,spray):
    apply_camera(s,meta,cam)
    bpy.data.objects["Sun"].rotation_euler=Vector(SUN[light]).to_track_quat("-Z","Y").to_euler()
    for ps in dom.particle_systems:
        p=ps.settings
        if p.type in ("FOAM","SPRAY"):
            size=foam if p.type=="FOAM" else spray
            p.render_type="OBJECT" if size else "NONE"
            p.particle_size=size or .014
    bpy.context.view_layer.update()

"""Original procedural set and materials. No edits to the baked physics or camera."""
import math
from pathlib import Path
import random
import shutil
import sys

import bpy
import bmesh
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_scene import THETA, DECK, vec

R = random.Random(2678)
U = R.uniform


def rgba(rgb):
    return (*rgb, 1.)


class Shader:
    def __init__(self, name, base, rough):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.tree = self.mat.node_tree
        self.bs = self.tree.nodes["Principled BSDF"]
        self.bs.location = (250, 280)
        self.tree.nodes["Material Output"].location = (620, 280)
        self.mat.diffuse_color = rgba(base)
        self.bs.inputs["Base Color"].default_value = rgba(base)
        self.bs.inputs["Roughness"].default_value = rough
        self.pos = self.node("NewGeometry", -1610, 400).outputs["Position"]

    def node(self, kind, x, y):
        nd = self.tree.nodes.new("ShaderNode" + kind)
        nd.location = (x,y)
        return nd

    def wire(self, source, dest):
        self.tree.links.new(source, dest)

    def noise(self, scale, detail, x, y, drift=False):
        nd = self.node("TexNoise", x, y)
        self.wire(self.pos, nd.inputs["Vector"])
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = .61
        if drift:
            nd.noise_dimensions = "4D"
            for frame, w in ((1,0.), (384,5.6)):
                nd.inputs["W"].default_value = w
                nd.inputs["W"].keyframe_insert(data_path="default_value", frame=frame)
        return nd.outputs["Fac"]

    def ramp(self, src, stops, x, y):
        nd = self.node("ValToRGB", x, y)
        self.wire(src, nd.inputs[0])
        ramp = nd.color_ramp
        ramp.elements.remove(ramp.elements[1])
        for i,(t,c) in enumerate(stops):
            e = ramp.elements.new(t) if i else ramp.elements[0]
            e.position, e.color = t, rgba(c)
        return nd.outputs[0]

    def mix(self, fac, a, b, x, y, op="MIX"):
        nd = self.node("MixRGB", x, y)
        nd.blend_type = op
        for i,val in enumerate((fac,a,b)):
            if isinstance(val, (float,tuple)):
                nd.inputs[i].default_value = val
            else:
                self.wire(val, nd.inputs[i])
        return nd.outputs[0]

    def bump(self, height, strength, distance, x, y, prev=None):
        nd = self.node("Bump", x,y)
        self.wire(height, nd.inputs["Height"])
        nd.inputs["Strength"].default_value = strength
        nd.inputs["Distance"].default_value = distance
        if prev:
            self.wire(prev, nd.inputs["Normal"])
        self.wire(nd.outputs[0], self.bs.inputs["Normal"])
        return nd.outputs[0]


def stone(name, color):
    p = Shader(name, color, .67)
    obj = p.node("ObjectInfo", -1580, 850)
    shade = p.ramp(obj.outputs["Random"], [(0,(.29,.29,.32)), (.65,(.87,.82,.77)),
                                            (1,(1.34,1.22,1.03))], -1260, 860)
    veins = p.noise(4., 7., -1340, 430)
    grain = p.noise(62., 3., -1320, -450)
    rock = p.ramp(veins, [(t,tuple(v*f for v in color)) for t,f in
                          ((.26,.28),(.47,.68),(.62,1.28),(.78,2.))], -1030, 550)
    dry = p.mix(1., rock, shade, -650, 670, "MULTIPLY")
    sep = p.node("SeparateXYZ", -1340, -120)
    p.wire(p.pos, sep.inputs[0])
    add = p.node("Math", -1090, 0)
    add.operation = "MULTIPLY_ADD"
    p.wire(veins, add.inputs[0])
    add.inputs[1].default_value = .54
    p.wire(sep.outputs["Z"], add.inputs[2])
    stain = p.ramp(add.outputs[0], [(.41,(.15,.22,.13)),(.61,(.31,.42,.11)),
                  (.79,(.22,.29,.15)),(.95,(.29,.34,.33)),(.99,(.87,.9,.92))], -840, 125)
    rough = p.ramp(add.outputs[0], [(.85,(.19,)*3),(.99,(.71,)*3)], -548, -88)
    wet = p.mix(1., dry, stain, -333, 420, "MULTIPLY")
    flecks = p.ramp(grain,[(.26,(.19,)*3),(.64,(1.4,)*3)], -970,-480)
    p.wire(p.mix(.66,wet,flecks,-80,500,"MULTIPLY"), p.bs.inputs["Base Color"])
    p.wire(rough, p.bs.inputs["Roughness"])
    p.bump(grain, .47, .014, -70,-315, p.bump(veins,.42,.065,-390,-370))
    return p.mat


def ocean(scene, domain):
    p = Shader("North channel | sea glass", (.036,.225,.263), .114)
    p.bs.inputs["Transmission Weight"].default_value = .79
    p.bs.inputs["IOR"].default_value = 1.333
    t = p.noise(1.8, 4., -1270, 440, True)
    grain = p.noise(10., 3., -1260, -30, True)
    p.bump(grain,.31,.017,-175,-100,p.bump(t,.58,.104,-580,300))
    deep = p.noise(.42, 3., -1260, -530)
    p.wire(p.ramp(deep,[(.2,(.008,.063,.071)),(.75,(.055,.267,.175))], -690, -480),
           p.bs.inputs["Base Color"])
    domain.data.materials[0] = p.mat
    mist = Shader("Entrained air | spindrift", (.84,.95,.94), .28)
    mist.bs.inputs["Emission Color"].default_value = (.57,.79,.85,1)
    mist.bs.inputs["Emission Strength"].default_value = .45
    for ps in domain.particle_systems:
        sett = ps.settings
        if sett.type in ("FOAM","SPRAY"):
            obj = sett.instance_object
            obj.data.materials.append(mist.mat)
            for f in obj.data.polygons:
                f.use_smooth = True
            sett.particle_size = .022 if sett.type == "FOAM" else .014
            sett.size_random = .80
    # The basin floor sits just above the bottom of the closed liquid surface.
    bpy.ops.mesh.primitive_plane_add(size=40., location=(0,0,-2.21))
    bed = bpy.context.object
    bed.name = "Subtidal bed"
    bed.data.materials.append(stone("Submerged shale", (.027,.077,.053)))
    scene.world.use_nodes = True
    world = scene.world.node_tree
    bg = world.nodes["Background"]
    sky = world.nodes.new("ShaderNodeTexSky")
    sky.location = (-680,420)
    sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = .55
    sky.sun_rotation = 2.25
    sky.dust_density = 1.65
    haze = world.nodes.new("ShaderNodeTexNoise")
    haze.location = (-940,-185)
    haze.inputs["Scale"].default_value = 4.
    tex = world.nodes.new("ShaderNodeTexCoord")
    tex.location = (-1180,-185)
    world.links.new(tex.outputs["Normal"],haze.inputs["Vector"])
    hues = world.nodes.new("ShaderNodeValToRGB")
    hues.location = (-700,-120)
    hues.color_ramp.elements[0].position = .36
    hues.color_ramp.elements[0].color = (.27,.34,.39,1.)
    hues.color_ramp.elements[1].position = .65
    hues.color_ramp.elements[1].color = (2.4,2.25,1.95,1.)
    mult = world.nodes.new("ShaderNodeMixRGB")
    mult.location = (-290,220)
    mult.blend_type = "MULTIPLY"
    mult.inputs[0].default_value = 1.
    world.links.new(haze.outputs[0],hues.inputs[0])
    world.links.new(hues.outputs[0],mult.inputs[2])
    world.links.new(sky.outputs[0],mult.inputs[1])
    world.links.new(mult.outputs[0],bg.inputs["Color"])
    bg.inputs["Strength"].default_value = .23
    sun = bpy.data.objects["Sun"]
    sun.data.color = (1.,.85,.65)
    sun.data.energy, sun.data.angle = 3.8, .135
    sun.rotation_euler = Vector((.84,-.92,-1.22)).to_track_quat("-Z","Y").to_euler()
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.cycles.max_bounces = 6
    scene.cycles.transmission_bounces = 4
    scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
    scene.cycles.samples = 20


def build_pier(scene, active):
    col = bpy.data.collections.new("01 | Headworks")
    scene.collection.children.link(col)
    col.hide_render = col.hide_viewport = not active
    wall = stone("Basalt | tidal courses", (.35,.33,.29))
    coping = stone("Granite | coping", (.44,.377,.28))
    slate = stone("Greywacke | paving", (.27,.24,.199))
    armour = stone("Dolerite | armour", (.21,.205,.194))
    iron = Shader("Blackened mooring iron", (.042,.038,.033), .38)
    iron.bs.inputs["Metallic"].default_value = .73
    iron.bump(iron.noise(45,3,-860,0), .42,.006,-180,0)
    ochre = Shader("Ochre | worn enamel", (.75,.28,.042), .53)

    def block(name, center, size, material, bevel=.03, jitter=.012, angle=0., cyl=False):
        data = bpy.data.meshes.new(name)
        bm = bmesh.new()
        if cyl:
            bmesh.ops.create_cone(bm, segments=28, radius1=.5, radius2=.5, depth=1., cap_ends=True)
        else:
            bmesh.ops.create_cube(bm, size=1.)
        for v in bm.verts:
            v.co = [q*s + U(-jitter,jitter) for q,s in zip(v.co,size)]
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES",
                        clamp_overlap=True)
        if not cyl:
            for v in bm.verts:
                v.co += Vector([U(-1,1)*jitter*.22 for _ in range(3)])
        bm.normal_update()
        bm.to_mesh(data)
        bm.free()
        ob = bpy.data.objects.new(name,data)
        col.objects.link(ob)
        ob.location = vec(*center)
        ob.rotation_euler.z = THETA+angle
        ob.data.materials.append(material)
        return ob

    # A recessed dark core behind coursed stone prevents light leaks through joints.
    block("Grouted core", (0,-5.,.24), (2.19,10.4,2.76), armour)
    for level in range(6):
        w = [1.64,1.61,1.52,1.40,1.34,1.27][level]
        z = -1.17 + .424*(level+.5)
        front = [.99,.98,.95,.81,.68,.55][level]
        for side in (-1,1):
            y = front - .55
            while y > -10:
                length = U(.75,1.45)
                block("Ashlar", (side*(w-.236), y-length/2,z), (.52,length-.018,.414),
                      wall, U(.023,.046),.023, U(-.02,.02))
                y -= length
            block("Cutwater corner", (side*(w-.43),front-.39,z), (.76,.51,.416),
                  wall, .043,.021, -side*.785)
        width = w-.53
        for side in (-1,1):
            block("Nose", (side*width/2,front-.26,z),(width-.009,.59,.412),wall,.035,.018)
    for side in (-1,1):
        y = .11
        while y > -10:
            length = U(.8,1.47)
            block("Coping", (side*1.059,y-length/2,DECK-.23+U(-.013,.013)),
                  (.448,length-.012,.474),coping,.035,.012,U(-.011,.011))
            y -= length
        block("Cap corner", (side*.903,.239,DECK-.23),(.75,.45,.461),coping,.035,.012,-side*.785)
    block("Cap end", (0,.36,DECK-.23),(1.37,.45,.462),coping,.035)
    for lane in range(4):
        y = .14
        while y > -10.:
            length = U(.41,1.06)
            block("Flagstone", ((lane-1.5)*.415, y-length/2, DECK-.158+U(-.009,.009)),
                  (.406,length-.012,.226),slate,.015,.006,U(-.009,.009))
            y -= length
    for side in (-1,1):
        for i in range(28):
            r = U(.2,.50)
            y = U(-7.5,.49)
            x = side * U(1.47,1.89)
            z = U(-.48,.12) - max(0,abs(x)-1.6)
            ob = block("Toe armour", (x,y,z), (r*1.37,r*1.56,r*1.37),armour,
                       .061,.087,U(-2.,2.))
            ob.rotation_euler.x,ob.rotation_euler.y = U(-.7,.7), U(-.63,.63)
    for i in range(15):
        x = U(-1.54,1.54)
        y = U(.95,1.37)-max(0,abs(x)-.86)*.71
        r = U(.32,.63)
        ob = block("Scour apron", (x,y,U(-.38,.08)), (r*1.21,r,r*1.08),
                   armour,.072,.102,U(-2,2))
        ob.rotation_euler.x,ob.rotation_euler.y = U(-.4,.4), U(-.7,.7)
    for x,y in [(-.585,-.545),(.585,-.545),(-.585,-3.86),(.585,-3.86),(-.585,-7.2),(.585,-7.2)]:
        base = DECK-.044
        block("Mounting plate",(x,y,base+.021),(.414,.395,.06),iron.mat,.012,0.)
        for dx in (-.147,.147):
            for dy in (-.14,.14):
                block("Anchor bolt",(x+dx,y+dy,base+.065),(.044,.044,.04),iron.mat,.005,0.,cyl=True)
        for z,diam,h,mat in [(.186,.192,.29,iron.mat),(.265,.194,.057,ochre.mat),
                             (.34,.289,.083,iron.mat)]:
            block("Bollard",(x,y,base+z),(diam,diam,h),mat,.012,0.,cyl=True)


def finish():
    scene = bpy.context.scene
    domain = bpy.data.objects["Sea_FLIP"]
    active = bpy.data.objects["StoneJetty_Effector"].modifiers["EFFECTOR"].effector_settings.use_effector
    bpy.data.objects.remove(bpy.data.objects["Pier proxy"], do_unlink=True)
    build_pier(scene, active)
    ocean(scene, domain)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = domain
    domain.select_set(True)
    bpy.data.orphans_purge(do_recursive=True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.overlay.show_overlays = False
                area.spaces.active.region_3d.view_perspective = "CAMERA"
                area.spaces.active.shading.color_type = "MATERIAL"
    scene.frame_set(1)


if __name__ == "__main__":
    path = Path(bpy.data.filepath)
    if path.name != "jetty.blend" or (path.with_name("clay.blend")).exists():
        raise RuntimeError("Requires a fresh unstyled jetty.blend from the builder")
    finish()
    if "--persist" in sys.argv:
        shutil.copyfile(path, path.with_name("clay.blend"))
        bpy.context.preferences.filepaths.save_version = 0
        bpy.context.preferences.filepaths.file_preview_type = "NONE"
        assert "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(path))

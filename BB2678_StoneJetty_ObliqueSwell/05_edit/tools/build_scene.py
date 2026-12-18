"""Build one side of the local wave-tank experiment. Run with Blender -b -P."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
THETA = math.radians(35)
DX, DY, DZ = 24., 22., 8.
BOTTOM = -2.666667
HALF, HEAD, DECK = 1.24, 0.55, 1.84
CAM_ANGLE = math.radians(19.)
CACHE = "blendcache_jetty"


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=("A", "B"), required=True)
    parser.add_argument("--out", type=Path, required=True, help="New directory under scratch")
    parser.add_argument("--mode", choices=("smoke", "scene"), default="smoke")
    parser.add_argument("--resolution", type=int, default=96)
    parser.add_argument("--pulse-frames", type=int, default=30,
                        help="Duration of the initial inflow starting at F14 (short smoke tests only)")
    parser.add_argument("--extend-outlet", action="store_true",
                        help="Smoke only: move the closed downstream wall from X=12 to 16, keeping 0.25 m cells")
    parser.add_argument("--end", type=int, default=384)
    parser.add_argument("--bake", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if not (bpy.app.version[:2] == (4, 2) and bpy.app.build_options.fluid and bpy.app.build_options.openvdb):
        parser.error("Needs local Blender 4.2 with Mantaflow and OpenVDB")
    if args.mode == "smoke":
        if not (12 <= args.end <= 384 and 48 <= args.resolution <= 112):
            parser.error("Smoke test range is 12..384 frames / 48..112 cells")
    elif args.bake or args.end != 384:
        parser.error("Scene-only mode requires --end 384 and cannot bake")
    if args.extend_outlet and (args.mode != "smoke" or args.resolution != 112):
        parser.error("Downstream wall test needs smoke mode and --resolution 112")
    if args.pulse_frames != 30 and not (args.mode=="smoke" and args.end==312
                                       and 10 <= args.pulse_frames <= 54):
        parser.error("Pulse variations need a 312-frame smoke test and 10..54 active frames")
    args.out = args.out.resolve()
    if not (ROOT / "scratch").resolve() in args.out.parents:
        parser.error("Use a new child of scratch")
    args.out.mkdir(parents=True, exist_ok=False)
    return args


def vec(x, y, z, a=THETA):
    return Vector((x*math.cos(a) - y*math.sin(a), x*math.sin(a) + y*math.cos(a), z))


def box(name, center, spans, angle=0.):
    bpy.ops.mesh.primitive_cube_add(size=1., location=center)
    ob = bpy.context.object
    ob.name = name
    ob.data.name = name
    for v in ob.data.vertices:
        v.co = tuple(v.co[i] * spans[i] for i in range(3))
    ob.rotation_euler.z = angle
    return ob


def fluid(ob, kind):
    ob.display_type = "WIRE"
    ob.hide_render = True
    mod = ob.modifiers.new(kind, "FLUID")
    mod.fluid_type = kind
    return getattr(mod, kind.lower() + "_settings")


def tank(extra=0., pulse_frames=30):
    # Long axis aligned with propagation. The pier, not the domain, is rotated.
    pool = box("Still water", (extra/2, 0, -1.5), (24.4 + extra, 22.4, 3))
    f = fluid(pool, "FLOW")
    f.flow_type = "LIQUID"
    f.flow_behavior = "GEOMETRY"
    f.surface_distance = 0.
    plate = box("ObliqueWaveMaker", (-10.6, 0, -0.65), (1.1, 22.5, 5.3))
    e = fluid(plate, "EFFECTOR")
    e.subframes = 2
    for frame, x in [(1, -10.6), (8, -10.6), (68, -8.35), (171, -10.6),
                     (234, -9.35), (342, -10.6), (384, -10.6)]:
        plate.location.x = x
        plate.keyframe_insert(data_path="location", index=0, frame=frame)
    src = box("Directional crest", (-8.75, 0, 0.56), (1.65, 22., 1.94))
    f = fluid(src, "FLOW")
    f.flow_type = "LIQUID"
    f.flow_behavior = "INFLOW"
    f.surface_distance = 0.
    f.use_initial_velocity = True
    f.velocity_coord = (6.2, 0., 0.32)
    for frame, enabled in [(1, False), (14, True), (14+pulse_frames, False)]:
        f.use_inflow = enabled
        f.keyframe_insert(data_path="use_inflow", frame=frame)


def obstacle(active):
    # Closed stepped collision envelope. The chamfered toe includes the armour stone.
    vs, faces = [], []
    for z, w, cap in [(-3.1, 1.59, 1.17), (-.04, 1.59, 1.17),
                      (.33, 1.36, .87), (.82, 1.36, .87),
                      (.87, HALF, HEAD), (DECK, HALF, HEAD)]:
        i = len(vs)
        vs.extend([(x, y, z) for x, y in [(-w,-16), (w,-16), (w,cap-.52),
                                         (w-.55, cap), (.55-w,cap), (-w,cap-.52)]])
        if i:
            for j in range(6):
                a, b = i+j, i+(j+1)%6
                faces.append((a-6, b-6, b, a))
    faces += [tuple(reversed(range(6))), tuple(range(i,i+6))]
    data = bpy.data.meshes.new("Stepped masonry proxy")
    data.from_pydata(vs, [], faces)
    data.update()
    pier = bpy.data.objects.new("StoneJetty_Effector", data)
    bpy.context.collection.objects.link(pier)
    pier.rotation_euler.z = THETA
    e = fluid(pier, "EFFECTOR")
    e.effector_type = "COLLISION"
    e.surface_distance = 0.
    e.use_effector = active
    return pier


def domain(args, extra=0.):
    ob = box("Sea_FLIP", (extra/2, 0, BOTTOM + DZ/2), (DX + extra, DY, DZ))
    mod = ob.modifiers.new("FLIP", "FLUID")
    mod.fluid_type = "DOMAIN"
    d = mod.domain_settings
    d.domain_type = "LIQUID"
    d.resolution_max = args.resolution
    d.simulation_method = "FLIP"
    d.flip_ratio = 0.966
    d.time_scale = 0.29
    d.timesteps_max = 6
    d.cfl_condition = 1.6
    d.delete_in_obstacle = True
    d.use_collision_border_top = False
    d.use_mesh = True
    d.mesh_scale = 2
    d.mesh_particle_radius = 1.76
    d.use_speed_vectors = True
    d.use_spray_particles = d.use_bubble_particles = d.use_foam_particles = True
    d.sndparticle_potential_min_wavecrest = 0.55
    d.sndparticle_potential_max_wavecrest = 4.
    d.sndparticle_potential_min_trappedair = 2.
    d.sndparticle_potential_max_trappedair = 12.
    d.sndparticle_potential_min_energy = .65
    d.sndparticle_potential_max_energy = 4.
    # Keep crest emission high enough for the short solver step at 0.29 time scale.
    d.sndparticle_sampling_wavecrest = 44
    d.sndparticle_sampling_trappedair = 7
    d.sndparticle_life_min = 3.
    d.sndparticle_life_max = 9.
    d.cache_type = "ALL"
    d.cache_resumable = True
    d.cache_data_format = "OPENVDB"
    d.cache_frame_start = 1
    d.cache_frame_end = args.end
    d.cache_directory = "//" + CACHE
    for face in ob.data.polygons:
        face.use_smooth = True
    return ob, d


def framing(scene):
    target = Vector((.84, .57, .45))
    bpy.ops.object.camera_add(location=target + vec(0, -17, 21, CAM_ANGLE))
    cam = bpy.context.object
    cam.name = "Lockoff | approach - impact - lee"
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 13.4
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 6
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 800, 450
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "16"
    scene.render.filepath = "//frames/shot_"
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.color = (.46, .49, .53)
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.data.energy = 3.4
    sun.data.angle = 0.12
    sun.rotation_euler = Vector((1., .24, -1.)).to_track_quat("-Z", "Y").to_euler()
    for f, name in [(1, "Approach"), (97, "04s"), (193, "08s"), (289, "12s")]:
        if f <= scene.frame_end:
            scene.timeline_markers.new(name, frame=f)


def main():
    args = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, args.end, 24
    framing(scene)
    extra = 4. if args.extend_outlet else 0.
    tank(extra, args.pulse_frames)
    pier = obstacle(args.case == "A")
    gray = bpy.data.objects.new("Pier proxy", pier.data)
    bpy.context.collection.objects.link(gray)
    gray.rotation_euler.z = THETA
    gray.hide_render = args.case == "B"
    gray.hide_set(gray.hide_render)
    ob, d = domain(args, extra)
    clay = bpy.data.materials.new("Surface | clay")
    clay.use_nodes = True
    bsdf = clay.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (.065, .21, .29, 1.)
    bsdf.inputs["Roughness"].default_value = .24
    ob.data.materials.append(clay)
    for ps in ob.particle_systems:
        s = ps.settings
        if s.type in {"FOAM", "SPRAY"}:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1., location=(0, 0, -30))
            grain = bpy.context.object
            grain.name = "Instance | " + s.type
            s.render_type = "OBJECT"
            s.instance_object = grain
            s.particle_size = .031 if s.type == "FOAM" else .017
            s.size_random = .55
        else:
            s.render_type = "NONE"
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    scene.frame_set(1)
    path = str(args.out / "jetty.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, relative_remap=False)
    meta = dict(blender=bpy.app.version_string, build=bpy.app.build_hash.decode(), case=args.case,
                mode=args.mode, resolution=d.resolution_max, end=args.end, fps=scene.render.fps,
                enabled=pier.modifiers["EFFECTOR"].effector_settings.use_effector,
                camera=list(map(list, scene.camera.matrix_world)), ortho=scene.camera.data.ortho_scale,
                domain=list(ob.dimensions), origin=[-DX/2, -DY/2, BOTTOM], scale=d.time_scale,
                cache=CACHE, code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                pulse_frames=args.pulse_frames)
    def record():
        (args.out/"run.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
        print(json.dumps(meta), flush=True)
    record()
    if args.bake:
        assert Path(bpy.path.abspath(d.cache_directory)).resolve() == args.out / CACHE
        start = time.perf_counter()
        result = bpy.ops.fluid.bake_all()
        meta.update(bake_s=time.perf_counter()-start, data=d.has_cache_baked_data,
                    mesh=d.has_cache_baked_mesh, particles=d.has_cache_baked_particles,
                    last=d.cache_frame_pause_data)
        record()
        assert "FINISHED" in result and all(meta[k] for k in ("data", "mesh", "particles"))
        bpy.ops.wm.save_as_mainfile(filepath=path)


if __name__ == "__main__":
    main()

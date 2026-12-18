"""Open both styled .blends and compare the saved inputs, including the actions."""
import hashlib
import json
from pathlib import Path
import sys

import bpy


def serialize(item):
    result = {}
    for p in item.bl_rna.properties:
        if p.is_readonly or p.type in ("POINTER","COLLECTION") or p.identifier in {
                "cache_frame_pause_data","cache_frame_pause_mesh","cache_frame_pause_particles",
                "cache_frame_pause_noise","cache_frame_pause_guide","cache_particle_format"}:
            continue
        value = getattr(item,p.identifier)
        result[p.identifier] = list(value) if getattr(p,"is_array",False) else value
    return result


def scene_inputs(path, case):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    s = bpy.context.scene
    assert s.camera and s.camera.data.type == "PERSP" and s.camera.animation_data
    assert s.render.resolution_percentage == 100 and s.render.fps_base == 1
    assert (s.frame_start,s.frame_end,s.render.fps) == (1,384,24)
    assert s.render.image_settings.color_depth == "16" and s.render.image_settings.file_format == "PNG"
    assert not bpy.data.libraries
    deps = bpy.utils.blend_paths()
    for p in deps:
        assert p.startswith("//") and Path(bpy.path.abspath(p)).exists(), p
    bpy.ops.file.report_missing_files()
    assert bpy.data.collections["01 | Headworks"].hide_render == (case=="B")
    results = dict(solver={},actions={},camera=[list(s.camera.location),list(s.camera.rotation_euler),
                   s.camera.data.ortho_scale],gravity=list(s.gravity),
                   image=[s.render.resolution_x,s.render.resolution_y,s.cycles.samples,s.view_settings.look],
                   materials=sorted(m.name for m in bpy.data.materials))
    for ob in s.objects:
        for mod in ob.modifiers:
            if mod.type != "FLUID":
                continue
            settings = getattr(mod,mod.fluid_type.lower()+"_settings")
            conf = serialize(settings)
            if ob.name == "StoneJetty_Effector":
                assert conf.pop("use_effector") == (case=="A")
            if mod.fluid_type == "DOMAIN":
                assert settings.has_cache_baked_data and settings.has_cache_baked_mesh
                assert settings.has_cache_baked_particles and settings.cache_directory=="//blendcache_jetty"
                results["particles"] = [(p.settings.type,p.settings.render_type,p.settings.particle_size,
                                         p.settings.size_random) for p in ob.particle_systems]
            results["solver"][ob.name] = dict(config=conf,matrix=list(map(list,ob.matrix_world)),
                 faces=[list(p.vertices) for p in ob.data.polygons],verts=[list(v.co) for v in ob.data.vertices],
                 show=[mod.show_viewport, mod.show_render])
            if ob.animation_data and ob.animation_data.action:
                act = ob.animation_data.action
                
                results["actions"][ob.name] = [
                    [curve.data_path,curve.array_index,
                     [[list(k.co),list(k.handle_left),list(k.handle_right),k.interpolation] for k in curve.keyframe_points]]
                    for curve in act.fcurves]
    assert set(results["actions"]) == {"ObliqueWaveMaker","Directional crest"}
    assert len(results["solver"]) == 5
    for f in (1,192,384):
        s.frame_set(f)
        ev = bpy.data.objects["Sea_FLIP"].evaluated_get(bpy.context.evaluated_depsgraph_get())
        assert len(ev.data.vertices) > 1000
        counts = {ps.settings.type:len(ps.particles) for ps in ev.particle_systems}
        if f>1:
            assert min(counts.values()) > 0
        print(case,f,len(ev.data.vertices),counts,flush=True)
    return results


if __name__ == "__main__":
    root = Path(sys.argv[-1]).resolve()
    a,b = [scene_inputs(root/c/"jetty.blend",c) for c in "AB"]
    for k in a:
        if a[k] != b[k]:
            raise AssertionError(f"A/B difference: {k}")
    raw = json.dumps(a,sort_keys=True,indent=2)
    (root/"inputs.json").write_text(raw,encoding="utf8")
    print("Matched physics inputs",hashlib.sha256(raw.encode()).hexdigest(),flush=True)

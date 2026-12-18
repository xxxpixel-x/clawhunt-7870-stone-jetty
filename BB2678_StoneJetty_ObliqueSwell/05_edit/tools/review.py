"""Open a baked .blend, inspect evaluated mesh/particle systems and render a small selection."""
import argparse
import json
from pathlib import Path
import sys
import time

import bpy
import numpy as np


def device(scene, target):
    if target == "CPU":
        scene.cycles.device = "CPU"
        return "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = target
    prefs.refresh_devices()
    for dev in prefs.devices:
        dev.use = dev.type == target
    names = [d.name for d in prefs.devices if d.use]
    if not names:
        raise RuntimeError(f"No {target} devices")
    scene.cycles.device = "GPU"
    return target + " | " + ", ".join(names)


def read_particles(ps):
    arr = np.empty((len(ps.particles), 6), dtype="f")
    buf = np.empty((len(arr), 3), dtype="f")
    for name, idx in (("location", 0), ("velocity", 3)):
        ps.particles.foreach_get(name, buf.ravel())
        arr[:, idx:idx+3] = buf
    if not np.isfinite(arr).all():
        raise ValueError(ps.name)
    # Keep the shot and its margins, in world coordinates.
    return arr[(abs(arr[:,0]) < 8) & (abs(arr[:,1]) < 8) & (arr[:,2] > -.5)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", required=True, help="Comma-separated, 1-based")
    parser.add_argument("--device", choices=("CPU","OPTIX","CUDA"), default="CPU")
    parser.add_argument("--label", default="review")
    parser.add_argument("--inspect-only", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    folder = Path(bpy.data.filepath).parent
    meta = json.loads((folder/"run.json").read_text())
    s = bpy.context.scene
    ob = bpy.data.objects["Sea_FLIP"]
    d = ob.modifiers["FLIP"].domain_settings
    eff = bpy.data.objects["StoneJetty_Effector"].modifiers["EFFECTOR"].effector_settings
    assert d.cache_directory == "//"+meta["cache"] and Path(bpy.path.abspath(d.cache_directory)) == folder/meta["cache"]
    assert eff.use_effector == (meta["case"] == "A")
    assert s.frame_start == 1 and s.frame_end == d.cache_frame_end == meta["end"]
    assert s.render.fps == 24 and d.resolution_max == meta["resolution"]
    assert d.has_cache_baked_data and d.has_cache_baked_mesh and d.has_cache_baked_particles
    assert not bpy.data.libraries and not [x for x in bpy.utils.blend_paths() if x and not Path(bpy.path.abspath(x)).exists()]
    assert np.allclose(s.camera.matrix_world, meta["camera"])
    assert args.label.isidentifier()
    out = folder / args.label
    out.mkdir(exist_ok=True)
    frames = sorted(set(map(int, args.frames.split(","))))
    assert 1 <= min(frames) <= max(frames) <= s.frame_end and len(frames) <= 96
    gpu = device(s, args.device) if not args.inspect_only else "skip"
    for f in frames:
        s.frame_set(f)
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        nv = len(ev.data.vertices)
        assert nv > 1000, f"empty surface on {f}"
        pts = {p.settings.type: read_particles(p) for p in ev.particle_systems
               if p.settings.type in ("SPRAY","FOAM","BUBBLE")}
        assert len(pts) == 3
        stat = dict(frame=f, case=meta["case"], vertices=nv, device=gpu,
                    count={k:len(v) for k,v in pts.items()}, samples=s.cycles.samples)
        parts = out / f"drops_{f:04}.npz"
        if not parts.exists():
            np.savez_compressed(parts, **pts)
        if not args.inspect_only:
            path = out / f"shot_{f:04}.png"
            if not path.exists():
                s.render.filepath = str(path)
                start = time.perf_counter()
                assert "FINISHED" in bpy.ops.render.render(write_still=True)
                stat["render_s"] = time.perf_counter()-start
                assert path.is_file()
        log = out/f"check_{f:04}.json"
        if not log.exists() or "render_s" in stat:
            log.write_text(json.dumps(stat, indent=2), encoding="utf8")
        print("CHECK", json.dumps(stat), flush=True)


if __name__ == "__main__":
    main()

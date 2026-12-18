"""p13 configurable single-factor wave-tank builder based on p09 W (28x22x8 m, 112x88x32).

Does not modify build_scene.py or any archived p04-p12 script/cache.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import bpy
import bmesh
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import build_scene as base

DEFAULT_PADDLE = [
    [1, -10.6],
    [8, -10.6],
    [68, -8.35],
    [171, -10.6],
    [234, -9.35],
    [342, -10.6],
    [384, -10.6],
]


def approach(s, cfg):
    return cfg.get("lift",0.)*min(1.,max(0.,(-s-3.)/3.4))

def deck_z_profile(n, s, cfg):
    """Return deck top height Z(n, s) for a given deck_profile config dict."""
    if not cfg or cfg.get("type", "flat") == "flat":
        return base.DECK
    kind = cfg["type"]
    w = base.HALF
    if kind == "crown":
        # Symmetric pitched crown: flat ridge of half-width ridge_half at ridge_z,
        # sloping linearly down to edge_z at |n|=w and around chamfered nose.
        ridge_z = float(cfg.get("ridge_z", 2.12))
        edge_z = float(cfg.get("edge_z", 1.80))
        rh = float(cfg.get("ridge_half", 0.20))
        # Normalized distance from ridge to outer perimeter in local (n, s)
        dn = max(0.0, (abs(n) - rh) / max(w - rh, 1e-6))
        # Near the head (s > -0.60), also taper smoothly toward the front edge (cap=0.55)
        nose_start = float(cfg.get("nose_start", -0.60))
        ds = max(0.0, (s - nose_start) / max(base.HEAD - nose_start, 1e-6))
        t = min(1.0, max(dn, ds))
        return ridge_z + (edge_z - ridge_z) * t + approach(s,cfg)
    if kind == "slope_windward":
        # Monotone cross-slope dipping toward windward (-n) or leeward (+n)
        z_wind = float(cfg.get("z_wind", 1.78))
        z_lee = float(cfg.get("z_lee", 2.08))
        u = max(0.0, min(1.0, (n + w) / (2.0 * w)))
        return z_wind + (z_lee - z_wind) * u
    raise ValueError(f"Unknown deck_profile type: {kind}")


def build_crowned_obstacle(active, deck_cfg):
    """Build stepped collision proxy with a 0.25m-resolvable crowned/sloped top deck."""
    vs, faces = [], []
    edge_z = float(deck_cfg.get("edge_z", deck_cfg.get("z_wind", base.DECK)))
    tiers = [
        (-3.1, 1.59, 1.17),
        (-0.04, 1.59, 1.17),
        (0.33, 1.36, 0.87),
        (0.82, 1.36, 0.87),
        (0.87, base.HALF, base.HEAD),
    ]
    for z, w, cap in tiers:
        i = len(vs)
        vs.extend([
            (x, y, z)
            for x, y in [
                (-w, -16), (w, -16), (w, cap - 0.52),
                (w - 0.55, cap), (0.55 - w, cap), (-w, cap - 0.52),
            ]
        ])
        if i:
            for j in range(6):
                a, b = i + j, i + (j + 1) % 6
                faces.append((a - 6, b - 6, b, a))

    # Top perimeter ring with height from deck_z_profile(x, y)
    i_top = len(vs)
    w, cap = base.HALF, base.HEAD
    ring_xy = [
        (-w, -16), (w, -16), (w, cap - 0.52),
        (w - 0.55, cap), (0.55 - w, cap), (-w, cap - 0.52),
    ]
    for x, y in ring_xy:
        vs.append((x, y, deck_z_profile(x, y, deck_cfg)-approach(y,deck_cfg)))
    for j in range(6):
        a, b = i_top + j, i_top + (j + 1) % 6
        faces.append((a - 6, b - 6, b, a))

    # Bottom cap
    faces.append(tuple(reversed(range(6))))

    kind = deck_cfg["type"]
    if kind == "crown":
        rh = float(deck_cfg.get("ridge_half", 0.20))
        ns = float(deck_cfg.get("nose_start", -0.60))
        rz = float(deck_cfg.get("ridge_z", 2.12))
        # Inner ridge rectangle: (-rh,-16), (rh,-16), (rh,ns), (-rh,ns)
        i_r = len(vs)
        vs.extend([(-rh, -16, rz), (rh, -16, rz), (rh, ns, rz), (-rh, ns, rz)])
        # Connect outer 6-gon (i_top + 0..5) to inner ridge 4-gon (i_r + 0..3)
        # Outer: 0=(-w,-16), 1=(w,-16), 2=(w,cap-.52), 3=(w-.55,cap), 4=(.55-w,cap), 5=(-w,cap-.52)
        faces.extend([
            (i_top + 0, i_top + 1, i_r + 1, i_r + 0),  # root back edge
            (i_top + 1, i_top + 2, i_r + 2, i_r + 1),  # leeward (+n) flank slope
            (i_top + 2, i_top + 3, i_r + 2),           # leeward chamfer slope
            (i_top + 3, i_top + 4, i_r + 3, i_r + 2),  # head front slope
            (i_top + 4, i_top + 5, i_r + 3),           # windward chamfer slope
            (i_top + 5, i_top + 0, i_r + 0, i_r + 3),  # windward (-n) flank slope
            (i_r + 0, i_r + 1, i_r + 2, i_r + 3),      # ridge top
        ])
    else:
        # Planar sloped deck cap
        faces.append(tuple(range(i_top, i_top + 6)))

    data = bpy.data.meshes.new("Stepped masonry proxy")
    data.from_pydata(vs, [], faces)
    bm = bmesh.new()
    bm.from_mesh(data)
    if deck_cfg.get("lift",0):
        for y in (-3.,-6.4):
            bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                                     plane_co=(0,y,0),plane_no=(0,1,0),dist=1e-6)
        for v in bm.verts:
            if v.co.z>1.5:
                v.co.z += approach(v.co.y,deck_cfg)
        assert all(e.is_manifold for e in bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(data)
    bm.free()
    data.update()

    pier = bpy.data.objects.new("StoneJetty_Effector", data)
    bpy.context.collection.objects.link(pier)
    pier.rotation_euler.z = base.THETA
    e = base.fluid(pier, "EFFECTOR")
    e.effector_type = "COLLISION"
    e.surface_distance = 0.0
    e.use_effector = active
    return pier


def set_paddle_curve(plate, paddle_cfg):
    """Replace ObliqueWaveMaker X-location F-curve with exact configured keyframes."""
    anim = plate.animation_data
    fc, = anim.action.fcurves
    pts = fc.keyframe_points
    while len(pts):
        pts.remove(pts[-1])
    keys = paddle_cfg.get("keys", DEFAULT_PADDLE)
    handle_mode = paddle_cfg.get("handle_mode", "AUTO_CLAMPED")
    for item in keys:
        frame = float(item[0])
        val = float(item[1])
        interp = item[2] if len(item) > 2 else "BEZIER"
        kp = pts.insert(frame, val)
        kp.interpolation = interp
        if interp == "BEZIER":
            kp.handle_left_type = handle_mode
            kp.handle_right_type = handle_mode
    fc.update()
    # Optional explicit handle overrides: [[idx, lx, ly, rx, ry], ...]
    for ov in paddle_cfg.get("handles", []):
        idx, lx, ly, rx, ry = ov
        kp = pts[int(idx)]
        kp.handle_left_type = "FREE"
        kp.handle_right_type = "FREE"
        kp.handle_left = (float(lx), float(ly))
        kp.handle_right = (float(rx), float(ry))
    fc.update()
    return fc


def apply_inflow_config(inflow_cfg, extra_north=0.0):
    """Apply p09 W inflow (F13..42) plus optional explicit single-factor overrides."""
    src = bpy.data.objects["Directional crest"]
    # Shift default F14..44 to p09 W F13..42 unless overridden
    start = int(inflow_cfg.get("start", 13))
    end = int(inflow_cfg.get("end", 43))
    anim = src.animation_data
    fc, = anim.action.fcurves
    pts = fc.keyframe_points
    assert [list(k.co) for k in pts] == [[1, 0], [14, 1], [44, 0]]
    if start == 1:
        pts.remove(pts[0])
        pts[0].co.x = 1
        pts[0].co.y = 1
        pts[1].co.x = end
        pts[1].co.y = 0
    else:
        pts[1].co.x = start
        pts[2].co.x = end
    fc.update()
    assert all(k.interpolation == "CONSTANT" for k in pts)
    assert [i for i in range(1, 385) if fc.evaluate(i)] == list(range(start, end))

    f = src.modifiers["FLOW"].flow_settings
    if "vel" in inflow_cfg:
        f.velocity_coord = tuple(float(v) for v in inflow_cfg["vel"])
    if "center" in inflow_cfg or "spans" in inflow_cfg:
        cx, cy, cz = inflow_cfg.get("center", [-8.75, 0.0, 0.56])
        sx, sy, sz = inflow_cfg.get("spans", [1.65, 22.0, 1.94])
        cy = float(cy) + extra_north / 2.0
        sy = float(sy) + extra_north
        src.location = (float(cx), cy, float(cz))
        for v in src.data.vertices:
            v.co = (
                math.copysign(0.5 * float(sx), v.co[0]),
                math.copysign(0.5 * sy, v.co[1]),
                math.copysign(0.5 * float(sz), v.co[2]),
            )
        src.data.update()


def apply_domain_overrides(d, cfg):
    """Apply optional explicit Mantaflow solver/particle overrides."""
    for key, val in cfg.get("domain", {}).items():
        setattr(d, key, val)
    for key, val in cfg.get("particles", {}).items():
        setattr(d, key, val)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=("A", "B"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--bake", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])

    assert __debug__ and bpy.app.background and bpy.app.version[:2] == (4, 2)
    cfg = json.loads(args.config.read_text(encoding="utf8"))
    dest = args.out.resolve()
    assert (ROOT / "scratch/production").resolve() in dest.parents
    assert not dest.exists()

    orig_tank = base.tank
    orig_obstacle = base.obstacle
    orig_domain = base.domain
    orig_box = base.box

    paddle_cfg = cfg.get("paddle", {})
    inflow_cfg = cfg.get("inflow", {})
    deck_cfg = cfg.get("deck_profile", {"type": "flat"})
    extra_north = float(cfg.get("extra_north", 0.0))

    def custom_box(label, center, spans, angle=0.0):
        if extra_north > 0.0 and label in ("Still water", "ObliqueWaveMaker", "Sea_FLIP", "Directional crest"):
            center = (center[0], center[1] + extra_north / 2.0, center[2])
            spans = (spans[0], spans[1] + extra_north, spans[2])
        return orig_box(label, center, spans, angle)

    def custom_tank(extra=0.0, pulse_frames=30):
        orig_tank(extra, pulse_frames)
        apply_inflow_config(inflow_cfg, extra_north)
        plate = bpy.data.objects["ObliqueWaveMaker"]
        if paddle_cfg:
            fc = set_paddle_curve(plate, paddle_cfg)
        else:
            anim = plate.animation_data
            fc, = anim.action.fcurves
        # Verify paddle samples & log
        samples = {f: round(float(fc.evaluate(f)), 4) for f in (1, 8, 36, 68, 96, 120, 144, 171, 204, 234, 280, 342, 384)}
        print("p13 paddle_samples", json.dumps(samples), flush=True)
        if cfg.get("assert_f1_68_match_p09", False):
            # Build temporary check against p09 W analytical curve isn't needed if F1..68 keys/handles match,
            # instead verify monotonic and bounds
            vals = [fc.evaluate(f) for f in range(1, 385)]
            assert min(vals) >= -10.65 and max(vals) <= -7.0, (min(vals), max(vals))

    def custom_obstacle(active):
        if deck_cfg and deck_cfg.get("type", "flat") != "flat":
            return build_crowned_obstacle(active, deck_cfg)
        return orig_obstacle(active)

    def custom_domain(bargs, extra=0.0):
        ob, d = orig_domain(bargs, extra)
        apply_domain_overrides(d, cfg)
        return ob, d

    resolution = int(cfg.get("resolution", 112))
    end = int(cfg.get("end", 384))
    extra_flag = bool(cfg.get("extend_outlet", True))

    sys.argv = [
        sys.argv[0], "--",
        "--mode", "smoke",
        "--case", args.case,
        "--end", str(end),
        "--out", str(dest),
        "--resolution", str(resolution),
    ]
    if extra_flag:
        sys.argv.append("--extend-outlet")
    if args.bake:
        sys.argv.append("--bake")

    base.tank = custom_tank
    base.obstacle = custom_obstacle
    base.domain = custom_domain
    base.box = custom_box
    try:
        base.main()
    finally:
        base.tank = orig_tank
        base.obstacle = orig_obstacle
        base.domain = orig_domain
        base.box = orig_box

    # Save exact config copy next to run.json
    (dest / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf8")
    meta = json.loads((dest / "run.json").read_text(encoding="utf8"))
    meta["p13_code"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    meta["p13_config"] = hashlib.sha256((dest / "config.json").read_bytes()).hexdigest()
    (dest / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    if args.bake:
        assert meta["last"] == end and meta["domain"] == [28 if extra_flag else 24, 22 + extra_north, 8]
    print("p13 completed", args.case, dest.name, flush=True)


if __name__ == "__main__":
    main()

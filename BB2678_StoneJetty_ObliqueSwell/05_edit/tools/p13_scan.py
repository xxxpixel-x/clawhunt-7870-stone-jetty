"""p13 full-field diagnostics preserving all original p09/p11/p12 boxes & criteria.

Runs in Blender 4.2 background mode:
  blender.exe -b --factory-startup --disable-autoexec -t 4 --python-exit-code 11 -P work/tests/p13_scan.py -- <trial_dir> <A|B|AB>
"""
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "modeling")]

from audit_scene import serialize
from transport import Cache, local, mac, DECK, C, S, inside, flip_positions, calibration
from wake import gate, heights, faces, Paths, follow, write_csv
from wake_report import trace, separation
from lee_scan import edges
from lee_flow import neighbours
from review import read_particles
from p13_scene import deck_z_profile, approach
from finish_scene import finish
from tide_scene import fit
from tide_wet import sample as sample_wet, blocks as masonry_blocks


def audit_p13(c):
    """Audit solver inputs without hardcoding flat deck vertices (supports crowned deck)."""
    bpy.ops.wm.open_mainfile(filepath=str(c.folder / "jetty.blend"), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert bpy.app.build_hash.decode() == c.meta["build"] and bpy.app.version[:2] == (4, 2)
    assert scene.render.fps == 24 and scene.frame_end == c.meta["end"]
    scene.frame_set(1)
    ob = bpy.data.objects["Sea_FLIP"]
    settings = ob.modifiers["FLIP"].domain_settings
    assert np.allclose(np.min([tuple(ob.matrix_world @ v.co) for v in ob.data.vertices], axis=0), c.o)
    assert Path(bpy.path.abspath(settings.cache_directory)).resolve() == c.root
    assert settings.time_scale == c.meta["scale"] and settings.resolution_max == c.meta["resolution"]
    obj = bpy.data.objects["StoneJetty_Effector"]
    assert obj.modifiers["EFFECTOR"].effector_settings.use_effector == c.active
    assert bpy.data.objects["Pier proxy"].hide_render == (not c.active)

    inputs = {}
    for o in scene.objects:
        for mod in o.modifiers:
            if mod.type != "FLUID":
                continue
            config = serialize(getattr(mod, mod.fluid_type.lower() + "_settings"))
            if o == obj:
                config.pop("use_effector")
            inputs[o.name] = [
                list(map(list, o.matrix_world)),
                [list(v.co) for v in o.data.vertices],
                config,
            ]
            if o.animation_data and o.animation_data.action:
                a = o.animation_data
                inputs[o.name].append([
                    [
                        curve.data_path,
                        curve.array_index,
                        [
                            [list(k.co), list(k.handle_left), list(k.handle_right), k.interpolation]
                            for k in curve.keyframe_points
                        ],
                    ]
                    for curve in a.action.fcurves
                ])
    assert len(inputs) == 5
    cal = [calibration(scene, c, f) for f in (160, 216)]
    return inputs, cal


def deck_rows(c, flip, mesh, deck_cfg):
    """Measure water above deck in abs(n)<1.08, s in [-8,-4) and [-4,0)."""
    for lo, hi in [(-8, -4), (-4, 0)]:
        row = dict(frame=c.frame, s_min=lo)
        for name, a in (("flip", flip), ("mesh", mesh)):
            n, r = local(*a[:, :2].T)
            z_thresh = np.full(len(n),DECK)
            if deck_cfg and deck_cfg.get("type","flat")!="flat":
                for idx in np.flatnonzero((np.abs(n)<1.08)&(r>=lo)&(r<hi)&(a[:,2]>1.5)):
                    z_thresh[idx]=deck_z_profile(float(n[idx]),float(r[idx]),deck_cfg)
            m = (np.abs(n) < 1.08) & (r >= lo) & (r < hi) & (a[:, 2] > z_thresh)
            m_184 = (np.abs(n) < 1.08) & (r >= lo) & (r < hi) & (a[:, 2] > DECK)
            row[name] = int(m.sum())
            row[name + "_gt184"] = int(m_184.sum())
            row[name + "_max"] = float(a[m, 2].max(initial=0.0))
            if name == "flip":
                p = a[m].astype(float)
                if len(p):
                    phi, obs, flags = c.quality(p)
                    keep = (phi < 0) & (obs > 0) & ((flags & 1) != 0) & ((flags & 2) == 0)
                    v = mac(c.v, c.indices(p[keep])) * c.speed if keep.any() else np.empty((0, 3))
                    row.update(
                        supported=int(keep.sum()),
                        speed_xy=float(np.median(np.linalg.norm(v[:, :2], axis=1))) if len(v) else None,
                        n=float(n[m].mean()),
                        s=float(r[m].mean()),
                    )
                else:
                    row.update(supported=0, speed_xy=None, n=None, s=None)
        yield row


def b_slopes(c):
    """Exact tide_steep.py slope metric on B upstream strip |Y|<3, -7.75<=X<-0.25."""
    rows = []
    for f in [*range(64, 161, 2), *range(224, 385, 2)]:
        c.read(f)
        i, j = np.where((c.x >= -7.75) & (c.x < -0.25) & (np.abs(c.y) < 3))
        ka = c.body[i, j].sum(1)
        kb = c.body[i + 1, j].sum(1)
        valid = (ka > 0) & (kb > 0) & (ka < c.dims[2] - 1) & (kb < c.dims[2] - 1)
        if f >= 224:
            assert valid.all(), f"Dry/solid column on B F{f}"
        iv, jv = i[valid], j[valid]

        def top(ii, kk):
            p = c.phi[ii, jv, kk]
            u = (c.v[ii, jv, kk, 0] + c.v[ii + 1, jv, kk, 0]) * 0.5 * c.speed
            return c.z[kk] + c.dx * np.clip(-p / np.maximum(c.phi[ii, jv, kk + 1] - p, 1e-6), 0, 1), u

        a, u = top(iv, ka[valid])
        b, v = top(iv + 1, kb[valid])
        slope = (a - b) / c.dx
        peak = int(slope.argmax())
        rows.append(dict(
            frame=f, z95=float(np.percentile(a, 95)), zmax=float(a.max()), zmin=float(a.min()),
            abs95=float(np.percentile(np.abs(slope), 95)), steep=float(slope[peak]),
            x=float(c.x[iv[peak], jv[peak]] + 0.5 * c.dx), y=float(c.y[iv[peak], jv[peak]]),
            front_pairs=int((slope > 1).sum()), adverse=int(((u > 0) & (v < 0)).sum()), count=len(a),
        ))
    return rows


def b_spray_clearance(scene, dom):
    """Exact tide_drift.second() upstream spray clearance on B (|Y|<3, -8<=X<0)."""
    rows = []
    for f in [280, 296, 312, 320, 328, 336, 344, *range(352, 385, 2)]:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = dom.evaluated_get(dg)
        ps = next(p for p in ev.particle_systems if p.settings.type == "SPRAY")
        a = np.empty((len(ps.particles), 3), "f")
        ps.particles.foreach_get("location", a.ravel())
        x, y, h = a.T
        m = (np.abs(y) < 3) & (x >= -8) & (x < 0)
        tree = BVHTree.FromObject(dom, dg)
        mat = ev.matrix_world
        inv = mat.inverted()
        direction = inv.to_3x3() @ Vector((0, 0, -1))
        gaps = []
        for xx, yy, hh in a[m]:
            hit = tree.ray_cast(inv @ Vector((xx, yy, 6.0)), direction)[0]
            if hit is not None:
                gaps.append(hh - (mat @ hit).z)
        g = np.array(gaps)
        pts = a[m]
        rows.append(dict(
            frame=f, centres=len(pts), mesh_hits=len(g), positive=int((g > 0).sum()),
            high=int((g > 0.15).sum()), max_clearance=float(g.max()) if len(g) else None,
            zmax=float(pts[:, 2].max()) if len(pts) else None,
            median_x=float(np.median(pts[:, 0])) if len(pts) else None,
        ))
    return rows


def sample_tracks_and_deck(c, scan_dir, deck_cfg):
    """Sample secondary particles (spray F135-180, foam F280-312 & F352-384) and A deck."""
    scene = bpy.context.scene
    dom = bpy.data.objects["Sea_FLIP"]
    cam = np.array(scene.camera.matrix_world.inverted())
    half = scene.camera.data.ortho_scale / 2.0

    foam_dict = {}
    spray_rows = []
    deck_list = []

    # 1. Impact spray (F135..180)
    for f in range(135, 181):
        scene.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        ev = dom.evaluated_get(deps)
        ps = next(p for p in ev.particle_systems if p.settings.type == "SPRAY")
        a = read_particles(ps)
        x, y, z = a[:, :3].T
        n, r = local(x, y)
        u, v, _ = (cam[:3, :3] @ a[:, :3].T) + cam[:3, 3, None]
        m = (np.abs(u) < half) & (np.abs(v) < half * 9 / 16) & (n > -2.4) & (n < -0.55) & (r > -3.6) & (r < 0.6) & (z > DECK)
        tree = BVHTree.FromObject(dom, deps)
        inv = ev.matrix_world.inverted()
        gaps = []
        for xx, yy, zz in a[m, :3]:
            hit = tree.ray_cast(inv @ Vector((xx, yy, 6.0)), Vector((0, 0, -1)))[0]
            if hit is not None:
                gaps.append(float(zz - (ev.matrix_world @ hit).z))
        gaps = np.array(gaps)
        spray_rows.append(dict(
            frame=f, above=int(m.sum()), mesh_hits=len(gaps),
            clear05=int((gaps > 0.05).sum()), clear15=int((gaps > 0.15).sum()),
            clear30=int((gaps > 0.30).sum()), max_z=float(z[m].max(initial=0.0)),
        ))

    # 2. Foam tracks (F280..312 and F352..384)
    for f in [*range(280, 313), *range(352, 385)]:
        scene.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        ev = dom.evaluated_get(deps)
        ps = next(p for p in ev.particle_systems if p.settings.type == "FOAM")
        a = read_particles(ps)
        x, y, z = a[:, :3].T
        m = (x > 0.0) & (x < 5.0) & (y > -1.0) & (y < 3.0)
        foam_dict[str(f)] = a[m]

    write_csv(scan_dir / "spray.csv", spray_rows)
    with (scan_dir / "foam.npz").open("xb") as fp:
        np.savez(fp, **foam_dict)

    # 3. Mutual-nearest-neighbor foam continuous pairs F280..312 (exact tide_drift.track)
    a0 = foam_dict["280"][:, :3].astype(float)
    x0, y0, _ = a0.T
    ids = np.flatnonzero((x0 >= 1.8) & (x0 < 3.2) & (y0 >= 0.5) & (y0 < 1.5))
    n_start_foam = len(ids)
    path = a0[None, ids]
    cur = a0
    for f in range(281, 313):
        nxt_arr = foam_dict[str(f)][:, :3].astype(float)
        if len(ids) == 0 or len(nxt_arr) < 2:
            ids = np.array([], dtype=int)
            path = np.zeros((f - 279, 0, 3))
            break
        nxt, d, other = neighbours(cur[ids], nxt_arr)
        rev, rd, alt = neighbours(nxt_arr[nxt], cur)
        keep = (nxt >= 0) & (rev == ids) & (d < 0.018) & (other - d > 0.004) & (alt - rd > 0.004)
        ids = nxt[keep]
        path = np.concatenate((path[:, keep], nxt_arr[None, ids]))
        cur = nxt_arr
    np.savez_compressed(scan_dir / "foam_tracks_280.npz", positions=path, n_start=n_start_foam)

    # 4. Deck scan on A (F164..276 step 4 + F280..384 every frame)
    if c.active:
        for f in [*range(164, 280, 4), *range(280, 385)]:
            c.read(f)
            flip = flip_positions(scene, f)
            deps = bpy.context.evaluated_depsgraph_get()
            ev = dom.evaluated_get(deps)
            xyz = np.empty((len(ev.data.vertices), 3), "f")
            ev.data.vertices.foreach_get("co", xyz.ravel())
            mat = np.array(ev.matrix_world)
            deck_list.extend(deck_rows(c, flip, xyz @ mat[:3, :3].T + mat[:3, 3], deck_cfg))
        write_csv(scan_dir / "deck.csv", deck_list)
    else:
        write_csv(scan_dir / "slopeB.csv", b_slopes(c))
        write_csv(scan_dir / "sprayB.csv", b_spray_clearance(scene, dom))


def apply_deck_masonry_offset(deck_cfg):
    """Match visible masonry top height to deck_profile so stone matches collision 1:1."""
    if not deck_cfg or deck_cfg.get("type", "flat") == "flat":
        return
    top_names = {"Coping", "Cap corner", "Cap end", "Flagstone", "Mounting plate", "Anchor bolt", "Bollard"}
    for ob in bpy.data.collections["01 | Headworks"].objects:
        base_name = ob.name.split(".")[0]
        if base_name in {"Ashlar","Grouted core"}:
            for v in ob.data.vertices:
                wco=ob.matrix_world@v.co
                v.co.z += min(1.,max(0.,(wco.z-.87)/.49))*approach(local(wco.x,wco.y)[1],deck_cfg)
            ob.data.update()
        if base_name in top_names:
            # Shift each vertex by deck_z_profile(n, s) - DECK
            # For bollards/plates/bolts, shift object rigidly by its center (n, s)
            if base_name in {"Mounting plate", "Anchor bolt", "Bollard"}:
                n, s = local(ob.location.x, ob.location.y)
                dz = deck_z_profile(float(n), float(s), deck_cfg) - DECK
                ob.location.z += dz
            else:
                mw = ob.matrix_world
                inv3 = mw.inverted().to_3x3()
                is_coping = base_name in {"Coping", "Cap corner", "Cap end"}
                for v in ob.data.vertices:
                    wco = mw @ v.co
                    if is_coping and wco.z < 1.55:
                        v.co.z+=approach(local(wco.x,wco.y)[1],deck_cfg)
                        continue
                    n, s = local(wco.x, wco.y)
                    dz = deck_z_profile(float(n), float(s), deck_cfg) - DECK
                    v.co += inv3 @ Vector((0.0, 0.0, dz))
                ob.data.update()
    bpy.context.view_layer.update()


def scan_side(trial_dir, case, do_contact=True):
    t0 = time.monotonic()
    src = trial_dir / case
    cfg = json.loads((src / "config.json").read_text(encoding="utf8"))
    deck_cfg = cfg.get("deck_profile", {"type": "flat"})
    c = Cache(src)
    end = c.meta["end"]
    scan_dir = trial_dir / "scan" / case
    scan_dir.mkdir(parents=True, exist_ok=False)

    info, cal = audit_p13(c)
    (scan_dir / "inputs.json").write_text(json.dumps(info, indent=2), encoding="utf8")

    waves, series, paths = [], [], []
    dates = [280, 296, 312, 352, 368, 384]
    for f in range(end, 0, -1):
        c.read(f)
        waves.append(dict(frame=f, **heights(c), **gate(c), **edges(c)))
        if f >= 280:
            series.extend(faces(c))
        if f >= 72:
            for p in paths:
                p.step(c)
        if f in dates:
            paths.append(Paths(c))
        if f % 64 == 0:
            print(f"scan {case} F{f} ({time.monotonic()-t0:.1f}s)", flush=True)

    for p in paths:
        p.export(scan_dir)
    follow(c, paths[-1], scan_dir)
    write_csv(scan_dir / "sections.csv", waves[::-1])
    write_csv(scan_dir / "faces.csv", series[::-1])

    sample_tracks_and_deck(c, scan_dir, deck_cfg)

    # Recompute masonry contact wetness for A on this trial's own cache
    if case == "A" and do_contact:
        finish()
        fit()
        apply_deck_masonry_offset(deck_cfg)
        sample_wet(c, trial_dir / "contact.npz")

    audit_out = dict(
        cache=c.meta,
        calibration=cal,
        max_clock_error=max(c.clock_errors),
        solver_digest=hashlib.sha256(json.dumps(info, sort_keys=True).encode()).hexdigest(),
        scan_s=time.monotonic() - t0,
    )
    (scan_dir / "audit.json").write_text(json.dumps(audit_out, indent=2), encoding="utf8")
    print(f"p13 scanned {case} in {time.monotonic()-t0:.1f}s", flush=True)


def summarize_pair(trial_dir):
    """Compute exact p09/p12 acceptance scorecard for A/B pair."""
    sa = trial_dir / "scan" / "A"
    sb = trial_dir / "scan" / "B"
    aa = json.loads((sa / "audit.json").read_text())
    ab = json.loads((sb / "audit.json").read_text())
    assert aa["solver_digest"] == ab["solver_digest"], "A/B solver inputs mismatch!"

    def tbl(p):
        return np.genfromtxt(p, names=True, delimiter=",")

    sec_a, sec_b = tbl(sa / "sections.csv"), tbl(sb / "sections.csv")
    fac_a, fac_b = tbl(sa / "faces.csv"), tbl(sb / "faces.csv")
    sp_a = tbl(sa / "spray.csv")
    deck_a = list(csv.DictReader((sa / "deck.csv").open()))
    slope_b = tbl(sb / "slopeB.csv")
    spray_b = list(csv.DictReader((sb / "sprayB.csv").open()))

    # 1. Impact & runup
    peak_a = int(sec_a["wind95"][:200].argmax()) + 1
    p95_a = float(sec_a["wind95"][:200].max())
    peak_b = int(sec_b["wind95"][:200].argmax()) + 1
    p95_b = float(sec_b["wind95"][:200].max())
    sp_peak_idx = int(sp_a["above"].argmax())
    sp_peak_f = int(sp_a["frame"][sp_peak_idx])
    sp_peak_n = int(sp_a["above"][sp_peak_idx])
    sp_clear15 = int(sp_a["clear15"][sp_peak_idx])

    # 2. Wrap-around backtraced paths (F280, 296, 312 + late 352, 368, 384)
    path_stats = {}
    for f in (280, 296, 312, 352, 368, 384):
        row = {}
        for c_lbl, sd in (("A", sa), ("B", sb)):
            with np.load(sd / f"paths_{f}.npz") as d:
                st, m = trace(d["p"], d["support"], c_lbl == "A")
            route = m["route"] & m["box"]
            cf = m["crossing_frame"][route]
            row[c_lbl] = dict(
                full=st["full"]["ratio"],
                upper=st["upper"]["ratio"],
                turn=st["full"]["turn"],
                samples=st["full"]["samples"],
                wind_then_turn=st["full"]["wind_then_turn"],
                latest=float(cf.max()) if len(cf) else None,
                post_peak=int((cf >= peak_a).sum()) if len(cf) else 0,
            )
        path_stats[f] = row

    pass_paths_full = sum(
        path_stats[f]["A"]["full"] >= 0.05 and (path_stats[f]["A"]["full"] - path_stats[f]["B"]["full"]) >= 0.05
        for f in (280, 296, 312)
    ) >= 2

    # 3. Opposing inward faces (F280-312 & F352-384, center + all 9 boxes)
    def eval_faces(f0, layer):
        boxes = []
        for dx in (-0.25, 0.0, 0.25):
            for dy in (-0.25, 0.0, 0.25):
                za = fac_a[(fac_a["dx"] == dx) & (fac_a["dy"] == dy) & (fac_a["frame"] >= f0) & (fac_a["frame"] < f0 + 33)]
                zb = fac_b[(fac_b["dx"] == dx) & (fac_b["dy"] == dy) & (fac_b["frame"] >= f0) & (fac_b["frame"] < f0 + 33)]
                sa_v, na_v = za[layer + "_south"], za[layer + "_north"]
                sb_v, nb_v = zb[layer + "_south"], zb[layer + "_north"]
                aboth = int(((sa_v > 0.02) & (na_v > 0.02)).sum())
                bboth = int(((sb_v > 0.02) & (nb_v > 0.02)).sum())
                delta = float(sa_v.mean() + na_v.mean() - sb_v.mean() - nb_v.mean())
                boxes.append(dict(
                    dx=dx, dy=dy, Asouth=float(sa_v.mean()), Anorth=float(na_v.mean()), Aboth=aboth,
                    Bsouth=float(sb_v.mean()), Bnorth=float(nb_v.mean()), Bboth=bboth,
                    delta=delta, passed=(aboth >= 17 and delta > 0.05),
                ))
        center = next(b for b in boxes if b["dx"] == 0.0 and b["dy"] == 0.0)
        return center, sum(b["passed"] for b in boxes), boxes

    full_280, full_280_n9, full_280_boxes = eval_faces(280, "full")
    up_280, up_280_n9, _ = eval_faces(280, "upper")
    full_352, full_352_n9, _ = eval_faces(352, "full")

    # 4. Deck drainage (F280-384 root s_min=-8 and head s_min=-4)
    tail_root = [r for r in deck_a if int(r["frame"]) >= 280 and int(r["s_min"]) == -8]
    tail_head = [r for r in deck_a if int(r["frame"]) >= 280 and int(r["s_min"]) == -4]
    f384_root = next(r for r in tail_root if int(r["frame"]) == 384)
    max_sup_280_384 = max(int(r["supported"]) for r in tail_root)
    frames_with_sup = sum(1 for r in tail_root if int(r["supported"]) > 0)
    max_head_sup = max(int(r["supported"]) for r in tail_head)

    # 5. Tail wave breaking on B (F352-384)
    sb_tail = slope_b[slope_b["frame"] >= 352]
    sb_380 = slope_b[slope_b["frame"] == 380][0]
    spb_380 = next(r for r in spray_b if int(r["frame"]) == 380)
    spb_tail_max_high = max(int(r["high"]) for r in spray_b if int(r["frame"]) >= 352)

    # 6. Foam continuous tracks F280-312
    ft_a = np.load(sa / "foam_tracks_280.npz")
    ft_b = np.load(sb / "foam_tracks_280.npz")
    pos_a = ft_a["positions"]
    disp_a = np.linalg.norm(pos_a[-1, :, :2] - pos_a[0, :, :2], axis=1) if pos_a.shape[1] else np.array([])

    score = dict(
        trial=trial_dir.name,
        solver_digest=aa["solver_digest"],
        solve_s=dict(A=aa["cache"]["bake_s"], B=ab["cache"]["bake_s"]),
        impact=dict(peak_A=peak_a, wind95_A=p95_a, peak_B=peak_b, wind95_B=p95_b,
                    spray_peak_f=sp_peak_f, spray_above=sp_peak_n, spray_clear15=sp_clear15),
        core=dict(solid_fluid_flags=int(sec_a["solid_fluid_flags"].sum()),
                  core_abs=float(sec_a["core_plus"].sum() + abs(sec_a["core_minus"].sum())),
                  over_plus_all=float(sec_a["over_plus"].sum())),
        paths=path_stats,
        pass_paths_full=pass_paths_full,
        faces_full_280=full_280,
        faces_full_280_pass9=full_280_n9,
        faces_upper_280=up_280,
        faces_upper_280_pass9=up_280_n9,
        faces_full_352=full_352,
        deck=dict(root_frames_sup=frames_with_sup, root_max_sup=max_sup_280_384,
                  root_f384_sup=int(f384_root["supported"]), root_f384_mesh=int(f384_root["mesh"]),
                  root_f384_mesh_gt184=int(f384_root["mesh_gt184"]),
                  root_f384_zmax=float(f384_root["mesh_max"]), head_max_sup=max_head_sup),
        tail_B=dict(f380_zmax=float(sb_380["zmax"]), f380_front_pairs=int(sb_380["front_pairs"]),
                    f380_steep=float(sb_380["steep"]), f380_spray_high=int(spb_380["high"]),
                    tail_max_zmax=float(sb_tail["zmax"].max()),
                    tail_max_pairs=int(sb_tail["front_pairs"].max()),
                    tail_max_spray_high=spb_tail_max_high),
        foam_280=dict(A_start=int(ft_a["n_start"]), A_pairs=int(pos_a.shape[1]),
                      A_med_disp_m=float(np.median(disp_a)) if len(disp_a) else 0.0,
                      B_start=int(ft_b["n_start"]), B_pairs=int(ft_b["positions"].shape[1])),
    )
    (trial_dir / "scorecard.json").write_text(json.dumps(score, indent=2), encoding="utf8")

    # Pretty summary printout
    print("\n" + "=" * 72)
    print(f"SCORECARD: {trial_dir.name}  (solve A={score['solve_s']['A']:.1f}s B={score['solve_s']['B']:.1f}s)")
    print("=" * 72)
    print(f"[Impact]  A wind95={p95_a:.3f}m @F{peak_a} (B={p95_b:.3f}m @F{peak_b}), spray_above={sp_peak_n} (clear15={sp_clear15}) @F{sp_peak_f}")
    print(f"[Core]    solid_flags={score['core']['solid_fluid_flags']} core_abs={score['core']['core_abs']:.4f} over_plus={score['core']['over_plus_all']:.3f}")
    print(f"[Paths]   PASS_FULL={pass_paths_full}")
    for f in (280, 296, 312):
        pa, pb = path_stats[f]["A"], path_stats[f]["B"]
        print(f"          F{f}: A_full={pa['full']*100:5.2f}% ({pa['turn']:3d}/{pa['samples']}) B_full={pb['full']*100:4.2f}% | "
              f"A_up={pa['upper']*100:5.2f}% | latest={pa['latest']} post_peak={pa['post_peak']} wind_turn={pa['wind_then_turn']}")
    print(f"[Faces]   F280-312 FULL center: Aboth={full_280['Aboth']:2d}/33 (As={full_280['Asouth']:+.3f} An={full_280['Anorth']:+.3f}) "
          f"delta={full_280['delta']:+.4f} PASS={full_280['passed']} (9-box pass={full_280_n9}/9)")
    print(f"          F280-312 UP   center: Aboth={up_280['Aboth']:2d}/33 (As={up_280['Asouth']:+.3f} An={up_280['Anorth']:+.3f}) "
          f"delta={up_280['delta']:+.4f} PASS={up_280['passed']} (9-box pass={up_280_n9}/9)")
    print(f"[Deck A]  F280-384 root_frames_with_sup={frames_with_sup}/105 max_sup={max_sup_280_384} | "
          f"F384: sup={f384_root['supported']} mesh={f384_root['mesh']} (gt184={f384_root['mesh_gt184']}) zmax={float(f384_root['mesh_max']):.3f}")
    print(f"[Tail B]  F380: zmax={sb_380['zmax']:.3f}m pairs={int(sb_380['front_pairs'])} steep={sb_380['steep']:.2f} spray_high={spb_380['high']} | "
          f"F352-384 max: zmax={sb_tail['zmax'].max():.3f} pairs={int(sb_tail['front_pairs'].max())} spray_high={spb_tail_max_high}")
    print(f"[Foam A]  F280-312 tracks={score['foam_280']['A_pairs']}/{score['foam_280']['A_start']} med_disp={score['foam_280']['A_med_disp_m']:.3f}m "
          f"(B={score['foam_280']['B_pairs']}/{score['foam_280']['B_start']})")
    print("=" * 72, flush=True)


if __name__ == "__main__":
    raw_dir, which = sys.argv[sys.argv.index("--") + 1:]
    tdir = Path(raw_dir).resolve()
    assert __debug__ and bpy.app.background and bpy.app.version[:2] == (4, 2)
    if which == "SUM":
        summarize_pair(tdir)
    else:
        for c in which:
            scan_side(tdir, c)
        if which == "AB" or ((tdir / "scan/A/audit.json").exists() and (tdir / "scan/B/audit.json").exists()):
            summarize_pair(tdir)

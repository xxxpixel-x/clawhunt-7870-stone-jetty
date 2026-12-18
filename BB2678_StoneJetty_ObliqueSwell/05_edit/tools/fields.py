"""Sample the actual signed-distance and MAC grids. Run via blender -b -P."""
import json
from pathlib import Path
import sys

import numpy as np
try:
    import openvdb
except ImportError:
    import pyopenvdb as openvdb


def surface(file, meta):
    step = meta["domain"][0] / meta["resolution"]
    dims = tuple(round(n/step) for n in meta["domain"])
    phi = np.zeros(dims, "f")
    vel = np.zeros((*dims, 3), "f")
    openvdb.read(str(file), "phi").copyToArray(phi)
    openvdb.read(str(file), "velocity").copyToArray(vel)
    if not (np.isfinite(phi).all() and np.isfinite(vel).all()):
        raise ValueError(file)
    # First upward zero crossing of the connected water column. Ignore spray overhead.
    ix, iy = np.indices(dims[:2])
    k = np.argmax(phi[:, :, 2:] >= 0., axis=2) + 1
    f0, f1 = phi[ix, iy, k], phi[ix, iy, k+1]
    z = (k + .5 + np.clip(-f0 / np.maximum(f1-f0, 1e-5), 0., 1.)) * step + meta["origin"][2]
    z[k <= 1] = np.nan
    # MAC components are on faces, average opposing faces at the top wet cell.
    uv = vel[ix, iy, k, :2].copy()
    uv[:, :, 0] += vel[(ix+1) % dims[0], iy, k, 0]
    uv[:, :, 1] += vel[ix, (iy+1) % dims[1], k, 1]
    uv *= .5
    uv[~np.isfinite(z)] = np.nan
    x = (ix + .5)*step + meta["origin"][0]
    y = (iy + .5)*step + meta["origin"][1]
    return x, y, z, uv


def extract(path, stride):
    info = json.loads((path/"run.json").read_text())
    frames = sorted(set([1, info["end"], *range(stride, info["end"]+1, stride)]))
    heights, speeds = [], []
    for frame in frames:
        x, y, z, uv = surface(path / info["cache"] / f"data/fluid_data_{frame:04}.vdb", info)
        heights.append(z)
        speeds.append(uv)
    np.savez_compressed(path/"fields.npz", frames=frames, x=x, y=y, z=heights, uv=speeds)
    print(path.name, len(frames), "samples", flush=True)


if __name__ == "__main__":
    src, stride = sys.argv[sys.argv.index("--") + 1:]
    for case in "AB":
        extract(Path(src)/case, int(stride))

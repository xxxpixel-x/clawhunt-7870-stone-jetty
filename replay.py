"""Open both archived simulations and inspect every evaluated frame without rendering."""
from pathlib import Path
import bpy
import csv, json, sys
sys.dont_write_bytecode = True
root=Path(sys.argv[-1]).resolve()
sys.path.insert(0,str(root/"05_edit/tools"))
import capture
import foam

if not __debug__ or not bpy.app.background or bpy.app.build_hash!=b'd0cbe84903e8':
    raise RuntimeError('Use the recorded Blender 4.2.23 build, background mode, no -O')
expected={'01_project','02_assets','03_cache','04_render','05_edit','06_audio','07_output','08_preview','scripts'}
assert {p.name for p in root.iterdir() if p.is_dir()} == expected
meta=json.loads((root/'manifest.json').read_text(encoding='utf8'))
shot,=csv.DictReader((root/'shotlist.csv').read_text(encoding='utf8').splitlines())
for k in ('first','last','fps','duration_seconds'):
    assert meta['shot'][k]==int(shot['seconds' if k=='duration_seconds' else k])
assert shot['shot']==meta['shot']['id']=='01' and shot['frames']==meta['shot']['frames']
assert shot['master']==meta['shot']['master'] and (root/shot['master']).is_file()
assert all((root/meta[k]).is_file() for k in ('rights','deliverable_schedule'))
assert all((root/(shot['frames']%f)).is_file() for f in range(1,385))
assert len(meta['files'])==meta['payload_files']==len({x['path'] for x in meta['files']})
assert sum(x['bytes'] for x in meta['files'])==meta['payload_bytes']
print('Package, manifest and shot list agree.',flush=True)
data=root/'03_cache/analysis'
rows=list(csv.DictReader((data/'renders.csv').read_text('utf8').splitlines()))
records={(r['side'],int(r['f'])):r for r in rows}
assert len(records)==len(rows)==768
cameras=[]
inputs=[]
for side in 'AB':
    audit=json.loads((data/side/'audit.json').read_text('utf8'))
    inputs.append(audit['solver_digest'])
    assert audit['cache']['enabled']==(side=='A')
    scene,dom,atlas=capture.open_shot(root,side)
    cameras.append([list(r) for r in scene.camera.matrix_world])
    for frame in range(1,385):
        scene.frame_set(frame)
        foam.check(dom,atlas,frame)
        ev=dom.evaluated_get(bpy.context.evaluated_depsgraph_get())
        row=records[(side,frame)]
        assert len(ev.data.vertices)==int(row['vertices'])
        counts={p.settings.type:len(p.particles) for p in ev.particle_systems}
        assert counts=={k:int(row[k]) for k in ['FLIP','FOAM','SPRAY','BUBBLE']},(side,frame,counts)
    print('Checked',side,'384/384 frames including geometry, density and particle counts',flush=True)
assert inputs[0]==inputs[1] and cameras[0]==cameras[1]
print('A/B camera and solver input digests match. Effector switches differ.', flush=True)

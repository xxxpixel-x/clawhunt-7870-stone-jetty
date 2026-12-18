"""Run in background Blender with the saved main file. No downloads or saves."""
import bpy, sys, csv, struct, json, hashlib
from pathlib import Path
if not __debug__ or not bpy.app.background:
    raise RuntimeError("Use blender -b without Python -O")
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'05_edit/tools'))
import capture
from stage import PATTERNS
def require(value,label):
    if not value:raise RuntimeError(str(label))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as fp:
        for part in iter(lambda:fp.read(2**20),b''):h.update(part)
    return h.hexdigest()
def dependencies():
    s=bpy.context.scene
    require((s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage,s.render.fps,s.render.fps_base,s.frame_start,s.frame_end)==(1920,1080,100,24,1.,1,384),'timeline')
    require(s.render.image_settings.color_depth=='16' and s.render.image_settings.color_mode=='RGB','RGB16')
    require(not bpy.data.libraries and not bpy.data.texts,'libraries or embedded code')
    for path in bpy.utils.blend_paths():
        p=Path(bpy.path.abspath(path)).resolve()
        require(path.startswith('//') and root in p.parents and p.exists(),('unresolved path',path))
    require('FINISHED' in bpy.ops.file.report_missing_files(),'dependency report')
    orphan_count=bpy.data.orphans_purge(do_recursive=True)
    require(orphan_count==0,('orphans in memory',orphan_count))
    print('DEPENDENCIES',Path(bpy.data.filepath).name,'relative paths exist, orphan count',orphan_count,flush=True)
def run():
    main=root/'01_project/BB2678_stone_jetty_v01.blend'
    require(Path(bpy.data.filepath).resolve()==main,'open 01_project/BB2678_stone_jetty_v01.blend on the command line')
    require(sha(main)==sha(main.with_name('A_North_Channel.blend')),'main copy')
    require(sha(root/'07_output/North_Channel.mp4')==sha(root/'07_output/BB2678_final_16s_24fps.mp4'),'film copy')
    dependencies()
    samples=[1,64,146,149,192,200,296,384]
    poses=[]
    for c in 'AB':
        for f in range(1,385):
            for pattern in PATTERNS:
                path=root/'03_cache'/c/pattern.format(f)
                require(path.is_file() and path.stat().st_size>0,path)
            require((root/'02_assets'/('Density_'+c)/f'coverage_{f:04}.png').is_file(),('density',c,f))
        poses.append(capture.verify(root,c,samples))
        s=bpy.context.scene
        require(s.cycles.samples==96 and s.cycles.use_adaptive_sampling and s.cycles.denoiser=='OPENIMAGEDENOISE','Cycles')
        require(s.unit_settings.system=='METRIC' and s.unit_settings.scale_length==1.,'metres')
        require(s.camera.constraints[0].subtarget=='Lee aim','camera target')
        require(s.camera.constraints[0].target.type=='ARMATURE','aim bone')
        dependencies()
        print('CACHE',c,384,'frames x 4 files; evaluated',samples,flush=True)
    require(poses[0]==poses[1],'camera mismatch')
    bpy.ops.wm.open_mainfile(filepath=str(root/'05_edit/North_Channel_Edit.blend'),load_ui=False,use_scripts=False)
    s=bpy.context.scene
    strip,=s.sequence_editor.sequences
    require(len(strip.elements)==384 and strip.frame_final_start==1 and strip.frame_final_end==385,'edit duration')
    require(strip.directory.startswith('//') and Path(bpy.path.abspath(strip.directory)).resolve()==root/'04_render/shot_01','sequence directory')
    for f,e in enumerate(strip.elements,1):
        require(e.filename==f'jetty_{f:04}.png',e.filename)
        with (root/'04_render/shot_01'/e.filename).open('rb') as fp:
            b=fp.read(26)
            require(b[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>IIBB',b[16:26])==(1920,1080,16,2),f)
    dependencies()
    metrics=json.loads((root/'08_preview/causal_ab_metrics.json').read_bytes())
    require([m['frame'] for m in metrics['same_frame']]==list(range(1,385)),'A/B measurements')
    require((root/'08_preview/causal_ab_compare.png').is_file(),'comparison board')
    manifest=root/'manifest.json'
    obj=json.loads(manifest.read_bytes())
    rows=obj['files']
    require({r['path'] for r in rows}=={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p!=manifest},'manifest path coverage')
    require(len(rows)==len({r['path'] for r in rows})==obj['payload_files'],'file count')
    require(sum(r['bytes'] for r in rows)==obj['payload_bytes'],'total bytes')
    for r in rows:
        p=root/r['path']
        require(root in p.resolve().parents and p.stat().st_size==r['bytes'] and sha(p)==r['sha256'],r['path'])
    print('VERIFIED_PACKAGE',bpy.app.version_string,len(rows),'payload files; manifest SHA-256',sha(manifest),flush=True)
if __name__=='__main__':run()

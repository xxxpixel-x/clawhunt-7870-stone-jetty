"""Local file, stream and visual correspondence checks. No networking."""
import hashlib,json,sys,struct,subprocess,os,time,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from encode import probe
from stage import PATTERNS
def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp,"sha256").hexdigest()
def seq(label,form,n,side=None):
    rows=[]
    for f in range(1,n+1):
        path=form(f)
        assert path.is_file() and path.stat().st_size>0,path
        with path.open("rb") as fp:
            h=fp.read(26)
            assert h[:8]==b'\x89PNG\r\n\x1a\n'
            assert struct.unpack(">IIBB",h[16:26])==((1920,1080,16,2) if side is None else (1024,512,8,0)),path
        with Image.open(path) as im: im.verify()
        if side is None:
            with Image.open(path) as im:
                small=np.asarray(im.resize((192,108),Image.Resampling.BOX),dtype='f')
            assert small.std()>4
            rows.append(small)
    print(label,n,'valid PNG files',flush=True)
    return np.array(rows)
def read_film(file):
    cmd=['ffmpeg','-hide_banner','-v','error','-xerror','-i',str(file),'-map','0:v:0','-vf','scale=192:108:flags=area:in_color_matrix=bt709:out_range=full,format=rgb24','-f','rawvideo','pipe:1']
    return np.frombuffer(subprocess.check_output(cmd),dtype='uint8').reshape(-1,108,192,3).astype('f')
def verify_files(pack):
    assert {p.name for p in (pack/"04_render").iterdir()}=={"shot_01"}
    for c in 'AB':
        for f in range(1,385):
            for p in PATTERNS:
                path=pack/"03_cache"/c/p.format(f)
                assert path.is_file() and path.stat().st_size>0,path
        seq("Density "+c,lambda f:pack/"02_assets"/("Density_"+c)/f"coverage_{f:04}.png",384,c)
    assert len(list((pack/"04_render/shot_01").iterdir()))==384
    frames=seq("Main",lambda f:pack/"04_render/shot_01"/f"jetty_{f:04}.png",384)
    differences=np.mean(abs(np.diff(frames,axis=0)),axis=(1,2,3))
    stats={'first':1,'last':384,'PNG':'1920 x 1080 RGB16 (CRC checked)','frame_changes':dict(min=float(differences.min()),max=float(differences.max()),largest_change_into_frame=int(differences.argmax()+2))}
    assert differences.min()>0
    for name in ['07_output/North_Channel.mp4','08_preview/Preview.mp4']:
        film=pack/name
        info=probe(film)
        assert info["width"]==(1920 if name.startswith('07') else 960)
        decoded=read_film(film)
        mae=abs(frames-decoded).mean(axis=(1,2,3))
        info.update(thumbnail_rgb_mae_mean=float(mae.mean()),thumbnail_rgb_mae_max=float(mae.max()),max_error_frame=int(mae.argmax()+1))
        assert len(mae)==384 and mae.max()<8,info
        stats[name]=info
    for ab in sorted((pack/'08_preview').glob('AB_*.mp4')):
        if 'Continuous' in ab.name:stats[ab.name]=probe(ab)
        else:
            _,a,b=ab.stem.split('_')
            fields=subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=nb_read_frames,avg_frame_rate','-of','json',str(ab)])
            row=json.loads(fields)['streams'][0]
            assert int(row['nb_read_frames'])==int(b)-int(a)+1 and row['avg_frame_rate']=='24/1'
            stats[ab.name]=row
    print(json.dumps(stats,indent=2),flush=True)
    return stats
def audit_manifest(pack):
    manifest=json.loads((pack/'manifest.json').read_text(encoding='utf8'))
    paths={p.relative_to(pack).as_posix() for p in pack.rglob('*') if p.is_file()}
    assert {m['path'] for m in manifest['files']}==paths-{'manifest.json'}
    for m in manifest['files']:
        p=pack/m['path']
        assert pack in p.resolve().parents and p.stat().st_size==m['bytes'] and sha(p)==m['sha256'],m['path']
    print(len(paths)-1,"files matched manifest; manifest SHA-256",sha(pack/'manifest.json'),flush=True)
if __name__=='__main__':
    if not __debug__: raise SystemExit("Run without -O")
    root=Path(sys.argv[1]).resolve()
    if (root/'manifest.json').is_file():audit_manifest(root)
    stats=verify_files(root)
    if len(sys.argv)>2:
        with Path(sys.argv[2]).open('x',encoding='utf8') as fp:json.dump(stats,fp,indent=2)

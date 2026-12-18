"""Native-pixel lee crop paired with the projection of measured FOAM centres."""
from pathlib import Path
import sys,json,subprocess
import numpy as np
from PIL import Image,ImageDraw
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from boards import text,DARK,LIGHT,WHITE,AQUA,GOLD
base=Path(sys.argv[1]).resolve()
p=np.load(base/'03_cache/analysis/A/foam_tracks_280.npz')['positions']
m=json.loads((base/'03_cache/analysis/A/foam_projection.json').read_text())
a=np.asarray(m['projection'])
clip=p@a[:,:,:3].transpose(0,2,1)+a[:,None,:,3]
uv=clip[...,:2]/clip[...,3:]*[960,-540]+[960,540]
cx,cy=np.round(.5*(uv.min(axis=(0,1))+uv.max(axis=(0,1)))).astype(int)
left,top=int(np.clip(cx-360,0,1200)),int(np.clip(cy-240,0,600))
stats=np.genfromtxt(base/'03_cache/analysis/foam_screen.csv',names=True,delimiter=',')
ids=np.flatnonzero(stats['both_over_12_and_over_10px']>0)
out=base/'08_preview/Foam_motion.mp4'
cmd=['ffmpeg','-hide_banner','-loglevel','error','-n','-f','rawvideo','-pixel_format','rgb24','-s','1472x640','-framerate','24','-i','pipe:0','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-crf','14','-an','-movflags','+faststart',str(out)]
with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
    for i in range(len(p)):
        f=i+280
        src=Image.open(base/f'04_render/shot_01/jetty_{f:04}.png').convert('RGB').crop((left,top,left+720,top+480))
        im=Image.new('RGB',(1472,640),DARK)
        d=ImageDraw.Draw(im)
        text(d,20,20,'LEE FOAM    /    ORIGINAL CROP',22,AQUA,True,True)
        text(d,748,20,'PROJECTED PARTICLE TRACKS',22,GOLD,True,True)
        text(d,1440,20,f'F{f:03}',22,WHITE,True,True,'rt')
        im.paste(src,(10,64))
        im.paste(src,(742,64))
        for j in ids:
            path=[(742+x-left,64+y-top) for x,y in uv[:i+1,j]]
            x,y=path[-1]
            if i:
                d.line(path,DARK,width=5)
                d.line(path,GOLD,width=3)
            d.ellipse((x-5,y-5,x+5,y+5),GOLD,outline=DARK,width=2)
        text(d,20,576,f'F280 to F312 at 24 fps. Gold traces mark the {len(ids)} of {len(stats)} mutual matches that passed the endpoint contrast test.',22,WHITE)
        text(d,20,610,'Both panels show the same crop at 1:1. Markers represent estimated particle positions, without an occlusion test.',18,LIGHT)
        proc.stdin.write(im.tobytes())
    proc.stdin.close()
    assert proc.wait()==0

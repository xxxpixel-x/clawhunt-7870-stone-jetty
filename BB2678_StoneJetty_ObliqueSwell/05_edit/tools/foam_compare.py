"""Compare same-frame film/control values near projected foam positions."""
import sys,json,csv
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from boards import text,arrow,WHITE,LIGHT,AQUA,GOLD,DARK
root,tmp=map(lambda s:Path(s).resolve(),sys.argv[-2:])
p=np.load(root/'03_cache/analysis/A/foam_tracks_280.npz')['positions']
cam=json.loads((tmp/'camera.json').read_text())
m=np.asarray(cam['projection'])
clip=p@m[:,:,:3].transpose(0,2,1)+m[:,None,:,3]
assert (clip[...,3]>0).all()
uv=clip[...,:2]/clip[...,3:]*[960,-540]+[960,540]
px=np.linalg.norm(uv[-1]-uv[0],axis=1)
cx,cy=np.round(.5*(uv.min(axis=(0,1))+uv.max(axis=(0,1)))).astype(int)
box=(cx-235,cy-145,cx+235,cy+145)
assert box[0]>=0 and box[1]>=0 and box[2]<1920 and box[3]<1080,box
fig=Image.new('RGB',(1580,1070),DARK)
d=ImageDraw.Draw(fig)
text(d,42,40,'Lee foam    /    Same-frame material check',36,WHITE,True)
text(d,47,111,'A      /      NATIVE DENSITY',23,AQUA,True,True)
text(d,824,111,'A      /      DENSITY DISABLED',23,GOLD,True,True)
vals=[]
for j,(f,points) in enumerate([(280,uv[0]),(312,uv[-1])]):
    orig=Image.open(root/'04_render/shot_01'/f'jetty_{f:04}.png').convert('RGB')
    ctrl=Image.open(tmp/f'jetty_{f:04}.png').convert('RGB')
    diff=abs(np.asarray(orig,float)-np.asarray(ctrl,float)).mean(axis=2)
    vals.append(np.array([diff[y-4:y+5,x-4:x+5].mean() for x,y in np.round(points).astype(int)]))
    for i,pic in enumerate([orig,ctrl]):
        x,y=45+i*776,158+j*385
        # Highlight the measured region within a common overview.
        small=pic.resize((736,414),Image.Resampling.LANCZOS)
        start=max(0,min(int(cy*736/1920)-178,58))
        fig.paste(small.crop((0,start,736,start+356)),(x,y))
        d.rectangle((x+10,y+10,x+112,y+46),DARK)
        text(d,x+24,y+19,f"F{f:03}",21,WHITE,True,True)
        d.rectangle((x+box[0]*736/1920,y+box[1]*736/1920-start,x+box[2]*736/1920,y+box[3]*736/1920-start),outline=GOLD,width=2)
        arrow(d,x+696,y+61,-24,-30,WHITE,4)
        text(d,x+580,y+29,'SWELL',17,WHITE,True,True)
good=(np.minimum(*vals)>12)&(px>10)
text(d,45,946,f"{len(px)} matched foam tracks    /    median screen displacement {np.median(px):.1f} px    /    {good.sum()} meet the local contrast check",24,WHITE,True)
text(d,45,1005,'Within each pair only surface density changes. Screen displacement includes camera motion. Gold marks the measured region.',20,LIGHT)
fig.save(root/'08_preview/Foam_check.jpg',quality=96,subsampling=0)
with (root/'03_cache/analysis/foam_screen.csv').open('x',newline='') as fp:
    w=csv.writer(fp)
    w.writerow(['x280','y280','x312','y312','distance_px','mean_abs_rgb280_9px','mean_abs_rgb312_9px','both_over_12_and_over_10px'])
    for a,b,c,d0,e,f in zip(uv[0],uv[-1],px,*vals,good):w.writerow([*a,*b,c,d0,e,int(f)])
print('Screen foam',len(px),np.median(px),good.sum(),np.median(vals,axis=1),box)

"""Overhead backtraces and foam motion measured in the same fixed lee window."""
from pathlib import Path
import sys,json,numpy as np,math
from PIL import Image,ImageDraw
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from boards import DARK,WHITE,AQUA,GOLD,LIGHT,LINE,text,arrow
from wake_report import trace,C,S
rd,root=map(lambda p:Path(p).resolve(),sys.argv[1:3])
data=json.loads((rd/'scorecard.json').read_text())
im=Image.new("RGB",(1800,1410),DARK)
d=ImageDraw.Draw(im)
text(d,52,40,"Where the lee water came from",44,WHITE,True)
text(d,1746,52,"NORTH CHANNEL   /   F296",24,AQUA,True,True,"rt")
text(d,52,115,"Top view from F72 to F296. Curves show qualifying full-depth backtraces ending in the gold window.",24,LIGHT)
for j,c in enumerate('AB'):
    src=rd/'scan'/c
    x=52+j*876
    y=225
    color=(AQUA,GOLD)[j]
    text(d,x,172,'A    /    JETTY ON' if not j else 'B    /    COLLISION OFF  ·  JETTY HIDDEN',25,color,True,True)
    def xy(a,b):
        return (x+(a+4.5)*91,y+(3.75-b)*91)
    d.rectangle((x,y,x+819,y+522),'#102e39')
    for i in range(-4,5):
        d.line((xy(i,3.75),xy(i,-1.95)),LINE,width=1)
    for i in range(-1,4):d.line((xy(-4.48,i),xy(4.49,i)),LINE,width=1)
    d.rectangle((*xy(1.8,1.5),*xy(3.2,.5)),outline=GOLD,width=2)
    poly=[xy(C*n-S*s,S*n+C*s) for n,s in [(-1.24,-1.48),(-1.24,.03),(-.69,.55),(.69,.55),(1.24,.03),(1.24,-3.24)]]
    if j==0:d.polygon(poly,"#526772",outline="#94aeb2",width=2)
    else:d.line(poly+[poly[0]],"#607b83",width=2)
    for n in (0,1):
        arrow(d,x+40,y+310+n*59,91,0,WHITE,3)
    text(d,x+37,y+263,'+X',21,WHITE,True,True)
    g=np.load(src/'paths_296.npz')
    p=g['p']
    stats,m=trace(p,g['support'],j==0)
    ids=np.flatnonzero(m['route']&m['box'])
    for idx in ids[::3]:
        pts=[xy(*a[:2]) for a in p[::3,idx]]
        d.line(pts,color,width=1)
        u,v=pts[-1]
        d.ellipse((u-2,v-2,u+2,v+2),color)
    r=stats['full']
    text(d,x+24,y+24,f"{r['ratio']:.2%}",42,color,True)
    text(d,x+24,y+83,f"{r['turn']} of {r['samples']} samples",21,WHITE,True,True)
    text(d,x+27,y+476,"Crown outline" if not j else "Outline for reference only",19,WHITE)
    t=np.load(src/'foam_tracks_280.npz')
    p=t['positions']
    text(d,x,802,"Foam motion    /    F280 to F312",27,WHITE,True)
    x0,y0=x,862
    d.rectangle((x0,y0,x0+819,y0+328),"#102e39")
    # Use equal x/y scale for physical displacements.
    def zoom(a,b):return (x0+409+(a-2.5)*197,y0+185+(1.-b)*197)
    d.rectangle((*zoom(1.8,1.5),*zoom(3.2,.5)),outline=GOLD,width=2)
    for chain in p.transpose(1,0,2):
        pts=[zoom(*a[:2]) for a in chain]
        d.line(pts,color,width=2)
        u,v=pts[-1]
        d.ellipse((u-3,v-3,u+3,v+3),WHITE)
    dist=np.median(np.linalg.norm(p[-1,:,:2]-p[0,:,:2],axis=1))
    text(d,x+15,y0+16,f"{p.shape[1]} tracks",23,color,True)
    text(d,x+15,y0+55,f"of {int(t['n_start'])} starts",19,LIGHT)
    text(d,x+15,y0+277,f"Median   {dist:.3f} m",20,WHITE,True,True)
    d.line((x+661,y0+288,x+760,y0+288),WHITE,width=3)
    text(d,x+710,y0+254,"0.5 m",19,WHITE,False,True,'mt')
text(d,52,1237,"The window spans X 1.8–3.2 m and Y 0.5–1.5 m. One in three qualifying paths is drawn. All accepted foam tracks are shown.",22,LIGHT)
text(d,52,1285,"White dots mark F312. Foam tracks use mutual nearest neighbours and do not establish persistent particle identity.",22,LIGHT)
text(d,52,1335,"The two diagrams use separate populations. A path through the lee window need not have passed the impact face.",22,LIGHT)
im.save(root/'08_preview/Transport.png')

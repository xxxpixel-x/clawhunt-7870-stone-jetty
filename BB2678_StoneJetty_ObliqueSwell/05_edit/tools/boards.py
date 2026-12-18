"""Contact sheet, synchronized control reel and annotated field comparisons."""
import sys,json,subprocess,math,os,functools
from pathlib import Path
from PIL import Image,ImageFont,ImageDraw
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from wake_report import trace
from stage import WINDOWS,BOARDS
DARK="#0c2029"
WHITE="#eff7f7"
AQUA="#78e4ce"
GOLD="#ffc078"
LIGHT="#aec7cc"
LINE="#34515c"
@functools.lru_cache(None)
def font(sz,bold=False,mono=False):
    f=("consolab" if bold else "consola") if mono else ("segoeuib" if bold else "segoeui")
    return ImageFont.truetype(str(Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"/(f+".ttf")),sz)
def text(d,x,y,msg,size=24,color=WHITE,bold=False,mono=False,anchor="lt"):
    d.text((x,y),msg,font=font(size,bold,mono),fill=color,anchor=anchor)
def arrow(d,x,y,dx,dy,fill=WHITE,w=3):
    u,v=x+dx,y+dy
    a=math.atan2(dy,dx)
    l=min(math.hypot(dx,dy)*.7,4*w)
    d.line((x,y,u,v),fill=fill,width=w)
    d.polygon([(u,v)]+[(u-l*math.cos(a+b),v-l*math.sin(a+b)) for b in (-.5,.5)],fill)
def image(path,w):
    with Image.open(path) as src:
        return src.convert('RGB').resize((w,w*9//16),Image.Resampling.LANCZOS)
def marks(f):
    return 'Approach' if f<95 else 'Contact' if f<132 else 'Run-up' if f<164 else 'Around the head' if f<240 else 'Lee flow' if f<340 else 'Residual swell'
def photo(c,f,w):
    return image((root/'04_render/shot_01' if c=='A' else rd/'control')/f'jetty_{f:04}.png',w)
def contact():
    im=Image.new('RGB',(1920,1500),DARK)
    d=ImageDraw.Draw(im)
    text(d,52,32,"NORTH CHANNEL",42,WHITE,True)
    text(d,1868,44,"01   /   ONE SHOT     •     16 s     /     24 fps     /     1920 × 1080",22,LIGHT,True,True,"rt")
    for j,f in enumerate([1,64,112,146,157,192,224,296,384]):
        x,y=52+j%3*616,114+j//3*456
        im.paste(photo("A",f,592),(x,y))
        text(d,x,y+354,f'F{f:03d}',24,AQUA,True,True)
        text(d,x+104,y+351,marks(f),25,WHITE,True)
        text(d,x+590,y+354,f'{(f-1)//24:02d} s   {(f-1)%24:02d} f',22,LIGHT,False,True,"rt")
        d.line((x,y+409,x+591,y+409),fill=LINE,width=2)
    im.save(out/'Contact_sheet.png')
def wind(d,x,y):
    arrow(d,x+25,y+28,-23,-28,AQUA,4)
    text(d,x+42,y+6,'SWELL',19,AQUA,True,True)
def compare():
    im=Image.new('RGB',(1760,2272),DARK)
    d=ImageDraw.Draw(im)
    text(d,40,28,'North Channel    /    Oblique swell',38,WHITE,True)
    wind(d,1594,43)
    for i,(title,col) in enumerate([("A    /    JETTY ON",AQUA),("B    /    COLLISION OFF  ·  JETTY HIDDEN",GOLD)]):
        text(d,124+i*800,108,title,24,col,True,True)
    for i,f in enumerate([64,146,200,296,384]):
        y=154+i*420
        text(d,25,y+10,f"F{f:03d}",24,WHITE,True,True)
        for j,c in enumerate('AB'):
            im.paste(photo(c,f,736),(124+800*j,y))
    im.save(out/"causal_ab_compare.png")
    im.save(out/"Same_frame_AB.jpg",quality=96,subsampling=0)
def reel(first,last,name):
    h=672
    path=out/(name+".mp4")
    cmd=['ffmpeg','-n','-hide_banner','-loglevel','error','-f','rawvideo','-pixel_format','rgb24','-s',f'1920x{h}','-framerate','24','-i','pipe:0','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-crf','16','-preset','medium','-movflags','+faststart','-an',str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for f in range(first,last+1):
            im=Image.new('RGB',(1920,h),DARK)
            d=ImageDraw.Draw(im)
            text(d,26,20,'A    /    JETTY ON',25,AQUA,True,True)
            text(d,984,20,'B    /    COLLISION OFF  ·  JETTY HIDDEN',25,GOLD,True,True)
            for j,c in enumerate('AB'):
                im.paste(photo(c,f,944),(8+960*j,64))
            text(d,26,617,f"F{f:03d}     /     {marks(f)}",26,WHITE,True)
            text(d,982,620,'North Channel    /    24 fps    /    35° incidence',22,LIGHT)
            wind(d,1762,614)
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        assert proc.wait()==0
    print('Reel',path.name,first,last,flush=True)
def graph(d,x,y,width,height,label,a,b,lo,hi,frames):
    text(d,x,y,label,25,WHITE,True)
    y+=52
    for t in [hi,(lo+hi)/2,lo]:
        yy=y+height*(hi-t)/(hi-lo)
        d.line((x+94,yy,x+width,yy),LINE,width=2)
        text(d,x,yy,f'{t:.2f}',19,LIGHT,False,True,'lm')
    for arr,col in [(b,GOLD),(a,AQUA)]:
        pts=[(x+94+(width-94)*i/(len(arr)-1),y+height*(hi-val)/(hi-lo)) for i,val in enumerate(arr)]
        d.line(pts,col,width=4,joint='curve')
    for i in range(3):
        text(d,x+94+(width-94)*i/2,y+height+12,'F%03d'%frames[i],18,LIGHT,False,True,'mt')
def field():
    for f in (146,200,296):
        im=Image.new('RGB',(1800,1310),DARK)
        d=ImageDraw.Draw(im)
        text(d,52,34,'Surface elevation and depth-averaged flow',38,WHITE,True)
        text(d,1740,39,f'NORTH CHANNEL    /    F{f:03d}',28,AQUA,True,True,'rt')
        text(d,52,100,'Plan view    /    +X to the right    /    +Y up    /    0.25 m cells    /    grey cells have no connected water column',23,LIGHT)
        for j,c in enumerate("AB"):
            x0,y0=50+870*j,207
            text(d,x0,157,'A    /    JETTY ON' if j==0 else 'B    /    COLLISION OFF  ·  JETTY HIDDEN',25,(AQUA,GOLD)[j],True,True)
            g=np.load(rd/'scan'/c/f'field_{f:04}.npz')
            def xy(x,y):return x0+(x+6)*68,y0+(5-y)*68
            for x,y,h,wet in zip(g['x'],g['y'],g['h'],g['wet']):
                color=tuple(int(np.interp(h,[-1.,-.25,.35,1.,2.],a)) for a in [(7,9,27,45,230),(29,66,113,153,221),(48,88,132,155,164)])
                u,v=xy(x,y)
                d.rectangle((u-8,v-8,u+8,v+8),fill=color if wet else '#5b6467')
            for x,y,u,v,wet in zip(g['x'],g['y'],g['u'],g['v'],g['wet']):
                if wet and int((x+6)*4)%2==0 and int((y+5)*4)%2==0 and math.hypot(u,v)>.018:
                    arrow(d,*xy(x,y),u*31,-v*31,WHITE,2)
            d.rectangle((*xy(1.8,1.5),*xy(3.2,.5)),outline=GOLD,width=3)
            d.rectangle((x0+12,y0+12,x0+232,y0+59),fill=DARK)
            text(d,x0+24,y0+26,'SWELL',19,AQUA,True,True)
            arrow(d,x0+109,y0+35,97,0,AQUA,3)
        text(d,49,906,'Elevation',19,LIGHT,True)
        for j,k in enumerate([(-1,'#071d30'),(-.25,'#094258'),(.35,'#1b7184'),(1.,'#2d999b'),(2.,'#e6dda4')]):
            x=170+j*143
            d.rectangle((x,905,x+25,929),fill=k[1])
            text(d,x+34,910,f'{k[0]:g} m',18,WHITE,False,True)
        arrow(d,927,918,31,0,WHITE,2)
        text(d,973,908,'1 m/s',19,LIGHT)
        d.rectangle((1144,905,1173,929),outline=GOLD,width=3)
        text(d,1189,907,'Lee window    /    1.4 × 1.0 m',19,LIGHT)
        def data(c,table):
            return np.genfromtxt(rd/'scan'/c/(table+'.csv'),names=True,delimiter=',')
        a,b=[data(c,'sections') for c in 'AB']
        graph(d,50,991,796,160,'Windward elevation  ·  95th percentile  /  m',a['wind95'][:201],b['wind95'][:201],-.4,2.2,[1,101,201])
        curves=[]
        for c in 'AB':
            m=data(c,'faces')
            m=np.sort(m[(m['dx']==0)&(m['dy']==0)&(m['frame']<=312)],order='frame')
            curves.append(m['full_south']+m['full_north'])
        graph(d,925,991,796,160,'Lee window  ·  summed inward speeds  /  m/s',*curves,-.08,.2,[280,296,312])
        text(d,50,1265,'A   JETTY ON',19,AQUA,True,True)
        text(d,260,1265,'B   JETTY OFF',19,GOLD,True,True)
        text(d,1740,1265,'Vectors below 0.018 m/s omitted. Speeds are measured in playback time.',19,LIGHT,False,False,'rt')
        im.save(out/f"Flow_AB_{f:04}.png")
if __name__=='__main__':
    rd,root=map(lambda p:Path(p).resolve(),sys.argv[1:3])
    out=root/"08_preview"
    out.mkdir(exist_ok=True)
    for mode in sys.argv[3:]:
        if mode=="contact":contact()
        if mode=="compare":compare()
        if mode=="field":field()
        if mode=="full":reel(1,384,"AB_Continuous")
        if mode=="clips":
            for a,b in WINDOWS:reel(a,b,f"AB_{a:04}_{b:04}")

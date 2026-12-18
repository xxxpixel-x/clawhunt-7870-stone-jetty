"""Boundary velocity sampling."""
import numpy as np

def edges(c):
    x,y=c.x,c.y
    band=(x>=-3)&(x<3)
    north,south=c.o[1]+c.dims[1]*c.dx,c.o[1]
    def speed(mask,i,sign):
        a=c.v[...,i]
        ii,jj=np.nonzero(mask)
        b=a[ii,jj,1:-1]+a[ii+int(i==0),jj+int(i==1),1:-1]
        return float(.5*c.speed*sign*b[c.body[ii,jj,:-1]].mean())
    return dict(s_out=speed(band&(y>=-10.5)&(y< -9),1,-1),
                n_out=speed(band&(y>9)&(y<=10.5),1,1),
                true_s=speed(band&(y>=south+.5)&(y<south+2),1,-1),
                true_n=speed(band&(y>north-2)&(y<=north-.5),1,1),
                old_x=speed((x>=10)&(x<11.5)&(y>1)&(y<6),0,1))


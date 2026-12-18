"""Sample native cell-centred horizontal flow averaged over bottom-connected water."""
from pathlib import Path
import sys,json,numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent))
from transport import Cache
def export(rd):
    for c in "AB":
        m=Cache(rd/c)
        for f in (64,144,146,157,185,200,224,264,280,296,312,352,384):
            m.read(f)
            # Mean over complete wet cells. Convert Blender solver units to metres per playback second.
            w=m.body[:,:,:-1]
            v=m.v[:,:,1:-1,:2]
            uv=np.stack([.5*(v[:,:,:,i]+np.roll(v[:,:,:,i],-1,axis=i)) for i in (0,1)],axis=3)
            u=(uv*w[...,None]).sum(2)*m.speed/np.maximum(w.sum(2)[...,None],1)
            h=m.body.sum(2)
            ix,iy=np.indices(h.shape)
            phi=m.phi[ix,iy,h]
            next_phi=m.phi[ix,iy,h+1]
            z=m.o[2]+(h+.5+np.clip(-phi/np.maximum(next_phi-phi,1e-5),0,1))*m.dx
            mask=(abs(m.x)<6)&(abs(m.y)<5)
            with (rd/"scan"/c/f"field_{f:04}.npz").open("xb") as fp:
                np.savez_compressed(fp,x=m.x[mask],y=m.y[mask],h=z[mask],wet=(h[mask]>0),u=u[:,:,0][mask],v=u[:,:,1][mask])
if __name__=="__main__":export(Path(sys.argv[-1]).resolve())

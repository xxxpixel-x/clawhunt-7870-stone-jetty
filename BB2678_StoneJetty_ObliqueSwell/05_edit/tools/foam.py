"""Reconstruct white water on the liquid mesh from native FOAM positions.
Each index map stores one sample per evaluated vertex for one exact frame.
No screen space input or simulated trajectory substitution."""
import bpy,numpy as np,struct,zlib,hashlib,json
from pathlib import Path
SIZE=1024
def write(path,v):
    assert len(v)<SIZE*512
    def chunk(t,data):
        return struct.pack(">I",len(data))+t+data+struct.pack(">I",zlib.crc32(t+data))
    pixels=np.zeros((512,SIZE+1),np.uint8)
    pixels[:,1:].flat[:len(v)]=np.rint(255*v).astype(np.uint8)
    with path.open('xb') as f:
        f.write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack(">IIBBBBB",SIZE,512,8,0,0,0,0))+chunk(b'IDAT',zlib.compress(pixels[::-1].tobytes(),2))+chunk(b'IEND',b''))
    return pixels[:,1:].ravel()[:len(v)]

def measure(dom):
    ev=dom.evaluated_get(bpy.context.evaluated_depsgraph_get())
    v=np.empty((len(ev.data.vertices),3),'f')
    ev.data.vertices.foreach_get("co",v.ravel())
    assert len(v)>50000
    sig=hashlib.sha256(v.tobytes()).hexdigest()
    mat=np.asarray(ev.matrix_world,dtype='f')
    v=v@mat[:3,:3].T+mat[:3,3]
    p=next(ps for ps in ev.particle_systems if ps.settings.type=='FOAM')
    a=np.empty((len(p.particles),3),'f')
    p.particles.foreach_get('location',a.ravel())
    assert np.isfinite(v).all() and np.isfinite(a).all()
    # Cloud-in-cell transfer on a staggered pair of grids, measured in metres.
    pitch=.138
    offset=np.array([13,12,4],'f')
    dims=np.array([224,196,78])
    def coords(x,phase):
        q=(x+offset)/pitch+phase
        k=q.astype(np.int32)
        assert (k>=0).all() and (k+1<dims).all()
        return ((k[:,0]*dims[1]+k[:,1])*dims[2]+k[:,2]).astype(np.int32),(q-k).astype('f').T
    def weights(x,phase):
        base,u=coords(x,phase)
        for i in [0,1]:
            for j in [0,1]:
                for k in [0,1]:
                    yield base+int((i*dims[1]+j)*dims[2]+k),(u[0] if i else 1-u[0])*(u[1] if j else 1-u[1])*(u[2] if k else 1-u[2])
    d=np.zeros(len(v),'f')
    if len(a):
        for phase in [0.,.5]:
            grid=np.zeros(dims.prod(),'f')
            for idx,weight in weights(a,phase): np.add.at(grid,idx,weight)
            for idx,weight in weights(v,phase): d+=.5*grid[idx]*weight
    # Soft compression so sparse streaks and high-density crests both resolve.
    density=d/(d+3.25)
    mask=(np.abs(v[:,0])<6)&(np.abs(v[:,1])<6)&(v[:,2]>-1.3)
    info=dict(n=len(v),hash=sig,foam=len(a),raw=np.round(np.percentile(d[mask],[20,50,75,85,95,99,100]),3).tolist())
    return density,info

def generate(scene,folder,frames):
    folder.mkdir(exist_ok=True,parents=True)
    dom=bpy.data.objects['Sea_FLIP']
    with (folder/'measurements.jsonl').open('x') as log:
        for f in frames:
            scene.frame_set(f)
            density,info=measure(dom)
            data=write(folder/f"coverage_{f:04}.png",density)
            info.update(frame=f,coverage_sha256=hashlib.sha256(data.tobytes()).hexdigest())
            print(json.dumps(info),file=log,flush=True)
            if len(frames)<20 or f%24==0:print('Coverage',f,info,flush=True)

def attach(dom,folder,relative=False):
    img=bpy.data.images.load(str(folder/'coverage_0001.png'))
    img.source='SEQUENCE'
    img.colorspace_settings.name='Non-Color'
    if relative: img.filepath="//../02_assets/"+folder.name+"/coverage_0001.png"
    t=bpy.data.node_groups.new('White water | native particle density','GeometryNodeTree')
    t.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
    t.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    def node(kind,x,y):
        n=t.nodes.new(kind)
        n.location=(x,y)
        return n
    link=t.links.new
    a=node("NodeGroupInput",-200,560)
    z=node("NodeGroupOutput",860,560)
    st=node("GeometryNodeStoreNamedAttribute",600,560)
    st.data_type='FLOAT'
    st.domain='POINT'
    st.inputs["Name"].default_value='Aeration'
    link(a.outputs[0],st.inputs[0])
    link(st.outputs[0],z.inputs[0])
    ix=node("GeometryNodeInputIndex",-950,100).outputs[0]
    def math(op,src,v,x,y):
        n=node('ShaderNodeMath',x,y)
        n.operation=op
        link(src,n.inputs[0])
        n.inputs[1].default_value=v
        return n.outputs[0]
    col=math('MODULO',ix,SIZE,-750,210)
    row=math('FLOOR',math('DIVIDE',ix,SIZE,-750,-50),0,-550,-50)
    coord=node('ShaderNodeCombineXYZ',90,210)
    for j,x in enumerate([col,row]):
        u=math('ADD',x,.5,-340,210-260*j)
        link(math('DIVIDE',u,SIZE if not j else 512,-130,210-260*j),coord.inputs[j])
    tex=node('GeometryNodeImageTexture',330,210)
    tex.inputs['Image'].default_value=img
    tex.interpolation='Closest'
    link(coord.outputs[0],tex.inputs['Vector'])
    link(node('GeometryNodeInputSceneTime',80,-80).outputs['Frame'],tex.inputs['Frame'])
    link(tex.outputs[0],st.inputs['Value'])
    mod=dom.modifiers.new("White water | mesh samples","NODES")
    mod.node_group=t

def material(dom):
    t=dom.data.materials[0].node_tree
    link=t.links.new
    def node(kind,x,y):
        n=t.nodes.new("ShaderNode"+kind)
        n.location=(x,y)
        return n
    a=node("Attribute",-1350,1280)
    a.attribute_name="Aeration"
    g=node("NewGeometry",-1560,900)
    noise=node("TexNoise",-1340,925)
    noise.inputs["Scale"].default_value=9.
    noise.inputs["Detail"].default_value=5.
    noise.inputs["Roughness"].default_value=.68
    link(g.outputs['Position'],noise.inputs['Vector'])
    n=node("Math",-1060,890)
    n.operation='MULTIPLY_ADD'
    n.inputs[1].default_value=1.06
    n.inputs[2].default_value=-.53
    link(noise.outputs['Fac'],n.inputs[0])
    add=node('Math',-820,1210)
    # Whiten the aerated part of the breaking crest above the still water.
    height=node('SeparateXYZ',-1530,1700)
    link(g.outputs['Position'],height.inputs[0])
    gain=node('MapRange',-1300,1760)
    link(height.outputs['Z'],gain.inputs[0])
    for i,val in enumerate((.42,1.52,1.,1.59),1):
        gain.inputs[i].default_value=val
    crest=node('Math',-1010,1530)
    crest.operation="MULTIPLY"
    link(gain.outputs[0],crest.inputs[0])
    link(a.outputs['Fac'],crest.inputs[1])
    link(crest.outputs[0],add.inputs[0])
    link(n.outputs[0],add.inputs[1])
    ramp=node('ValToRGB',-585,1210)
    ramp.label="Breaking foam"
    link(add.outputs[0],ramp.inputs[0])
    r=ramp.color_ramp
    r.interpolation='EASE'
    r.elements[0].position=.265
    r.elements[1].position=.86
    r.elements[1].color=(.965,.965,.965,1.)
    mul=node('Math',-215,1230)
    mul.operation='MULTIPLY'
    link(ramp.outputs[0],mul.inputs[0])
    gate=node('Math',-535,970)
    gate.operation='MULTIPLY'
    gate.inputs[1].default_value=4.
    gate.use_clamp=True
    link(a.outputs['Fac'],gate.inputs[0])
    link(gate.outputs[0],mul.inputs[1])
    foam=node('BsdfPrincipled',35,1510)
    foam.label='Sea froth'
    foam.inputs['Base Color'].default_value=(.73,.89,.88,1)
    foam.inputs['Roughness'].default_value=.52
    foam.inputs['Emission Color'].default_value=(.48,.64,.72,1.)
    foam.inputs['Emission Strength'].default_value=.22
    water=t.nodes['Principled BSDF']
    # Transmission through a thin wash is nearly clear. Absorption colours
    # deeper sections as the path through seawater grows.
    tint=node('MixRGB',-220,-780)
    tint.inputs[0].default_value=.53
    link(water.inputs["Base Color"].links[0].from_socket,tint.inputs[1])
    tint.inputs[2].default_value=(.49,.968,.932,1.)
    link(tint.outputs[0],water.inputs["Base Color"])
    water.inputs['Transmission Weight'].default_value=.926
    absorption=node("VolumeAbsorption",460,-660)
    absorption.inputs["Color"].default_value=(.07,.72,.63,1.)
    absorption.inputs["Density"].default_value=.68
    link(absorption.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    link(water.inputs["Normal"].links[0].from_socket,foam.inputs["Normal"])
    mix=node('MixShader',540,900)
    link(mul.outputs[0],mix.inputs[0])
    link(water.outputs[0],mix.inputs[1])
    link(foam.outputs[0],mix.inputs[2])
    t.nodes['Material Output'].location=(820,790)
    link(mix.outputs[0],t.nodes['Material Output'].inputs['Surface'])

def check(dom,folder,f,strict=True):
    ev=dom.evaluated_get(bpy.context.evaluated_depsgraph_get())
    v=np.empty((len(ev.data.vertices),3),'f')
    ev.data.vertices.foreach_get("co",v.ravel())
    a=np.empty(len(v),'f')
    ev.data.attributes['Aeration'].data.foreach_get('value',a)
    expected=next(d for d in map(json.loads,(folder/'measurements.jsonl').read_text().splitlines()) if d['frame']==f)
    mesh=hashlib.sha256(v.tobytes()).hexdigest()
    sig=hashlib.sha256(np.rint(a*255).astype('uint8').tobytes()).hexdigest()
    ok=(expected['hash']==mesh and expected['coverage_sha256']==sig)
    print('Replay',f,len(v),float(a.max()),'mesh',expected['hash']==mesh,'density',ok,flush=True)
    if strict:assert ok,(mesh,sig,expected)
    return ok

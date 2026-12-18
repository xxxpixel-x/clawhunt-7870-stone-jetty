"""Only change light response of dressed stone near measured wet cells.
In-memory display diagnostic for p11, no writes to the liquid domain.
"""
import itertools,math
import numpy as np
import bpy

def blocks():
    names={"Ashlar","Coping","Cutwater corner","Nose","Cap corner","Cap end","Flagstone"}
    return sorted([ob for ob in bpy.data.collections["01 | Headworks"].objects
                   if ob.name.split(".")[0] in names],key=lambda ob:ob.name)


def cloud():
    return np.array([tuple(ob.matrix_world@v.co) for ob in blocks() for v in ob.data.vertices],"f")


def sample(cache,target):
    coords=cloud()
    # Use all 27 neighbouring voxel centres. No contact beyond 1.5 cells.
    ix=cache.indices(coords)
    ids=ix.astype(int)[:,None]+np.array(list(itertools.product((-1,0,1),repeat=3)))
    assert (ids>=0).all() and (ids<cache.dims).all()
    d=np.linalg.norm(ids+.5-ix[:,None],axis=2)
    kernel=np.clip((1.5-d)/.75,0,1).astype("f")
    xyz=tuple(ids.transpose(2,0,1))
    wet=np.zeros(len(ix),"f")
    history=[]
    for f in range(1,385):
        cache.read(f)
        contact=(kernel*cache.wet[xyz]).max(1)
        wet=np.maximum(wet*math.exp(-1/(24*9)),contact)
        history.append(wet)
    with target.open("xb") as fp:
        np.savez_compressed(fp,coords=coords,wet=history)
    print("Wet stone sampled",len(coords),len(history),flush=True)


def install(source):
    with np.load(source) as data:
        assert np.array_equal(data["coords"],cloud())
        values=data["wet"]
    objects=blocks()
    for ob in objects:
        ob.data.attributes.new("RecentWater","FLOAT","POINT")
    for mat in {ob.data.materials[0] for ob in objects}:
        nt=mat.node_tree
        shader=nt.nodes["Principled BSDF"]
        attr=nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_name="RecentWater"
        for prop,amount in [("Base Color",.54),("Roughness",.35)]:
            socket=shader.inputs[prop]
            upstream=socket.links[0].from_socket
            mix=nt.nodes.new("ShaderNodeMixRGB")
            mix.blend_type="MULTIPLY"
            mix.inputs[2].default_value=(1-amount,1-amount,1-amount,1)
            nt.links.new(attr.outputs["Fac"],mix.inputs[0])
            nt.links.new(upstream,mix.inputs[1])
            nt.links.new(mix.outputs[0],socket)
    def update(f):
        a=values[f-1]
        i=0
        for ob in objects:
            j=i+len(ob.data.vertices)
            ob.data.attributes["RecentWater"].data.foreach_set("value",a[i:j])
            ob.data.update()
            i=j
        assert i==len(a)
    return update

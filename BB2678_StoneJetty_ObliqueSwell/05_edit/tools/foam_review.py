"""Render two controls with only surface aeration disabled. Do not save scene changes."""
import sys, json
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy,numpy as np
from capture import open_shot
from look import take
root,tmp=map(lambda s:Path(s).resolve(),sys.argv[-2:])
s,dom,atlas=open_shot(root,'A')
t=dom.data.materials[0].node_tree
node,=[n for n in t.nodes if n.type=='ATTRIBUTE' and n.attribute_name=='Aeration']
node.attribute_name='DISABLED_FOR_COMPARISON'
take(s,"A",tmp,[280,312],atlas)
projection=[]
for f in range(280,313):
    s.frame_set(f)
    dg=bpy.context.evaluated_depsgraph_get()
    cam=s.camera.evaluated_get(dg)
    proj=cam.calc_matrix_camera(dg,x=1920,y=1080) @ cam.matrix_world.inverted()
    projection.append(list(map(list,proj)))
with (tmp/"camera.json").open('x') as fp:
    json.dump(dict(first=280,projection=projection),fp)

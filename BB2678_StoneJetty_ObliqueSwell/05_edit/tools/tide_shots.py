"""p11. Match screen framing before comparing sun, sky, and particle sizes."""
import sys
TEST=[144,157,296,384]
CAMERA={"broad":(30,35,13.4,(1.3,-.65,1.4)),
        "frame":(30,35,13.4,(1.3,-.65,1.05)),
        "bank":(37,35,13.4,(1.3,-.65,1.05))}
def program(group):
    if group=="tune":
        modes={"broad":("broad","turn"),"frame":("frame","turn"),
               "bank":("bank","turn"),"side":("frame","side")}
    elif group=="sky":
        modes={"soft":("frame","turn"),"edge":("frame","side"),"slant":("bank","side")}
    elif group=="original":
        return {"base":(("original","turn",.018,.026),TEST)}
    else:
        from tide_story import events
        return events(group)
    if "bpy" in sys.modules:
        from tide_scene import CAMS
        CAMS.update(CAMERA)
        if group=="sky":
            filter_sky()
    return {tag:((cam,light,.018,.026),TEST) for tag,(cam,light) in modes.items()}


def filter_sky():
    import bpy
    nt=bpy.context.scene.world.node_tree
    assert not nt.nodes.get("Tide sky")
    ray=nt.nodes.new("ShaderNodeLightPath")
    strength=nt.nodes.new("ShaderNodeMath")
    strength.name="Tide sky"
    strength.operation="MULTIPLY_ADD"
    nt.links.new(ray.outputs["Is Glossy Ray"],strength.inputs[0])
    strength.inputs[1].default_value=-.17
    strength.inputs[2].default_value=.23
    nt.links.new(strength.outputs[0],nt.nodes["Background"].inputs["Strength"])

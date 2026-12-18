"""Read independent copy with automatic scripts disabled. Inspect VSE and rerender proof."""
import bpy,sys,os
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import capture,look
root,tmp=map(lambda p:Path(p).resolve(),sys.argv[-2:])
assert bpy.app.background and bpy.app.version[:2] == (4, 2)
frames=[1,64,146,192,200,296,384]
assert capture.verify(root,'A',frames)==capture.verify(root,'B',frames)
bpy.ops.wm.open_mainfile(filepath=str(root/"05_edit/North_Channel_Edit.blend"),load_ui=False,use_scripts=False)
s=bpy.context.scene
strip,=s.sequence_editor.sequences
assert s.render.fps==24 and s.frame_end==384 and len(strip.elements)==384
assert strip.directory.startswith("//") and Path(bpy.path.abspath(strip.directory)).resolve()==root/"04_render/shot_01"
assert [e.filename for e in strip.elements]==[f"jetty_{i:04}.png" for i in range(1,385)]
for f in (1,192,384):
    s.frame_set(f)
    s.render.filepath=str(tmp/f"vse_{f:04}.png")
    assert not Path(s.render.filepath).exists() and "FINISHED" in bpy.ops.render.render(write_still=True)
    print("Verified edit",f,flush=True)
for c,f in [('A',146),('B',296)]:
    s,dom,atlas=capture.open_shot(root,c)
    look.take(s,c,tmp/c,[f],atlas)

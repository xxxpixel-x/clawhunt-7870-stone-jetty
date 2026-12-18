"""Build the one-strip assembly as an independent Blender VSE file."""
import bpy,sys
from pathlib import Path
root=Path(sys.argv[-1]).resolve()
out=root/"05_edit/North_Channel_Edit.blend"
source=root/"04_render/shot_01"
out.parent.mkdir(exist_ok=True)
required=(1,146,192,384) if "--assemble-during-render" in sys.argv else range(1,385)
assert not out.exists() and all((source/f'jetty_{f:04}.png').is_file() for f in required)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.file_preview_type="NONE"
s=bpy.context.scene
s.render.engine="CYCLES"
s.name="North Channel | Master timeline"
s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=1920,1080,100
s.frame_start,s.frame_end,s.render.fps,s.render.fps_base=1,384,24,1.
s.view_settings.view_transform="Standard"
s.view_settings.look='None'
s.sequencer_colorspace_settings.name="sRGB"
v=s.sequence_editor_create()
strip=v.sequences.new_image("01  /  North Channel",str(source/"jetty_0001.png"),1,1)
for f in range(2,385):
    strip.elements.append(f'jetty_{f:04}.png')
strip.frame_final_duration=384
strip.directory="//../04_render/shot_01/"
strip.use_float=True
strip.colorspace_settings.name="sRGB"
s.render.use_sequencer=True
s.render.filepath="//../rerender/edit_"
s.render.image_settings.file_format="PNG"
s.render.image_settings.color_mode="RGB"
s.render.image_settings.color_depth="16"
s.render.use_overwrite=False
for f,n in [(1,"In"),(64,"Approach"),(146,"Impact"),(200,"Wrap"),(296,"Lee"),(384,"Out")]:
    s.timeline_markers.new(n,frame=f)
s.frame_set(146)
for screen in bpy.data.screens:
    if screen.name.startswith('Layout'):
        area=max(screen.areas,key=lambda a:a.width*a.height)
        area.type='SEQUENCE_EDITOR'
        area.spaces.active.view_type='SEQUENCER_PREVIEW'
assert len(strip.elements)==384 and strip.frame_final_end==385
bpy.data.orphans_purge(do_recursive=True)
assert "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(out),relative_remap=False,compress=True)

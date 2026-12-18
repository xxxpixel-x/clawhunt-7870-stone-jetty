"""Encode the main and review copies. Run with the unpacked job as working directory."""
from pathlib import Path
import sys,subprocess,shutil,json
def encode(folder,source,dest,preview=False):
    vf='scale='+('960:540' if preview else '1920:1080')+':flags=lanczos+accurate_rnd+full_chroma_int:out_color_matrix=bt709:in_range=pc:out_range=tv,format=yuv420p'
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-xerror','-nostdin','-n','-framerate','24','-start_number','1','-i',source,'-frames:v','384','-an','-vf',vf,'-c:v','libx264','-preset','slow','-crf','25' if preview else '14','-g','48','-profile:v','high','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-color_range','tv','-movflags','+faststart','-map_metadata','-1']
    if preview:cmd+=['-maxrate','1800k','-bufsize','3600k']
    cmd+=[dest]
    print(' '.join(cmd),flush=True)
    subprocess.run(cmd,cwd=folder,check=True)
def probe(file):
    cmd=['ffprobe','-v','error','-count_frames','-show_streams','-show_format','-of','json',str(file)]
    info=json.loads(subprocess.check_output(cmd))
    row,=info['streams']
    keys='codec_name width height pix_fmt color_range color_space r_frame_rate avg_frame_rate duration nb_frames nb_read_frames bit_rate'.split()
    data={k:row.get(k) for k in keys}
    assert row['codec_name']=='h264' and row['avg_frame_rate']==row['r_frame_rate']=='24/1'
    assert row['nb_read_frames']==row['nb_frames']=='384' and float(row['duration'])==16.
    print(file.name,data,flush=True)
    return data
def main(root):
    for dest,small in [('07_output/North_Channel.mp4',False),('08_preview/Preview.mp4',True)]:
        (root/dest).parent.mkdir(exist_ok=True)
        if not (root/dest).exists():encode(root,'04_render/shot_01/jetty_%04d.png',dest,small)
        data=probe(root/dest)
        assert (data['width'],data['height'])==((960,540) if small else (1920,1080))
if __name__=='__main__':main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())

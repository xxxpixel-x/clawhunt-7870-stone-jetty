"""Compare the two independent renders and three VSE samples in 16-bit RGB."""
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

def rgb(path):
    raw = subprocess.check_output(["ffmpeg","-v","error","-xerror","-i",str(path),
                                   "-pix_fmt","rgb48le","-f","rawvideo","pipe:1"])
    return np.frombuffer(raw,"<u2").reshape((1080,1920,3)).astype(np.int32)

def main(root,proof):
    for name in ["A/jetty_0146.png","B/jetty_0296.png","vse_0001.png","vse_0192.png","vse_0384.png"]:
        frame = int(Path(name).stem[-4:])
        ref = root/("08_preview/B_checks/B_0296.png" if name.startswith("B/") else
                   f"04_render/shot_01/jetty_{frame:04}.png")
        delta = np.abs(rgb(proof/name)-rgb(ref))
        mean = float(delta.mean()/257)
        p999 = float(np.percentile(delta,99.9)/257)
        print(json.dumps(dict(sample=name,mean8=mean,p999_8=p999,max16=int(delta.max()))))
        if mean >= 1 or p999 >= 10 or (name.startswith("vse") and delta.max()>1):
            raise SystemExit("Check render: "+name)
    print("5 RGB48 comparisons passed")

if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))

#!/usr/bin/env python3
"""Stack the behind-the-head look (2026-12-01).

  python3 tools/look/composite.py <cut.mp4> <matte.mkv> <layers_dir> <out.mp4> [--still t1,t2,... --stills-dir D]

Order, bottom to top: graded cut -> frosted wall behind each glass card (glass.mov mask) -> back.mov (type + cards)
-> him (graded cut through the matte) -> front.mov. Audio = the cut's audio untouched (sound is mixed after, with
reel_sfx.py --voice-safe). --still renders check frames from `hyperframes snapshot` PNGs instead of the movs.
"""
import argparse, os, subprocess, sys, tempfile, glob

GRADE = ("eq=contrast=1.04:saturation=1.10:gamma=1.07:brightness=0.02,"
         "colorbalance=rs=0.05:gs=0.015:bs=-0.06:rm=0.04:gm=0.01:bm=-0.05:rh=0.03:bh=-0.04,vignette=PI/7")
FROST = "boxblur=28:2,eq=brightness=0.05:saturation=0.85"


def graph(back, glass, front):
    return (f"[0:v]{GRADE},split=3[g1][g2][g3];[g2]{FROST}[blur];"
            f"[{glass}:v]format=rgba,alphaextract[gm];[blur][gm]alphamerge[frost];[g1][frost]overlay[b1];"
            f"[b1][{back}:v]overlay[b2];[1:v]format=gray[m];[g3][m]alphamerge[me];[b2][me]overlay[b3];"
            f"[b3][{front}:v]overlay,format=yuv420p[v]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cut"); ap.add_argument("matte"); ap.add_argument("layers"); ap.add_argument("out")
    ap.add_argument("--still"); ap.add_argument("--stills-dir")
    a = ap.parse_args()
    L = a.layers
    if a.still:
        for t in a.still.split(","):
            pngs = {}
            for m in ("back", "glass", "front"):
                d = os.path.join(a.stills_dir, m)
                tt = t.rstrip('0').rstrip('.') if '.' in t else t
                pngs[m] = (glob.glob(os.path.join(d, f"*at-{tt}s.png")) or [None])[0]
            out = a.out.replace(".jpg", f"_{t}.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", a.cut, "-ss", t, "-i", a.matte,
                            "-i", pngs["back"], "-i", pngs["glass"], "-i", pngs["front"],
                            "-filter_complex", graph(2, 3, 4), "-map", "[v]", "-frames:v", "1", out], check=True)
            print(out)
        return
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.cut, "-i", a.matte, "-i", os.path.join(L, "back.mov"),
                    "-i", os.path.join(L, "glass.mov"), "-i", os.path.join(L, "front.mov"),
                    "-filter_complex", graph(2, 3, 4), "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-crf", "16",
                    "-preset", "medium", "-c:a", "copy", "-movflags", "+faststart", "-shortest", a.out], check=True)
    print("wrote", a.out)


if __name__ == "__main__":
    main()

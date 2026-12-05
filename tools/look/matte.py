#!/usr/bin/env python3
"""Person matte for the behind-the-head look (2026-12-01).

  <effects venv>/bin/python tools/look/matte.py <cut.mp4> <matte.mkv> <face.json>

Uses the effects skill's MediaPipe selfie segmenter + YuNet face model (~/.claude/skills/effects/models). The model runs
at 540 px, then the edge is refined at FULL resolution with a guided filter on the real picture, so hair and the
shirt edge follow the actual pixels instead of a blurry upscale. Output: a lossless grey matte video (white = him)
the same size/fps as the cut, and face.json = per-frame [cx, cy, face_w, head_top_y] in output pixels (smoothed),
so type can be placed relative to his head.
"""
import json, os, subprocess, sys
import numpy as np, cv2
import mediapipe as mp
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core.base_options import BaseOptions

FX = os.path.expanduser('~/.claude/skills/effects/models')


def probe(p):
    o = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                   'stream=width,height,r_frame_rate,nb_frames', '-of', 'json', p], capture_output=True, text=True).stdout)['streams'][0]
    n, d = o['r_frame_rate'].split('/')
    return o['width'], o['height'], float(n) / float(d)


def guided(I, p, r, eps):
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))
    mI, mp_ = box(I), box(p)
    a = (box(I * p) - mI * mp_) / (box(I * I) - mI * mI + eps)
    b = mp_ - a * mI
    return np.clip(box(a) * I + box(b), 0, 1)


def main(src, out, face_out):
    W, H, fps = probe(src)
    aw, ah = 540, int(round(540 * H / W / 2)) * 2
    seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=BaseOptions(model_asset_path=os.path.join(FX, 'selfie_segmenter.tflite')),
        running_mode=vision.RunningMode.VIDEO, output_confidence_masks=True, output_category_mask=False))
    fd = cv2.FaceDetectorYN.create(os.path.join(FX, 'yunet.onnx'), '', (aw, ah), 0.6, 0.3, 20)
    rd = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', src, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    wr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', f'{W}x{H}', '-r', str(fps),
                           '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'gray', out], stdin=subprocess.PIPE)
    prev, faces, i = None, [], 0
    while True:
        buf = rd.stdout.read(W * H * 3)
        if len(buf) < W * H * 3: break
        rgb = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        small = cv2.resize(rgb, (aw, ah), interpolation=cv2.INTER_AREA)
        m = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(small)),
                                  int(i * 1000 / fps)).confidence_masks[-1].numpy_view().astype(np.float32)
        m = m.reshape(ah, aw)
        # coarse clean-up at model scale: keep the biggest blob (him), drop specks
        hard = (m > 0.5).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(hard, 8)
        if n > 2:
            keep = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            m = m * ((lab == keep) | (cv2.dilate((lab == keep).astype(np.uint8), np.ones((15, 15))) > 0))
        g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        M = cv2.resize(m, (W, H), interpolation=cv2.INTER_CUBIC)
        M = guided(cv2.resize(g, (W // 2, H // 2)), cv2.resize(M, (W // 2, H // 2)), 6, 1e-3)  # mid scale: wide context
        M = cv2.resize(M, (W, H), interpolation=cv2.INTER_LINEAR)
        M = guided(g, M, 3, 4e-4)                                                              # full scale: hair-level edge
        M = np.clip((M - 0.5) * 1.8 + 0.5, 0, 1)
        if prev is not None:  # light temporal smoothing only where the edge flickers, not where he moves
            d = np.abs(M - prev)
            k = np.where(d < 0.25, 0.35, 0.0).astype(np.float32)
            M = M * (1 - k) + prev * k
        prev = M
        wr.stdin.write((M * 255 + 0.5).astype(np.uint8).tobytes())
        _, f = fd.detect(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))
        sc = W / aw
        if f is not None and len(f):
            r = max(f, key=lambda r: r[2] * r[3] * r[-1])
            cols = np.where(m[:, int(np.clip(r[0] + r[2] / 2, 0, aw - 1))] > 0.5)[0]
            top = float(cols[0]) if len(cols) else float(r[1] - r[3] * 0.35)
            faces.append([float(r[0] + r[2] / 2) * sc, float(r[1] + r[3] / 2) * sc, float(r[2]) * sc, top * sc])
        else:
            faces.append(None)
        i += 1
        if i % 300 == 0: print(f'  {i / fps:.0f}s', flush=True)
    wr.stdin.close(); wr.wait(); rd.wait()
    # fill gaps + smooth (forward/backward, no lag)
    arr = np.array([f if f else [np.nan] * 4 for f in faces], np.float64)
    for k in range(4):
        c = arr[:, k]; ok = ~np.isnan(c)
        if ok.any(): c[~ok] = np.interp(np.where(~ok)[0], np.where(ok)[0], c[ok])
        else: c[:] = [W / 2, H * 0.3, W * 0.2, H * 0.15][k]
    a = 1 - np.exp(-1 / (fps * 0.15))
    for j in range(1, len(arr)): arr[j] = arr[j - 1] + a * (arr[j] - arr[j - 1])
    for j in range(len(arr) - 2, -1, -1): arr[j] = arr[j + 1] + a * (arr[j] - arr[j + 1])
    json.dump({'fps': fps, 'w': W, 'h': H, 'faces': [[round(v, 1) for v in r] for r in arr.tolist()]}, open(face_out, 'w'))
    print('matte', out, len(faces), 'frames')


if __name__ == '__main__':
    main(*sys.argv[1:4])

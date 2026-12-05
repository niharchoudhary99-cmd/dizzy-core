"""Reel auto-editor (stdlib + ffmpeg + chrome-headless-shell via browser.py; never opens the Chrome app).

  python3 editor.py words <video> <words.json>     word-level transcript (local Whisper, English mode, 30 s chunks)
  python3 editor.py clean <plan.json> [...]        clean the voice for all these plans in ONE Auphonic job
  python3 editor.py render <plan.json>             render every variant in the plan
  python3 editor.py timeline <plan.json> [variant] words in OUTPUT time (after cuts) — time motion graphics to this

"source" can be a video take OR a voice recording (m4a/mp3/wav/ogg). For a voice recording the picture is
built entirely from "layers" (full-screen B-roll clips, or one full-length motion-graphics render) over
"background" (default #111111). Set "captions": false when the motion graphics already show the words.

Audio: `render` uses a cleaned voice (Auphonic preset "Dizzy Voice"; ClearerVoice if Auphonic can't run). Only the
ranges the variants use are cleaned, once per recording, cached locally and in R2. To spend the fewest Auphonic
credits, write ALL of a run's plans first and run `editor.py clean <plan.json> [<plan.json> ...]` once: every
recording's needed ranges go to Auphonic as ONE job (it bills at least 3 min per job). `render` then reuses it.
Set "clean_audio": false to keep the raw sound, or "audio_preset": "Dizzy Voice · Isolation" for heavy background
noise (cafe, road, fan). `words` transcribes the raw audio (free; no credits spent on unused footage).

The brain (Sonnet) reads words.json and writes plan.json — the judgment calls:
{
  "source": "/abs/raw.mov",
  "words": "/abs/words.json",
  "out_dir": "/abs/out",
  "variants": [{"name": "A", "hook": [0.4, 3.1], "text_hook": "Nobody counts this number"}, ...],
  "body": [[5.2, 18.9], [19.6, 44.0]],          # keep ranges, retakes and dead air removed
  "fixes": {"funnel": "funnel", "web inar": "webinar"},   # optional caption word fixes
  "bgm": "/abs/music.mp3" | null, "bgm_volume": 0.22,      # royalty-free tracks only
  "highlight": ["refund", "blackmail"],                   # words that get the red block
  "layers": [{"file": "/abs/broll.mp4", "src_start": 31.0, "dur": 2.5, "mode": "full"},          # B-roll cutaway
             {"file": "/abs/proof.png", "src_start": 40.2, "dur": 3, "mode": "pip", "w": 900, "y": 260},
             {"file": "/abs/mg.mov", "out_start": 0.0, "dur": 4, "mode": "full"}],              # HyperFrames alpha render
  "sfx": [{"file": "/abs/whoosh.mp3", "src_at": 31.0, "volume": 0.5}],
  "greenscreen": {"background": "/abs/bg.mp4|png", "color": "0x00FF00", "similarity": 0.28, "scale": 1.0},
  "caption_style": {"size": 96, "y": 0.68},
  "reframe": "face"          # default: landscape takes follow his face (YuNet, assets/models); "center" = old fixed centre crop
}
Output: <out_dir>/<name>.mp4 (1080x1920, 30 fps, H.264, AAC, -14 LUFS) per variant.
"""
import concurrent.futures, html, json, os, re, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import browser  # noqa: E402  (headless-shell, never the Chrome app)
import auphonic  # noqa: E402  (voice clean-up before cutting; falls back to the original audio)

MODEL = os.environ.get("WHISPER_MODEL") or os.path.expanduser("~/Library/Application Support/Recordly/whisper/ggml-small.bin")
WHISPER = os.environ.get("WHISPER_CLI", "whisper-cli")
W, H = 1080, 1920
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-800:]}")
    return r.stdout


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path]).strip())


def has_video(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=codec_type",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return "video" in out and not path.lower().endswith((".m4a", ".mp3", ".wav", ".ogg", ".oga", ".opus", ".aac", ".flac"))


def timeline(plan_path, variant=None):
    """Words in OUTPUT time for one variant (hook + body after cuts): time motion graphics / B-roll to this."""
    plan = json.load(open(plan_path))
    v = next((x for x in plan["variants"] if x["name"] == variant), plan["variants"][0]) if variant else plan["variants"][0]
    hk = v.get("hook") or []
    ranges = (hk if hk and isinstance(hk[0], list) else ([hk] if hk else [])) + plan["body"]
    tl, total = _timeline(ranges, json.load(open(plan["words"])), plan.get("fixes") or {})
    print(json.dumps({"variant": v["name"], "total": round(total, 2), "words": tl}))


# ---------- transcript ----------
def words(video, out_json, preset=None):  # raw audio: cleaning is billed per second, transcripts don't need it
    tmp = tempfile.mkdtemp()
    run(["ffmpeg", "-v", "error", "-y", "-i", video, "-ar", "16000", "-ac", "1", "-f", "segment",
         "-segment_time", "30", os.path.join(tmp, "c%03d.wav")])
    result = []
    for i, f in enumerate(sorted(x for x in os.listdir(tmp) if x.endswith(".wav"))):
        base = os.path.join(tmp, f[:-4])
        subprocess.run([WHISPER, "-m", MODEL, "-l", "en", "-ml", "1", "-sow", "-oj", "-of", base,
                        "-f", os.path.join(tmp, f)], capture_output=True)
        try:
            segs = json.load(open(base + ".json")).get("transcription", [])
        except FileNotFoundError:
            continue
        for s in segs:
            t = s.get("text", "").strip()
            if not t or t.startswith("["):
                continue
            o = s["offsets"]
            result.append({"w": t, "s": round(i * 30 + o["from"] / 1000, 2), "e": round(i * 30 + o["to"] / 1000, 2)})
    shutil.rmtree(tmp, ignore_errors=True)
    json.dump(result, open(out_json, "w"), indent=0)
    print(f"{len(result)} words -> {out_json}")


# ---------- caption images ----------
def _png(text, path, style, top=False, highlight=()):
    size = style.get("size", 96) if not top else style.get("hook_size", 64)
    y = style.get("y", 0.68) if not top else style.get("hook_y", 0.12)
    # Mac: Impact / Arial Black as approved. Linux (cloud): free lookalikes shipped in fonts/ (Anton, Archivo Black).
    font = style.get("font", "Impact, 'DE Caption', 'Arial Black', sans-serif") if not top else style.get("hook_font", "'Arial Black', 'DE Hook', Arial, sans-serif")
    if top:
        inner = html.escape(text)
    else:
        hl = {h.lower() for h in highlight}
        inner = " ".join(f'<b class="hl">{html.escape(w.upper())}</b>' if w.lower().strip(".,!?\"'") in hl
                         else html.escape(w.upper()) for w in text.split())
    box = ("background:rgba(0,0,0,.72);padding:18px 30px;border-radius:18px;" if top else "")
    page = f"""<html><head><style>
@font-face{{font-family:'DE Caption';src:url('file://{FONTS}/Anton-Regular.ttf')}}
@font-face{{font-family:'DE Hook';src:url('file://{FONTS}/ArchivoBlack-Regular.ttf')}}
html,body{{margin:0;width:{W}px;height:{H}px;background:transparent;overflow:hidden}}
div{{position:absolute;left:60px;right:60px;top:{int(y * H)}px;transform:translateY(-50%);text-align:center}}
span{{display:inline-block;font-family:{font};font-weight:900;font-size:{size}px;line-height:1.15;color:#fff;
-webkit-text-stroke:{0 if top else 8}px #000;paint-order:stroke fill;letter-spacing:{0 if top else 1}px;{box}}}
.hl{{background:#E0342B;padding:0 12px;border-radius:6px;-webkit-text-stroke:0;font-weight:900}}
</style></head><body><div><span>{inner}</span></div></body></html>"""
    hp = path[:-4] + ".html"
    open(hp, "w").write(page)
    browser.screenshot(hp, path, W, H, transparent=True)
    os.remove(hp)
    return path


def _chunks(ws):
    """2-4 words per caption, break on punctuation and pauses."""
    out, cur = [], []
    for w in ws:
        if cur and (len(cur) >= 3 or w["s"] - cur[-1]["e"] > 0.45 or re.search(r"[.,!?]$", cur[-1]["w"])):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return [{"text": " ".join(x["w"] for x in c).strip(" ,"), "s": c[0]["s"], "e": max(c[-1]["e"], c[0]["s"] + 0.35)} for c in out]


def _timeline(ranges, all_words, fixes):
    """Map source-time words into output time for the kept ranges."""
    out, t0 = [], 0.0
    for a, b in ranges:
        for w in all_words:
            if w["s"] >= a - 0.05 and w["e"] <= b + 0.15:
                txt = fixes.get(w["w"].lower().strip(".,!?"), w["w"]) if fixes else w["w"]
                out.append({"w": txt, "s": round(t0 + max(0, w["s"] - a), 2), "e": round(t0 + min(b, w["e"]) - a, 2)})
        t0 += b - a
    return out, t0


# ---------- loudness ----------
def measure(path, chain="anull"):
    """Integrated loudness / true peak of an audio chain (loudnorm analysis pass)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", f"{chain},loudnorm=I=-14:TP=-1.5:LRA=20:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    j = json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}") + 1])
    return {k: j[k] for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}


def linear_norm(m):
    """Plain gain to -14 LUFS. Only if that would push peaks past -1.5 dBTP, a limiter catches those few peaks.
    No compression, so the voice keeps its natural dynamics."""
    # never let the limiter shave more than 3 dB off peaks: louder than that and the voice sounds squashed
    gain = min(-14.0 - float(m["input_i"]), -1.5 - float(m["input_tp"]) + 3.0)
    chain = f"volume={gain:.2f}dB"
    if float(m["input_tp"]) + gain > -1.5:
        chain += ",alimiter=limit=0.84:attack=1:release=60:level=disabled"  # 0.84 ≈ -1.5 dBFS
    return chain


# ---------- face-tracking reframe (landscape takes -> 9:16 that follows his face) ----------
MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "models")
YUNET, HAAR = os.path.join(MODELS, "yunet.onnx"), os.path.join(MODELS, "haarcascade_frontalface_default.xml")


def _probe_wh(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_side_data=rotation",
               "-of", "json", path])
    s = json.loads(out)["streams"][0]
    w, h = s["width"], s["height"]
    rot = next((abs(int(d.get("rotation", 0))) for d in s.get("side_data_list", []) if "rotation" in d), 0)
    return (h, w) if rot in (90, 270) else (w, h)


def _fit_filter(src, a, b, plan):
    """Video chain for one range: landscape takes follow his face (plan "reframe": "center" turns it off).
    Tracking is face.py: YuNet (assets/models) in its own OpenCV venv, so it works on the Mac and in the cloud; it
    follows ONE person (a face in a mural or poster behind him never takes over) and moves like a calm camera."""
    plain = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if plan.get("crop"):  # [x, y, w, h] in source px: fixed crop (vertical takes; face.py skips them, Style L11)
        x, y, cw, ch = (int(v) for v in plan["crop"])
        return f"crop={cw}:{ch}:{x}:{y},{plain}"
    if plan.get("reframe", "face") != "face":
        return plain
    sw, sh = _probe_wh(src)
    if sw * H <= sh * W * 1.05:  # already vertical (or close): nothing to follow
        return plain
    import face  # noqa: E402
    res = face.crops_for(src, [(a, b)], W, H, cache_dir=os.path.join(plan.get("out_dir") or ".", ".face"))
    c = res[0] if res else None
    if not c:
        return plain
    print(f"  reframe {a:.1f}-{b:.1f}s: face in {c['found']}/{c['n']} samples, {max(0, len(c['keys']) - 1) // 2} pan(s)")
    return c["filter"]


def plan_ranges(plan):
    """Every source range any variant uses (hooks + body): the only audio worth paying to clean."""
    rs = [list(r) for r in plan["body"]]
    for v in plan["variants"]:
        hk = v.get("hook") or []
        rs += [list(r) for r in (hk if hk and isinstance(hk[0], list) else ([hk] if hk else []))]
    return rs


def clean_plans(paths):
    """One Auphonic job for every recording in these plans (grouped by preset)."""
    groups = {}
    for p in paths:
        plan = json.load(open(p))
        if plan.get("clean_audio") is False:
            continue
        groups.setdefault(plan.get("audio_preset"), []).append((plan["source"], plan_ranges(plan)))
    for preset, jobs in groups.items():
        res = auphonic.prepare(jobs, preset)
        for src, path in res.items():
            print(f"{os.path.basename(src)}: {'cleaned' if path else 'NOT cleaned (original audio)'}")


# ---------- render ----------
def render(plan_path):
    plan = json.load(open(plan_path))
    src, out_dir = plan["source"], plan["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    all_words = json.load(open(plan["words"])) if plan.get("words") else []
    style = plan.get("caption_style", {})
    made = []
    clean = None if plan.get("clean_audio") is False else auphonic.prepare([(src, plan_ranges(plan))], plan.get("audio_preset")).get(src)
    a_in = ["-i", clean] if clean else []   # cleaned voice as input 1 (same length, so cut points still match)
    A = "1:a" if clean else "0:a"
    for v in plan["variants"]:
        hk = v.get("hook") or []
        hook_ranges = hk if hk and isinstance(hk[0], list) else ([hk] if hk else [])  # a hook may skip its own pauses
        ranges = hook_ranges + plan["body"]
        work = tempfile.mkdtemp(prefix=f"de-{v['name']}-")
        # 1. cut + 9:16 + audio clean-up
        n = len(ranges)
        parts = "".join(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];[{A}]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}];"
                        for i, (a, b) in enumerate(ranges))
        cat = "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac];"
        fit = f"[vc]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1[vo]"
        cut = os.path.join(work, "cut.mkv")  # lossless audio in the intermediate: only one AAC encode, at the end
        if not has_video(src):  # voice-only reel: the voice is the base, the picture is built from layers
            voice_src = clean or src
            aparts = "".join(f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}];" for i, (a, b) in enumerate(ranges))
            acat = "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ac]"
            total_len = sum(b - a for a, b in ranges)
            bg = plan.get("background", "#111111").replace("#", "0x")
            run(["ffmpeg", "-v", "error", "-y", "-i", voice_src, "-f", "lavfi", "-i", f"color=c={bg}:s={W}x{H}:r=30",
                 "-filter_complex", aparts + acat, "-map", "1:v", "-map", "[ac]", "-t", f"{total_len:.3f}",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-c:a", "pcm_s24le", "-ar", "48000", "-ac", "2", cut])
        else:
            # One small vertical segment per range, then a stream-copy join. A single trim/concat graph over a
            # 4K source buffers every frame between out-of-order ranges and was OOM-killed at 14 GB (2026-11-28).
            seg_list = os.path.join(work, "segs.txt")
            with open(seg_list, "w") as fl:
                for i, (a, b) in enumerate(ranges):
                    seg = os.path.join(work, f"seg{i:03d}.mkv")
                    a_seek = ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", clean] if clean else []
                    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, *a_seek,
                         "-filter_complex", f"[0:v]setpts=PTS-STARTPTS,{_fit_filter(src, a, b, plan)},"
                         f"fps=30,setsar=1[vo];[{A}]asetpts=PTS-STARTPTS,aresample=48000,"
                         f"apad,atrim=0:{b - a:.3f}[ac]",
                         "-map", "[vo]", "-map", "[ac]", "-t", f"{b - a:.3f}", "-c:v", "libx264", "-preset", "medium",
                         "-crf", "17", "-c:a", "pcm_s24le", "-ar", "48000", seg])
                    fl.write(f"file '{seg}'\n")
            run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", seg_list, "-c", "copy", cut])
        # 1b. green screen: key Nihar out and put him over a background (video loops, image holds)
        gs = plan.get("greenscreen")
        if gs:
            keyed = os.path.join(work, "keyed.mkv")
            bg = gs["background"]
            bg_in = ["-loop", "1", "-i", bg] if bg.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) else ["-stream_loop", "-1", "-i", bg]
            sc = float(gs.get("scale", 1.0))
            fw, fh = int(W * sc) // 2 * 2, int(H * sc) // 2 * 2
            x = gs.get("x", "(W-w)/2"); y = gs.get("y", "H-h")
            key = (f"[0:v]chromakey=color={gs.get('color', '0x00FF00')}:similarity={gs.get('similarity', 0.28)}:blend={gs.get('blend', 0.08)},"
                   f"despill=type=green,scale={fw}:{fh}[fg];"
                   f"[1:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1[bg];"
                   f"[bg][fg]overlay={x}:{y}:shortest=1[vk]")
            run(["ffmpeg", "-v", "error", "-y", "-i", cut, *bg_in, "-filter_complex", key, "-map", "[vk]", "-map", "0:a",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-c:a", "copy", keyed])
            cut = keyed
        # source time -> output time for this variant (layers / sfx are planned in source time)
        def out_t(src_t):
            o = 0.0
            for a, b in ranges:
                if a <= src_t <= b:
                    return o + src_t - a
                o += b - a
            return None
        # 2. captions -> transparent PNG track (concat demuxer)
        tl, total = _timeline(ranges, all_words, plan.get("fixes") or {})
        caps = _chunks(tl) if plan.get("captions", True) else []
        blank = _png(" ", os.path.join(work, "blank.png"), style)
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            hl = plan.get("highlight", [])
            pngs = list(ex.map(lambda ic: _png(ic[1]["text"], os.path.join(work, f"c{ic[0]:04d}.png"), style, highlight=hl), enumerate(caps)))
        lines, t = [], 0.0
        for c, p in zip(caps, pngs):
            if c["s"] > t + 0.01:
                lines += [f"file '{blank}'", f"duration {c['s'] - t:.3f}"]
            end = min(c["e"], total)
            lines += [f"file '{p}'", f"duration {max(0.05, end - max(c['s'], t)):.3f}"]
            t = end
        lines += [f"file '{blank}'", f"duration {max(0.1, total - t):.3f}", f"file '{blank}'"]
        listf = os.path.join(work, "caps.txt")
        open(listf, "w").write("\n".join(lines))
        inputs = ["-i", cut]
        n_in = 1
        vf, last = "", "0:v"
        # 2b. layers under the captions: B-roll cutaways, proof images, HyperFrames motion graphics (alpha MOV/WebM)
        for li, L in enumerate(plan.get("layers", [])):
            st = L["out_start"] if "out_start" in L else out_t(L["src_start"])
            if st is None or st >= total:
                continue
            dur = min(float(L.get("dur", 2.0)), total - st)
            f = L["file"]
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-i", f]
            elif f.lower().endswith(".webm"):
                inputs += ["-c:v", "libvpx-vp9", "-ss", str(L.get("in", 0)), "-t", f"{dur:.3f}", "-i", f]
            else:
                inputs += ["-ss", str(L.get("in", 0)), "-t", f"{dur:.3f}", "-i", f]
            if L.get("mode", "full") == "full":
                geo = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
                pos = "0:0"
            else:  # pip / positioned box
                geo = f"scale={L.get('w', 900)}:{L.get('h', -2)}"
                pos = f"{L.get('x', '(W-w)/2')}:{L.get('y', '(H-h)/2')}"
            vf += (f"[{n_in}:v]{geo},format=rgba,fps=30,setpts=PTS-STARTPTS+{st:.3f}/TB[l{li}];"
                   f"[{last}][l{li}]overlay={pos}:enable='between(t,{st:.3f},{st + dur:.3f})':eof_action=pass[lv{li}];")
            last = f"lv{li}"
            n_in += 1
        # 2c. captions + text hook on top
        inputs += ["-f", "concat", "-safe", "0", "-i", listf]
        vf += f"[{n_in}:v]format=rgba,fps=30[cap];[{last}][cap]overlay=0:0:eof_action=pass[v1]"
        n_in += 1
        last = "v1"
        if v.get("text_hook"):
            hook_png = _png(v["text_hook"], os.path.join(work, "hook.png"), style, top=True)
            inputs += ["-loop", "1", "-t", str(min(3.0, total)), "-i", hook_png]
            vf += f";[{n_in}:v]format=rgba[hk];[v1][hk]overlay=0:0:enable='lte(t,{min(3.0, total)})':eof_action=pass[v2]"
            n_in += 1
            last = "v2"
        # 3. audio: voice + optional ducked BGM + timed SFX, then natural loudness (gain, not compression)
        af = "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[voice];"
        mix = ["[vx]"]
        if plan.get("bgm"):
            inputs += ["-stream_loop", "-1", "-ss", str(plan.get("bgm_in", 0)), "-i", plan["bgm"]]
            vol = plan.get("bgm_volume", 0.18)
            af += (f"[{n_in}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={vol},afade=t=in:d=0.6,"
                   f"afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[m];"
                   f"[voice]asplit=2[vx][sc];[m][sc]sidechaincompress=threshold=0.04:ratio=6:attack=25:release=400[md];")
            mix.append("[md]")
            n_in += 1
        else:
            af += "[voice]anull[vx];"
        for si, S in enumerate(plan.get("sfx", [])):
            at = S["out_at"] if "out_at" in S else out_t(S["src_at"])
            if at is None or at >= total:
                continue
            inputs += ["-i", S["file"]]
            ms = int(at * 1000)
            af += f"[{n_in}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={S.get('volume', 0.5)},adelay={ms}|{ms}[s{si}];"
            mix.append(f"[s{si}]")
            n_in += 1
        norm = linear_norm(measure(cut))
        af += (f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,{norm},alimiter=limit=0.84:attack=1:release=60:level=disabled[aout]" if len(mix) > 1
               else f"[vx]{norm}[aout]")
        out = os.path.join(out_dir, f"{v['name']}.mp4")
        run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", vf + ";" + af,
             "-map", f"[{last}]", "-map", "[aout]", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium",
             "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", out])
        shutil.rmtree(work, ignore_errors=True)
        made.append(out)
        print(f"{v['name']}: {out} ({total:.1f}s, {len(caps)} captions)")
    return made


if __name__ == "__main__":
    if sys.argv[1] == "words":
        words(sys.argv[2], sys.argv[3], sys.argv[sys.argv.index("--preset") + 1] if "--preset" in sys.argv else None)
    elif sys.argv[1] == "render":
        render(sys.argv[2])
    elif sys.argv[1] == "clean":
        clean_plans(sys.argv[2:])
    elif sys.argv[1] == "timeline":
        timeline(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)

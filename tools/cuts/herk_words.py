"""Turn Dizzy's word list (editor.py words -> [{w, s, e}]) into the herk-edit-kit transcript shape
({text, audio_duration_secs, words: [{text, start, end, type}]}) so its cut-silences / cut-mistakes scripts can run
on our free local whisper instead of paid ElevenLabs. Times stay on the source video's own timeline.

  python3 tools/cuts/herk_words.py <words.json> <video> <out.json>
"""
import json, subprocess, sys

src, video, out = sys.argv[1:4]
ws = json.load(open(src))
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                           capture_output=True, text=True).stdout.strip())
words = [{"text": w["w"], "start": w["s"], "end": w["e"], "type": "word"} for w in ws if w.get("w")]
json.dump({"text": " ".join(w["text"] for w in words), "audio_duration_secs": round(dur, 3), "words": words},
          open(out, "w"), indent=1)
print(f"{len(words)} words, {dur:.1f}s -> {out}")

"""Point ghost-editor at Gemini models a new free-tier key can use (2026-11-29).

gemini-2.5-flash is "no longer available to new users" (404) and the Pro / image models are outside the free tier
(429), so every text/vision call goes to gemini-3.5-flash (tested: answers in ~7 s). Re-run after reinstalling
ghost-editor:  python3 -I cloud/patches/ghost_gemini_models.py
"""
import os, re

S = os.path.expanduser("~/.claude/skills/ghost-editor")
MAP = {"gemini-2.5-flash-image": "gemini-2.5-flash-image",   # image generation: leave as is (needs a paid tier anyway)
       "gemini-2.5-flash": "gemini-3.5-flash", "gemini-2.5-pro": "gemini-3.5-flash"}
pat = re.compile(r"gemini-2\.5-flash-image|gemini-2\.5-flash(?![-\w])|gemini-2\.5-pro(?![-\w])")
n = 0
for root, dirs, files in os.walk(os.path.join(S, "scripts")):
    dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__")]
    for f in files:
        if not f.endswith((".py", ".mjs", ".js", ".sh")):
            continue
        p = os.path.join(root, f)
        s = open(p, encoding="utf-8", errors="ignore").read()
        t = pat.sub(lambda m: MAP[m.group(0)], s)
        if t != s:
            open(p, "w", encoding="utf-8").write(t)
            n += 1
print(f"ghost-editor: {n} file(s) now use gemini-3.5-flash")

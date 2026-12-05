"""Voice check: the rules from Nihar's voice.md (and his standing rules) that code can check, so they hold on every
piece without him having to catch them at review (2026-12-04: a newsletter went out without his "Nihar '<callback>'
Choudhari" sign-off, and published captions had "lakh", "highest-leverage" and "Action Webinar" with no ™).

    python3 -I tools/voice_lint.py <file> --kind newsletter|trial_reel|reel|carousel|story|short|long|slide

de.py runs this on every caption, newsletter and rendered slide before anything is uploaded, and refuses on an
error. Errors are rules with no exceptions; warnings are printed for the writer to look at.
Not checked here (needs judgement, so it stays in the writing passes): flow, his words, belief shift, plain words.
"""
import argparse
import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dizzy_profile import BRAIN as VAULT, OWNER  # noqa: E402  (Nihar's values unless this is a client install)

TRADEMARKS = os.path.join(VAULT, "Content Engine", "Knowledge Base", "trademarks.md")

AI_WORDS = ["delve", "unlock", "leverage", "leveraging", "harness", "seamless", "seamlessly", "robust", "elevate",
            "streamline", "tapestry", "realm", "foster", "supercharge", "game-changing", "game changer", "resonate",
            "pivotal", "crucial", "testament"]
PHRASES = ["in today's fast-paced world", "fast-paced world", "level up", "dive in", "dive into", "deep dive"]
HEDGES = ["i think", "in my opinion", "arguably"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U0001F900-\U0001F9FF]")
CALENDAR = OWNER.get("call_link") or ""
ENDING = OWNER.get("newsletter_ending") or ""
FIRST, LAST = OWNER.get("first_name") or "", OWNER.get("surname") or ""


def trademarks():
    try:
        lines = open(TRADEMARKS, encoding="utf-8").read().splitlines()
    except OSError:
        return []
    names = [l[2:].strip() for l in lines if l.startswith("- ") and l[2:].strip()]
    return sorted(names, key=len, reverse=True)  # longest first: "Launchpad Momentum" before "Launchpad"


def visible_text(s):
    """Slides are HTML: check what the reader sees, not the markup."""
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return html.unescape(s)


def _word(w):
    return re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)


def check_newsletter_end(text, err, warn, past_callbacks=()):
    lines = [l.strip() for l in text.strip().splitlines()]
    if not ENDING:  # a client with no fixed ending: only the call link is checked
        if CALENDAR and CALENDAR not in text:
            err.append(f"newsletter: the email must end with the call link ({CALENDAR})")
        return
    try:
        i = max(n for n, l in enumerate(lines) if l.rstrip(".") == ENDING.rstrip("."))
    except ValueError:
        err.append(f'newsletter: the ending is missing "{ENDING.rstrip(".")}." (then the sign-off line, then the PS)')
        return
    rest = [l for l in lines[i + 1:] if l]
    sig = rest[0] if rest else ""
    if OWNER.get("callback_signoff"):
        m = re.fullmatch(r'-?\s*' + re.escape(FIRST) + r'\s+["“”\'‘’]([^"“”\'‘’]+)["“”\'‘’]\s+' + re.escape(LAST), sig)
        if not m:
            err.append(f'newsletter: the line under "{ENDING.rstrip(".")}." must be the callback sign-off, '
                       f'{FIRST} "<2-4 words from this email\'s story>" {LAST}. Found: "{sig[:80]}"')
        else:
            cb = m.group(1).strip()
            n = len(cb.split())
            if not 2 <= n <= 4:
                err.append(f'newsletter: the callback "{cb}" should be 2-4 words pulled from this email\'s story')
            body = set(re.findall(r"[a-z0-9₹$']+", " ".join(lines[:i]).lower()))
            stop = {"the", "and", "for", "you", "your", "with", "that", "this", "but", "not", "was", "are", "his", "her"}
            if not any(w in body for w in re.findall(r"[a-z0-9₹$']+", cb.lower()) if len(w) >= 3 and w not in stop):
                warn.append(f'newsletter: the callback "{cb}" doesn\'t seem to come from this email\'s story '
                            f'(none of its words appear above it). It should call back to something in the email.')
            if cb.lower() in {c.lower() for c in past_callbacks}:
                err.append(f'newsletter: the callback "{cb}" was used before. Never reuse one.')
    ps = "\n".join(rest[1:])
    if not re.search(r"(?im)^P\.?\s?P?\.?S\.?", ps):
        err.append("newsletter: the PS block is missing under the sign-off "
                   "(PS. Whenever you're ready, here's how I can help you: … with the call link last)")
    elif CALENDAR and CALENDAR not in ps:
        err.append(f"newsletter: the PS block must end with the call link ({CALENDAR})")


def lint(text, kind, past_callbacks=()):
    err, warn = [], []
    low = text.lower()
    # spelling and marks
    for wrong in OWNER.get("wrong_surnames") or []:
        if re.search(re.escape(wrong), text, re.I):
            err.append(f'surname: write "{LAST}" (ends in {LAST[-1]}), never "{wrong}"')
    if "—" in text:
        err.append("em-dash (—): his copy never uses them. Rewrite with a full stop, a comma or a joining word")
    if re.search(r"\s–\s", text):
        err.append("en-dash used as a dash ( – ): rewrite with a full stop, a comma or a joining word")
    if EMOJI.search(text):
        err.append("emoji: his copy has none")
    # numbers
    inr = OWNER.get("money_rule") == "inr_with_usd"
    for w in ("lakh", "lakhs", "crore", "crores") if inr else ():
        if _word(w).search(text):
            err.append(f'"{w}": write the digits instead (₹100,000 ($1,000), not "1 lakh")')
    if inr and re.search(r"\b\d{1,2},\d{2},\d{3}\b", text):
        err.append("Indian comma grouping (5,00,000): use international grouping (500,000)")
    for m in re.finditer(r"₹\s?[\d,]+(?:\.\d+)?(?:\s?(?:k|K|L|Cr))?", text) if inr else ():
        after = text[m.end():m.end() + 4]
        if not re.match(r"\s?\(\$", after):
            err.append(f'money: "{m.group(0)}" needs its dollar value in brackets right after it, e.g. ₹30,000 ($300)')
    for w in ("hundred", "thousand", "million", "billion"):
        if _word(w).search(text):
            warn.append(f'"{w}": numbers go in digits (200, 750,000), not words')
    # banned words and patterns
    for w in AI_WORDS:
        for m in _word(w).finditer(text):
            err.append(f'banned AI-tell word "{m.group(0)}": use a concrete verb (build, ship, run, cut, install)')
    if re.search(r"high(?:est)?-leverage", low):
        err.append('banned AI-tell word "leverage" (in "high-leverage"): say what it does, e.g. "the one thing that moves the most"')
    for p in PHRASES:
        if p in low:
            err.append(f'banned phrase "{p}"')
    for h in HEDGES:
        if _word(h).search(text):
            err.append(f'opinion hedge "{h}": say the thing he believes')
    first = text.strip().split("\n", 1)[0].lower()
    if re.match(r"(ever wondered|have you ever|did you know)", first):
        err.append("rhetorical question opener: open on the scene or the point instead")
    if re.search(r"\bNot [^.!?\n]{1,40}\. Not [^.!?\n]{1,40}\. But\b", text):
        err.append('staccato triple "Not X. Not Y. But Z.": banned, say the thing')
    for m in re.finditer(r"(?i)\b(it'?s|it is|this is|that'?s)\s+not\s+[^.!?\n]{1,50}[,;:]\s*(it'?s|it is|this is|that'?s)\b", text):
        warn.append(f'possible "it\'s not X, it\'s Y" reframe: "{m.group(0)[:70]}". Fine only as two full parallel sentences.')
    fillers = len(re.findall(r"(?i)\b(just|simply|basically)\b", text))
    if fillers > 3:
        warn.append(f'{fillers}× "just/simply/basically": cut the ones that are filler')
    # trademarks
    for name in trademarks():
        for m in re.finditer(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", text):
            nxt = text[m.end():m.end() + 1]
            longer = any(o != name and o.startswith(name) and text[m.start():].startswith(o) for o in trademarks())
            if nxt != "™" and not longer:
                err.append(f'"{name}" needs ™ every time it appears ({name}™)')
    if kind == "newsletter":
        check_newsletter_end(text, err, warn, past_callbacks)
    # de-duplicate, keep order
    return list(dict.fromkeys(err)), list(dict.fromkeys(warn))


def report(err, warn, what="this piece"):
    for w in warn:
        print(f"  voice warning: {w}", file=sys.stderr)
    if err:
        msg = "\n".join(f"  - {e}" for e in err)
        return f"VOICE CHECK FAILED for {what} (fix and run again; these rules have no exceptions):\n{msg}"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file")
    ap.add_argument("--kind", default="reel")
    a = ap.parse_args()
    text = open(a.file, encoding="utf-8").read()
    if a.file.endswith((".html", ".htm")):
        text = visible_text(text)
    err, warn = lint(text, a.kind)
    msg = report(err, warn, a.file)
    if msg:
        sys.exit(msg)
    print("VOICE OK" + (f" ({len(warn)} warning(s))" if warn else ""))


if __name__ == "__main__":
    main()

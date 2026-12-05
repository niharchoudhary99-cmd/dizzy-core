"""Does the cut still tell the same story? Run after polish.py, before rendering (every reel and long video).

  python3 -I tools/cuts/story_check.py <plan.json> [--variant A] [--json out.json]

Reads the plan's source transcript (plan["words"], source timeline) and its keep-ranges (hook + body), and prints
the finished script with a ✂ mark at every cut and what that cut removed. It flags, for the brain to judge:
  MID-SENTENCE  a cut that joins two half-sentences (the kept part before it doesn't end a sentence and the part
                after starts mid-thought), the classic "sentence cut midway" Nihar complained about (2026-11-28)
  DANGLING      a kept line that opens with a reference word (this, that, it, they, so, because, which...) right
                after a cut: check the thing it points at survived the cut
  LOST-POINT    a cut longer than ~3 s that removed a line with a number, a named thing or a "the key / the
                reason / the truth is" line: make sure that wasn't the point
  REPEAT        the same 4-word run kept twice (a retake whose first attempt survived)
  NO-PAYOFF     the hook's main words never come back in the body (the hook promised something the cut dropped)
Nothing is changed. Fix the ranges, polish again, run again until it prints STORY OK, or say why a flag is fine.
"""
import json, re, sys

REF = {"this", "that", "these", "those", "it", "its", "they", "them", "he", "she", "so", "because", "which",
       "and", "but", "then", "also", "there", "here", "such"}
POINT = re.compile(r"(\d|₹|percent|lakh|crore|the (key|reason|truth|secret|problem|point|thing)|here'?s (why|how|what)|"
                   r"most people|nobody|never|always|the (first|second|third|last) )", re.I)
STOP = {"the", "a", "an", "to", "of", "and", "in", "is", "it", "you", "your", "i", "my", "that", "this", "for", "on",
        "are", "be", "was", "with", "so", "but", "if", "or", "at", "we", "do", "not", "have", "just", "what", "how"}
FILLER = {"um", "uh", "like", "so", "basically", "actually", "okay", "ok", "yeah", "right", "you", "know", "i", "mean",
          "from", "the", "a", "and"}
END = re.compile(r"[.!?…]['\"”’)]*$")


def norm(w):
    return re.sub(r"[^a-z0-9₹']", "", w.lower())


def words_in(ws, a, b):
    return [w for w in ws if w["s"] >= a - 0.05 and w["e"] <= b + 0.05]


def ranges(plan, vname):
    v = next((x for x in plan["variants"] if x.get("name") == vname), plan["variants"][0]) if plan.get("variants") else {}
    hk = v.get("hook") or []
    hook = [list(r) for r in (hk if hk and isinstance(hk[0], list) else ([hk] if hk else []))]
    return hook, [list(r) for r in plan["body"]], v.get("name", "A")


def check(plan, vname=None):
    ws = [w for w in json.load(open(plan["words"])) if w.get("w")]
    hook, body, name = ranges(plan, vname)
    keep = hook + body
    flags, lines = [], []
    kept_text = []
    for i, (a, b) in enumerate(keep):
        seg = words_in(ws, a, b)
        txt = " ".join(w["w"] for w in seg)
        kept_text.append(txt)
        if i == len(hook) and hook:
            lines.append("── body ──")
        lines.append(f"[{a:7.2f}-{b:7.2f}] {txt}")
        if i + 1 < len(keep):
            na = keep[i + 1][0]
            gone = [w for w in ws if w["s"] >= b - 0.02 and w["e"] <= na + 0.02 and w["s"] < na]
            gone_txt = " ".join(w["w"] for w in gone)
            nxt = words_in(ws, na, keep[i + 1][1])
            if gone or na - b > 0.05:
                lines.append(f"   ✂ {na - b:.1f}s removed: {gone_txt[:160] or '(silence)'}")
            if not seg or not nxt:
                continue
            last, first = seg[-1]["w"], nxt[0]["w"]
            if i + 1 == len(hook):  # hook → body join is a designed jump; only check the body opens cleanly
                if norm(first) in REF - {"and", "but", "so"}:
                    flags.append(f"DANGLING  body opens with '{first}' right after the hook (at {na:.2f}): does it point at anything?")
                continue
            filler_trim = len(gone) <= 2 and all(norm(w["w"]) in FILLER or len(norm(w["w"])) <= 4 for w in gone)
            if gone and not filler_trim and not END.search(last) and first[:1].islower() and norm(first) not in {"i"}:
                flags.append(f"MID-SENTENCE  ...{' '.join(w['w'] for w in seg[-4:])} ✂ {' '.join(w['w'] for w in nxt[:4])}... "
                             f"(cut {b:.2f}-{na:.2f}): the join reads as one broken sentence")
            if gone and norm(first) in REF:
                flags.append(f"DANGLING  '{' '.join(w['w'] for w in nxt[:6])}' follows a cut of \"{gone_txt[:90]}\" "
                             f"(at {na:.2f}): is what '{first}' refers to still in the cut?")
            if na - b > 3 and POINT.search(gone_txt):
                flags.append(f"LOST-POINT  {na - b:.1f}s cut at {b:.2f} removed \"{gone_txt[:140]}\": was that the point?")
    # repeats across kept text (a retake's first attempt kept)
    toks = [norm(w) for t in kept_text for w in t.split() if norm(w)]
    seen = {}
    for j in range(len(toks) - 3):
        g = " ".join(toks[j:j + 4])
        if g in seen and j - seen[g] > 4 and not set(g.split()) <= STOP:
            flags.append(f"REPEAT  \"{g}\" is said twice in the kept cut: a retake's first attempt may have survived")
            break
        seen.setdefault(g, j)
    if hook:
        hk = {norm(w) for t in kept_text[:len(hook)] for w in t.split()} - STOP
        hk = {w for w in hk if len(w) > 3}
        bd = {norm(w) for t in kept_text[len(hook):] for w in t.split()}
        if hk and not hk & bd:
            flags.append(f"NO-PAYOFF  none of the hook's words ({', '.join(sorted(hk)[:8])}) come back in the body: "
                         "does the body still deliver what the hook promised?")
    total = sum(b - a for a, b in keep)
    return {"variant": name, "seconds": round(total, 1), "script": lines, "flags": flags}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    a = sys.argv[1:]
    plan = json.load(open(a[0]))
    r = check(plan, a[a.index("--variant") + 1] if "--variant" in a else None)
    print(f"Variant {r['variant']} · {r['seconds']} s kept\n")
    print("\n".join(r["script"]))
    print()
    print("\n".join("⚠ " + f for f in r["flags"]) if r["flags"] else "STORY OK: no broken joins, dangling references, lost points or repeats")
    if "--json" in a:
        json.dump(r, open(a[a.index("--json") + 1], "w"), indent=1, ensure_ascii=False)

"""Tighten a rough edit plan into a render-ready plan.json.

  python3 tools/tighten_plan.py draft.json plan.json [--gap 0.45] [--pad-in 0.08] [--pad-out 0.14]

draft.json is a normal editor.py plan whose hook/body ranges are rough (whole sentences you chose to keep).
For every range this:
  - splits it at silences longer than --gap that fall BETWEEN two Whisper words (never inside a word),
  - trims leading/trailing silence to the first/last word (+ small pads),
  - clamps a stretched range-final word (Whisper smears a sentence-final word over the pause: > 0.8 s -> start + 0.45),
  - writes <plan dir>/words.plan.json where each kept word is clamped inside its range, so captions never
    duplicate or drop edge words, and points the plan's "words" at it.
Ranges of different variants/body are handled independently.
"""
import json, os, sys


def opt(name, default):
    return float(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


GAP, PIN, POUT = opt("--gap", 0.45), opt("--pad-in", 0.08), opt("--pad-out", 0.14)


def wend(w):
    return w["s"] + 0.45 if w["e"] - w["s"] > 0.8 else w["e"]


def tighten(rng, words):
    a, b = rng
    inside = [w for w in words if (w["s"] + min(wend(w), w["e"])) / 2 >= a and (w["s"] + min(wend(w), w["e"])) / 2 <= b]
    if not inside:
        return [], []
    groups, cur = [], [inside[0]]
    for w in inside[1:]:
        if w["s"] - cur[-1]["e"] > GAP:
            groups.append(cur); cur = [w]
        else:
            cur.append(w)
    groups.append(cur)
    out, kept = [], []
    for g in groups:
        s = max(a, g[0]["s"] - PIN) if g is groups[0] else g[0]["s"] - PIN
        e = min(b, wend(g[-1]) + POUT) if g is groups[-1] else g[-1]["e"] + POUT
        if out and s < out[-1][1]:
            s = out[-1][1]
        out.append([round(s, 3), round(e, 3)])
        for w in g:
            kept.append({"w": w["w"], "s": round(max(s, w["s"]), 3), "e": round(min(e, w["e"]), 3)})
    return out, kept


def main():
    src, dst = sys.argv[1], sys.argv[2]
    plan = json.load(open(src))
    words = json.load(open(plan["words"]))
    kept_all = {}

    def do(ranges):
        res = []
        for r in ranges:
            rs, kept = tighten(r, words)
            res += rs
            for w in kept:
                kept_all[(w["w"], w["s"])] = w
        return res

    plan["body"] = do(plan["body"])
    for v in plan["variants"]:
        hk = v.get("hook") or []
        if hk:
            v["hook"] = do(hk if isinstance(hk[0], list) else [hk])
    wp = os.path.join(os.path.dirname(os.path.abspath(dst)), "words.plan.json")
    json.dump(sorted(kept_all.values(), key=lambda w: w["s"]), open(wp, "w"), indent=0)
    plan["words"] = wp
    json.dump(plan, open(dst, "w"), indent=1)
    tot = sum(b - a for a, b in plan["body"])
    print(f"body {len(plan['body'])} ranges, {tot:.1f}s; " + ", ".join(
        f"{v['name']} hook {sum(b - a for a, b in (v.get('hook') or [])):.1f}s" for v in plan["variants"]) + f" -> {dst}")


if __name__ == "__main__":
    main()

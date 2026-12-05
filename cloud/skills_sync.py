"""Copy Nihar's content and video skills from the Mac into the Dizzy repo, so cloud runs have them too.

Run by cloud/mac-sync.sh (at most hourly). Every skill in ~/.claude/skills goes, except the ones listed in
cloud/skills.json "exclude" (coding tools, things that need the Mac, a browser or a login). Every installed Claude Code
plugin's skills go too (~/.claude/plugins/installed_plugins.json, current version), unless the plugin matches
"plugin_exclude", so a plugin installed later syncs on its own. Only skills travel: a plugin's MCP servers, hooks and
agents stay on the Mac. A ~/.claude/skills skill wins over a plugin skill with the same name. A new or changed skill is committed and pushed. A brand-new
one also gets one Telegram line, and cloud/skills.md (name + what it's for) is rewritten. Dizzy reads that list every run.

Safety: a skill is skipped (and named in the log) if a file looks like it holds a token or key. Files over 20 MB,
node_modules, .git and symlinks that leave the skill folder are never copied. The repo is private.

  python3 -I cloud/skills_sync.py [--dry-run]
"""
import fnmatch, glob, hashlib, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEST = os.path.join(ROOT, ".claude", "skills")
CFG = json.load(open(os.path.join(HERE, "skills.json")))
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{24,}|sk-ant-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
                    r"|AKIA[0-9A-Z]{16}|EAA[A-Za-z0-9]{60,}|xox[bp]-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{35}"
                    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
MAX = 20 * 1024 * 1024
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", ".DS_Store"}
SKIP_PATHS = CFG.get("skip_paths", [])   # "<skill>/<path>": big downloadable kits the cloud fetches itself


def skipped_path(root, path, name):
    """True for anything never synced: junk dirs, big files, .env files (a skill's local keys), skip_paths."""
    base = os.path.basename(path)
    if base in SKIP_DIRS or base == ".env" or base.startswith(".env."):
        return True
    rel = name + "/" + os.path.relpath(path, root)
    if any(rel == sp or rel.startswith(sp.rstrip("/") + "/") for sp in SKIP_PATHS):
        return True
    return os.path.isfile(path) and os.path.getsize(path) > MAX


def plugin_skill_dirs():
    """Skill folders of every installed plugin (its current version), minus skills.json "plugin_exclude"."""
    try:
        inst = json.load(open(os.path.expanduser("~/.claude/plugins/installed_plugins.json"))).get("plugins", {})
    except (OSError, ValueError):
        return []
    dirs = []
    for key, entries in sorted(inst.items()):  # key = "name@marketplace"
        if not entries or any(fnmatch.fnmatch(key, p) for p in CFG.get("plugin_exclude", [])):
            continue
        dirs += sorted(glob.glob(os.path.join(entries[-1].get("installPath", "/nonexistent"), "skills", "*", "")))
    return dirs


def sources():
    out = {}
    for d in sorted(glob.glob(os.path.expanduser("~/.claude/skills/*/"))):
        out[os.path.basename(d.rstrip("/"))] = d
    for d in plugin_skill_dirs():
        out.setdefault(os.path.basename(d.rstrip("/")), d)  # a plain skill of the same name wins
    return {n: d for n, d in out.items()
            if os.path.exists(os.path.join(d, "SKILL.md")) and not any(fnmatch.fnmatch(n, p) for p in CFG["exclude"])}


def unsafe(src, name):
    for root, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if not skipped_path(src, os.path.join(root, x), name)]
        for f in files:
            p = os.path.join(root, f)
            if os.path.islink(p) or skipped_path(src, p, name):
                continue
            try:
                if SECRET.search(open(p, errors="ignore").read()):
                    return os.path.relpath(p, src)
            except OSError:
                pass
    return None


def copy(src, dst, name):
    real = os.path.realpath(src)
    ignore = lambda d, names: [n for n in names if skipped_path(src, os.path.join(d, n), name)
                               or (os.path.islink(os.path.join(d, n))
                                   and not os.path.realpath(os.path.join(d, n)).startswith(real))]
    tmp = dst + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, symlinks=False, ignore=ignore)
    shutil.rmtree(dst, ignore_errors=True)
    os.rename(tmp, dst)


def signature(path, name, root=None):
    """Content fingerprint of what would be synced (same skip rules), to tell whether a skill changed."""
    root = root or path
    h = hashlib.sha1()
    for r, dirs, files in os.walk(path):  # prune in place (a sorted() walk can't prune: __pycache__ crept in)
        dirs[:] = sorted(x for x in dirs if not skipped_path(root, os.path.join(r, x), name))
        for f in sorted(files):
            p = os.path.join(r, f)
            if skipped_path(root, p, name) or (os.path.islink(p) and not os.path.exists(p)):
                continue
            h.update(os.path.relpath(p, root).encode())
            h.update(open(p, "rb").read())
    return h.hexdigest()


def describe(path):
    txt = open(os.path.join(path, "SKILL.md"), errors="ignore").read()
    m = re.search(r"^description:\s*(.+?)$", txt, re.M)
    d = (m.group(1) if m else "").strip().strip('"')
    return re.sub(r"\s+", " ", d)[:300]


def main(dry=False):
    os.makedirs(DEST, exist_ok=True)
    src = sources()
    have = {n for n in os.listdir(DEST) if os.path.isdir(os.path.join(DEST, n))}
    added, updated, skipped = [], [], []
    for name, path in src.items():
        bad = unsafe(path, name)
        if bad:
            skipped.append(f"{name} ({bad} looks like it holds a key)")
            continue
        dst = os.path.join(DEST, name)
        same = os.path.isdir(dst) and signature(path, name) == signature(dst, name)
        if same:
            continue
        (updated if name in have else added).append(name)
        if not dry:
            copy(path, dst, name)
    gone = sorted(have - set(src) - set(CFG.get("repo_only", [])))
    for name in gone:  # uninstalled on the Mac (or now excluded): remove from Dizzy too
        if not dry:
            shutil.rmtree(os.path.join(DEST, name), ignore_errors=True)
    lines = ["# Skills Dizzy can use in the cloud", "",
             "Synced from Nihar's Mac by cloud/skills_sync.py. Each one is in ~/.claude/skills/<name>/SKILL.md on the run.",
             "Use a skill whenever the job fits its description: read its SKILL.md first and follow it, adapted to his",
             "brand and Dizzy's rules (brain_prompt.md wins where they clash). Skills listed under \"Skill map\" in",
             "brain_prompt.md have a set place in the pipeline. Anything else here is yours to use when it fits.", ""]
    for name in sorted(set(src) | set(CFG.get("repo_only", [])) - {s.split(" ")[0] for s in skipped}):
        p = os.path.join(DEST, name) if os.path.isdir(os.path.join(DEST, name)) else src.get(name)
        if p and os.path.exists(os.path.join(p, "SKILL.md")):
            lines.append(f"- **{name}**: {describe(p)}")
    if not dry:
        open(os.path.join(HERE, "skills.md"), "w").write("\n".join(lines) + "\n")
    print(f"skills: {len(added)} new {added}, {len(updated)} updated {updated}, {len(gone)} removed {gone}"
          + (f", SKIPPED {skipped}" if skipped else ""))
    return added, updated, gone, skipped


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    added, updated, gone, skipped = main(dry)
    if dry or not (added or updated or gone):
        sys.exit(0)
    os.chdir(ROOT)
    subprocess.run(["git", "add", "-A", ".claude/skills", "cloud/skills.md"], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode != 0:
        msg = "Skills sync: " + ", ".join(filter(None, [f"new {', '.join(added)}" if added else "",
                                                       f"updated {', '.join(updated)}" if updated else "",
                                                       f"removed {', '.join(gone)}" if gone else ""]))
        subprocess.run(["git", "commit", "-q", "-m", msg[:300]], check=True)
    if added or skipped:
        sys.path.insert(0, ROOT)
        import tg  # noqa: E402
        txt = []
        if added:
            txt.append("🧰 New skill" + ("s" if len(added) > 1 else "") + " for Dizzy (live from the next cloud run): " + ", ".join(added))
        if skipped:
            txt.append("⚠️ Not synced to Dizzy (looks like it holds a key, so it stays on your Mac): " + "; ".join(skipped))
        tg.send_text("\n".join(txt))

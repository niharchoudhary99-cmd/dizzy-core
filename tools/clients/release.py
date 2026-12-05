"""Ship Dizzy to every Launchpad™ client: build the client core from this repo and push it to dizzy-core.

    python3 -I tools/clients/release.py build <folder>     build the client core into an empty folder (look before shipping)
    python3 -I tools/clients/release.py ship [--dry-run]   build it and push it to the dizzy-core repo (client/ship.json)

Every client's cloud run starts by fetching dizzy-core's main (client/template/start.sh), so a push here reaches all
of them at their next run, and their backend redeploys itself when the release changed it (backend.py ensure).
What ships: every file git tracks here, minus client/ship.json's "never" and "hold_for_licence" lists. The build
refuses to ship if any file looks like it carries a token.
"""
import argparse, fnmatch, json, os, re, shutil, subprocess, sys, tempfile, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHIP = json.load(open(os.path.join(ROOT, "client", "ship.json")))
TOKEN = re.compile(r"(sk-ant-[A-Za-z0-9_-]{20,}|EAA[A-Za-z0-9]{40,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
                   r"sbp_[a-f0-9]{30,}|xox[bp]-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{30,}|\b\d{8,10}:AA[A-Za-z0-9_-]{30,})")


def git(*a, cwd=ROOT, **kw):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True, **kw).stdout


def files():
    out = []
    left = SHIP["never"] + [p for p in SHIP["hold_for_licence"] if p not in SHIP.get("cleared", [])]
    for f in git("ls-files", "-z").split("\0"):
        if f and not any(fnmatch.fnmatch(f, p) for p in left) and os.path.isfile(os.path.join(ROOT, f)):
            out.append(f)
    return out


def build(dest):
    if os.path.exists(dest) and [x for x in os.listdir(dest) if x != ".git"]:
        sys.exit(f"{dest} is not empty")
    fs, leaks = files(), []
    for f in fs:
        src = os.path.join(ROOT, f)
        if os.path.getsize(src) < 5_000_000:
            try:
                if TOKEN.search(open(src, encoding="utf-8", errors="ignore").read()):
                    leaks.append(f)
            except OSError:
                pass
    if leaks:
        sys.exit("refusing to ship: these files look like they carry a token: " + ", ".join(leaks))
    for f in fs:
        os.makedirs(os.path.dirname(os.path.join(dest, f)) or dest, exist_ok=True)
        shutil.copy2(os.path.join(ROOT, f), os.path.join(dest, f))
    if not os.path.exists(os.path.join(dest, "CLAUDE.md")):  # what Claude reads when a client opens this folder
        open(os.path.join(dest, "CLAUDE.md"), "w").write(
            "# Dizzy (client copy)\n\nWhen the person asks to set up Dizzy, or setup isn't finished "
            "(`python3 -I tools/clients/setup.py check`), follow `client/SETUP.md` step by step with them. "
            "Never print keys or anything under ~/.config/distribution-engine.\n")
    write_readme(dest)
    sys.path.insert(0, os.path.join(ROOT, "tools", "clients"))
    import backend  # noqa: E402  (fingerprint only; no network)
    rel = {"core_commit": git("rev-parse", "--short", "HEAD").strip(), "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "backend": backend.fingerprint(), "files": len(fs)}
    json.dump(rel, open(os.path.join(dest, "RELEASE.json"), "w"), indent=2)
    return rel


def write_readme(dest):
    """The repo's front page: what Dizzy is, how to start, and credit to every skill's creator."""
    sk = os.path.join(dest, ".claude", "skills")
    rows = []
    for d in sorted(os.listdir(sk)) if os.path.isdir(sk) else []:
        who = ""
        for f in ("LICENSE", "LICENSE.md", "SKILL.md"):
            fp = os.path.join(sk, d, f)
            if os.path.exists(fp):
                txt = open(fp, encoding="utf-8", errors="ignore").read(4000)
                m = re.search(r"Copyright \(c\) \d{4} ([^\n]+)", txt) or re.search(r"(?im)^author:\s*(.+)$", txt)
                if m:
                    who = m.group(1).strip(); break
        rows.append(f"| {d} | {who or 'see its folder'} |")
    open(os.path.join(dest, "README.md"), "w", encoding="utf-8").write(
        "# Dizzy\n\nYour content team in Telegram, for Launchpad™ clients. You record, Dizzy edits, writes and schedules, "
        "you tap Approve, it posts through your CoolMerry Social Planner.\n\n"
        "**Start:** download this repo (Code → Download ZIP), unzip it into Documents, open the Claude desktop app → Code → "
        "this folder, and type `set up Dizzy`. Claude walks you through it (client/SETUP.md).\n\n"
        "Every client's Dizzy fetches the latest version of this repo on each run, so improvements arrive by themselves.\n\n"
        "## Credits\n\nDizzy uses these skills, made and shared by their creators. Each one stays theirs, under its own "
        "licence in its folder.\n\n| Skill | Creator |\n|---|---|\n" + "\n".join(rows) + "\n")


def cmd_build(a):
    print(json.dumps(build(os.path.abspath(a.folder))))


def cmd_ship(a):
    if git("status", "--porcelain").strip():
        sys.exit("commit your changes first: a release is built from what git tracks")
    with tempfile.TemporaryDirectory() as tmp:
        repo = os.path.join(tmp, "core")
        subprocess.run(["git", "clone", "-q", "--depth", "1", SHIP["core_repo"], repo], check=True)
        for x in os.listdir(repo):
            if x != ".git":
                p = os.path.join(repo, x)
                shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
        rel = build(repo)
        git("add", "-A", cwd=repo)
        if not git("status", "--porcelain", cwd=repo).strip():
            print("nothing new to ship"); return
        git("commit", "-q", "-m", f"Dizzy release {rel['core_commit']} ({rel['built'][:10]})", cwd=repo)
        if a.dry_run:
            print("dry run, not pushed:", json.dumps(rel)); return
        git("push", "-q", "origin", "HEAD:main", cwd=repo)
        print("shipped to every client:", json.dumps(rel))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build"); b.add_argument("folder"); b.set_defaults(f=cmd_build)
    s = sp.add_parser("ship"); s.add_argument("--dry-run", action="store_true"); s.set_defaults(f=cmd_ship)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()

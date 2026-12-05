"""One place that knows how to screenshot HTML -> PNG without touching Nihar's Chrome.

Uses the standalone chrome-headless-shell that HyperFrames installs (no app bundle: no Dock icon, no windows,
no auto-updater) with a throwaway profile folder, so it never reads Chrome's own data. Falls back to
Playwright's copy. Never falls back to the Google Chrome app.
"""
import glob, os, re, shutil, subprocess, tempfile


def _version(p):
    m = re.search(r"mac_arm-([\d.]+)|chromium_headless_shell-(\d+)", p)
    v = (m.group(1) or m.group(2)) if m else "0"
    return tuple(int(x) for x in v.split("."))


def binary():
    found = []
    for plat in ("mac-arm64", "linux64"):  # Mac today; Linux for cloud runs
        found += glob.glob(os.path.expanduser(f"~/.cache/hyperframes/chrome/chrome-headless-shell/*/chrome-headless-shell-{plat}/chrome-headless-shell"))
        found += glob.glob(os.path.expanduser(f"~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-{plat}/chrome-headless-shell"))
        found += glob.glob(os.path.expanduser(f"~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-{plat}/chrome-headless-shell"))
    if found:
        return sorted(found, key=_version)[-1]
    # Linux servers only: a Chrome with no Dock to bounce (never used on the Mac)
    if os.uname().sysname == "Linux":
        for p in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium"):
            if p and os.path.exists(p):
                return p
    raise RuntimeError("no chrome-headless-shell found; run `npx hyperframes doctor` once to install it")


def screenshot(html_path, png_path, w, h, transparent=False):
    profile = tempfile.mkdtemp(prefix="de-shell-")
    try:
        cmd = [binary(), "--disable-gpu", "--hide-scrollbars", f"--window-size={w},{h}", f"--user-data-dir={profile}",
               "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--mute-audio",
               f"--screenshot={png_path}", "file://" + os.path.abspath(html_path)]
        if transparent:
            cmd.insert(1, "--default-background-color=00000000")
        if "chrome-headless-shell" not in cmd[0]:  # full Chrome on a Linux server: needs explicit headless mode
            cmd[1:1] = ["--headless=new", "--no-sandbox"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if not os.path.exists(png_path):
            raise RuntimeError(f"screenshot failed: {r.stderr[-400:]}")
        return png_path
    finally:
        shutil.rmtree(profile, ignore_errors=True)

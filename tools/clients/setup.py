"""Set up Dizzy for a Launchpad™ client, on the client's own computer, one step at a time (client/SETUP.md drives it).

Every key is read from the clipboard (the client copies it, then says "done"), saved to a private file and wiped from
the clipboard. No key is ever typed into a chat or printed.

    python3 -I tools/clients/setup.py init --first-name A --surname B --handle @insta [--call-link URL] [--business X]
    python3 -I tools/clients/setup.py key <name>        save the copied key: telegram | supabase | coolmerry | r2-secret
    python3 -I tools/clients/setup.py telegram          find the client's chat with their bot (they send it "hi" first)
    python3 -I tools/clients/setup.py r2 --account <id> --key-id <access key id> --bucket <name>
    python3 -I tools/clients/setup.py coolmerry --location <sub-account id>
    python3 -I tools/clients/setup.py google <downloaded client_secret.json>
    python3 -I tools/clients/setup.py drive             sign in to Google Drive and create the Dizzy folders
    python3 -I tools/clients/setup.py finish            push the keys to their backend, connect the bot, write cloud.env
    python3 -I tools/clients/setup.py check             what's done and what's left
"""
import argparse, json, os, re, shutil, subprocess, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG_DIR = os.path.expanduser("~/.config/distribution-engine")
BRAIN = os.path.expanduser("~/Documents/Dizzy Brain")
OUT = os.path.expanduser("~/Documents/Dizzy Setup")   # what the client copies into claude.ai (never secrets in chat)
KEYS = {  # name -> (file, check, what it looks like)
    "telegram": ("telegram_token", re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{30,}$"), "the token BotFather sent (numbers:letters)"),
    "supabase": ("supabase_pat", re.compile(r"^sbp_[A-Za-z0-9]{30,}$"), "a Supabase access token (starts with sbp_)"),
    "coolmerry": ("ghl_token", re.compile(r"^pit-[A-Za-z0-9-]{20,}$"), "a CoolMerry private integration key (starts with pit-)"),
    "r2-secret": ("r2_secret", re.compile(r"^[A-Za-z0-9]{40,80}$"), "the R2 Secret Access Key"),
    "routine": ("routine_token", re.compile(r"^sk-ant-[A-Za-z0-9_-]{20,}$"), "the routine's API token (starts with sk-ant-)"),
}


def cfg():
    p = os.path.join(CFG_DIR, "config.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def save_cfg(**kw):
    os.makedirs(CFG_DIR, mode=0o700, exist_ok=True)
    p = os.path.join(CFG_DIR, "config.json")
    json.dump(cfg() | kw, open(p, "w"), indent=2)
    os.chmod(p, 0o600)


def private(name, value):
    os.makedirs(CFG_DIR, mode=0o700, exist_ok=True)
    p = os.path.join(CFG_DIR, name)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value)
    return p


def clipboard():
    if sys.platform == "darwin":
        return subprocess.run(["pbpaste"], capture_output=True, text=True).stdout
    if os.name == "nt":
        return subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], capture_output=True, text=True).stdout
    return subprocess.run(["xclip", "-o", "-selection", "clipboard"], capture_output=True, text=True).stdout


def clear_clipboard():
    try:
        if sys.platform == "darwin":
            subprocess.run(["pbcopy"], input="", text=True)
        elif os.name == "nt":
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ' '"])
    except OSError:
        pass


def run(*cmd):
    r = subprocess.run([sys.executable, "-I", *cmd], cwd=ROOT)
    if r.returncode:
        sys.exit(f"step failed: {' '.join(cmd[:2])}")


def cmd_init(a):
    if os.path.exists(os.path.join(CFG_DIR, "config.json")) and not cfg().get("client"):
        sys.exit("this computer already runs a Dizzy that isn't a client install; refusing to change it")
    if not os.path.exists(BRAIN):
        shutil.copytree(os.path.join(ROOT, "client", "template"), BRAIN)
        subprocess.run(["git", "init", "-q", "-b", "main", BRAIN], check=True)
    cj = os.path.join(BRAIN, "client.json")
    c = json.load(open(cj))
    o = c["owner"]
    o.update({k: v for k, v in {"first_name": a.first_name, "surname": a.surname, "business": a.business,
                                 "instagram_handle": (a.handle or "").lstrip("@") or None,
                                 "call_link": a.call_link}.items() if v})
    json.dump(c, open(cj, "w"), indent=2)
    # the state/ and library/ folders the code expects next to it live in the brain (as on the cloud)
    for d in ("state", "library"):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p) and not os.path.islink(p) and not os.listdir(p):
            os.rmdir(p)
        if os.path.islink(p) or not os.path.exists(p):
            if os.path.islink(p):
                os.remove(p)
            os.symlink(os.path.join(BRAIN, d), p)
        elif os.path.isdir(p):
            sys.exit(f"{p} is a real folder (Nihar's own install?): a client install keeps it in the brain")
    save_cfg(client=True, brain="~/Documents/Dizzy Brain", publisher=a.publisher,
             instagram_handle=o.get("instagram_handle") or "")
    os.makedirs(OUT, exist_ok=True)
    print(f"Dizzy Brain ready at {BRAIN}; settings saved. Next: the Telegram bot.")


def cmd_key(a):
    if a.name not in KEYS:
        sys.exit(f"unknown key {a.name}; one of: {', '.join(KEYS)}")
    fname, ok, what = KEYS[a.name]
    v = clipboard().strip()
    if not ok.match(v):
        sys.exit(f"The clipboard doesn't hold {what}. Copy it again (only the key, nothing around it) and retry.")
    private(fname, v)
    clear_clipboard()
    print(f"saved {a.name} key (not shown) and cleared the clipboard")


def tg(method, **q):
    tok = open(os.path.join(CFG_DIR, "telegram_token")).read().strip()
    url = f"https://api.telegram.org/bot{tok}/{method}" + ("?" + urllib.parse.urlencode(q) if q else "")
    return json.loads(urllib.request.urlopen(url, timeout=30).read())


def cmd_telegram(a):
    me = tg("getMe").get("result", {})
    tg("deleteWebhook")  # so the "hi" can be read here; finish sets the webhook again
    ups = tg("getUpdates").get("result", [])
    chats = [u["message"]["chat"] for u in ups if u.get("message", {}).get("chat", {}).get("type") == "private"]
    if not chats:
        sys.exit(f"No message yet. Open Telegram, find @{me.get('username')}, press Start or send \"hi\", then run this again.")
    chat = chats[-1]
    save_cfg(telegram_chat_id=str(chat["id"]))
    tg("sendMessage", chat_id=chat["id"], text="Hi, I'm Dizzy. I'm connected to you now. Setup will finish in a few steps.")
    print(f"connected to @{me.get('username')} for {chat.get('first_name', 'you')} (a hello was sent there)")


def cmd_r2(a):
    secret_path = os.path.join(CFG_DIR, "r2_secret")
    if not os.path.exists(secret_path):
        sys.exit("save the R2 Secret Access Key first: copy it, then `setup.py key r2-secret`")
    r2 = {"account_id": a.account, "access_key_id": a.key_id, "secret_access_key": open(secret_path).read().strip(),
          "bucket": a.bucket}
    private("r2.json", json.dumps(r2))
    os.remove(secret_path)
    sys.path.insert(0, ROOT)
    import importlib
    r2mod = importlib.import_module("r2")
    test = "setup-check.txt"
    req = urllib.request.Request(r2mod.presign("PUT", test, 600), data=b"ok", method="PUT")
    urllib.request.urlopen(req, timeout=30).read()
    urllib.request.urlopen(urllib.request.Request(r2mod.presign("DELETE", test, 600), method="DELETE"), timeout=30).read()
    print("R2 storage works (a test file was written and removed)")


def ghl_call(tok, path, version="2021-07-28"):
    req = urllib.request.Request("https://services.leadconnectorhq.com" + path, headers={
        "Authorization": f"Bearer {tok}", "Version": version, "Accept": "application/json", "User-Agent": "dizzy-setup/1.0"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def cmd_coolmerry(a):
    tok = open(os.path.join(CFG_DIR, "ghl_token")).read().strip()
    loc = ghl_call(tok, f"/locations/{a.location}").get("location", {})
    owner = (loc.get("email") or "").lower()
    users = ghl_call(tok, f"/users/?locationId={a.location}").get("users", [])
    me = next((u for u in users if (u.get("email") or "").lower() == owner), users[0] if users else None)
    if not me:
        sys.exit("no user found in this CoolMerry sub-account")
    accts = ghl_call(tok, f"/social-media-posting/{a.location}/accounts", "v3")
    lst = (accts.get("results") or {}).get("accounts") or accts.get("accounts") or []
    social = {}
    for p in ("instagram", "youtube"):
        live = [x for x in lst if str(x.get("platform", "")).lower() == p and not x.get("isExpired")]
        if live:
            social[p] = live[0]["id"]
    s = {"location_id": a.location, "user_id": me["id"],
         "user_name": f"{me.get('firstName', '')} {me.get('lastName', '')}".strip(),
         "from_name": a.from_name or loc.get("name") or "", "from_email": a.from_email or owner, "social": social}
    private("ghl.json", json.dumps(s, indent=1))
    missing = [p for p in ("instagram", "youtube") if p not in social]
    print(f"CoolMerry connected: {loc.get('name')}; posting to " + (", ".join(social) or "nothing yet") +
          (f". Not connected in Social Planner yet: {', '.join(missing)}" if missing else ""))


def cmd_google(a):
    src = os.path.expanduser(a.file)
    c = json.load(open(src))
    if "installed" not in c:
        sys.exit("that file is not a Desktop app client (create the OAuth client as type 'Desktop app')")
    os.makedirs(os.path.expanduser("~/.youtube-mcp"), mode=0o700, exist_ok=True)
    dst = os.path.expanduser("~/.youtube-mcp/client_secret.json")
    shutil.copyfile(src, dst); os.chmod(dst, 0o600)
    os.remove(src)  # don't leave it in Downloads
    print("Google app saved (and removed from Downloads)")


def cmd_drive(a):
    run("drive.py", "auth")
    run("drive_org.py", "tree")
    t = json.load(open(os.path.join(BRAIN, "state", "dizzy_tree.json")))
    save_cfg(drive_inbox=t["00 Drop Here"], drive_processed=t["01 Projects"])
    print("Google Drive: a folder called Dizzy is ready; drop recordings in Dizzy › 00 Drop Here")


def cmd_finish(a):
    run("tools/clients/backend.py", "install")
    run("de.py", "push-secrets")
    run("tools/clients/backend.py", "webhook")
    run("de.py", "cloud-env")
    shutil.copyfile(os.path.join(CFG_DIR, "cloud.env"), os.path.join(OUT, "cloud-env.txt"))
    os.chmod(os.path.join(OUT, "cloud-env.txt"), 0o600)
    shutil.copyfile(os.path.join(ROOT, "cloud", "setup.sh"), os.path.join(OUT, "environment-setup-script.txt"))
    subprocess.run(["git", "-C", BRAIN, "add", "-A"], check=True)
    subprocess.run(["git", "-C", BRAIN, "-c", "user.name=Dizzy", "-c", "user.email=dizzy@users.noreply.github.com",
                    "commit", "-q", "-m", "Dizzy setup"], check=False)
    print(f"Backend live. Two files are waiting in {OUT}: cloud-env-txt (your private keys for the cloud) and "
          "environment-setup-script.txt. Next: put the brain on GitHub and create the routine.")


def cmd_check(a):
    c = cfg()
    have = lambda f: os.path.exists(os.path.join(CFG_DIR, f))
    steps = [("brain folder", os.path.exists(BRAIN)), ("telegram key", have("telegram_token")),
             ("telegram chat", bool(c.get("telegram_chat_id"))), ("supabase key", have("supabase_pat")),
             ("R2 storage", have("r2.json")), ("CoolMerry", have("ghl.json")),
             ("Google app", os.path.exists(os.path.expanduser("~/.youtube-mcp/client_secret.json"))),
             ("Google Drive", bool(c.get("drive_inbox"))), ("backend", bool(c.get("project_ref"))),
             ("cloud keys file", os.path.exists(os.path.join(OUT, "cloud-env.txt"))), ("routine", have("routine.json"))]
    for n, ok in steps:
        print(("✓ " if ok else "· ") + n)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("init")
    for f in ("--first-name", "--surname", "--handle", "--call-link", "--business"):
        i.add_argument(f)
    i.add_argument("--publisher", default="coolmerry", choices=["coolmerry", "meta"])
    i.set_defaults(f=cmd_init)
    k = sp.add_parser("key"); k.add_argument("name"); k.set_defaults(f=cmd_key)
    sp.add_parser("telegram").set_defaults(f=cmd_telegram)
    r = sp.add_parser("r2")
    r.add_argument("--account", required=True); r.add_argument("--key-id", required=True); r.add_argument("--bucket", required=True)
    r.set_defaults(f=cmd_r2)
    g = sp.add_parser("coolmerry"); g.add_argument("--location", required=True)
    g.add_argument("--from-name"); g.add_argument("--from-email"); g.set_defaults(f=cmd_coolmerry)
    go = sp.add_parser("google"); go.add_argument("file"); go.set_defaults(f=cmd_google)
    sp.add_parser("drive").set_defaults(f=cmd_drive)
    sp.add_parser("finish").set_defaults(f=cmd_finish)
    sp.add_parser("check").set_defaults(f=cmd_check)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()

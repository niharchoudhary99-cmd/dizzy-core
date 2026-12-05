"""A Launchpad™ client's own Dizzy backend, on their own free Supabase account (Supabase Management API, stdlib only).

    python3 -I tools/clients/backend.py install [--ref <project ref>]   first time: create or use the project, build it all
    python3 -I tools/clients/backend.py ensure                         every cloud run: update it if this release is newer
    python3 -I tools/clients/backend.py status                         what's deployed vs this release

Needs ~/.config/distribution-engine/supabase_pat (an access token from supabase.com/dashboard/account/tokens) and,
after install, "project_ref" in config.json. Never used for Nihar's own project: it refuses mqqwotvrdzhrcrnkbfaf.

install: creates the project if there is none (free plan, Mumbai), runs supabase/schema.sql, makes the two keys
(the cron key lives only in the project's Vault; the Dizzy key is saved to supabase_fn_key), deploys the edge
functions, sets their settings (DE_PUBLISHER, DE_IG_USER, DE_IG_USERNAME), saves config.json's api_url, and records
the release. Telegram, Drive, CoolMerry and R2 secrets are pushed afterwards by `de.py push-secrets`, and the
Telegram webhook by `backend.py webhook` (setup.py runs both).
ensure: compares this release's backend fingerprint (schema.sql + every edge function file) with the one recorded in
de.bot_state 'backend_version' and redeploys only when they differ. So one update Nihar ships reaches every client
at their next run, with no step on their side.
"""
import argparse, hashlib, json, os, secrets, sys, time, urllib.error, urllib.request, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG_DIR = os.path.expanduser("~/.config/distribution-engine")
MGMT = "https://api.supabase.com/v1"
FUNCTIONS = ["de-api", "de-telegram", "de-publisher", "de-dispatch", "de-dm"]
NIHAR_REF = "mqqwotvrdzhrcrnkbfaf"


def cfg():
    p = os.path.join(CFG_DIR, "config.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def save_cfg(**kw):
    c = cfg() | kw
    os.makedirs(CFG_DIR, exist_ok=True)
    p = os.path.join(CFG_DIR, "config.json")
    json.dump(c, open(p, "w"), indent=2)
    os.chmod(p, 0o600)


def write_secret_file(name, value):
    p = os.path.join(CFG_DIR, name)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value)


def pat():
    p = os.path.join(CFG_DIR, "supabase_pat")
    if not os.path.exists(p):
        sys.exit("no Supabase access token: save it to ~/.config/distribution-engine/supabase_pat first")
    return open(p).read().strip()


def mgmt(method, path, body=None, raw=None, ctype=None, timeout=120):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"Authorization": f"Bearer {pat()}", "User-Agent": "dizzy-client-setup/1.0"}
    if data is not None:
        h["Content-Type"] = ctype or "application/json"
    req = urllib.request.Request(MGMT + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            t = r.read().decode()
            return json.loads(t) if t.strip() else {}
    except urllib.error.HTTPError as e:  # the body never carries the token
        raise SystemExit(f"Supabase {method} {path.split('?')[0]}: {e.code} {e.read().decode()[:400]}")


def ref():
    r = cfg().get("project_ref")
    if not r:
        sys.exit("no project_ref in config.json: run `backend.py install` first")
    if r == NIHAR_REF:
        sys.exit("refusing: that is Nihar's own project; client tools never touch it")
    return r


def sql(q, project=None):
    return mgmt("POST", f"/projects/{project or ref()}/database/query", {"query": q})


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def fingerprint():
    """One hash for everything the backend is built from, so any change to it means 'redeploy'."""
    h = hashlib.sha256()
    files = [os.path.join(ROOT, "supabase", "schema.sql")]
    fdir = os.path.join(ROOT, "supabase", "functions")
    for d in sorted(os.listdir(fdir)):
        for f in sorted(os.listdir(os.path.join(fdir, d))):
            if f.endswith(".ts"):
                files.append(os.path.join(fdir, d, f))
    for f in files:
        h.update(os.path.relpath(f, ROOT).encode()); h.update(open(f, "rb").read())
    return h.hexdigest()[:16]


def deployed_version():
    try:
        r = sql("select v from de.bot_state where k = 'backend_version'")
        return (r[0]["v"] if r else None)
    except SystemExit:
        return None  # schema not there yet


def apply_schema():
    sql(open(os.path.join(ROOT, "supabase", "schema.sql"), encoding="utf-8").read())
    if cfg().get("publisher") == "coolmerry":  # comment-to-DM is a CoolMerry workflow on these installs
        sql("select cron.unschedule('de-dm-tick') where exists (select 1 from cron.job where jobname = 'de-dm-tick')")


def deploy_function(name):
    """Multipart deploy: the function's own folder plus _shared/, so `../_shared/lib.ts` resolves as it does locally."""
    fdir = os.path.join(ROOT, "supabase", "functions")
    parts = [("metadata", None, json.dumps({"name": name, "entrypoint_path": f"{name}/index.ts", "verify_jwt": False}).encode(),
              "application/json")]
    for sub in (name, "_shared"):
        for f in sorted(os.listdir(os.path.join(fdir, sub))):
            if f.endswith(".ts"):
                parts.append(("file", f"{sub}/{f}", open(os.path.join(fdir, sub, f), "rb").read(), "application/typescript"))
    b = uuid.uuid4().hex
    body = b""
    for field, fname, data, ct in parts:
        disp = f'form-data; name="{field}"' + (f'; filename="{fname}"' if fname else "")
        body += f"--{b}\r\nContent-Disposition: {disp}\r\nContent-Type: {ct}\r\n\r\n".encode() + data + b"\r\n"
    body += f"--{b}--\r\n".encode()
    r = mgmt("POST", f"/projects/{ref()}/functions/deploy?slug={name}", raw=body, ctype=f"multipart/form-data; boundary={b}",
             timeout=300)
    return r.get("version") or r.get("status") or "ok"


def function_settings():
    c = cfg()
    env = {"DE_PUBLISHER": c.get("publisher") or "coolmerry"}
    if c.get("instagram_user_id"):
        env["DE_IG_USER"] = str(c["instagram_user_id"])
    if c.get("instagram_handle"):
        env["DE_IG_USERNAME"] = c["instagram_handle"].lstrip("@")
    mgmt("POST", f"/projects/{ref()}/secrets", [{"name": k, "value": v} for k, v in env.items()])
    return sorted(env)


def deploy_all(note):
    apply_schema()
    out = {"settings": function_settings()}
    for f in FUNCTIONS:
        out[f] = deploy_function(f)
    v = fingerprint()
    sql(f"insert into de.bot_state (k, v) values ('backend_version', to_jsonb({lit(v)}::text)) "
        f"on conflict (k) do update set v = excluded.v, at = now()")
    print(f"backend {note}: version {v}", json.dumps(out))


def wait_healthy(r):
    for _ in range(90):
        st = mgmt("GET", f"/projects/{r}").get("status")
        if st == "ACTIVE_HEALTHY":
            return
        time.sleep(10)
    sys.exit("the Supabase project didn't come up in 15 minutes; run install again later")


def cmd_install(a):
    c = cfg()
    if not c.get("client"):
        sys.exit('this machine is not set up as a client install (config.json has no "client": true)')
    r = a.ref or c.get("project_ref")
    if r == NIHAR_REF:
        sys.exit("refusing: that is Nihar's own project")
    if not r:
        orgs = mgmt("GET", "/organizations")
        if not orgs:
            sys.exit("this Supabase account has no organization yet: open supabase.com/dashboard once to create one")
        dbp = secrets.token_urlsafe(24)
        p = mgmt("POST", "/projects", {"name": "dizzy", "organization_id": orgs[0]["id"], "region": "ap-south-1",
                                        "db_pass": dbp})
        r = p["id"]
        write_secret_file("supabase_db_password", dbp)
        print(f"created Supabase project {r} (free plan, Mumbai); waiting for it to start…")
    save_cfg(project_ref=r, api_url=f"https://{r}.supabase.co/functions/v1/de-api")
    wait_healthy(r)
    apply_schema()
    # keys: the cron key only ever lives in the project's Vault; the Dizzy key is this machine's (and the cloud's) key
    cron, fn = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    url = f"https://{r}.supabase.co"
    sql(f"""do $$ declare sid uuid; begin
      select id into sid from vault.secrets where name = 'de_project_url';
      if sid is null then perform vault.create_secret({lit(url)}, 'de_project_url'); else perform vault.update_secret(sid, {lit(url)}); end if;
      select id into sid from vault.secrets where name = 'de_cron_key';
      if sid is null then perform vault.create_secret({lit(cron)}, 'de_cron_key'); else perform vault.update_secret(sid, {lit(cron)}); end if;
    end $$;
    insert into de_private.fn_keys (name, sha256) values ('cron', {lit(hashlib.sha256(cron.encode()).hexdigest())}),
      ('dizzy', {lit(hashlib.sha256(fn.encode()).hexdigest())})
    on conflict (name) do update set sha256 = excluded.sha256, created_at = now();
    insert into de.bot_state (k, v) values ('runner', to_jsonb('cloud'::text)) on conflict (k) do nothing;""")
    write_secret_file("supabase_fn_key", fn)
    if cfg().get("publisher", "coolmerry") == "coolmerry":  # no trial reels through CoolMerry: those slots start off
        sql("update de.slots set active = false where kind = 'trial_reel'")
    deploy_all("installed")
    print("next: `python3 -I de.py push-secrets`, then `python3 -I tools/clients/backend.py webhook`")


def cmd_ensure(a):
    if not cfg().get("client"):
        return  # Nihar's install is deployed by hand, never by this
    v, have = fingerprint(), deployed_version()
    if v == have:
        print(f"backend up to date ({v})")
        return
    deploy_all(f"updated from {have}")


def cmd_status(a):
    print(json.dumps({"project": ref(), "release": fingerprint(), "deployed": deployed_version()}))


def cmd_webhook(a):
    """Point the client's own Telegram bot at their de-telegram function, with a secret only Telegram and Dizzy know."""
    tok = open(os.path.join(CFG_DIR, "telegram_token")).read().strip()
    wsec = secrets.token_urlsafe(24)
    sql(f"""do $$ declare sid uuid; begin
      select id into sid from vault.secrets where name = 'de_telegram_webhook_secret';
      if sid is null then perform vault.create_secret({lit(wsec)}, 'de_telegram_webhook_secret');
      else perform vault.update_secret(sid, {lit(wsec)}); end if; end $$;""")
    write_secret_file("telegram_webhook_secret", wsec)
    body = json.dumps({"url": f"https://{ref()}.supabase.co/functions/v1/de-telegram", "secret_token": wsec,
                       "allowed_updates": ["message", "callback_query"]}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/setWebhook", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=30).read())
    print("telegram webhook:", "set" if r.get("ok") else r.get("description"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("install"); i.add_argument("--ref"); i.set_defaults(f=cmd_install)
    sp.add_parser("ensure").set_defaults(f=cmd_ensure)
    sp.add_parser("status").set_defaults(f=cmd_status)
    sp.add_parser("webhook").set_defaults(f=cmd_webhook)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()

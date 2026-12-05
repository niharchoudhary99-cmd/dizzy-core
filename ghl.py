"""GoHighLevel (CoolMerry white label) newsletter sending — official API, Private Integration token.

  python3 -I ghl.py setup                 find your user id + the sender your recent campaigns use -> ghl.json
  python3 -I ghl.py tags                  list tags (for "send this one to tag X")
  python3 -I ghl.py test <newsletter.txt> send a real campaign to Nihar's own contact only
  python3 -I ghl.py push                  copy token + settings to Supabase Vault (secret "ghl")

Token: Nihar saves it with  pbpaste > ~/.config/distribution-engine/ghl_token  (never printed).
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import newsletter  # noqa: E402

CFG = os.path.expanduser("~/.config/distribution-engine")
LOC = "9Llj6rz5Jxvz2Adw6mUe"   # Profit&Scale.com sub-account (Nihar); a client install's own is in its ghl.json
try:
    LOC = json.load(open(os.path.expanduser("~/.config/distribution-engine/ghl.json"))).get("location_id") or LOC
except (OSError, ValueError):
    pass
OWNER_EMAIL_FILE = os.path.join(CFG, "config.json")
B = "https://services.leadconnectorhq.com"


def token():
    return open(os.path.join(CFG, "ghl_token")).read().strip()


def settings():
    p = os.path.join(CFG, "ghl.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def call(method, path, version="2021-07-28", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(B + path, data=data, method=method, headers={
        "Authorization": f"Bearer {token()}", "Version": version, "Accept": "application/json", "User-Agent": "distribution-engine/1.0",
        **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="ignore")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw[:400]}


def owner_email():
    """The sub-account owner's login, read from the location record (never hard-coded)."""
    st, r = call("GET", f"/locations/{LOC}")
    return ((r.get("location") or {}).get("email") or "").lower()


def setup():
    s = settings()
    st, users = call("GET", f"/users/?locationId={LOC}")
    print("users:", st)
    owner = owner_email()
    me = next((u for u in users.get("users", []) if u.get("email", "").lower() == owner), None)
    if me:
        s.update(user_id=me["id"], user_name=f"{me.get('firstName', '')} {me.get('lastName', '')}".strip())
        print("  user:", s["user_name"])
    st, camps = call("GET", f"/emails/schedule?locationId={LOC}&limit=20")
    print("recent campaigns:", st)
    items = camps.get("schedules") or camps.get("campaigns") or camps.get("data") or []
    for c in items[:10]:
        print("  ", c.get("name"), "|", c.get("status"), "|", c.get("fromName") or c.get("from_name"), "<", c.get("fromEmail") or c.get("from_email"), ">")
    if items:
        c = next((c for c in items if c.get("fromEmail") or c.get("from_email")), None)
        if c:
            s.setdefault("from_email", c.get("fromEmail") or c.get("from_email"))
            s.setdefault("from_name", c.get("fromName") or c.get("from_name"))
    s["location_id"] = LOC
    s["own_contact_id"] = my_contact_id(lookup=True)
    json.dump(s, open(os.path.join(CFG, "ghl.json"), "w"), indent=1)
    os.chmod(os.path.join(CFG, "ghl.json"), 0o600)
    print("saved ghl.json:", {k: v for k, v in s.items()})


def tags():
    st, r = call("GET", f"/locations/{LOC}/tags")
    print(st)
    for t in r.get("tags", []):
        print(t["id"], t["name"])


def recipients(aud, contact_ids=None):
    if contact_ids:
        return {"type": "contact", "contactIds": contact_ids}
    if aud == "all":
        return {"type": "all"}
    if aud.startswith("tag:"):
        name = aud[4:].strip().lower()
        st, r = call("GET", f"/locations/{LOC}/tags")
        t = next((t for t in r.get("tags", []) if t["name"].lower() == name), None)
        if not t:
            sys.exit(f"no tag named {name!r}")
        return {"type": "tag", "tagIds": [t["id"]]}
    return {"type": "segment", "segment": "engaged_last_30_days"}


def send(nl, rcpt, name):
    s = settings()
    html = newsletter.to_html(nl["body"], nl["preview"])
    st, c = call("POST", f"/emails/locations/{LOC}/campaigns/emails", "v3",
                 {"name": name, "editorType": "html", "editorContent": html,
                  "timeZone": "Asia/Kolkata", "userId": s["user_id"], "userName": s.get("user_name", "")})
    print("create:", st, {k: c.get(k) for k in ("id", "status", "message")})
    cid = c.get("id") or (c.get("campaign") or {}).get("id")
    if not cid:
        sys.exit(json.dumps(c)[:500])
    meta = {"subject": nl["subject"], "fromName": s["from_name"], "fromEmail": s["from_email"]}
    if nl["preview"]:
        meta["previewText"] = nl["preview"]
    st, r = call("POST", f"/emails/locations/{LOC}/campaigns/emails/{cid}/schedule", "v3", {
        "scheduleType": "immediate", "timeZone": "Asia/Kolkata", "userId": s["user_id"], "userName": s.get("user_name", ""),
        "emailMeta": meta, "recipients": rcpt,
        "scheduleConfig": {"tracking": {"clickTracking": True, "utmTracking": False}}})
    print("schedule:", st, json.dumps(r)[:400])
    return cid, st


def my_contact_id(lookup=False):
    if not lookup and settings().get("own_contact_id"):
        return settings()["own_contact_id"]
    st, r = call("POST", "/contacts/search", "2021-07-28",
                 {"locationId": LOC, "pageLimit": 5, "filters": [{"field": "email", "operator": "eq", "value": owner_email()}]})
    cs = r.get("contacts", [])
    if not cs:
        sys.exit(f"couldn't find your own contact ({st}): {json.dumps(r)[:300]}")
    return cs[0]["id"]


def push():
    s = settings() | {"token": token()}
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import de  # noqa: E402
    r = de.api("set-secret", name="ghl", value=json.dumps(s))
    print("ghl ->", "saved" if r.get("saved") else r)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "setup": setup()
    elif cmd == "tags": tags()
    elif cmd == "push": push()
    elif cmd == "test":
        nl = newsletter.parse(open(sys.argv[2]).read())
        send(nl, recipients(nl["audience"], [my_contact_id()]), f"TEST · {nl['subject']}")

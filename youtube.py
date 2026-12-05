"""YouTube scheduled upload (stdlib only). Uploads private with publishAt, so YouTube itself
publishes at the slot — the Mac can be asleep by then.

Credentials: reuses ~/.youtube-mcp/token.json (client_id, client_secret, refresh_token);
the access token is refreshed in memory and never written back.
"""
import datetime, json, os, urllib.error, urllib.parse, urllib.request

TOKEN_FILE = os.path.expanduser("~/.youtube-mcp/token.json")
CHUNK = 16 * 1024 * 1024


def access_token():
    t = json.load(open(TOKEN_FILE))
    body = urllib.parse.urlencode({"client_id": t["client_id"], "client_secret": t["client_secret"],
                                   "refresh_token": t["refresh_token"], "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen(t.get("token_uri", "https://oauth2.googleapis.com/token"), data=body, timeout=30) as r:
        return json.loads(r.read())["access_token"]


def _req(url, method="GET", data=None, headers=None):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=1800) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def channel():
    s, _, b = _req("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                   headers={"Authorization": f"Bearer {access_token()}"})
    d = json.loads(b)
    return d["items"][0]["snippet"]["title"] if s == 200 and d.get("items") else (s, b[:200])


def upload(path, title, description="", tags=None, publish_at=None, thumbnail=None, category="22"):
    tok = access_token()
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}
    if publish_at:
        status["publishAt"] = publish_at.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    meta = {"snippet": {"title": title[:100], "description": description[:5000], "tags": tags or [],
                        "categoryId": category}, "status": status}
    size = os.path.getsize(path)
    s, h, b = _req("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                   "POST", json.dumps(meta).encode(),
                   {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/*"})
    if s != 200:
        raise RuntimeError(f"YouTube session failed: {s} {b[:300]}")
    session = h.get("Location") or h.get("location")
    off, result = 0, None
    with open(path, "rb") as f:
        while off < size:
            f.seek(off)
            chunk = f.read(CHUNK)
            end = off + len(chunk) - 1
            s, h, b = _req(session, "PUT", chunk, {"Authorization": f"Bearer {tok}",
                                                    "Content-Range": f"bytes {off}-{end}/{size}"})
            if s in (200, 201):
                result = json.loads(b)
                break
            if s == 308:  # resume where Google says it got to
                rng = h.get("Range") or h.get("range")
                off = int(rng.split("-")[1]) + 1 if rng else 0
                print(f"  YouTube upload {off / size:.0%}")
                continue
            if s >= 500:  # Google-side blip: ask where we are and resume
                s2, h2, _ = _req(session, "PUT", b"", {"Authorization": f"Bearer {tok}", "Content-Range": f"bytes */{size}"})
                rng = h2.get("Range") or h2.get("range")
                off = int(rng.split("-")[1]) + 1 if rng else 0
                continue
            if b"invalidPublishAt" in b:
                raise RuntimeError("YouTube rejected the publish time (must be in the future)")
            raise RuntimeError(f"YouTube upload failed: {s} {b[:300]}")
    if thumbnail and result:
        with open(thumbnail, "rb") as t:
            s, _, b = _req(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={result['id']}",
                           "POST", t.read(), {"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
        if s != 200:
            print("  thumbnail not set (custom thumbnails need a phone-verified channel):", s, b[:150])
    return result

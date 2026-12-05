"""Cloudflare R2 helper (stdlib only): upload a file and make private expiring links.
Credentials: ~/.config/distribution-engine/r2.json
  {"account_id": "...", "access_key_id": "...", "secret_access_key": "...", "bucket": "de-media"}
Usage:
  python3 r2.py put <local file> <key>      -> uploads, prints key
  python3 r2.py link <key> [seconds]        -> prints a private GET link (default 2 h)
  python3 r2.py delete <key>
"""
import datetime, hashlib, hmac, json, os, sys, urllib.parse, urllib.request, urllib.error

CFG = json.load(open(os.path.expanduser("~/.config/distribution-engine/r2.json")))
HOST = f"{CFG['account_id']}.r2.cloudflarestorage.com"
REGION, SERVICE = "auto", "s3"

def _sign(key, msg): return hmac.new(key, msg.encode(), hashlib.sha256).digest()
def _signing_key(date):
    k = _sign(("AWS4" + CFG["secret_access_key"]).encode(), date)
    for part in (REGION, SERVICE, "aws4_request"): k = _sign(k, part)
    return k

def presign(method, key, expires=7200):
    now = datetime.datetime.now(datetime.timezone.utc)
    amz, date = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    scope = f"{date}/{REGION}/{SERVICE}/aws4_request"
    path = "/" + CFG["bucket"] + "/" + urllib.parse.quote(key, safe="/-_.~")
    q = {"X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": f"{CFG['access_key_id']}/{scope}",
         "X-Amz-Date": amz, "X-Amz-Expires": str(int(expires)), "X-Amz-SignedHeaders": "host"}
    cq = "&".join(f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}" for k, v in sorted(q.items()))
    creq = f"{method}\n{path}\n{cq}\nhost:{HOST}\n\nhost\nUNSIGNED-PAYLOAD"
    sts = f"AWS4-HMAC-SHA256\n{amz}\n{scope}\n{hashlib.sha256(creq.encode()).hexdigest()}"
    sig = hmac.new(_signing_key(date), sts.encode(), hashlib.sha256).hexdigest()
    return f"https://{HOST}{path}?{cq}&X-Amz-Signature={sig}"

def _req(method, url, data=None, headers=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers or {}), timeout=1800) as r:
            return r.status, r.read()[:300]
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:500]

def put(local, key):
    ctype = "video/mp4" if local.lower().endswith((".mp4", ".mov")) else "image/jpeg"
    with open(local, "rb") as f:
        return _req("PUT", presign("PUT", key, 3600), f.read(), {"Content-Type": ctype})

def delete(key):
    return _req("DELETE", presign("DELETE", key, 600))

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "put": print(put(sys.argv[2], sys.argv[3]))
    elif cmd == "link": print(presign("GET", sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 7200))
    elif cmd == "delete": print(delete(sys.argv[2]))

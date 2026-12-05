import json, os, sys, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dizzy_profile import FN_BASE, SUPABASE_URL  # noqa: E402
FN = FN_BASE + "/de-media"
KEY = open(os.path.expanduser("~/.config/distribution-engine/supabase_fn_key")).read().strip()
def fn(action, path, **kw):
    req = urllib.request.Request(FN, data=json.dumps({"action": action, "path": path, **kw}).encode(), method="POST",
          headers={"x-de-key": KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return {"http_error": e.code, "body": e.read().decode()[:300]}
def upload(local, path):
    u = fn("upload-url", path)
    if "signedUrl" not in u: return u
    url = u["signedUrl"] if u["signedUrl"].startswith("http") else SUPABASE_URL + "/storage/v1" + u["signedUrl"]
    with open(local, "rb") as f: data = f.read()
    req = urllib.request.Request(url, data=data, method="PUT", headers={"Content-Type": "video/mp4", "x-upsert": "true"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r: return {"status": r.status, "body": r.read().decode()[:200]}
    except urllib.error.HTTPError as e: return {"http_error": e.code, "body": e.read().decode()[:300]}
if __name__ == "__main__":
    print(upload(sys.argv[1], sys.argv[2]))

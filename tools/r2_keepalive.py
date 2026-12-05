"""Keep R2 files that are still needed alive past the bucket's auto-delete rule (about 2-3 days after upload; the
storage key can't change bucket rules). Copying an object onto itself resets its age. The publisher does this
hourly in the cloud (de-publisher r2KeepAlive); this is the same thing from a Mac or cloud shell, for a rescue.

  python3 -I tools/r2_keepalive.py <key> [<key> ...]       # refresh these keys (missing ones are reported)
"""
import datetime, hashlib, hmac, os, sys, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import r2  # noqa: E402


def _signed(method, key, extra=None):
    now = datetime.datetime.now(datetime.timezone.utc)
    amz, date = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    scope = f"{date}/auto/s3/aws4_request"
    path = "/" + r2.CFG["bucket"] + "/" + urllib.parse.quote(key, safe="/-_.~")
    ph = hashlib.sha256(b"").hexdigest()
    h = {"host": r2.HOST, "x-amz-content-sha256": ph, "x-amz-date": amz, **(extra or {})}
    sh = ";".join(sorted(h))
    creq = f"{method}\n{path}\n\n" + "".join(f"{k}:{h[k]}\n" for k in sorted(h)) + f"\n{sh}\n{ph}"
    sts = f"AWS4-HMAC-SHA256\n{amz}\n{scope}\n{hashlib.sha256(creq.encode()).hexdigest()}"
    sig = hmac.new(r2._signing_key(date), sts.encode(), hashlib.sha256).hexdigest()
    hdr = {k: v for k, v in h.items() if k != "host"}
    hdr["Authorization"] = f"AWS4-HMAC-SHA256 Credential={r2.CFG['access_key_id']}/{scope}, SignedHeaders={sh}, Signature={sig}"
    req = urllib.request.Request(f"https://{r2.HOST}{path}", method=method, headers=hdr, data=b"" if method == "PUT" else None)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, {}


def refresh(key):
    s, h = _signed("HEAD", key)
    if s != 200:
        return "missing"
    ctype = h.get("Content-Type") or ("video/mp4" if key.endswith((".mp4", ".mov")) else "image/jpeg")
    s, _ = _signed("PUT", key, {"x-amz-copy-source": "/" + r2.CFG["bucket"] + "/" + urllib.parse.quote(key, safe="/-_.~"),
                                "x-amz-metadata-directive": "REPLACE", "content-type": ctype})
    return "refreshed" if s == 200 else f"copy failed {s}"


if __name__ == "__main__":
    for k in sys.argv[1:]:
        print(refresh(k), k)

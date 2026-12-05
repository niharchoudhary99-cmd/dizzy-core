"""Daily (cloud/mac-sync.sh): are the Google logins (YouTube uploader, Drive) still alive? Telegram once if not.
Google expires refresh tokens after 7 days while the OAuth app is in "Testing" (YouTube died that way 2026-11-29)."""
import json, os, sys, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
c = json.load(open(os.path.expanduser("~/.youtube-mcp/client_secret.json")))["installed"]
bad = []
for name, path in (("YouTube", "~/.youtube-mcp/token.json"), ("Google Drive", "~/.config/distribution-engine/google_drive_token.json")):
    try:
        rt = json.load(open(os.path.expanduser(path)))["refresh_token"]
        body = urllib.parse.urlencode({"client_id": c["client_id"], "client_secret": c["client_secret"],
                                       "refresh_token": rt, "grant_type": "refresh_token"}).encode()
        urllib.request.urlopen(urllib.request.Request(c["token_uri"], data=body), timeout=30).read()
    except urllib.error.HTTPError as e:
        bad.append(f"{name} ({json.loads(e.read() or b'{}').get('error', e.code)})")
    except Exception as e:  # noqa: BLE001
        bad.append(f"{name} ({type(e).__name__})")
if bad:
    import tg
    tg.send_text("🔑 Google login expired: " + ", ".join(bad) + ". Ask Claude Code on the Mac to sign in again "
                 "(YouTube uploads / Drive pulls stop until then).")
print("google logins:", "OK" if not bad else "FAILED " + ", ".join(bad))

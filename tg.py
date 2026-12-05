"""Telegram helpers for the Mac side (stdlib only)."""
import json, mimetypes, os, uuid, urllib.request

CFG = os.path.expanduser("~/.config/distribution-engine")
TOKEN = open(os.path.join(CFG, "telegram_token")).read().strip()
CHAT = json.load(open(os.path.join(CFG, "config.json")))["telegram_chat_id"]
BASE = f"https://api.telegram.org/bot{TOKEN}"


def _remember(res, kind, text):
    """Log what Dizzy sent into the chat memory (de.chat), so the next cloud run knows what it said or asked."""
    try:
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from dizzy_profile import API as url  # same as de.API
        key = open(os.path.join(CFG, "supabase_fn_key")).read().strip()
        r = res.get("result") or {}
        mid = r[0].get("message_id") if isinstance(r, list) and r else r.get("message_id") if isinstance(r, dict) else None
        body = json.dumps({"action": "chat-log", "message_id": mid, "kind": kind, "text": (text or "")[:4000]}).encode()
        urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST",
                               headers={"x-de-key": key, "Content-Type": "application/json"}), timeout=20).read()
    except Exception:  # noqa: BLE001  memory is best-effort, never block a send
        pass
    return res


def _post_json(method, payload):
    req = urllib.request.Request(f"{BASE}/{method}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        res = json.loads(r.read())
    if method == "sendMessage":
        _remember(res, "text", payload.get("text"))
    return res


def _post_multipart(method, fields, file_field, path):
    boundary = uuid.uuid4().hex
    body = bytearray()
    for k, v in fields.items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; "
             f"filename=\"{os.path.basename(path)}\"\r\nContent-Type: {ctype}\r\n\r\n").encode()
    body += open(path, "rb").read() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{BASE}/{method}", data=bytes(body),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=600) as r:
        res = json.loads(r.read())
    return _remember(res, method.replace("send", "").lower(), f"[{method.replace('send', '').lower()} {os.path.basename(path)}] {fields.get('caption', '')}")


def buttons(post_id):
    return json.dumps({"inline_keyboard": [[
        {"text": "✅ Approve", "callback_data": f"ap:{post_id}"},
        {"text": "✏️ Edit", "callback_data": f"ed:{post_id}"},
        {"text": "🗑 Kill", "callback_data": f"ki:{post_id}"}]]})


def send_text(text, post_id=None):
    p = {"chat_id": CHAT, "text": text[:4000], "disable_web_page_preview": True}
    if post_id:
        p["reply_markup"] = json.loads(buttons(post_id))
    return _post_json("sendMessage", p)


def send_video(path, caption, post_id=None, width=None, height=None, duration=None):
    f = {"chat_id": CHAT, "caption": caption[:1024], "supports_streaming": "true"}
    # without real dimensions Telegram shows the preview as a stretched square
    if width and height:
        f.update({"width": str(width), "height": str(height)})
    if duration:
        f["duration"] = str(int(duration))
    if post_id:
        f["reply_markup"] = buttons(post_id)
    return _post_multipart("sendVideo", f, "video", path)


def send_photo(path, caption, post_id=None):
    f = {"chat_id": CHAT, "caption": caption[:1024]}
    if post_id:
        f["reply_markup"] = buttons(post_id)
    return _post_multipart("sendPhoto", f, "photo", path)


def send_album(paths):
    """Up to 10 images as one album (albums can't carry buttons; send buttons separately)."""
    boundary = uuid.uuid4().hex
    vid = lambda p: p.lower().endswith((".mp4", ".mov", ".m4v"))
    media = [{"type": "video" if vid(p) else "photo", "media": f"attach://f{i}"} for i, p in enumerate(paths)]
    body = bytearray()
    for k, v in {"chat_id": CHAT, "media": json.dumps(media)}.items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for i, p in enumerate(paths):
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"f{i}\"; filename=\"{os.path.basename(p)}\"\r\n"
                 f"Content-Type: {'video/mp4' if vid(p) else 'image/jpeg'}\r\n\r\n").encode() + open(p, "rb").read() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{BASE}/sendMediaGroup", data=bytes(body),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        res = json.loads(r.read())
    return _remember(res, "album", f"[album of {len(paths)}: {', '.join(os.path.basename(p) for p in paths)}]")

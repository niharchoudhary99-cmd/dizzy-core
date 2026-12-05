"""Newsletter files -> email (subject, preview, HTML).

File format the brain writes (plain text, light markdown):

    Subject: The 1 AM call that closed a ₹1.5L deal
    Preview: What I said in the first 30 seconds
    Audience: engaged30            (optional: engaged30 | all | tag:<tag name>)

    Hey {{contact.first_name}},

    Paragraphs separated by a blank line. **bold**, *italic*, [link text](https://…),
    bare https://links, "- " bullet lines, and a line "---" for a divider.

    Nihar
"""
import html, re

AUDIENCES = ("engaged30", "all")


def parse(text):
    head, _, body = text.partition("\n\n")
    meta = {}
    for line in head.splitlines():
        k, sep, v = line.partition(":")
        if sep and k.strip().lower() in ("subject", "preview", "audience"):
            meta[k.strip().lower()] = v.strip()
    if "subject" not in meta:  # no header block: first line is the subject
        first, _, rest = text.strip().partition("\n")
        meta, body = {"subject": first.strip()}, rest
    aud = meta.get("audience", "engaged30")
    if aud not in AUDIENCES and not aud.startswith("tag:"):
        raise SystemExit(f"bad Audience: {aud} (engaged30 | all | tag:<name>)")
    return {"subject": meta["subject"][:150], "preview": meta.get("preview", "")[:150],
            "audience": aud, "body": body.strip()}


def _inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" style="color:#E0342B;font-weight:600">\1</a>', s)
    s = re.sub(r'(?<!href=")(?<!">)(https?://[^\s<]+)', r'<a href="\1" style="color:#E0342B;font-weight:600">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", s)
    return s.replace("\n", "<br>")


def to_html(body, preview=""):
    blocks = []
    for para in re.split(r"\n\s*\n", body.strip()):
        lines = para.strip().splitlines()
        if para.strip() == "---":
            blocks.append('<hr style="border:none;border-top:1px solid #e5e5e5;margin:28px 0">')
        elif all(l.lstrip().startswith(("- ", "• ")) for l in lines):
            items = "".join(f'<li style="margin:0 0 8px">{_inline(l.lstrip()[2:])}</li>' for l in lines)
            blocks.append(f'<ul style="margin:0 0 20px;padding-left:22px">{items}</ul>')
        else:
            blocks.append(f'<p style="margin:0 0 20px">{_inline(para.strip())}</p>')
    pre = (f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">{html.escape(preview)}'
           + "&#8204;&nbsp;" * 40 + "</div>") if preview else ""
    return ('<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
            '<body style="margin:0;padding:0;background:#ffffff">' + pre +
            '<div style="max-width:580px;margin:0 auto;padding:32px 20px;font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;'
            'font-size:17px;line-height:1.6;color:#1a1a1a">' + "".join(blocks) + "</div></body></html>")


if __name__ == "__main__":
    import sys
    n = parse(open(sys.argv[1]).read())
    print(n["subject"], "|", n["preview"], "|", n["audience"])
    print(to_html(n["body"], n["preview"]))

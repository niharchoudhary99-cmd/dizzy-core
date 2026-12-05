"""Who Dizzy works for: Nihar (the default, unchanged) or a Launchpad client.

Everything that used to be written into the code for Nihar (vault path, backend address, surname, newsletter ending,
call link, money rule) is read here. With no client settings, every value is exactly what it was before, so Nihar's
Dizzy behaves the same. A client install puts `"client": true` and its own `"brain"` path in
~/.config/distribution-engine/config.json, and its owner details in <brain>/client.json (see client/template/).
"""
import json
import os

CFG_DIR = os.path.expanduser("~/.config/distribution-engine")
NIHAR_BRAIN = os.path.expanduser("~/Documents/Nihar AI Brain")
NIHAR_API = "https://mqqwotvrdzhrcrnkbfaf.supabase.co/functions/v1/de-api"

NIHAR = {
    "first_name": "Nihar",
    "surname": "Choudhari",
    "wrong_surnames": ["Choudhary"],
    "newsletter_ending": "Go make history",      # the line before the sign-off (a full stop is optional)
    "callback_signoff": True,                    # Nihar "<2-4 words from this email's story>" Choudhari
    "call_link": "join.1crorecoach.com",         # the PS must end with this link
    "money_rule": "inr_with_usd",                # ₹30,000 ($300); no lakh/crore, no Indian comma grouping
    "instagram_handle": "theniharchoudhari",
    "instagram_user_id": "17841402016475080",
    "timezone": "Asia/Kolkata",
}


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


CONFIG = _load(os.path.join(CFG_DIR, "config.json"))
IS_CLIENT = bool(CONFIG.get("client"))
BRAIN = os.path.expanduser(CONFIG.get("brain") or NIHAR_BRAIN)
# a client install never falls back to Nihar's backend: before its own exists, calls fail with a clear message
API = CONFIG.get("api_url") or ("https://not-set-up-yet.invalid/functions/v1/de-api" if IS_CLIENT else NIHAR_API)
SUPABASE_URL = API.split("/functions/v1/")[0]          # https://<project>.supabase.co
FN_BASE = SUPABASE_URL + "/functions/v1"
OWNER = dict(NIHAR)
if IS_CLIENT:
    # a client never inherits Nihar's personal rules: start blank, then take theirs
    OWNER = {k: (v if k == "timezone" else None) for k, v in NIHAR.items()}
    OWNER["wrong_surnames"] = []
    OWNER["callback_signoff"] = False
    OWNER.update({k: v for k, v in _load(os.path.join(BRAIN, "client.json")).get("owner", {}).items()})


# Drive folder names that carry the owner's name (Nihar's tree is unchanged; a client gets neutral names)
PHOTOS_FOLDER = "04 Photos of " + ("Me" if IS_CLIENT else "Nihar")
WAITING_FOLDER = "_Waiting for " + ("you" if IS_CLIENT else "Nihar")


def brain_path(*parts):
    return os.path.join(BRAIN, *parts)

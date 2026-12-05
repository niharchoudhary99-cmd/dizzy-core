#!/usr/bin/env bash
# Start of every cloud run: rebuild the Mac's folder layout so Dizzy's code runs unchanged.
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export DE_CLOUD=1
# 1. secrets (one env var set on the cloud environment; never printed)
if [ -n "$DE_SECRETS_B64" ]; then echo "$DE_SECRETS_B64" | base64 -d | tar -xz -C "$HOME"; chmod -R go-rwx "$HOME/.config/distribution-engine" "$HOME/.youtube-mcp" 2>/dev/null || true
else echo "DE_SECRETS_B64 is missing on this environment" >&2; exit 1; fi
# a Launchpad client install (config.json "client": true): its own brain repo instead of Nihar's vault (cloud/CLIENT.md)
CLIENT=$(python3 -c "import json,os; print(1 if json.load(open(os.path.expanduser('~/.config/distribution-engine/config.json'))).get('client') else 0)" 2>/dev/null || echo 0)
# 2. same paths as the Mac
mkdir -p "$HOME/Documents" "$HOME/Movies/DE Inbox" "$HOME/Movies/DE Library/cache" "$HOME/Movies/DE Library/Music" "$HOME/Movies/DE Library/SFX" "$HOME/.claude/skills" "$HOME/Documents/Claude Outputs/2026-10-20 AW motion ad/comp" "$HOME/Library/Application Support/Recordly/whisper"
ln -sfn "$REPO" "$HOME/Documents/distribution-engine"
ln -sfn "$REPO/library/catalog.json" "$HOME/Movies/DE Library/catalog.json"
ln -sfn "$REPO/assets/brand-fonts" "$HOME/Documents/Claude Outputs/2026-10-20 AW motion ad/comp/fonts"
ln -sfn "$REPO/tools/ig-creator-baselines" "$HOME/Documents/ig-creator-baselines"
for d in "$REPO"/.claude/skills/*/; do ln -sfn "$d" "$HOME/.claude/skills/$(basename "$d")"; done
if [ "$CLIENT" = 1 ]; then
  # 3c. the client's brain repo (start.sh in it cloned this core and set DE_BRAIN_DIR). Their state/ and library/
  # (Drive folder ids, takes, catalog) live in the brain repo, so this core checkout stays a clean copy of the release.
  V="$HOME/Documents/Dizzy Brain"
  [ -n "$DE_BRAIN_DIR" ] && [ "$DE_BRAIN_DIR" != "$V" ] && ln -sfn "$DE_BRAIN_DIR" "$V"
  [ -d "$V/.git" ] || { echo "client brain repo missing (DE_BRAIN_DIR not set by start.sh)" >&2; exit 1; }
  mkdir -p "$V/state" "$V/library"; [ -f "$V/library/catalog.json" ] || echo '{}' > "$V/library/catalog.json"
  rm -rf "$REPO/state" "$REPO/library"; ln -sfn "$V/state" "$REPO/state"; ln -sfn "$V/library" "$REPO/library"
  # the synced skills and brain_prompt name Nihar's vault path: on a client machine that path is the client's brain
  ln -sfn "$V" "$HOME/Documents/Nihar AI Brain"
  git -C "$V" config user.name "Dizzy (cloud)"; git -C "$V" config user.email "dizzy@users.noreply.github.com"
  # backend self-update: this release's database + functions, deployed to the client's own Supabase (only when the
  # release is newer than what's there; needs the client's Supabase access token, saved at setup)
  [ -s "$HOME/.config/distribution-engine/supabase_pat" ] && (cd "$REPO" && python3 -I tools/clients/backend.py ensure) || true
else
# 3. the vault (private repo nihar-ai-brain)
V="$HOME/Documents/Nihar AI Brain"
# the routine checks the vault out next to this repo (a second source, 2026-12-01); link it, else clone it
VS="$(dirname "$REPO")/nihar-ai-brain"
if [ ! -e "$V" ] && [ -d "$VS/.git" ]; then mkdir -p "$(dirname "$V")" && ln -sfn "$VS" "$V"; fi
if [ ! -d "$V/.git" ]; then git clone -q --depth 50 https://github.com/niharchoudhary99-cmd/nihar-ai-brain.git "$V"; else git -C "$V" pull -q --rebase || true; fi
git -C "$V" config user.name "Dizzy (cloud)"; git -C "$V" config user.email "dizzy@users.noreply.github.com"
fi
git -C "$REPO" config user.name "Dizzy (cloud)"; git -C "$REPO" config user.email "dizzy@users.noreply.github.com"
# the finishing check (tools/qa.py) reads on-screen text with tesseract (2026-12-04)
command -v tesseract >/dev/null || { DEBIAN_FRONTEND=noninteractive sudo -n apt-get install -y -qq tesseract-ocr >/dev/null 2>&1 || apt-get install -y -qq tesseract-ocr >/dev/null 2>&1 || true; }
# 4. transcription model from our R2 (Hugging Face is blocked); a client's R2 starts empty, so it goes to Hugging Face
M="$HOME/Library/Application Support/Recordly/whisper/ggml-small.bin"
[ -s "$M" ] || [ "$CLIENT" = 1 ] || curl -sfL -o "$M" "$(cd "$REPO" && python3 r2.py link models/ggml-small.bin 900)" || rm -f "$M"
# R2's auto-delete rule can take the model (2026-11-29). It's the official whisper.cpp file, so fall back to its
# Hugging Face copy and check it's byte-identical before using it.
if [ ! -s "$M" ]; then
  curl -sfL -o "$M" https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin || rm -f "$M"
  [ -s "$M" ] && [ "$(sha256sum "$M" | cut -d' ' -f1)" = "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b" ] || { rm -f "$M"; echo "transcription model unavailable (R2 and Hugging Face)" >&2; }
fi
# 5. bookkeeping + pull the work (Telegram inbox, Drive DE Inbox footage, YouTube uploads)
python3 -c "import cv2" 2>/dev/null || python3 -m pip install -q "opencv-python-headless<5" >/dev/null 2>&1 || true   # face-tracking reframe (cached by setup.sh)
# Gemini key (ghost-editor's B-roll checks): saved after DE_SECRETS_B64 was pasted, so it comes from the vault
GK="$HOME/.config/distribution-engine/gemini_key"
[ -s "$GK" ] || (cd "$REPO" && python3 de.py secret-get gemini "$GK" >/dev/null 2>&1) || true
# Epidemic Sound key (BGM, tools/audio/epidemic.py); Epidemic may bot-check cloud IPs, then the run uses its stock
EK="$HOME/.config/distribution-engine/epidemic_key"
[ -s "$EK" ] || (cd "$REPO" && python3 de.py secret-get epidemic "$EK" >/dev/null 2>&1 && chmod 600 "$EK") || true
# Google logins from the vault (newer than the DE_SECRETS_B64 snapshot: the Mac pushes every re-auth there)
# ads-operator skill: Marketing API token + Razorpay keys (only exist once Nihar saved them on the Mac)
if [ "$CLIENT" != 1 ]; then
mkdir -p "$HOME/.config/ads-operator" && chmod 700 "$HOME/.config/ads-operator"
(cd "$REPO" && python3 de.py secret-get meta_ads "$HOME/.config/ads-operator/meta_ads_token" >/dev/null 2>&1) || true
(cd "$REPO" && python3 de.py secret-get razorpay "$HOME/.config/ads-operator/razorpay.json" >/dev/null 2>&1) || true
fi
(cd "$REPO" && python3 de.py secret-get youtube "$HOME/.youtube-mcp/token.json" >/dev/null 2>&1) || true
(cd "$REPO" && python3 de.py secret-get google "$HOME/.cache/g.json" >/dev/null 2>&1 \
  && python3 -c "import json,os; g=json.load(open(os.path.expanduser('~/.cache/g.json'))); json.dump({'refresh_token': g['refresh_token']}, open(os.path.expanduser('~/.config/distribution-engine/google_drive_token.json'),'w'))" \
  && rm -f "$HOME/.cache/g.json") || true
# HyperFrames CLI to the Mac's version (cloud/setup.sh pins the same one, so a fresh environment build skips this)
HFV=0.9.106; [ "$(hyperframes --version 2>/dev/null | tail -1)" = "$HFV" ] || npm install -g --silent "hyperframes@$HFV" >/dev/null 2>&1 || true
cd "$REPO" && python3 de.py cloud start --note "${DE_RUN_NOTE:-}" >/dev/null
# proof of life while this run works (the dispatcher waits as long as it beats, and calls it dead after 25 quiet min);
# started before the worker, because pulling big footage from Drive can itself take a while
# 2026-12-02: the old `a || nohup setsid … &` left a forked copy of THIS script waiting on the heartbeat with the
# caller's stdout open, so `bash cloud/bootstrap.sh | tail` never returned and every run lost 10 min. Now the whole
# background group points at /dev/null and execs into the heartbeat, so nothing holds the caller's pipe.
{ pgrep -f cloud/heartbeat.sh >/dev/null || exec nohup setsid bash "$REPO/cloud/heartbeat.sh"; } </dev/null >/dev/null 2>&1 &
python3 de.py worker --cloud
echo "bootstrap ok"

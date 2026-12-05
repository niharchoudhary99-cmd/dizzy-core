#!/usr/bin/env bash
# One-time (per cloud machine) setup for the "shorts" skill (claude-shorts: long video -> short clips, Remotion
# captions). Run it before the first /shorts use in a run. The Mac has these already (~/.shorts-skill venv,
# remotion/node_modules). Idempotent.
set -e
S="$HOME/.claude/skills/shorts"
[ -d "$S" ] || { echo "shorts skill not synced"; exit 1; }
MARK="$HOME/.cache/shorts-setup.ok"
[ -f "$MARK" ] && { echo "shorts ready"; exit 0; }
V="$HOME/.shorts-skill"
[ -x "$V/bin/python" ] || python3 -m venv "$V" 2>/dev/null || { sudo -n apt-get install -y -qq python3-venv >/dev/null; python3 -m venv "$V"; }
# faster-whisper (CTranslate2, no PyTorch needed), mediapipe face finding, opencv; matplotlib<3.10 (mediapipe import)
"$V/bin/pip" install -q --disable-pip-version-check faster-whisper mediapipe numpy opencv-python-headless "matplotlib<3.10"
command -v jq >/dev/null || sudo -n apt-get install -y -qq jq >/dev/null 2>&1 || true
(cd "$S/remotion" && npm install --silent >/dev/null 2>&1)   # Remotion fetches its headless Chrome on the first render
mkdir -p "$(dirname "$MARK")" && touch "$MARK" && echo "shorts ready"

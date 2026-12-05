#!/usr/bin/env bash
# One-time (per cloud machine) setup for the ghost-editor skill: run it before the first ghost-editor use in a run.
# The Mac has these already (~/.local/bin/whisper via pipx, ~/.venvs/media, the restored library). Idempotent: a
# second call in the same run returns at once.
set -e
S="$HOME/.claude/skills/ghost-editor"
[ -d "$S" ] || { echo "ghost-editor skill not synced"; exit 1; }
MARK="$HOME/.cache/ghost-setup.ok"
[ -f "$MARK" ] && { echo "ghost-editor ready"; exit 0; }
PY=python3
# python libs ghost-editor's scripts import (doctor.sh: numpy, opencv with FaceDetectorYN, pillow, google-genai)
$PY -m pip install -q "numpy" "opencv-python-headless" "pillow" "google-genai" 2>/dev/null \
  || $PY -m pip install -q --break-system-packages "numpy" "opencv-python-headless" "pillow" "google-genai"
# openai-whisper CLI (ghost-editor's transcribe.py backend), CPU torch
if ! command -v whisper >/dev/null; then
  $PY -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu 2>/dev/null \
    || $PY -m pip install -q --break-system-packages torch --index-url https://download.pytorch.org/whl/cpu
  $PY -m pip install -q openai-whisper 2>/dev/null || $PY -m pip install -q --break-system-packages openai-whisper
fi
# SFX kit + music beds (not synced through git: they're ~120 MB; Mixkit and friends, free licences)
(cd "$S" && $PY scripts/library_restore.py --sfx-only >/dev/null && $PY scripts/library_restore.py --music-only >/dev/null) || true
# Gemini key for the B-roll people/line checks, if Nihar has saved one (cloud.env exports it as GEMINI_API_KEY)
GK="$HOME/.config/distribution-engine/gemini_key"
if [ -s "$GK" ]; then  # ghost-editor reads GEMINI_API_KEY from its own .env (never synced back: skills_sync skips .env)
  umask 077; printf 'GEMINI_API_KEY=%s\n' "$(tr -d '\n' < "$GK")" > "$S/.env"
else echo "note: no Gemini key: ghost-editor's stock B-roll checks can't run; use his own B-roll library or none"; fi
bash "$S/scripts/doctor.sh" 2>&1 | grep -E "MISS" || true
mkdir -p "$(dirname "$MARK")" && touch "$MARK" && echo "ghost-editor ready"

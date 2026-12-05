#!/usr/bin/env bash
# First-use setup for the video skills that need more than files: `bash cloud/skill_setup.sh <skill> [<skill> ...]`
# Run it in a cloud run before using one of these (the Mac is already set up). Each is idempotent.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
for s in "$@"; do
  case "$s" in
    ghost-editor) bash "$HERE/ghost_setup.sh" ;;
    shorts)       bash "$HERE/shorts_setup.sh" ;;
    effects)      (cd "$HOME/.claude/skills/effects" && bash scripts/setup.sh) ;;           # .venv inside the skill (mediapipe, opencv)
    herk)         bash "$HERE/herk_setup.sh" ;;                                          # kit for cut-silences, cut-mistakes, short-form-edit, style-library...
    cut-silences|cut-mistakes|edit-video|short-form-edit|style-library|video-storytelling|motion-showreel|hyperframes-video-beats|make-a-video) bash "$HERE/herk_setup.sh" ;;
    sound|real-sfx|earshot|real-sound) bash "$HERE/sound_setup.sh" "${@:2}" ;;                 # SFX library + real-sfx index + earshot (--listen for its ears)
    rea-video)    # reference-video breakdowns (JuneYaooo/rea-video, pinned); optional Gemini key for its vision checks
                  [ -x "$HOME/.venvs/rea-video/bin/rea-video" ] || { python3 -m venv "$HOME/.venvs/rea-video" && "$HOME/.venvs/rea-video/bin/python" -m pip install -q "rea-video[ocr] @ git+https://github.com/JuneYaooo/rea-video@14438825700334edff1292d09ede43dc4213018b"; }
                  mkdir -p "$HOME/.local/bin" && ln -sfn "$HOME/.venvs/rea-video/bin/rea-video" "$HOME/.local/bin/rea-video"
                  GK="$HOME/.config/distribution-engine/gemini_key"; E="$HOME/.config/rea-video/.env"
                  if [ -s "$GK" ] && [ ! -s "$E" ]; then mkdir -p "$(dirname "$E")"; (umask 077; printf 'GEMINI_API_KEY=%s\n' "$(cat "$GK")" > "$E"); fi
                  export PATH="$HOME/.local/bin:$PATH" ;;
    heditor)      bash "$HOME/.claude/skills/heditor/scripts/setup.sh" && echo "then: . ~/.heditor/env.sh" ;;  # ~/.heditor (venv, Chrome, fonts, models)
    *)            echo "$s: no setup needed (files only)" ;;
  esac
done

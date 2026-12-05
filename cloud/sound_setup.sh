#!/usr/bin/env bash
# First-use setup for the sound tools in a cloud run: `bash cloud/skill_setup.sh sound [--listen]`.
#  - the real-SFX library (CC0 recordings from Openverse; exactly the files in cloud/sfx_manifest.json, sha-checked)
#  - the real-sfx skill pointed at it (config.json + its index; the Mac's copies hold Mac paths, so never synced)
#  - earshot at the commit vetted on the Mac (base install: make sounds, recipes, film kits, measure).
#    --listen adds its listening models (CPU torch + ~1.1 GB of models): only when a run must rank or critique audio.
# Idempotent.
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SHA=7a7f7c5c70d4a763a1eca4b3666af7c77e313f97   # earshot commit vetted on the Mac 2026-11-30
LIB="$HOME/Movies/DE Library/SFX/real"
S="$HOME/.claude/skills/real-sfx"
V="$HOME/.venvs/earshot"
python3 -I "$REPO/tools/audio/sfx_library.py" fetch
if [ -d "$S" ]; then
  python3 -m pip install -q --disable-pip-version-check numpy >/dev/null 2>&1 || true
  python3 - "$S" "$LIB" <<'PY'
import json, sys
s, lib = sys.argv[1:3]
cfg = {"libraries": [{"name": "dizzy-real", "path": lib, "tier": "main"}],
       "uisfx": {"path": "vendor/node_modules/uisfx", "default_pack": "studio"},
       "skip_dir_names": ["_mister horse previews"], "index_path": "library_index.json"}
json.dump(cfg, open(f"{s}/config.json", "w"), indent=2)
PY
  [ -f "$S/library_index.json" ] || (cd "$S" && python3 scripts/build_index.py >/dev/null)
  echo "real-sfx ready ($(cd "$S" && python3 -c "import json;print(len(json.load(open('library_index.json')).get('items',[])))" 2>/dev/null) sounds)"
fi
if [ ! -x "$V/bin/earshot" ]; then
  python3 -m venv "$V" 2>/dev/null || { sudo -n apt-get install -y -qq python3-venv >/dev/null; python3 -m venv "$V"; }
  "$V/bin/pip" install -q --disable-pip-version-check "earshot[measure] @ git+https://github.com/Leonxlnx/earshot@$SHA"
fi
if [ "$1" = "--listen" ] && ! "$V/bin/python" -c "import torch" 2>/dev/null; then
  "$V/bin/pip" install -q --disable-pip-version-check torch --index-url https://download.pytorch.org/whl/cpu
  "$V/bin/pip" install -q --disable-pip-version-check "earshot[listen,measure] @ git+https://github.com/Leonxlnx/earshot@$SHA"
  "$V/bin/earshot" doctor --fetch >/dev/null
fi
echo "earshot ready: $V/bin/earshot"

#!/usr/bin/env bash
# Start of every Dizzy cloud run on a Launchpad™ client's account. This brain repo is the routine's only source:
# it fetches the latest Dizzy core (so every update Nihar ships reaches this account on its next run), then hands
# over to the core's own start script. Nothing here needs editing.
set -e
BRAIN="$(cd "$(dirname "$0")" && pwd)"; export DE_BRAIN_DIR="$BRAIN"
CORE="$HOME/Documents/distribution-engine-core"
URL=$(python3 -c "import json; print(json.load(open('$BRAIN/client.json')).get('core_repo',''))")
[ -n "$DIZZY_CORE_TOKEN" ] && URL="${URL/https:\/\//https://x-access-token:$DIZZY_CORE_TOKEN@}"
if [ -d "$CORE/.git" ]; then git -C "$CORE" fetch -q --depth 1 origin main && git -C "$CORE" reset -q --hard origin/main
else git clone -q --depth 1 "$URL" "$CORE"; fi
git -C "$CORE" remote set-url origin "$(python3 -c "import json; print(json.load(open('$BRAIN/client.json')).get('core_repo',''))")"
cd "$CORE" && exec bash cloud/bootstrap.sh

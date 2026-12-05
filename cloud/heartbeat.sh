#!/usr/bin/env bash
# Proof of life for the dispatcher (started in the background by bootstrap.sh). Every 4 min, while this run is really
# working, it tells de-api "beat". Working = the agent's session log was written in the last 10 min, or a render /
# transcription / build is running, or a work file changed. A run that stopped (usage limit, crash, or the agent ended
# its turn with nothing left running) goes quiet, and the dispatcher treats 25 quiet minutes as dead. Stops after 6 h.
REPO="$(cd "$(dirname "$0")/.." && pwd)"
end=$((SECONDS + 6 * 3600))
while [ $SECONDS -lt $end ]; do
  busy=""
  find "$HOME/.claude/projects" -name "*.jsonl" -newermt "-10 minutes" 2>/dev/null | head -1 | grep -q . && busy=log
  [ -z "$busy" ] && pgrep -f "ffmpeg|whisper-cli|hyperframes|editor\.py|face\.py|chrome-headless|music_tag|earshot|remotion|de\.py worker" >/dev/null && busy=proc
  [ -z "$busy" ] && find "$REPO/work" "$HOME/Movies" -type f -newermt "-10 minutes" 2>/dev/null | head -1 | grep -q . && busy=files
  [ -n "$busy" ] && (cd "$REPO" && python3 -I de.py cloud beat --note "$busy" >/dev/null 2>&1)
  sleep 240
done

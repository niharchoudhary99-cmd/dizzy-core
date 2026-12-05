#!/usr/bin/env bash
# End of every cloud run: save the vault and Dizzy's state back to GitHub, tidy Drive, release the run lock.
REPO="$(cd "$(dirname "$0")/.." && pwd)"; V="$HOME/Documents/Nihar AI Brain"; export DE_CLOUD=1
CLIENT=$(python3 -c "import json,os; print(1 if json.load(open(os.path.expanduser('~/.config/distribution-engine/config.json'))).get('client') else 0)" 2>/dev/null || echo 0)
[ "$CLIENT" = 1 ] && V="$HOME/Documents/Dizzy Brain"   # a client's state/ and library/ live in its brain repo too
save() { git -C "$1" add -A $2 && { git -C "$1" diff --cached --quiet || git -C "$1" commit -q -m "$3"; }
         # land on main, so the next run (which starts from main) sees this run's state; fall back to the session branch
         { git -C "$1" pull -q --rebase --autostash origin main && git -C "$1" push -q origin HEAD:main; } || \
         { git -C "$1" rebase --abort 2>/dev/null; git -C "$1" pull -q --rebase --autostash && git -C "$1" push -q; }; }
# every take that ended without drafts (B-roll, unusable, held) is reported to Nihar in one message (2026-12-02)
(cd "$REPO" && python3 de.py takes --notify >/dev/null 2>&1) || echo "take report failed" >&2
save "$V" "" "Dizzy cloud run $(date -u +%F\ %H:%M)" || echo "vault save failed" >&2
[ "$CLIENT" = 1 ] || save "$REPO" "library state" "Dizzy state $(date -u +%F\ %H:%M)" || echo "engine save failed" >&2
# backstop (2026-12-02): a request closed as "answered" whose reply promised a draft is reopened as deferred, and the
# run is marked partial so the dispatcher starts the next run for it straight away
cd "$REPO" && R=$(python3 de.py promise-check 2>/dev/null); NOTE="${1:-ok}"
case "$R" in *"'reopened': ["[0-9]*) echo "promise-check reopened work you promised but didn't deliver: $R" >&2; NOTE="partial: $R";; esac
python3 de.py cloud done --note "$NOTE" >/dev/null
echo "finish ok"

#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
#
# tools/linux/hw/run-workflows.sh — the workflows of docs/WORKFLOWS.md on the device, by panel-key injection (tabby-v2.0)
#
# Purpose
#   run-workflows.sh URL OUT BUILD
#     1. a Full backup through the page at URL (the firmware on the device), OUT/workflows-before.json
#     2. the Wrong Room song into slot 6 (only if that slot is empty), as rc-validate.py's screen step does
#     3. tools/linux/hw/run-screen.py --tour tools/linux/hw/workflows-tour.json: W1 to W9 by remote panel keys, the screen
#        copy read back at every step (OUT/workflows-shots/<step>.rgb565)
#     4. TABBY_TOUR=... tools/linux/screens.mjs --match: the simulator walks the same presses; every picture compared
#     5. the song in slot 6 deleted; the backup of step 1 restored and verified (the owner's project as it was)
#   Exit 0 only when 1 to 5 all passed. A failure in 1 stops before anything is written.
#
# Version: 0.1
#
# Revision log
#   v0.1  2026-12-14  First version (the owner's order of 2026-12-10: every workflow on the device, the screen read back).
"$(dirname "$(readlink -f "$0")")/../../../scripts/oc_guard.sh" "$0"; oc=$?; [ $oc -eq 0 ] || exit $(( oc == 64 ? 0 : oc ))   # OC-GUARD: the Orange Cat soak rule, before anything else
URL=$1; OUT=$2; BUILD=$3
[ -n "$URL" ] && [ -n "$OUT" ] || { echo "usage: run-workflows.sh URL OUT BUILD"; exit 2; }
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); HW=$ROOT/tools/linux/hw
PY=${TABBY_HW_PYTHON:-$HOME/fm1-hw/hwvenv/bin/python3}
mkdir -p "$OUT/workflows-shots"; OUT=$(cd "$OUT" && pwd); SHOTS=$OUT/workflows-shots; LOG=$OUT/workflows-workbench.log
say() { echo "$(date -u +%H:%M:%S) $*"; }
link="import sys; sys.path.insert(0, '$HW'); import tabby_link as T, time; l = T.Link(); time.sleep(0.3)"
rc=0

say "1. backup"
timeout 1200 node "$HW/workbench.mjs" backup --url "$URL" --file "$OUT/workflows-before.json" --log "$LOG" > "$OUT/workflows-backup.txt" 2>&1
grep -q '"ok": *true' "$OUT/workflows-backup.txt" || { say "FAIL backup: $(tail -c 300 "$OUT/workflows-backup.txt")"; exit 1; }
say "PASS backup: $(grep -o '"message": *"[^"]*"' "$OUT/workflows-backup.txt" | head -1)"

say "2. the song in slot 6"
empty=$(timeout 60 "$PY" -c "$link
try:
    l.stop_song(); l.select_song(5); print('HOLDS A SONG')
except T.DeviceError:
    print('EMPTY')
l.close()" 2>&1)
if ! echo "$empty" | grep -q EMPTY; then say "FAIL slot 6 is not empty: the walk's song cannot be written ($empty)"; exit 1; fi
(cd "$ROOT" && node "$HW/rig-song.mjs" tests/midi-import/fixtures/wrong-room-all.mid --loop) > "$SHOTS/wrong-room-song.json"
timeout 600 node "$HW/workbench.mjs" song --url "$URL" --song-json "$SHOTS/wrong-room-song.json" --slot 5 --log "$LOG" > "$OUT/workflows-song.txt" 2>&1 || { say "FAIL the song could not be written"; rc=1; }

if [ $rc -eq 0 ]; then
  say "3. W1 to W9 on the device"
  timeout 2400 "$PY" "$HW/run-screen.py" --tour "$HW/workflows-tour.json" --out "$SHOTS" --song wrong-room-song.json --build "$BUILD" > "$OUT/workflows-device.txt" 2>&1 || rc=1
  tail -3 "$OUT/workflows-device.txt"
  if [ $rc -eq 0 ]; then
    say "4. the simulator walks the same presses; every picture compared"
    (cd "$ROOT" && TABBY_TOUR="$HW/workflows-tour.json" timeout 900 node tools/linux/screens.mjs --match "$SHOTS") > "$OUT/workflows-compare.txt" 2>&1 || rc=1
    grep -E "^(PASS|FAIL)" "$OUT/workflows-compare.txt" | tail -12
  fi
fi

say "5. the song deleted, the backup restored and verified"
timeout 120 "$PY" -c "$link
l.stop_song(); time.sleep(0.5)
try:
    l.remote(16, 2)
except Exception:
    pass
try:
    l.select_song(6)
except T.DeviceError:
    pass
l.song_delete(5); l.close()" > "$OUT/workflows-delete.txt" 2>&1 || say "the song delete said: $(tail -c 200 "$OUT/workflows-delete.txt")"
timeout 1800 node "$HW/workbench.mjs" restore --url "$URL" --file "$OUT/workflows-before.json" --log "$LOG" > "$OUT/workflows-restore.txt" 2>&1
grep -q '"pass": *true' "$OUT/workflows-restore.txt" && say "PASS restore" || { say "FAIL restore: $(tail -c 300 "$OUT/workflows-restore.txt")"; rc=1; }
timeout 1200 node "$HW/workbench.mjs" verify --url "$URL" --file "$OUT/workflows-before.json" --log "$LOG" > "$OUT/workflows-verify.txt" 2>&1
grep -q '"pass": *true' "$OUT/workflows-verify.txt" && say "PASS verify: $(grep -o '"message": *"[^"]*"' "$OUT/workflows-verify.txt" | head -1)" || { say "FAIL verify: $(tail -c 300 "$OUT/workflows-verify.txt")"; rc=1; }
say "run-workflows: exit $rc"
exit $rc

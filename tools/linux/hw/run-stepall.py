#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-stepall.py — the STEP page: all notes of a step changed together (tabby-v1.7)

Purpose (docs/CONTROL-MAP.md 12.3 and 20.7; MC707-PARITY item 10; the owner's order of 2026-11-28)
    With two notes or more on the selected step, K1 one click past the last note chooses ALL; K2 (velocity), K3
    (start) and K4 (length) then change every note of the step by the same amount, each within its own limits, and
    one undo takes the turn back. K1 back to the left chooses single notes again; K1 on single notes is as before.

What each check has to SEE (the test song in --song; track 1's clip 1 opened on the STEP page with remote op 16, its
first bar emptied, three notes entered on step 1 with three keys; every note read back with remote op 15: pitch,
velocity, start, length)
    1. Three notes on step 1.
    2. K1 to the last note (two clicks), K2 +3: only ONE note's velocity is 3 higher (K1 on single notes as before).
    3. K1 one click further (ALL), K2 +5: all three velocities are 5 higher than before the turn.
    4. Still ALL: K3 +2: all three starts are 20 units later; K4 +1: all three lengths are 60 units longer.
    5. Still ALL: K2 +127: every velocity is 127 (each stops at its own limit, none wraps).
    6. FX once: the velocities are what they were before that turn (one undo for the turn).
    7. K1 one click left (the last note again), K2 -4: only one note changes.
    8. A step with one note: K1 +3, K2 +2: that note's velocity is 2 higher (no ALL with one note).
    9. The clip is discarded: the song is not unsaved; no audio underrun.

Usage (browser closed)
    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-stepall.py --out DIR [--song 7]

Version: 0.1

Revision log
    v0.1  2026-11-30  First version (not yet run on a device).
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tabby_link as T

K1, K2, K3, K4 = 0, 1, 2, 3
RESULTS = []


def check(ok, what, detail=""):
    RESULTS.append(bool(ok))
    print("%s %s%s" % ("PASS" if ok else "FAIL", what, (" (" + str(detail) + ")") if detail != "" else ""), flush=True)
    return bool(ok)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--song", type=int, default=7)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    l = T.Link(); time.sleep(0.3)
    log = []

    def idle(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            l.messages(20)

    def notes():
        """The selected step's notes by pitch: {pitch: (velocity, start, length)}."""
        s = l.steps_state(); log.append({"selected": s["selected"], "count": s["count"], "notes": s["notes"]})
        return {n["pitch"]: (n["velocity"], n["start"], n["length"]) for n in s["notes"]}

    def turn(knob, detents):
        l.knob(knob, detents); idle(0.35)

    try:
        for _ in range(4):
            try:
                l.remote_status(); break
            except Exception:
                time.sleep(0.3)
        l.release_all(); l.stop_song(); idle(0.5); l.edit_discard(); idle(0.2)
        l.select_song(a.song - 1); idle(0.3)
        h0 = l.health()
        l.edit_open(0, 0); idle(0.4)
        s = l.steps_state()
        for _ in range(3):                                           # PADS SELECT
            if l.steps_state()["toggle"] == 0:
                break
            l.kb_press("SCL"); idle(0.3)   # tabby-v2.0: KNOB BANK + SCALE
        for k in range(16):                                          # the first bar empty
            if s["pads"][k] & 1:
                if l.steps_state()["selected"] != k:
                    l.pad(k); idle(0.25)
                l.kb_press("ENV"); idle(0.3)   # tabby-v2.0: KNOB BANK + CHORD clears the step
        if l.steps_state()["selected"] != 0:
            if l.steps_state()["selected"] != 255:
                l.pad(l.steps_state()["selected"]); idle(0.25)
            l.pad(0); idle(0.3)
        for ident in (0, 4, 7):                                      # three notes on step 1
            l.key(1, ident, 90); idle(0.08); l.key(1, ident, 0); idle(0.25)
        n0 = notes()
        check(len(n0) == 3 and l.steps_state()["selected"] == 0, "three notes on step 1", n0)
        # 2. K1 on single notes, as before
        turn(K1, -6); turn(K1, 2); turn(K2, 3); n1 = notes()
        changed = [p_ for p_ in n0 if n1.get(p_) != n0[p_]]
        check(len(changed) == 1 and n1[changed[0]][0] == n0[changed[0]][0] + 3, "K1 on the last note, K2 +3: one note's velocity is 3 higher, the others are as they were", (n0, n1))
        # 3. ALL: velocity
        turn(K1, 1); turn(K2, 5); n2 = notes()
        check(len(n2) == 3 and all(n2[p_][0] == n1[p_][0] + 5 and n2[p_][1:] == n1[p_][1:] for p_ in n1), "K1 one click past the last note (ALL), K2 +5: all three velocities are 5 higher", (n1, n2))
        # 4. ALL: start and length
        turn(K3, 2); n3 = notes()
        check(all(n3[p_][1] == n2[p_][1] + 20 and n3[p_][0] == n2[p_][0] and n3[p_][2] == n2[p_][2] for p_ in n2), "ALL, K3 +2: all three starts are 20 units later", (n2, n3))
        turn(K4, 1); n4 = notes()
        check(all(n4[p_][2] == n3[p_][2] + 60 and n4[p_][:2] == n3[p_][:2] for p_ in n3), "ALL, K4 +1: all three lengths are 60 units longer", (n3, n4))
        # 5. limits
        turn(K2, 127); n5 = notes()
        check(len(n5) == 3 and all(v[0] == 127 for v in n5.values()), "ALL, K2 +127: every velocity is 127", n5)
        # 6. one undo for the turn
        l.undo(); idle(0.4); n6 = notes()
        check(n6 == n4, "UNDO (the TRANSPORT bank) once: the velocities are what they were before that turn", (n4, n6))
        # 7. back to a single note
        turn(K1, -1); turn(K2, -4); n7 = notes()
        changed = [p_ for p_ in n6 if n7.get(p_) != n6[p_]]
        check(len(changed) == 1 and n7[changed[0]][0] == n6[changed[0]][0] - 4, "K1 one click left (the last note again), K2 -4: only one note changes", (n6, n7))
        # 8. one note: no ALL
        l.pad(0); idle(0.25); l.pad(4); idle(0.3)
        l.key(1, 2, 90); idle(0.08); l.key(1, 2, 0); idle(0.3)
        m0 = notes(); turn(K1, 3); turn(K2, 2); m1 = notes()
        check(len(m0) == 1 and len(m1) == 1 and list(m1.values())[0][0] == list(m0.values())[0][0] + 2, "a step with one note: K1 +3, K2 +2: that note's velocity is 2 higher", (m0, m1))
        # 9. as it was
        l.edit_discard(); idle(0.4); l.show_page("overview"); idle(0.2)
        u = l.setup_state(); h = l.health()
        check(not u["unsaved"], "the clip is discarded: the song is not unsaved")
        check(h["underruns"] == h0["underruns"] and h["dma_overruns"] == h0["dma_overruns"], "no audio underrun, no DMA overrun during the test")
    finally:
        try:
            l.release_all(); l.stop_song(); l.edit_discard(); l.show_page("overview")
        except Exception:
            pass
        l.close()
    json.dump({"states": log}, open(os.path.join(a.out, "stepall.json"), "w"), indent=1)
    bad = RESULTS.count(False)
    print("%s all notes of a step: %d of %d checks passed" % ("PASS" if RESULTS and not bad else "FAIL", len(RESULTS) - bad, len(RESULTS)))
    return 0 if RESULTS and not bad else 1


if __name__ == "__main__":
    sys.exit(main())

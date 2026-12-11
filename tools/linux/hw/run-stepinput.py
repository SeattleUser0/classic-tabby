#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-stepinput.py — the STEP page's third pad mode: step input that moves on by itself (tabby-v1.6)

Purpose (docs/CONTROL-MAP.md 12.1 and 20.7; the owner's word of 2026-11-27)
    SCALE goes round PADS SELECT, PADS TOGGLE, PADS INPUT. In PADS INPUT a key is entered on the selected step, and
    when the last held key is let go the next step is selected by itself; the selected step's pad is a rest; while
    KNOB BANK is held the step stays; after the clip's last step the input goes on at step 1.

What each check has to SEE (the test song of tools/linux/hw/clips-song.mjs in --song; track 1's clip 1 opened on the
STEP page with remote op 16; everything read back with remote op 15, tabby_link.steps_state):
    1. SCALE three times from PADS SELECT: the mode reads 1, 2, 0.
    2. PADS INPUT, step 1 selected, eight keys one after the other: after each key the selected step is one further
       (2 to 9); then, in PADS SELECT, each of the steps 1 to 8 holds exactly one note, and it is the key that was
       played for it (the page's current note after that key).
    3. A chord: three keys held together on step 9, let go: the selected step is 10 (it moved once), step 9 holds 3 notes.
    4. A rest: the selected step's pad (10): the selected step is 11, step 10 holds no note.
    5. KNOB BANK held, two keys one after the other: the selected step is still 11; KNOB BANK let go: 12; step 11
       holds 2 notes.
    6. The clip's last step selected, one key: the selected step is 1, the bar shown is 1.
    7. While the song plays: step 3 selected, one key: the selected step is 4, the song still plays.
    8. The clip is discarded: the song is as it was (not unsaved); no audio underrun during the test.

Usage (browser closed)
    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-stepinput.py --out DIR [--song 7]

Version: 0.1

Revision log
    v0.1  2026-11-28  First version.
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tabby_link as T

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

    def st():
        s = l.steps_state(); log.append({k: s[k] for k in ("selected", "bar", "toggle", "note", "events", "count", "pads", "steps")}); return s

    def key(ident, hold=0.08):
        l.key(1, ident, 100); idle(hold); l.key(1, ident, 0); idle(0.25)

    def mode(want):
        for _ in range(3):
            if st()["toggle"] == want:
                return True
            l.kb_press("SCL"); idle(0.3)
        return st()["toggle"] == want

    def select(step):
        """Select a step (0-based) of bar 1 by its pad; in PADS INPUT the selected step's own pad would be a rest."""
        if st()["selected"] != step:
            l.pad(step); idle(0.3)
        return st()["selected"] == step

    def notes_of(step):
        """In PADS SELECT: the notes on a step (its pitches) and the pad's "holds notes" bit."""
        mode(0)
        if st()["selected"] == step:
            l.pad(step); idle(0.25)                                 # the same pad again deselects
        l.pad(step); idle(0.3)
        s = st()
        return s["count"], [n["pitch"] for n in s["notes"]], bool(s["pads"][step] & 1)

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
        s = st(); steps = s["steps"]
        check(s["page_name"] == "STEP" and steps >= 16, "the STEP page on track 1's clip 1 (%d steps)" % steps, (s["page_name"], steps))
        # every note of the first bar out of the way: the test needs empty steps (the clip is discarded at the end)
        mode(0)
        for k in range(16):
            if s["pads"][k] & 1:
                if st()["selected"] != k:
                    l.pad(k); idle(0.25)
                l.kb_press("ENV"); idle(0.3)   # tabby-v2.0: KNOB BANK + CHORD clears the step
        if st()["selected"] != 255:
            l.pad(st()["selected"]); idle(0.25)
        s = st()
        check(not any(x & 1 for x in s["pads"][:16]) and s["selected"] == 255, "the bar's 16 steps are empty and no step is selected", s["pads"][:16])

        # 1. SCALE goes round
        seen = []
        for _ in range(3):
            l.kb_press("SCL"); idle(0.3); seen.append(st()["toggle"])
        check(seen == [1, 2, 0], "KNOB BANK + SCALE three times from PADS SELECT: TOGGLE, INPUT, SELECT", seen)

        # 2. eight keys, eight steps
        ok = mode(2) and select(0)
        moved = []; played = []
        for k, ident in enumerate((0, 2, 4, 5, 7, 9, 11, 12)):
            key(ident); s = st(); moved.append(s["selected"]); played.append(s["note"])
        check(ok and moved == list(range(1, 9)), "PADS INPUT, step 1 selected, eight keys one after the other: after each the next step is selected (2 to 9)", [m + 1 for m in moved])
        held = [notes_of(k) for k in range(8)]
        check(all(c == 1 and pp == [played[k]] and bit for k, (c, pp, bit) in enumerate(held)), "each of the steps 1 to 8 holds exactly the note that was played for it",
              "played %s; on the steps %s" % (played, [pp for _, pp, _ in held]))

        # 3. a chord
        ok = mode(2) and select(8)
        for ident in (0, 4, 7):
            l.key(1, ident, 100); idle(0.06)
        idle(0.2); during = st()["selected"]
        for ident in (0, 4, 7):
            l.key(1, ident, 0); idle(0.06)
        idle(0.3); after = st()["selected"]
        c, pp, _ = notes_of(8)
        check(ok and during == 8 and after == 9 and c == 3, "three keys held together on step 9: the step stays while they are held, moves on once when they are let go, and holds 3 notes", (during + 1, after + 1, pp))

        # 4. a rest
        ok = mode(2) and select(9)
        l.pad(9); idle(0.3); s = st()
        c, pp, bit = notes_of(9)
        check(ok and s["selected"] == 10 and c == 0 and not bit, "the selected step's pad is a rest: step 11 is selected, step 10 holds no note", (s["selected"] + 1, pp))

        # 5. KNOB BANK holds the step
        ok = mode(2) and select(10)
        l.key(0, l.PANEL["SHIFT"], 1); idle(0.15)
        key(0); key(4); held_at = st()["selected"]
        l.key(0, l.PANEL["SHIFT"], 0); idle(0.4); after = st()["selected"]
        c, pp, _ = notes_of(10)
        check(ok and held_at == 10 and after == 11 and c == 2, "KNOB BANK held, two keys one after the other: the step stays; KNOB BANK let go: it moves on; step 11 holds 2 notes", (held_at + 1, after + 1, pp))

        # 6. the wrap at the clip's end
        ok = mode(2)
        while st()["bar"] < (steps - 1) // 16:
            l.press("OCT_UP"); idle(0.3)
        last = (steps - 1) % 16
        if st()["selected"] != steps - 1:
            l.pad(last); idle(0.3)
        was = st()["selected"]
        key(2); s = st()
        check(ok and was == steps - 1 and s["selected"] == 0 and s["bar"] == 0, "the clip's last step (%d) selected, one key: the input goes on at step 1, bar 1" % steps, (was + 1, s["selected"] + 1, s["bar"] + 1))

        # 7. while the song plays
        ok = mode(2) and select(2)
        l.press("PLAY"); idle(1.5)
        playing = l.remote_status()["song_state"]
        key(5); s = st(); still = l.remote_status()["song_state"]
        l.press("PLAY"); idle(0.8)
        check(ok and playing != 0 and still != 0 and s["selected"] == 3 and l.remote_status()["song_state"] == 0, "while the song plays: step 3 selected, one key: step 4 is selected and the song plays on", (playing, still, s["selected"] + 1))

        # 8. as it was
        l.edit_discard(); idle(0.4)
        l.show_page("overview"); idle(0.2)
        u = l.setup_state(); h = l.health()
        check(not u["unsaved"], "the clip is discarded: the song is not unsaved")
        check(h["underruns"] == h0["underruns"] and h["dma_overruns"] == h0["dma_overruns"], "no audio underrun, no DMA overrun during the test")
    finally:
        try:
            l.release_all(); l.stop_song(); l.edit_discard(); l.show_page("overview")
        except Exception:
            pass
        l.close()
    json.dump({"states": log}, open(os.path.join(a.out, "stepinput.json"), "w"), indent=1)
    bad = RESULTS.count(False)
    print("%s step input: %d of %d checks passed" % ("PASS" if RESULTS and not bad else "FAIL", len(RESULTS) - bad, len(RESULTS)))
    return 0 if RESULTS and not bad else 1


if __name__ == "__main__":
    sys.exit(main())

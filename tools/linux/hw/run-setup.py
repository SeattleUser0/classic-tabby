#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-setup.py — tabby-v04.10 on the device: the CLIP SETTING page, the click, the count-in, a stored scene

Purpose
    docs/CONTROL-MAP.md sections 14 to 16, checked on the device with nobody at the panel. Buttons, pads, keys and knobs
    are remote panel events (command 29 op 6); the 4th left button, which cannot be injected, is remote op 16; the page
    is read back with op 17. What the device plays is read from its TRS MIDI out on the DIN input, and the internal
    click from the audio interface. The song must be the one of tools/linux/hw/clips-song.mjs imported with
    {"record":"scenes","loop":true,"rowSteps":16}; the run adds two clips and one scene to it and saves them (import the
    song again for a clean start).

    Checked: EDIT on an empty pad makes a clip; CLIP SETTING opens on it; LENGTH 16 to 8 steps is heard (the clip's note
    twice a cycle); a scene pad held stores what plays, and recalling it plays it; the save; COPY TO PAD; the song's
    click as a MIDI note in time with the song, the count-in before a take with the song's Start after it; the internal
    click on the audio output; everything switched off again at the end; the audio counters.

Usage (browser closed)
    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-setup.py --song N --out DIR

Version: 0.19

Revision log
    v0.19 2026-12-15  tabby-v2.0: CLIP SETTING by SEQ held (FX on SCENES), CLIPS and SCENES by PAD BANK, the pads' mode on STEP by
                      KNOB BANK + SCALE; COPY TO PAD from CLIPS (tabby-v2.0-preview-rc1 went to SCENES and stopped: the remote
                      COPY was refused off the page); EVENT LEAD is the last line but two from tabby-v1.8 (NAME).
    v0.18 2026-12-01  A second reader of the click (tabby-v1.7-rc3: since the test computer's power failure the audio
                      interface delivers digital silence on all 8 inputs, not even their noise; the SMK-37's click
                      was there): every capture is also recorded from the SMK-37's own USB audio (hw:Open), and
                      that recording is judged when the interface's is digital silence. The line says which was read.
    v0.17 2026-11-30  tabby-v1.7: SCENE CH is the last line; EVENT LEAD the last but one.
    v0.15 2026-11-23  tabby-v1.4: a scene is stored with SEQ REC held and an empty pad; a pad held alone stores nothing.
    v0.13 2026-11-18  tabby-v1.0.2: the line EVENT LEAD (skipped on firmware that does not report it).
    v0.14 2026-11-20  The count-in check allows 4.0 ms between the cycle and the time from the first click to Start (Start is
                      not a timed event: one control pass), saves the DIN capture (setup-din.csv) and
                      says every figure and the device's own count of late sends (docs/BUILD.md 66.3).
    v0.12 2026-11-18  tabby-v04.20: DIRECTION REVERSE heard on MIDI out.
    v0.11 2026-11-17  tabby-v04.19: STEP SIZE 1/8 heard on MIDI out.
    v0.10 2026-11-17  tabby-v04.17: SHUFFLE and PLAY QUANTIZE heard on MIDI out (a second note 150 units late on step 2);
                      DELETE CLIP is found from the number of lines, not by a fixed index.
    v0.9  2026-11-17  Two more tool errors, found in the tabby-v04.15-rc2 run: the takes of the click checks ran on clip 1,
                      which the scenes leave after two bars (the take ends by design; the tool's next REC armed one), and
                      the K1 check assumed the knob's value of a fresh start. The internal-click check reports what the
                      device did during the capture (selection, take, count-in, notes).
    v0.8  2026-11-17  A tool error in the tabby-v04.15-rc1 run: FX opens CLIP SETTING on its first line, so after going to
                      CLIPS and back the tool turned LENGTH instead of TRANSPOSE and pressed the 4th left button on
                      the wrong line; the copy stayed, was still reserved, and its notes hid the internal click.
    v0.7  2026-11-17  tabby-v04.15: TRANSPOSE heard on MIDI out; DELETE CLIP asks twice, refuses a clip a scene uses, deletes
                      the copy; the song's lines are addressed from the end of the list.
    v0.6  2026-11-17  tabby-v04.14: CLICK LEVEL measured on the audio output at LOW, MID and HIGH; the controller number of
                      K1 set on the second page and seen on MIDI out.
    v0.5  2026-11-16  tabby-v04.13: the page's lines moved again (PROGRAM, BANK MSB, BANK LSB follow TIMES).
    v0.4  2026-11-16  The internal click is found against the noise floor, not against the loudest sound (the song's notes are
                      eight times louder than the click and hid it in the second device run).
    v0.3  2026-11-16  Two tool errors of the first device run: the cycle was taken from MIDI clock pulses that included the
                      time before PLAY (it is now twice the note spacing of the 8-step clip), and the internal click
                      was looked for on inputs 1 and 2 with a capture that ended early (now arecord, inputs 3 and 4,
                      where the SMK-37 is). The count-in must end within 1 ms of the beat (tabby-v04.11).
    v0.2  2026-11-16  tabby-v04.11: the page's lines moved (the chain's three lines follow LENGTH).
    v0.1  2026-11-16  First version.
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tabby_link as T

RESULTS = []
K1, K2, K5 = 0, 1, 4


def check(ok, what, detail=""):
    RESULTS.append({"pass": bool(ok), "what": what, "detail": str(detail)})
    print("%s %s%s" % ("PASS" if ok else "FAIL", what, (" (" + str(detail) + ")") if detail != "" else ""), flush=True)
    return ok


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--song", type=int, required=True)
    p.add_argument("--din", default="H4MIDI-WC Port 1")
    p.add_argument("--no-audio", action="store_true", help="skip the internal click on the audio interface")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    din = T.Monitor(a.din); din.start()
    l = T.Link()
    measured = {}

    def idle(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            l.messages(20)

    def since(t, pred):
        return [(x, m) for x, m in list(din.messages) if x > t and pred(m)]

    def row(n):
        s = l.setup_state()
        if n >= 8:
            n += s["rows"] - 8 - s.get("song_lines", 10)   # v0.7: the song's lines are the last ten (eleven from tabby-v1.0.2); lines added to the clip's page move them
        if n != s["row"]:
            l.knob(K5, n - s["row"]); idle(0.2)

    def setting(row_index, name, want):
        row(row_index)
        for _ in range(140):
            v = l.setup_state()[name]
            if v == want:
                return True
            l.knob(K1, 1 if want > v else -1); idle(0.06)
        return False

    try:
        for _ in range(4):
            try:
                l.remote_status(); break
            except Exception:
                time.sleep(0.3)
        l.release_all(); l.stop_song(); idle(0.5)
        l.edit_discard()
        l.show_page("overview")
        l.select_song(a.song - 1); idle(0.3)
        h0 = l.health()
        l.to_page("CLIPS"); idle(0.4)
        c = l.clips_state()
        if c["track"] != 0:
            l.shift_pad(0); idle(0.3); c = l.clips_state()
        empty = next((i for i, q in enumerate(c["pads"]) if (q["code"] & 7) == 0), None)
        if not check(c["page_name"] == "CLIPS" and empty is not None, "CLIPS, track 1, an empty pad", (c["page_name"], empty)):
            return 1
        # ---- a new clip by EDIT on the empty pad, one note on its first step ----
        l.pad(empty); idle(0.3); l.press("EDIT"); idle(0.4); s = l.steps_state()
        check(s["page_name"] == "STEP" and s["place"] == empty and s["steps"] == 16 and s["events"] == 0 and s["dirty"], "EDIT on the empty pad: a new clip of 16 steps, open on the STEP page, unsaved", (s["page_name"], s["steps"], s["events"]))
        if s["toggle"]:
            l.kb_press("SCL"); idle(0.2)
        l.pad(0); idle(0.2); l.play_key(12, 0.1); idle(0.3); s = l.steps_state()
        pitch = s["notes"][0]["pitch"] if s["notes"] else None
        check(s["events"] == 1 and pitch is not None, "a key puts a note on step 1", s["notes"])
        l.press("EDIT"); idle(0.3)
        # ---- CLIP SETTING: LENGTH ----
        l.setting(); idle(0.4); u = l.setup_state()
        check(u["page_name"] == "SETTING" and u["place"] == empty and u["steps"] == 16 and u["row"] == 0, "FX on CLIPS opens CLIP SETTING on the clip", (u["page_name"], u["place"], u["steps"]))
        l.knob(K1, -8); idle(0.3); u = l.setup_state()
        check(u["steps"] == 8, "K1: LENGTH 8 steps", u["steps"])
        l.setting(); idle(0.3); l.pad(empty); idle(0.3)
        mark = T.now_ns()
        l.press("PLAY"); idle(6.5)
        ch = None
        hits = []
        for t, m in since(mark, lambda m: len(m) == 3 and (m[0] & 0xF0) == 0x90 and m[2] and m[1] == pitch):
            ch = m[0] & 15 if ch is None else ch
            if (m[0] & 15) == ch:
                hits.append(t)
        gaps = [(y - x) / 1e6 for x, y in zip(hits, hits[1:])]
        cycle = 2.0 * sorted(gaps[1:])[len(gaps[1:]) // 2] if len(gaps) >= 4 else None     # v0.3: from the notes themselves
        ok = len(gaps) >= 4 and cycle and all(abs(g - cycle / 2) <= 3.0 for g in gaps)
        check(ok, "the 8-step clip loops twice a cycle: its note every half cycle (%.2f ms by the device's MIDI clock)" % ((cycle or 0) / 2), ["%.2f" % g for g in gaps[:6]])
        measured["cycle_ms"] = round(cycle or 0, 3); measured["clock_ratio"] = round((cycle or 0) / 2000.0, 6)
        # ---- a stored scene ----
        l.to_page("SONG"); idle(0.4); c = l.clips_state(); before = l.setup_state()["scenes"]
        free = next((i for i, q in enumerate(c["pads"]) if (q["code"] & 7) == 0), None)
        if check(c["page_name"] == "SONG" and free is not None, "SCENES: an empty scene pad", (c["page_name"], free)):
            l.pad(free, hold=0.15); idle(0.3)
            check(l.setup_state()["scenes"] == before, "a short press stores nothing")
            l.pad(free, hold=1.2); idle(0.3)
            check(l.setup_state()["scenes"] == before, "v0.15 (tabby-v1.4): the pad held for 1.2 s stores nothing either: one pad alone never stores")
            l.key(0, l.PANEL["REC"], 1); idle(0.15); l.pad(free, hold=0.1); idle(0.1); l.key(0, l.PANEL["REC"], 0); idle(0.3); u = l.setup_state()
            check(u["scenes"] == before + 1 and u["unsaved"], "SEQ REC held and the pad pressed: what plays is stored as scene %d" % (before + 1), u["scenes"])
            l.pad(0); idle(cycle / 1000.0 + 0.3 if cycle else 2.5)          # scene 1: track 1 leaves the new clip
            l.pad(before % 16); idle((cycle or 2000.0) / 1000.0 * 2 + 0.3)
            st = l.remote_status(); t1 = T.now_ns(); idle((cycle or 2000.0) / 1000.0 * 2)
            again = [t for t, m in since(t1, lambda m: len(m) == 3 and m[0] == (0x90 | (ch or 0)) and m[1] == pitch and m[2])]
            ok_new = check(st["row"] == before and len(again) >= 3, "the new scene recalled: it plays, track 1 on the new clip", (st["row"], len(again)))
            if not ok_new:     # v0.16: what the device says then (tabby-v1.4-rc2 failed here once: the row right, no note of track 1)
                try:
                    cs = l.clips_state(); ss = l.song_status(); es = l.steps_state()
                    heard = sorted(set((m[0] & 15, m[1]) for t, m in since(t1, lambda m: len(m) == 3 and (m[0] & 0xf0) == 0x90 and m[2])))
                    print("     at the failure: status %s; song %s; pads of the page %s; the editor: track %s place %s unsaved %s recording %s; notes heard since the recall (channel, pitch): %s" % (
                        l.remote_status(), ss, [q["code"] for q in cs["pads"]], es.get("track"), es.get("place"), es.get("dirty"), es.get("recording"), heard), flush=True)
                except Exception as e:
                    print("     at the failure: no state (%r)" % e, flush=True)
        refused = False
        try:
            l.edit_save()
        except T.DeviceError:
            refused = True
        check(refused, "a save while the song plays is refused")
        l.press("PLAY"); idle(0.8)
        l.edit_save(); idle(0.6); u = l.setup_state()
        check(not u["unsaved"], "stopped: the clip and the song are saved")
        # ---- COPY TO PAD ----
        l.to_page("CLIPS"); idle(0.3)   # v0.19: back to CLIPS (SCL toggled SCENES to CLIPS here; v0.18 went to SCENES and FX there is the scene)
        c = l.clips_state()
        if c["selected"] != empty:
            l.pad(empty); idle(0.2); l.pad(empty); idle(0.2)
        l.setting(); idle(0.4); row(7); u = l.setup_state()
        target = u["to"]
        l.setup_do(); idle(0.4); u2 = l.setup_state(); l.setting(); idle(0.3); c = l.clips_state()
        check(u["row"] == 7 and target != empty and u2["place"] == target and u2["steps"] == 8 and u2["unsaved"] and (c["pads"][target % 16]["code"] & 7) == 1,
              "COPY TO PAD %d: the copy is there (8 steps), open and unsaved" % (target + 1), (u2["place"], u2["steps"], u2["unsaved"]))
        l.edit_save(); idle(0.6)
        check(not l.setup_state()["unsaved"], "the copy is saved")
        # ---- tabby-v04.15: TRANSPOSE on the copy, heard; DELETE CLIP ----
        if l.setup_state().get("transpose") is not None:
            l.setting(); idle(0.4); l.knob(K5, 8 - l.setup_state()["row"]); idle(0.3)   # line 9, TRANSPOSE, follows COPY TO PAD
            l.knob(K1, 3); idle(0.3); u = l.setup_state()
            l.setting(); idle(0.3); l.pad(target % 16); idle(0.3)
            mark = T.now_ns()
            l.press("PLAY"); idle(4.5)
            ups = [m[1] for _, m in since(mark, lambda m: len(m) == 3 and (m[0] & 0xF0) == 0x90 and m[2] and (m[0] & 15) == ch)]
            l.press("PLAY"); idle(0.8)
            check(u["transpose"] == 3 and u["place"] == target and ups and all(x == pitch + 3 for x in ups), "TRANSPOSE +3 on the copy: its note plays three semitones up", (u["transpose"], pitch, ups[:6]))
            # FX opens the page on its first line each time (v0.8: the first device run turned LENGTH instead)
            l.setting(); idle(0.4); l.knob(K5, 8 - l.setup_state()["row"]); idle(0.3); l.knob(K1, -3); idle(0.3)
            check(l.setup_state()["row"] == 8 and l.setup_state()["transpose"] == 0, "TRANSPOSE back to 0")
            l.edit_save(); idle(0.6)
            # ---- tabby-v04.17: SHUFFLE and PLAY QUANTIZE on the copy, heard: a second note on step 2, 150 units late ----
            if l.setup_state().get("shuffle") is not None:
                l.setting(); idle(0.3); l.press("EDIT"); idle(0.4); s = l.steps_state()
                if s["toggle"]:
                    l.kb_press("SCL"); idle(0.2)   # v0.19: the pads' mode on STEP (KNOB BANK + SCALE)
                l.pad(1); idle(0.2); l.play_key(14, 0.1); idle(0.3); l.knob(2, 15); idle(0.3); s = l.steps_state()
                second = s["notes"][0] if s["notes"] else {}
                check(s["page_name"] == "STEP" and s["place"] == target and second.get("start") == 150 and second.get("pitch") not in (None, pitch),
                      "STEP page: a second note on step 2 of the copy, moved 150 units late", (s["place"], second))
                l.pad(1); idle(0.2); l.press("EDIT"); idle(0.3)

                def gap(seconds=4.5):
                    """Launch the copy, play: the median time from the first note to the second, in ms."""
                    l.pad(target % 16); idle(0.3)
                    mark = T.now_ns()
                    l.press("PLAY"); idle(seconds)
                    ons = since(mark, lambda m: len(m) == 3 and m[0] == (0x90 | ch) and m[2] and m[1] in (pitch, second.get("pitch")))
                    l.press("PLAY"); idle(0.8)
                    d = [(tb - ta) / 1e6 for (ta, ma), (tb, mb) in zip(ons, ons[1:]) if ma[1] == pitch and mb[1] == second.get("pitch")]
                    return sorted(d)[len(d) // 2] if len(d) >= 3 else -1.0

                def feel(shuffle, quantize):
                    l.setting(); idle(0.4); l.knob(K5, 9 - l.setup_state()["row"]); idle(0.3)
                    d = shuffle - l.setup_state()["shuffle"]
                    if d:
                        l.knob(K1, d); idle(0.3)
                    l.knob(K5, 1); idle(0.3)
                    d = quantize - l.setup_state()["quantize"]
                    if d:
                        l.knob(K1, d); idle(0.3)
                    u = l.setup_state(); l.setting(); idle(0.3)
                    return u

                g0 = gap()
                u1 = feel(51, 0); g1 = gap()
                u2 = feel(0, 1); g2 = gap()
                u3 = feel(0, 0)
                measured["feel_gap_ms"] = [round(g0, 2), round(g1, 2), round(g2, 2)]
                # 120 BPM: a step is 125 ms. As recorded 630 units (164.1 ms); SHUFFLE 50: 795 units (207.0 ms); PLAY QUANTIZE 1/16: 480 units (125.0 ms)
                check(abs(g0 - 164.1) <= 3.0, "as recorded the second note comes 164 ms after the first", "%.2f ms" % g0)
                check(u1["row"] == 10 and u1["shuffle"] == 51 and abs(g1 - 207.0) <= 3.0, "SHUFFLE 50 PERCENT: it comes 207 ms after the first", (u1["shuffle"], "%.2f ms" % g1))
                check(u2["shuffle"] == 0 and u2["quantize"] == 1 and abs(g2 - 125.0) <= 3.0, "SHUFFLE SONG, PLAY QUANTIZE 1/16: it plays on its step, 125 ms after the first", (u2["quantize"], "%.2f ms" % g2))
                check(u3["shuffle"] == 0 and u3["quantize"] == 0, "both back to SONG and OFF", (u3["shuffle"], u3["quantize"]))
                # ---- tabby-v04.19: STEP SIZE 1/8: the 8-step copy plays 16 sixteenths; 630 units become 1260 (328.1 ms) ----
                if l.setup_state().get("scale") is not None:
                    def size(want):
                        l.setting(); idle(0.4); l.knob(K5, 11 - l.setup_state()["row"]); idle(0.3)
                        for _ in range(5):
                            now = l.setup_state()["scale"]
                            if now == want:
                                break
                            l.knob(K1, 1 if want > now else -1); idle(0.3)
                        u = l.setup_state(); l.setting(); idle(0.3)
                        return u
                    u4 = size(1); g4 = gap(8.5)
                    u5 = size(0)
                    measured["step_size_gap_ms"] = round(g4, 2)
                    check(u4["row"] == 11 and u4["scale"] == 1 and abs(g4 - 328.1) <= 3.0, "STEP SIZE 1/8: every step lasts an 8th: the second note 328 ms after the first", (u4["scale"], "%.2f ms" % g4))
                    check(u5["scale"] == 0, "STEP SIZE back to 1/16", u5["scale"])
                # ---- tabby-v04.20: DIRECTION REVERSE: the 8-step copy backwards: the second note (step 2, 150 units late) now
                # comes before the first (step 1); from the first to the next second note it is 3510 units (914.1 ms) ----
                if l.setup_state().get("direction") is not None:
                    def direction(want):
                        l.setting(); idle(0.4); l.knob(K5, 12 - l.setup_state()["row"]); idle(0.3)
                        d = want - l.setup_state()["direction"]
                        if d:
                            l.knob(K1, d); idle(0.3)
                        u = l.setup_state(); l.setting(); idle(0.3)
                        return u
                    u6 = direction(1); g6 = gap(6.5)
                    u7 = direction(0)
                    measured["reverse_gap_ms"] = round(g6, 2)
                    check(u6["row"] == 12 and u6["direction"] == 1 and abs(g6 - 914.1) <= 3.0, "DIRECTION REVERSE: the clip plays backwards: from the first note to the second 914 ms (164 forwards)", (u6["direction"], "%.2f ms" % g6))
                    check(u7["direction"] == 0, "DIRECTION back to FORWARD", u7["direction"])
                l.edit_save(); idle(0.6)
                l.setting(); idle(0.4)
            _s = l.setup_state(); D = _s["rows"] - 1 - _s.get("song_lines", 10)        # v0.10: DELETE CLIP is the last line before the song's lines
            l.knob(K5, D - l.setup_state()["row"]); idle(0.3)                          # DELETE CLIP
            l.setup_do(); idle(0.4); l.setting(); idle(0.3); c1 = l.clips_state()
            l.setting(); idle(0.4); l.knob(K5, D - l.setup_state()["row"]); idle(2.4)   # more than two seconds after the first press
            l.setup_do(); idle(0.3); l.setup_do(); idle(0.4); l.setting(); idle(0.3); c2 = l.clips_state()
            check((c1["pads"][target % 16]["code"] & 7) != 0 and (c2["pads"][target % 16]["code"] & 7) == 0 and l.setup_state()["unsaved"],
                  "DELETE CLIP: one press only asks, two presses delete the copy; the song is unsaved", (c1["pads"][target % 16]["code"], c2["pads"][target % 16]["code"]))
            l.pad(0); idle(0.2); l.pad(0); idle(0.2)                                     # clip 1 is used by scene 1
            l.setting(); idle(0.4); l.knob(K5, D - l.setup_state()["row"]); idle(0.3)
            l.setup_do(); idle(0.3); l.setup_do(); idle(0.4); l.setting(); idle(0.3); c3 = l.clips_state()
            check((c3["pads"][0]["code"] & 7) != 0, "a clip a scene uses is not deleted", c3["pads"][0]["code"])
            l.edit_save(); idle(0.6)
            check(not l.setup_state()["unsaved"], "saved without the copy")
            # v0.9: the takes below need a clip no scene of the first bars uses (a take on clip 1 ends by design when the
            # song reaches scene 3, and the next REC press then arms a take instead of stopping one): the clip made above
            l.pad(empty % 16); idle(0.2)
            if l.clips_state()["selected"] != empty or (l.clips_state()["pads"][empty % 16]["code"] & 7) == 3:
                l.pad(empty % 16); idle(0.2)
        # ---- the click as a MIDI note, and the count-in ----
        l.setting(); idle(0.4)
        ok = setting(8, "count_in", 1) and setting(9, "click", 2) and setting(10, "click_out", 1) and setting(11, "click_ch", 15)
        u = l.setup_state()
        check(ok and u["click_note"] == 37, "the song's settings: COUNT-IN 1 cycle, CLICK ALWAYS, MIDI NOTE, channel 16 (note 37)", (u["count_in"], u["click"], u["click_out"], u["click_ch"], u["click_note"]))
        l.setting(); idle(0.3)
        l.press("REC"); idle(0.4)
        fg_before = l.fg()
        mark = T.now_ns()
        l.press("PLAY"); idle(1.0)
        counting = l.setup_state()["counting"]
        idle((cycle or 2000.0) / 1000.0 * 3)
        clicks = [(t, m[2]) for t, m in since(mark, lambda m: len(m) == 3 and m[0] == 0x9F and m[1] == 37 and m[2])]
        start = [t for t, m in since(mark, lambda m: list(m) == [0xFA])]
        beat = (cycle or 2000.0) / 4
        if check(len(clicks) >= 10 and start, "clicks on channel 16 and the song's Start", (len(clicks), len(start))):
            pre = [t for t, _ in clicks if t < start[0] - 20_000_000]
            lead = (start[0] - clicks[0][0]) / 1e6
            # v0.14: 4.0 ms, not 1.5. The clicks are timed events (they leave within the timing band); MIDI Start is not: it
            # leaves in the control pass after the audio block that started the song, and a pass can be busy for 4 ms (the
            # device's counters: "pass busy" max 4.0 to 5.8 ms in every run). 1.5 was inside that: +0.3 to +0.9 ms in the
            # runs before and in four repeats, +2.0 once (tabby-v1.2-rc1). What the check is for, a count-in that is a
            # clock tick (20.8 ms) or a beat too long or too short, is far outside both. Every figure is said.
            f = l.fg()
            check(len(pre) == 4 and clicks[0][1] == 127 and clicks[1][1] == 90 and abs(lead - (cycle or 2000.0)) <= 4.0 and 1 <= counting <= 4,
                  "the count-in: four clicks, the first louder, then MIDI Start one cycle after the first click",
                  "%d clicks, %.2f ms (the cycle %.2f: %+.2f), %d beats left after 1 s; clicks from a quarter-note grid, ms: %s%s"
                  % (len(pre), lead, cycle or 2000.0, lead - (cycle or 2000.0), counting, " ".join("%+.2f" % ((t - clicks[0][0]) / 1e6 - k * beat) for k, (t, _) in enumerate(clicks[:6])),
                     "; the device's own count of sends 2 ms or more after their due time in this part: %d" % sum(x - y for x, y in zip(f["late_bins"][4:], fg_before["late_bins"][4:])) if f and fg_before else ""))
            res = [((t - clicks[0][0]) / 1e6 + beat / 2) % beat - beat / 2 for t, _ in clicks]
            band = max(res) - min(res)
            check(band <= 4.0, "every click on its quarter note, the count-in and the song on one grid", "band %.2f ms over %d clicks" % (band, len(clicks)))
            measured["click_band_ms"] = round(band, 2); measured["count_in_lead_ms"] = round(lead, 2)
        l.press("REC"); idle(0.3)
        l.press("PLAY"); idle(0.8)
        # ---- the internal click on the audio output ----
        l.setting(); idle(0.4)
        ok = setting(10, "click_out", 0)
        l.setting(); idle(0.3)
        if not a.no_audio:
            import subprocess, wave

            def capture(name):
                """A count-in recorded from the audio interface: (onsets in ms, the first click's peak)."""
                wav = os.path.join(a.out, name)
                wav_usb = wav[:-4] + "-usb.wav"
                rec = subprocess.Popen(["arecord", "-q", "-D", "hw:AUDIO4c", "-c", "8", "-f", "S32_LE", "-r", "48000", "-d", "6", wav])
                usb = subprocess.Popen(["arecord", "-q", "-D", "hw:Open", "-c", "2", "-f", "S24_3LE", "-r", "44100", "-d", "6", wav_usb])
                idle(1.0)
                m0 = T.now_ns(); before = l.clips_state(); st0 = l.steps_state()
                l.press("REC"); idle(0.3); st1 = l.steps_state(); l.press("PLAY"); idle(0.6); cnt = l.setup_state()["counting"]; idle((cycle or 2000.0) / 1000.0 + 0.4)
                l.press("REC"); idle(0.2); l.press("PLAY"); idle(0.5)
                rec.wait()
                # v0.9: what the device did during the capture, for the check's detail line
                seen = [(round((x - m0) / 1e6), m[0], m[1]) for x, m in since(m0, lambda m: len(m) == 3 and (m[0] & 0xF0) == 0x90 and m[2])]
                capture.detail = "selected pad %s, recording %s -> %s after REC, count-in beats left %s, notes on DIN (ms, status, note) %s" % (
                    before["selected"], st0.get("recording"), st1.get("recording"), cnt, seen[:10])
                usb.wait()

                def read(path):
                    """The file's channels as lists scaled to 16 bits, and its rate."""
                    w = wave.open(path); n = w.getnframes(); c = w.getnchannels(); wd = w.getsampwidth(); raw = w.readframes(n); n = len(raw) // (c * wd)
                    if wd == 4:
                        x = [q >> 16 for q in struct.unpack("<%di" % (n * c), raw[:n * c * 4])]
                    else:               # 24 bits in 3 bytes
                        x = [int.from_bytes(raw[i:i + 3], "little", signed=True) >> 8 for i in range(0, n * c * 3, 3)]
                    return [x[k::c] for k in range(c)], w.getframerate()

                chans, rate = read(wav); picked = chans[2:4]; reader = "the audio interface, inputs 3 and 4"
                if not any(any(v) for v in chans):
                    # v0.18: digital silence on all 8 inputs (not even the inputs' noise) is the interface not delivering, not
                    # a silent SMK-37: the click is read from the SMK-37's own USB audio instead, and the line says so
                    picked, rate = read(wav_usb); reader = "the SMK-37's own USB audio (the audio interface delivers digital silence on all 8 inputs)"
                capture.reader = reader
                onsets = []; peak = 0
                for v in picked:
                    win = rate // 1000; n = len(v)                    # about 1 ms
                    env = [max(abs(q) for q in v[i:i + win]) for i in range(0, n - win, win)]
                    thr = max(6 * sorted(env)[len(env) // 2], 600)
                    on = []; last = -1000
                    for i, e in enumerate(env):
                        if e > thr and i - last > 200:
                            on.append(i)
                        if e > thr:
                            last = i
                    if len(on) > len(onsets):
                        onsets = [round(i * win * 1000.0 / rate) for i in on]
                        peak = max(env[on[1]:on[1] + 30]) if len(on) > 1 else 0     # the second click: not the louder first of the cycle
                return onsets, peak

            onsets, mid = capture("click.wav")
            gaps = [y - x for x, y in zip(onsets, onsets[1:])]
            first4 = gaps[:3]
            check(ok and len(onsets) >= 4 and all(abs(g - beat) <= 6 for g in first4), "the internal click: bursts on the audio output a quarter note apart during the count-in", "read from %s; onsets at ms %s; %s" % (capture.reader, onsets[:8], capture.detail))
            measured["internal_click_gaps_ms"] = gaps[:6]
            # ---- tabby-v04.14: CLICK LEVEL: LOW, MID (a song never set), HIGH, each twice the one before ----
            l.setting(); idle(0.4)
            u = l.setup_state()
            was_mid = u.get("click_level") == 1
            ok_low = setting(13, "click_level", 0); l.setting(); idle(0.3)
            _, low = capture("click-low.wav")
            l.setting(); idle(0.4); ok_high = setting(13, "click_level", 2); l.setting(); idle(0.3)
            _, high = capture("click-high.wav")
            r1, r2 = (mid / low if low else 0), (high / mid if mid else 0)
            check(was_mid and ok_low and ok_high and 1.6 <= r1 <= 2.5 and 1.6 <= r2 <= 2.5, "CLICK LEVEL: a song never set is on MID; LOW, MID and HIGH are each about twice the one before",
                  "read from %s; peaks %d, %d, %d (x%.2f, x%.2f)" % (capture.reader, low, mid, high, r1, r2))
            measured["click_peaks_low_mid_high"] = [low, mid, high]; measured["click_read_from"] = capture.reader
            l.setting(); idle(0.4); setting(13, "click_level", 1); l.setting(); idle(0.3)
        else:
            l.press("REC"); idle(0.2); l.press("REC"); idle(0.2)
        # ---- tabby-v04.14: the controller number of K1 on CLIPS is the song's ----
        l.setting(); idle(0.4)
        row(14)
        for _ in range(140):
            v = l.setup_state()["knobs"][0]
            if v == 7:
                break
            l.knob(K1, 1 if v < 7 else -1) if abs(v - 7) < 16 else l.knob(K2, 1 if v < 7 else -1)
            idle(0.06)
        u = l.setup_state()
        l.setting(); idle(0.3)
        l.knob(K1, -4); idle(0.4)                      # v0.9: the knob's value is kept while the power is on; leave the top first
        mark = T.now_ns(); l.knob(K1, 1); idle(0.4)
        cc = [m for _, m in since(mark, lambda m: len(m) == 3 and (m[0] & 0xF0) == 0xB0)]
        check(u["knobs"][0] == 7 and len(cc) == 1 and cc[0][1] == 7, "K1 CONTROLLER set to 7 on the second page: K1 on CLIPS sends controller 7", (u["knobs"], [list(m) for m in cc]))
        l.setting(); idle(0.4); row(14)
        for _ in range(140):
            v = l.setup_state()["knobs"][0]
            if v == 74:
                break
            l.knob(K1, 1 if v < 74 else -1) if abs(v - 74) < 16 else l.knob(K2, 1 if v < 74 else -1)
            idle(0.06)
        check(l.setup_state()["knobs"] == [74, 71, 1, 11], "the controllers are 74, 71, 1 and 11 again", l.setup_state()["knobs"])
        # v0.13 (tabby-v1.0.2): EVENT LEAD, the last line of the song's page (row 18 as this tool counts the song's lines from 8)
        u = l.setup_state()
        if u.get("event_lead") is not None:
            row(18); u = l.setup_state(); lead0 = u["event_lead"]
            # v0.17 (tabby-v1.7): SCENE CH follows EVENT LEAD; EVENT LEAD is the last line but one then
            tail = (3 if u["rows"] >= 27 else 2) if u.get("scene_ch") is not None else 1   # v0.19: NAME (tabby-v1.8) follows SCENE CH
            check(u["row"] == u["rows"] - tail and lead0 == 0, "EVENT LEAD is the last line of the song's page (the last but one from tabby-v1.7); the test song never set it: OFF", (u["row"], u["rows"], lead0))
            l.knob(K1, 2); idle(0.3); two = l.setup_state()["event_lead"]
            l.knob(K1, 9); idle(0.3); top = l.setup_state()["event_lead"]
            l.knob(K1, -9); idle(0.3); back = l.setup_state()["event_lead"]
            check(two == 2 and top == 4 and back == 0, "K1: OFF, 1/32, 1/16 (two clicks), up to 1/4 and no further, and back to OFF", (two, top, back))
        l.setting(); idle(0.3)
        # ---- everything off again, and saved ----
        l.setting(); idle(0.4)
        ok = setting(9, "click", 0) and setting(8, "count_in", 0)
        l.setup_do(); idle(0.6); u = l.setup_state()
        check(ok and u["click"] == 0 and u["count_in"] == 0 and not u["unsaved"], "the click and the count-in are off again and the song is saved", (u["click"], u["count_in"], u["unsaved"]))
        l.setting(); idle(0.3)
        l.edit_discard()
        l.show_page("overview")
        h = l.health()
        check(h["underruns"] == h0["underruns"] and h["dma_overruns"] == h0["dma_overruns"], "no audio underrun, no DMA overrun during the test",
              "underruns +%d, DMA overruns +%d, render peak %.2f ms" % (h["underruns"] - h0["underruns"], h["dma_overruns"] - h0["dma_overruns"], h["render_peak_ms"]))
    finally:
        try:
            l.release_all()
        except Exception:
            pass
        l.close(); din.finish()
    ok = bool(RESULTS) and all(r["pass"] for r in RESULTS)
    # every message the DIN input brought, with this computer's time (ns): a check that fails can be worked out afterwards
    try:
        with open(os.path.join(a.out, "setup-din.csv"), "w") as f:
            f.write("t_ns,bytes\n" + "".join("%d,%s\n" % (t, bytes(m).hex()) for t, m in list(din.messages)))
    except Exception as e:
        print("the DIN capture was not written: %s" % e)
    with open(os.path.join(a.out, "setup.json"), "w") as f:
        json.dump({"results": RESULTS, "measured": measured}, f, indent=1)
    print("%s setting page: %d of %d checks passed" % ("PASS" if ok else "FAIL", sum(1 for r in RESULTS if r["pass"]), len(RESULTS)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

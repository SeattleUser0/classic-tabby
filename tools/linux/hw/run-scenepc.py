#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-scenepc.py — the scene program change on a control channel (tabby-v1.7)

Purpose (docs/CONTROL-MAP.md 20.8 and 5; MC707-PARITY item 11; the owner's order of 2026-11-28)
    The song's SCENE CH (CLIP SETTING 4/4; OFF, 1 to 16). With a channel set, a scene that is entered sends a program
    change with its number on that channel (scene 1 = program 0), and a program change that comes in on that
    channel recalls that scene as its pad on SCENES does. OFF (every song saved before): nothing is sent and an
    incoming program change is handled as always.

What each check has to SEE (the test song of tools/linux/hw/clips-song.mjs in --song: two scenes that alternate,
track 2 plays pitch 36 on channel 2 on every bar line, track 1 pitch 60 in scene 1 and 72 in scene 2; DIN out on
--din; program changes are sent to the SMK-37 over USB)
    1. SCENE CH is the last line of CLIP SETTING and reads OFF in a song that never set it.
    2. OFF: the song plays for five cycles: no program change on any channel on DIN.
    3. K1 sets it to 16 (the song is unsaved then).
    4. The song plays for five cycles: every scene entry sends one program change on channel 16 with the number of
       the scene that track 1 then plays (0 with pitch 60, 1 with pitch 72), within --tolerance ms (default 3) of
       the bar line's note; no other program change.
    5. The chain held on scene 1, a program change 1 sent in on channel 16: at the next bar line track 1 plays
       pitch 72 (scene 2), and the song says scene 2. Program change 0: scene 1 again.
    6. The program change of the scene that plays, sent in: nothing changes (no loop with a device that echoes).
    7. A number beyond the song's scenes on channel 16: nothing changes. (A program change on another channel is not
       sent: it would go to that channel's track and change its sound.)
    8. Stopped, a program change 1 sent in: SEQ PLAY starts in scene 2 (track 1's first note is 72).
    9. SCENE CH back to OFF; the panel as it was found; no audio underrun.

Usage (browser closed)
    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-scenepc.py --out DIR [--song 7]

Version: 0.4

Revision log
    v0.4  2026-12-15  SCENE CH is the last line but one from tabby-v1.8 (NAME follows it): the tool goes to tabby_link's
                      scene_ch_row (tabby-v2.0-preview-rc1 turned NAME and failed 6 of 12). The page by SEQ held (v2.0).
    v0.3  2026-11-30  No program change on another channel any more: it changed track 1's sound on the device.
    v0.2  2026-11-30  After its first run on a device (tabby-v1.7-rc1, 8 of 10): the test song has four scenes, not two; the
                      first scene must say its number at SEQ PLAY (the firmware did not: fixed there); "nothing queued"
                      reads 255. The owner's addition: the echo test (every program change sent back, at once and
                      after 150 ms).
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

K1, K3, K5 = 0, 2, 4
RESULTS = []


def check(ok, what, detail=""):
    RESULTS.append(bool(ok))
    print("%s %s%s" % ("PASS" if ok else "FAIL", what, (" (" + str(detail) + ")") if detail != "" else ""), flush=True)
    return bool(ok)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--song", type=int, default=7)
    p.add_argument("--din", default="H4MIDI-WC Port 1")
    p.add_argument("--channel", type=int, default=16)
    p.add_argument("--tolerance", type=float, default=3.0)
    p.add_argument("--echo-delays", default="0,150", help="ms: the echo test sends every program change back after each of these delays")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    din = T.Monitor(a.din); din.start()
    l = T.Link(); time.sleep(0.3)
    log = {}

    def idle(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            l.messages(20)

    def since(t0):
        ev = [(t, m) for t, m in list(din.messages) if t >= t0]
        pcs = [(t, m[0] & 15, m[1]) for t, m in ev if len(m) == 2 and (m[0] & 0xF0) == 0xC0]
        bars = [t for t, m in ev if len(m) == 3 and m[0] == 0x91 and m[1] == 36 and m[2]]
        lead = [(t, m[1]) for t, m in ev if len(m) == 3 and m[0] == 0x90 and m[2]]
        return pcs, bars, lead

    def scene_ch(value):
        """Set SCENE CH on CLIP SETTING (the last line) by K1; returns what the page then says."""
        l.show_page("clips"); idle(0.3); l.setting(); idle(0.4)
        u = l.setup_state()
        l.knob(K5, u["scene_ch_row"] - u["row"]); idle(0.3)
        u = l.setup_state()
        if u["scene_ch"] is not None and u["scene_ch"] != value:
            l.knob(K1, value - u["scene_ch"]); idle(0.3)
        u = l.setup_state(); l.setting(); idle(0.3)
        return u

    def pitch_at_next_line(t_after):
        """Track 1's pitch on the first bar line after t_after (within -10..+60 ms of its bar note)."""
        end = time.monotonic() + 5.0
        while time.monotonic() < end:
            idle(0.1)
            _, bars, lead = since(t_after)
            if bars and T.now_ns() - bars[0] > 150_000_000:
                return [pp for t, pp in lead if -10e6 <= t - bars[0] <= 60e6]
        return None

    try:
        for _ in range(4):
            try:
                l.remote_status(); break
            except Exception:
                time.sleep(0.3)
        l.release_all(); l.stop_song(); idle(0.5); l.edit_discard(); idle(0.2)
        l.select_song(a.song - 1); idle(0.3)
        h0 = l.health()
        # 1. the line, OFF
        l.show_page("clips"); idle(0.3); l.setting(); idle(0.4); u = l.setup_state()
        l.knob(K5, u["scene_ch_row"] - u["row"]); idle(0.3); u = l.setup_state(); l.setting(); idle(0.3)
        check(u.get("scene_ch") == 0 and u["row"] == u["scene_ch_row"], "SCENE CH is the last line of CLIP SETTING (the last but one from tabby-v1.8: NAME follows) and reads OFF in a song that never set it", (u.get("scene_ch"), u["row"], u["rows"]))
        cycle = 2.0
        # 2. OFF: nothing is sent
        t0 = T.now_ns(); l.play_song(a.song - 1); idle(5 * cycle + 0.6); l.stop_song(); idle(0.6)
        pcs, bars, _ = since(t0)
        check(len(bars) >= 5 and not pcs, "SCENE CH OFF: the song played %d bars and sent no program change" % len(bars), pcs[:4])
        # 3. set
        u = scene_ch(a.channel)
        check(u.get("scene_ch") == a.channel and u["unsaved"], "K1 sets SCENE CH to %d; the song is unsaved" % a.channel, (u.get("scene_ch"), u["unsaved"]))
        # 4. sent at every scene entry
        t0 = T.now_ns(); l.play_song(a.song - 1); idle(5 * cycle + 0.6); l.stop_song(); idle(0.6)
        pcs, bars, lead = since(t0)
        rows = []
        for t, ch, prog in pcs:
            b = min(bars, key=lambda x: abs(x - t), default=None)
            at = [pp for tt, pp in lead if b is not None and -10e6 <= tt - b <= 60e6]
            rows.append({"ms_from_bar": None if b is None else round((t - b) / 1e6, 2), "channel": ch + 1, "program": prog, "track1": at})
        log["sent"] = rows
        # v0.2: the test song has FOUR scenes (1 and 3: track 1 plays 60; 2 and 4: 72), one bar each: the numbers go 0, 1, 2, 3,
        # 0 ... and the first scene says its number at SEQ PLAY too: as many program changes as bars
        scenes = l.setup_state()["scenes"]
        good = (len(rows) >= 4 and len(rows) == len(bars) and all(r["channel"] == a.channel and r["ms_from_bar"] is not None and abs(r["ms_from_bar"]) <= a.tolerance for r in rows)
                and all(r["track1"] and (72 if r["program"] % 2 else 60) in r["track1"] for r in rows)
                and [r["program"] for r in rows] == [k % scenes for k in range(len(rows))])
        check(good, "every scene entry, the first at SEQ PLAY too, sends its number on channel %d on the bar line: %d program changes in %d bars, the numbers 0 to %d in turn" % (a.channel, len(rows), len(bars), scenes - 1),
              ["%s: PC %d, %s ms from the bar, track 1 %s" % (r["channel"], r["program"], r["ms_from_bar"], r["track1"]) for r in rows[:6]])
        # 4b. v0.2 (the owner's addition of 2026-11-30): SAFE AGAINST ECHO. This computer plays the part of a device that
        # sends everything back: every program change the SMK-37 sends on the channel is sent in again on USB, at once
        # (--echo-delays 0) and after a delay (150 ms: a slow device; inside the same scene). The chain runs through
        # the song's scenes. To SEE, as without the echo: one program change a bar, the numbers in turn, none twice,
        # track 1 on the scene's pitch, and nothing queued by the echoes.
        for delay in [float(x) for x in a.echo_delays.split(",")]:
            t0 = T.now_ns(); seen = 0; echoed = 0; due = []
            l.play_song(a.song - 1)
            end = time.monotonic() + 9 * cycle + 0.6
            while time.monotonic() < end:
                l.messages(2)
                pcs_now = [(t, m) for t, m in list(din.messages) if t >= t0 and len(m) == 2 and m[0] == (0xC0 | (a.channel - 1))]
                for t, m in pcs_now[seen:]:
                    due.append((time.monotonic() + delay / 1000.0, bytes(m)))
                seen = len(pcs_now)
                while due and due[0][0] <= time.monotonic():
                    l.send(due.pop(0)[1]); echoed += 1
            queued = l.remote_status().get("queued")
            l.stop_song(); idle(0.6)
            pcs, bars, lead = since(t0)
            seq = [prog for _, ch, prog in pcs if ch == a.channel - 1]
            pitch_ok = all(any(pp == (72 if (k % scenes) % 2 else 60) for tt, pp in lead if -10e6 <= tt - b <= 60e6) for k, b in enumerate(bars))
            log.setdefault("echo", []).append({"delay_ms": delay, "sent_by_the_device": seq, "echoed_back": echoed, "bars": len(bars), "queued_at_the_end": queued})
            check(len(bars) >= 8 and echoed >= 8 and seq == [k % scenes for k in range(len(seq))] and len(seq) == len(bars) and pitch_ok and queued in (None, 255),
                  "ECHO, every program change sent back in %s: %d bars, %d program changes from the SMK-37, each scene entered once and in turn, none repeated, nothing queued" % (
                      "at once" if not delay else "after %.0f ms" % delay, len(bars), len(seq)), "sent %s; %d echoed back; queued %s" % (seq, echoed, queued))
        # 5. received: recalls the scene. The chain held on scene 1 first (SCENES, K3; pad 1).
        l.show_page("scenes"); idle(0.3)
        if not l.setup_state().get("hold"):
            l.knob(K3, 1); idle(0.3)
        l.play_song(a.song - 1); idle(1.0); l.pad(0); idle(2 * cycle + 0.5)
        st0 = l.remote_status()["row"]
        t1 = T.now_ns(); l.send(bytes([0xC0 | (a.channel - 1), 1])); got = pitch_at_next_line(t1); idle(0.3); r1 = l.remote_status()["row"]
        t2 = T.now_ns(); l.send(bytes([0xC0 | (a.channel - 1), 0])); back = pitch_at_next_line(t2); idle(0.3); r2 = l.remote_status()["row"]
        check(st0 == 0 and got and 72 in got and r1 == 1 and back and 60 in back and r2 == 0,
              "a program change 1 on channel %d recalls scene 2 at the next bar line, a program change 0 scene 1" % a.channel, (st0, got, r1, back, r2))
        # 6. the scene that plays: nothing
        t3 = T.now_ns(); l.send(bytes([0xC0 | (a.channel - 1), 0])); same = pitch_at_next_line(t3); idle(0.3)
        st = l.remote_status()
        check(same and 60 in same and st["row"] == 0 and st.get("queued") in (None, 255), "the program change of the scene that plays changes nothing (no scene queued: 255)", (same, st["row"], st.get("queued")))
        # 7. another channel, and a number beyond the scenes
        # v0.3: only the number beyond the scenes. v0.1 and v0.2 also sent a program change on channel 1 "to see that it is
        # not taken": it is not taken by the song, so it went where a program change on channel 1 always goes: to track
        # 1's own sound, which it changed (PIANO 1 became ORGAN 1 on the owner's device; the screen step found it). A
        # test does not send a program change to a track.
        t4 = T.now_ns(); l.send(bytes([0xC0 | (a.channel - 1), 100])); other = pitch_at_next_line(t4); idle(0.3)
        st = l.remote_status()
        check(other and 60 in other and st["row"] == 0, "number 100 on channel %d (beyond the song's scenes): nothing changes" % a.channel, (other, st["row"]))
        l.stop_song(); idle(0.6)
        # 8. stopped: reserved for SEQ PLAY
        l.send(bytes([0xC0 | (a.channel - 1), 1])); idle(0.4)
        t5 = T.now_ns(); l.play_song(a.song - 1); idle(1.2)
        _, bars, lead = since(t5)
        first = [pp for t, pp in lead if bars and -10e6 <= t - bars[0] <= 60e6]
        check(bool(first) and 72 in first, "stopped, a program change 1 came in: SEQ PLAY starts in scene 2", first)
        l.stop_song(); idle(0.6)
        # 9. as it was
        l.show_page("scenes"); idle(0.3); l.knob(K3, -1); idle(0.3)
        u = scene_ch(0)
        l.show_page("overview"); idle(0.2)
        h = l.health()
        check(u.get("scene_ch") == 0, "SCENE CH is OFF again", u.get("scene_ch"))
        check(h["underruns"] == h0["underruns"] and h["dma_overruns"] == h0["dma_overruns"], "no audio underrun, no DMA overrun during the test")
    finally:
        try:
            l.release_all(); l.stop_song(); l.show_page("overview")
        except Exception:
            pass
        l.close(); din.finish()
    json.dump(log, open(os.path.join(a.out, "scenepc.json"), "w"), indent=1)
    bad = RESULTS.count(False)
    print("%s scene program change: %d of %d checks passed" % ("PASS" if RESULTS and not bad else "FAIL", len(RESULTS) - bad, len(RESULTS)))
    return 0 if RESULTS and not bad else 1


if __name__ == "__main__":
    sys.exit(main())

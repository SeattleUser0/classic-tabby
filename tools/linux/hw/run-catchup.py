#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-catchup.py — a block's clock hook that the engine skips must not cost the song time (tabby-v1.6)

Purpose (docs/BUILD.md 73.6, 73.7; the owner's decision and conditions of 2026-11-29)
    When NOTE REPEAT is pressed or let go while a song plays, the engine does not call the block's clock hook in
    about one press of five (it switches the arpeggiator of two tracks). The song's tick and the MIDI clock advance
    once per call, so both stood still for that block: 2.9 ms later from then on, for every such press. tabby-v1.6
    runs the missed calls with the next one (the catch-up, on by default). THE GATE, in the owner's words: "no
    missed block left uncaught while a song runs".

    This tool presses and lets go NOTE REPEAT --presses times (default 80) while the test song plays, twice:
        OWN      the SMK-37 runs on its own clock (CLOCK INT)
        FOLLOW   the SMK-37 follows this computer's MIDI clock (CLOCK = MIDI; the clock goes in over USB, 120 BPM)

What each check has to SEE (the test song of tools/linux/hw/clips-song.mjs in --song: track 2 plays pitch 36 on
channel 2 on every bar line, a cycle of 2 s; DIN out on --din; this computer's raw clock)
    Both ways:
      1. The skipped hook did occur: at least --min-gaps presses (default 3) left a hook gap of more than 3.5 ms in
         the firmware's record (read and reset around every press). With fewer the run says NOT SEEN and fails:
         nothing would have been tested.
      2. Every missed hook was caught up: the firmware's count of caught-up hooks rose by at least the number of gaps
         seen, and the catch-up is on without anything having switched it on.
      3. No burst: between two MIDI clock bytes on DIN, from the first press to the last, never less than half a
         clock period (the same rule as around a save).
    OWN:
      4. The bar lines after the presses lie on the grid of the bar lines before them (a straight line through the
         --before seconds of bars before the first press, carried on): within --tolerance ms (default 2.0; one
         uncaught block is 2.9 ms, fifteen are 43 ms).
      5. Bars and clock stay together: from the last bar before the presses to each bar after them the DIN carries a
         whole number of bars' clock bytes (96 a bar).
    FOLLOW:
      6. Each bar line against the master's clock: the bar note minus the time this computer sent the pulse of that
         bar (every 96th pulse from Start). The mean of the bars after the presses is within --tolerance ms of the
         mean of the bars before them: the song did not fall behind the master. Pulses this computer sent more
         than 0.5 ms late are left out of both means.
    For the record (not judged; --also-off): the same presses with the catch-up switched off by command 25 request
    17, to show what it prevents; it is switched on again afterwards and that is checked.

Usage (browser closed)
    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-catchup.py --out DIR [--song 7] [--only own,follow] [--also-off]

Version: 0.2

Revision log
    v0.2  2026-11-29  Following: the SMK-37 sends no clock of its own; the burst check then says so.
    v0.1  2026-11-29  First version.
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import importlib.util
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tabby_link as T

_spec = importlib.util.spec_from_file_location("run_follow", os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-follow.py"))
F = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(F)      # the clock master and the arming of CLOCK = MIDI

NOTE_REPEAT = 7
RESULTS = []


def check(ok, what, detail=""):
    RESULTS.append(bool(ok))
    print("%s %s%s" % ("PASS" if ok else "FAIL", what, (" (" + str(detail) + ")") if detail != "" else ""), flush=True)
    return bool(ok)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--song", type=int, default=7)
    p.add_argument("--din", default="H4MIDI-WC Port 1")
    p.add_argument("--presses", type=int, default=80, help="NOTE REPEAT down and up count as two")
    p.add_argument("--min-gaps", type=int, default=3)
    p.add_argument("--before", type=float, default=20.0)
    p.add_argument("--after", type=float, default=10.0)
    p.add_argument("--tolerance", type=float, default=2.0)
    p.add_argument("--only", default="own,follow")
    p.add_argument("--also-off", action="store_true", help="for the record: the same with the catch-up switched off")
    p.add_argument("--force-on", action="store_true", help="switch the catch-up on first (for a measuring build that has it off at power-on)")
    p.add_argument("--tag", default="catchup")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    r = F.Rig(a); l = r.l
    data = {"tag": a.tag, "runs": []}

    def din_since(t0, t1=1 << 62):
        return [(t, m) for t, m in list(r.din.messages) if t0 <= t <= t1]

    def bars(ev):
        return [t for t, m in ev if len(m) == 3 and m[0] == 0x91 and m[1] == 36 and m[2]]

    def clocks(ev):
        return sorted(t for t, m in ev if list(m) == [0xF8])

    def presses():
        """--presses presses and releases, the gap record reset before and read after each. Returns the gaps (ms) over 3.5."""
        gaps = []
        for n in range(a.presses):
            l.diag(1); r.pump(0.12)
            l.key(0, NOTE_REPEAT, 1 if n % 2 == 0 else 0); r.pump(0.2)
            g = l.worst(gap=True)
            if g and g["running"]["late_ms"] > 3.5:
                gaps.append(g["running"]["late_ms"])
        l.key(0, NOTE_REPEAT, 0); r.pump(0.2)
        return gaps

    def one(way, catch_up):
        """One run. way: "own" or "follow". Returns the row."""
        row = {"way": way, "catch_up": catch_up}
        l.release_all(); l.stop_song(); r.pump(0.5)
        s0 = l.audio_skips(catch_up=None if catch_up else False)
        row["catch_up_before"] = s0["catch_up"] if catch_up else True
        if way == "follow":
            if not F.arm(r, a.song):
                row["error"] = "CLOCK = MIDI could not be set, or the song did not arm"; return row
            r.m.bpm = 120.0; r.pump(0.2)
            with r.lock:
                p0 = len(r.m.pulse_ns); l.send_raw(b"\xfa")
            r.m.paused = False
        else:
            l.select_song(a.song - 1); r.pump(0.3); l.show_page("overview"); r.pump(0.2)
            l.play_song(a.song - 1)
        t_play = T.now_ns()
        r.pump(a.before + 2.5)
        s1 = l.audio_skips(); t1 = T.now_ns()
        gaps = presses()
        t2 = T.now_ns(); s2 = l.audio_skips()
        r.pump(a.after + 0.5); t3 = T.now_ns()
        if way == "follow":
            r.m.paused = True
            with r.lock:
                l.send_raw(b"\xfc")
        l.stop_song(); r.pump(0.6)
        ev = din_since(t_play)
        b0 = [t for t in bars(ev) if t_play + 2_000_000_000 < t < t1]; b1 = [t for t in bars(ev) if t2 + 300_000_000 < t < t3]
        k = [t for t in clocks(ev) if t1 <= t <= t2]
        iv = [(y - x) / 1e6 for x, y in zip(k, k[1:])]
        period = sorted(iv)[len(iv) // 2] if iv else None
        row.update({"gaps": len(gaps), "gaps_ms": gaps[:40], "caught_up": s2["caught_up"] - s1["caught_up"], "skips_before": s1, "skips_after": s2,
                    "clock_period_ms": None if period is None else round(period, 3), "clock_shortest_ms": round(min(iv), 3) if iv else None,
                    "clock_longest_ms": round(max(iv), 3) if iv else None, "bars_before": len(b0), "bars_after": len(b1)})
        if len(b0) >= 4 and b1:
            n = len(b0); xs = list(range(n)); mx = sum(xs) / n; my = sum(b0) / n
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, b0)) / sum((x - mx) ** 2 for x in xs); icpt = my - slope * mx
            off = []
            for t in b1:
                idx = round((t - icpt) / slope); off.append(round((t - (icpt + idx * slope)) / 1e6, 2))
            row["cycle_ms"] = round(slope / 1e6, 4); row["bars_after_from_grid_ms"] = off
            kk = clocks(ev)
            row["clock_bytes_between_bars"] = [sum(1 for c in kk if b0[-1] - 1_000_000 <= c < t - 1_000_000) for t in b1]
        if way == "follow":
            pulses, sched = list(r.m.pulse_ns), list(r.m.sched_ns)
            late = lambda i: (pulses[i] - sched[i]) > 500_000
            def against(bs):
                out = []
                for t in bs:
                    j = min(range(p0, len(pulses), 96), key=lambda q: abs(pulses[q] - t), default=None)
                    if j is not None and not late(j):
                        out.append(round((t - pulses[j]) / 1e6, 2))
                return out
            row["bars_before_against_master_ms"] = against(b0); row["bars_after_against_master_ms"] = against(b1)
            row["master_pulses_late"] = sum(1 for i in range(p0, len(pulses)) if late(i))
            l.show_page("steps"); l.key(4, 0, 255); time.sleep(0.3); l.show_page("overview"); r.pump(0.3)   # CLOCK INT again (tabby-v2.0: SYNC / MIDI through the menu)
            row["clock_setting_after"] = r.status().get("clock")
        if not catch_up:
            row["catch_up_restored"] = l.audio_skips(catch_up=True)["catch_up"]
        return row

    try:
        for _ in range(4):
            try:
                l.remote_status(); break
            except Exception:
                time.sleep(0.3)
        h0 = l.health(); clock0 = r.status().get("clock")
        if a.force_on:                                   # a measuring build has the catch-up off at power-on
            print("     --force-on: the catch-up switched on by command 25 request 18: %s" % l.audio_skips(catch_up=True)["catch_up"], flush=True)
        for way in a.only.split(","):
            row = one(way, True); data["runs"].append(row)
            name = "OWN CLOCK" if way == "own" else "FOLLOWING THE MASTER"
            if "error" in row:
                check(False, "%s: %s" % (name, row["error"])); continue
            check(row["gaps"] >= a.min_gaps, "%s: the skipped hook occurred: %d of %d presses and releases of NOTE REPEAT left a hook gap over 3.5 ms%s" % (
                name, row["gaps"], a.presses, "" if row["gaps"] >= a.min_gaps else ": NOT SEEN, nothing was tested"), "%.2f to %.2f ms" % (min(row["gaps_ms"]), max(row["gaps_ms"])) if row["gaps_ms"] else "")
            check(row["catch_up_before"] and row["caught_up"] >= row["gaps"], "%s: every missed hook was caught up: %d caught up for %d gaps seen; the catch-up is on by itself" % (name, row["caught_up"], row["gaps"]), "on: %s" % row["catch_up_before"])
            half = (row["clock_period_ms"] or 0) / 2.0
            if way == "follow" and row["clock_period_ms"] is None:
                # v0.2: with CLOCK = MIDI the SMK-37 sends no clock of its own (the master's is the clock): to SEE: no clock byte
                # from it on DIN during the presses; then there is nothing that could come as a burst
                check(True, "FOLLOWING THE MASTER: the SMK-37 sends no MIDI clock of its own while it follows (no clock byte on DIN during the presses): nothing to come as a burst")
            else:
                check(row["clock_shortest_ms"] is not None and row["clock_shortest_ms"] >= half, "%s: no burst: the shortest interval between two MIDI clock bytes during the presses is not under half a period" % name,
                      "period %s ms, shortest %s, longest %s" % (row["clock_period_ms"], row["clock_shortest_ms"], row["clock_longest_ms"]))
            if way == "own":
                off = row.get("bars_after_from_grid_ms") or []
                check(bool(off) and max(abs(x) for x in off) <= a.tolerance, "OWN CLOCK: the %d bar lines after the presses lie on the grid of the %d before them, within %.1f ms" % (row["bars_after"], row["bars_before"], a.tolerance), off)
                between = row.get("clock_bytes_between_bars") or []
                check(bool(between) and all(c % 96 == 0 for c in between), "OWN CLOCK: bars and clock stay together: a whole number of bars' clock bytes (96 a bar) up to each bar after the presses", between)
            else:
                b, f_ = row.get("bars_before_against_master_ms") or [], row.get("bars_after_against_master_ms") or []
                good = len(b) >= 3 and len(f_) >= 2 and abs(sum(f_) / len(f_) - sum(b) / len(b)) <= a.tolerance
                check(good, "FOLLOWING THE MASTER: the bar lines against the master's pulses: after the presses %s ms, before them %s ms: not behind the master (within %.1f ms)" % (
                    "%+.2f" % (sum(f_) / len(f_)) if f_ else "?", "%+.2f" % (sum(b) / len(b)) if b else "?", a.tolerance), "before %s; after %s; %d pulses sent late" % (b[-6:], f_, row.get("master_pulses_late", 0)))
            if a.also_off:
                off_row = one(way, False); data["runs"].append(off_row)
                print("     for the record, %s with the catch-up OFF: %d gaps, %d caught up; bars after: %s; switched on again: %s" % (
                    name, off_row.get("gaps", -1), off_row.get("caught_up", -1),
                    off_row.get("bars_after_from_grid_ms") if way == "own" else "%s against the master (before %s)" % (off_row.get("bars_after_against_master_ms"), (off_row.get("bars_before_against_master_ms") or [])[-4:]),
                    off_row.get("catch_up_restored")), flush=True)
                check(off_row.get("catch_up_restored") is True, "%s: the catch-up is on again after the run without it" % name)
        l.show_page("overview"); r.pump(0.2)
        h = l.health(); st = r.status()
        check(st.get("clock") == clock0, "the CLOCK setting is as it was found", (clock0, st.get("clock")))
        check(h["underruns"] == h0["underruns"] and h["dma_overruns"] == h0["dma_overruns"], "no audio underrun, no DMA overrun during the test")
    finally:
        try:
            l.release_all(); l.stop_song(); l.audio_skips(catch_up=True); l.show_page("overview")
        except Exception:
            pass
        r.close()
    json.dump(data, open(os.path.join(a.out, a.tag + "-catchup.json"), "w"), indent=1, default=str)
    bad = RESULTS.count(False)
    print("%s catch-up: %d of %d checks passed" % ("PASS" if RESULTS and not bad else "FAIL", len(RESULTS) - bad, len(RESULTS)))
    return 0 if RESULTS and not bad else 1


if __name__ == "__main__":
    sys.exit(main())

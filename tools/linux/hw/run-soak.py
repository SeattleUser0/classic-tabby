#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-soak.py — a timing soak in segments: one song after the other, page after page, every note kept

Purpose
    Plays timing songs on the device again and again for --minutes, each time on the next page of --pages, with A2
    on, and measures every note-on on the DIN out and on the device's USB port (tools/linux/hw/run-15.py l2 does one
    segment; the receive times are on this computer's raw clock, tabby_link v0.23). Per segment it keeps: the band
    of every line (largest minus smallest error against the line's own grid), the largest single error, every note's
    error (in the segment's summary file), what this computer's steered clock did meanwhile (rate, and the bend an
    unmapped measurement would have shown), the device's counters (underruns, DMA overruns, CPU GUARD) and stuck
    notes. A segment is "bad" when a line's band is above --band-limit ms (one line; --band-limit-many for more), a note is missing against the other
    port, a counter rose or a note stuck. The soak does not stop at a bad segment: it goes on and says how many.

    Songs: --songs "16:1,15:8" = slot 16 with one line and slot 15 with eight lines (the timing songs; they end by
    themselves after 120 s). Files: <tag>-NN-*.{txt,json,csv} per segment (run-15's), <tag>-soak.json and
    <tag>-soak.txt (the table).

Usage (browser closed)
    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-soak.py --minutes 65 --tag soak-v0423 --out DIR

Version: 0.5

Revision log
    v0.5  2026-12-01  The owner's rule: a segment with a real panel press in it (the firmware's input log) is DISTURBED,
                      not bad; it is played again after the others and only that play counts; its summary file is
                      set aside (.disturbed). Disturbed twice: the soak does not pass (neither counted).
    v0.4  2026-11-18  tabby-v1.0.2 (EVENT LEAD): --events-ahead-ms N: on both ports every scene entry after the first must
                      have sent its last event message at least N ms before the next note-on, with no note-on inside
                      the burst; --skip-first-note: the first note of a line (at SEQ PLAY, where the first scene's
                      events have no lead) is left out of the DIN band.
    v0.3  2026-11-18  --row-events 17,6 --row-seconds 8: the song's scenes send that many event messages at each entry,
                      that far apart: every entry inside the segment must have its burst, of that size, on both
                      ports. v0.2 only compared the ports with each other, and so passed a two-hour soak in which
                      whole bursts were missing on both (tabby-v1.0; docs/BUILD.md 62).
    v0.2  2026-11-18  For a song with row events (the Wrong Room song): --din-band-limit (on one DIN cable a scene's program
                      changes and controllers pass ahead of its first notes, about 0.8 ms each: 17 events at the loop
                      point are 14 ms; USB carries them at once), and every segment's program changes, controllers,
                      note-ons and note-offs are counted on both ports and must agree (--events: there must be some).
    v0.1  2026-11-18  First version (the user's priority 1 of 2026-11-18: the 9.9 ms run of tabby-v04.23-rc1).
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tabby_link as T


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--minutes", type=float, default=65.0)
    p.add_argument("--songs", default="16:1,15:8", help="slot:lines, ...")
    p.add_argument("--pages", default="overview,clips,scenes,steps,mixer,actions")
    p.add_argument("--seconds", type=int, default=125, help="capture per segment (the timing songs last 120 s)")
    p.add_argument("--band-limit", type=float, default=2.5, help="ms, one line (the goal is 2)")
    p.add_argument("--band-limit-many", type=float, default=3.5, help="ms, several lines (the goal is about 3; on DIN notes due together leave one after the other)")
    p.add_argument("--din-band-limit", type=float, default=0.0, help="ms; v0.2: its own limit for the DIN port (0: as the other limits)")
    p.add_argument("--events", action="store_true", help="v0.2: the song has row events: program changes and controllers must be seen in every segment")
    p.add_argument("--row-events", default="", help="v0.3: event messages per scene entry, in the order of the scenes, e.g. 17,6")
    p.add_argument("--events-ahead-ms", type=float, default=0.0, help="v0.4: every scene entry's last event at least this long before the next note-on (0: not checked)")
    p.add_argument("--skip-first-note", action="store_true", help="v0.4: leave each line's first note out of the DIN band")
    p.add_argument("--row-seconds", type=float, default=8.0, help="v0.3: seconds from one scene entry to the next")
    p.add_argument("--tag", default="soak")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    songs = [tuple(int(x) for x in s.split(":")) for s in a.songs.split(",")]
    pages = a.pages.split(",")
    end = time.monotonic() + a.minutes * 60.0
    rows = []; n = 0; t_begin = time.time()
    # v0.5 (the owner's rule of 2026-12-01): a segment with a REAL panel press in it (the firmware's input log knows a hand
    # from a remote command) is DISTURBED, not bad: it is played once more after the others, and only that play counts
    again = []; seen = T.real_presses()
    while time.monotonic() < end or again:
        rerun = None
        if time.monotonic() >= end:
            rerun = again.pop(0)
        if oc_guard.blocked():      # OC-GUARD: between the segments: the Orange Cat soak began: stop, exit code 75 (interrupted)
            print("INTERRUPTED: " + oc_guard.message("the next segment", oc_guard.blocked()), flush=True); sys.exit(oc_guard.EXIT_INTERRUPTED)
        slot, lines = songs[n % len(songs)]
        page = pages[(n // len(songs)) % len(pages)]
        if rerun:
            slot, lines, page = rerun["song"], rerun["lines"], rerun["page"]
        tag = "%s-%02d" % (a.tag, n + 1)
        cmd = [sys.executable, os.path.join(HERE, "run-15.py"), "l2", "--a2", "on", "--seconds", str(a.seconds), "--play", str(slot), "--page", page, "--tag", tag, "--out", a.out]
        t0 = time.time()
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        row = {"segment": n + 1, "at_min": round((t0 - t_begin) / 60.0, 1), "song": slot, "lines": lines, "page": page, "exit": r.returncode}
        try:
            s = json.load(open(os.path.join(a.out, tag + "-summary.json")))
            for port in ("din", "usb"):
                q = s[port]
                errs = [abs(e) for v in q["lines"].values() for e in v.get("errors_ms", [])]
                if a.skip_first_note and port == "din":
                    bands = [max(v["errors_ms"][1:]) - min(v["errors_ms"][1:]) for v in q["lines"].values() if len(v.get("errors_ms", [])) > 2]
                    if bands: q["band_min_ms"], q["band_max_ms"] = min(bands), max(bands)
                row[port] = {"notes": q["notes"], "lines": len(q["lines"]), "band_min_ms": round(q.get("band_min_ms", 0), 2), "band_max_ms": round(q.get("band_max_ms", 99), 2),
                             "all_lines_band_ms": round(q.get("all_lines_band_ms", q.get("band_max_ms", 99)), 2), "worst_error_ms": round(max(errs, default=99.0), 2),
                             "stuck": q["stuck"], "clock_ratio": q.get("clock_ratio")}
            row["clock"] = {"steer_ppm": s["din"].get("clock_steer_ppm"), "parted_ms": s["din"].get("clock_parted_ms"), "bend_ms": s["din"].get("clock_bend_ms")}
            hb, ha = s["health_before"], s["health_after"]
            row["device"] = {k: ha[k] - hb[k] for k in ("underruns", "dma_overruns", "adapted", "midi_dropped") if k in ha and k in hb}
            row["device"]["render_peak_ms"] = ha.get("render_peak_ms")
            row["differences"] = s.get("din_usb_differences")
            row["shown_page"] = s.get("page")
            bad = []
            import csv, collections
            cnt = collections.Counter(); ev_t = {"din": [], "usb": []}; on_t = {"din": [], "usb": []}
            with open(os.path.join(a.out, tag + "-din-usb.csv"), newline="") as f:
                for q in csv.DictReader(f):
                    cnt[(q["port"], q["kind"])] += 1
                    if q["kind"] in ("program", "cc"):
                        ev_t[q["port"]].append(float(q["t_ms"]))
                    elif q["kind"] == "note_on":
                        on_t[q["port"]].append(float(q["t_ms"]))
            if a.row_events:
                want = [int(x) for x in a.row_events.split(",")]
                for port in ("din", "usb"):
                    bursts = []
                    for t in ev_t[port]:
                        if bursts and t - bursts[-1][-1] < 300.0: bursts[-1].append(t)
                        else: bursts.append([t])
                    sizes = [len(b) for b in bursts]
                    gaps = [(y[0] - x[0]) / 1000.0 for x, y in zip(bursts, bursts[1:])]
                    row.setdefault("bursts", {})[port] = sizes
                    wrong = [i for i, n_ in enumerate(sizes) if n_ != want[i % len(want)]]
                    holes = [round(g, 1) for g in gaps if abs(g - a.row_seconds) > 0.5]
                    if wrong: bad.append("%s: scene entry %d sent %d event messages, %d expected" % (port, wrong[0] + 1, sizes[wrong[0]], want[wrong[0] % len(want)]))
                    if holes: bad.append("%s: %d scene entr%s without events (%.1f s between bursts)" % (port, len(holes), "y" if len(holes) == 1 else "ies", holes[0]))
                    if len(sizes) < int(a.seconds / a.row_seconds) - 1: bad.append("%s: only %d bursts" % (port, len(sizes)))
                    if a.events_ahead_ms:
                        import bisect
                        ahead = []
                        for b_ in bursts[1:]:
                            i_ = bisect.bisect_left(on_t[port], b_[0])
                            if i_ < len(on_t[port]): ahead.append(on_t[port][i_] - b_[-1])
                        row.setdefault("ahead_ms", {})[port] = [round(min(ahead), 1), round(max(ahead), 1)] if ahead else None
                        if not ahead or min(ahead) < a.events_ahead_ms: bad.append("%s: a scene's events ended %.1f ms before its first note (%.0f wanted)" % (port, min(ahead) if ahead else -1, a.events_ahead_ms))
            row["events"] = {k: [cnt[("din", k)], cnt[("usb", k)]] for k in ("note_on", "note_off", "program", "cc")}
            for k, (d_, u_) in row["events"].items():
                if d_ != u_: bad.append("%s: %d on DIN, %d on USB" % (k, d_, u_))
            if row["events"]["note_on"][0] != row["events"]["note_off"][0]: bad.append("note-ons and note-offs differ")
            if a.events and not (row["events"]["program"][0] and row["events"]["cc"][0]): bad.append("no program change or controller seen")
            for port in ("din", "usb"):
                if row[port]["lines"] != lines: bad.append("%s: %d lines, %d expected" % (port, row[port]["lines"], lines))
                if row[port]["band_max_ms"] > (a.din_band_limit if port == "din" and a.din_band_limit else a.band_limit if lines == 1 else a.band_limit_many): bad.append("%s band %.2f ms" % (port, row[port]["band_max_ms"]))
                if row[port]["stuck"]: bad.append("%s stuck notes" % port)
            if row["device"].get("underruns") or row["device"].get("dma_overruns"): bad.append("underrun / DMA overrun")
            if row["differences"]: bad.append("DIN and USB differ")
            row["bad"] = bad
        except Exception as e:
            row["bad"] = ["no summary: %r; %s" % (e, r.stdout[-300:].replace("\n", " | "))]
        now = T.real_presses(); hand = T.presses_between(seen, now); seen = now
        if rerun:
            row["rerun_of"] = rerun["segment"]
        if hand:
            row["disturbed"] = dict(hand, would_have_been=row["bad"]); row["bad"] = []
            f_ = os.path.join(a.out, tag + "-summary.json")
            if os.path.exists(f_):
                os.replace(f_, f_ + ".disturbed")      # its figures are a hand's, not the firmware's: not a table of the run
            if not rerun:
                again.append(row)
        rows.append(row); n += 1
        d, u, c = row.get("din", {}), row.get("usb", {}), row.get("clock", {})
        print("%2d %5.1f min  song %2d (%d line%s)  %-8s  DIN band %s  worst %s | USB band %s  worst %s | NUC clock %s ppm, bend %s ms | %s" % (
            row["segment"], row["at_min"], slot, lines, "" if lines == 1 else "s", page, d.get("band_max_ms"), d.get("worst_error_ms"), u.get("band_max_ms"), u.get("worst_error_ms"),
            c.get("steer_ppm"), c.get("bend_ms"), "DISTURBED: %d real press(es) at %s%s" % (row["disturbed"]["presses"], ", ".join(row["disturbed"]["times"]) or "a time the log no longer holds", "; played again at the end" if not rerun else "; AGAIN in its second play: not counted") if row.get("disturbed") else ("ok" + (" (PC %d, CC %d)" % (row["events"]["program"][0], row["events"]["cc"][0]) if a.events and row.get("events") else "")) if not row["bad"] else "BAD: " + "; ".join(row["bad"])), flush=True)
        with open(os.path.join(a.out, a.tag + "-soak.json"), "w") as f:
            json.dump({"tag": a.tag, "band_limit_ms": a.band_limit, "band_limit_many_ms": a.band_limit_many, "segments": rows}, f, indent=1)
    hands = [r for r in rows if r.get("disturbed")]
    good = [r for r in rows if not r["bad"] and not r.get("disturbed")]
    twice = [r for r in hands if r.get("rerun_of")]
    lines_out = ["%s: %d segments in %.0f minutes, %d bad" % (a.tag, len(rows), (time.time() - t_begin) / 60.0, len(rows) - len(good) - len(hands))
                 + ("" if not hands else "; %d DISTURBED by real presses (%s), played again: %s" % (len(hands), "; ".join("segment %d: %d at %s" % (r["segment"], r["disturbed"]["presses"], ", ".join(r["disturbed"]["times"]) or "?") for r in hands),
                    "all counted" if not twice else "%d disturbed a second time, NOT COUNTED" % len(twice)))]
    for lines in sorted({r["lines"] for r in rows}):
        g = [r for r in good if r["lines"] == lines]
        if g:
            lines_out.append("%d line%s, %d segments: DIN band %.2f to %.2f ms, largest single error %.2f ms; USB band %.2f to %.2f ms, largest single error %.2f ms" % (
                lines, "" if lines == 1 else "s", len(g), min(r["din"]["band_max_ms"] for r in g), max(r["din"]["band_max_ms"] for r in g), max(r["din"]["worst_error_ms"] for r in g),
                min(r["usb"]["band_max_ms"] for r in g), max(r["usb"]["band_max_ms"] for r in g), max(r["usb"]["worst_error_ms"] for r in g)))
    cl = [r["clock"] for r in rows if r.get("clock") and r["clock"].get("steer_ppm") is not None]
    if cl:
        lines_out.append("this computer's steered clock against its raw clock: %+.1f to %+.1f ppm; largest bend inside one segment %.2f ms (an unmapped measurement would have shown it as timing error)" % (
            min(c["steer_ppm"] for c in cl), max(c["steer_ppm"] for c in cl), max(c["bend_ms"] or 0 for c in cl)))
    for r in rows:
        if r["bad"]:
            lines_out.append("BAD segment %d (song %d, %s, at %.1f min): %s" % (r["segment"], r["song"], r["page"], r["at_min"], "; ".join(r["bad"])))
    text = "\n".join(lines_out)
    with open(os.path.join(a.out, a.tag + "-soak.txt"), "w") as f:
        f.write(text + "\n")
    print(text)
    return 0 if len(good) + len(hands) == len(rows) and not twice else 1


if __name__ == "__main__":
    sys.exit(main())

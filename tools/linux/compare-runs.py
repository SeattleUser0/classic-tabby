#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/compare-runs.py — a candidate's release-run tables against the last release's, row by row, before promotion

Purpose (the user's rule of 2026-11-25)
    tabby-v1.5 was promoted while its own bar-line table had gone from 60 of 60 landings (tabby-v1.4) to 36 of 60: the
    step's check only judged presses 12 ms and earlier, the figure "60 of 60" was printed and never compared, and the
    flow promoted by itself (docs/BUILD.md 71.2). Now a full candidate runs with TABBY_NO_PROMOTE=1, this tool compares
    EVERY table of its run with the last release's, and tools/linux/release-flow.sh promotes (TABBY_PROMOTE_ONLY=1)
    only when this tool finds no row worse. A candidate with a worse row is held back, with the row as the reason.

What it compares (files written into the run's directory by tools/linux/hw/rc-validate.py and the tools it runs)
    1. STEPS (<prefix>-results.json). WORSE: a step of the old run that is missing or failed; a step whose count of
       checks or of things compared ("40 of 40", "960 of 960", "9 passes", "19 segments") is lower than before: checks
       that quietly stopped running. The figures of both summaries are printed one under the other, and every
       figure followed by "ms" is compared in its place in the line (rule of 3).
    2. THE BAR LINE (<prefix>-barline.json), per case, by where the pad press was really SENT (not by the lead asked
       for: the leads have changed between releases): before the line; up to --window-in ms after it; the edge; from
       --window-out ms after it. WORSE: inside the window a press that did not land on its line; after the window a
       press that did not wait and land on the next; anywhere a clip without its first note or that never came; a
       side of the window the old run tried and the new one did not. In the edge the two outcomes are counted and a
       press that waited although the old run landed one sent later is marked "look" (the edge moves with what the
       screen is drawing; it is not a row that can be worse).
    3. EVERY OTHER TABLE: each JSON file both runs wrote under the same name (<prefix>-stop.json, the soaks'
       <prefix>-...-soak.json, every <prefix>-...-summary.json and -clips.json, <prefix>-recline.json, the guard's
       guard.json), walked leaf by leaf; the same path in both files is one row.
         times (a key ending in _ms): the largest value of the row.
             WORSE when the new one is more than --slack percent AND more than --floor ms above the old one (defaults
             25 %, 0.5 ms: under that two runs of one firmware differ by themselves; docs/BUILD.md 71.4).
         a list of more than 8 times (one line's notes): its span, largest minus smallest, judged like a time.
         faults (underruns, DMA overruns, overloads, stuck notes, dropped MIDI, CPU guard, missing, extra, bad,
             differences, bytes missing): WORSE when the new count is higher.
         counts of what was seen (matched, expected notes, lines): WORSE when lower.
         NOT compared, by name, each with its reason: see IGNORED below; they are listed at the end of the output
         with how many rows each left out, so that nothing is left out silently.
       A table of the old run that the new run did not write is WORSE.
    4. What the run kept beside the steps (results.json): unanswered remote commands (WORSE when more), tests that left
       another page or track (information: put back by the run), the device's own latest send while a song ran after
       each step (a time, as in 3).

Usage
    python3 -I tools/linux/compare-runs.py --new ../overnight/v17/tabby-v1.5.1-rc2 --old ../overnight/v16/tabby-v1.5-rc3 [--barline-old ../overnight/v15/tabby-v1.4-rc5]
    Exit 0: no row worse (the text is also written to <new>-compare.txt). Exit 1: a row is worse. Exit 2: a file is missing.

    5. With --before-last: every row again, against the release before the last one. A row worse than that is printed
       as CARRIED even when it matches the last release: a regression the last release brought in would otherwise be
       carried forward unseen. CARRIED rows do not change the exit code.

Version: 0.10

Revision log
    v0.10 2026-12-01  The catch-up test's bar-line rows are this computer's reading (and, following a master, its
                      sending): under the standing rule they are ACCEPTED BY RULE when the step passed and the
                      device caught up every skipped clock call.
    v0.9  2026-12-01  tabby-v1.7-rc3: figures SINCE POWER-ON are history, not the run: worst_boot and gap_boot rows are
                      not rows of the tables, and the device's own latest send while a song ran is each run's own
                      largest after any step (the counters are reset per step); the since-power-on figure is shown
                      as information (5.92 ms there was the test computer's power failure, 71 minutes after the
                      device's start). The step audio-gap is compared from the run's record (running, and in the
                      pressing steps), not from the figures of its line, which carry circumstances (ms before).
    v0.8  2026-11-30  The owner's standing rule: this computer's DIN / USB rows that are worse, inside the limit, with the
                      device's own figure normal, are ACCEPTED BY RULE. Step lines whose figures are table rows are
                      not judged a second time.
    v0.7  2026-11-29  irq_peak_ms is a since-power-on counter: not a row of the tables; compared from the run's own record
                      between runs that both began with an install.
    v0.6  2026-11-28  The bar line's zones by both ends of a press's command, as run-barline v0.6.
    v0.5  2026-11-28  Rare-event rows (a key ending in max_ms) are gated on the count of plays over a threshold, not on one
                      largest value (the owner's decision); with fewer than 4 plays they are printed and not gated.
    v0.4  2026-11-27  --old takes every run of the last release's build (comma separated): a row is worse only above the
                      largest those runs showed (and the slack), the spread is shown. Acceptances from
                      tools/linux/compare-accept.json. Eight lines on DIN: not a row (it follows this computer).
    v0.3  2026-11-25  --before-last (the user's rule): rows worse than the release before last are flagged.
    v0.2  2026-11-25  Every table of the run (the user's second order of the day): all JSON files leaf by leaf, the counts of
                      checks, the grace window's two sides.
    v0.1  2026-11-25  First version: steps and the bar line.
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import glob
import json
import os
import re
import sys

# rows that are not compared: key name (or a word of the path) -> the reason
IGNORED = {
    "steer_ppm": "this computer's clock steering, not the device", "bend_ms": "this computer's clock steering", "parted_ms": "this computer's clock steering",
    "din_pauses_ms": "the clock's pause around a save follows how full the sector being written is (87 to 137 ms in runs of one build); judged in the step stop against 170 ms",
    "usb_pauses_ms": "as din_pauses_ms", "din_bytes_missing": "the clock bytes inside that pause: as din_pauses_ms", "longest_pause_ms": "as din_pauses_ms", "bytes_missing": "as din_pauses_ms",
    "save_taken_ms": "how long the save takes: as din_pauses_ms",
    "eight lines, DIN as this computer times it": "two states that follow this computer (kept awake: one late time stamp in some plays), not the device; a limit in the step timing-pages; the device's own figure is compared instead",
    "worst_boot": "the latest send SINCE POWER-ON: the history of everything before the play, not the run (tabby-v1.7-rc3 carried 5.92 ms from the moment the test computer lost power); each run's own largest after any step is compared in part 4",
    "gap_boot": "the clock hook's longest gap SINCE POWER-ON: as worst_boot; the run's own figures are compared in part 4",
    "irq_peak_ms": "the audio interrupt's longest measured time SINCE POWER-ON (the board code's peak; I had called it a gap between interrupts, wrongly): it only rises until the next restart, so a play's figure is the history of everything before it (tabby-v1.6-rc3: 22.61 ms in every table, inherited from before the run); compared in part 4 from the run's own record, and only between runs that both began with an install",
    "a soak's summary of its segments": "the DIN and USB figures of <soak>-soak.json are copies of the rows of the segments' own tables (<soak>-NN-summary.json), which are compared, with the device's figure beside them",
    "at_min": "when in the run a segment was taken", "at_ms": "when since power-on the worst send was (a time stamp)",
    "clock_parted_ms": "this computer's clock steering", "clock_bend_ms": "this computer's clock steering", "t_ms": "a time stamp", "tolerance_ms": "a limit, not a result", "deadline_ms": "a constant",
    "band_limit_ms": "a limit", "band_limit_many_ms": "a limit", "period_ms": "the clock's period: the tempo (judged by the clock ratio in the step timing)",
    "remote_ms_before": "a circumstance of the worst send", "panel_ms_before": "a circumstance", "flash_ms_before": "a circumstance",
    "transport_change_ms_before": "a circumstance", "pass_gap_ms": "a circumstance",
    "stopped": "late sends while the song is stopped are the clock alone, during a flash write; reported, not judged (rc-validate, lateness)",
    "sent_before_line_ms": "where the test sent a press (the bar line and SEQ REC tables have their own comparison)", "sent_after_line_ms": "where the test sent a press",
    "first_key_before_line_ms": "where the test sent a press", "lead_ms": "what the test asked for", "offset_ms": "what the test asked for",
    "first_note_after_line_ms": "the bar line table has its own comparison", "old_note_ends_after_new_ms": "judged in the bar-line step against 3 ms",
}
FAULTS = ("underruns", "dma_overruns", "overloads", "stuck", "midi_dropped", "cpu_guard", "missing", "extra", "bad", "differences", "din_usb_differences", "din_bytes_missing", "usb_bytes_missing")
SEEN = ("matched", "expected_notes", "lines")
OWN_TABLE = ("-barline.json", "-results.json")
RARE_PLAYS = 4      # a rare-event row is gated on a count when its table has this many plays or more
RARE_MARGIN = 3     # ... and is worse when its count is more than this above the largest count of the old runs: counts of 0 to 4
                    # in 19 plays turned up by chance alone in runs of one build (docs/BUILD.md 72.1)


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("compare-runs: cannot read %s: %s" % (path, e))
        sys.exit(2)


def flatten(node, path, out):
    """Every numeric leaf under its path without list places: {path: [values]}; a list of more than 8 numbers is one row, its span."""
    if isinstance(node, dict):
        for k, v in node.items():
            flatten(v, path + (str(k),), out)
    elif isinstance(node, list):
        nums = [x for x in node if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if len(nums) > 8 and len(nums) == len(node):
            out.setdefault(path + ("(span)",), []).append(max(nums) - min(nums))
        else:
            for v in node:
                flatten(v, path, out)
    elif isinstance(node, bool):
        return
    elif isinstance(node, (int, float)):
        out.setdefault(path, []).append(node)
    elif isinstance(node, str) and path and path[-1] in FAULTS and node:
        out.setdefault(path, []).append(1)       # a fault told in words counts as one


def kind(path):
    names = [p for p in path if p != "(span)"]
    for p in names:
        if p in IGNORED:
            return "ignored", p
    last = names[-1] if names else ""
    if last in FAULTS or (path[-1] != "(span)" and any(last == f for f in FAULTS)):
        return "fault", last
    if last in SEEN:
        return "seen", last
    if last.endswith("_ms"):
        return "time", last
    return "other", last


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--new", required=True, help="path prefix of the candidate's files, e.g. ../overnight/v17/tabby-v1.5.1-rc2")
    p.add_argument("--old", required=True, help="path prefix of the last release's run")
    p.add_argument("--barline-old", default="", help="another prefix for the bar-line table (the last release whose bar line was right)")
    p.add_argument("--slack", type=float, default=25.0, help="percent a time may be above the old one")
    p.add_argument("--floor", type=float, default=0.5, help="ms a time may be above the old one whatever the percent")
    p.add_argument("--window-in", type=float, default=3.0)
    p.add_argument("--window-out", type=float, default=24.0)
    p.add_argument("--before-last", default="", help="v0.3: path prefix of the run of the release BEFORE the last one")
    a = p.parse_args()
    text, worse, look = run(a)
    # v0.4: acceptances. A row the owner has accepted for one release is printed as ACCEPTED, with who, when and why,
    # and does not hold that release back. They are kept in the repository (tools/linux/compare-accept.json); on
    # tabby-v1.5.1 the same thing was done by hand (docs/BUILD.md 71.5).
    accepted = []
    try:
        acc = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "compare-accept.json"), encoding="utf-8")).get("accepted", {})
    except (OSError, ValueError):
        acc = {}
    tag_new = load(a.new + "-results.json").get("tag")
    for x in list(worse):
        for e in acc.get(tag_new, []):
            if re.search(e["rows"], x):
                accepted.append("ACCEPTED by %s on %s (%s): %s" % (e["by"], e["date"], e["reason"], x)); worse.remove(x); break
    if accepted:
        text += "\n" + "\n".join(accepted) + "\n%d row(s) worse than the last release are accepted for %s and do not hold it back\n" % (len(accepted), tag_new)
    # v0.3 (the user's rule of 2026-11-25): a regression that came in with the last release is carried forward by every
    # comparison with that release alone. So every row is also laid against the release before last, and a row worse
    # than THAT is flagged even when it matches the last release. It does not hold the candidate back (the candidate is
    # no worse than what it replaces); it is a regression of the last release, to be recorded and found.
    if a.before_last:
        b = argparse.Namespace(**vars(a)); b.old = a.before_last; b.barline_old = ""
        _, worse2, _ = run(b)
        tag2 = load(a.before_last + "-results.json").get("tag")
        text += "\n5. AGAINST THE RELEASE BEFORE LAST (%s)\n" % tag2
        row = lambda x: re.sub(r"-?\d+(\.\d+)?", "#", x)         # the row without its figures
        also = {row(x) for x in worse}
        for x in worse2:
            text += "CARRIED: worse than %s%s: %s\n" % (tag2, "" if row(x) in also else " (not worse than the last release: it came in with the last release, or between the two)", x)
        text += "%d row(s) worse than the release before last (%s); they do not hold the candidate back, they are to be recorded and found\n" % (len(worse2), tag2)
    text += "%s compare: %d row(s) worse than the last release, %d to look at\n" % ("PASS" if not worse else "FAIL", len(worse), len(look))
    sys.stdout.write(text)
    try:
        open(a.new + "-compare.txt", "w", encoding="utf-8").write(text)
    except OSError:
        pass
    return 0 if not worse else 1


def run(a):
    """One comparison: the run a.new against the run a.old. Returns (the text, the rows worse, the rows to look at)."""
    out = []; worse = []; look = []

    def say(s=""):
        out.append(s)

    def time_worse(new, old):
        return new > old * (1 + a.slack / 100.0) and new - old > a.floor

    # v0.4 (the owner's rule of 2026-11-25): --old may name EVERY run of the last release's build, comma separated. The
    # first is the one whose lines are printed; the others widen each row to the spread those runs showed.
    olds = [x for x in a.old.split(",") if x]
    a = argparse.Namespace(**vars(a)); a.old = olds[0]
    extra_results = [load(x + "-results.json") for x in olds[1:]]
    spread = lambda vals: ("%.2f" % vals[0]) if len(vals) == 1 else "%.2f to %.2f in %d runs" % (min(vals), max(vals), len(vals))
    new = load(a.new + "-results.json"); old = load(a.old + "-results.json")
    say("NEW %s-rc%s build %s   OLD %s-rc%s build %s" % (new.get("tag"), new.get("rc"), str(new.get("device_build") or new.get("build"))[:16], old.get("tag"), old.get("rc"), str(old.get("device_build") or old.get("build"))[:16]))

    # ---- 1. steps
    say(); say("1. STEPS")
    ns = {s["step"]: s for s in new["steps"]}
    count_re = r"(\d+) (?:of \d+ )?(checks passed|note-ons matched|pictures|passes|segments|landing)"
    ms_re = r"(-?\d+(?:\.\d+)?)(?=(?:[,/ ]| to | / )*[-\d., /to]*ms)"
    for s in old["steps"]:
        n = ns.get(s["step"])
        if n is None:
            worse.append("step %s: in the old run, not in the new one" % s["step"]); say("WORSE %-13s missing in the new run" % s["step"]); continue
        mark = "ok   "
        if not n["pass"]:
            mark = "WORSE"; worse.append("step %s failed" % s["step"])
        oc = re.findall(count_re, s["summary"]); nc = re.findall(count_re, n["summary"])
        for (ov, what), (nv, what2) in zip(oc, nc):
            if what == what2 and what != "landing" and int(nv) < int(ov):
                mark = "WORSE"; worse.append("step %s: %s %s, before %s: checks or rows that no longer run" % (s["step"], nv, what, ov))
        of = [float(x) for x in re.findall(ms_re, s["summary"])]; nf = [float(x) for x in re.findall(ms_re, n["summary"])]
        for xr in extra_results:      # the spread: each figure's largest over the runs of the build
            xs = next((q for q in xr["steps"] if q["step"] == s["step"]), None)
            xf = [float(x) for x in re.findall(ms_re, xs["summary"])] if xs else []
            if len(xf) == len(of):
                of = [max(p_, q_) for p_, q_ in zip(of, xf)]
        in_tables = s["step"] in ("soak", "soak-lead", "soak-song", "timing", "timing-pages", "clips", "actions-plays")   # v0.8: their figures are rows of part 3
        if in_tables:
            pass
        elif s["step"] not in ("lateness", "audio-gap") and of and len(of) == len(nf):
            grown = [(i, o_, n_) for i, (o_, n_) in enumerate(zip(of, nf)) if time_worse(n_, o_)]
            for i, o_, n_ in grown:
                mark = "WORSE"; worse.append("step %s: figure %d of its line is %.2f ms, before %.2f at most%s" % (s["step"], i + 1, n_, o_, " in %d runs" % len(olds) if len(olds) > 1 else ""))
        elif s["step"] not in ("lateness", "audio-gap") and of and nf and time_worse(max(nf), max(of)):
            mark = "WORSE"; worse.append("step %s: its largest figure is %.2f ms, before %.2f (the lines differ in shape: largest against largest)" % (s["step"], max(nf), max(of)))
        say("%s %-13s old: %s" % (mark, s["step"], s["summary"][:400])); say("      %-13s new: %s" % ("", n["summary"][:400]))
    for name in ns:
        if name not in {s["step"] for s in old["steps"]}:
            say("new   %-13s new: %s%s" % (name, "" if ns[name]["pass"] else "FAILED: ", ns[name]["summary"][:400]))
            if not ns[name]["pass"]:
                worse.append("step %s failed" % name)

    # ---- 2. the bar line
    say(); say("2. THE BAR LINE (by where the pad press was really sent; ms after the line)")
    nb = load(a.new + "-barline.json")["rows"]
    if not os.path.exists((a.barline_old or a.old) + "-barline.json"):
        ob = []; say("   the old run has no bar-line table (the step is newer than it): nothing to compare with")
    else:
        ob = load((a.barline_old or a.old) + "-barline.json")["rows"]
    say("   old table: %s" % ((a.barline_old or a.old) + "-barline.json"))
    zones = (("before the line", -1e9, 0.0, "land"), ("inside the window, 0 to %.0f after" % a.window_in, 0.0, a.window_in + 1e-9, "land"),
             ("the edge, %.0f to %.0f after" % (a.window_in, a.window_out), a.window_in + 1e-9, a.window_out, "either"), ("after the window, %.0f or more after" % a.window_out, a.window_out, 1e9, "wait"))
    for case in sorted({r["case"] for r in ob} | {r["case"] for r in nb}) if ob else []:
        o = [r for r in ob if r["case"] == case]; n = [r for r in nb if r["case"] == case]
        if o and not n:
            worse.append("bar line, %s: not measured in the new run" % case); say("WORSE %s: not measured in the new run" % case); continue
        o_latest = max((-r["sent_before_line_ms"] for r in o if r["landed"]), default=None)
        say("   %s (the old run's latest landed press: %s ms after the line)" % (case, "-" if o_latest is None else "%.1f" % o_latest))
        for label, lo, hi, want in zones:
            # v0.6: as run-barline v0.6: "after the window" only when the command was already BEGUN after it
            def zone(r):
                end = -r["sent_before_line_ms"]; begun = -r.get("send_began_before_line_ms", r["sent_before_line_ms"])
                return "after" if begun >= a.window_out else "edge" if end >= a.window_out or end > a.window_in else "in" if end > 0 else "before"
            zname = {"land": "in" if lo == 0.0 else "before", "either": "edge", "wait": "after"}[want]
            oo = [r for r in o if zone(r) == zname]; nn = [r for r in n if zone(r) == zname]
            other = [r for r in nn if not r["landed"] and not r["waited_a_cycle"]]
            wrong = [r for r in nn if (want == "land" and not r["landed"]) or (want == "wait" and not r["waited_a_cycle"])] if want != "either" else other
            mark = "ok   "; note = ""
            if wrong:
                mark = "WORSE"; note = "   NOT AS IT MUST BE: sent %s ms after the line" % ", ".join("%.1f" % -r["sent_before_line_ms"] for r in wrong)
                worse.append("bar line, %s, %s: %d press(es) did not %s (sent %s ms after the line)" % (case, label, len(wrong), {"land": "land on the line with the first note", "wait": "wait for the next line and land there", "either": "land or wait: another outcome"}[want],
                                                                                                   ", ".join("%.1f" % -r["sent_before_line_ms"] for r in wrong)))
            elif oo and not nn and want != "either":
                mark = "WORSE"; note = "   the old run tried this side, the new one did not"
                worse.append("bar line, %s, %s: not tried in the new run (%d presses in the old one)" % (case, label, len(oo)))
            elif want == "either" and o_latest is not None:
                early = [r for r in nn if r["waited_a_cycle"] and -r["sent_before_line_ms"] <= o_latest]
                if early:
                    mark = "look "; look.append("bar line, %s, the edge: %d press(es) waited although sent no later than one the old run landed (%s against %.1f ms after the line)" % (
                        case, len(early), ", ".join("%.1f" % -r["sent_before_line_ms"] for r in early), o_latest))
            say("%s   %-34s old: %2d landed, %2d waited, %2d other of %2d   new: %2d landed, %2d waited, %2d other of %2d%s" % (
                mark, label, sum(r["landed"] for r in oo), sum(r["waited_a_cycle"] for r in oo), sum(1 for r in oo if not r["landed"] and not r["waited_a_cycle"]), len(oo),
                sum(r["landed"] for r in nn), sum(r["waited_a_cycle"] for r in nn), len(other), len(nn), note))
        headless = [r for r in n if r.get("landed_without_first_note")]
        if headless:
            say("        %d of the 'other' are clips that landed without the first note" % len(headless))

    # ---- 3. every other table
    say(); say("3. EVERY OTHER TABLE (the same file name and the same path in both runs is one row)")
    odir, opre = os.path.split(a.old); ndir, npre = os.path.split(a.new)
    pairs = []
    for f in sorted(glob.glob(os.path.join(odir, opre + "-*.json"))):
        suffix = os.path.basename(f)[len(opre):]
        if suffix.endswith(OWN_TABLE):
            continue
        pairs.append((suffix, f, os.path.join(ndir, npre + suffix)))
    pairs.append(("guard.json", os.path.join(odir, "guard-" + opre, "guard.json"), os.path.join(ndir, "guard-" + npre, "guard.json")))
    for f in sorted(glob.glob(os.path.join(ndir, npre + "-*.json"))):
        suffix = os.path.basename(f)[len(npre):]
        if not suffix.endswith(OWN_TABLE) and not os.path.exists(os.path.join(odir, opre + suffix)):
            say("new   %s: a table the old run did not write (nothing to compare it with)" % suffix)
    rows = 0; left_out = {}; others = {}; rare = []; by_rule = []
    # v0.2: the files of one family (the 19 segments of a soak, the 9 passes of the song soak, the three one-line runs)
    # are ONE table: a row is the largest value over the family. Segment against segment, the largest of 8000 events
    # in two minutes differs by itself (tried on tabby-v1.5-rc3 against tabby-v1.4-rc5: 24 "worse" rows, none in the
    # family's own largest).
    families = {}
    for suffix, fo, fn in pairs:
        if not os.path.exists(fo):
            continue
        if not os.path.exists(fn):
            worse.append("table %s: written by the old run, not by the new one" % suffix); say("WORSE %s: not written by the new run" % suffix); continue
        fam = re.sub(r"-\d+(?=-)", "-NN", suffix).lstrip("-")
        f_ = families.setdefault(fam, [[{} for _ in olds], {}, 0, [[] for _ in olds], []])
        flatten(load(fo), (), f_[0][0]); flatten(load(fn), (), f_[1]); f_[2] += 1
        one = {}; flatten(load(fo), (), one); f_[3][0].append(one)        # v0.5: each play by itself, for the counts
        one = {}; flatten(load(fn), (), one); f_[4].append(one)
        for k, x in enumerate(olds[1:], 1):
            xdir, xpre = os.path.split(x)
            fx = os.path.join(xdir, "guard-" + xpre, "guard.json") if suffix == "guard.json" else os.path.join(xdir, xpre + suffix)
            if os.path.exists(fx):
                flatten(load(fx), (), f_[0][k])
                one = {}; flatten(load(fx), (), one); f_[3][k].append(one)
    for fam, (runs_, fn_, files, old_plays, new_plays) in sorted(families.items()):
        bad_here = []; n_here = 0
        fo_ = runs_[0]
        for path, ov0 in sorted(fo_.items()):
            what, name = kind(path)
            # v0.4 (the owner's decision of 2026-11-27): eight lines on DIN as this computer times them has two states that
            # follow this computer, not the device (docs/BUILD.md 72): a limit in the step, not a row here. The device's
            # own figure for the same play (fg/late_max_ms) is the row that is compared.
            if what == "time" and fam.startswith("8x-") and path[0] == "din":
                what, name = "ignored", "eight lines, DIN as this computer times it"
            if fam.endswith("-soak.json") and path[0] == "segments" and len(path) > 1 and path[1] in ("din", "usb"):
                what, name = "ignored", "a soak's summary of its segments"   # v0.8: copies of the rows of the segments' own tables
            per_max = [max(r_[path]) for r_ in runs_ if path in r_]; per_sum = [sum(r_[path]) for r_ in runs_ if path in r_]
            ov = [max(per_max)]
            if what == "ignored":
                left_out[name] = left_out.get(name, 0) + 1; continue
            if what == "other":
                others[name] = others.get(name, 0) + 1; continue
            nv = fn_.get(path)
            if nv is None:
                bad_here.append("%s: in the old table, not in the new one" % "/".join(path)); continue
            n_here += 1
            # v0.5 (the owner's decision of 2026-11-28): a row that is the LARGEST of a rare event (a key ending in max_ms:
            # the longest pass, the latest send) says little as one figure: the event comes in one or two plays of ten
            # in every version (docs/BUILD.md 72.1). With RARE_PLAYS plays or more it is gated on the COUNT of plays over a
            # threshold (a quarter and 0.5 ms above the old plays' median): worse when that count is more than
            # RARE_MARGIN above the largest count any old run showed. With fewer plays it is printed and not gated.
            if what == "time" and path[-1].endswith("max_ms"):
                if files >= RARE_PLAYS:
                    pooled = sorted(max(f[path]) for r in old_plays for f in r if path in f)
                    limit = pooled[len(pooled) // 2] * (1 + a.slack / 100.0) + a.floor
                    old_counts = [sum(1 for f in r if path in f and max(f[path]) > limit) for r in old_plays if r]
                    new_count = sum(1 for f in new_plays if path in f and max(f[path]) > limit)
                    rare.append("%s %s: %d of %d plays over %.2f ms (the largest %.2f); before %s of %d (the largest %s)" % (
                        fam, "/".join(path), new_count, len(new_plays), limit, max(nv), " and ".join(str(c) for c in old_counts), files, spread(per_max)))
                    if new_count > max(old_counts) + RARE_MARGIN:
                        bad_here.append("%s: %d of %d plays over %.2f ms, before %s" % ("/".join(path), new_count, len(new_plays), limit, " and ".join(str(c) for c in old_counts)))
                elif time_worse(max(nv), max(ov)):
                    look.append("table %s: %s: %.2f ms, before %s: the largest of a rare event in %d play(s): not gated (counts need %d plays)" % (fam, "/".join(path), max(nv), spread(per_max), files, RARE_PLAYS))
            elif what == "time" and time_worse(max(nv), max(ov)):
                # v0.8, the owner's standing rule of 2026-11-30 (docs/BUILD.md 73.10): a row read by THIS COMPUTER (a DIN or USB
                # band, span or error) that is worse but inside its limit (the limits are the steps'; a failed step is WORSE
                # by itself), while the device's own figure for the same play is normal, is accepted by the session and
                # goes into the release notes. "The same play": the file of the family in which the row is largest.
                # "Normal": that file's fg/late_max_ms not worse than the old runs' largest by this tool's own rule.
                mine = path[0] in ("din", "usb") or (path[0] == "segments" and len(path) > 1 and path[1] in ("din", "usb"))
                own_ok = None
                if mine:
                    play = max((f for f in new_plays if path in f), key=lambda f: max(f[path]), default=None)
                    dev = ("fg", "late_max_ms"); old_dev = [max(r_[dev]) for r_ in runs_ if dev in r_]
                    if play is not None and dev in play and old_dev:
                        own_ok = not time_worse(max(play[dev]), max(old_dev))
                        own_txt = "the device's own latest send in that play %.2f ms, before %s" % (max(play[dev]), spread(old_dev))
                # v0.10: the catch-up test's bar lines are timed by this computer on DIN, and in the part that follows a
                # master this computer IS the master (its pulses carry its own load: tabby-v1.7-rc3 and -rc4, load 6 to 7.7,
                # the bars BEFORE any press 3.4 to 7.9 ms against 2.9 to 5.2). The device's own figure of that play: every
                # skipped clock call caught up; the limit: the step catchup's own checks.
                if fam == "catchup.json" and path[0] == "runs" and len(path) > 1 and path[1].startswith("bars_"):
                    mine = True
                    cu = json.load(open(a.new + "-catchup.json", encoding="utf-8")).get("runs", [])
                    step_ok = any(q["step"] == "catchup" and q["pass"] for q in new["steps"])
                    own_ok = bool(cu) and step_ok and all(r_.get("gaps") == r_.get("caught_up") for r_ in cu)
                    own_txt = "the device's own count in that test: %s clock calls skipped, %s caught up; the step's limits passed" % (sum(r_.get("gaps", 0) for r_ in cu), sum(r_.get("caught_up", 0) for r_ in cu))
                if mine and own_ok:
                    by_rule.append("table %s: %s: %.2f ms, before %s; %s" % (fam, "/".join(path), max(nv), spread(per_max), own_txt))
                else:
                    bad_here.append("%s: %.2f ms, before %s%s" % ("/".join(path), max(nv), spread(per_max), "" if not mine else "; AND the device's own figure is worse or missing (%s)" % (own_txt if own_ok is not None else "no figure")))
            elif what == "fault" and max(nv) > max(ov):
                bad_here.append("%s: %s, before %s" % ("/".join(path), max(nv), max(ov)))
            elif what == "seen" and sum(nv) < min(per_sum):
                bad_here.append("%s: %s in all, before %s" % ("/".join(path), sum(nv), min(per_sum)))
        rows += n_here
        say("%s %-34s %3d rows compared%s%s" % ("WORSE" if bad_here else "ok   ", fam, n_here, " (%d files, the largest of each row)" % files if files > 1 else "", "".join("\n        " + x for x in bad_here)))
        worse.extend("table %s: %s" % (fam, x) for x in bad_here)

    if by_rule:
        say(); say("   ACCEPTED BY RULE (this computer's reading worse, inside its limit, the device's own figure normal): into the release notes:")
        for x in by_rule:
            say("      ACCEPTED BY RULE: " + x)
    if rare:
        say(); say("   Rare-event rows, gated on the count of plays (worse: more than %d above the largest count before):" % RARE_MARGIN)
        for x in rare:
            say("      " + x)

    # ---- 4. what the run kept beside the steps
    say(); say("4. KEPT BESIDE THE STEPS")
    ou, nu = len(old.get("unanswered_commands") or []), len(new.get("unanswered_commands") or [])
    say("%s unanswered remote commands: %d, before %d" % ("WORSE" if nu > ou else "ok   ", nu, ou))
    if nu > ou:
        worse.append("unanswered remote commands: %d, before %d" % (nu, ou))
    say("info  tests that left another page or track selected (put back by the run): %d, before %d" % (len(new.get("left_by_tests") or []), len(old.get("left_by_tests") or [])))
    # v0.9: each run's OWN largest (the counters are reset before every step); the since-power-on figure is history
    run_late = lambda r: max([o_["worst"]["running"]["late_ms"] for o_ in (r.get("own_lateness_by_step") or []) if o_.get("worst")] or [0.0])
    boot_late = lambda r: max([o_["worst_boot"]["running"]["late_ms"] for o_ in (r.get("own_lateness_by_step") or []) if o_.get("worst_boot")] or [0.0])
    ol, nl = max([run_late(old)] + [run_late(x) for x in extra_results]), run_late(new)
    say("%s the device's own latest send while a song ran, the run's own largest after any step: %.2f ms, before %.2f" % ("WORSE" if time_worse(nl, ol) else "ok   ", nl, ol))
    if time_worse(nl, ol):
        worse.append("the device's own latest send while a song ran: %.2f ms, before %.2f" % (nl, ol))
    say("info  the same since power-on (history, also of what came before the run; not compared): %.2f ms, before %.2f" % (boot_late(new), boot_late(old)))
    for key, what in (("running_ms", "the clock hook's longest gap while a song ran, steps with no engine-setting call"), ("press_steps_running_ms", "the same in the steps that make an engine-setting call (caught up)")):
        og = [x for x in [(r.get("audio_gap") or {}).get(key) for r in [old] + extra_results] if x is not None]; ng = (new.get("audio_gap") or {}).get(key)
        if ng is None or not og:
            say("info  %s: %s ms; not compared: one of the runs has no such record" % (what, ng))
        else:
            bad = time_worse(ng, max(og))
            say("%s %s: %.2f ms, before %.2f" % ("WORSE" if bad else "ok   ", what, ng, max(og)))
            if bad:
                worse.append("%s: %.2f ms, before %.2f" % (what, ng, max(og)))
    def irq_record(res, prefix):
        """A run's interrupt-gap record; for a run older than rc-validate v0.31 it is read from its tables: the largest
        health_after figure of its plays, and whether its install step wrote the firmware (a restart)."""
        if res.get("irq_peak"):
            return res["irq_peak"]
        vals = []
        for f in glob.glob(prefix + "-*-summary.json"):
            try:
                vals.append(json.load(open(f, encoding="utf-8"))["health_after"]["irq_peak_ms"])
            except (OSError, ValueError, KeyError, TypeError):
                pass
        inst = next((s_["summary"] for s_ in res.get("steps", []) if s_["step"] == "install"), "")
        return {"fresh_start": "already" not in inst and bool(inst), "last_ms": round(max(vals), 2), "rose_after": []} if vals else None
    oi, ni = irq_record(old, a.old), new.get("irq_peak")
    if ni:
        if oi and oi.get("fresh_start") and ni.get("fresh_start"):
            bad = time_worse(ni["last_ms"], max([oi["last_ms"]] + [(irq_record(x, p_) or {}).get("last_ms", 0) for x, p_ in zip(extra_results, olds[1:]) if (irq_record(x, p_) or {}).get("fresh_start")]))
            say("%s the longest gap between audio interrupts since the install at the run's start: %.2f ms, before %.2f; it rose after: %s" % ("WORSE" if bad else "ok   ", ni["last_ms"], oi["last_ms"], ", ".join("%s %.2f" % tuple(x) for x in ni["rose_after"]) or "no step"))
            if bad:
                worse.append("the longest gap between audio interrupts: %.2f ms, before %.2f" % (ni["last_ms"], oi["last_ms"]))
        else:
            say("info  the longest gap between audio interrupts since power-on: %.2f ms at the end (%s); not compared: %s. It rose after: %s" % (
                ni["last_ms"], "fresh count" if ni.get("fresh_start") else "inherited count", "the old run has no such record" if not oi else "one of the two runs did not begin with an install",
                ", ".join("%s %.2f" % tuple(x) for x in ni["rose_after"]) or "no step"))
    os_, ns_ = (old.get("timing_song_scenes") or [{}])[-1].get("scenes"), (new.get("timing_song_scenes") or [{}])[-1].get("scenes")
    say("%s the timing songs' scenes at the end: %s, before %s" % ("WORSE" if os_ != ns_ else "ok   ", ns_, os_))
    if os_ != ns_:
        worse.append("the timing songs' scenes: %s, before %s" % (ns_, os_))

    say(); say("%d rows of the other tables compared. Not compared, by name (rows): %s" % (rows, "; ".join("%s (%d): %s" % (k, v, IGNORED[k]) for k, v in sorted(left_out.items())) or "none"))
    say("Numbers that are neither a time, a fault nor a count of what was seen (rows; settings, places, ids): %s" % (", ".join("%s (%d)" % kv for kv in sorted(others.items())) or "none"))
    say()
    for x in look:
        say("LOOK: " + x)
    for x in worse:
        say("WORSE: " + x)
    return "\n".join(out) + "\n", worse, look


if __name__ == "__main__":
    sys.exit(main())

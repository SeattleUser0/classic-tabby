#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/rc-validate.py — the full device test set of a release candidate (SPEC 17.13)

Purpose
    Runs, unattended, everything a build must pass on the device before it may go to the main page:

      page           builds/<tag>-rc<N>/ is live and carries the firmware build in build/
      backup-before  a full backup through the page of the firmware that is on the device (--backup-url)
      install        ONE install attempt from the release candidate's page (the normal update path, identity checked)
      identity       the device then reports the build id of build/
      song           the two-clip test song is imported (slot 7)
      program, chain, scenechain, sceneedit, takeedit, repeat, setup, record, steps, launch, launch-again, clips, timing
                     the device tests (run-*.py), the test song written anew between them
      backup         a full backup through the release candidate's page
      restore        that backup restored to the device (the page verifies after the restore)
      verify         the device verified against the file once more

    It stops at the first failed step that writes to the device (backup-before, install, restore): no further
    device writes. A failed test does not stop the other tests (they only read and play), but nothing is marked.
    When every step passed it calls tools/linux/device-gate.py mark, which lets `make promote` publish this build
    to the main page. A step that fails is reported with the tool's own last lines; hard limit 6 still applies:
    confirm a device fault with a second tool before reporting it.

    Run from the repository root, with the Python of the hardware venv:
      ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/rc-validate.py --tag tabby-v04.14 --rc 1 --out ../overnight/g8

Version: 0.39

Revision log
    v0.39 2026-12-06  The step `source` (run-source.py): a track's sound source (tabby-v1.7.3, docs/CONTROL-MAP.md 23).
    v0.38 2026-12-02  A bar-line run that did not try one of its windows (fewer than 3 presses fell into it) is played
                      once more; the second run counts.
    v0.37 2026-12-01  The owner's rule: real panel presses are counted after every step (the firmware's input log, with
                      their times); a step with one in it is DISTURBED and played again after the others, and only
                      that play counts; the line `presses` tells them. The soaks replay their own segments.
    v0.36 2026-12-01  This computer's load after each step is kept (own_lateness_by_step.computer_load) and told in the
                      line `computer` (information): candidate 3 of tabby-v1.7 measured beside another session's suite.
    v0.35 2026-11-30  The steps `scenepc` (run-scenepc.py) and `stepall` (run-stepall.py), tabby-v1.7.
    v0.34 2026-11-29  The steps that mute a track may show a caught-up hook gap too (proposed to the owner).
    v0.33 2026-11-29  The owner's gate: no missed block left uncaught while a song runs: the step `catchup`; `audio-gap` by it.
    v0.32 2026-11-29  The step `audio-gap`: the firmware's own audio-interrupt gap record, running and stopped, THE GATE.
    v0.31 2026-11-29  The step `irq-peak`: the SDK's interrupt-gap counter after every step; whether the run began with an install.
    v0.30 2026-11-28  The step `stepinput` (run-stepinput.py, tabby-v1.6); 47 screen pictures.
    v0.29 2026-11-27  Eight lines: the device's own latest send is the gate (under 3.5 ms); the DIN band a limit only.
    v0.28 2026-11-25  The step `recline` (run-recline.py); the bar-line step fails on any press sent at or before the line that
                      does not land with its first note (run-barline v0.5).
    v0.25 2026-11-23  The step `barline` (run-barline.py --limit 12).
    v0.24 2026-11-22  The timing songs' scenes are read after every test; the timing steps say the note counts.
    v0.23 2026-11-21  The step `stop` (run-stop.py): Stop latency, the clock around a save, no save without a change.
    v0.22 2026-11-21  The pages' own figure is the one while the song ran (the firmware's record).
    v0.21 2026-11-21  tabby-v1.3: the step `lateness`: the firmware's worst-lateness record, read after every test and soak.
    v0.20 2026-11-20  The device's own lateness counters are kept per step in the results (own_lateness_by_step).
    v0.19 2026-11-20  The identity read is asked again when the candidate's page did not load (a network error is not an
                      answer of the device).
    v0.18 2026-11-20  The DIN figure of the timing steps is the band without each line's first note at SEQ PLAY (it stands
                      behind Start and Song Position on the cable); that note is said and judged on its own.
    v0.17 2026-11-20  Every test starts from the state the first one found (panel-state.py v0.2 selects the track again and
                      shows the overview); what a test left is kept in the results (left_by_tests).
    v0.16 2026-11-20  tabby-v1.2.1: step guard (run-guard.py).
    v0.15 2026-11-20  An unanswered question before a soak is kept in the results with what the port brought meanwhile and
                      the device's MIDI-in drop count (it happened once, tabby-v1.2-rc5, and left nothing to look at).
    v0.14 2026-11-20  The device's own figure is not judged on ACTIONS (3.2 to 4.0 ms in every version); the question before
                      a soak is asked a second time when it got no answer.
    v0.13 2026-11-20  This computer is kept awake (a low-priority spinner per core) while a timing-sensitive tool runs; the
                      timing steps also read the device's own figure (the latest a timed event left after its due
                      time) and one line must be under 2 ms by both. The three ordinary runs use that limit too.
    v0.12 2026-11-19  tabby-v1.2: step screen: the device's own pixels (the screen copy, run-screen.py) against the
                      simulator's for every page, at rest and while playing (screens.mjs --match).
    v0.11 2026-11-19  tabby-v1.1 (the readable screen): step timing-pages: one line on CLIPS, SCENES, SYNC / MIDI, ACTIONS
                      and the mixer (under 2 ms each), eight lines on the overview, CLIPS and SCENES.
    v0.10 2026-11-18  The panel state (mutes, focus, ARP switches, CLOCK, A2) is read before the tests, after each one and at the
                      end (panel-state.py); a step that leaves it changed fails and the mutes are put back. After the
                      tabby-v1.0.1 run the device was found with track 1 muted and nothing had noticed.
    v0.9  2026-11-18  tabby-v1.0.2: --soak-lead-minutes: a second soak, the Wrong Room song with EVENT LEAD 1/16 (the step
                      `soak-lead`): every scene entry's events at least 80 ms before its first note, the DIN band by the
                      limit of the other lines (the first note at SEQ PLAY left out).
    v0.8  2026-11-18  tabby-v1.0.1: the soak requires every scene entry's events (run-soak.py v0.3: --row-events 17,6).
    v0.7  2026-11-18  tabby-v1.0: --soak-minutes N adds the step `soak` before the last backup: the Wrong Room song
                      (tests/midi-import/fixtures/wrong-room-all.mid with the rig profile, looping; tools/linux/hw/rig-song.mjs)
                      is written to song slot 6 if that slot is empty, played for N minutes in segments on six pages
                      (tools/linux/hw/run-soak.py) and deleted again.
    v0.6  2026-11-18  tabby-v04.23: run-repeat.py v0.2 has the step loop (the same step `repeat`).
    v0.5  2026-11-18  tabby-v04.22: the step `repeat` (run-repeat.py: NOTE REPEAT repeats a held key; the focus switch).
    v0.4  2026-11-18  tabby-v04.21: the step `takeedit` (run-takeedit.py: a clip shifted, notes cleared during a take, a new song made and deleted again).
    v0.3  2026-11-17  tabby-v04.16: the step `sceneedit` (run-sceneedit.py: a scene moved and deleted, a stop takes an armed take off).
    v0.2  2026-11-17  The install step accepts "already installed" (the build is on the device from an earlier candidate).
    v0.1  2026-11-17  First version (the user's release-flow rule).
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse, json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent.parent
HW = ROOT / "tools/linux/hw"
PAGES = "https://seattleuser0.github.io/classic-tabby/"
SONGOPT = '{"record":"scenes","loop":true,"rowSteps":16}'
FIRST_NOTE_MS = 3.3      # v0.18: the first note at SEQ PLAY on DIN: Start and Song Position ahead of it (1.28 ms) plus the band (2.0)
PAGE_LIMIT_MS = 2.0      # v0.11: one line with any page on the screen: under 2 ms, or the step fails
EIGHT_LIMIT_MS = 3.5     # v0.11: eight lines, the worst line (2.2 to 3.1 ms measured from tabby-v04.4 to tabby-v1.0)
BAND_LIMIT_MS = 2.5      # one line: the goal is 2 ms; above this the run fails. The bands are reported either way.
# v0.28 (the audit of docs/BUILD.md 71.4: figures that were printed and compared with nothing):
LATE_LIMIT_MS = 10.0     # the device's own latest send while a song runs: one screen band (up to 6 ms, not interruptible) and one control pass
RATIO_LIMITS = (0.9990, 1.0010)   # the device's tempo against this computer's raw clock (0.99958 in every run since tabby-v1.2: its audio clock)
BLOCK_MS = 2.9           # one audio block: a render peak at or over it is an underrun in the making
GAP_RUNNING_MS = 3.5     # v0.32: while a song runs, between two audio interrupts: one block (2.90 ms) and 0.6 ms for an interrupt that
                         # has to wait for a short masked stretch; a gap of two blocks is a block of sound that was not rendered in time
GAP_PRESS_STEPS = {"repeat", "catchup", "launch", "launch-again", "guard"}   # v0.33: the steps that press NOTE REPEAT or ARP: the engine may skip a block's
                         # clock hook there. v0.34: and the steps that MUTE a track (launch, launch-again: KNOB BANK + pad; guard: the mixer): a mute
                         # is an engine setting too and does the same (candidate 9; docs/BUILD.md 73.9). THE OWNER'S DECISION of 2026-11-30
                         # (73.10): 3.5 ms in every step with no engine-setting call (NOTE REPEAT, ARP, a mute); in the steps that make one a
                         # gap may show and must be caught up.
GAP_PRESS_MS = 12.0      # v0.33: in those steps: at most three missed hooks (four blocks, 11.6 ms): what the catch-up runs
SCREEN_PICTURES = 57     # the tour of screen-tour.json v0.6 (tabby-v1.8: the menu's levels and PADS); fewer compared pictures fails
SCREEN_NOT_TAKEN = {"save-project", "clips-stop-to-save"}   # the two pictures the tour cannot take on the device (a save in progress)
SOAK_DIN_SINGLE_MS = {0: 20.0, 2: 26.0}   # largest single DIN error: EVENT LEAD OFF: inside the band limit (20); 1/16: the first note at SEQ PLAY
                                          # behind Start and Song Position (1.3 ms), a scene's 17 event messages (16.3) and the 7 other lines' notes (6.7)
SOAK_USB_SINGLE_MS = 3.5                  # USB: nothing queues; inside the band limit of several lines


def figures(pattern, text):
    """Every match of a pattern with one group, as floats."""
    return [float(x) for x in re.findall(pattern, text)]


INTERRUPT_OUT = []     # OC-GUARD: the run's output directory, for the record of an interrupted run


def sh(cmd, timeout, log):
    """Run a command; return (exit code, output). The output is appended to the log.
    OC-GUARD v0.27: asked before EVERY command of the run, not only when the run started: when the Orange Cat soak has
    begun nothing more is started, and a command that ended with exit code 75 (it was interrupted by the soak itself)
    ends the run: oc_guard.Interrupted, which the end of this file turns into "INTERRUPTED": neither pass nor fail."""
    oc_guard.recheck(os.path.basename(str(cmd[1] if len(cmd) > 1 and str(cmd[0]).endswith(("python3", "node")) else cmd[0])))
    try:
        r = subprocess.run(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        code, out = r.returncode, r.stdout
    except subprocess.TimeoutExpired as e:
        o = e.stdout or ""      # v0.26: bytes here even with text=True: the run died on its own timeout message (tabby-v1.4-rc2)
        code, out = 124, (o.decode("utf-8", "replace") if isinstance(o, bytes) else o) + "\nTIMEOUT after %d s" % timeout
    if code == oc_guard.EXIT_INTERRUPTED:
        with open(log, "a") as f:
            f.write("\n$ %s\n%s\nINTERRUPTED (exit code 75)\n" % (" ".join(str(c) for c in cmd), out))
        raise oc_guard.Interrupted("the Orange Cat soak began during %s" % os.path.basename(str(cmd[1] if len(cmd) > 1 else cmd[0])))
    with open(log, "a") as f:
        f.write("\n$ %s\n%s\n" % (" ".join(str(c) for c in cmd), out))
    return code, out


def last_json(out):
    for line in reversed(out.strip().splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                pass
    return {}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--tag", required=True)
    p.add_argument("--rc", required=True)
    p.add_argument("--out", required=True, help="directory for the logs and results")
    p.add_argument("--backup-url", default=PAGES, help="the page of the firmware now on the device (default: the main page)")
    p.add_argument("--backups", default=str(ROOT.parent / "overnight/backups"))
    p.add_argument("--soak-minutes", type=float, default=0.0, help="v0.7: the Wrong Room soak, in minutes (0: no soak)")
    p.add_argument("--soak-lead-minutes", type=float, default=0.0, help="v0.9: the Wrong Room soak with EVENT LEAD 1/16, in minutes")
    p.add_argument("--soak-song-minutes", type=float, default=0.0, help="v0.21: the soak with one of the user's own songs (tests/fixtures/meridian_fault.mid, the densest), in minutes")
    p.add_argument("--expected", default=str(ROOT.parent / "overnight/g6/exp-v046-s13-timing-1x16.json"))
    a = p.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); INTERRUPT_OUT.append(str(out))
    rc_tag = "%s-rc%s" % (a.tag, a.rc)
    url = "%sbuilds/%s/" % (PAGES, rc_tag)
    log = out / (rc_tag + "-validate.log")
    wb_log = str(out / "workbench.log")
    py = sys.executable
    W = ["node", str(HW / "workbench.mjs")]
    build = json.loads((ROOT / "build/pro/build-identity.json").read_text())["build_id"]
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    results = {"tag": a.tag, "rc": int(a.rc), "commit": head, "build": build, "device_build": None, "page": url,
               "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "steps": []}
    file = out / (rc_tag + "-results.json")

    hands = {}; passno = [0]; GROUP = {"actions-plays": ("clips", "timing", "timing-pages", "actions-plays")}; IN_TOOL = ("soak", "soak-lead", "soak-song")
    def want(name):
        """Is this step played in this pass? All in the first; in the second those a real press disturbed in the first."""
        return not passno[0] or (name in hands and not hands[name].get("again"))
    def step(name, ok, summary):
        if passno[0] and name in hands:      # the second play of a disturbed step: this is the one that counts
            old = next(s_ for s_ in results["steps"] if s_["step"] == name)
            hands[name]["first"] = {"pass": old["pass"], "summary": old["summary"]}; hands[name]["played_again"] = True
            old.update({"pass": bool(ok), "summary": ("(played again after a real press in its first play) " + summary)[:400]})
            results["disturbed"] = hands; file.write_text(json.dumps(results, indent=1) + "\n")
            print("%s %-13s %s" % ("PASS" if ok else "FAIL", name, old["summary"][:300]), flush=True)
            return bool(ok)
        results["steps"].append({"step": name, "pass": bool(ok), "summary": summary[:400]})
        file.write_text(json.dumps(results, indent=1) + "\n")
        print("%s %-13s %s" % ("PASS" if ok else "FAIL", name, summary[:300]), flush=True)
        return bool(ok)

    def stop(why):
        print("STOPPED: %s. No further device writes. Nothing marked." % why, flush=True)
        return 1

    # page: live and the same build
    seen = ""
    for _ in range(80):
        try:
            seen = json.loads(urllib.request.urlopen(url + "assets.json", timeout=20).read()).get("build", "")
        except Exception as e:      # not there yet
            seen = "not live (%s)" % type(e).__name__
        if seen == build:
            break
        time.sleep(15)
    if not step("page", seen == build, "%s carries build %s" % (url, seen[:16])):
        return stop("the release candidate's page is not live with this build")

    # backup-before
    before = str(Path(a.backups) / ("before-%s.json" % rc_tag))
    code, o = sh(W + ["backup", "--url", a.backup_url, "--file", before, "--log", wb_log], 1200, log)
    j = last_json(o)
    if not step("backup-before", code == 0 and j.get("ok"), j.get("message") or j.get("error") or o[-200:]):
        return stop("the backup before the install failed")

    # install: one attempt
    code, o = sh(W + ["install", "--url", url, "--expect", a.tag, "--log", str(out / ("install-%s.log" % rc_tag))], 900, log)
    j = last_json(o)
    # v0.2: the same firmware build can already be on the device (an earlier candidate of this release whose failure was
    # a tool error): the page then says so and writes nothing. That counts; the identity step below proves the build.
    already = code == 0 and j.get("installed") is False and re.search(r"already installed", j.get("status") or "")
    results["installed_now"] = bool(code == 0 and j.get("installed") is True)   # v0.31: the device restarted at the start of this run
    if not step("install", (code == 0 and j.get("installed") is True) or already, (j.get("status") or j.get("error") or o[-200:]) + (" in %.0f s" % j["seconds"] if j.get("seconds") else "") + (" (this build is on the device already: nothing written)" if already else "")):
        return stop("the install did not complete (one attempt per build)")
    time.sleep(6)
    code, o = sh(W + ["info", "--url", url, "--log", wb_log], 300, log)
    j = last_json(o)
    # v0.19: the identity is read through the candidate's page in a browser. When the page did not load (tabby-v1.2.1-rc2:
    # "net::ERR_NAME_NOT_RESOLVED", this computer's name service for a moment) there is no answer of the device at all:
    # that is asked again, up to three times a minute apart, and kept in the results. An answer with another build is
    # never asked again.
    for again in range(3):
        if j.get("identity") or "net::ERR_" not in o:
            break
        results.setdefault("page_load_errors", []).append((re.search(r"net::ERR_\w+", o) or [""])[0] if re.search(r"net::ERR_\w+", o) else "?")
        time.sleep(60)
        code, o = sh(W + ["info", "--url", url, "--log", wb_log], 300, log)
        j = last_json(o)
    results["device_build"] = (j.get("identity") or {}).get("build")
    if not step("identity", results["device_build"] == build, "the device reports build %s" % str(results["device_build"])[:16]):
        return stop("the device does not run the build of this tree")

    mid = str(out / "clips-song.mid")
    def song():
        c1, o1 = sh(["node", str(HW / "clips-song.mjs"), mid], 60, log)
        c2, o2 = sh(W + ["song", "--url", url, "--mid", mid, "--slot", "6", "--options", SONGOPT, "--log", wb_log], 600, log)
        return c1 == 0 and c2 == 0 and last_json(o2).get("ok"), last_json(o2)
    ok, j = song()
    step("song", ok, "the test song is in slot 7 (%s blocks, %s rows)" % (j.get("blocks"), j.get("rows")))

    # v0.10: the panel state a test must leave as it found it (tools/linux/hw/panel-state.py): read before the tests,
    # after every test and at the end; the step that changed it fails, and the mutes are put back.
    base = {}; left = []; own_by_step = []; seen_presses = []
    # v0.24: the timing songs must be as they were stored. In tabby-v1.3-rc2 the one-line song in slot 16 got a second
    # scene during a run (a scene is stored by a pad held on SCENES while the song plays; nothing in the run holds one)
    # and played on past its end from then on: 1001 notes for 960, which failed `timing` in rc4 and rc5 without a word
    # about why. The scenes of slots 13, 15 and 16 are read after every test; a change names the test.
    songs_seen = []
    def timing_songs(after):
        link = "import sys; sys.path.insert(0, %r); import tabby_link as T, time, json; l = T.Link(); time.sleep(0.3)\n" % str(HW)
        c, o = sh([py, "-c", link + "l.stop_song(); out = {}\nfor s in (12, 14, 15):\n    l.select_song(s); time.sleep(0.2); out[str(s + 1)] = l.setup_state()['scenes']\nl.select_song(6); l.close(); print(json.dumps(out))"], 60, log)
        now = last_json(o)
        if now:
            if songs_seen and songs_seen[-1]["scenes"] != now:
                step("timing-songs", False, "after the step %s the scenes of the timing songs are %s; before it %s" % (after, now, songs_seen[-1]["scenes"]))
            songs_seen.append({"after": after or "(before the tests)", "scenes": now})
    def state(after):
        timing_songs(after)
        code, o = sh([py, str(HW / "panel-state.py")] + (["--baseline", json.dumps(base), "--restore-mutes", "--restore-track"] if base else []), 120, log)
        now = last_json(o)
        # v0.20: the device's own lateness counters as each test left them (panel-state.py v0.3), kept per step
        if now.get("own_latest_ms") is not None:
            own_by_step.append({"after": after or "(before the tests)", "latest_ms": now["own_latest_ms"], "at_4ms_or_more": now.get("own_4ms_or_more"), "sent": now.get("own_sent"),
                                "worst": now.get("worst"), "worst_boot": now.get("worst_boot"),
                                "irq_peak_ms": now.get("irq_peak_ms"), "underruns": now.get("underruns"), "dma_overruns": now.get("dma_overruns"),
                                "gap": now.get("gap"), "gap_boot": now.get("gap_boot"),
                                "computer_load": [float(x) for x in open("/proc/loadavg").read().split()[:2]]})   # v0.36: 1 and 5 minutes
        # v0.37: real panel presses since the last reading (tabby_link.real_presses): the step they fell in is DISTURBED
        c_, o_ = sh([py, "-c", "import sys, json; sys.path.insert(0, %r); import tabby_link as T; print(json.dumps(T.real_presses()))" % str(HW)], 60, log)
        rp = last_json(o_)
        if rp.get("panel") is not None:
            if seen_presses and after:
                n_ = rp["panel"] - seen_presses[0]["panel"]
                if n_ > 0:
                    mine = [e for e in rp["seen"] if e["n"] >= seen_presses[0]["events"]]
                    rec = {"presses": n_, "times": sorted({e["at"] for e in mine}), "what": ["%s %s" % (e["kind"], e["id"]) for e in mine][:40]}
                    for name_ in GROUP.get(after, (after,)):
                        if name_ in hands and passno[0]:
                            hands[name_]["again"] = rec       # disturbed in its second play too: not counted
                        elif after not in IN_TOOL:
                            hands[name_] = dict(rec)
                        else:
                            results.setdefault("presses_in_soaks", {})[name_] = rec     # the soak replayed its own segments
                    results["disturbed"] = hands
                    print("DISTURBED %-13s %d real panel press(es) at %s (%s)%s" % (after, n_, ", ".join(rec["times"]) or "a time the input log no longer holds", ", ".join(rec["what"][:6]),
                          "" if after in IN_TOOL else "; its second play did not count either" if passno[0] else "; it is played again at the end of the tests"), flush=True)
            seen_presses[:] = [rp]
        if not base:
            base.update(now); return True
        # v0.17: every test starts from the state the first one found: the song stopped, the overview, the same track. What
        # a test left otherwise (another track selected, another page) is put back and kept in the results, not failed.
        if now.get("track_was") is not None or now.get("left_on_page") not in (None, "OVERVIEW"):
            left.append({"after": after, "track": now.get("track_was"), "page": now.get("left_on_page")})
        diff = {k: (base.get(k), now.get(k)) for k in ("mutes", "focus", "arp", "repeat", "clock", "a2") if base.get(k) != now.get(k) and not now.get("restored")}
        if now.get("restored"):
            diff["mutes"] = "tracks %s were left muted (unmuted again)" % now["restored"]
        if diff:
            step("state-after-" + after, False, "the panel was not left as it was found: %s" % json.dumps(diff))
        return not diff
    state("")
    # v0.13: this computer awake while MIDI times are taken. Its kernel stamps each MIDI byte when the USB interrupt is
    # served; with the machine idle the cores sit in deep sleep states and some stamps come late by 0.1 to 0.3 ms
    # (docs/BUILD.md 65.4: the same firmware, one line: 1.63 to 1.89 ms awake, up to 2.17 idle, the device's own figure
    # 1.42 to 1.75 in both). One low-priority spinner per core for as long as a timing-sensitive tool runs.
    # v0.18: the DIN band without each line's first note, and that note's place. At SEQ PLAY the first note stands behind
    # MIDI Start and Song Position on the one cable (4 bytes: 1.28 ms); it set the DIN figure of a one-line run again
    # and again (2.03 ms on ACTIONS in tabby-v1.2.1-rc1: note 0 at +1.42, the 959 others within 1.67; on USB, where
    # nothing queues, 1.67). It is said beside the band and judged on its own: no later than Start and Song Position
    # take plus the band.
    def din_without_first(tag):
        try:
            q = json.loads((out / (tag + "-summary.json")).read_text())["din"]["lines"]
            rest = [max(v["errors_ms"][1:]) - min(v["errors_ms"][1:]) for v in q.values() if len(v.get("errors_ms", [])) > 2]
            first = [v["errors_ms"][0] - sorted(v["errors_ms"][1:])[len(v["errors_ms"][1:]) // 2] for v in q.values() if len(v.get("errors_ms", [])) > 2]
            return (max(rest), max(first)) if rest else (None, None)
        except Exception:
            return None, None
    class awake:
        def __enter__(self):
            self.p = [subprocess.Popen(["nice", "-n", "19", "taskset", "-c", str(n), sys.executable, "-c", "while True: pass"]) for n in range(os.cpu_count() or 1)]
            time.sleep(0.5)
        def __exit__(self, *exc):
            for p in self.p:
                p.kill()
            for p in self.p:
                p.wait()
    def test(name, tool, extra=(), timeout=700, rewrite=True, pattern=r"^(PASS|FAIL) .*checks passed.*$"):
        if not want(name):
            return
        with awake():
            code, o = sh([py, str(HW / tool), "--song", "7", "--out", str(out), *extra], timeout, log)
        # v0.38 (tabby-v1.7-rc7): a bar-line run in which fewer than 3 presses fell into one of its windows has not tried
        # that window: that is no verdict on the device. Played once more; the second run counts as it is.
        untried = lambda o_: (lambda f_: bool(f_) and all(("FEWER THAN 3" in x and "DID NOT LAND" not in x and "NOT SO" not in x) or x.startswith("FAIL bar line: see") for x in f_))([x for x in o_.splitlines() if x.startswith("FAIL")])
        again_note = ""
        if name == "barline" and untried(o):
            again_note = " (a first run did not try one window: fewer than 3 presses fell into it; played again)"
            with awake():
                code, o = sh([py, str(HW / tool), "--song", "7", "--out", str(out), *extra], timeout, log)
        m = re.findall(pattern, o, re.M)
        lines = [l for l in o.splitlines() if re.match(pattern, l)]
        fails = [l for l in o.splitlines() if l.startswith("FAIL")]
        good = code == 0 and lines and not fails
        step(name, good, (lines[-1] if lines else "no summary line") + again_note + ("; " + " | ".join(fails[:3]) if fails else ""))
        state(name)
        if rewrite:
            song()
    # v0.37 (the owner's rule of 2026-12-01): the tests run in a loop of two passes. The second pass plays again only the
    # steps in which the firmware's input log counted a REAL panel press (DISTURBED: neither passed nor failed); only that
    # second play counts. The soaks replay their own disturbed segments (run-soak v0.5, run-songsoak v0.2) and are not
    # played a second time here.
    for attempt in (0, 1):
        passno[0] = attempt
        if attempt and not any(want(n_) for n_ in list(hands)):
            break
        if attempt and oc_guard.blocked():
            print('INTERRUPTED before the second play of the disturbed steps: ' + oc_guard.message('the second play', oc_guard.blocked()), flush=True); break
        if ok:
            test("program", "run-program.py")
            test("chain", "run-chain.py")
            test("scenechain", "run-scenechain.py")
            test("sceneedit", "run-sceneedit.py")
            test("takeedit", "run-takeedit.py")
            test("repeat", "run-repeat.py")
            test("setup", "run-setup.py")
            test("record", "run-record.py")
            test("steps", "run-steps.py")
            # v0.30 (tabby-v1.6): step input that moves on by itself (PADS INPUT on the STEP page)
            test("stepinput", "run-stepinput.py")
            # v0.33 (tabby-v1.6; the owner's gate and conditions of 2026-11-29): no missed block left uncaught while a song runs: 80
            # presses and releases of NOTE REPEAT on the SMK-37's own clock and following this computer's
            test("catchup", "run-catchup.py", extra=("--tag", rc_tag), timeout=900)
            # v0.35 (tabby-v1.7): the scene program change on the song's SCENE CH, sent and received
            test("scenepc", "run-scenepc.py")
            # v0.35 (tabby-v1.7): all notes of a step changed together (K1 past the last note = ALL)
            test("stepall", "run-stepall.py")
            # v0.39 (tabby-v1.7.3; the owner's order of 2026-12-06): engines until the memory is full, EXT and EMPTY, the pages in
            # the device's own state, an EXT track's notes on DIN and USB; the owner's project and sources put back
            test("source", "run-source.py", timeout=600)
            test("launch", "run-launch.py", rewrite=False)
            test("launch-again", "run-launch.py")
            # v0.23 (the user's request of 2026-11-21): MIDI Stop latency on DIN and USB, the clock around a save, no save without a change
            test("stop", "run-stop.py", extra=("--tag", rc_tag))
            # v0.25 (tabby-v1.4; the user's question of 2026-11-22): a launch pressed 12 ms or more before the bar line lands on it, with its first note
            test("barline", "run-barline.py", extra=("--tag", rc_tag, "--limit", "12"), timeout=2700, pattern=r"^(PASS|FAIL) bar line.*$")
            # v0.28 (the user's decision of 2026-11-25, CONTROL-MAP 13.1): SEQ REC inside the grace after the bar line starts the take on
            # that line; outside it the take is armed for the next line
            test("recline", "run-recline.py", extra=("--tag", rc_tag), timeout=900)
            if want('screen'):
                # v0.12 (tabby-v1.2): the device's own pixels. The Wrong Room song goes into slot 6 (index 5; only if that slot is
                # empty), run-screen.py runs the tour of screen-tour.json and reads the screen copy for every page, at rest and
                # while playing; screens.mjs --match runs the simulator through the same tour and compares every pixel.
                shots = out / ("screen-%s" % rc_tag)
                shots.mkdir(parents=True, exist_ok=True)
                link = "import sys; sys.path.insert(0, %r); import tabby_link as T, time; l = T.Link(); time.sleep(0.3)\n" % str(HW)
                c0, o0 = sh([py, "-c", link + "try:\n    l.stop_song(); l.select_song(5); print('HOLDS A SONG')\nexcept T.DeviceError:\n    print('EMPTY')\nl.close()"], 60, log)
                if "EMPTY" in o0:
                    r = subprocess.run(["node", str(HW / "rig-song.mjs"), str(ROOT / "tests/midi-import/fixtures/wrong-room-all.mid"), "--loop"], cwd=str(ROOT), capture_output=True, text=True)
                    (shots / "wrong-room-song.json").write_text(r.stdout)
                    c1, o1 = sh(W + ["song", "--url", url, "--song-json", str(shots / "wrong-room-song.json"), "--slot", "5", "--log", wb_log], 600, log)
                    c2, o2 = sh([py, str(HW / "run-screen.py"), "--out", str(shots), "--song", "wrong-room-song.json", "--build", build], 1500, log) if c1 == 0 else (1, "the song could not be written")
                    c3, o3 = sh(["node", str(ROOT / "tools/linux/screens.mjs"), "--match", str(shots)], 600, log) if c2 == 0 else (1, "")
                    sh([py, "-c", link + "l.stop_song(); time.sleep(0.5)\ntry:\n    l.remote(16, 2)\nexcept Exception:\n    pass\ntry:\n    l.select_song(6)\nexcept T.DeviceError:\n    pass\nl.song_delete(5); l.close()"], 120, log)
                    fails = [l for l in (o2 + "\n" + o3).splitlines() if l.startswith("FAIL")]
                    last = [l for l in (o3 or o2).splitlines() if l.startswith(("PASS", "FAIL"))]
                    # v0.28: the number of pictures compared and the list of those not taken were printed and compared with nothing:
                    # a tour that lost pictures would have passed
                    sline = last[-1] if last else ""
                    m = re.search(r"(\d+) of (\d+) pictures", sline)
                    not_taken = set(x.strip() for x in (re.search(r"not taken on the device: (.*)$", sline) or ["", ""])[1].split(",") if x.strip())
                    tour_ok = bool(m) and int(m.group(1)) == int(m.group(2)) >= SCREEN_PICTURES and not_taken <= SCREEN_NOT_TAKEN
                    step("screen", c2 == 0 and c3 == 0 and tour_ok, (last[-1] if last else (o2 or o1)[-200:]) + ("; " + " | ".join(f[:110] for f in fails[:4]) if fails and (c2 or c3) else "")
                         + ("" if tour_ok or c2 or c3 else "; FEWER THAN %d PICTURES COMPARED, OR OTHERS NOT TAKEN THAN %s" % (SCREEN_PICTURES, ", ".join(sorted(SCREEN_NOT_TAKEN)))))
                else:
                    step("screen", False, "song slot 6 is not empty: the tour's song could not be written")
                state("screen")
                song()
            if want('guard'):
                # v0.16 (tabby-v1.2.1): the CPU guard with the Wrong Room song as it is, and with every internal sound muted on the
                # mixer: a muted sound must not load the engine (run-guard.py). The song goes into slot 6 as for the screen step.
                c0, o0 = sh([py, "-c", link + "try:\n    l.stop_song(); l.select_song(5); print('HOLDS A SONG')\nexcept T.DeviceError:\n    print('EMPTY')\nl.close()"], 60, log)
                if "EMPTY" in o0:
                    c1, o1 = sh(W + ["song", "--url", url, "--song-json", str(shots / "wrong-room-song.json"), "--slot", "5", "--log", wb_log], 600, log)
                    c2, o2 = sh([py, str(HW / "run-guard.py"), "--song", "6", "--seconds", "20", "--only", "as it is,internal sounds muted", "--out", str(out / ("guard-%s" % rc_tag))], 400, log) if c1 == 0 else (1, o1)
                    sh([py, "-c", link + "l.stop_song(); time.sleep(0.5)\ntry:\n    l.select_song(6)\nexcept T.DeviceError:\n    pass\nl.song_delete(5); l.close()"], 120, log)
                    last = [x for x in o2.splitlines() if x.startswith(("PASS", "FAIL"))]
                    # v0.28: the song as it is: its block must be rendered inside the block's time (printed until now, not judged)
                    m = re.search(r"as it is [\d.]+ adaptations a second, a block ([\d.]+) ms \(of ([\d.]+)\)", last[-1] if last else "")
                    in_time = bool(m) and float(m.group(1)) < float(m.group(2))
                    step("guard", c2 == 0 and bool(last) and in_time, (last[-1] if last else o2[-200:]) + ("" if in_time or not last else "; THE SONG'S BLOCK IS NOT RENDERED INSIDE ITS TIME"))
                else:
                    step("guard", False, "song slot 6 is not empty: the song could not be written")
                state("guard")
                song()
            if want('actions-plays'):
                # the timing song (slot 13 of the device, as imported) and the one-line timing run
                with awake():
                    code, o = sh([py, str(HW / "run-clips.py"), "--song", "13", "--expected", a.expected, "--out", str(out), "--tag", rc_tag + "-s13"], 600, log)
                lines = [l for l in o.splitlines() if l.startswith(("PASS", "FAIL"))]
                # v0.28: the render peak, the CPU guard and the tempo were printed and not judged: the timing song must render inside
                # a block, never wake the guard, and run at the device's tempo
                peak = figures(r"render peak ([\d.]+) ms", o); woke = figures(r"CPU GUARD \+(\d+)", o); tempo = figures(r"tempo x ([\d.]+)", o)
                calm = bool(peak) and max(peak) < BLOCK_MS and bool(woke) and not any(woke) and len(tempo) >= 2 and all(RATIO_LIMITS[0] <= x <= RATIO_LIMITS[1] for x in tempo)
                step("clips", code == 0 and lines and not any(l.startswith("FAIL") for l in lines) and calm, (" | ".join(l[:120] for l in lines[-3:]) or o[-200:])
                     + ("; render peak %s ms, CPU GUARD %s, tempo %s%s" % (peak, woke, tempo, "" if calm else ": NOT inside a block of %.1f ms / the guard woke / the tempo outside %s" % (BLOCK_MS, (RATIO_LIMITS,)))))
                bands = {}
                runs = []
                own = []    # v0.13: the device's own figure: the latest a timed event left after its due time
                rests = []  # v0.18: (the DIN band without the first note, the first note's place) per run
                for n in range(3):
                    with awake():
                        code, o = sh([py, str(HW / "run-15.py"), "l2", "--a2", "keep", "--seconds", "125", "--play", "16", "--page", "overview", "--tag", "%s-1x16-%d" % (rc_tag, n + 1), "--out", str(out)], 500, log)
                    m = re.search(r"^F \+ G: .*latest ([\d.]+) ms", o, re.M)
                    own.append(float(m.group(1)) if m else None)
                    rests.append(din_without_first("%s-1x16-%d" % (rc_tag, n + 1)))
                    for port in ("DIN", "USB"):
                        m = re.search(r"^%s: (\d+) notes on 1 line\(s\); band per line [\d.]+\.\.([\d.]+) ms.*clock ratio ([\d.]+)" % port, o, re.M)
                        if m:
                            bands.setdefault(port, []).append((int(m.group(1)), float(m.group(2)), m.group(3)))
                    runs.append(code)
                din, usb = bands.get("DIN", []), bands.get("USB", [])
                good = (len(din) == 3 and len(usb) == 3 and all(n == 960 for n, _, _ in din + usb) and all(b < PAGE_LIMIT_MS for _, b, _ in usb) and not any(runs)
                        and all(x is not None and x < PAGE_LIMIT_MS for x in own) and all(r is not None and r < PAGE_LIMIT_MS and f < FIRST_NOTE_MS for r, f in rests)
                        # v0.28: the clock ratio was printed and not judged
                        and all(RATIO_LIMITS[0] <= float(r) <= RATIO_LIMITS[1] for _, _, r in din + usb))
                step("timing", good, ("" if all(n == 960 for n, _, _ in din + usb) else "NOTES %s, NOT 960: THE TIMING SONG IN SLOT 16 IS NOT AS STORED. " % sorted(set(n for n, _, _ in din + usb))) + "one line, 960 notes, three runs: DIN %s ms (the first note at SEQ PLAY %s behind Start; with it %s); USB %s ms; the device's own latest send %s ms; clock ratio %s" % (
                    ", ".join("?" if r is None else "%.2f" % r for r, _ in rests), ", ".join("?" if f is None else "%+.2f" % f for _, f in rests), ", ".join("%.2f" % b for _, b, _ in din),
                    ", ".join("%.2f" % b for _, b, _ in usb), ", ".join("?" if x is None else "%.2f" % x for x in own), ", ".join(sorted({r for _, _, r in din}))))
                # v0.11 (tabby-v1.1, the readable screen): the same one-line song with each of the other pages on the screen, and
                # the eight-line song (slot 15) on the three pages looked at while playing. One line must stay under 2 ms on every
                # page (the user's limit); eight lines under EIGHT_LIMIT_MS for every line.
                got, bad = [], 0
                for lines_n, slot, page in [(1, "16", pg) for pg in ("clips", "scenes", "steps", "actions", "mixer")] + [(8, "15", pg) for pg in ("overview", "clips", "scenes")]:
                    with awake():
                        code, o = sh([py, str(HW / "run-15.py"), "l2", "--a2", "keep", "--seconds", "125", "--play", slot, "--page", page, "--tag", "%s-%dx-%s" % (rc_tag, lines_n, page), "--out", str(out)], 500, log)
                    m = re.search(r"^F \+ G: .*latest ([\d.]+) ms", o, re.M)
                    latest = float(m.group(1)) if m else None
                    # v0.22: the figure while the song ran, from the firmware's record (run-15 v0.16). The F + G figure also counts
                    # the clock bytes before SEQ PLAY and after the stop: a save by itself there read 115.92 ms on SCENES in
                    # tabby-v1.3-rc2 and failed a run whose song was never late.
                    m = re.search(r"^RUNNING latest ([\d.]+) ms", o, re.M)
                    if m:
                        latest = float(m.group(1))
                    worst = {}
                    for port in ("DIN", "USB"):
                        m = re.search(r"^%s: (\d+) notes on %d line\(s\); band per line [\d.]+\.\.([\d.]+) ms" % (port, lines_n), o, re.M)
                        if m:
                            worst[port] = float(m.group(2))
                    limit = PAGE_LIMIT_MS if lines_n == 1 else EIGHT_LIMIT_MS
                    # the device's own figure counts every timed event. On ACTIONS it has been 3.2 to 4.0 ms in every version
                    # (tabby-v1.1: 3.99): the page reads the song storage twice a second and about ten events of 8000 leave
                    # late, none of them a note of the line. It is reported there, not judged (v0.14).
                    rest, first = din_without_first("%s-%dx-%s" % (rc_tag, lines_n, page))
                    ok = (code == 0 and len(worst) == 2 and worst["USB"] < limit and rest is not None and rest < limit and first < FIRST_NOTE_MS + (0.0 if lines_n == 1 else 7 * 0.96)
                          # v0.28: on ACTIONS and with eight lines the device's own figure was "reported, not judged": it has the limit
                          # of the lateness step there (10 ms: one screen band and one control pass); elsewhere one line's 2 ms
                          # v0.29 (the owner's decision of 2026-11-27, docs/BUILD.md 72): with eight lines THE GATE is the device's own
                          # figure, under the eight-line limit: the DIN band as this computer times it has two states that follow
                          # this computer (2.0 to 2.3 or, with one late time stamp, 2.6 to 2.96 ms); it stays a limit check above
                          and latest is not None and latest < (EIGHT_LIMIT_MS if lines_n > 1 else LATE_LIMIT_MS if page == "actions" else PAGE_LIMIT_MS))
                    bad += not ok
                    got.append("%s %s %s/%s/%s" % ("1L" if lines_n == 1 else "8L", page, "?" if rest is None else "%.2f" % rest, "%.2f" % worst["USB"] if "USB" in worst else "?", "?" if latest is None else "%.2f" % latest))
                step("timing-pages", not bad, "worst line DIN (without each line's first note at SEQ PLAY) / USB / the device's own latest send, ms: " + "; ".join(got))
                # v0.30 (the owner's decision of 2026-11-28; docs/BUILD.md 72.1): the long control pass and the late send on ACTIONS come
                # in one or two plays of ten, in every version: one play says little. Four more plays of the one-line song on
                # ACTIONS, so that compare-runs can gate on the COUNT of plays (the table 1x-actions-NN). Each within the limits
                # of the first.
                again = []; bad = 0
                for n in range(2, 6):
                    with awake():
                        code, o = sh([py, str(HW / "run-15.py"), "l2", "--a2", "keep", "--seconds", "125", "--play", "16", "--page", "actions", "--tag", "%s-1x-actions-%d" % (rc_tag, n), "--out", str(out)], 500, log)
                    m = re.search(r"^RUNNING latest ([\d.]+) ms", o, re.M); latest = float(m.group(1)) if m else None
                    m = re.search(r"^USB: (\d+) notes on 1 line\(s\); band per line [\d.]+\.\.([\d.]+) ms", o, re.M)
                    usb_band = float(m.group(2)) if m and int(m.group(1)) == 960 else None
                    ok = code == 0 and usb_band is not None and usb_band < PAGE_LIMIT_MS and latest is not None and latest < LATE_LIMIT_MS
                    bad += not ok
                    again.append("%s/%s" % ("?" if usb_band is None else "%.2f" % usb_band, "?" if latest is None else "%.2f" % latest))
                step("actions-plays", not bad, "four more plays of one line on ACTIONS, USB band / the device's own latest send, ms: " + "; ".join(again))
                state('actions-plays')
                song()

        # v0.7: the soak with the Wrong Room song (slot 6 on the screen, index 5; only if that slot is empty)
        # v0.9: twice: with EVENT LEAD OFF (as every song has it that never set it) and with EVENT LEAD 1/16
        if not attempt:
            unanswered = []
        for name, minutes, lead, extra in (("soak", a.soak_minutes, 0, ["--din-band-limit", "20"]),
                                           ("soak-lead", a.soak_lead_minutes, 2, ["--events-ahead-ms", "80", "--skip-first-note"])):
            if minutes <= 0 or attempt:
                continue
            link = "import sys; sys.path.insert(0, %r); import tabby_link as T, time; l = T.Link(); time.sleep(0.3)\n" % str(HW)
            c0, o0 = sh([py, "-c", link + "try:\n    l.stop_song(); l.select_song(5); print('HOLDS A SONG')\nexcept T.DeviceError:\n    print('EMPTY')\nl.close()"], 60, log)
            if "EMPTY" not in o0 and "HOLDS A SONG" not in o0:    # v0.14: one unanswered remote command (tabby-v1.2-rc5): ask once more
                # v0.15: and keep what is known: the error now says what the port brought meanwhile (tabby_link v0.26); the
                # device's MIDI-in drop count and flash times are read with the second question
                unanswered.append({"before": name, "error": o0.strip().splitlines()[-1][:300] if o0.strip() else "no output"})
                time.sleep(2)
                c0, o0 = sh([py, "-c", link + "h = l.health(); d = l.diag(0); print('AFTER NO REPLY: midi_dropped %d, flash erase max %.1f ms' % (h['midi_dropped'], d['flash']['erase_max_ms']))\ntry:\n    l.stop_song(); l.select_song(5); print('HOLDS A SONG')\nexcept T.DeviceError:\n    print('EMPTY')\nl.close()"], 60, log)
                unanswered[-1]["second"] = " | ".join(o0.strip().splitlines()[-2:])[:300]
            songfile = str(out / ("wrong-room-song-lead%d.json" % lead))
            c1 = 1
            if "EMPTY" in o0:
                r = subprocess.run(["node", str(HW / "rig-song.mjs"), str(ROOT / "tests/midi-import/fixtures/wrong-room-all.mid"), "--loop", "--event-lead", str(lead)], cwd=str(ROOT), capture_output=True, text=True)
                Path(songfile).write_text(r.stdout)
                c1, o1 = sh(W + ["song", "--url", url, "--song-json", songfile, "--slot", "5", "--log", wb_log], 600, log)
            if c1 == 0:
                tag = rc_tag + ("-wrongroom" if not lead else "-wrongroom-lead")
                c2, o2 = sh([py, str(HW / "run-soak.py"), "--minutes", str(minutes), "--songs", "6:8", "--seconds", "125", "--events", "--row-events", "17,6", "--row-seconds", "8",
                             *extra, "--tag", tag, "--out", str(out)], int(minutes * 60 + 900), log)
                tail = [l for l in o2.splitlines() if l.startswith(tag + ":") or "lines," in l or l.startswith("BAD")]
                sh([py, "-c", link + "l.stop_song(); time.sleep(0.5)\ntry:\n    l.select_song(6)\nexcept T.DeviceError:\n    pass\nl.song_delete(5); l.close()"], 120, log)
                # v0.28: "largest single error" was printed and not judged (with EVENT LEAD the first note at SEQ PLAY is left
                # out of the band, and nothing else looked at it)
                single = re.search(r"DIN band [\d.]+ to [\d.]+ ms, largest single error ([\d.]+) ms; USB band [\d.]+ to [\d.]+ ms, largest single error ([\d.]+) ms", o2)
                within = bool(single) and float(single.group(1)) <= SOAK_DIN_SINGLE_MS[lead] and float(single.group(2)) <= SOAK_USB_SINGLE_MS
                step(name, c2 == 0 and within, ("EVENT LEAD %s: " % ("1/16" if lead else "OFF")) + (" | ".join(tail[:4]) or o2[-300:])
                     + ("" if within or c2 else "; A SINGLE ERROR OVER ITS LIMIT (DIN %.0f ms, USB %.1f ms)" % (SOAK_DIN_SINGLE_MS[lead], SOAK_USB_SINGLE_MS)))
            else:
                step(name, False, "song slot 6 is not empty, or the Wrong Room song could not be written: %s" % (o0.strip()[-80:]))
            state(name)
            song()

        # v0.21 (the user's answer of 2026-11-21): a soak with one of the user's own songs: the densest MIDI file of theirs on
        # this computer, tests/fixtures/meridian_fault.mid (2189 note-ons in the file, 1532 in the eight tracks the import
        # keeps, up to 9 due together). To SEE in every pass: every note of the file, in order, on DIN and USB; USB within
        # 4 ms of a straight line, DIN within 4 ms plus the cable time of the notes due together; the song ends by itself.
        if a.soak_song_minutes > 0 and not attempt:
            link = "import sys; sys.path.insert(0, %r); import tabby_link as T, time; l = T.Link(); time.sleep(0.3)\n" % str(HW)
            c0, o0 = sh([py, "-c", link + "try:\n    l.stop_song(); l.select_song(5); print('HOLDS A SONG')\nexcept T.DeviceError:\n    print('EMPTY')\nl.close()"], 60, log)
            # its own name and a copy outside the repository: `mid` is the test song's file, which song() writes anew
            # (tabby-v1.3-rc1: this block called its file `mid` too, and song() then wrote the test song over the fixture)
            user_mid = str(out / "meridian_fault.mid"); opts = '{"record":"scenes"}'
            Path(user_mid).write_bytes((ROOT / "tests/fixtures/meridian_fault.mid").read_bytes())
            if "EMPTY" in o0:
                r = subprocess.run(["node", str(HW / "expected-events.mjs"), user_mid, "--options", opts], cwd=str(ROOT), capture_output=True, text=True)
                exp = out / "meridian-expected.json"; exp.write_text(r.stdout)
                c1, o1 = sh(W + ["song", "--url", url, "--mid", user_mid, "--slot", "5", "--options", opts, "--log", wb_log], 600, log)
                if c1 == 0:
                    tag = rc_tag + "-meridian"
                    c2, o2 = sh([py, str(HW / "run-songsoak.py"), "--song", "6", "--expected", str(exp), "--minutes", str(a.soak_song_minutes), "--tag", tag, "--out", str(out)], int(a.soak_song_minutes * 60 + 900), log)
                    sh([py, "-c", link + "l.stop_song(); time.sleep(0.5)\ntry:\n    l.select_song(6)\nexcept T.DeviceError:\n    pass\nl.song_delete(5); l.close()"], 120, log)
                    tail = [x for x in o2.splitlines() if x.startswith(("PASS " + tag + ":", "FAIL " + tag + ":"))]
                    # v0.28: the device's own latest send in the song soak was printed and not judged
                    own_song = figures(r"the device's own latest send ([\d.]+) ms", tail[-1] if tail else "")
                    on_time = bool(own_song) and own_song[0] < LATE_LIMIT_MS
                    step("soak-song", c2 == 0 and on_time, "Meridian Fault: " + (tail[-1] if tail else o2[-300:]) + ("" if on_time or c2 else "; THE DEVICE'S OWN LATEST SEND IS NOT UNDER %.0f ms" % LATE_LIMIT_MS))
                else:
                    step("soak-song", False, "the song could not be written: %s" % o1.strip()[-200:])
            else:
                step("soak-song", False, "song slot 6 is not empty: %s" % o0.strip()[-80:])
            state("soak-song")
            song()

    # backup, restore, verify through the release candidate's page
    after = str(Path(a.backups) / ("after-%s.json" % rc_tag))
    code, o = sh(W + ["backup", "--url", url, "--file", after, "--log", wb_log], 1200, log)
    j = last_json(o)
    if not step("backup", code == 0 and j.get("ok"), j.get("message") or j.get("error") or o[-200:]):
        return stop("the full backup through the release candidate's page failed")
    code, o = sh(W + ["restore", "--url", url, "--file", after, "--log", wb_log], 1800, log)
    j = last_json(o)
    if not step("restore", code == 0 and j.get("pass") is True, j.get("message") or j.get("error") or o[-200:]):
        return stop("the restore failed")
    code, o = sh(W + ["verify", "--url", url, "--file", after, "--log", wb_log], 1200, log)
    j = last_json(o)
    step("verify", code == 0 and j.get("pass") is True, j.get("message") or j.get("error") or o[-200:])
    if state("verify"):
        step("state", True, "the panel is as it was before the tests: mutes %s, focus, ARP switches, CLOCK, A2" % ",".join(m[0] for m in base.get("mutes", [])))

    # v0.21 (tabby-v1.3; the user's request of 2026-11-21 after one reading of 115.67 ms): the firmware keeps the latest any
    # timed event left after its due time since power-on, apart for "the transport running" and "stopped", with what it
    # was doing. Read after every test (state()). To SEE: while running, nothing left LATE_LIMIT_MS or more late in any
    # step. The limit: a send waits at most for one screen band (up to 6 ms, not interruptible) and one control pass;
    # the ACTIONS page reads 3 to 4 ms in every version. A late send while stopped (the clock alone) or during a
    # transfer is reported with its circumstances and not judged: flash writes are refused while the transport runs.
    def worst_text(w):                               # as tabby_link.Link.worst_text (this script does not load the link)
        parts = []
        for name in ("running", "stopped"):
            r = w[name]
            if not r["late_ms"]:
                parts.append("%s: none" % name); continue
            ago = lambda v: "never" if v is None else "%d ms before" % v
            parts.append("%s: %.2f ms (%d at 4 ms or more) on %s, event %s, the pass before %s ms earlier; last remote command %d/%d %s, last panel action %s %d %s, flash %s%s, start/stop %s" % (
                name, r["late_ms"], r["at_4ms_or_more"], r["page"], r["event"], r.get("pass_gap_ms"), r["last_remote"][0], r["last_remote"][1], ago(r["remote_ms_before"]),
                r["last_panel"][0], r["last_panel"][1], ago(r["panel_ms_before"]), ago(r["flash_ms_before"]),
                " (a transfer within 250 ms)" if r["transfer_within_250ms"] else "", ago(r["transport_change_ms_before"])))
        return "; ".join(parts)
    seen = [o for o in own_by_step if o.get("worst_boot")]
    if seen:
        first_over = next((o for o in seen if o["worst_boot"]["running"]["late_ms"] >= LATE_LIMIT_MS), None)
        last = seen[-1]["worst_boot"]
        grew = []; before = 0.0
        for o in seen:                                   # the steps in which the record for "stopped" grew: which test it was
            v = o["worst_boot"]["stopped"]["late_ms"]
            if v > before + 0.005:
                grew.append("%s %.2f" % (o["after"], v)); before = v
        step("lateness", first_over is None,
             ("since power-on, read after each of %d steps: " % len(seen)) + worst_text(last)
             + ("; FIRST AT OR OVER %.0f ms WHILE RUNNING after the step %s" % (LATE_LIMIT_MS, first_over["after"]) if first_over else "")
             + ("; 'stopped' grew after: " + ", ".join(grew[-6:]) if grew else ""))
    else:
        step("lateness", False, "the firmware gave no worst-lateness record")
    # v0.31 (tabby-v1.6-rc3; docs/BUILD.md 73.3): the longest gap between two audio interrupts since power-on, after each
    # step. It is the SDK's counter and only ever rises until the next power-on, so two runs can be compared only when
    # both began with an install (a restart), and what counts is after which step it rose. To SEE: no audio underrun
    # and no DMA overrun came with it. The size itself has no limit yet (15 to 19 ms in every run on record; 22.61 once).
    irq = [(o["after"], o["irq_peak_ms"]) for o in own_by_step if o.get("irq_peak_ms") is not None]
    if irq:
        rose = [(a_, v) for (a_, v), (_, was) in zip(irq[1:], irq) if v > was + 0.005]
        faults = [o for o in own_by_step if o.get("underruns") is not None]
        clean = not faults or (faults[-1]["underruns"] == faults[0]["underruns"] and faults[-1]["dma_overruns"] == faults[0]["dma_overruns"])
        results["irq_peak"] = {"fresh_start": bool(results.get("installed_now")), "first_ms": irq[0][1], "last_ms": irq[-1][1], "rose_after": rose}
        step("irq-peak", clean, "the audio interrupt's longest measured time from its entry to its end since power-on (the board code's peak; what its large values are is not known, docs/BUILD.md 73.6): %.2f ms before the tests, %.2f ms after them (%s); it rose after: %s; underruns and DMA overruns during the run: %s" % (
            irq[0][1], irq[-1][1], "the run began with an install: a fresh count" if results.get("installed_now") else "no install in this run: the count is inherited from before it",
            ", ".join("%s %.2f" % x for x in rose) or "no step", "none" if clean else "SOME"))
    # v0.33 (tabby-v1.6; the owner's order and decision of 2026-11-29, docs/BUILD.md 73.7): THE GATE on the block's clock hook.
    # The firmware's own record of the longest time from one call of the block's clock hook to the next, read after
    # every step (panel-state.py: since the counters' reset = that step), apart for the transport running and stopped,
    # with what the device was doing.
    #   RUNNING, the owner's gate: "no missed block left uncaught while a song runs". The step `catchup` proves the
    #            catching up (run-catchup.py). Here: in every step that does not press NOTE REPEAT or ARP no gap over one
    #            block and a small margin (GAP_RUNNING_MS: measured 2.92 to 3.04 ms); in those that do (GAP_PRESS_STEPS)
    #            at most three missed hooks (what the catch-up runs), GAP_PRESS_MS.
    #   STOPPED: a gap over two blocks must have a flash operation with it. Its size is not limited here: around flash
    #            work the audio is suspended on purpose (fm1_audio_suspend) and the hook is not called: 0.07 to 0.25 s
    #            a save; the clock's pause around a save has its limit in the step `stop`.
    gaps = [(o["after"], o["gap"]) for o in own_by_step if o.get("gap")]
    if gaps:
        def what(r):
            return "on %s%s%s, last remote command %d/%d %s ms before, last panel action %s ms before" % (
                r["page"], ", A FLASH OPERATION RUNNING" if r["flash_running"] else ", a flash operation %s ms before" % r["flash_ms_before"] if r["flash_within_250ms"] else ", no flash operation near",
                ", a transfer within 250 ms" if r["transfer_within_250ms"] else "", r["last_remote"][0], r["last_remote"][1], r["remote_ms_before"], r["panel_ms_before"])
        plain = [g for g in gaps if g[0] not in GAP_PRESS_STEPS]; press = [g for g in gaps if g[0] in GAP_PRESS_STEPS]
        run_worst = max(plain, key=lambda g: g[1]["running"]["late_ms"]); stop_worst = max(gaps, key=lambda g: g[1]["stopped"]["late_ms"])
        press_worst = max(press, key=lambda g: g[1]["running"]["late_ms"]) if press else None
        rw, sw = run_worst[1]["running"], stop_worst[1]["stopped"]
        no_flash = [(a_, g["stopped"]) for a_, g in gaps if g["stopped"]["late_ms"] > 2 * BLOCK_MS and not (g["stopped"]["flash_running"] or g["stopped"]["flash_within_250ms"])]
        good = rw["late_ms"] <= GAP_RUNNING_MS and not no_flash and (press_worst is None or press_worst[1]["running"]["late_ms"] <= GAP_PRESS_MS)
        results["audio_gap"] = {"running_ms": rw["late_ms"], "running_after": run_worst[0], "stopped_ms": sw["late_ms"], "stopped_after": stop_worst[0],
                                "press_steps_running_ms": None if press_worst is None else press_worst[1]["running"]["late_ms"],
                                "by_step": [{"after": a_, "running_ms": g["running"]["late_ms"], "stopped_ms": g["stopped"]["late_ms"], "stopped_flash": bool(g["stopped"]["flash_running"] or g["stopped"]["flash_within_250ms"])} for a_, g in gaps]}
        step("audio-gap", good, "the longest time between two calls of the block's clock hook in any step: RUNNING %.2f ms (limit %.1f; after the step %s; %s); in the steps that press NOTE REPEAT (%s) %s ms (limit %.1f: missed hooks are caught up, the step catchup); STOPPED %.2f ms (after the step %s; %s; the audio is suspended around flash work)%s" % (
            rw["late_ms"], GAP_RUNNING_MS, run_worst[0] or "(before the tests)", what(rw), ", ".join(sorted(GAP_PRESS_STEPS)), "-" if press_worst is None else "%.2f" % press_worst[1]["running"]["late_ms"], GAP_PRESS_MS,
            sw["late_ms"], stop_worst[0] or "(before the tests)", what(sw),
            "; A STOPPED GAP OVER TWO BLOCKS WITHOUT A FLASH OPERATION after: " + ", ".join("%s %.2f" % (a_ or "(before)", r["late_ms"]) for a_, r in no_flash) if no_flash else ""))
    else:
        step("audio-gap", False, "the firmware gave no record of the block's clock hook")
    # v0.37: a step disturbed by a real press and not played again (no time, or disturbed twice) is neither passed nor failed:
    # the run is then not complete and nothing is marked; a disturbed step played again counts by its second play
    open_hands = [n_ for n_, h_ in hands.items() if not h_.get("played_again") or h_.get("again")]
    all_presses = sorted({t_ for h_ in list(hands.values()) + list((results.get("presses_in_soaks") or {}).values()) for t_ in h_["times"] + (h_.get("again") or {}).get("times", [])})
    step("presses", not open_hands, "real panel presses during the run (the firmware's input log; faders and wheels are not in it): %s" % (
        "none" if not hands and not results.get("presses_in_soaks") else "%d step(s) disturbed: %s; in the soaks: %s; times %s; %s" % (
            len(hands), ", ".join("%s (%d)" % (n_, h_["presses"]) for n_, h_ in hands.items()) or "none",
            ", ".join("%s (%d)" % (n_, h_["presses"]) for n_, h_ in (results.get("presses_in_soaks") or {}).items()) or "none", ", ".join(all_presses) or "not held by the log",
            "every disturbed step was played again and counts by that play" if not open_hands else "NOT PLAYED AGAIN UNDISTURBED: %s: neither passed nor failed, the run is not complete" % ", ".join(open_hands))))
    failed = [s["step"] for s in results["steps"] if not s["pass"] and not (s["step"] in hands and not hands[s["step"]].get("played_again"))]
    if open_hands and "presses" not in failed:
        failed.append("presses")
    results["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    results["unanswered_commands"] = unanswered    # v0.15
    results["left_by_tests"] = left                # v0.17
    results["own_lateness_by_step"] = own_by_step   # v0.20
    # v0.36: this computer's load after each step. INFORMATION (no limit: the device's own figures do not pass through this
    # computer; its DIN and USB bands do): it shows when another session's work ran beside the measuring (tabby-v1.7-rc3)
    loads = [(o_["computer_load"][1], o_["after"]) for o_ in own_by_step if o_.get("computer_load")]
    if loads:
        top = max(loads)
        step("computer", True, "information, no limit: this computer's load (5 minute average) after each step: %.1f at most (after %s); over 3.0 after: %s" % (
            top[0], top[1], ", ".join("%s %.1f" % (n_, v_) for v_, n_ in loads if v_ > 3.0) or "no step"))
    results["timing_song_scenes"] = songs_seen      # v0.24
    file.write_text(json.dumps(results, indent=1) + "\n")
    if failed:
        print("NOT MARKED: failed steps: %s. The build stays a release candidate; give its page a note (tools/linux/builds-notes.json)." % ", ".join(failed))
        return 1
    code, o = sh([sys.executable, "-I", str(ROOT / "tools/linux/device-gate.py"), "mark", "--tag", a.tag, "--rc", a.rc, "--results", str(file)], 60, log)
    print(o.strip())
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except oc_guard.Interrupted as e:
        # OC-GUARD v0.27: the device was put at rest by the tool that was running (tabby_link: every key let go, the song
        # stopped); nothing more is sent from here. The run is recorded as interrupted: neither pass nor fail.
        print("INTERRUPTED: %s. Nothing is marked; the run is neither passed nor failed. Run it again after the soak." % e, flush=True)
        try:
            with open(os.path.join(INTERRUPT_OUT[0] if INTERRUPT_OUT else ".", "INTERRUPTED-%s.txt" % time.strftime("%Y%m%dT%H%M%S")), "w") as f:
                f.write("interrupted by the Orange Cat soak: %s\nat %s\nneither pass nor fail\n" % (e, time.strftime("%Y-%m-%dT%H:%M:%S%z")))
        except Exception:
            pass
        sys.exit(oc_guard.EXIT_INTERRUPTED)

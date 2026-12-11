#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-cpu-ab.py — where the CPU guard's work in the Meridian soak comes from: the owner's project or the code

Purpose
    The owner's order of 2026-12-06: tabby-v1.7.3's Meridian soak had the CPU guard take voices back about 80 times a
    pass, tabby-v1.7's none; tabby-v1.7 was measured with a blank project, the device now holds the owner's. Settle it on
    the device: the same soak on the owner's project and on a blank one, then one pass with each of the owner's engine
    tracks switched to EXT (its notes still go out on MIDI, so every note is still checked) to show what each costs.
    The owner's project is backed up first and put back after, byte for byte, and checked:
      1. a Full backup (workbench), the workspace (kind 3), the settings (kind 8) and every track's source read
      2. the Meridian song into slot 6 (it must be empty), run-songsoak.py on the owner's project
      3. a blank project: every track EXT, then the blank engines largest first, then the blank workspace (the
         simulator's, tools/linux/hw/blank-workspace: made by --blank FILE); run-songsoak.py again
      4. the owner's project back (every track EXT, the engines largest first, the workspace); one short pass with each
         of its engine tracks on EXT in turn, the project put back after each
      5. the song deleted; the workspace, the settings and the sources read again and compared with step 1; Verify
         against the Full backup (workbench)
    Never writes kind 8 (the MIDI page, the owner's settings).

    Run (browser closed):  ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-cpu-ab.py --blank FILE --out DIR
                           [--minutes 30] [--track-minutes 3]

Version: 0.2

Revision log
    v0.2  2026-12-06  --skip-owner; the blank project's eight engines do not load one by one on the device (the SDK's -8
                      after 63 KB of engines): --blank-sources 0,1,6,4,2,0,1,2 leaves PSG out (BUILD 76.3).
    v0.1  2026-12-06  First version (the owner's order of 2026-12-06, point 3).
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse, importlib.util, json, os, subprocess, sys, time
from pathlib import Path

HW = Path(__file__).resolve().parent
ROOT = HW.parent.parent.parent
sys.path.insert(0, str(HW))
import tabby_link as T
_spec = importlib.util.spec_from_file_location("run_source", str(HW / "run-source.py")); RS = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(RS)
SIZE = {0: 5055, 1: 2271, 2: 7775, 3: 607, 4: 33471}   # the engines' heap bytes (web/engine/sound.c sim_engine_bytes)
EXT = 6
PAGE = "https://seattleuser0.github.io/classic-tabby/"


def link():
    l = T.Link(); time.sleep(0.3); return l


def shot(l, what):
    return l.query(29, bytes([19, what]), attempts=2)[1:]


def sources(l):
    return list(shot(l, 9)[16:24])


def free(l):
    d = shot(l, 10); return d[0] | d[1] << 8 | d[2] << 16 | d[3] << 24


def set_sources(l, want, log):
    """Every track to EXT first (frees each engine), then the wanted engines largest first: one hole per engine."""
    for t in range(8):
        if sources(l)[t] != EXT:
            l.query(29, bytes([16, 6, t, EXT]), attempts=1)
    for t in sorted(range(8), key=lambda t: -SIZE.get(want[t], 0)):
        if want[t] != EXT:
            l.query(29, bytes([16, 6, t, want[t]]), attempts=1)
    got = sources(l)
    log.append({"set": want, "got": got, "free": free(l)})
    if got != want:
        raise RuntimeError("the sources are %s, not %s" % (got, want))


def put(want, workspace, log):
    l = link()
    try:
        set_sources(l, want, log); time.sleep(0.5)
        RS.upload(l, 3, workspace); time.sleep(0.5)
        back = RS.download(l, 3)
        if back != workspace:
            raise RuntimeError("the workspace read back is not the one written")
    finally:
        l.close()


def last_json(out):
    for line in reversed(out.strip().splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                pass
    return {}


def sh(cmd, timeout):
    print("$ " + " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    print(r.stdout[-1500:] + r.stderr[-800:], flush=True)
    return r.returncode, r.stdout


def soak(py, out, tag, minutes, pages):
    code, o = sh([py, str(HW / "run-songsoak.py"), "--song", "6", "--expected", str(out / "meridian-expected.json"), "--minutes", str(minutes),
                  "--tag", tag, "--out", str(out), "--pages", pages], int(minutes * 60 + 900))
    f = out / (tag + "-soak.json")
    d = json.loads(f.read_text()) if f.exists() else {"passes": []}
    passes = [{"page": p["page"], "ok": p["ok"], "cpu_guard": p["audio"]["cpu_guard"], "underruns": p["audio"]["underruns"],
               "render_peak_ms": round(p["audio"]["render_peak_ms"], 2), "running_late_ms": p["worst_record"]["running"]["late_ms"],
               "own_latest_ms": p["own_latest_ms"]} for p in d["passes"]]
    return {"tag": tag, "code": code, "passes": passes}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--blank", required=True, help="the blank workspace (4264 bytes, the simulator's after boot)")
    p.add_argument("--blank-sources", default="0,1,3,4,2,0,1,2", help="the blank project's sources (the simulator's after boot)")
    p.add_argument("--out", required=True)
    p.add_argument("--minutes", type=float, default=30.0)
    p.add_argument("--track-minutes", type=float, default=3.0)
    p.add_argument("--blank-tag", default="cpu-ab-blank")
    p.add_argument("--blank-after", default="", help="v0.2: sources set after the blank workspace (an upload sets each engine track's engine)")
    p.add_argument("--no-tracks", action="store_true", help="v0.2: leave out the passes with each engine track on EXT")
    p.add_argument("--skip-owner", action="store_true", help="v0.2: leave out the soak on the owner's project (already measured)")
    a = p.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    W = ["node", str(HW / "workbench.mjs")]
    res = {"log": []}
    blank = Path(a.blank).read_bytes(); blank_src = [int(x) for x in a.blank_sources.split(",")]
    assert len(blank) == 4264, "the blank workspace is not 4264 bytes"
    # 1. the owner's state
    backup = str(ROOT.parent / "overnight/backups/before-cpu-ab.json")
    code, o = sh(W + ["backup", "--url", PAGE, "--file", backup, "--log", str(out / "workbench.log")], 1200)
    if code != 0 or not last_json(o).get("ok"):
        print("FAIL the Full backup: nothing changed"); return 1
    l = link()
    try:
        own_src = sources(l); own_ws = RS.download(l, 3); own_set = RS.download(l, 8); own_free = free(l)
        l.stop_song(); time.sleep(0.5)
        try:
            l.select_song(5); print("FAIL song slot 6 holds a song: nothing changed"); return 1
        except T.DeviceError:
            pass
    finally:
        l.close()
    (out / "owner-workspace.bin").write_bytes(own_ws); (out / "owner-settings.bin").write_bytes(own_set)
    res["owner"] = {"sources": own_src, "free": own_free}
    print("the owner's sources %s, free %d" % (own_src, own_free), flush=True)
    mid = out / "meridian_fault.mid"; mid.write_bytes((ROOT / "tests/fixtures/meridian_fault.mid").read_bytes())
    opts = '{"record":"scenes"}'
    r = subprocess.run(["node", str(HW / "expected-events.mjs"), str(mid), "--options", opts], cwd=str(ROOT), capture_output=True, text=True)
    (out / "meridian-expected.json").write_text(r.stdout)
    code, o = sh(W + ["song", "--url", PAGE, "--mid", str(mid), "--slot", "5", "--options", opts, "--log", str(out / "workbench.log")], 600)
    if code != 0:
        print("FAIL the song could not be written: nothing else changed"); return 1
    restored = False
    try:
        # 2. the owner's project
        res["A_owner"] = {"passes": []} if a.skip_owner else soak(py, out, "cpu-ab-owner", a.minutes, "overview,clips,scenes,steps,mixer,actions")
        # 3. a blank project
        put(blank_src, blank, res["log"])
        if a.blank_after:
            l = link()
            try:
                set_sources(l, [int(x) for x in a.blank_after.split(",")], res["log"])
            finally:
                l.close()
        res["B_blank"] = soak(py, out, a.blank_tag, a.minutes, "overview,clips,scenes,steps,mixer,actions")
        # 4. the owner's project, each engine track on EXT in turn
        put(own_src, own_ws, res["log"])
        res["C_tracks"] = {}
        for t in ([] if a.no_tracks else [t for t in range(8) if own_src[t] != EXT]):
            want = list(own_src); want[t] = EXT
            l = link()
            try:
                set_sources(l, want, res["log"])
            finally:
                l.close()
            res["C_tracks"][str(t + 1)] = soak(py, out, "cpu-ab-track%d-ext" % (t + 1), a.track_minutes, "overview")
            put(own_src, own_ws, res["log"])
        restored = True
    finally:
        # 5. the owner's project back whatever happened, the song deleted, everything read again
        try:
            if not restored:
                put(own_src, own_ws, res["log"])
        except Exception as e:
            res["restore_error"] = str(e); print("FAIL putting the owner's project back: %s" % e, flush=True)
        l = link()
        try:
            l.stop_song(); time.sleep(0.5)
            try:
                l.select_song(6)
            except T.DeviceError:
                pass
            l.song_delete(5)
            res["after"] = {"sources": sources(l), "workspace_same": RS.download(l, 3) == own_ws, "settings_same": RS.download(l, 8) == own_set, "free": free(l)}
        finally:
            l.close()
        code, o = sh(W + ["verify", "--url", PAGE, "--file", backup, "--log", str(out / "workbench.log")], 1200)
        vj = last_json(o); res["verify"] = vj.get("message") or vj.get("error") or o.strip()[-300:]
        if not (code == 0 and vj.get("pass") is True):
            code = code or 1
        (out / "cpu-ab.json").write_text(json.dumps(res, indent=1) + "\n")
    af = res["after"]
    ok = af["sources"] == own_src and af["workspace_same"] and af["settings_same"] and code == 0
    print("%s the owner's project back: sources %s, workspace %s, settings %s, Verify %s" % ("PASS" if ok else "FAIL", af["sources"], af["workspace_same"], af["settings_same"], "PASS" if code == 0 else "FAIL"))
    for k in ("A_owner", "B_blank"):
        g = [x["cpu_guard"] for x in res[k]["passes"]]
        print("%s: CPU guard per pass %s; underruns %s; running late worst %s ms; own latest worst %s ms" % (
            k, g, sum(x["underruns"] for x in res[k]["passes"]), max([x["running_late_ms"] for x in res[k]["passes"]] or [0]), max([x["own_latest_ms"] for x in res[k]["passes"]] or [0])))
    for t, r in res["C_tracks"].items():
        print("track %s on EXT: CPU guard per pass %s" % (t, [x["cpu_guard"] for x in r["passes"]]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

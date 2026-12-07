#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-guard-audio.py — is the CPU guard's work audible? The Meridian song recorded with track 1 on the 303

Purpose
    The owner's order of 2026-12-06: record the 303 chord part (docs/BUILD.md 76.3: Meridian's track 1 on a 303 makes
    the CPU guard take voices back about 80 times a pass) and say in plain words whether the cuts are audible; put
    track 1 back on the 303 after. The device's audio is recorded from the AUDIO4c, or, when its inputs are silent,
    from the SMK-37's own USB audio. While the song plays the guard's counter (command 18, "adapted") is read every
    50 ms, so every cut has a time; the recording around each cut is compared with the rest of the song, and each cut
    is placed against track 1's chords (a cut that lands on a new chord is covered by the chord's attack).
      1. a Full backup; the owner's sources and workspace read; the song into slot 6 (it must be empty)
      2. 10 s of the song recorded from both inputs: the one with signal is used
      3. play A: the owner's project as it is (track 1 on the 303), recorded, the guard read every 50 ms
      4. play B: track 1 on EXT (no engine: the chords go out on MIDI only), recorded the same way
      5. the owner's sources and workspace put back (track 1 on the 303), read again and compared; the song deleted;
         Verify against the Full backup
    Writes DIR/guard-A.wav, DIR/guard-B.wav, DIR/guard-audio.json (the cuts, the levels, the verdict figures) and short
    excerpts DIR/cut-NN-A.wav around the first cuts. Never writes kind 8.

    Run (browser closed):  ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-guard-audio.py --out DIR

Version: 0.1

Revision log
    v0.1  2026-12-06  First version (the owner's order of 2026-12-06).
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse, importlib.util, json, subprocess, sys, time, wave
from pathlib import Path
import numpy as np

HW = Path(__file__).resolve().parent
ROOT = HW.parent.parent.parent
sys.path.insert(0, str(HW))
import tabby_link as T
_spec = importlib.util.spec_from_file_location("cpu_ab", str(HW / "run-cpu-ab.py")); AB = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(AB)
CARDS = {"AUDIO4c": ("hw:CARD=AUDIO4c,DEV=0", 8, 48000, "S32_LE"), "SMK37": ("hw:CARD=Open,DEV=0", 2, 44100, "S24_3LE")}


def record(card, seconds, path):
    dev, ch, rate, fmt = CARDS[card]
    return subprocess.Popen(["arecord", "-q", "-D", dev, "-c", str(ch), "-r", str(rate), "-f", fmt, "-d", str(int(seconds)), str(path)])


def load(path):
    """(samples float [n, ch] in -1..1, rate)."""
    with wave.open(str(path)) as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width == 4:
        x = np.frombuffer(raw, "<i4").astype(np.float64) / 2 ** 31
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float64) / 2 ** 23
    else:
        x = np.frombuffer(raw, "<i2").astype(np.float64) / 2 ** 15
    return x.reshape(-1, ch), rate


def db(v):
    return 20 * np.log10(np.maximum(v, 1e-9))


def play_recorded(card, out, name, seconds):
    """Record the song from its start; the guard's counter read every 50 ms. Returns the cut times (s after play)."""
    rec = record(card, seconds + 4, out / ("guard-%s.wav" % name)); time.sleep(1.0)   # arecord has started
    l = AB.link(); cuts, caps = [], []
    try:
        h0 = l.health(); last = h0["adapted"]; t0 = time.monotonic(); l.play_song(5)
        while time.monotonic() - t0 < seconds:
            time.sleep(0.05)
            h = l.health(); t = time.monotonic() - t0
            if h["adapted"] != last:
                cuts.append((round(t, 3), h["adapted"] - last)); last = h["adapted"]
            caps.append(h["voice_capacity"])
        l.stop_song(); time.sleep(0.5)
        h1 = l.health()
    finally:
        l.close()
    rec.wait(timeout=30)
    return {"cuts": cuts, "adapted": h1["adapted"] - h0["adapted"], "underruns": h1["underruns"] - h0["underruns"],
            "render_peak_ms": round(h1["render_peak_ms"], 3), "voice_capacity": sorted(set(caps)), "record_lead_s": 1.0}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    W = ["node", str(HW / "workbench.mjs")]
    res = {"log": []}
    backup = str(ROOT.parent / "overnight/backups/before-guard-audio.json")
    code, o = AB.sh(W + ["backup", "--url", AB.PAGE, "--file", backup, "--log", str(out / "workbench.log")], 1200)
    if code != 0 or not AB.last_json(o).get("ok"):
        print("FAIL the Full backup: nothing changed"); return 1
    l = AB.link()
    try:
        own_src = AB.sources(l); own_ws = AB.RS.download(l, 3); own_set = AB.RS.download(l, 8)
        l.stop_song(); time.sleep(0.5)
        try:
            l.select_song(5); print("FAIL song slot 6 holds a song: nothing changed"); return 1
        except T.DeviceError:
            pass
    finally:
        l.close()
    if own_src[0] != 1:
        print("FAIL track 1 is not on the 303 (%s): nothing changed" % own_src); return 1
    mid = out / "meridian_fault.mid"; mid.write_bytes((ROOT / "tests/fixtures/meridian_fault.mid").read_bytes())
    exp = json.loads(subprocess.run(["node", str(HW / "expected-events.mjs"), str(mid), "--options", '{"record":"scenes"}'], cwd=str(ROOT), capture_output=True, text=True).stdout)
    code, o = AB.sh(W + ["song", "--url", AB.PAGE, "--mid", str(mid), "--slot", "5", "--options", '{"record":"scenes"}', "--log", str(out / "workbench.log")], 600)
    if code != 0:
        print("FAIL the song could not be written: nothing else changed"); return 1
    seconds = exp["lengthMs"] / 1000 + 2
    try:
        # 2. which input hears the device
        procs = {c: record(c, 12, out / ("level-%s.wav" % c)) for c in CARDS}
        time.sleep(1.0); l = AB.link()
        try:
            l.play_song(5); time.sleep(10); l.stop_song(); time.sleep(0.5)
        finally:
            l.close()
        levels = {}
        for c, pr in procs.items():
            pr.wait(timeout=30)
            x, rate = load(out / ("level-%s.wav" % c))
            levels[c] = [round(float(v), 1) for v in db(np.sqrt(np.mean(x ** 2, axis=0)))]
        res["levels_dbfs"] = levels
        card = "AUDIO4c" if max(levels["AUDIO4c"]) > -60 else "SMK37"
        res["card"] = card
        print("input levels (dBFS per channel): %s; recording from %s" % (levels, card), flush=True)
        # 3. and 4.
        res["A"] = play_recorded(card, out, "A", seconds)
        print("A (track 1 on the 303): %d cuts, %d guard actions, voice capacity %s" % (len(res["A"]["cuts"]), res["A"]["adapted"], res["A"]["voice_capacity"]), flush=True)
        want = list(own_src); want[0] = AB.EXT
        l = AB.link()
        try:
            AB.set_sources(l, want, res["log"])
        finally:
            l.close()
        res["B"] = play_recorded(card, out, "B", seconds)
        print("B (track 1 on EXT): %d guard actions" % res["B"]["adapted"], flush=True)
    finally:
        # 5. track 1 back on the 303, the owner's project back, checked
        try:
            AB.put(own_src, own_ws, res["log"])
        except Exception as e:
            res["restore_error"] = str(e); print("FAIL putting the owner's project back: %s" % e, flush=True)
        l = AB.link()
        try:
            l.stop_song(); time.sleep(0.5)
            try:
                l.select_song(6)
            except T.DeviceError:
                pass
            l.song_delete(5)
            res["after"] = {"sources": AB.sources(l), "workspace_same": AB.RS.download(l, 3) == own_ws, "settings_same": AB.RS.download(l, 8) == own_set}
        finally:
            l.close()
        code, o = AB.sh(W + ["verify", "--url", AB.PAGE, "--file", backup, "--log", str(out / "workbench.log")], 1200)
        vj = AB.last_json(o); res["verify"] = vj.get("message") or vj.get("error") or o[-200:]
        ok = res["after"]["sources"] == own_src and res["after"]["workspace_same"] and res["after"]["settings_same"] and code == 0 and vj.get("pass") is True
        (out / "guard-audio.json").write_text(json.dumps(res, indent=1) + "\n")
        print("%s the owner's project back (track 1 on the 303): sources %s, workspace %s, settings %s, %s" % ("PASS" if ok else "FAIL", res["after"]["sources"], res["after"]["workspace_same"], res["after"]["settings_same"], res["verify"]), flush=True)
    if "A" not in res:
        return 1
    # 6. the cuts against the recording
    x, rate = load(out / "guard-A.wav"); xb, _ = load(out / "guard-B.wav")
    chans = [i for i, v in enumerate(res["levels_dbfs"][res["card"]]) if v > -60] or [0]
    mono = x[:, chans].mean(axis=1); monob = xb[:, chans].mean(axis=1)
    lead = res["A"]["record_lead_s"]
    # the song's start in the recording: the first 10 ms frame 30 dB over the silence before it
    fr = int(rate * 0.01); env = db(np.sqrt(np.convolve(mono ** 2, np.ones(fr) / fr, "same")))
    floor = np.median(env[: int(rate * 0.8)]); start = int(np.argmax(env > floor + 30)); offset = start / rate - lead
    res["start_offset_s"] = round(offset, 3)
    onsets = sorted({round(n["ms"] / 1000, 3) for n in exp["notes"] if n["track"] == 0})
    def step_db(sig, t):
        i = int((lead + offset + t) * rate); w = int(0.03 * rate)
        if i - w < 0 or i + w >= len(sig): return None
        return float(db(np.sqrt(np.mean(sig[i:i + w] ** 2))) - db(np.sqrt(np.mean(sig[i - w:i] ** 2))))
    rows = []
    for t, n in res["A"]["cuts"]:
        near = min(onsets, key=lambda o: abs(o - t)) if onsets else None
        rows.append({"t": t, "actions": n, "to_track1_chord_s": round(t - near, 3) if near is not None else None, "level_step_db": step_db(mono, t)})
    rng = np.random.default_rng(1); ctrl = [step_db(mono, float(t)) for t in rng.uniform(2, seconds - 4, 400)]
    ctrl = [c for c in ctrl if c is not None]
    drops = [r["level_step_db"] for r in rows if r["level_step_db"] is not None]
    res["analysis"] = {"cuts": rows, "cuts_within_100ms_of_a_track1_chord": sum(1 for r in rows if r["to_track1_chord_s"] is not None and abs(r["to_track1_chord_s"]) <= 0.1),
                       "cut_level_step_db_median": round(float(np.median(drops)), 2) if drops else None,
                       "cut_drops_over_3db": sum(1 for d in drops if d < -3),
                       "random_level_step_db_median": round(float(np.median(ctrl)), 2), "random_drops_over_3db_share": round(sum(1 for d in ctrl if d < -3) / max(1, len(ctrl)), 3),
                       "level_A_dbfs": round(float(db(np.sqrt(np.mean(mono ** 2)))), 1), "level_B_dbfs": round(float(db(np.sqrt(np.mean(monob ** 2)))), 1)}
    for k, r in enumerate(rows[:6]):
        i = int((lead + offset + r["t"]) * rate); w = int(1.5 * rate)
        seg = x[max(0, i - w): i + w]
        with wave.open(str(out / ("cut-%02d-A.wav" % (k + 1))), "wb") as o:
            o.setnchannels(seg.shape[1]); o.setsampwidth(2); o.setframerate(rate); o.writeframes((np.clip(seg, -1, 1) * 32767).astype("<i2").tobytes())
    (out / "guard-audio.json").write_text(json.dumps(res, indent=1) + "\n")
    an = res["analysis"]
    print("cuts %d; within 100 ms of a track 1 chord: %d; level step at a cut: median %s dB, %d drops over 3 dB; random moments: median %s dB, %.1f%% drops over 3 dB"
          % (len(rows), an["cuts_within_100ms_of_a_track1_chord"], an["cut_level_step_db_median"], an["cut_drops_over_3db"], an["random_level_step_db_median"], 100 * an["random_drops_over_3db_share"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

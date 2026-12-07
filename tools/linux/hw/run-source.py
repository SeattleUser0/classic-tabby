#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
"""
tools/linux/hw/run-source.py — a track's sound source on the device: engines until the memory is full, EXT, EMPTY

Purpose
    The owner's order of 2026-12-06 (docs/CONTROL-MAP.md 23), point 4: "load engines until memory runs out, remove
    some, load the wanted one, and check every page shows the right state with no ERROR. Also a track set to EXT plays
    its clips out over DIN and USB with no engine loaded." Through remote command 29 {16, 6, track, source} (what > on
    the SOURCE page does) and {19, 10} (the heap's free bytes):
      1. the song's notes per channel on DIN and USB with the tracks as found (the reference)
      2. PLUCK (the largest engine) on one track after another until one does not fit: every load takes about the
         engine's measured size (app/screen.c engine_bytes) from the free memory; the one that does not fit leaves its
         track as it was
      3. two of those tracks to EXT: the free memory rises by about two engines at once
      4. the track that did not fit now takes PLUCK
      5. HOME and SOURCE pictures of the device are the simulator's, the simulator given the device's own settings and
         project (tools/linux/source-pages.mjs): EXT / EMPTY where there is no engine, no ERROR
      6. a track with notes in the song set to EXT: its notes still go out on DIN and USB (no engine); EMPTY: none
    The owner's project is not left changed: the workspace (kind 3) is read before anything and written back at the end,
    with every track's source as it was (the settings block is never written: docs/BUILD.md 75, finding 4.4).

    ~/fm1-hw/hwvenv/bin/python3 tools/linux/hw/run-source.py --out DIR [--song 7]

Version: 0.4

Revision log
    v0.4  2026-12-07  Step 5: other tracks to EXT, the largest engine first, until the screen copy (about 29 KB) fits; a
                      copy without memory fails the check and 4b still runs (tabby-v1.7.4 candidate 3: code 72). The copy is
                      frozen before it is read (it never was: code 71), and switched off before the tracks are put back.
    v0.3  2026-12-07  Steps 3 to 5 no longer need two PLUCK tracks (they were skipped without a word on the owner's
                      project: tabby-v1.7.3 candidates 2 and 3, tabby-v1.7.4 candidate 2); step 4b sets up its own case;
                      a step that cannot run fails.
    v0.2  2026-12-07  tabby-v1.7.4 (CONTROL-MAP 23.4): step 4b, an EXT track's last engine returns first (refused PSG, the
                      track stays EXT, then it loads); every track to EXT before the owner's engines go back (largest
                      first). v0.1 passed on the device in tabby-v1.7.3 candidates 2 and 3.
    v0.1  2026-12-06  First version (the owner's order of 2026-12-06; not yet run on a device).
"""
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import argparse
import importlib.util
import json
import struct
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tabby_link as T

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
PSG, PLUCK, EXT, EMPTY = 3, 4, 6, 7
ENGINE_BYTES = [5055, 2271, 7775, 607, 33471]          # app/screen.c engine_bytes (measured in the simulator)
NAMES = {0: "DX7", 1: "303", 2: "808", 3: "PSG", 4: "PLUCK", 6: "EXT", 7: "EMPTY"}
RESULTS = []


def check(ok, what, detail=""):
    RESULTS.append(bool(ok))
    print("%s %s%s" % ("PASS" if ok else "FAIL", what, (" (" + str(detail) + ")") if detail != "" else ""), flush=True)
    return bool(ok)


def download(l, kind, target=0):
    """A read-only transfer (commands 1, 2, 6)."""
    head = l.query(1, bytes([kind, target]))
    size, data = head[0] | head[1] << 8, bytearray()
    try:
        for at in range(0, size, 64):
            n = min(64, size - at)
            part = l.query(2, bytes([at & 255, at >> 8, n]))
            if len(part) != n:
                raise RuntimeError("kind %d: short part at %d" % (kind, at))
            data += part
    finally:
        try: l.query(6)
        except Exception: pass
    return bytes(data)


def upload(l, kind, data, target=0):
    """A write transfer (commands 3, 4, 5) as the workbench sends it; the device checks the CRC before it applies."""
    try:
        l.query(3, bytes([kind, target, len(data) & 255, len(data) >> 8]))
        for at in range(0, len(data), 64):
            l.query(4, bytes([at & 255, at >> 8]) + data[at:at + 64])
        l.query(5, struct.pack("<I", T.crc32(data)), timeout=6, attempts=1)
    finally:
        try: l.query(6)
        except Exception: pass


def frame_bytes(r):
    """Shot.read() gives (pixels, unpainted) or the pixels: 240 x 240 RGB565 values, written low byte first."""
    px = r[0] if isinstance(r, tuple) else r
    return b"".join(struct.pack("<H", v & 0xFFFF) for v in px)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--song", type=int, default=7)
    p.add_argument("--din", default="H4MIDI-WC Port 1")
    p.add_argument("--seconds", type=float, default=4.0)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    din = T.Monitor(a.din); din.start()
    l = T.Link(); time.sleep(0.3)
    log = {"steps": []}
    usb = []

    def idle(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            usb.extend(l.messages(20) or [])

    def shot(what):
        d = l.query(29, bytes([19, what]), attempts=2)
        return d[1:]

    def sources():
        return list(shot(9)[16:24])

    def remembered():
        d = shot(9); return list(d[24:32]) if len(d) >= 32 else None

    def free():
        d = shot(10)
        return d[0] | d[1] << 8 | d[2] << 16 | d[3] << 24

    def set_source(t, s):
        try:
            l.query(29, bytes([16, 6, t, s]), attempts=1); return 0
        except T.DeviceError as e:
            return e.code

    def play_counts(channels):
        """Note-ons per channel on DIN and USB while the song plays a.seconds."""
        t0 = T.now_ns(); del usb[:]
        l.play_song(a.song - 1); idle(a.seconds); l.stop_song(); idle(0.6)
        d = [m for t, m in list(din.messages) if t >= t0 and len(m) == 3 and (m[0] & 0xF0) == 0x90 and m[2]]
        u = [m for t, m in usb if len(m) == 3 and (m[0] & 0xF0) == 0x90 and m[2]]
        return ({c: sum(1 for m in d if m[0] & 15 == c) for c in channels}, {c: sum(1 for m in u if m[0] & 15 == c) for c in channels})

    before, workspace = None, None
    try:
        for _ in range(4):
            try:
                l.remote_status(); break
            except Exception:
                time.sleep(0.3)
        l.release_all(); l.stop_song(); idle(0.5)
        l.select_song(a.song - 1); idle(0.3)
        h0 = l.health()
        workspace = download(l, 3 if l.capabilities().get("tuning") else 0)
        settings = download(l, 8)
        open(os.path.join(a.out, "source-workspace-before.bin"), "wb").write(workspace)
        before = sources(); free0 = free()
        out_ch = [(settings[8 + t // 2] >> (4 * (t & 1))) & 15 for t in range(8)]
        log["before"] = {"sources": before, "free": free0, "out_channels": out_ch}
        print("the tracks as found: %s; free %d bytes" % (" ".join(NAMES.get(s, str(s)) for s in before), free0), flush=True)

        # 1. the reference: notes per channel with the tracks as found
        ref_din, ref_usb = play_counts(range(16))
        playing = [t for t in range(8) if before[t] < 5 and ref_din.get(out_ch[t], 0) > 0]
        log["reference"] = {"din": ref_din, "usb": ref_usb, "tracks_with_notes": playing}
        check(playing, "the song plays notes on a track with an engine (the reference for EXT)", {c: n for c, n in ref_din.items() if n})

        # 2. PLUCK on one track after another until one does not fit
        loaded, failed_t, steps = [], None, []
        for t in range(8):
            if before[t] == PLUCK:
                continue
            f_before = free(); r = set_source(t, PLUCK); f_after = free(); s_now = sources()[t]
            steps.append({"track": t + 1, "code": r, "free_before": f_before, "free_after": f_after, "source": s_now})
            if r:
                failed_t = t
                check(s_now == before[t], "T%d: PLUCK does not fit (code %d): the track keeps %s" % (t + 1, r, NAMES.get(before[t])), "free %d" % f_after)
                check(f_after < ENGINE_BYTES[PLUCK] + 4096, "the free memory then is less than PLUCK needs (with 4 KB for the allocator)", f_after)
                break
            loaded.append(t)
            old = ENGINE_BYTES[before[t]] if before[t] < 5 else 0
            took = f_before - f_after
            check(abs(took - (ENGINE_BYTES[PLUCK] - old)) <= 0.25 * ENGINE_BYTES[PLUCK] + 2048,
                  "T%d %s -> PLUCK took %d bytes (measured size %d less the old engine's %d)" % (t + 1, NAMES.get(before[t]), took, ENGINE_BYTES[PLUCK], old))
        log["fill"] = steps
        check(failed_t is not None, "the engine memory ran out before every track had PLUCK", [s["track"] for s in steps])

        # 3. (v0.3) other tracks to EXT, the largest engine first, until the engine that did not fit loads: each one's
        #    memory comes back at once. (v0.1/v0.2 needed two PLUCK tracks and skipped steps 3 to 5 without a word when
        #    the owner's project left room for one: tabby-v1.7.3 candidates 2 and 3, tabby-v1.7.4 candidate 2.)
        if failed_t is None:
            check(False, "steps 3 to 5 need an engine that did not fit")
        else:
            freed = []
            for t in sorted([t for t in range(8) if t != failed_t and sources()[t] < 5], key=lambda t: -ENGINE_BYTES[sources()[t]]):
                was = sources()[t]; f1 = free()
                check(set_source(t, EXT) == 0 and sources()[t] == EXT, "T%d %s to EXT" % (t + 1, NAMES.get(was)))
                f2 = free(); freed.append(t)
                check(f2 - f1 >= 0.75 * ENGINE_BYTES[was] - 1024, "T%d to EXT: %d bytes come back at once (its engine: %d)" % (t + 1, f2 - f1, ENGINE_BYTES[was]))
                if set_source(failed_t, PLUCK) == 0:
                    break
            # 4. the wanted one now fits
            check(sources()[failed_t] == PLUCK, "T%d now takes PLUCK (after %d track(s) to EXT)" % (failed_t + 1, len(freed)), " ".join(NAMES.get(x) for x in sources()))
            # 5. the pictures: the device's HOME and SOURCE are the simulator's with the device's own state
            open(os.path.join(a.out, "source-settings.bin"), "wb").write(download(l, 8))
            open(os.path.join(a.out, "source-workspace.bin"), "wb").write(download(l, 3 if l.capabilities().get("tuning") else 0))
            spec = importlib.util.spec_from_file_location("run_screen", os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-screen.py"))
            rs = importlib.util.module_from_spec(spec); spec.loader.exec_module(rs)
            sh = rs.Shot(l)
            # v0.4: the screen copy takes about 29 KB (15 bands); after step 4 the memory is nearly full (tabby-v1.7.4
            # candidate 3: code 72 at about 24 KB free). Other tracks to EXT, the largest engine first, until it fits;
            # the simulator is given the device's sources and free memory as they are then.
            got = False
            for t in [None] + sorted([t for t in range(8) if t != failed_t and sources()[t] < 5], key=lambda t: -ENGINE_BYTES[sources()[t]]):
                if t is not None:
                    check(set_source(t, EXT) == 0, "T%d to EXT for the screen copy's memory" % (t + 1))
                try:
                    sh.status(1); got = True; break
                except T.DeviceError:
                    pass
            else:
                check(False, "the screen copy found no memory with every other track on EXT")
            if got:
                idle(0.3)
                track = l.clips_state()["track"]
                def snap():
                    # v0.4: the copy is read only when frozen (state 3), as run-screen.py does it; then on again
                    sh.status(2); end = time.monotonic() + 4
                    while sh.status()["state"] != 3:
                        if time.monotonic() > end:
                            sh.status(6); break
                        idle(0.01)
                    px = sh.read(); sh.status(1); idle(0.5)
                    return frame_bytes(px)
                l.show_page("overview"); idle(1.0); open(os.path.join(a.out, "source-home.rgb565"), "wb").write(snap())
                l.hold(["SHIFT", "SRC"]); idle(1.0); open(os.path.join(a.out, "source-source.rgb565"), "wb").write(snap())
                shown_free = free()     # what the SOURCE page shows: read while the screen copy holds its memory, as when the page opened
                try: sh.ask(5)
                except Exception: pass
                l.show_page("overview"); idle(0.3)
                json.dump({"sources": sources(), "free": shown_free, "track": track}, open(os.path.join(a.out, "source-state.json"), "w"))
                r = subprocess.run(["/usr/bin/node", os.path.join(ROOT, "tools/linux/hw/source-pages.mjs"), a.out], capture_output=True, text=True)
                print(r.stdout.strip(), flush=True)
                check(r.returncode == 0, "HOME and SOURCE on the device are the simulator's (EXT where there is no engine, no ERROR)", r.stdout.strip().splitlines()[-1:] or r.stderr[-200:])

        # 4b. tabby-v1.7.4 (CONTROL-MAP 23.4): an EXT track brings its last engine back first; a refusal leaves it EXT.
        #     Its own setting: the tracks as found, then a PLUCK track to EXT (it keeps PLUCK), PLUCK on two other tracks
        #     until less than PLUCK + PSG is free, PSG on the EXT track (refused, still EXT), one PLUCK freed, PSG loads.
        for t in range(8):
            if sources()[t] != EXT: set_source(t, EXT)
        for t in sorted(range(8), key=lambda t: -(ENGINE_BYTES[before[t]] if before[t] < 5 else 0)):
            if before[t] != EXT: set_source(t, before[t])
        need = ENGINE_BYTES[PLUCK] + ENGINE_BYTES[PSG]
        back_t = next((t for t in range(8) if sources()[t] == PLUCK), None)
        if back_t is None:
            back_t = next((t for t in range(8) if sources()[t] < 5), None)
            if back_t is not None: set_source(back_t, PLUCK)
        if back_t is None or sources()[back_t] != PLUCK:
            check(False, "step 4b needs a track with PLUCK", " ".join(NAMES.get(x) for x in sources()))
        else:
            check(set_source(back_t, EXT) == 0 and remembered() is not None and remembered()[back_t] == PLUCK,
                  "T%d PLUCK to EXT: its project row keeps PLUCK ({19, 9} bytes 24 to 31)" % (back_t + 1), remembered())
            filled = []
            for t in [t for t in range(8) if t != back_t and sources()[t] < 5]:
                if free() < need - 2048: break
                if set_source(t, PLUCK) == 0: filled.append(t)
            f = free()
            if f >= need - 2048:
                check(False, "step 4b: the memory could not be filled below PLUCK + PSG (%d free, %d needed)" % (f, need))
            else:
                r = set_source(back_t, PSG)
                check(r != 0 and sources()[back_t] == EXT, "T%d: PSG with %d bytes free is refused (PLUCK returns first: %d needed) and the track stays EXT" % (back_t + 1, f, need), "code %d, %s" % (r, NAMES.get(sources()[back_t])))
                while filled and free() < need + 2048:
                    set_source(filled.pop(), EXT)
                f = free(); r = set_source(back_t, PSG)
                check(r == 0 and sources()[back_t] == PSG, "T%d: PSG with %d bytes free (%d needed) loads once PLUCK is freed elsewhere" % (back_t + 1, f, need), "code %d" % r)

        # 6. EXT plays its clip out on DIN and USB with no engine; EMPTY sends nothing
        if playing:
            t = playing[0]; ch = out_ch[t]
            for want, name in ((EXT, "EXT"), (EMPTY, "EMPTY")):
                if set_source(t, want) or sources()[t] != want:
                    check(False, "T%d to %s" % (t + 1, name)); continue
                d, u = play_counts([ch])
                if want == EXT:
                    check(d[ch] >= 0.8 * ref_din[ch] and d[ch] > 0, "T%d EXT: its notes go out on DIN, no engine (%d, with the engine %d)" % (t + 1, d[ch], ref_din[ch]))
                    check(u[ch] >= 0.8 * ref_usb.get(ch, 0) and u[ch] > 0, "T%d EXT: its notes go out on USB (%d, with the engine %d)" % (t + 1, u[ch], ref_usb.get(ch, 0)))
                else:
                    check(d[ch] == 0 and u[ch] == 0, "T%d EMPTY: none of its notes go out (DIN %d, USB %d)" % (t + 1, d[ch], u[ch]))
        h = l.health()
        check(h["underruns"] == h0["underruns"] and h["dma_overruns"] == h0["dma_overruns"], "no audio underrun, no DMA overrun during the test")
    finally:
        try:
            l.release_all(); l.stop_song(); idle(0.4)
            try: l.query(29, bytes([19, 5]), attempts=2)     # v0.4: the screen copy off first: its 29 KB kept the engines out
            except Exception: pass
            if before is not None:
                # as it was (v0.2, CONTROL-MAP 23.4): every track to EXT, then the engines largest first, then the project
                for t in range(8):
                    if sources()[t] != EXT: set_source(t, EXT)
                for t in sorted(range(8), key=lambda t: -(ENGINE_BYTES[before[t]] if before[t] < 5 else 0)):
                    if before[t] != EXT: set_source(t, before[t])
                if workspace:
                    upload(l, 3 if len(workspace) > 4064 else 0, workspace)
                    idle(1.0)
                after = sources()
                check(after == before, "every track's source is as it was found, the owner's project written back", " ".join(NAMES.get(s, str(s)) for s in after))
            l.show_page("overview")
        except Exception as e:
            check(False, "putting the tracks back as they were", e)
        l.close(); din.finish()
    json.dump(log, open(os.path.join(a.out, "source.json"), "w"), indent=1)
    bad = RESULTS.count(False)
    print("%s sound source: %d of %d checks passed" % ("PASS" if RESULTS and not bad else "FAIL", len(RESULTS) - bad, len(RESULTS)))
    return 0 if RESULTS and not bad else 1


if __name__ == "__main__":
    sys.exit(main())

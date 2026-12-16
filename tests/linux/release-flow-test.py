#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
#
# tests/linux/release-flow-test.py — what tools/linux/release-flow.sh pushes (its --push-plan)
#
# Version: 0.1 (2026-12-15)
#
# Revision log
#   v0.1  2026-12-15  First version: a preview never names classic-tabby/linux-build (the owner's order of 2026-12-15:
#                     tabby-v2.0-preview-rc1 and rc2 had moved the repo's default branch to the preview's source).
import os as _oc_os, sys as _oc_sys; _oc_sys.path.insert(0, _oc_os.path.join(_oc_os.path.dirname(_oc_os.path.abspath(__file__)), "../../scripts")); import oc_guard; oc_guard.check()   # OC-GUARD: the Orange Cat soak rule, before anything else (scripts/oc_guard.py)
import pathlib
import subprocess
import sys

FLOW = pathlib.Path(__file__).resolve().parents[2] / "tools" / "linux" / "release-flow.sh"


def plan(tag, rc, branch, ff):
    r = subprocess.run(["bash", str(FLOW), "--push-plan", tag, str(rc), branch, str(ff)],
                       capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout.split()


CASES = [
    # (tag, branch, fast-forward, exit code, refs)
    ("tabby-v2.0-preview", "redesign/v2.0-preview", 1, 0, ["redesign/v2.0-preview", "tabby-v2.0-preview-rc3"]),
    ("tabby-v2.0-preview", "classic-tabby/record", 1, 0, ["classic-tabby/record", "tabby-v2.0-preview-rc3"]),
    ("tabby-v2.0-preview", "redesign/v2.0-preview", 0, 0, ["redesign/v2.0-preview", "tabby-v2.0-preview-rc3"]),
    ("tabby-v2.0-preview", "classic-tabby/linux-build", 1, 1, []),
    ("tabby-v1.7.6", "classic-tabby/sound-source", 1, 0,
     ["classic-tabby/sound-source", "classic-tabby/sound-source:classic-tabby/linux-build", "tabby-v1.7.6-rc3"]),
    ("tabby-v1.7.6", "classic-tabby/sound-source", 0, 0, ["classic-tabby/sound-source", "tabby-v1.7.6-rc3"]),
]

bad = 0
for tag, branch, ff, code, refs in CASES:
    got_code, got = plan(tag, 3, branch, ff)
    if got_code != code or got != refs:
        bad += 1
        print("FAIL %s on %s (ff %d): exit %d %s, expected exit %d %s" % (tag, branch, ff, got_code, got, code, refs))
    if "-preview" in tag and any("linux-build" in r for r in got):
        bad += 1
        print("FAIL %s names classic-tabby/linux-build" % tag)
print("release-flow-test: %d cases, %d failed" % (len(CASES), bad))
sys.exit(1 if bad else 0)

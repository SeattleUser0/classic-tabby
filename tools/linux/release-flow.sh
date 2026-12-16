#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
#
# tools/linux/release-flow.sh — the whole release flow of SPEC 17.13, unattended
#
# Purpose
#   release-flow.sh TAG RC OUT [BACKUP_URL]
#     1. the tree must be clean and docs/releases/TAG.md must exist
#     2. make suite DISPLAY_VERSION=TAG                      (the suite gate, hard limit 5)
#     3. tag TAG-rcRC on HEAD, push the branch and the tag; fetch gh-pages
#     4. make rc                                             (only builds/TAG-rcRC/ is published)
#     5. tools/linux/hw/rc-validate.py                       (backup, ONE install from the candidate's page, every
#                                                             device test, full backup, restore, verify; marks the
#                                                             device gate when all of it passed)
#     6. only then: tag TAG on the same commit, push it, make promote (main page, builds/TAG/, GitHub release),
#        fast-forward the main worktree
#   A failure in 2 to 5 stops here: the candidate's page stays, nothing reaches the main page. Give the failed
#   candidate a note line in tools/linux/builds-notes.json with the next commit.
#
#   Only the release session runs this (SPEC 17.12): it sets TABBY_RELEASE_SESSION=1, without which
#   tools/linux/publish-pages.py commits nothing.
#
#   release-flow.sh --panel OUT
#     the browser panel only: clean tree, make suite on HEAD, then docs/manual/panel/ to gh-pages panel/ (fetched first)
#
#   A tag with "-preview" in it is a preview: it pushes its own branch and candidate tag only (never
#   classic-tabby/linux-build), is refused on classic-tabby/linux-build, and is never promoted.
#
# Version: 0.9 (2026-12-15: a preview never pushes to classic-tabby/linux-build)
#
# Revision log
#   v0.9  2026-12-15  previews: never linux-build, never promoted; --push-plan for tests/linux/release-flow-test.py.
#   v0.8.1 2026-12-10 the --panel mode (v0.7, v0.7.1 on classic-tabby/record) and v0.8 (sound-source) together.
#   v0.8  2026-12-08  the suite gate is asked before the tag (tabby-v1.7.4: a tag pushed, then make promote refused).
#   v0.7  2026-12-06  build/gh-pages (made by make rc / make promote) is removed after each, when clean: a worktree
#                     left holding gh-pages stopped make rc of the next release in another worktree (BUILD 76.2).
#   v0.7.1 2026-12-07 (record) --panel removes build/gh-pages after the push.
#   v0.7  2026-12-04  (record) --panel: the browser panel only.
#   v0.6  2026-12-04  A fix release on an older base leaves classic-tabby/linux-build as it is.
#   v0.5  2026-11-25  TABBY_PROMOTE_ONLY=1 first compares the tables with the last release (compare-runs.py), refuses on a worse row.
#   v0.4  2026-11-25  TABBY_PROMOTE_ONLY=1: promote a candidate that passed with TABBY_NO_PROMOTE=1, after its tables were read.
#   v0.3  2026-11-24  The Orange Cat soak rule: asked before every stage; an interrupted run ends with exit code 75, nothing promoted.
#   v0.2  2026-11-19  TABBY_NO_PROMOTE=1 (tabby-v1.2: candidate 1 makes the device's screen pictures, candidate 2 carries them).
#   v0.1  2026-11-17  First version (the user's release-flow rule).
"$(dirname "$(readlink -f "$0")")/../../scripts/oc_guard.sh" "$0"; oc=$?; [ $oc -eq 0 ] || exit $(( oc == 64 ? 0 : oc ))   # OC-GUARD: the Orange Cat soak rule, before anything else
# v0.9 (the owner's order of 2026-12-15): a preview build (a tag with "-preview" in it) never pushes to
# classic-tabby/linux-build, is never run from that branch and is never promoted. tabby-v2.0-preview-rc1 and rc2 moved
# linux-build (the repo's default branch) to the preview's source; it was moved back to tabby-v1.7.5 by hand.
# push_plan TAG RC BRANCH FF: the refs the candidate's push names (FF=1: BRANCH is a fast-forward of linux-build).
push_plan() {
  case "$1" in
    *-preview*)
      [ "$3" != "classic-tabby/linux-build" ] || { echo "release-flow: a preview is never built from classic-tabby/linux-build: check out its own branch (redesign/...)" >&2; return 1; }
      echo "$3 $1-rc$2" ;;
    *) if [ "$4" = 1 ]; then echo "$3 $3:classic-tabby/linux-build $1-rc$2"; else echo "$3 $1-rc$2"; fi ;;
  esac
}
# --push-plan TAG RC BRANCH FF: print what push_plan names, nothing else (tests/linux/release-flow-test.py)
if [ "$1" = "--push-plan" ]; then push_plan "$2" "$3" "$4" "$5"; exit $?; fi
# v0.7: --panel OUT publishes the browser panel (docs/manual/panel/) at panel/ after a suite on HEAD; no tag, no device.
if [ "$1" = "--panel" ]; then
  O=$2; [ -n "$O" ] || { echo "usage: release-flow.sh --panel OUT"; exit 2; }
  cd "$(dirname "$0")/../.." || exit 1
  [ -f ~/gitenv.sh ] && . ~/gitenv.sh
  export TABBY_RELEASE_SESSION=1
  mkdir -p "$O"
  [ -z "$(git status --porcelain)" ] || { echo "release-flow: the tree is not clean"; exit 1; }
  scripts/oc_guard.sh "release-flow.sh: the suite (panel)" || exit 75
  if ! python3 -I tools/linux/suite-gate.py check > /dev/null; then
    make suite > "$O/suite-panel.log" 2>&1 || { echo "SUITE FAILED"; grep -i "fail" "$O/suite-panel.log" | grep -v "0 failed" | head -20; tail -5 "$O/suite-panel.log"; exit 1; }
  fi
  python3 -I tools/linux/suite-gate.py check || exit 1
  scripts/oc_guard.sh "release-flow.sh: the panel page" || exit 75
  git fetch -q origin gh-pages || exit 1
  python3 -I tools/linux/publish-pages.py --panel --push || { echo "panel publish FAILED"; exit 1; }
  # v0.7.1: the gh-pages worktree goes once pushed (left behind, it stopped make rc of tabby-v1.7.4 candidate 1 elsewhere)
  if [ -d build/gh-pages ] && [ -z "$(git -C build/gh-pages status --porcelain)" ] && [ "$(git -C build/gh-pages rev-parse HEAD)" = "$(git rev-parse origin/gh-pages)" ]; then git worktree remove build/gh-pages && git worktree prune; fi
  echo "PUBLISHED panel/ from $(git rev-parse --short HEAD)"; exit 0
fi
T=$1; RC=$2; O=$3; BK=$4
[ -n "$T" ] && [ -n "$RC" ] && [ -n "$O" ] || { echo "usage: release-flow.sh TAG RC OUT [BACKUP_URL]"; exit 2; }
cd "$(dirname "$0")/../.." || exit 1
[ -f ~/gitenv.sh ] && . ~/gitenv.sh
export TABBY_RELEASE_SESSION=1
BRANCH=$(git rev-parse --abbrev-ref HEAD)
# v0.9: a preview stops after the device run (never the main page) and is refused at once on classic-tabby/linux-build
case "$T" in *-preview*)
  push_plan "$T" "$RC" "$BRANCH" 0 > /dev/null || exit 1
  [ -z "$TABBY_PROMOTE_ONLY" ] || { echo "release-flow: a preview is never promoted"; exit 1; }
  export TABBY_NO_PROMOTE=1 ;;
esac
PY=${TABBY_HW_PYTHON:-$HOME/fm1-hw/hwvenv/bin/python3}
mkdir -p "$O"
# OC-GUARD v0.3: asked again before every stage of the flow (each stage's own tools ask too). When the Orange Cat soak
# has begun the flow stops there: INTERRUPTED, exit code 75, nothing promoted, neither pass nor fail.
# v0.7: the gh-pages worktree goes once its publish is done (only when it holds nothing unpushed or unsaved)
drop_pages() { [ -d build/gh-pages ] || return 0; [ -z "$(git -C build/gh-pages status --porcelain)" ] && [ "$(git -C build/gh-pages rev-parse HEAD)" = "$(git rev-parse origin/gh-pages 2>/dev/null)" ] && git worktree remove build/gh-pages && git worktree prune; return 0; }
oc_stage() { scripts/oc_guard.sh "release-flow.sh: $1"; local oc=$?; [ $oc -eq 0 ] && return 0; echo "release-flow: INTERRUPTED before \"$1\" by the Orange Cat soak: $T-rc$RC is neither passed nor failed; run it again after the soak"; exit 75; }
[ -z "$(git status --porcelain)" ] || { echo "release-flow: the tree is not clean"; exit 1; }
[ -f "docs/releases/$T.md" ] || { echo "release-flow: write docs/releases/$T.md first"; exit 1; }
if git rev-parse -q --verify "refs/tags/$T" > /dev/null; then echo "release-flow: tag $T exists already (tags are never moved)"; exit 1; fi
# v0.4: TABBY_PROMOTE_ONLY=1: the candidate RC has passed on the device (run with TABBY_NO_PROMOTE=1) and its tables have
# been READ against the release before; this only promotes it. tabby-v1.5 was promoted by the flow itself while its
# own bar-line table showed a regression that the check's limit did not look at (docs/BUILD.md 71). The device gate
# must hold for this very commit and candidate.
if [ -n "$TABBY_PROMOTE_ONLY" ]; then
  python3 -I tools/linux/device-gate.py check --tag "$T" | tee /dev/stderr | grep -q "$T-rc$RC passed on the device" || { echo "release-flow: no device gate for $T-rc$RC on this commit: nothing promoted"; exit 1; }
  # v0.5 (the user's rule of 2026-11-25): the candidate's tables against the last release's, row by row; a worse row holds it back
  [ -n "$TABBY_COMPARE_WITH" ] || { echo "release-flow: TABBY_COMPARE_WITH=<path prefix of the last release's run> is needed (TABBY_COMPARE_BARLINE for the bar line, when that is another run): nothing promoted"; exit 1; }
  oc_stage "the comparison with the last release"
  python3 -I tools/linux/compare-runs.py --new "$O/$T-rc$RC" --old "$TABBY_COMPARE_WITH" ${TABBY_COMPARE_BARLINE:+--barline-old "$TABBY_COMPARE_BARLINE"} ${TABBY_COMPARE_BEFORE:+--before-last "$TABBY_COMPARE_BEFORE"} || { echo "release-flow: HELD BACK: $T-rc$RC has a row worse than the last release ($O/$T-rc$RC-compare.txt): nothing promoted"; exit 1; }
else
if git rev-parse -q --verify "refs/tags/$T-rc$RC" > /dev/null; then echo "release-flow: tag $T-rc$RC exists already: use the next candidate number"; exit 1; fi
oc_stage "the suite"
if ! python3 -I tools/linux/suite-gate.py check --display "$T" > /dev/null; then
  make suite DISPLAY_VERSION="$T" > "$O/suite-$T-rc$RC.log" 2>&1 || { echo "SUITE FAILED"; grep -i "fail" "$O/suite-$T-rc$RC.log" | grep -v "0 failed" | head -20; tail -5 "$O/suite-$T-rc$RC.log"; exit 1; }
fi
python3 -I tools/linux/suite-gate.py check --display "$T" || exit 1
oc_stage "the candidate's tag and page"
git fetch -q origin gh-pages || exit 1
git tag -a "$T-rc$RC" -m "$T release candidate $RC" || exit 1
# v0.6: a fix release built on an older release (tabby-v1.7.2 on tabby-v1.7 while linux-build carries tabby-v1.8) pushes
# its own branch and tag only; linux-build moves only when this is a fast-forward of it.
git fetch -q origin classic-tabby/linux-build || exit 1
if git merge-base --is-ancestor FETCH_HEAD HEAD; then FF=1; else FF=0; fi
REFS=$(push_plan "$T" "$RC" "$BRANCH" "$FF") || { git tag -d "$T-rc$RC" > /dev/null; exit 1; }
case "$REFS" in *classic-tabby/linux-build*) ;; *) echo "release-flow: classic-tabby/linux-build is left as it is";; esac
git push -q origin $REFS || exit 1
make rc TAG="$T" RC="$RC" DISPLAY_VERSION="$T" > "$O/rc-$T-rc$RC.log" 2>&1 || { echo "make rc FAILED"; tail -8 "$O/rc-$T-rc$RC.log"; exit 1; }
tail -1 "$O/rc-$T-rc$RC.log"
drop_pages
oc_stage "the device run"
"$PY" tools/linux/hw/rc-validate.py --tag "$T" --rc "$RC" --out "$O" ${BK:+--backup-url "$BK"} ${TABBY_RC_ARGS:-}; rcv=$?
[ $rcv -ne 75 ] || { echo "release-flow: INTERRUPTED by the Orange Cat soak during the device run: $T-rc$RC is neither passed nor failed; nothing promoted; run the candidate again after the soak"; exit 75; }
[ $rcv -eq 0 ] || { echo "release-flow: $T-rc$RC did NOT pass on the device; nothing promoted"; exit 1; }
python3 -I tools/linux/device-gate.py check --tag "$T" || exit 1
# v0.2: TABBY_NO_PROMOTE=1 stops here: a candidate whose device run makes something the release itself needs (the
# device's own screen pictures for the manual) is followed by the next candidate, which is the one promoted.
[ -z "$TABBY_NO_PROMOTE" ] || { echo "release-flow: $T-rc$RC passed on the device; NOT promoted (TABBY_NO_PROMOTE)"; exit 0; }
fi
oc_stage "the promotion"
# v0.8: make promote's own gates, asked BEFORE the tag: tabby-v1.7.4 was tagged and pushed, then make promote refused
# (the suite had passed on the candidate's commit, not on the notes commit after it) and the tag stood without a release
python3 -I tools/linux/suite-gate.py check --display "$T" > /dev/null || { echo "release-flow: no suite pass for $T on this commit (make suite DISPLAY_VERSION=$T): nothing tagged, nothing promoted"; exit 1; }
git fetch -q origin gh-pages || exit 1
git tag -a "$T" -m "$T" || exit 1
git push -q origin "$T" || exit 1
oc_stage "make promote"
make promote TAG="$T" DISPLAY_VERSION="$T" > "$O/promote-$T.log" 2>&1 || { echo "make promote FAILED"; tail -8 "$O/promote-$T.log"; exit 1; }
tail -2 "$O/promote-$T.log"
drop_pages
[ -d ../firmware ] && git -C ../firmware merge -q --ff-only "$BRANCH"
echo "RELEASED $T (candidate $RC)"

Scenes over MIDI: each scene can send its number as a program change, and a program change can recall a scene. On the STEP page all notes of a step can be changed together. Reinstall to get it (Full backup first; storage does not move).

# Classic Tabby tabby-v1.7: the scene program change; all notes of a step together

- Firmware package build ID: `3856d211350f02ce` (first 16 hex digits). App image 496388 bytes (measured), margin 23069 bytes
  below the 519457-byte limit. From tabby-v1.6 (`b2bbcf9fab71cc8c`): +800 bytes. At least 15360 bytes stay free for
  fixes. Free RAM 137100 bytes.
- Installing over tabby-v04.2 to tabby-v1.6 keeps storage as it is. Take a Full backup first anyway.
- **Going back to older firmware:** songs saved on tabby-v04.10 or later cannot be read by older firmware. Go back to
  an older build only with a Full backup made before tabby-v04.10: install the older build, then restore that backup.
  A clip is refused (its track is silent) by firmware that does not know one of its settings: TRANSPOSE before
  tabby-v04.15, SHUFFLE and PLAY QUANTIZE before tabby-v04.17, STEP SIZE before tabby-v04.19, DIRECTION before
  tabby-v04.20. A song with EVENT LEAD set plays on older firmware, without the lead. A song with SCENE CH set plays
  on older firmware; the setting is ignored there.
- Released through the candidate flow, every stage behind the Orange Cat soak guard: a candidate tested in full with
  promotion off, its tables compared with tabby-v1.6's run, then promoted. Candidate 1 was a short run, the first
  of the two new device tests (it found that a song's first scene sent no program change; fixed). Candidate 2, short,
  proved the corrected tests and the echo test and made the device's picture of the changed SETTING page; a power
  failure of the test computer cut it off after 25 steps (neither passed nor failed). Candidate 3, a full run, did
  not pass (the test computer's audio interface was silent after the power failure; two device figures of the long
  plays to be measured again): docs/BUILD.md 74.3. Candidate 4 measured those two
  again (normal); candidate 5 was disturbed by hands at the panel; candidate 6 passed everything but one screen
  picture, which led to the title-row fix (docs/BUILD.md 74.4 to 74.6).

## What changed

- **The scene program change (CLIP SETTING, page 4/4, the new last line SCENE CH: OFF, 01 to 16; a setting of the
  song).** With a channel set, a scene that is entered sends a program change with its number on that channel (scene
  1 = program 0) on the bar line, after the scene's own events. And a program change that comes in on that channel
  recalls that scene as its pad on SCENES does: it lands as JUMP says; while the song is stopped the scene is
  reserved for SEQ PLAY. The scene a song starts in says its number at SEQ PLAY too. **Safe against
  echo:** SCENE CH also listens, so a program change for the scene the song is in, has just sent, or has queued
  already is ignored: a device, a DAW or a cable that sends the SMK-37's MIDI back cannot recall a scene twice or
  start a loop (the release run sends every program change back, at once and after 150 ms, and checks that each
  scene is entered once). With a channel set, a program change on it is the song's and is not passed on to a
  track's sound. OFF, as in every song saved before: nothing is sent and nothing changes.
- **All notes of a step together (STEP page).** With two notes or more on the selected step, K1 one click past the
  last note chooses ALL: every note name is white and underlined, and K2 (velocity), K3 (start) and K4 (length)
  change every note of the step by the same amount, each within its own limits; one undo for the turn. K1 used to
  stop at the last note; on single notes it works as before.
- **Fixed: the old page's title row on HOME.** After a change to HOME while a song plays, the row under the top line
  (the project's name, KEY, PLAY) kept the header of the page before for about a second after most changes, now and
  then for over two (measured: still there 1 s after in 5 of 15 tries; with the fix in 0 of 90 from a quarter of
  a second on). Every version since the readable screen has
  it; two earlier fixes did not reach it. A row that has waited a quarter of a second is now painted first.
- The guide, the manual and docs/CONTROL-MAP.md (11, 12.3, 20.7, 20.8) have both.

## Validation

Candidate 8 (2026-12-02, 04:34 to 08:02, the build of this release, every stage behind the soak guard), compared
with tabby-v1.6's run before promotion: no row worse. Real panel presses during the run (counted by the firmware):
none.

| | tabby-v1.6 | tabby-v1.7 | limit |
|---|---|---|---|
| Flash margin (bytes) | 23869 | 23069 | reserve 15360 |
| Scene program change, with the echo test | - | 12 of 12 | |
| All notes of a step | - | 11 of 11 | |
| Old title row on HOME after a page change, 0.25 to 4 s after (tries) | 33 of 90 (the build before the fix) | 0 of 90 | |
| One line, worst page (DIN ms) | 1.86 | 1.87 | 2.0 |
| Eight lines, the device's own (ms) | 1.90 to 2.04 | 1.96 to 2.00 on the first two pages | 3.5 |
| Latest send while a song ran, largest after any step (ms) | 3.92 | 4.12 | 10 |
| Clock call, song running (ms) | 3.05 | 3.03 | 3.5 |
| NOTE REPEAT x80, own clock: clock calls skipped / caught up | 22 / 22 | 24 / 24; bars -0.01 to +0.48 ms from the grid; clock bytes 18.20 to 23.62 ms apart | |
| Song soak, the device's own latest send (ms) | 2.83 | 2.76 | 10 |

- Soaks 40 + 40 + 30 minutes: 19 + 19 segments and 9 passes, none bad. Screen: 47 of 47 device pictures pixel for
  pixel the simulator's. Full backup, restore, verify: PASS (41 items identical).
- Accepted under the owner's standing rule (a row this computer reads, inside its limit, the device's own figure
  normal): in the catch-up test's part that follows a master, where this computer is the master, the bars before
  any press spread 4.35 ms against its pulses (tabby-v1.6: 2.25); the device caught up 37 of 37 skipped clock
  calls. This computer was loaded by other work during the run (load 4.7 to 8.4).
- To look at, not gated (one play): the screen's longest time on the mixer page 2.05 ms (tabby-v1.6: 1.37;
  tabby-v1.5.1 had 2.05).
- Earlier candidates of this release: docs/BUILD.md 74.1 to 74.7 (a power failure of the test computer, its
  silent audio interface, hands at the panel during one run, and the title-row fault found by the screen step).
- The click of the count-in was checked on the SMK-37's own USB audio: the test computer's audio interface has
  delivered silence since its power failure.

Fixes a fault that erased clips: COMPACT (ACTIONS, or the one the device runs by itself when the space for clips is full) erased clips of songs stored as scenes. Install it. Take a Full backup first; storage does not move.

# Classic Tabby tabby-v1.7.2: COMPACT keeps every clip

- The firmware is tabby-v1.7 with one fix in song storage: app image 496484 bytes, margin 22973 bytes below the
  519457-byte limit, at least 15360 bytes stay free for fixes. It also carries the Help of tabby-v1.7.1 (never released
  by itself): the quick reference brought up to tabby-v1.7, and American spelling.
- Installing over tabby-v04.2 to tabby-v1.7.1 keeps storage as it is. Take a Full backup first anyway.
- **Going back to older firmware:** songs saved on tabby-v04.10 or later cannot be read by older firmware. Go back to
  an older build only with a Full backup made before tabby-v04.10: install the older build, then restore that backup.
  A clip is refused (its track is silent) by firmware that does not know one of its settings: TRANSPOSE before
  tabby-v04.15, SHUFFLE and PLAY QUANTIZE before tabby-v04.17, STEP SIZE before tabby-v04.19, DIRECTION before
  tabby-v04.20. A song with EVENT LEAD set plays on older firmware, without the lead. A song with SCENE CH set plays
  on older firmware; the setting is ignored there. Older firmware still has the fault this release fixes.

## What changed

- **COMPACT keeps every clip.** Since tabby-v04.10 a song made or changed on the device is stored as scenes (song
  record version 3). The check that decides which stored clips are still in use read such a record as if it were the
  older kind, so it saw only some of track 1's clips. A compaction then erased every other clip of the song: the song
  loaded, but those tracks were silent, and a Full backup stopped at that song ("This project slot is empty"). A
  compaction runs when you choose COMPACT on ACTIONS, and by itself when the space for clips is full (many songs
  uploaded or saved). Found on the test device on 2026-12-03 (a song made on the panel had lost its clip) and
  reproduced in the simulator with the device's own code. A clip already erased cannot come back: restore the song
  from a Full backup made before it was lost.
- **The web page** says which song names a missing clip, instead of "This project slot is empty", when a Full backup
  meets such a song.
- **Help, chapter 00:** the tabby-v1.7.2 entry.
- From tabby-v1.7.1: the Help's quick reference and STEP table brought up to tabby-v1.7, and American spelling.

## Validation

See docs/BUILD.md section 75.2. Released from candidate 5, which passed every device test except two that the owner
accepted skipping on 2026-12-06, because this release fixes clip loss in the live release:

- **The screen pictures** were not compared: the device held the owner's own project with tracks 4 to 7 off, and the
  test of this release compared against a blank project. The screen test of tabby-v1.7.3 reads the device's own state.
- **The three soaks** (40 minutes, 40 minutes with EVENT LEAD, 30 minutes of song) were not run. They run for
  tabby-v1.7.3.

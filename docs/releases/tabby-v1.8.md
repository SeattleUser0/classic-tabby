A menu: PATCH opens it, K5 scrolls, > enters, < goes back, and every screen says so. Start clean, delete, name a song, set how the pads respond, all from the menu. Reinstall to get it (Full backup first; storage does not move).

# Classic Tabby tabby-v1.8: the menu; INIT PROJECT, DELETE SONG, DELETE PROJECT, the song's name, pad feel

- Firmware package build ID: BUILD_ID. App image 499652 bytes (measured), margin 19805 bytes below the 519457-byte
  limit, 4445 above the 15360 that stay free for fixes. From tabby-v1.7 (`3856d211350f02ce`): +3264 bytes. The pads'
  velocity table moved out of internal SRAM (1280 bytes there are free again).
- Installing over tabby-v04.2 to tabby-v1.7 keeps storage as it is. Take a Full backup first anyway.
- **Going back to older firmware:** songs saved on tabby-v04.10 or later cannot be read by older firmware. Go back to
  an older build only with a Full backup made before tabby-v04.10: install the older build, then restore that backup.
  A clip is refused (its track is silent) by firmware that does not know one of its settings: TRANSPOSE before
  tabby-v04.15, SHUFFLE and PLAY QUANTIZE before tabby-v04.17, STEP SIZE before tabby-v04.19, DIRECTION before
  tabby-v04.20. A song with EVENT LEAD set plays on older firmware, without the lead. A song with SCENE CH set plays
  on older firmware; the setting is ignored there.
- The pad settings are stored in the device's settings and carried by a Full backup (its device settings block is
  version 2 now, 44 bytes). A backup made before tabby-v1.8 restores as before and leaves the pad settings as they are;
  restored to firmware before tabby-v1.8, a new backup's pad settings are left out (the restore says so).
- Not released yet: built and tested on this computer and in the simulator while the SMK-37 was away; the device tests
  and the candidate flow follow when it is back.

## What changed

- **The menu (docs/CONTROL-MAP.md 21).** PATCH opens it from any page (let go alone; PATCH held with SEQ PLAY, SEQ or >
  does what it did), K5 scrolls, > enters, < goes back one level; every menu screen shows the path and the three
  controls. TRACKS, CLIPS (by track), EDIT STEPS (by track, then clip; an empty place makes a clip), SCENES, SONGS,
  MIXER, PROJECT (load, save, init, delete), SONG (save, rename, settings, new, delete), SOUND, PADS, MIDI / SYNC,
  SETTINGS (ACTIONS), SHORTCUTS (every live shortcut on one screen). **Two buttons changed:** PATCH alone used to go to
  the overview (from the overview: the project list), and < used to do what PATCH did; now PATCH is the menu (TRACKS is
  its first line) and < goes back. Every stage shortcut is as it was.
- **A question before unsaved changes are lost:** another song (SONGS) or a project load asks SONG NOT SAVED / PROJECT
  NOT SAVED: > save first, FX drop the changes, < cancel. Before, another song saved the old one by itself.
- **STEP:** OCTAVE- and OCTAVE+ move the keys by an octave (a kick below C3 can be played in); the bar is K6. Every note
  shows its name and number (C2 36) and, on a drum track, the drum (KICK, SNARE, CL HAT ...); K5 chooses the PADS TOGGLE
  note, and the screen says so.

- **INIT PROJECT** (MENU > PROJECT > INIT; song stopped; a question first). The project in memory goes back to that of a new device
  (every track's sound, level, pan, sends, mute, arpeggiator, the effects, tempo 120, UNTITLED) and the loaded song
  becomes an empty one. Nothing stored changes until you save: the song does not save itself after it, so the stored
  song stays as it was if you choose another song or switch off.
- **DELETE SONG and DELETE PROJECT** (MENU > SONG > DELETE, MENU > PROJECT > DELETE, then the slot; a question first). One slot each; no other slot
  is written (the simulator test compares flash sector by sector). Slot 16 keeps the device's settings.
- **The song's NAME** is the last line of CLIP SETTING: K1 moves the cursor, K2 changes the letter, as for the project
  on SAVE PROJECT.
- **PADS** (MENU > PADS): PAD THRESHOLD, PAD SENSITIVITY, PAD CURVE (LINEAR, LOG, EXP, S-CURVE, FIXED) and FIXED
  VELOCITY, device settings. As they come they are exactly what the pads did before (every one of the 1023 sensor
  readings gives the velocity it gave); the per-pad rules of tabby-v1.4 against presses nobody made hold at every value.
- **What follows the last scene**, one statement in every document: What follows the last scene. If its THEN is STAY, it repeats until you recall another scene; every scene you store on the panel starts as STAY. If its THEN is NEXT, the song's loop decides. A song made with NEW SONG loops: scene 1 follows the last scene (the screen shows THEN LOOP). A song imported from a MIDI file without Loop the song ends: after the last scene it stops by itself, releases every note and sends MIDI Stop (THEN END). Loop the song and its Loop start row are set in the workbench. If a clip is launched by hand when such a song ends, the launched clips keep looping and the screen says SONG OVER until you press SEQ PLAY or recall a scene.
- **The documents:** songs are made on the panel too (the guide's and the Help's intros say so, and an empty slot says
  NO SONG - MENU: SONG NEW); every mention of storing a scene says SEQ REC + an empty pad; a list of what the panel
  does alone and what still needs the workbench; the drum track's note map (pads and keys); the pad curves as a table
  and a small picture. A check in the test suite now fails on known stale statements (tests/workbench/stale-phrases.mjs).

## Validation

Not validated on the device yet.

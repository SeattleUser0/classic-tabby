# Classic Tabby workflows: what a musician does, press by press

Version: 0.2 (2026-12-10): the presses as tabby-v2.0-preview does them (CONTROL-MAP 22.8); walked on the device by
panel-key injection (tools/linux/hw/workflows-tour.json, the section at the end). 0.1 (2026-12-03). The owner's order of 2026-12-03: "Write the workflows first ... List the exact presses for
each and count them." Written before the pages (docs/CONTROL-MAP.md 22) and before any firmware. Every workflow is
walked in the browser panel (docs/manual/panel/, published at /panel/ on the site) with its screens in the report.

Conventions. A **press** is one press of a button, pad or key, or one knob turn to a value (a turn of several clicks
counts once). **Hold X + Y** counts 2. The screen's title (big, top) and its bottom line (what the controls do) are
named at each step: a step whose next press is not on the screen fails the walk.

The controls these workflows use, from the stock SMK-37 Pro (M-VAVE's manual, pages EN 03 to EN 07):

| Control | Stock meaning | Here |
| --- | --- | --- |
| SEQ | enter the sequencer; held: its settings | the clip editor of the selected track (DRUM EDIT or NOTE EDIT); held: SEQ SETTINGS |
| SEQ PLAY | play / stop | play / stop what the screen shows: the edited clip loops, or the song |
| SEQ REC | step recording | a live take, quantized; stopped it arms the take (it starts with SEQ PLAY). The preview has no stock step recording: step input is KNOB BANK + SCALE on the STEP page (INPUT) |
| pads | drum tracks / steps (sequencer), notes (play) | the same |
| < > | previous / next page | the same (bars of steps, clip banks, menu pages) |
| OCTAVE- / + | octave of the keys | the same, everywhere |
| GLOBE | the Globe menu (held: global settings K1..K8) | tap: MENU (K5 scrolls, > enters, < back); held: GLOBE settings (channels, velocity curves, PADS and KEYS) |
| PAD BANK (KNOB BANK + FADER BANK) | the second pad bank | pad banks: PLAY, CLIPS, SCENES, TRANSPORT (▶ ⏸ ● ⏪ ⏩ ◀ ▷ UNDO on the lower row) |

## W1. Make a drum beat (16 steps, kick, snare, closed hat)

Start: the device on, any page, the drum track is T8 (808 KIT).

| # | Press | Screen title / what it says at the bottom |
| --- | --- | --- |
| 1 | KNOB BANK + pad 8 (select T8) | TRACKS, `T8 SELECTED` |
| 2 | SEQ | DRUM EDIT T8 C01 (a new clip if the track has none): pads = the kit by name; bottom `PAD: PICK  AGAIN: STEPS` |
| 3 | pad 1 (KICK) | the kick sounds; `KICK C2 36` is picked |
| 4 | pad 1 again | DRUM STEPS KICK: pads = steps 1..16; bottom `TAP: HIT  HOLD: CLEAR  < > BAR` |
| 5-8 | pads 1, 5, 9, 13 | four kicks |
| 9 | SEQ held + pad 2 (SNARE) | DRUM STEPS SNARE |
| 10-11 | pads 5, 13 | two snares |
| 12 | SEQ held + pad 11 (CL HAT) | DRUM STEPS CL HAT |
| 13-20 | pads 1, 3, 5, 7, 9, 11, 13, 15 | eight hats |
| 21 | SEQ PLAY | the clip loops on T8 (the transport starts); `PLAYING C01` |
| 22 | SEQ PLAY | stops |

Count: 22 presses (8 of them hats). Saving: W8.

## W2. Record drums live

Start: DRUM EDIT on T8 (W1 step 2).

| # | Press | Screen |
| --- | --- | --- |
| 1 | SEQ PLAY | the clip loops; DRUM EDIT, the pads play the kit by name |
| 2 | SEQ REC | `REC` (red) at the top: a take; hits land on the nearest 16th (input quantize, the default) |
| 3- | play the pads | each hit sounds and is written; it plays back from the next loop |
| + | NOTE REPEAT held + pad 11 | hats repeat at the NOTE REPEAT rate (1/16) and are recorded |
| + | NOTE REPEAT held + K1 | the rate (1/4, 1/8, 1/16, 1/32), shown while held |
| + | UNDO (PAD BANK three times to TRANSPORT, lower pad 8, PAD BANK back to the editor) | the take back; with nothing left to undo it redoes |
| n | SEQ REC | the take ends; `REC STOPPED`; the clip loops on |
| + | pad (in DRUM STEPS) while it plays | tap hits in and out while it loops |

Count: 3 presses to start recording from DRUM EDIT (SEQ PLAY, SEQ REC, the first pad).

## W3. Make a bass or synth part (step entry)

Start: any page; the bass is T2.

| # | Press | Screen |
| --- | --- | --- |
| 1 | KNOB BANK + pad 2 | `T2 SELECTED` |
| 2 | SEQ | NOTE EDIT T2 C01: pads = steps 1..16; bottom `HOLD A PAD + KEYS: NOTES  < > BAR` |
| 3 | OCTAVE- | the keys an octave down (the lowest key C2 36) |
| 4-5 | pad 1 held + key C | C2 36 on step 1 (the pad lights) |
| 6-7 | pad 5 held + key D# | D#2 39 on step 5 |
| 8-9 | pad 9 held + key C | |
| 10-11 | pad 13 held + key G | |
| (remove) | pad 5 held + key D# again | D#2 39 off step 5 |
| 12 | SEQ PLAY | the clip loops |

Step recording instead: KNOB BANK + SCALE twice (the pads in INPUT, `PADS: STEP INPUT`), pad 1 (the first step); each
key is written to the step and the step moves on (keys held together: a chord); KNOB BANK + SCALE again leaves it.
Count for 16 notes: 21. (The stock SEQ REC while stopped is not built in the preview: SEQ REC arms a take there.)

## W4. Build scenes

Start: clips made on T1, T2, T8.

| # | Press | Screen |
| --- | --- | --- |
| 1 | PAD BANK (KNOB BANK + FADER BANK) | CLIPS: the pads launch the clips of the selected track; bottom `PAD: LAUNCH  KB+PAD: TRACK` |
| 2 | SEQ PLAY | the song plays (scene 1) |
| 3-5 | KNOB BANK + pad 1, pad n; KNOB BANK + pad 2, pad n ... | each track's clip launched on the next bar |
| 6 | PAD BANK | SCENES: the pads recall scenes |
| 7-8 | SEQ REC held + an empty pad | `STORED AS A NEW SCENE` |

Count: about 8 for a scene of three tracks.

## W5. Arrange a song

| # | Press | Screen |
| --- | --- | --- |
| 1 | PAD BANK until SCENES | SCENES, the scene chain on K1..K4: TIMES, THEN, HOLD, JUMP |
| 2 | pad of scene 1 (stopped) | reserved |
| 3 | K1 | how many times it plays |
| 4 | K2 | THEN NEXT (the next scene follows) |
| 5 | repeat 2-4 for each scene | |
| 6 | the last scene: K2 STAY or NEXT | what follows the last scene (CONTROL-MAP 18.1) |
| 7 | SEQ PLAY | the song plays through |

## W6. Play a set live

| Action | Press |
| --- | --- |
| Start / stop | SEQ PLAY |
| Launch a clip | PAD BANK to CLIPS, KNOB BANK + track pad, clip pad |
| Recall a scene | PAD BANK to SCENES, scene pad |
| Mute a track | KNOB BANK + pad 9..16 (held) |
| Back to the scenes | (CLIPS) KNOB BANK + CHORD is gone: the CLIPS bank's bottom says `FX: TO SCENES` (proposal 22.6) |
| Stop all sound | GLOBE held + SEQ PLAY (stock: none; Tabby's PATCH + SEQ PLAY moves here) |

## W7. Choose a song

GLOBE (MENU), K5 to SONGS, >, K5 to the song, >: SCENES with that song. 5 presses.

## W8. Save and load

| Action | Press | Count |
| --- | --- | --- |
| Save the song | SEQ held (SEQ SETTINGS) + > (stopped), or GLOBE (MENU) > SONG > SAVE | 3 or 4 |
| Save the project (sounds) | PATCH (PROJECTS), > (SAVE PROJECT), K5 the slot, > | 4 |
| Load a project | PATCH (PROJECTS), the slot's pad 1..16 | 2 |
| Load a song | W7 | 5 |

## W9. Start fresh

GLOBE (MENU) > PROJECT > INIT > > (yes): 5 presses. Nothing is stored until a save. A song: MENU > SONG > NEW, the
slot, > : 6. Delete: MENU > SONG > DELETE, the slot, > (yes): 6.

## What failed in tabby-v1.7 / the menu of tabby-v1.8, measured against these (all three are fixed in tabby-v2.0-preview)

- W1: there is no DRUM EDIT; STEP shows pads as steps of one note, the drum is chosen with K5 or a key; an empty
  place needs a hold or the menu; SEQ PLAY then plays the song, in which the new clip is in no scene: silence.
- W2: on STEP the pads are steps, so they cannot play the kit while recording.
- W6: the buttons that move between CLIPS and SCENES are SCALE and BT, whose names say neither.

## Walked in the browser panel (2026-12-03)

Every workflow above was replayed in the browser panel (docs/manual/panel/index.html; the same presses as the
buttons "W1 drum beat" and so on under the panel), one picture of the screen per step that changes the page. The
pictures: docs/manual/panel/walk/w1-sheet.png (W1), w2-sheet.png (W2), w3-sheet.png (W3), w4-sheet.png (W4, the pad
banks), w9-sheet.png (W9, the menu and GLOBE held).

| Workflow | Presses (counted above) | Every next press named on the screen | Found while walking (fixed in CONTROL-MAP 22.7) |
| --- | --- | --- | --- |
| W1 drum beat | 22 | yes | the message covered the title; the drum names were cut to three letters |
| W2 drums live | 3 to start | yes | a bottom line was cut (`NR+PAD ROL`) |
| W3 bass | 12 | yes | |
| W4 scenes | about 8 | yes | SEQ REC + pad also switched recording on; `STORED AS A NEW SCEN` was cut |
| W9 start fresh | 5 | yes | |

W5 to W8 use only pages that W1 to W4 and W9 already show (SCENES' knobs, the menu, PATCH held).

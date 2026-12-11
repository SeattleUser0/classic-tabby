A PREVIEW, not a release: the panel redesigned around the printed words of the SMK-37 Pro. Try it, then keep it or go back to tabby-v1.7.5 (your songs and projects stay). Full backup first, as always.

# Classic Tabby tabby-v2.0-preview: the stock-based layout

- A preview on its own page. The main page stays on tabby-v1.7.5 until the redesign is judged good.
- The way back: install tabby-v1.7.5 from https://seattleuser0.github.io/classic-tabby/builds/tabby-v1.7.5/ by the
  normal update. Nothing else is needed: storage does not move, and tabby-v1.7.5 reads what the preview stores. A Full
  backup made on the preview cannot be restored by the tabby-v1.7.5 page (it carries the pad settings); keep the one made
  before the install for that.

## What changed (docs/CONTROL-MAP.md 22, 22.8)

- **SEQ** opens the clip editor of the selected track: DRUM EDIT on a drum track (the kit by name; a pad picks a drum,
  the same pad again shows its 16 steps), the STEP page on any other. **SEQ held**: SEQ SETTINGS (the CLIP SETTING lines)
  for as long as it is held.
- **GLOBE** tapped is the menu; **GLOBE held** the global settings (the pad settings; > SYNC / MIDI); GLOBE held + a key
  does the word printed above it (CHN, PRE); **GLOBE + SEQ PLAY** stops all sound.
- **PATCH** opens the projects: a pad loads one, > saves.
- **FX** is the effects; on CLIPS it sends every track back to the scenes (KNOB BANK + FX: the selected track).
- **BT** shows whether a Bluetooth device is linked.
- **SCALE** and **CHORD** are the stock scale and chord, not built yet: they say NOT IN TABBY YET. KNOB BANK + SCALE on
  the STEP page changes what the pads do; KNOB BANK + CHORD sends every track back to the scenes (on STEP: clears the step).
- **PAD BANK** (KNOB BANK + FADER BANK) moves the pads through CLIPS, SCENES and TRANSPORT; on TRANSPORT the lower pads do
  what is printed under them, UNDO included. **SEQ PLAY** plays what the screen shows: in the clip editor that clip loops.
- **ARP held + a key** does the word printed above it (UP, DOWN, RATE ...).
- Also in it: tabby-v1.8 (the menu, INIT PROJECT, DELETE SONG / PROJECT, the song's name, the pad settings, unsaved-change
  questions) and everything released since (tabby-v1.7.2 to v1.7.5).
- Not in this preview: SEQ REC while stopped is still the armed take (no stock step recording: step input is KNOB BANK +
  SCALE on STEP); a message line under the title; Bluetooth on / off.

## Validation

See docs/BUILD.md 79.

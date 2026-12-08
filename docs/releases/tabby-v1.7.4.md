Turning a track that was EXT or EMPTY back to an engine now says what it really needs: the track's last engine comes back first. A refused change leaves the track as it was. Take a Full backup first.

# Classic Tabby tabby-v1.7.4: what turning a track on really takes

- The firmware is tabby-v1.7.3 with the SOURCE page and its NEEDS box made exact. Take a Full backup first; storage
  does not move.
- **Going back to older firmware:** as for tabby-v1.7.3.

## What changed

- **An EXT or EMPTY track keeps its last engine and its sound.** Turning the track on brings that engine back first,
  and only then is it changed to the one you chose, so for a moment both are in memory. Found on the device on
  2026-12-06: with 34 KB free, PSG (under 1 KB) was refused on a track whose last engine was PLUCK (33 KB), and loaded
  on a track whose last engine was a DX7. The SOURCE page said NEEDS 1K, FREE 34K, which could not be right.
- **The SOURCE page counts it:** another engine on an EXT or EMPTY track shows what both take together (TAKES 34K
  NEW SOUND) and which engine RETURNS FIRST. Choosing the track's last engine shows TAKES 33K ITS SOUND: it comes back
  with its sound.
- **The NEEDS box counts it too,** and offers the track with the smallest engine that frees enough (it offered the
  largest before). > switches that track to EXT and loads the engine.
- **A refused change leaves the track as it was.** Before, a track that could not be turned on kept the engine that
  had come back (an EXT track could become a PLUCK track).
- **Two lines no longer run off the screen:** TAKES 33K NEW SOUND and NOTES: MIDI OUT (they lost their last letter).
- **The device test** of the sound source checks it on the device: an EXT track whose last engine was PLUCK, PSG
  refused with too little memory and the track still EXT, then loaded once another track frees PLUCK. It puts your
  project and every track back as it found them.

## Also measured (no change to the firmware)

- The CPU guard in the Meridian soak (tabby-v1.7.3) comes from a 303 playing the song's chord track (up to six notes
  held), not from the code: with that track on PIANO 1 or EXT the guard does not act. Recorded from the SMK-37's USB
  audio, the guard's cuts fall on new chords and do not change the level (docs/BUILD.md 76.3, 76.4).

## Accepted by the owner

- **One comparison row, accepted on 2026-12-08.** In the 40-minute soak with EVENT LEAD at 1/16 (EVENT LEAD is off
  by default), 4 of 19 plays had a single send more than 2.59 ms late, the largest 6.15 ms; tabby-v1.7.3's run had
  none. The soak passed inside its limits (0 bad segments). Counted over every send (about 194,000 a run, four runs
  of this build), tabby-v1.7.4 is no later than tabby-v1.7.3. None of this release's code runs in that soak. The cause
  is looked for in the next release.

## Validation

Candidate 5 passed all 42 device steps. See docs/BUILD.md sections 76.4 to 76.9.

A track can be EXT (MIDI out only, no sound memory) or EMPTY instead of showing ERROR; the SOURCE page shows the sound memory and, when an engine does not fit, what it needs and which track to free. Includes the COMPACT fix of tabby-v1.7.2. Take a Full backup first.

# Classic Tabby tabby-v1.7.3: a track's sound source, and the memory it takes

- The firmware is tabby-v1.7.2 (the COMPACT fix that keeps every clip) with a track's sound source added: app image
  498180 bytes, margin 21277 bytes below the 519457-byte limit, at least 15360 bytes stay free for fixes.
- Installing over tabby-v04.2 to tabby-v1.7.2 keeps storage as it is. A track that was OFF is EXT now (the same
  setting). Take a Full backup first anyway.
- **Going back to older firmware:** as for tabby-v1.7.2. In addition a Full backup made on tabby-v1.7.3 with an
  EMPTY track cannot be restored on older firmware: it refuses the device settings and changes nothing. Set the
  track to EXT or an engine first, or restore on tabby-v1.7.3.

## What changed

- **Every track has a sound source: an engine, EXT or EMPTY** (KNOB BANK + PATCH; the owner's order of 2026-12-06).
  EXT loads no engine and uses no sound memory: the track's clips and what you play on it go out on its MIDI
  channel only. EMPTY loads no engine and sends nothing; its clips stay. Choose it and press >: the engine's memory
  is free at once. Clips, scenes, mutes and the MIDI page work on an EXT or EMPTY track as on any other.
- **HOME shows the engine's name, EXT or EMPTY** for every track. Until now a track without an engine (OFF) read
  ERROR there, although it was a choice, not a fault.
- **The sound memory on the SOURCE page:** USED and FREE, and what the chosen engine TAKES (PLUCK about 33 KB, 808
  about 8 KB, DX7 about 5 KB, 303 about 2 KB, PSG under 1 KB). When an engine does not fit, the box says what it
  NEEDS and what is FREE and offers the track whose engine is largest: > switches that track to EXT and loads the
  engine; K1 offers another track; PATCH leaves everything as it was. Until now the page said only NOT ENOUGH MEMORY.
- **The keys on an EXT track** play out on its MIDI channel. Until now the keys of an OFF track did nothing at all.
- **The screen test** of every release gives the simulator the device's own settings and project before it
  compares a picture, so a device with your own project and tracks without an engine is compared as it is. It
  reads them; it never changes your project. A new device test fills the sound memory with engines, frees two
  tracks to EXT, loads the engine that did not fit, compares HOME and SOURCE with the simulator, and checks that an
  EXT track's notes go out on DIN and USB; it puts your project and every track back as it found them.
- **Help:** the sound source, EXT, EMPTY and the memory. **The guide:** test T98.

## Validation

See docs/BUILD.md section 76.

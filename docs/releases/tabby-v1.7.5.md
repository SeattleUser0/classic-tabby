No late MIDI clock byte at STOP while the ACTIONS page is shown. Nothing else changes; take a Full backup first as always.

# Classic Tabby tabby-v1.7.5: the ACTIONS page at the stop

- The firmware is tabby-v1.7.4 with one timing fix. Storage does not move.
- **Going back to older firmware:** as for tabby-v1.7.4.

## What changed

- **The ACTIONS page no longer delays a clock byte at STOP.** The page shows two storage lines (USER size, free and
  reclaimable song storage). They are not worked out while a song plays; after a song of two minutes or more they
  were worked out in the very first moment after the stop, which takes 6 to 7 ms, and the MIDI clock byte due then
  left up to 7.6 ms late. It happened in about one stop in four, only on ACTIONS (since tabby-v1.3). Now the page
  waits 500 ms after the stop for a moment when no MIDI is due. Nothing changes while a song plays.
- This is the cause of the single late sends accepted in tabby-v1.7.4 (the EVENT LEAD soak): they were this clock
  byte, not EVENT LEAD (docs/BUILD.md 76.11).

## Validation

See docs/BUILD.md 76.11 and the section after it.

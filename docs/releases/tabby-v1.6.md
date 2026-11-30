Step input on the STEP page: play the notes one after the other and the step moves on by itself. Reinstall to get it (Full backup first; storage does not move).

# Classic Tabby tabby-v1.6: step input that moves on by itself

- Firmware package build ID: `b2bbcf9fab71cc8c` (first 16 hex digits). App image 495588 bytes (measured), margin 23869 bytes
  below the 519457-byte limit. From tabby-v1.5.1 (`9867cdab400d5af9`): +1184 bytes (step input 320; the clock hook's
  record, the skip counters and the catch-up 864). At least 15360 bytes stay free for
  fixes. Free RAM 137228 bytes.
- Installing over tabby-v04.2 to tabby-v1.5.1 keeps storage as it is. Take a Full backup first anyway.
- **Going back to older firmware:** songs saved on tabby-v04.10 or later cannot be read by older firmware. Go back to
  an older build only with a Full backup made before tabby-v04.10: install the older build, then restore that backup.
  A clip is refused (its track is silent) by firmware that does not know one of its settings: TRANSPOSE before
  tabby-v04.15, SHUFFLE and PLAY QUANTIZE before tabby-v04.17, STEP SIZE before tabby-v04.19, DIRECTION before
  tabby-v04.20. A song with EVENT LEAD set plays on older firmware, without the lead.
- Released through the candidate flow, every stage behind the Orange Cat soak guard: a candidate tested in full with
  promotion off, its tables compared with every run of the tabby-v1.5.1 build, then promoted. Candidate 1 was a short run that made
  the device's picture of the new screen for the manual. Candidate 2, the full run, failed one bar-line check on the
  test's own time stamp (docs/BUILD.md 73.2); candidates 3 and 4, the same firmware, passed every step and were held back to trace one counter of the device
  (the longest gap between audio interrupts; 73.3, 73.4). Candidates 5 to 7 brought the firmware's own record and found the NOTE REPEAT
  fault with it (73.5 to 73.7); candidates 8 and 9 are short runs of the release build (8: the record read a flash operation's
  age wrongly right behind a save; 9: a mute also makes the engine skip a clock call, caught up, which the run's
  rule did not allow in that step yet), candidate 10 the full one.

## What changed

- **Step input (STEP page).** SCALE now goes round three ways for the pads: PADS SELECT, PADS TOGGLE and the new
  PADS INPUT. In PADS INPUT select the step where you want to begin and play: each key is entered on the step, and
  when you let the key go the next step is selected by itself. Several keys held together are a chord and move on
  once. The selected step's pad is a rest. While KNOB BANK is held the step stays, for several notes played one
  after the other on one step. After the clip's last step the input goes on at step 1 (BACK TO STEP 1). It works
  while the song plays.
- **NOTE REPEAT no longer costs the song time.** When NOTE REPEAT was pressed or let go while a song played, in about
  one press of five the engine left out one block's clock call: the song and its MIDI clock stood still for that
  block and were 2.9 ms later from then on (73 ms after 80 presses with 25 such blocks, measured). By the code this
  has been so since tabby-v04.22; nothing could show it until this release. Now the missed call is run with the
  next one: the song and the clock stay in time (0.2 to 0.8 ms after 80 presses), and the clock bytes do not come
  as a burst (the shortest interval 18.1 ms of 20.9). When the SMK-37 follows an outside clock it was not left
  behind before either. The block's sound is not missing: the audio was rendered in every such block.
- **Inside the firmware, for the release run:** its own record of the longest time between two calls of the block's
  clock hook, apart for the transport running and stopped, with what the device was doing (a flash erase or write,
  a transfer, the page, the last remote command), and counters for every reason an audio block is not rendered.
- **Said in the guide now, not new:** while it saves, the SMK-37's own sounds are silent for about a fifth of a second
  (the audio is suspended around the flash work on purpose); a note of an internal sound that still rings is cut.
- The guide and the manual have the new step, with a picture from the device.
- **The release run:** the new step `stepinput`; four more plays of one line on ACTIONS, so that the rows that are
  the largest of a rare event (the longest control pass, the latest send) are judged by how many plays show them,
  not by one largest value; eight lines are judged by the device's own figure.

## Validation

VALIDATION

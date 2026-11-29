Step input on the STEP page: play the notes one after the other and the step moves on by itself. Reinstall to get it (Full backup first; storage does not move).

# Classic Tabby tabby-v1.6: step input that moves on by itself

- Firmware package build ID: `2dcf6d9bab4725fa` (first 16 hex digits). App image 495300 bytes (measured), margin 24157 bytes
  below the 519457-byte limit. From tabby-v1.5.1 (`9867cdab400d5af9`): +896 bytes (step input 320, the audio-interrupt
  gap record 576). At least 15360 bytes stay free for
  fixes. Free RAM 137388 bytes.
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
  (the longest gap between audio interrupts; 73.3, 73.4). From candidate 5 the firmware keeps that record itself (candidate 5 could not
  hand it out: one limit in the diagnostic command; candidate 6 has it).

## What changed

- **Step input (STEP page).** SCALE now goes round three ways for the pads: PADS SELECT, PADS TOGGLE and the new
  PADS INPUT. In PADS INPUT select the step where you want to begin and play: each key is entered on the step, and
  when you let the key go the next step is selected by itself. Several keys held together are a chord and move on
  once. The selected step's pad is a rest. While KNOB BANK is held the step stays, for several notes played one
  after the other on one step. After the clip's last step the input goes on at step 1 (BACK TO STEP 1). It works
  while the song plays.
- **For the release run, inside the firmware:** its own record of the longest gap between two audio interrupts, apart
  for the transport running and stopped, with what the device was doing (a flash erase or write, a transfer, the
  page, the last remote command). The release is gated on it: no gap over one audio block and a small margin while
  a song runs. Nothing a player sees.
- The guide and the manual have the new step, with a picture from the device.
- **The release run:** the new step `stepinput`; four more plays of one line on ACTIONS, so that the rows that are
  the largest of a rare event (the longest control pass, the latest send) are judged by how many plays show them,
  not by one largest value; eight lines are judged by the device's own figure.

## Validation

VALIDATION

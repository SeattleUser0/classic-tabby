The built-in Help now has everything of tabby-v1.7 in its quick reference and step table. The firmware's code is that of tabby-v1.7. Reinstalling is optional (Full backup first; storage does not move).

# Classic Tabby tabby-v1.7.1: the Help brought up to tabby-v1.7

- The firmware code is unchanged from tabby-v1.7 (`3856d211350f02ce`): app image 496388 bytes, margin 23069 bytes below
  the 519457-byte limit, at least 15360 bytes stay free for fixes. The build ID is new because it also covers the
  page and Help inside the package.
- Installing over tabby-v04.2 to tabby-v1.7 keeps storage as it is. Take a Full backup first anyway.
- **Going back to older firmware:** songs saved on tabby-v04.10 or later cannot be read by older firmware. Go back to
  an older build only with a Full backup made before tabby-v04.10: install the older build, then restore that backup.
  A clip is refused (its track is silent) by firmware that does not know one of its settings: TRANSPOSE before
  tabby-v04.15, SHUFFLE and PLAY QUANTIZE before tabby-v04.17, STEP SIZE before tabby-v04.19, DIRECTION before
  tabby-v04.20. A song with EVENT LEAD set plays on older firmware, without the lead. A song with SCENE CH set plays
  on older firmware; the setting is ignored there.
- NOT RELEASED YET. Candidates 1 and 2 are published at their own pages only (candidate 2 adds the American spelling). The SMK-37 was disconnected from the test
  computer when this was made, so the candidate has not been installed or tested on the device; the main page stays
  tabby-v1.7 until it has passed there.

## What changed

- **Help, chapter 12 (Quick reference):** CLIP SETTING's lines now end with SCENE CH; the STEP rows say that K1 one
  click past the last note chooses ALL notes of the step, and that SCALE goes round three ways for the pads (select a
  step, toggle, input); a new row for the bar line: a pad or SEQ REC pressed up to about 15 ms late still lands on
  the line.
- **Help, chapter 05 (Clip launching), the STEP table:** the K1 to K4 row describes ALL.
- **Help, chapter 00:** its title and first sentence no longer say it ends at tabby-v04.9; the tabby-v1.7 entry
  names the fix of the title row on the overview.
- **Help, chapter 05:** the page whose title on the screen is SONG is called the SONG page where a scene is stored
  and where the scene chain is set (two places said "SCENES page").
- **American spelling** in the Help, the guide and the manual (color, gray, forward, backward, meter, afterward):
  earlier text of mine had British spellings.

## Validation

Not validated on the device yet (see above). make suite passed on the candidate's commit.

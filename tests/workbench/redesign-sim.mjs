// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/redesign-sim.mjs — the seven changes of docs/CONTROL-MAP.md 22.6 (tabby-v2.0), every action a panel event
//
// Purpose
//   On the simulator wasm, a song with a melodic track (T1) and the drum track (T8):
//     1. SCALE and CHORD alone: the stock scale and chord, not built: the page does not change, nothing is entered;
//     2. BT: Bluetooth only: the page does not change (it opened CLIPS);
//     3. GLOBE tapped: the menu (and closes it); held 0.6 s: the global settings (PADS; > SYNC / MIDI), back when let go;
//     4. PATCH let go alone: PROJECTS (the project list); again: back;
//     5. SEQ tapped: the selected track's clip editor (DRUM EDIT on T8, NOTE EDIT = pad mode SELECT on T1); held 0.6 s:
//        SEQ SETTINGS (CLIP SETTING) on that clip until let go; SEQ held + a pad in DRUM STEPS picks that drum;
//     6. FX on CLIPS: every track back to the scenes at the cycle; KNOB BANK + FX: the selected track; FX on the STEP page:
//        the effects (no undo);
//     7. GLOBE held + SEQ PLAY: stop all sound (PATCH + SEQ PLAY no longer does).
//
//   Run:  /usr/bin/node tests/workbench/redesign-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-10  First version.

import '../../scripts/oc_guard.mjs';   // OC-GUARD: the Orange Cat soak rule, before anything else
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const wasmPath = process.argv[2] || join(root, 'build/web/simulator.wasm');
(0, eval)(readFileSync(join(root, 'web/timed-note/timed-note.js'), 'utf8'));
const TN = globalThis.TabbyTimedNote;
let failed = 0, passed = 0;
function check(cond, what, detail) {
  if (cond) { passed++; console.log('ok   ' + what + (detail === undefined ? '' : ' — ' + detail)); }
  else { failed++; console.log('FAIL ' + what + (detail === undefined ? '' : ' — ' + detail)); }
}
function encodeBlock(notes) {
  const steps = Array.from({ length: 64 }, () => []);
  for (const [s, p] of notes) steps[s].push(TN.encode({ pitch: p, velocity: 100, retrigger: false, offset: 0, length: 240 }));
  const out = []; for (const list of steps) { out.push(list.length); for (const n of list) out.push(...n); }
  return Uint8Array.from(out);
}
function record(name, clips, scenes, steps = 16) {
  const f = new Uint8Array(4096).fill(0xff); f.fill(0, 0, 2632); f[2626] = 1;
  f.set([0x46, 0x4d, 0x31, 0x47], 0); f[20] = 3; f.set(Array.from(name.padEnd(12), ch => ch.charCodeAt(0)), 24);
  f[37] = 1; f[38] = 120; f[40] = scenes.length; f[42] = 0; f[43] = 0; f[48] = 10; f[49] = 2;
  for (const [t, place, id] of clips) { f[64 + 2 * (64 * t + place)] = id & 255; f[65 + 2 * (64 * t + place)] = id >> 8; }
  scenes.forEach((cl, i) => { const at = 1088 + 12 * i; cl.forEach((p, t) => { f[at + t] = p; }); f[at + 8] = 1; f[at + 9] = 0; f[at + 10] = steps; f[at + 11] = 0; });
  return f;
}
const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports;
c._initialize(); c.sim_boot(1);
const mem = () => new Uint8Array(c.memory.buffer);
const put = (song, id, notes) => { const b = encodeBlock(notes); mem().set(b, c.sim_file()); return c.sim_block_write2(song, id, 1, b.length); };
put(0, 1, [[0, 60], [8, 62]]); put(0, 2, [[0, 36], [16, 38]]); put(0, 3, [[4, 64]]);
mem().set(record('REDESIGN', [[0, 0, 1], [0, 1, 3], [7, 0, 2]], [[1, 0, 0, 0, 0, 0, 0, 1], [2, 0, 0, 0, 0, 0, 0, 1]], 32), c.sim_file()); c.sim_song_record_write(0);
c.sim_song_select(0);

const BUTTON = 0, PAD = 3, ENCODER = 4, KB = 0, FADER = 1, LEFT = 2, SAVE = 3, SCALE = 8, CHORD = 9, GLOBE = 10, BT = 11, PATCH = 12,
  FX = 14, SEQ = 15, PLAY = 16;
const OVERVIEW = 0, STEPS = 1, EFFECTS = 10, PROJECTS = 16, SONG = 19, CLIPS = 20, STEP = 21, SETTING = 22, MENU = 23;
let ons = [];
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, d = mem().subarray(c.sim_file(), c.sim_file() + n);
  if ((d[0] & 0xf0) === 0x90 && n > 2 && d[2]) ons.push(d[1]); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); } };
const press = (id, b = 8) => { c.sim_smk37(BUTTON, id, 1); step(b); c.sim_smk37(BUTTON, id, 0); step(6); };
const down = id => { c.sim_smk37(BUTTON, id, 1); step(4); }, up = id => { c.sim_smk37(BUTTON, id, 0); step(8); };
const hold = id => { c.sim_smk37(BUTTON, id, 1); step(230); };   /* 0.6 s and more */
const kb = id => { down(KB); press(id); up(KB); };
const pad = i => { c.sim_smk37(PAD, i, 100); step(8); c.sim_smk37(PAD, i, 0); step(6); };
const kbPad = i => { down(KB); pad(i); up(KB); };
const page = () => mem()[c.sim_state() + 1];
const sstate = () => { const n = c.sim_steps_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n));
  return { page: d[0], track: d[1], place: d[2], selected: d[4], dirty: d[5], events: d[8] | d[9] << 8, note: d[10], steps: d[11], toggle: d[13] }; };
const ustate = () => { const n = c.sim_setup_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n)); return { page: d[0], place: d[1] }; };
const padBank = () => { down(KB); press(FADER); up(KB); };
const toPage = p => { for (let i = 0; i < 4 && page() !== p; i++) padBank(); };
const playing = () => ((c.sim_song_status(0) >>> 8) & 255) !== 0;
const trackStatus = t => c.sim_song_track_status(t) >>> 0;
c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
step(30); c.sim_open(OVERVIEW); step(20);

/* ---- 1, 2: SCALE, CHORD, BT ------------------------------------------------------------------------------------------------- */
for (const [id, name] of [[SCALE, 'SCALE'], [CHORD, 'CHORD'], [BT, 'BT']]) {
  press(id); check(page() === OVERVIEW, name + ' alone leaves the page as it is (the stock function; BT: Bluetooth)', 'page ' + page()); }
toPage(CLIPS);
for (const [id, name] of [[SCALE, 'SCALE'], [CHORD, 'CHORD'], [BT, 'BT']]) {
  press(id); check(page() === CLIPS, name + ' on CLIPS: still CLIPS (SCALE switched to SCENES, BT left CLIPS)', 'page ' + page()); }

/* ---- 3: GLOBE ----------------------------------------------------------------------------------------------------------------- */
press(GLOBE); check(page() === MENU, 'GLOBE tapped: the menu', 'page ' + page());
press(GLOBE); check(page() === CLIPS, 'GLOBE again: closed, back to CLIPS', 'page ' + page());
hold(GLOBE); const held = page(); c.sim_smk37(BUTTON, SAVE, 1); step(8); c.sim_smk37(BUTTON, SAVE, 0); step(8); const more = page();
up(GLOBE);
check(held === STEPS && more === STEPS && page() === CLIPS, 'GLOBE held: the global settings page (PADS, > SYNC / MIDI) for as long as it is held; let go: CLIPS', JSON.stringify([held, more, page()]));

/* ---- 4: PATCH ----------------------------------------------------------------------------------------------------------------- */
press(PATCH); check(page() === PROJECTS, 'PATCH let go alone: PROJECTS (it was the menu)', 'page ' + page());
press(PATCH); check(page() === CLIPS, 'PATCH again: PROJECTS closed, back to CLIPS', 'page ' + page());

/* ---- 5: SEQ ------------------------------------------------------------------------------------------------------------------- */
toPage(CLIPS); kbPad(7); press(SEQ); let e = sstate();
check(page() === STEP && e.track === 7 && e.toggle === 3, 'SEQ tapped on T8: the clip editor in DRUM EDIT', JSON.stringify([page(), e]));
pad(0); pad(0); e = sstate();   /* the kick, then its steps */
check(e.toggle === 1, 'DRUM EDIT: the picked pad again: DRUM STEPS', JSON.stringify(e));
const kick = e.note; down(SEQ); pad(1); up(SEQ); e = sstate();
check(page() === STEP && e.toggle === 1 && e.note !== kick && e.events === 2, 'SEQ held + pad 2 in DRUM STEPS: that drum, nothing entered, no SEQ SETTINGS', JSON.stringify(e));
press(SEQ); check(page() === STEP, 'SEQ tapped in the editor: it stays', 'page ' + page());
press(LEFT); press(LEFT); toPage(CLIPS); kbPad(0); pad(1); pad(1); press(SEQ); e = sstate();
check(page() === STEP && e.track === 0 && e.place === 1 && e.toggle === 0, 'SEQ tapped on T1 with clip 2 selected: NOTE EDIT on clip 2 (pads select steps)', JSON.stringify([page(), e]));
press(LEFT); toPage(CLIPS); pad(0); pad(0); hold(SEQ); const u = ustate();
check(page() === SETTING && u.place === 0, 'SEQ held on CLIPS: SEQ SETTINGS (CLIP SETTING) on the selected clip, clip 1', JSON.stringify([page(), u]));
up(SEQ); check(page() === CLIPS, 'SEQ let go: back to CLIPS', 'page ' + page());

/* ---- 6: FX -------------------------------------------------------------------------------------------------------------------- */
press(PLAY); step(200); pad(1); step(1600);   /* T1 launched on clip 2 */
check((trackStatus(0) & 3) === 1, 'T1 plays a launched clip');
kb(FX); check((trackStatus(0) >> 2 & 3) === 3, 'KNOB BANK + FX on CLIPS: T1 back to the scenes at the cycle');
step(1600); check((trackStatus(0) & 3) === 0, 'at the cycle T1 follows the scenes');
pad(1); step(1600); kbPad(7); toPage(CLIPS); pad(0); step(1600);
check((trackStatus(0) & 3) === 1 || (trackStatus(7) & 3) === 1, 'tracks launched by hand');
press(FX); check(page() === CLIPS, 'FX on CLIPS: no page (it was CLIP SETTING)', 'page ' + page()); step(1600);
check((trackStatus(0) & 3) === 0 && (trackStatus(7) & 3) === 0, 'FX on CLIPS: every track back to the scenes at the cycle');
c.sim_edit(3, 0, 0); step(10); press(FX);
check(page() === EFFECTS, 'FX on the STEP page: the effects (it was undo)', 'page ' + page());
press(FX); check(page() === STEP, 'FX again: back to the STEP page', 'page ' + page());

/* ---- 7: stop all -------------------------------------------------------------------------------------------------------------- */
/* stop all sound is the MIDI System Reset to every sound (as PATCH + SEQ PLAY was): the notes stop, the overview shows */
check(playing(), 'the song plays');
down(GLOBE); press(PLAY); up(GLOBE); step(40);
check(page() === OVERVIEW, 'GLOBE held + SEQ PLAY: stop all sound, the overview; no menu, no global settings', 'page ' + page());
down(PATCH); press(PLAY); up(PATCH); step(40);
check(page() !== OVERVIEW || !playing(), 'PATCH + SEQ PLAY is no longer stop all sound: SEQ PLAY does what it does (here: stops the song)', JSON.stringify([page(), playing()]));

/* tabby-v2.0-preview-rc2: the menu stands still once drawn (rc1: it was painted again on every pass, 13 bands 30 times a
 * second; the device's screen copy never froze). Every page the redesign added or changed, idle: no band painted. */
{ const quiet = () => { step(200); c.sim_frame_changes(); const r0 = c.sim_frame_revision(); step(300); return c.sim_frame_revision() - r0; };
  while (page() !== OVERVIEW) { const was = page(); press(LEFT); if (page() === was) break; }
  press(GLOBE); const onMenu = page() === MENU, menuIdle = quiet();
  c.sim_smk37(ENCODER, 0, 2); step(10); const scrolled = quiet(); press(GLOBE);
  down(KB); press(FADER); up(KB); const transportish = quiet();
  check(onMenu && menuIdle === 0 && scrolled === 0 && transportish === 0, 'the menu (and PAD BANK\'s page) paint nothing while nothing changes (' + [onMenu, menuIdle, scrolled, transportish] + ')'); }
console.log('redesign-sim: ' + passed + ' passed, ' + failed + ' failed');
process.exit(failed ? 1 : 0);

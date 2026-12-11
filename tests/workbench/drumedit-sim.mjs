// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/drumedit-sim.mjs — DRUM EDIT and DRUM STEPS (tabby-v2.0; docs/CONTROL-MAP.md 22.5, 22.7.2)
//
// Purpose
//   On the simulator wasm, through the panel alone (the menu, the pads, <, SCALE). What each check has to SEE:
//     the STEP page on a drum track opens in DRUM EDIT (pad mode 3): the pads pick a drum, they enter nothing
//     a tap picks the pad's drum (the page's note becomes the pad's note) and the drum sounds (a note-on of that note)
//     the picked pad again: DRUM STEPS (pad mode 1, PADS TOGGLE): a pad then puts the picked drum on its step
//     < in DRUM STEPS: back to DRUM EDIT; < in DRUM EDIT: up a level (the menu's clip list), as before
//     the pad lights in DRUM EDIT: the picked drum cyan, the other drums dim
//     SCALE goes round four pad modes on a drum track, three on a melodic one; a melodic track opens in SELECT
//
//   Run:  /usr/bin/node tests/workbench/drumedit-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-04  First version.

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
put(0, 1, [[0, 60], [8, 62]]); put(0, 2, [[0, 36], [16, 38]]);
mem().set(record('DRUM SONG', [[0, 0, 1], [7, 0, 2]], [[1, 0, 0, 0, 0, 0, 0, 1]], 32), c.sim_file()); c.sim_song_record_write(0);
c.sim_song_select(0);

const BUTTON = 0, KEY = 1, PAD = 3, ENCODER = 4, LEFT = 2, SAVE = 3, SCL = 8, SHIFT = 0;
const K5 = 4;
const ons = [];
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, d = mem().subarray(c.sim_file(), c.sim_file() + n);
  if ((d[0] & 0xf0) === 0x90 && n > 2 && d[2]) ons.push(d[1]); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); } };
const press = (id, b = 8) => { c.sim_smk37(BUTTON, id, 1); step(b); c.sim_smk37(BUTTON, id, 0); step(6); };
const knob = (id, d) => { c.sim_smk37(ENCODER, id, d); step(6); };
const pad = i => { c.sim_smk37(PAD, i, 100); step(8); c.sim_smk37(PAD, i, 0); step(6); };
const page = () => mem()[c.sim_state() + 1];
const sstate = () => { const n = c.sim_steps_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n));
  return { page: d[0], track: d[1], place: d[2], selected: d[4], dirty: d[5], events: d[8] | d[9] << 8, note: d[10], steps: d[11], toggle: d[13] }; };
const MENU = 23, STEP = 21;
const pick = n => { knob(K5, -80); if (n) knob(K5, n); };
const menu = (...path) => { c.sim_open(MENU); step(6); for (const n of path) { pick(n); press(SAVE); } };
c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
step(30);

/* ---- DRUM EDIT -------------------------------------------------------------------------------------------------------------- */
menu(2, 7, 0);
let e = sstate();
check(e.page === STEP && e.track === 7 && e.toggle === 3 && e.events === 2, 'MENU > EDIT STEPS > T8 > CLIP 01: the drum track opens in DRUM EDIT (pad mode 3)', JSON.stringify(e));
{ step(20); const px = new Uint16Array(c.memory.buffer, c.sim_pixels(), 240 * 240), BLUE = 0x3c9f;
  const blueIn = (x, y, w, h) => { let n = 0; for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) if (px[j * 240 + i] === BLUE) n++; return n; };
  const kickRow = blueIn(2, 77, 116, 17), snareRow = blueIn(2, 94, 116, 17), tomRow = blueIn(2, 111, 116, 17);
  check(kickRow > 0 && snareRow > 0 && tomRow === 0, 'the kit list: KICK and SNARE (hits in the clip) blue, LO TOM (none) not', [kickRow, snareRow, tomRow].join(' ')); }
ons.length = 0; pad(1); e = sstate();
const snare = e.note;
check(e.toggle === 3 && e.events === 2 && e.dirty === 0 && e.selected === 255, 'a pad picks its drum and enters nothing', JSON.stringify(e));
check(ons.includes(snare), 'the picked drum sounds (a note-on of note ' + snare + ')', JSON.stringify(ons));
pad(0); const kick = sstate().note;
check(kick !== snare && sstate().toggle === 3, 'another pad picks another drum (' + kick + ' after ' + snare + ')');
check((c.sim_pad_color(0) >>> 0) === 0x103838 && (c.sim_pad_color(1) >>> 0) === 0x0c0c0c, 'pad lights: the picked drum cyan, another drum dim',
  [c.sim_pad_color(0) >>> 0, c.sim_pad_color(1) >>> 0].map(v => v.toString(16)).join(' '));

/* ---- DRUM STEPS ------------------------------------------------------------------------------------------------------------- */
pad(0); e = sstate();
check(e.toggle === 1 && e.note === kick && e.page === STEP, 'the picked pad again: DRUM STEPS (pads toggle the picked drum)', JSON.stringify(e));
pad(4); e = sstate();
check(e.events === 3 && e.dirty === 1 && e.selected === 4, 'DRUM STEPS: pad 5 puts the kick on step 5', JSON.stringify(e));
press(LEFT); e = sstate();
check(page() === STEP && e.toggle === 3 && e.note === kick, '< in DRUM STEPS: back to DRUM EDIT, the kick still picked', JSON.stringify([page(), e]));
press(LEFT);
check(page() === MENU, '< in DRUM EDIT: up to the menu\'s clip list, as before', 'page ' + page());

/* ---- SCALE: the pad modes --------------------------------------------------------------------------------------------------- */
menu(2, 7, 0);
/* tabby-v2.0: KNOB BANK + SCALE (SCALE alone is the stock scale) */
const kbScale = () => { c.sim_smk37(BUTTON, SHIFT, 1); step(4); press(SCL); c.sim_smk37(BUTTON, SHIFT, 0); step(4); };
const drumModes = []; for (let i = 0; i < 4; i++) { kbScale(); drumModes.push(sstate().toggle); }
check(drumModes.join() === '0,1,2,3', 'SCALE on a drum track: SELECT, TOGGLE, INPUT, DRUM EDIT and round', drumModes.join());
menu(2, 0, 0);
e = sstate();
const melodic = [e.toggle]; for (let i = 0; i < 3; i++) { kbScale(); melodic.push(sstate().toggle); }
check(e.track === 0 && melodic.join() === '0,1,2,0', 'a melodic track opens in SELECT; SCALE goes round three modes, never DRUM EDIT', melodic.join());

console.log(failed ? failed + ' check(s) FAILED' : 'all ' + passed + ' checks passed');
process.exit(failed ? 1 : 0);

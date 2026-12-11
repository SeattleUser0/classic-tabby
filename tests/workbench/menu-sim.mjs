// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/menu-sim.mjs — the menu (tabby-v1.8; docs/CONTROL-MAP.md 21) and the STEP fixes (21.6)
//
// Purpose
//   On the simulator wasm, through the panel alone (PATCH, K5, >, <, the keys, OCTAVE-/+, K6). What each check has to SEE:
//     PATCH let go alone opens the menu (page 23); PATCH again closes it back to the page it came from; PATCH held with
//       SEQ PLAY stops all sound as before and opens no menu
//     every main-menu line leads where CONTROL-MAP 21.2 says (TRACKS the overview, SCENES the SONG page, MIXER MIX, PADS
//       the PADS view, SETTINGS ACTIONS ...); < on that page comes back to the menu list it came from; < on the main
//       menu goes back to the page the menu was opened from
//     EDIT STEPS, the track, the clip: the STEP page opens on exactly that track and clip; an empty place makes a new
//       clip there; < from that STEP page comes back to the clip list
//     CLIPS, the track: CLIPS opens with that track selected
//     SONGS with an unsaved song: the question; < cancels (nothing changes); FX drops the changes (the stored song is
//       as it was); > saves first
//     STEP on the drum track: OCTAVE- moves the keys down an octave (the lowest key is 36, the kick), K6 pages the bar,
//       KNOB BANK + OCTAVE still shifts the clip; K5 sets the PADS TOGGLE note
//
//   Run:  /usr/bin/node tests/workbench/menu-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-03  First version.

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
put(0, 1, [[0, 42], [8, 42]]); put(0, 2, [[0, 36], [16, 38]]); put(1, 1, [[0, 60]]);
mem().set(record('FIRST SONG', [[0, 0, 1], [7, 0, 2]], [[1, 0, 0, 0, 0, 0, 0, 1]], 32), c.sim_file()); c.sim_song_record_write(0);
mem().set(record('SECOND SONG', [[0, 0, 1]], [[1]]), c.sim_file()); c.sim_song_record_write(1);
c.sim_song_select(0);

const BUTTON = 0, ENCODER = 4, KEY = 1, SHIFT = 0, FADER = 1, OCT_DOWN = 4, OCT_UP = 5, GLOBE = 10, LEFT = 2, SAVE = 3, FX = 14, SEQ = 15, PLAY = 16;
const K5 = 4, K6 = 5;
const step = (n = 1) => { for (let i = 0; i < n; i++) c.sim_render(); };
const press = (id, b = 8) => { c.sim_smk37(BUTTON, id, 1); step(b); c.sim_smk37(BUTTON, id, 0); step(6); };
const padBank = () => { c.sim_smk37(BUTTON, SHIFT, 1); step(4); c.sim_smk37(BUTTON, FADER, 1); step(8); c.sim_smk37(BUTTON, FADER, 0); step(4); c.sim_smk37(BUTTON, SHIFT, 0); step(8); };
const knob = (id, d) => { c.sim_smk37(ENCODER, id, d); step(6); };
const key = k => { c.sim_smk37(KEY, k, 100); step(8); c.sim_smk37(KEY, k, 0); step(6); };
const page = () => mem()[c.sim_state() + 1];
const trk = () => mem()[c.sim_state()];
const sstate = () => { const n = c.sim_steps_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n));
  return { page: d[0], track: d[1], place: d[2], bar: d[3], dirty: d[5], note: d[10], steps: d[11], toggle: d[13] }; };
const MENU = 23, OVERVIEW = 0, STEPS = 1, MIX = 6, ACTIONS = 12, SONG = 19, CLIPS = 20, STEP = 21, SETTING = 22;
const pick = n => { knob(K5, -80); if (n) knob(K5, n); };
const menu = (...path) => { c.sim_open(MENU); step(6); for (const n of path) { pick(n); press(SAVE); } };   /* the main menu, fresh (PATCH itself is checked above) */
step(30);

/* ---- GLOBE (tabby-v2.0, CONTROL-MAP 22.6: the menu moved from PATCH to GLOBE) ----------------------------------------------- */
check(page() === OVERVIEW, 'the overview at the start');
padBank(); check(page() === CLIPS, 'PAD BANK: CLIPS');
press(GLOBE); check(page() === MENU, 'GLOBE tapped: the menu');
press(GLOBE); check(page() === CLIPS, 'GLOBE again: back to CLIPS, where the menu was opened');
press(GLOBE); press(LEFT); check(page() === CLIPS, '< on the main menu: back to CLIPS too');
c.sim_smk37(BUTTON, GLOBE, 1); step(4); press(PLAY); c.sim_smk37(BUTTON, GLOBE, 0); step(8);
check(page() === OVERVIEW, 'GLOBE held with SEQ PLAY: stop all sound, the overview; no menu', 'page ' + page());

/* ---- every main line ------------------------------------------------------------------------------------------------------- */
const leads = [[0, OVERVIEW, 'TRACKS'], [3, SONG, 'SCENES'], [5, MIX, 'MIXER'], [9, STEPS, 'PADS'], [11, ACTIONS, 'SETTINGS']];
for (const [n, want, name] of leads) {
  menu(n); const got = page(); press(LEFT); const back = page();
  check(got === want && back === MENU, 'MENU > ' + name + ' opens its page; < comes back to the menu', JSON.stringify([got, back]));
  press(GLOBE);
}
{ menu(6); const a = page(); press(LEFT); const b = page(); press(LEFT); const c2 = page(); press(GLOBE);
  check(a === MENU && b === MENU && c2 !== MENU, 'MENU > PROJECT is a list; < up to the main menu, < again closes the menu', JSON.stringify([a, b, c2])); }
{ menu(6, 0); const p = page(); press(LEFT); check(p === 16 && page() === MENU, 'MENU > PROJECT > LOAD: the project list (page 16); < back to the PROJECT list', JSON.stringify([p, page()])); press(GLOBE); }
{ menu(6, 1); const p = page(); press(LEFT); check(p === 8 && page() === MENU, 'MENU > PROJECT > SAVE: SAVE PROJECT (page 8); < back to the list', JSON.stringify([p, page()])); press(GLOBE); }
{ menu(7, 1); const p = page(); press(LEFT); check(p === SETTING && page() === MENU, 'MENU > SONG > RENAME: CLIP SETTING (on NAME); < back', JSON.stringify([p, page()])); press(GLOBE); }
{ menu(8, 2); const p = page(); press(LEFT); check(p === 17 && page() === MENU, 'MENU > SOUND > ARP: the ARP page (17); < back', JSON.stringify([p, page()])); press(GLOBE); }
{ menu(10, 1); const p = page(); press(LEFT); check(p === STEPS && page() === MENU, 'MENU > MIDI / SYNC > MIDI TRACK; < back', JSON.stringify([p, page()])); press(GLOBE); }
{ menu(12); pick(30); const p = page(); press(SAVE); check(p === MENU && page() === MENU, 'MENU > SHORTCUTS: a list that scrolls; > does nothing there'); press(GLOBE); }

/* ---- CLIPS and EDIT STEPS, step by step ----------------------------------------------------------------------------------- */
menu(1, 7);
check(page() === CLIPS && trk() === 7, 'MENU > CLIPS > T8: CLIPS on track 8', JSON.stringify([page(), trk()]));
menu(2, 7, 0);
{ const e = sstate(); check(e.page === STEP && e.track === 7 && e.place === 0 && e.steps === 32, 'MENU > EDIT STEPS > T8 > CLIP 01: the STEP page on track 8, clip 1 (32 steps)', JSON.stringify(e)); }
press(LEFT); check(page() === MENU, '< from that STEP page: back to the clip list');
pick(4); press(SAVE);
{ const e = sstate(); check(e.page === STEP && e.track === 7 && e.place === 4 && e.steps === 16 && e.dirty === 1, 'CLIP 05 (an empty place): a new clip there, open on STEP, unsaved', JSON.stringify(e)); }

/* ---- STEP on the drum track ------------------------------------------------------------------------------------------------ */
{ const oct = () => ((c.sim_smk37_instruments() >>> 14) & 7) - 2;
  const o0 = oct(); press(OCT_DOWN); const o1 = oct(); key(0); const n1 = sstate().note;
  check(o0 === 0 && o1 === -1 && n1 === 36, 'STEP: OCTAVE- moves the keys an octave down; the lowest key is then 36, the kick', JSON.stringify([o0, o1, n1]));
  press(OCT_UP); key(0); check(oct() === 0 && sstate().note === 48, 'OCTAVE+ back; the lowest key 48');
  knob(K5, -12); check(sstate().note === 36, 'K5 sets the note too (48 - 12 = 36)', 'note ' + sstate().note); }
menu(2, 7, 0);
{ const b0 = sstate().bar; press(OCT_UP); const b1 = sstate().bar; knob(K6, 1); const b2 = sstate().bar;
  check(b0 === 0 && b1 === 0 && b2 === 1, 'on the 32-step clip OCTAVE+ no longer pages the bar; K6 does', JSON.stringify([b0, b1, b2])); press(OCT_DOWN); }

/* ---- SONGS and the unsaved question ---------------------------------------------------------------------------------------- */
const stored = song => { const r = c.sim_song_record_read(song); return r ? null : mem().slice(c.sim_file(), c.sim_file() + 4096); };
check(stored(0) !== null, 'song 1 is stored');
const before = stored(0);
menu(4, 1);
check(page() === MENU, 'MENU > SONGS > 02 with changes unsaved: a question, not the song');
press(LEFT); check(page() === MENU && (c.sim_song_status(0) & 255) === 0, '< cancels: still song 1');
pick(1); press(SAVE); press(FX);
{ const after = stored(0); const same = after && before.every((v, i) => v === after[i]);
  check(page() === SONG && (c.sim_song_status(0) & 255) === 1 && same, 'FX drops the changes: song 2 opens on SCENES; song 1 is stored as it was', JSON.stringify([page(), c.sim_song_status(0) & 255])); }
menu(2, 0, 3);   /* a change in song 2: a new clip on track 1, place 4 */
menu(4, 0); press(SAVE);
check(page() === SONG && (c.sim_song_status(0) & 255) === 0 && stored(1) !== null, '> SAVE FIRST: song 2 is saved, then song 1 opens', JSON.stringify([page(), c.sim_song_status(0) & 255]));

console.log(failed ? failed + ' check(s) FAILED' : 'all ' + passed + ' checks passed');
process.exit(failed ? 1 : 0);

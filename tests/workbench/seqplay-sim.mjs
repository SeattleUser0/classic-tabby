// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/seqplay-sim.mjs — SEQ PLAY plays what the screen shows (docs/CONTROL-MAP.md 22.4, tabby-v2.0)
//
// Purpose
//   The owner (2026-12-03): SEQ PLAY "did nothing". On the STEP page it started the song from scene 1, so a clip that no
//   scene uses stayed silent; on most other pages it started the stock pattern transport, which is empty in Tabby.
//   Checked on the simulator wasm, every action a panel event:
//     1. on a page that is not a song page (OVERVIEW, the mixer): SEQ PLAY starts the song (its notes sound, no stock
//        Continue 0xFB goes out); pressed again it stops;
//     2. on the STEP page of a clip no scene uses (track 2, place 3: pitch 50): SEQ PLAY starts the song with that clip
//        looping on its track; pressed again it stops.
//   The song is the one of steps-sim.mjs.
//
//   Run:  /usr/bin/node tests/workbench/seqplay-sim.mjs build/web/simulator.wasm   (make workbench-test)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-04  Initial version.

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
  if (cond) { passed++; console.log('ok   ' + what); }
  else { failed++; console.log('FAIL ' + what + (detail === undefined ? '' : ' — ' + detail)); }
}
const TEMPO = 120, BAR = Math.ceil(16 * 480 * 11025 / (TEMPO * 1024));   /* render blocks in one bar (steps-sim's blockOf) */

/* ---- the song (steps-sim.mjs): T1 place 1 = block 1 (42), place 2 = block 5 (44); T2 place 1 = block 2 (36, 38),
 * place 3 = block 6 (50, in no scene); scene 1 = T1 place 1 + T2 place 1, scene 2 = T1 place 2 + T2 place 1 ---------- */
const blocks = { 1: [[0, 42], [4, 42], [8, 42], [12, 42]], 5: [[0, 44], [8, 44]], 2: [[0, 36], [8, 38]], 6: [[0, 50], [16, 50], [32, 50], [48, 50]] };
function encodeBlock(notes) {
  const steps = Array.from({ length: 64 }, () => []);
  for (const [s, p] of notes) steps[s].push(TN.encode({ pitch: p, velocity: 100, retrigger: false, offset: 0, length: 240 }));
  const out = []; for (const list of steps) { out.push(list.length); for (const n of list) out.push(...n); }
  return Uint8Array.from(out);
}
function record() {
  const f = new Uint8Array(4096).fill(0xff); f.fill(0, 0, 2632); f[2626] = 1;
  f.set([0x46, 0x4d, 0x31, 0x47], 0); f[20] = 3; f.set(Array.from('SEQPLAY SIM ', ch => ch.charCodeAt(0)), 24);
  f[37] = 1; f[38] = TEMPO; f[40] = 2; f[42] = 0; f[43] = 0;
  f[48] = 10; f[49] = 2;
  const clip = (t, place, id) => { f[64 + 2 * (64 * t + place)] = id & 255; f[65 + 2 * (64 * t + place)] = id >> 8; };
  clip(0, 0, 1); clip(0, 1, 5); clip(1, 0, 2); clip(1, 2, 6);
  const scene = (i, clips) => { const at = 1088 + 12 * i; clips.forEach((p, t) => { f[at + t] = p; }); f[at + 8] = 1; f[at + 9] = 0; f[at + 10] = 16; f[at + 11] = 0; };
  scene(0, [1, 1]); scene(1, [2, 1]);
  return f;
}

/* ---- the simulator ----------------------------------------------------------------------- */
const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports;
c._initialize(); c.sim_boot(1);
const mem = () => new Uint8Array(c.memory.buffer);
for (const [id, notes] of Object.entries(blocks)) { const b = encodeBlock(notes); mem().set(b, c.sim_file()); check(c.sim_block_write2(0, Number(id), 1, b.length) === 0, 'block ' + id + ' stored'); }
mem().set(record(), c.sim_file());
check(c.sim_song_record_write(0) === 0 && c.sim_song_load(0) === 0, 'the song (record version 3) is written and loaded');

const BUTTON = 0, PLAY = 16;
let log = [], block = 0;
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, port = w >>> 8, d = mem().subarray(c.sim_file(), c.sim_file() + n);
  if (port === 0 && d[0] !== 0xf8) log.push([d[0], n > 1 ? d[1] : 0, n > 2 ? d[2] : 0, block]); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); block++; } };
const press = (id, blocks = 8) => { c.sim_smk37(BUTTON, id, 1); step(blocks); c.sim_smk37(BUTTON, id, 0); step(4); };
const playing = () => ((c.sim_song_status(0) >>> 8) & 255) !== 0;
const ons = pitch => log.filter(m => (m[0] & 0xf0) === 0x90 && m[2] && m[1] === pitch).length;
const sent = status => log.filter(m => m[0] === status).length;
c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
step(20);

/* ---- 1. pages that are not song pages ----------------------------------------------------- */
for (const [target, name] of [[0, 'OVERVIEW'], [6, 'the mixer']]) {
  check(c.sim_open(target) === 0 && !playing(), name + ' is open, the song stopped');
  log = []; press(PLAY); step(BAR);
  check(playing(), 'SEQ PLAY on ' + name + ' starts the song');
  check(ons(42) + ons(44) >= 3 && ons(36) >= 1, 'the song sounds (' + (ons(42) + ons(44)) + ' notes of track 1, ' + ons(36) + ' of track 2)');
  check(sent(0xfb) === 0, 'no stock Continue (0xFB) goes out', sent(0xfb));
  press(PLAY); step(20);
  check(!playing(), 'SEQ PLAY on ' + name + ' again stops it');
}

/* ---- 2. the STEP page of a clip that no scene uses ----------------------------------------- */
check(c.sim_edit(3, 1, 2) === 0, 'the STEP page opens on track 2, place 3 (in no scene)');
log = []; press(PLAY); step(Math.ceil(2.2 * BAR));   /* a little over two bars */
check(playing(), 'SEQ PLAY on the STEP page starts the song');
check(ons(50) >= 2, 'the edited clip loops on track 2: its pitch 50 sounds (' + ons(50) + ' times; before tabby-v2.0: never)');
check(ons(36) === 0, 'track 2 plays the edited clip, not the scene\'s clip (pitch 36: ' + ons(36) + ')');
check(ons(42) > 0, 'track 1 follows the scenes (' + ons(42) + ' notes)');
press(PLAY); step(20);
check(!playing(), 'SEQ PLAY again stops it');
c.sim_edit(2, 0, 0);

console.log((failed ? 'FAIL' : 'PASS') + ' SEQ PLAY: ' + passed + ' of ' + (passed + failed) + ' checks passed');
process.exit(failed ? 1 : 0);

// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/end-sim.mjs — what follows the last scene (tabby-v1.8; the owner's question of 2026-12-03)
//
// Purpose
//   The guide, the Help and docs/CONTROL-MAP.md said this in different words. What the firmware does, seen on the
//   simulator wasm with one song of two scenes of one bar each, written three ways:
//     the last scene THEN NEXT, the song's loop on (every song made with NEW SONG): scene 1 follows scene 2, for ever
//     the last scene THEN NEXT, the song's loop off (a file imported without Loop the song): after scene 2 the song
//       stops by itself and sends MIDI Stop once
//     the last scene THEN STAY (every scene stored on the panel): scene 2 repeats until another scene is recalled
//
//   Run:  /usr/bin/node tests/workbench/end-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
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
function record(loop, lastStays) {
  const f = new Uint8Array(4096).fill(0xff); f.fill(0, 0, 2632); f[2626] = 1;
  f.set([0x46, 0x4d, 0x31, 0x47], 0); f[20] = 3; f.set(Array.from('END SIM     ', ch => ch.charCodeAt(0)), 24);
  f[37] = loop ? 1 : 0; f[38] = 120; f[40] = 2; f[42] = 0; f[43] = 0; f[48] = 10; f[49] = 2;
  f[64] = 1; f[66] = 2;                                             /* track 1: clip 1 = block 1, clip 2 = block 2 */
  [[1], [2]].forEach((cl, i) => { const at = 1088 + 12 * i; f[at] = cl[0]; f[at + 8] = 1; f[at + 9] = i === 1 && lastStays ? 1 : 0; f[at + 10] = 16; f[at + 11] = 0; });
  return f;
}
function run(loop, lastStays, bars) {
  const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports;
  c._initialize(); c.sim_boot(1);
  const mem = () => new Uint8Array(c.memory.buffer);
  for (const [id, notes] of [[1, [[0, 60]]], [2, [[0, 72]]]]) { const b = encodeBlock(notes); mem().set(b, c.sim_file()); c.sim_block_write2(0, id, 1, b.length); }
  mem().set(record(loop, lastStays), c.sim_file());
  if (c.sim_song_record_write(0) || c.sim_song_load(0)) return null;
  c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
  const heard = []; let stops = 0;
  const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, port = w >>> 8, d = mem().subarray(c.sim_file(), c.sim_file() + n);
    if (port !== 0) continue; if (d[0] === 0xfc) stops++; if ((d[0] & 0xf0) === 0x90 && d[2]) heard.push(d[1]); } };
  for (let i = 0; i < 30; i++) { c.sim_render(); drain(); }
  const step = n => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); } };
  const press = id => { c.sim_smk37(0, id, 1); step(8); c.sim_smk37(0, id, 0); step(4); };
  press(11); step(10); press(16);                                   /* CLIPS, SEQ PLAY: as on the panel */
  step(Math.round(bars * 689) + 100);                              /* a bar of 16 steps at 120 BPM is 689 blocks */
  const w = c.sim_song_status(0) >>> 0;
  return { heard: heard.join(' '), stops, playing: (w >>> 8) & 255, row: (w >>> 16) & 255 };
}
{ const r = run(true, false, 6.5);
  check(r && r.heard === '60 72 60 72 60 72 60' && r.playing === 1 && r.stops === 0, 'THEN NEXT on the last scene, the song\'s loop on (as NEW SONG makes it): scene 1 follows scene 2, the song plays on', JSON.stringify(r)); }
{ const r = run(false, false, 6.5);
  check(r && r.heard === '60 72' && r.playing === 0 && r.stops === 1, 'THEN NEXT on the last scene, the song\'s loop off: after scene 2 the song stops by itself, MIDI Stop once', JSON.stringify(r)); }
{ const r = run(true, true, 6.5);
  check(r && r.heard === '60 72 72 72 72 72 72' && r.playing === 1 && r.row === 1 && r.stops === 0, 'THEN STAY on the last scene (as every scene stored on the panel): scene 2 repeats', JSON.stringify(r)); }
{ const r = run(false, true, 6.5);
  check(r && r.heard === '60 72 72 72 72 72 72' && r.playing === 1 && r.stops === 0, 'THEN STAY wins over the song\'s loop off: scene 2 repeats, the song does not end', JSON.stringify(r)); }
console.log(failed ? failed + ' check(s) FAILED' : 'all ' + passed + ' checks passed');
process.exit(failed ? 1 : 0);

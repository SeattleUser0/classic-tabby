// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/padbank-sim.mjs — PAD BANK and the TRANSPORT pad bank (docs/CONTROL-MAP.md 22.3, tabby-v2.0)
//
// Purpose
//   On the simulator wasm, every action a panel event:
//     1. KNOB BANK + FADER BANK goes CLIPS, SCENES, TRANSPORT and back to the page it started from; FADER BANK alone
//        does not change the page;
//     2. TRANSPORT: an upper pad selects the track; the lower pads as printed: play, stop, scene after (queued while
//        playing, landing on the next scene), bank +/-, record (SEQ REC as on CLIPS: the track's clip opens for the
//        take); no pad plays a note; < goes back.
//   The song is the one of steps-sim.mjs.
//
//   Run:  /usr/bin/node tests/workbench/padbank-sim.mjs build/web/simulator.wasm   (make workbench-test)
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
const TEMPO = 120, BAR = Math.ceil(16 * 480 * 11025 / (TEMPO * 1024));

/* ---- the song (steps-sim.mjs) ------------------------------------------------------------- */
const blocks = { 1: [[0, 42], [4, 42], [8, 42], [12, 42]], 5: [[0, 44], [8, 44]], 2: [[0, 36], [8, 38]], 6: [[0, 50], [16, 50], [32, 50], [48, 50]] };
function encodeBlock(notes) {
  const steps = Array.from({ length: 64 }, () => []);
  for (const [s, p] of notes) steps[s].push(TN.encode({ pitch: p, velocity: 100, retrigger: false, offset: 0, length: 240 }));
  const out = []; for (const list of steps) { out.push(list.length); for (const n of list) out.push(...n); }
  return Uint8Array.from(out);
}
function record() {
  const f = new Uint8Array(4096).fill(0xff); f.fill(0, 0, 2632); f[2626] = 1;
  f.set([0x46, 0x4d, 0x31, 0x47], 0); f[20] = 3; f.set(Array.from('PADBANK SIM ', ch => ch.charCodeAt(0)), 24);
  f[37] = 1; f[38] = TEMPO; f[40] = 2; f[42] = 0; f[43] = 0;
  f[48] = 10; f[49] = 2;
  const clip = (t, place, id) => { f[64 + 2 * (64 * t + place)] = id & 255; f[65 + 2 * (64 * t + place)] = id >> 8; };
  clip(0, 0, 1); clip(0, 1, 5); clip(1, 0, 2); clip(1, 2, 6);
  const scene = (i, clips) => { const at = 1088 + 12 * i; clips.forEach((p, t) => { f[at + t] = p; }); f[at + 8] = 1; f[at + 9] = 0; f[at + 10] = 16; f[at + 11] = 0; };
  scene(0, [1, 1]); scene(1, [2, 1]);
  return f;
}

const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports;
c._initialize(); c.sim_boot(1);
const mem = () => new Uint8Array(c.memory.buffer);
for (const [id, notes] of Object.entries(blocks)) { const b = encodeBlock(notes); mem().set(b, c.sim_file()); c.sim_block_write2(0, Number(id), 1, b.length); }
mem().set(record(), c.sim_file());
check(c.sim_song_record_write(0) === 0 && c.sim_song_load(0) === 0, 'the song is written and loaded');

const BUTTON = 0, PAD = 3, KB = 0, FB = 1, LEFT = 2, PLAY = 16;
let log = [], block = 0;
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, port = w >>> 8, d = mem().subarray(c.sim_file(), c.sim_file() + n);
  if (port === 0 && d[0] !== 0xf8) log.push([d[0], n > 1 ? d[1] : 0, n > 2 ? d[2] : 0, block]); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); block++; } };
const press = (id, blocks = 8) => { c.sim_smk37(BUTTON, id, 1); step(blocks); c.sim_smk37(BUTTON, id, 0); step(4); };
const pad = (i, blocks = 8) => { c.sim_smk37(PAD, i, 100); step(blocks); c.sim_smk37(PAD, i, 0); step(4); };
const padBank = () => { c.sim_smk37(BUTTON, KB, 1); step(4); press(FB); c.sim_smk37(BUTTON, KB, 0); step(4); };
const state = () => { const n = c.sim_clips_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n)); return { page: d[0], track: d[1], bank: d[2] }; };
const playing = () => ((c.sim_song_status(0) >>> 8) & 255) !== 0;
const row = () => (c.sim_song_status(0) >>> 16) & 255;
const noteOns = () => log.filter(m => (m[0] & 0xf0) === 0x90 && m[2]).length;
c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
step(20);

/* ---- 1. PAD BANK ------------------------------------------------------------------------- */
check(c.sim_open(0) === 0 && state().page === 0, 'OVERVIEW is open');
press(FB);
check(state().page === 0, 'FADER BANK alone: the page stays (it switches the faders)');
const pages = []; for (let k = 0; k < 4; k++) { padBank(); pages.push(state().page); }
check(pages.join(' ') === '20 19 24 0', 'KNOB BANK + FADER BANK: CLIPS (20), SCENES (19), TRANSPORT (24), back to OVERVIEW (0)', pages.join(' '));
c.sim_open(6); padBank(); padBank(); padBank(); padBank();
check(state().page === 6, 'started from the mixer, the fourth press goes back to the mixer', state().page);

/* ---- 2. TRANSPORT ------------------------------------------------------------------------- */
c.sim_open(24);
check(state().page === 24, 'TRANSPORT opens (page 24)');
log = []; pad(1);
check(state().track === 1, 'upper pad 2 selects track 2', state().track);
check(noteOns() === 0, 'a pad on TRANSPORT plays no note', noteOns());
pad(14); check(state().bank === 1, 'pad 15 (▷): the CLIPS bank 17-32', state().bank);
pad(13); check(state().bank === 0, 'pad 14 (◁): back to 1-16', state().bank);
pad(8); step(40);
check(playing(), 'pad 9 (▶) starts the song');
pad(8); step(20);
check(playing(), 'pad 9 again: it keeps playing (▶ does not stop)');
check(row() === 0, 'the song is in scene 1', row());
pad(12); step(Math.ceil(1.2 * BAR));
check(row() === 1, 'pad 13 (⏩): the next scene, queued, lands on scene 2', row());
pad(10); step(20);
const n = c.sim_steps_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n));
check(d[1] === 1 && d[2] === 0, 'pad 11 (●) while playing: SEQ REC as on CLIPS: the clip track 2 plays is open for the take', 'track ' + d[1] + ' place ' + d[2]);
pad(10); step(20);
pad(9); step(20);
check(!playing(), 'pad 10 (⏸) stops the song');
c.sim_edit(2, 0, 0);
press(LEFT);
check(state().page === 6, '< on TRANSPORT goes back to the page PAD BANK started from (the mixer)', state().page);

console.log((failed ? 'FAIL' : 'PASS') + ' PAD BANK: ' + passed + ' of ' + (passed + failed) + ' checks passed');
process.exit(failed ? 1 : 0);

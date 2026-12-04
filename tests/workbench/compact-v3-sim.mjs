// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/compact-v3-sim.mjs — compaction keeps every clip of a song stored as scenes (record version 3)
//
// Purpose
//   2026-12-03 (tabby-v1.8 candidate 1): after the device run, song 1 (made on the panel: one empty scene, a clip on a
//   track other than track 1) had lost its clip: the block was gone from the song's directory. The liveness scan that
//   compaction uses (scan_live, app/song_storage.c) read every record's rows at offset 64, but in a version-3 record
//   offset 64 is the clip table (8 tracks x 64 places), so only the first rows x 10 entries (track 1's first clips) were
//   kept and every other clip was garbage to compaction.
//   Checks: a version-3 song with clips on tracks 1, 2 and 8, one of them in no scene, and a version-2 song beside it;
//   COMPACT (command 26 {2}, as ACTIONS > COMPACT); every block of both songs still reads back, byte for byte.
//
//   Run:  /usr/bin/node tests/workbench/compact-v3-sim.mjs [build/web-diag/simulator.wasm]
//
// Version: 0.1 (2026-12-03)

import '../../scripts/oc_guard.mjs';   // OC-GUARD: the Orange Cat soak rule, before anything else
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const diagPath = process.argv[2] || join(root, 'build/web-diag/simulator.wasm');

Object.defineProperty(globalThis, 'navigator', { value: { userAgent: 'node', requestMIDIAccess: () => Promise.reject(new Error('no midi')) }, configurable: true });
globalThis.window = globalThis;
globalThis.document = { addEventListener() {}, querySelector() { return null; }, getElementById() { return null; } };
globalThis.location = { search: '' };
(0, eval)(readFileSync(join(root, 'web/timed-note/timed-note.js'), 'utf8'));
(0, eval)(readFileSync(join(root, 'sdk/WebUpdate.js'), 'utf8'));
const W = globalThis.FM1Web;

let failed = 0, passed = 0;
function check(cond, what, detail) {
  if (cond) { passed++; console.log('ok   ' + what); }
  else { failed++; console.log('FAIL ' + what + (detail === undefined ? '' : ' — ' + detail)); }
}
async function refused(promise, what, pattern) {
  try { await promise; check(false, what, 'not refused'); }
  catch (error) { check(!pattern || pattern.test(error.message), what, error.message); }
}

/* ---- a simulator instance and a MIDI link into it ------------------------------------------ */
function simulator(path, flash) {
  const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(path)), {}).exports;
  c._initialize();
  if (flash) { new Uint8Array(c.memory.buffer, c.sim_flash(), c.sim_flash_size()).set(flash); c.sim_boot(0); }
  else c.sim_boot(1);
  c.sim_midi_capture(1);
  for (let i = 0; i < 50; i++) c.sim_render();   // the project restore at boot runs in the control poll
  return c;
}
class SimLink {
  constructor(c) { this.c = c; this.queue = []; this.lost = false; this.closed = false; }
  mem() { return new Uint8Array(this.c.memory.buffer); }
  pump() {
    for (;;) {
      const w = this.c.sim_midi_output() >>> 0; if (!w) break;
      const n = w & 255, port = w >>> 8, d = this.mem().slice(this.c.sim_file(), this.c.sim_file() + n);
      if (port !== 1 || d[0] !== 0xf0) continue;
      const r = W.demoParse(d); if (r) this.queue.push(r);
    }
  }
  send(frame) { this.mem().set(frame, this.c.sim_file()); if (this.c.sim_midi(frame.length) !== 0) throw new Error('sim_midi refused'); }
  async read(ms) {
    const blocks = Math.max(1, Math.ceil(ms / 2.9));
    for (let i = 0; i < blocks; i++) { this.pump(); if (this.queue.length) return this.queue.shift(); this.c.sim_render(); }
    this.pump(); return this.queue.shift() || null;
  }
  async close() { this.closed = true; }
}
async function library(c) {
  const lib = new W.Library(null);
  lib.link = new SimLink(c);
  const info = await lib.query(0);
  lib.projectBytes = info[3] | info[4] << 8;
  await lib.extensions();
  return lib;
}
/* sim_boot clears the MIDI capture switch: every reboot turns it on again. */
function reboot(c, clear) { c.sim_boot(clear); c.sim_midi_capture(1); for (let i = 0; i < 100; i++) c.sim_render(); }
const settle = (c, ms = 2000) => { for (let i = 0; i < ms / 2.9; i++) c.sim_render(); };   // the device stores settings 1.5 s after a change
const flashImage = c => new Uint8Array(c.memory.buffer, c.sim_flash(), c.sim_flash_size()).slice();


function steps(seed) {
  return Array.from({ length: 64 }, (_, s) => ({ probability: 0, alt: false,
    notes: s % 4 === 0 ? [{ pitch: 36 + (seed + s) % 40, velocity: 100, retrigger: false, offset: 0, length: 240 }] : [] }));
}
function song(name, ids) {
  const s = W.songEmpty(); s.name = name; s.tempo = 0;
  s.rows = ids.map(row => ({ block: row, repeat: 1, loopHere: false, steps: 64 }));
  s.events = [];
  return W.songRecordBuild(s);
}
{
  const c = simulator(diagPath);
  const lib = await library(c);
  check(lib.tabbyFlags & 16, 'the simulator takes songs stored as scenes (flag bit 4)');
  /* song 1: one scene that plays nothing; clips on track 1 (place 1), track 2 (places 1, 2) and track 8 (place 1) */
  const sc = W.songRecordParse(song('PANEL SONG', [[0, 0, 0, 0, 0, 0, 0, 0]]));
  sc.version = 3; sc.clips = [[5], [6, 7], [], [], [], [], [], [8]];
  const blocks1 = new Map([[5, W.songPayloadBuild(steps(1))], [6, W.songPayloadBuild(steps(2))], [7, W.songPayloadBuild(steps(3))], [8, W.songPayloadBuild(steps(4))]]);
  await lib.songWrite(0, W.songRecordBuild(sc), blocks1);
  /* song 2: rows (version 2), and garbage beside it: written twice, so the first copy's blocks are reclaimable */
  const blocks2 = new Map([[1, W.songPayloadBuild(steps(9))]]);
  await lib.songWrite(1, song('ROWS SONG', [[1, 0, 0, 0, 0, 0, 0, 0]]), blocks2);
  await lib.songWrite(1, song('ROWS SONG', [[1, 0, 0, 0, 0, 0, 0, 0]]), blocks2);
  settle(c);
  const before = await lib.songRead(0);
  check(before && before.blocks.size === 4, 'song 1 reads back with its 4 clips before compaction', before && before.blocks.size);
  check((await lib.query(26, [2])).length === 0, 'COMPACT starts');
  for (let i = 0; i < 2000; i++) c.sim_render();
  check((await lib.query(26))[4] === 1, 'song storage is READY again after the compaction');
  let after = null, why = '';
  try { after = await lib.songRead(0); } catch (e) { why = e.message + ' (code ' + e.deviceCode + ')'; }
  check(after && after.blocks.size === 4, 'song 1 still has all 4 clips after compaction (tracks 1, 2, 2, 8)', why || (after && after.blocks.size));
  if (after) for (const [id, b] of blocks1) check(after.blocks.get(id) && Buffer.compare(Buffer.from(after.blocks.get(id)), Buffer.from(b)) === 0, 'clip block ' + id + ' is unchanged');
  const two = await lib.songRead(1);
  check(two && two.blocks.size === 1, 'song 2 (rows) keeps its block');
}
console.log((failed ? 'FAIL' : 'PASS') + ' compaction and songs stored as scenes: ' + passed + ' of ' + (passed + failed) + ' checks passed');
process.exit(failed ? 1 : 0);

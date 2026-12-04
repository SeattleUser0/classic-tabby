// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/globekeys-sim.mjs — GLOBE held + a key: CHN, PRE, SC, RESET (docs/CONTROL-MAP.md 22.2, tabby-v2.0)
//
// Purpose
//   On the simulator wasm, every action a panel event: CHN 1, 10 and 16 set track 1's MIDI out channel; SC and RESET
//   change nothing; PRE with an unsaved project does not load at the first press, the same key again loads it (the
//   saved level is back); PRE of an empty slot changes nothing; no key held with GLOBE plays a note; GLOBE let go
//   after a key does not open the mixer; without GLOBE the key plays.
//
//   Run:  /usr/bin/node tests/workbench/globekeys-sim.mjs build/web/simulator.wasm   (make workbench-test)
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

let failed = 0, passed = 0;
function check(cond, what, detail) {
  if (cond) { passed++; console.log('ok   ' + what); }
  else { failed++; console.log('FAIL ' + what + (detail === undefined ? '' : ' — ' + detail)); }
}

const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports;
c._initialize(); c.sim_boot(1);
const mem = () => new Uint8Array(c.memory.buffer);
const BUTTON = 0, KEY = 1, GLOBE = 10;
let log = [];
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, port = w >>> 8, d = mem().subarray(c.sim_file(), c.sim_file() + n); if (port === 0 && d[0] !== 0xf8) log.push([d[0], n > 1 ? d[1] : 0, n > 2 ? d[2] : 0]); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); } };
const key = id => { c.sim_smk37(KEY, id, 100); step(6); c.sim_smk37(KEY, id, 0); step(6); };
const withGlobe = ids => { c.sim_smk37(BUTTON, GLOBE, 1); step(4); for (const id of ids) key(id); c.sim_smk37(BUTTON, GLOBE, 0); step(8); };
const out = () => c.sim_midi_setting(0, 1);
const noteOns = () => log.filter(m => (m[0] & 0xf0) === 0x90 && m[2]).length;
const page = () => { c.sim_state(); return mem()[c.sim_state()]; };
c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
c.sim_open(0); step(20);

log = [];
withGlobe([9]); check(out() === 9, 'GLOBE + CHN 10 (key 10): track 1 sends on channel 10', out() + 1);
withGlobe([0]); check(out() === 0, 'GLOBE + CHN 1 (key 1): channel 1', out() + 1);
withGlobe([15]); check(out() === 15, 'GLOBE + CHN 16 (key 16): channel 16', out() + 1);
withGlobe([24, 30, 35, 36]); check(out() === 15, 'SC C, SC F#, SC B and RESET change nothing');
check(noteOns() === 0, 'no key pressed with GLOBE held played a note', noteOns());
check(page() === 0, 'GLOBE let go after a key: still OVERVIEW, not the mixer', page());
/* PRE: project 1 is saved with > twice (the MIDI channels are device settings, not the project's); K1 then changes
 * track 1's level, which is the project's, so the project is unsaved */
const press = id => { c.sim_smk37(BUTTON, id, 1); step(8); c.sim_smk37(BUTTON, id, 0); step(8); };
const level = () => mem()[c.sim_state() + 8 + 2];
press(3); press(3); step(2000);
const saved = level();
c.sim_smk37(4, 0, 5); step(40);
check(c.sim_project_dirty() && level() !== saved, 'K1 changed track 1\'s level: the project is unsaved', saved + ' -> ' + level());
const changed = level();
withGlobe([16]); check(level() === changed, 'PRE 1 with the project unsaved: not loaded at the first press', level());
withGlobe([16]); check(level() === saved && !c.sim_project_dirty(), 'PRE 1 again within 3 s: project 1 loaded (the saved level is back)', level());
withGlobe([17]); check(level() === saved, 'PRE 2, an empty slot: nothing changes', level());
log = []; key(12);
check(noteOns() === 1, 'without GLOBE the key plays its note', noteOns());

console.log((failed ? 'FAIL' : 'PASS') + ' GLOBE keys: ' + passed + ' of ' + (passed + failed) + ' checks passed');
process.exit(failed ? 1 : 0);

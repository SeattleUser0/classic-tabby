// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/arpkeys-sim.mjs — ARP held + a key: the label strip above the keys (docs/CONTROL-MAP.md 22.2, tabby-v2.0)
//
// Purpose
//   On the simulator wasm, every action a panel event (ARP held, a key pressed and let go, ARP let go):
//   DOWN, RAND, UP set the direction; OCT+ steps the range round 1 to 4 octaves; LATCH switches hold; GATE+ / GATE-
//   step the gate; SWING+ adds 5 %; the rates 1/4, 1/8, 1/16, 1/32 set the rate; EXCL and the triplet rates change
//   nothing (NOT IN TABBY YET); no key held with ARP plays a note; ARP let go after a key is not a tap (ARP stays off);
//   without ARP the same key plays its note.
//
//   Run:  /usr/bin/node tests/workbench/arpkeys-sim.mjs build/web/simulator.wasm   (make workbench-test)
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
const BUTTON = 0, KEY = 1, ARP = 6;
let log = [];
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255, port = w >>> 8, d = mem().subarray(c.sim_file(), c.sim_file() + n); if (port === 0 && d[0] !== 0xf8) log.push([d[0], n > 1 ? d[1] : 0, n > 2 ? d[2] : 0]); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); } };
const key = id => { c.sim_smk37(KEY, id, 100); step(6); c.sim_smk37(KEY, id, 0); step(6); };
const withArp = ids => { c.sim_smk37(BUTTON, ARP, 1); step(4); for (const id of ids) key(id); c.sim_smk37(BUTTON, ARP, 0); step(8); };
const arp = () => { const a = c.sim_arp(0) >>> 0; return { on: (a >> 8) & 1, rate: (a >> 9) & 3, mode: (a >> 11) & 3, oct: (a >> 13) & 3, gate: (a >> 15) & 3, swing: (a >> 17) & 63, hold: (a >> 23) & 1 }; };
const noteOns = () => log.filter(m => (m[0] & 0xf0) === 0x90 && m[2]).length;
c.sim_midi_drain(1); c.sim_midi_capture(1); for (;;) if (!(c.sim_midi_output() >>> 0)) break;
c.sim_open(0); step(20);

const a0 = arp();
check(!a0.on, 'track 1: ARP off at the start');
log = [];
withArp([1]); check(arp().mode === 1, 'ARP + DOWN (key 2): direction DOWN', arp().mode);
withArp([4]); check(arp().mode === 3, 'ARP + RAND (key 5): direction RANDOM', arp().mode);
withArp([2]); check(arp().mode === 2, 'ARP + INCL (key 3): direction UP-DN', arp().mode);
withArp([0]); check(arp().mode === 0, 'ARP + UP (key 1): direction UP', arp().mode);
const oct = arp().oct; withArp([7]); check(arp().oct === (oct + 1) % 4, 'ARP + OCT+ (key 8): one octave more of range', oct + ' -> ' + arp().oct);
withArp([7, 7, 7]); check(arp().oct === oct, 'OCT+ goes round: four presses back to the start', arp().oct);
const hold = arp().hold; withArp([8]); check(arp().hold === 1 - hold, 'ARP + LATCH (key 9): hold switched', arp().hold);
withArp([8]); check(arp().hold === hold, 'LATCH again: back', arp().hold);
const gate = arp().gate; withArp([10]); const g1 = arp().gate; withArp([9]);
check(g1 === Math.max(0, gate - 1) && arp().gate === Math.min(3, g1 + 1), 'ARP + GATE- / GATE+ (keys 11, 10) step the gate', gate + ' ' + g1 + ' ' + arp().gate);
const sw = arp().swing; withArp([12]); check(arp().swing === Math.min(50, sw + 5), 'ARP + SWING+ (key 13): 5 % more swing', sw + ' -> ' + arp().swing);
withArp([13]); check(arp().swing === sw, 'ARP + SWING- (key 14): back', arp().swing);
const rates = [[24, 0], [26, 1], [28, 2], [30, 3]];
for (const [k, r] of rates) { withArp([k]); check(arp().rate === r, 'ARP + key ' + (k + 1) + ': rate ' + ['1/4', '1/8', '1/16', '1/32'][r], arp().rate); }
const before = JSON.stringify(arp()); withArp([3, 25, 27, 29, 31]);
check(JSON.stringify(arp()) === before, 'EXCL and the triplet rates change nothing (NOT IN TABBY YET)');
check(noteOns() === 0, 'no key pressed with ARP held played a note', noteOns());
check(!arp().on, 'ARP let go after a key is not a tap: the arpeggiator stays off');
log = []; key(12);
check(noteOns() === 1, 'without ARP the key plays its note', noteOns());

console.log((failed ? 'FAIL' : 'PASS') + ' ARP keys: ' + passed + ' of ' + (passed + failed) + ' checks passed');
process.exit(failed ? 1 : 0);

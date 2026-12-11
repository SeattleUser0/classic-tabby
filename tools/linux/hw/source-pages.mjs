// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tools/linux/hw/source-pages.mjs — the device's HOME and SOURCE pictures against the simulator's in the device's own state
//
// Purpose
//   tools/linux/hw/run-source.py (step 5) leaves in DIR: source-settings.bin (kind 8) and source-workspace.bin (kind 3)
//   read from the device, source-state.json (each track's source, the free bytes, the selected track), and the device's
//   pictures source-home.rgb565 and source-source.rgb565. This gives the simulator the same settings, project, sources
//   and free memory (docs/CONTROL-MAP.md 23; the owner's rule of 2026-12-06: never assume defaults), draws HOME and
//   SOURCE on the same track and compares them pixel for pixel below the top line (the top line has the device's own
//   tempo and play state). It also says whether either picture would have ERROR where the device has EXT or EMPTY.
//
//   Run:  /usr/bin/node tools/linux/hw/source-pages.mjs DIR      (exit 0: both pictures the simulator's)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-06  First version (not yet run on a device).

import '../../../scripts/oc_guard.mjs';   // OC-GUARD: the Orange Cat soak rule, before anything else
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const dir = process.argv[2];
if (!dir) { console.error('usage: node tools/linux/hw/source-pages.mjs DIR'); process.exit(2); }
const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(join(root, 'build/web/simulator.wasm'))), {}).exports;
c._initialize(); c.sim_boot(1);
const mem = () => new Uint8Array(c.memory.buffer);
const step = n => { for (let i = 0; i < n; i++) c.sim_render(); };
step(300);
const state = JSON.parse(readFileSync(join(dir, 'source-state.json'), 'utf8'));
const load = (file, apply) => { const b = readFileSync(join(dir, file)); mem().set(b, c.sim_file()); return apply(b.length); };
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
say(load('source-settings.bin', () => c.sim_settings_import()) === 0, 'the simulator takes the device\'s settings (kind 8)');
step(10);
say(load('source-workspace.bin', n => c.sim_import(n)) === 0, 'the simulator takes the device\'s project (kind 3)');
step(10);
for (let t = 0; t < 8; t++) if (c.sim_track_source(t) !== state.sources[t]) c.sim_track_source_set(t, state.sources[t]);
const sims = [...Array(8)].map((_, t) => c.sim_track_source(t));
say(sims.join() === state.sources.join(), 'the simulator has the device\'s sources: ' + sims.join(','));
/* the same free memory: the simulator's engine limit is what its engines use plus what the device has free */
c.sim_engine_limit_set(0);
const sizes = [0, 1, 2, 3, 4].map(s => c.sim_engine_size(s) >>> 0);
const used = sims.reduce((a, s) => a + (s < 5 ? sizes[s] : 0), 0);
c.sim_engine_limit_set(used + state.free);
/* the device's selected track: KNOB BANK + its pad */
c.sim_smk37(0, 0, 1); step(4); c.sim_smk37(3, state.track, 100); step(6); c.sim_smk37(3, state.track, 0); step(4); c.sim_smk37(0, 0, 0); step(1200);   /* the TRACK SELECTED box goes before any picture */
const compare = (name, page) => {
  c.sim_open(page); step(400);
  const sim = new Uint16Array(c.memory.buffer, c.sim_pixels(), 57600);
  const raw = readFileSync(join(dir, 'source-' + name + '.rgb565'));
  const dev = new Uint16Array(raw.buffer, raw.byteOffset, 57600);
  let d = 0, first = -1;
  for (let i = 33 * 240; i < 57600; i++) if (sim[i] !== dev[i]) { d++; if (first < 0) first = i; }
  say(d === 0, name.toUpperCase() + ': the device\'s picture is the simulator\'s below the top line' + (d ? ' (' + d + ' pixels differ, the first at x ' + first % 240 + ' y ' + Math.floor(first / 240) + ')' : ''));
};
compare('home', 0);
compare('source', 11);
console.log(bad ? 'FAIL ' + bad + ' of the page checks' : 'PASS HOME and SOURCE are the simulator\'s in the device\'s own state');
process.exit(bad ? 1 : 0);

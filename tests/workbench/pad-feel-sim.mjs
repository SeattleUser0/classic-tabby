// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/pad-feel-sim.mjs — PAD THRESHOLD, PAD SENSITIVITY, PAD CURVE, FIXED VELOCITY (tabby-v1.8)
//
// Purpose
//   docs/CONTROL-MAP.md 20.14 on the simulator wasm. What each check has to SEE:
//     the defaults give, for every peak from 1 to 1023, exactly the velocity of the stock table as tabby-v1.7 turned it
//       into MIDI ((table * 127 + 511) / 1023, at least 1): the table is read from the source text here, not from the C
//       code under test; and the scan's two levels are 300 and 512, the values written in tabby-v1.7's scan
//     PAD THRESHOLD 1, 26, 100 give the levels 100, 300, 892; a slow press needs the larger of 512 and the level
//     PAD SENSITIVITY: 50 reaches 127 at 957, 100 at 450, 1 never; higher always gives as much or more
//     every curve rises (never falls) with the force; at a light, a middle and a hard hit LOG >= LINEAR >= EXP; S-CURVE
//       is under LINEAR below the middle and over it above; FIXED gives FIXED VELOCITY whatever the force
//     the knobs stop at their ends; ACTIONS: PAD SETTINGS opens the PADS page; K1 to K4 there change the four values
//     the values are device settings: written to the tuning sector of flash (not a project slot) by themselves, and
//       a simulator booted on that flash has them
//   The scan (app/board/scan.c, the pad sensors) runs only on the device; the device test is the nothing-injected
//   soak at PAD THRESHOLD 1 (tools/linux/hw/run-phantom.py).
//
//   Run:  /usr/bin/node tests/workbench/pad-feel-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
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
let failed = 0, passed = 0;
function check(cond, what, detail) {
  if (cond) { passed++; console.log('ok   ' + what + (detail === undefined ? '' : ' — ' + detail)); }
  else { failed++; console.log('FAIL ' + what + (detail === undefined ? '' : ' — ' + detail)); }
}
/* the stock table, from the source text */
const src = readFileSync(join(root, 'app/pad_feel.c'), 'utf-8');
const tb = [...src.slice(src.indexOf('pad_velocity[1280] = {'), src.indexOf('};', src.indexOf('pad_velocity[1280] = {'))).matchAll(/0x([0-9a-f]{2})/g)].map(m => parseInt(m[1], 16));
const stock = p => { const b = p + (p >> 2), pair = tb[b] | (tb[b + 1] << 8); return (pair >> ((p & 3) * 2)) & 1023; };
const v17 = p => Math.max(1, Math.floor((stock(p) * 127 + 511) / 1023));

const boot = flash => { const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports; c._initialize();
  if (flash) new Uint8Array(c.memory.buffer).set(flash, c.sim_flash()); c.sim_boot(flash ? 0 : 1); return c; };
let c = boot();
const step = n => { for (let i = 0; i < n; i++) c.sim_render(); };
step(30);
check(tb.length === 1280, 'the stock table is read from app/pad_feel.c (1280 bytes)');
const feel = () => [0, 1, 2, 3].map(w => c.sim_pad_feel(w, 0));
check(JSON.stringify(feel()) === '[26,50,2,100]', 'the defaults: THRESHOLD 26, SENSITIVITY 50, CURVE EXP, FIXED VELOCITY 100', JSON.stringify(feel()));
{ let diff = []; for (let p = 1; p < 1024; p++) if (c.sim_pad_velocity(p) !== v17(p)) diff.push(p);
  check(diff.length === 0, 'with the defaults every peak 1 to 1023 gives the velocity tabby-v1.7 gave', diff.length + ' differ, first ' + diff.slice(0, 5)); }
const lv = () => { const w = c.sim_pad_level() >>> 0; return [w & 65535, w >>> 16]; };
check(JSON.stringify(lv()) === '[300,512]', 'with the defaults the scan\'s levels are 300 and 512, as written in tabby-v1.7\'s scan', JSON.stringify(lv()));
c.sim_pad_feel(0, -100); const l1 = lv(); c.sim_pad_feel(0, 200); const l100 = lv(); c.sim_pad_feel(0, -74); const l26 = lv();
check(c.sim_pad_feel(0, 0) === 26 && JSON.stringify([l1, l26, l100]) === '[[100,512],[300,512],[892,892]]', 'THRESHOLD 1, 26, 100: levels 100, 300, 892; a slow press needs the larger of 512 and the level; the knob stops at 1 and 100', JSON.stringify([l1, l26, l100]));
/* sensitivity */
const at = p => c.sim_pad_velocity(p);
const full = () => { for (let p = 1; p < 1024; p++) if (at(p) === 127) return p; return null; };
const f50 = full(); c.sim_pad_feel(1, 50); const f100 = full(); c.sim_pad_feel(1, -99); const f1 = full(); const top1 = at(1023);
check(f50 === 957 && c.sim_pad_feel(1, 0) === 1 && f100 !== null && f100 <= 451 && f100 >= 440 && f1 === null && top1 < 127, 'SENSITIVITY 50: 127 from 957; 100: from about 450; 1: never (the hardest hit ' + top1 + ')', JSON.stringify([f50, f100, f1]));
{ let ok = true; const prev = Array(1024).fill(0);
  for (let s = 1; s <= 100; s += 11) { c.sim_pad_feel(1, -200); c.sim_pad_feel(1, s - 1); for (let p = 100; p < 1024; p += 37) { const v = at(p); if (v < prev[p]) ok = false; prev[p] = v; } }
  check(ok, 'a higher SENSITIVITY never gives a softer velocity for the same force'); }
c.sim_pad_feel(1, -200); c.sim_pad_feel(1, 49);
/* curves */
const names = ['LINEAR', 'LOG', 'EXP', 'S-CURVE', 'FIXED'];
const curveAt = (curve, ps) => { c.sim_pad_feel(2, -10); c.sim_pad_feel(2, curve); return ps.map(at); };
for (let k = 0; k < 4; k++) { const vs = curveAt(k, Array.from({ length: 1023 }, (_, i) => i + 1)); let up = true; for (let i = 1; i < vs.length; i++) if (vs[i] < vs[i - 1]) up = false;
  check(up && vs[vs.length - 1] === 127 && vs[0] >= 1, names[k] + ': rises with the force, never falls; the hardest hit 127', 'light (300) ' + vs[299] + ', middle (600) ' + vs[599] + ', hard (900) ' + vs[899]); }
{ const P = [200, 480, 800], L = curveAt(0, P), G = curveAt(1, P), E = curveAt(2, P), S = curveAt(3, P);
  check(P.every((_, i) => G[i] >= L[i] && L[i] >= E[i]), 'at a light, a middle and a hard hit LOG >= LINEAR >= EXP', JSON.stringify({ L, G, E }));
  check(S[0] < L[0] && S[2] > L[2], 'S-CURVE is softer than LINEAR on a light hit and louder on a hard one', JSON.stringify({ S, L })); }
c.sim_pad_feel(2, 10);
check(c.sim_pad_feel(2, 0) === 4, 'the CURVE knob stops at FIXED');
c.sim_pad_feel(3, 200); const fx = [120, 500, 1000].map(at); c.sim_pad_feel(3, -300); const f1v = at(800); c.sim_pad_feel(3, 63);
check(fx.every(v => v === 127) && f1v === 1 && c.sim_pad_feel(3, 0) === 64 && at(300) === 64, 'FIXED: every press gives FIXED VELOCITY (127, 1, 64), whatever the force', JSON.stringify([fx, f1v]));
/* the page, through the panel */
const mem = () => new Uint8Array(c.memory.buffer);
const press = (id, b = 8) => { c.sim_smk37(0, id, 1); step(b); c.sim_smk37(0, id, 0); step(4); };
const knob = (id, d) => { c.sim_smk37(4, id, d); step(6); };
c.sim_pad_feel(2, -10); c.sim_pad_feel(2, 2); c.sim_pad_feel(3, 36);   /* back to the defaults: EXP, 100 */
check(JSON.stringify(feel()) === '[26,50,2,100]', 'back to the defaults');
const flash0 = mem().slice(c.sim_flash(), c.sim_flash() + c.sim_flash_size());
c.sim_open(12); step(6); knob(0, 30); knob(0, -3); press(3); step(6);
const page = () => { const p = c.sim_state(); return [mem()[p + 1]]; };
check(page()[0] === 1, 'ACTIONS: PAD SETTINGS (the fourth entry from the end) and the > button open the PADS page (page 1, the SEQ pages)', JSON.stringify(page()));
knob(0, -3); knob(1, 10); knob(2, 1); knob(3, -20);   /* K1 -3, K2 +10, K3 one curve on, K4 -20 */
check(JSON.stringify(feel()) === '[23,60,3,80]', 'on the PADS page K1 to K4 change THRESHOLD, SENSITIVITY, CURVE, FIXED VELOCITY', JSON.stringify(feel()));
step(1200);   /* the device settings are written 1.5 s after the last change */
const flash1 = mem().slice(c.sim_flash(), c.sim_flash() + c.sim_flash_size());
const sectors = []; for (let s = 0; s * 4096 < flash1.length; s++) { for (let i = s * 4096; i < (s + 1) * 4096; i++) if (flash0[i] !== flash1[i]) { sectors.push(s); break; } }
const last = flash1.length / 4096 - 1;
check(sectors.length >= 1 && sectors.every(s => s === last || s === 16), 'stored by itself: only the tuning sector (the last one) and the staging sector are written, no project slot', 'sectors ' + sectors);
c = boot(flash1); step(60);
check(JSON.stringify(feel()) === '[23,60,3,80]', 'a simulator booted on that flash has the four values', JSON.stringify(feel()));

console.log(failed ? failed + ' check(s) FAILED' : 'all ' + passed + ' checks passed');
process.exit(failed ? 1 : 0);

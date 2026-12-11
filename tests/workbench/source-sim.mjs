// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/source-sim.mjs — a track's sound source: an engine, EXT or EMPTY (tabby-v1.7.3; docs/CONTROL-MAP.md 23)
//
// Purpose
//   On the simulator wasm, through the panel (SHIFT + PATCH opens SOURCE; K1 / keys choose; > applies). What each check
//   has to SEE: EXT and EMPTY on a track free its engine and keep its clips; HOME shows EXT / EMPTY and never ERROR;
//   an EXT track's clip notes go out on MIDI with no engine; an EMPTY track sends nothing; when the engine memory is
//   full the page says NEEDS / FREE and offers the track with the largest engine, > switches that track to EXT and
//   loads the chosen engine; the picker shows the engines' memory; the stored settings (kind 8) carry 2 and 3.
//
//   Run:  /usr/bin/node tests/workbench/source-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-06  First version (the owner's order of 2026-12-06).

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
  for (const [st, p] of notes) steps[st].push(TN.encode({ pitch: p, velocity: 100, retrigger: false, offset: 0, length: 240 }));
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
/* one clip each on tracks 4 (pitch 64) and 5 (pitch 65), both in scene 1 */
put(0, 1, [[0, 64], [4, 64], [8, 64], [12, 64]]); put(0, 2, [[0, 65], [4, 65], [8, 65], [12, 65]]);
mem().set(record('SOURCE SONG', [[3, 0, 1], [4, 0, 2]], [[0, 0, 0, 1, 1, 0, 0, 0]]), c.sim_file()); c.sim_song_record_write(0);
c.sim_song_select(0);

const BUTTON = 0, KEY = 1, PAD = 3, ENCODER = 4, KB = 0, SAVE = 3, LEFT = 2, PLAY = 16, K1 = 0;
const EXT = 6, EMPTY = 7, PLUCK = 4, SOURCE = 11;
const out = [];
const drain = () => { for (;;) { const w = c.sim_midi_output() >>> 0; if (!w) break; const n = w & 255; out.push(Array.from(mem().subarray(c.sim_file(), c.sim_file() + n))); } };
const step = (n = 1) => { for (let i = 0; i < n; i++) { c.sim_render(); drain(); } };
const press = (id, b = 8) => { c.sim_smk37(BUTTON, id, 1); step(b); c.sim_smk37(BUTTON, id, 0); step(6); };
const knob = (id, d) => { c.sim_smk37(ENCODER, id, d); step(6); };
const selectTrack = t => { c.sim_smk37(BUTTON, KB, 1); step(4); c.sim_smk37(PAD, t, 100); step(6); c.sim_smk37(PAD, t, 0); step(4); c.sim_smk37(BUTTON, KB, 0); step(6); };
const openSource = t => { selectTrack(t); c.sim_open(SOURCE); step(8); };
const choose = pick => { const now = (c.sim_source_state() >>> 1) & 7; if (pick !== now) knob(K1, pick - now); };
const state = () => { const s = c.sim_source_state() >>> 0; return { failed: s & 1, pick: s >> 1 & 7, offer: s >> 4 & 15, free: s >>> 8 }; };
const sources = () => [...Array(8)].map((_, t) => c.sim_track_source(t));
c.sim_midi_drain(1); c.sim_midi_capture(1); step(30); out.length = 0;
const NAMES = ['DX7', '303', '808', 'PSG', 'PLUCK', 'SMP', 'EXT', 'EMPTY'];
const named = a => a.map(s => NAMES[s]).join(' ');
const before = sources();

/* ---- EXT and EMPTY from the picker ------------------------------------------------------------------------------------ */
openSource(3); choose(5); press(SAVE);
check(c.sim_track_source(3) === EXT, 'SOURCE on T4, the 6th entry (EXT), >: T4 is EXT', named(sources()));
openSource(4); choose(6); press(SAVE);
check(c.sim_track_source(4) === EMPTY, 'SOURCE on T5, the 7th entry (EMPTY), >: T5 is EMPTY', named(sources()));
check(sources().every((s, t) => t === 3 || t === 4 || s === before[t]), 'the other six tracks keep their engines', named(before) + ' -> ' + named(sources()));

/* ---- EXT plays its clip out on MIDI with no engine; EMPTY sends nothing ------------------------------------------------- */
out.length = 0; c.sim_song_play(); step(700); if (c.sim_song_stop) c.sim_song_stop(); step(40);
const ons = out.filter(m => (m[0] & 0xf0) === 0x90 && m[2]);
const t4 = ons.filter(m => m[1] === 64), t5 = ons.filter(m => m[1] === 65);
check(t4.length >= 4 && t4.every(m => (m[0] & 15) === 3), 'EXT track 4: its clip notes go out on MIDI (channel 4), no engine', t4.length + ' note-ons; all note-ons: ' + JSON.stringify(ons.slice(0, 6)));
check(t5.length === 0, 'EMPTY track 5: none of its clip notes go out', t5.length + ' note-ons');

/* ---- the stored values: kind 8 bytes 16..23 -------------------------------------------------------------------------------- */
if (c.sim_settings_export) {
  const n = c.sim_settings_export(); const d = mem().subarray(c.sim_file(), c.sim_file() + n);
  check(d[16 + 3] === 2 && d[16 + 4] === 3, 'kind 8 stores EXT as 2 and EMPTY as 3', Array.from(d.subarray(16, 24)).join(','));
}

/* ---- an engine that does not fit: NEEDS / FREE, the offer, > frees the offered track and loads -------------------------- */
openSource(1);   /* T2 (303) gets PLUCK, which is 33 KB; the limit leaves 4 KB free */
const used = c.sim_heap_free ? 0 : 0;
c.sim_engine_limit_set(0); const sizes = [0, 1, 2, 3, 4].map(t => c.sim_engine_size(t) >>> 0);
const engines = sources().reduce((a, s) => a + (s < 6 ? sizes[s] : 0), 0);
const limit = engines - sizes[2] + sizes[4]; c.sim_engine_limit_set(limit); c.sim_open(SOURCE); step(8);
choose(4); press(SAVE);
let s = state();
check(s.failed === 1 && c.sim_track_source(1) === 1, 'PLUCK on T2 does not fit: nothing changed, the page says so', JSON.stringify(s));
/* tabby-v1.7.4: the offer is the other track with the smallest engine that frees enough (else the largest) */
const shortBy = sizes[4] - (limit - engines);
const fits = sources().map((x, t) => [x < 6 && t !== 1 && sizes[x] >= shortBy ? sizes[x] : Infinity, t]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
const biggest = fits[0][1];
check(s.offer === biggest, 'the offer is the other track with the smallest engine that frees enough (T' + (biggest + 1) + ', ' + NAMES[sources()[biggest]] + ')', 'offer T' + (s.offer + 1));
check(s.free === limit - engines, 'the free memory shown is what the engines leave', s.free + ' bytes');
press(SAVE);
s = state();
check(c.sim_track_source(biggest) === EXT && c.sim_track_source(1) === PLUCK, '> again: T' + (biggest + 1) + ' is EXT and T2 has PLUCK', named(sources()));
c.sim_engine_limit_set(0);

/* ---- back to an engine: EXT to 808 -------------------------------------------------------------------------------------- */
openSource(3); choose(2); press(SAVE);
check(c.sim_track_source(3) === 2, 'EXT back to an engine (808 on T4)', named(sources()));

/* ---- tabby-v1.7.4 (CONTROL-MAP 23.4): an EXT track's last engine returns first: it counts, and a refusal changes nothing ---- */
c.sim_engine_limit_set(0);
openSource(2); choose(4); press(SAVE); openSource(2); choose(5); press(SAVE);   /* T3: PLUCK, then EXT: its project row keeps PLUCK */
check(c.sim_track_source(2) === EXT, 'T3 had PLUCK and is now EXT', named(sources()));
{
  const usedNow = sources().reduce((a, x) => a + (x < 6 ? sizes[x] : 0), 0);
  const lim = usedNow + sizes[3] + 512; c.sim_engine_limit_set(lim);   /* room for PSG alone, not for PLUCK and PSG */
  openSource(2); choose(3); press(SAVE);
  const st = state();
  check(st.failed === 1 && c.sim_track_source(2) === EXT, 'PSG on T3 is refused (PLUCK returns first) and T3 stays EXT', JSON.stringify(st) + ' ' + named(sources()));
  const need = sizes[4] + sizes[3], short = need - st.free;
  check(st.offer < 8 && sizes[sources()[st.offer]] >= short, 'the offer frees what PLUCK and PSG need together (T' + (st.offer + 1) + ' ' + NAMES[sources()[st.offer]] + ')', 'needs ' + need + ', free ' + st.free);
  const offered = st.offer; press(SAVE);
  check(c.sim_track_source(offered) === EXT && c.sim_track_source(2) === 3, '> again: T' + (offered + 1) + ' is EXT and T3 has PSG', named(sources()));
}
c.sim_engine_limit_set(0);

/* ---- the screen test's way: another simulator given this one's settings (kind 8) and project draws the same HOME ---------- */
{
  openSource(4); step(10); c.sim_open(0); step(400);
  const ns = c.sim_settings_export(); const settings = mem().slice(c.sim_file(), c.sim_file() + ns);
  const er = c.sim_export(); const work = mem().slice(c.sim_file(), c.sim_file() + 4064 + 200);
  const b = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports; b._initialize(); b.sim_boot(1);
  for (let i = 0; i < 300; i++) b.sim_render();
  new Uint8Array(b.memory.buffer).set(settings, b.sim_file()); const rs = b.sim_settings_import();
  new Uint8Array(b.memory.buffer).set(work, b.sim_file()); const rw = er ? er : b.sim_import(4064 + 200);
  b.sim_open(0); for (let i = 0; i < 400; i++) b.sim_render();
  const pa = new Uint16Array(c.memory.buffer, c.sim_pixels(), 57600), pb = new Uint16Array(b.memory.buffer, b.sim_pixels(), 57600);
  let d = 0; for (let i = 0; i < 57600; i++) if (pa[i] !== pb[i]) d++;
  const sb = [...Array(8)].map((_, t) => b.sim_track_source(t));
  check(rs === 0 && rw === 0 && sb.join() === sources().join() && d === 0, 'a simulator given these settings and this project shows the same sources and the same HOME (the screen test, tools/linux/screens.mjs v0.4)',
    'imports ' + rs + '/' + rw + ', sources ' + named(sb) + ', HOME pixels differing ' + d);
}

console.log(failed ? failed + ' check(s) FAILED' : 'all ' + passed + ' checks passed');
process.exit(failed ? 1 : 0);

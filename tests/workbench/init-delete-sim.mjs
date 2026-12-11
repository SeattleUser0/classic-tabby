// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/init-delete-sim.mjs — ACTIONS: INIT PROJECT, DELETE SONG, DELETE PROJECT (tabby-v1.8)
//
// Purpose
//   docs/CONTROL-MAP.md 2.2 on the simulator wasm, through the panel alone (SEQ + PARA's page, K1, K2, the > button).
//   What each check has to SEE is in its line. The flash image (sim_flash) is compared sector by sector, so that
//   "writes nothing" and "no other slot" are seen and not taken from the code:
//     INIT PROJECT   the project in memory is the one of a new device again and the loaded song is an empty one; not one
//                    byte of flash changes, not after 16 s either (a song otherwise saves itself after 10 s), and not when
//                    another song is chosen; the > button then stores the new song. Refused while the song plays.
//     DELETE SONG    only that song's sector changes; an empty slot changes nothing; the loaded song is unloaded.
//     DELETE PROJECT only that slot's sector and the staging sector change; slot 16's sector keeps the device's settings.
//
//   Run:  /usr/bin/node tests/workbench/init-delete-sim.mjs build/web/simulator.wasm   (make midi-import-sim)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-03  First version (the owner's request of 2026-12-03).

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

/* ---- two songs: slot 1 (two scenes, three clips) and slot 2 (one scene, one clip) ----------------------------- */
function encodeBlock(notes) {
  const steps = Array.from({ length: 64 }, () => []);
  for (const [s, p] of notes) steps[s].push(TN.encode({ pitch: p, velocity: 100, retrigger: false, offset: 0, length: 240 }));
  const out = []; for (const list of steps) { out.push(list.length); for (const n of list) out.push(...n); }
  return Uint8Array.from(out);
}
function record(name, clips, scenes) {
  const f = new Uint8Array(4096).fill(0xff); f.fill(0, 0, 2632); f[2626] = 1;
  f.set([0x46, 0x4d, 0x31, 0x47], 0); f[20] = 3; f.set(Array.from(name.padEnd(12), ch => ch.charCodeAt(0)), 24);
  f[37] = 1; f[38] = 120; f[40] = scenes.length; f[42] = 0; f[43] = 0; f[48] = 10; f[49] = 2;
  for (const [t, place, id] of clips) { f[64 + 2 * (64 * t + place)] = id & 255; f[65 + 2 * (64 * t + place)] = id >> 8; }
  scenes.forEach((cl, i) => { const at = 1088 + 12 * i; cl.forEach((p, t) => { f[at + t] = p; }); f[at + 8] = 1; f[at + 9] = 0; f[at + 10] = 16; f[at + 11] = 0; });
  return f;
}
const c = new WebAssembly.Instance(new WebAssembly.Module(readFileSync(wasmPath)), {}).exports;
c._initialize(); c.sim_boot(1);
const mem = () => new Uint8Array(c.memory.buffer);
const put = (song, id, notes) => { const b = encodeBlock(notes); mem().set(b, c.sim_file()); return c.sim_block_write2(song, id, 1, b.length); };
check(put(0, 1, [[0, 42], [8, 42]]) === 0 && put(0, 5, [[0, 44]]) === 0 && put(0, 2, [[0, 36]]) === 0 && put(1, 1, [[0, 60]]) === 0, 'the blocks of two songs are stored');
mem().set(record('FIRST SONG', [[0, 0, 1], [0, 1, 5], [1, 0, 2]], [[1, 1], [2, 1]]), c.sim_file());
check(c.sim_song_record_write(0) === 0, 'song 1 (two scenes) is written');
mem().set(record('SECOND SONG', [[0, 0, 1]], [[1]]), c.sim_file());
check(c.sim_song_record_write(1) === 0 && c.sim_song_select(0) === 0, 'song 2 (one scene) is written; song 1 is loaded');

const BUTTON = 0, ENCODER = 4, SAVE = 3, SHIFT = 0, FADER = 1, PLAY = 16, K1 = 0, K2 = 1, K5 = 4;
const step = (n = 1) => { for (let i = 0; i < n; i++) c.sim_render(); };
const press = (id, blocks = 8) => { c.sim_smk37(BUTTON, id, 1); step(blocks); c.sim_smk37(BUTTON, id, 0); step(4); };
const knob = (id, delta) => { c.sim_smk37(ENCODER, id, delta); step(6); };
const setup = () => { const n = c.sim_setup_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n)); return { unsaved: d[11], scenes: d[20] }; };
const pads = () => { const n = c.sim_clips_state(), d = Array.from(mem().subarray(c.sim_file(), c.sim_file() + n)); return Array.from({ length: 16 }, (_, i) => d[6 + 3 * i] & 7); };
const stored = song => { const r = c.sim_song_record_read(song); return r ? null : mem().slice(c.sim_file(), c.sim_file() + 4096); };
const nameOf = rec => rec ? String.fromCharCode(...rec.slice(24, 36)) : null;
const flash = () => mem().slice(c.sim_flash(), c.sim_flash() + c.sim_flash_size());
const changed = (a, b) => { const out = []; for (let s = 0; s * 4096 < a.length; s++) { for (let i = s * 4096; i < (s + 1) * 4096; i++) if (a[i] !== b[i]) { out.push(s); break; } } return out; };
const project = () => { c.sim_export(); return mem().slice(c.sim_file(), c.sim_file() + 4064); };   /* the project record, 4064 bytes */
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const projectName = () => { const p = c.sim_project_name(); return String.fromCharCode(...mem().subarray(p, p + 12)); };
/* ACTIONS (page 12): the three new entries are the last three, whatever comes before them */
/* tabby-v1.8: through the menu (docs/CONTROL-MAP.md 21): K5 scrolls, > enters. INIT: MENU > PROJECT > INIT (the > asks);
 * DELETE SONG: MENU > SONG > DELETE, then the slot with K5 (the > asks); DELETE PROJECT: MENU > PROJECT > DELETE, the slot */
const MENU_PAGE = 23;
const go = n => { knob(K5, -40); if (n) knob(K5, n); };
const entry = which => { c.sim_open(MENU_PAGE); step(6);
  if (which === INIT) { go(6); press(SAVE); go(2); }
  else if (which === DEL_SONG) { go(7); press(SAVE); go(4); press(SAVE); }
  else { go(6); press(SAVE); go(3); press(SAVE); } };
const INIT = 2, DEL_SONG = 1, DEL_PROJECT = 0;
const page = () => mem()[c.sim_state() + 1];
const padBank = () => { c.sim_smk37(BUTTON, SHIFT, 1); step(4); c.sim_smk37(BUTTON, FADER, 1); step(8); c.sim_smk37(BUTTON, FADER, 0); step(4); c.sim_smk37(BUTTON, SHIFT, 0); step(8); };   /* tabby-v2.0: PAD BANK (BT was CLIPS) */
const toClips = () => { for (let i = 0; i < 4 && page() !== 20; i++) { padBank(); step(6); } };
const playing = () => ((c.sim_song_status(0) >>> 8) & 255) !== 0;   /* the song's own word: playing or stopping */
const loadedSong = () => c.sim_song_status(0) & 255;
const play = () => { toClips(); if (!playing()) { press(PLAY); step(60); } };
const stop = () => { toClips(); if (playing()) { press(PLAY); step(80); } };

step(30);
const clean = project();
check(projectName() === 'UNTITLED    ' && c.sim_project_dirty() === 0, 'at power-on the project is the one of a new device, not changed (' + JSON.stringify(projectName()) + ')');

/* ---- INIT PROJECT -------------------------------------------------------------------------------------------- */
c.sim_track_level(0, 40); c.sim_track_level(3, 90); c.sim_mix_toggle(1, 0); step(10);
check(!same(project(), clean), 'two levels changed and track 2 muted: the project in memory is no longer the clean one');
toClips(); step(10);
check(pads().slice(0, 2).every(p => p !== 0) && setup().scenes === 2, 'song 1 on CLIPS: track 1 has two clips, the song two scenes');
let f0 = flash(), rev0 = c.sim_flash_revision();
entry(INIT); press(SAVE);
check(!same(project(), clean) && setup().scenes === 2, 'MENU > PROJECT > INIT, the > button once: it only asks; nothing has changed');
press(SAVE); step(10);
check(same(project(), clean), 'the > button again: the project in memory is byte for byte the one of a new device');
check(c.sim_project_dirty() === 1, 'the project counts as changed (it is not saved)');
toClips(); step(10);
check(pads().every(p => p === 0) && setup().scenes === 1 && setup().unsaved === 1, 'the loaded song is an empty one: no clip on track 1, one scene, unsaved', JSON.stringify([pads().filter(p => p).length, setup().scenes, setup().unsaved]));
check(c.sim_flash_revision() === rev0 && changed(f0, flash()).length === 0, 'not one byte of flash has changed');
step(700);
check(c.sim_flash_revision() === rev0 && changed(f0, flash()).length === 0 && setup().unsaved === 1, '16 seconds later, stopped: still nothing written (the song does not save itself after INIT PROJECT)');
check(nameOf(stored(0)) === 'FIRST SONG  ' && stored(0)[40] === 2, 'the stored song 1 is as it was: its name, two scenes');
c.sim_song_select(1); step(10); c.sim_song_select(0); step(10);
check(changed(f0, flash()).length === 0 && setup().scenes === 2, 'another song chosen and song 1 chosen again: nothing was written, and song 1 is back with its two scenes');
/* again, and this time saved */
entry(INIT); press(SAVE); press(SAVE); step(10); toClips(); step(10);
f0 = flash(); press(SAVE); step(40);
{ const ch = changed(f0, flash()), r = stored(0);
  check(ch.length >= 1 && r && r[40] === 1 && nameOf(r) === 'NEW SONG    ' && setup().unsaved === 0, 'INIT PROJECT again, then the > button on CLIPS: the new song is stored in slot 1 (one scene, NEW SONG), nothing unsaved', 'sectors ' + ch);
  check(nameOf(stored(1)) === 'SECOND SONG ', 'song 2 is as it was'); }
/* refused while the song plays */
mem().set(record('FIRST SONG', [[0, 0, 1], [0, 1, 5], [1, 0, 2]], [[1, 1], [2, 1]]), c.sim_file());
c.sim_song_record_write(0); c.sim_song_select(0); step(10);
c.sim_track_level(0, 40); step(4); const edited = project();
play(); f0 = flash();
check(playing(), 'the song plays');
entry(INIT); press(SAVE); press(SAVE); step(10);
check(same(project(), edited) && setup().scenes === 2 && changed(f0, flash()).length === 0, 'while the song plays INIT PROJECT does nothing (STOP THE SONG FIRST): the project and the song are as they were');
stop();

/* ---- DELETE SONG ------------------------------------------------------------------------------------------------ */
f0 = flash();
entry(DEL_SONG); knob(K5, 1); press(SAVE);
check(changed(f0, flash()).length === 0 && stored(1) !== null, 'MENU > SONG > DELETE, K5 to slot 2, the > button once: it only asks');
press(SAVE); step(20);
{ const ch = changed(f0, flash());
  check(stored(1) === null && ch.length === 1, 'the > button again: slot 2 is empty and exactly one sector of flash changed', 'sectors ' + ch + ', slot 2 ' + (stored(1) === null ? 'empty' : 'holds a song'));
  check(nameOf(stored(0)) === 'FIRST SONG  ' && setup().scenes === 2, 'song 1, the loaded one, is untouched and still loaded'); }
f0 = flash(); entry(DEL_SONG); knob(K5, 4); press(SAVE); press(SAVE); step(20);
check(changed(f0, flash()).length === 0, 'DELETE SONG on an empty slot (6): nothing is written (SLOT 06 IS EMPTY)');
c.sim_song_select(0); step(6); play(); check(playing(), 'song 1 chosen again: it plays'); f0 = flash(); entry(DEL_SONG); knob(K5, -30); press(SAVE); press(SAVE); step(10);
check(changed(f0, flash()).length === 0 && stored(0) !== null, 'while the song plays DELETE SONG does nothing');
stop();
f0 = flash(); entry(DEL_SONG); knob(K5, -30); press(SAVE); press(SAVE); step(20);
{ const ch = changed(f0, flash());
  check(stored(0) === null && ch.length === 1, 'DELETE SONG on the loaded song (slot 1): its sector alone changed and no song is loaded', 'sectors ' + ch + ', slot 1 ' + (stored(0) === null ? 'empty' : 'holds a song')); check(loadedSong() === 255, 'no song is loaded', 'loaded ' + loadedSong()); }

/* ---- DELETE PROJECT --------------------------------------------------------------------------------------------- */
/* three projects saved from the panel: slots 3, 4 and 16 (the > button on HOME opens SAVE PROJECT: K5 the slot, the > button writes) */
const saveTo = slot => { c.sim_open(0); step(6); press(SAVE); step(6); knob(K5, -30); knob(K5, slot - 1); press(SAVE); step(60); if (mem()[c.sim_state() + 1] === 8) { press(SAVE); step(60); } c.sim_open(0); step(6); };
c.sim_track_level(2, 55); step(4);
f0 = flash(); saveTo(3); const s3 = changed(f0, flash());
f0 = flash(); saveTo(4); const s4 = changed(f0, flash());
f0 = flash(); saveTo(16); const s16 = changed(f0, flash());
check(s3.length >= 1 && s4.length >= 1 && s16.length >= 1, 'three projects are saved from the panel: slots 3, 4 and 16', 'sectors ' + JSON.stringify([s3, s4, s16]));
/* a save also writes the sectors every save shares: 15 (the device's settings, which name the loaded slot; it is slot 16's
 * sector too), 16 (staging) and the last one (the tuning tables) */
const own = s => s.filter(x => !(s3.includes(x) && s4.includes(x)));
const sec3 = own(s3), sec4 = own(s4), STAGING = 16, SETTINGS = 15;
check(s3.includes(2) && !s3.includes(3) && s4.includes(3) && !s4.includes(2) && s16.includes(SETTINGS), 'slot 3 is sector 2, slot 4 sector 3, slot 16 sector 15 (a save also writes the shared sectors: the settings 15, staging 16, the tuning tables)', JSON.stringify({ s3, s4, s16 }));
c.sim_song_select(5); step(6);
const inMemory = project();
f0 = flash();
/* the slot list starts at the loaded project's slot (16, saved last): K5 down to slot 3 */
entry(DEL_PROJECT); knob(K5, -30); knob(K5, 2); press(SAVE);
check(changed(f0, flash()).length === 0, 'MENU > PROJECT > DELETE, K5 to slot 3, the > button once: it only asks');
press(SAVE); step(40);
{ const ch = changed(f0, flash()), now = flash();
  const blank = now.slice(sec3[0] * 4096, sec3[0] * 4096 + 4096).every(v => v === 0xff);
  check(ch.includes(sec3[0]) && ch.every(x => x === sec3[0] || x === STAGING) && blank, 'the > button again: slot 3\'s sector is empty; nothing else changed but (at most) the staging sector', 'sectors ' + ch);
  check(!ch.includes(sec4[0]), 'slot 4\'s sector is untouched');
  check(same(project(), inMemory), 'the project in memory is as it was'); }
f0 = flash(); entry(DEL_PROJECT); knob(K5, -30); knob(K5, 2); press(SAVE); press(SAVE); step(40);
check(changed(f0, flash()).length === 0, 'DELETE PROJECT on the slot just emptied: nothing is written (SLOT 03 IS EMPTY)');
/* slot 16 shares its sector with the device's settings */
f0 = flash(); entry(DEL_PROJECT); knob(K5, 30); press(SAVE); press(SAVE); step(40);
{ const ch = changed(f0, flash()), now = flash();
  const at = SETTINGS * 4096, magic = (now[at] | now[at + 1] << 8 | now[at + 2] << 16 | now[at + 3] << 24) >>> 0;
  check(ch.includes(SETTINGS) && ch.every(x => x === SETTINGS || x === STAGING) && magic === 0x36534d46, 'DELETE PROJECT 16: its sector now holds the device\'s settings alone (a settings record), no other sector but staging changed', 'sectors ' + ch + ', magic ' + magic.toString(16)); }
f0 = flash(); entry(DEL_PROJECT); knob(K5, 30); press(SAVE); press(SAVE); step(40);
check(changed(f0, flash()).length === 0, 'DELETE PROJECT 16 again: nothing is written (the slot holds no project)');
/* slot 4 still loads */
c.sim_open(8); step(6);

console.log(failed ? failed + ' check(s) FAILED' : 'all ' + passed + ' checks passed');
process.exit(failed ? 1 : 0);

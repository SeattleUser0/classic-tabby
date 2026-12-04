// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
//
// tests/workbench/stale-phrases.mjs — no statement that a change made false stays in the guide, the Help, CONTROL-MAP.md
// or a screen message (the owner's standing rule of 2026-12-03)
//
// Purpose
//   Reads docs/TESTING-GUIDE.md, docs/STAGE-CHECKLIST.md, docs/CONTROL-MAP.md, the Help and page text of
//   sdk/Update.html.in (tags and scripts removed) and the string literals of app/screen.c, splits them into sentences
//   and fails on every sentence that holds a phrase of tests/workbench/stale-phrases.json, naming the file, the line,
//   the phrase and why it is stale. A sentence that states the change itself ("until tabby-v1.3 ...", "before
//   tabby-v1.7 ...", "from tabby-v1.8 ...", "(was ...)") is exempt. Also checks that each phrase of the list is caught
//   in a sentence made for the purpose, so a broken matcher cannot pass.
//
//   Run: /usr/bin/node tests/workbench/stale-phrases.mjs      (make workbench-test, so make test-fast and make suite)
//
// Version: 0.1
//
// Revision log
//   v0.1  2026-12-03  First version (tabby-v1.8).

import '../../scripts/oc_guard.mjs';   // OC-GUARD: the Orange Cat soak rule, before anything else
import { readFileSync } from 'node:fs';

const list = JSON.parse(readFileSync('tests/workbench/stale-phrases.json', 'utf-8')).phrases;
let failures = 0, checked = 0;
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const matchers = list.map(p => ({ ...p, re: new RegExp((/^[A-Za-z]/.test(p.phrase) ? '\\b' : '') + esc(p.phrase), 'i') }));
const exempt = s => /until tabby-v|before tabby-v|from tabby-v|\(was /i.test(s);
const sentences = text => text.split(/(?<=[.!?])\s+|\n+/);

function scan(file, text, lineOf) {
  let at = 0;
  for (const raw of sentences(text)) {
    const pos = text.indexOf(raw, at); if (pos >= 0) at = pos;
    const s = raw.trim(); if (!s) continue;
    checked++;
    for (const m of matchers) {
      if (m.re.test(s) && !exempt(s)) {
        failures++;
        console.log(`FAIL ${file}:${lineOf(pos)}: "${m.phrase}" (${m.why}) in: ${s.slice(0, 200)}`);
      }
    }
  }
}
const plain = file => { const t = readFileSync(file, 'utf-8'); return [t, pos => t.slice(0, Math.max(0, pos)).split('\n').length]; };
for (const f of ['docs/TESTING-GUIDE.md', 'docs/STAGE-CHECKLIST.md', 'docs/CONTROL-MAP.md']) {
  const [t, lineOf] = plain(f);
  // CONTROL-MAP's first lines are its own version history: what changed, by definition
  scan(f, f.endsWith('CONTROL-MAP.md') ? t.replace(/^Version:.*$/m, '') : t, lineOf);
}
{ // the Help and every visible text of the page: tags, scripts and styles removed, entities decoded
  const src = readFileSync('sdk/Update.html.in', 'utf-8');
  const t = src.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<!--[\s\S]*?-->/g, m => '\n'.repeat((m.match(/\n/g) || []).length))
               .replace(/<[^>]+>/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&nbsp;/g, ' ');
  scan('sdk/Update.html.in', t, pos => t.slice(0, Math.max(0, pos)).split('\n').length);
}
{ // the screen's messages: the string literals of app/screen.c (comments are not scanned)
  const src = readFileSync('app/screen.c', 'utf-8').replace(/\/\*[\s\S]*?\*\//g, m => '\n'.repeat((m.match(/\n/g) || []).length)).replace(/\/\/.*$/gm, '');
  const lits = []; for (const m of src.matchAll(/"((?:[^"\\\n]|\\.)*)"/g)) lits.push([m[1], src.slice(0, m.index).split('\n').length]);
  for (const [s, line] of lits) scan('app/screen.c', s, () => line);
}
// the matcher itself: every phrase is caught in a plain sentence, and the exemption works
let self = 0;
for (const m of matchers) { if (m.re.test('Here ' + m.phrase + ' stands.')) self++; else { failures++; console.log('FAIL self-test: the phrase "' + m.phrase + '" is not caught'); } }
if (!exempt('Until tabby-v1.3 holding an empty pad did it.')) { failures++; console.log('FAIL self-test: the exemption'); }
console.log(failures ? `${failures} stale statement(s); ${checked} sentences read` : `ok   no stale statement in ${checked} sentences; ${self} phrases, each caught by the self-test`);
process.exit(failures ? 1 : 0);

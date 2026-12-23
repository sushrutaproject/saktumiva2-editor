// Correct alignment (app/aligner.mjs): moving one witness's syllables into the neighbouring column.
import test from 'node:test';
import assert from 'node:assert/strict';
import './harness.mjs';   // a DOM for Node

import { AlignMatrix } from '../../src/saktumiva_editor/app/aligner.mjs';

// columns: [[edition's syllables], [A's syllables]], side by side, '' where a row has nothing
function matrix(groups) {
  const row = r => { let n = 0; return groups.map(g => {
    const len = Math.max(g[0].length, g[1].length);
    return '<cl>' + Array.from({length: len}, (_, i) => `<w n="${n++}">${g[r][i] ?? ''}</w>`).join('') + '</cl>';
  }).join(''); };
  return new AlignMatrix(`<teiCorpus xmlns="http://www.tei-c.org/ns/1.0"><teiHeader/>${['NE', 'A'].map((s, r) =>
    `<TEI n="${s}"><text>${row(r)}</text></TEI>`).join('')}</teiCorpus>`, 'NE');
}
const columns = (m, s) => m.groups.map((_, g) => m.cellText(s, g));

// Kalpasthāna 1, SS.5.1.71cd: the vulgate (A) has the half-verse 72ab, which the edition (NE) lacks. It stood in the
// column of śo(phaḥ), and had to go back into the column of ca (handover-addition-columns.md).
const EKAIKAM = ['e', 'kai', 'kaṃ ', 'kā', 'ra', 'ye', 't ', 'pu', 'ṣ', 'paṃ ', 'ban', 'dhū', 'kāṅ', 'ko', 'ṭa', 'yor ', 'a', 'pi | '];
const kalpa = () => matrix([
  [['bha', 'l', 'lā', 'ta', 'ka', 's', 'ya '], ['bha', 'l', 'lā', 'ta', 'ka', 's', 'ya ']],
  [['ca '], ['vā || ']],
  [[...EKAIKAM.map(() => ''), 'śo'], [...EKAIKAM, 'śo']],
  [['phaḥ '], ['phaḥ ']],
  [['s', 'vā', 'pas '], ['s', 'rā', 'vas ']]]);

test('Kalpasthāna 1.71cd: the half-verse goes back into the column of ca in one move', () => {
  const m = kalpa(), before = m.snapshot(), texts = m.rows.map(s => m.rowText(s));
  assert.equal(m.shift('A', 2, -1, EKAIKAM.length), true);
  assert.deepEqual(columns(m, 'A'), ['bhallātakasya ', 'vā || ekaikaṃ kārayet puṣpaṃ bandhūkāṅkoṭayor api | ', 'śo', 'phaḥ ', 'srāvas ']);
  assert.deepEqual(columns(m, 'NE'), ['bhallātakasya ', 'ca ', 'śo', 'phaḥ ', 'svāpas ']);
  assert.deepEqual(m.rows.map(s => m.rowText(s)), texts);
  // the alignment file says the same when it is read again
  const again = new AlignMatrix(m.toXML(), 'NE');
  assert.deepEqual(columns(again, 'A'), columns(m, 'A'));
  assert.deepEqual(columns(again, 'NE'), columns(m, 'NE'));
  // one step back undoes all of it
  m.restore(before);
  assert.deepEqual(columns(m, 'A'), columns(kalpa(), 'A'));
});

test('a run gives the same alignment as the same syllables moved one by one, both ways', () => {
  for (const [g, dir] of [[2, -1], [2, 1]]) for (const n of [1, 2, 5, 19]) {
    const run = kalpa(), single = kalpa();
    assert.equal(run.shift('A', g, dir, n), true);
    for (let i = 0; i < n; i++) assert.equal(single.shift('A', g, dir), true);
    assert.equal(run.toXML(), single.toXML(), `${n} syllables, direction ${dir}`);
  }
});

test('to the right: the last syllables, in their own order', () => {
  const m = kalpa();
  assert.equal(m.shift('A', 2, 1, 3), true);
  assert.deepEqual(columns(m, 'A').slice(1, 4), ['vā || ', EKAIKAM.slice(0, -2).join(''), 'api | śophaḥ ']);
});

test('nothing moves past the ends, or when there are not that many syllables', () => {
  const m = kalpa(), before = m.snapshot();
  assert.equal(m.shift('A', 0, -1, 2), false);
  assert.equal(m.shift('A', 4, 1, 2), false);
  assert.equal(m.shift('A', 1, 1, 2), false);
  assert.equal(m.shift('A', 1, 1, 0), false);
  assert.equal(m.snapshot(), before);
});

test('every column keeps some text of the edition', () => {
  const m = kalpa();
  assert.throws(() => m.shift('NE', 2, -1, 1), /every column must keep some text of the edition/);
  // a witness may leave a column altogether: the edition's text is still there
  const w = kalpa();
  assert.equal(w.shift('A', 2, -1, 19), true);
  assert.deepEqual([w.cellText('NE', 2), w.cellText('A', 2)], ['śo', '']);
});

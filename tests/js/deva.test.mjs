// IAST -> Devanagari for the display toggle (app/deva.mjs). Sanskrit only: e/o long, ḷ a vowel.
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { ROOT } from './harness.mjs';

const { deva, toDeva, devaPieces } = await import(pathToFileURL(path.join(ROOT, 'src/saktumiva_editor/app/deva.mjs')).href);

const CASES = [
  // the forms named in the handover
  ['saṃyogaḥ', 'संयोगः'], ['kḷpta', 'कॢप्त'], ["mahā'gniḥ", 'महाऽग्निः'], ['bhavati cātra ||', 'भवति चात्र ॥'], ['tat ca', 'तत् च'],
  // vowels, independent and as signs
  ['a ā i ī u ū ṛ ṝ ḷ ḹ e ai o au', 'अ आ इ ई उ ऊ ऋ ॠ ऌ ॡ ए ऐ ओ औ'],
  ['kā ki kī ku kū kṛ kṝ kḷ kḹ ke kai ko kau', 'का कि की कु कू कृ कॄ कॢ कॣ के कै को कौ'],
  ['devo', 'देवो'], ['aiśvarya', 'ऐश्वर्य'], ['gauḥ', 'गौः'], ['praüga', 'प्रउग'],
  // nasals and visarga
  ['saṁskṛta', 'संस्कृत'], ['tām̐', 'ताँ'], ['vāyuḥ', 'वायुः'], ['aẖ ka', 'अᳵ क'], ['aḫ pa', 'अᳶ प'],
  // conjuncts and final virāma
  ['kṣatriya', 'क्षत्रिय'], ['jñāna', 'ज्ञान'], ['tattvam', 'तत्त्वम्'], ['ārdra', 'आर्द्र'], ['vāk', 'वाक्'], ['saṅgha', 'सङ्घ'],
  ['śvāsa', 'श्वास'], ['ṭhakkura', 'ठक्कुर'], ['ḍhaukate', 'ढौकते'], ['agnim īḍe', 'अग्निम् ईडे'], ['ḻh ḻa', 'ळ्ह् ळ'],
  // punctuation and digits
  ['iti | 12 ||', 'इति । १२ ॥'], ['||3.1.15||', '॥३.१.१५॥'], ['tat-puruṣa', 'तत्-पुरुष'],
  // capitals as lowercase; unknown letters and other scripts unchanged
  ['Śārīra Ācārya', 'शारीर आचार्य'], ['‡ † x', '‡ † x'], ['ऐ', 'ऐ'],
  // decomposed input (a + U+0304)
  ['kāla', 'काल'], ['ṝ', 'ॠ'],
];
for (const [iast, dev] of CASES) test(`${iast} → ${dev}`, () => assert.equal(deva(iast), dev));

test('positions: each IAST letter knows where it went, and back', () => {
  const {out, at, owner} = toDeva('kṣatriyaḥ');
  assert.equal(out, 'क्षत्रियः');
  assert.equal(at[0], 0);               // k
  assert.equal(at[1], 2);               // ṣ after क्
  assert.equal(at['kṣatriyaḥ'.length], out.length);
  for (let j = 0; j < out.length; j++) assert.ok(owner[j] <= owner[j + 1], 'owner is monotone');
});

test('pieces: a word split over spans keeps its vowel sign (ka + i → कि, not कइ)', () => {
  const p = devaPieces(['k', 'i']);
  assert.equal(p.map(x => x.text).join(''), 'कि');
  assert.equal(p[0].text, 'कि');        // the whole akṣara in the piece where it starts
  assert.equal(p[1].text, '');
});

test('pieces: a cut between words stays where it is', () => {
  const p = devaPieces(['tat ', 'ca ', 'bhavati']);
  assert.deepEqual(p.map(x => x.text), ['तत् ', 'च ', 'भवति']);
  assert.equal(p[2].toShown(3), 1);     // v of bhavati → व, after भ
});

test('pieces: offsets translate within each piece', () => {
  const [a, b] = devaPieces(['mahā', "'gniḥ"]);
  assert.equal(a.text, 'महा');
  assert.equal(b.text, 'ऽग्निः');
  assert.equal(a.toShown(2), 1);        // h → ह
  assert.equal(a.toSource(1), 2);
  assert.equal(b.toShown(1), 1);        // g → ग
  assert.equal(b.toSource(b.text.length), "'gniḥ".length);
  assert.equal(b.toShown("'gniḥ".length), b.text.length);
});

test('pieces: a conjunct across a span boundary is not broken', () => {
  const p = devaPieces(['tat', 'tva']);
  assert.equal(p.map(x => x.text).join(''), 'तत्त्व');
  assert.ok(!p[1].text.startsWith('्') && !/^[ा-्]/.test(p[1].text));
});

// Readings that differ from the lemma only in layout (breaks, caesura, commented-out milestones) are not listed;
// readings with <unclear>, <gap>, <sic> … are.
import test from 'node:test';
import assert from 'node:assert/strict';
import { collate, teiutil } from './harness.mjs';

const listWit = teiutil.parseXML(`<listWit xmlns="${teiutil.TEI_NS}">
  <witness xml:id="K"><listWit><witness xml:id="Kac" n="ac"/><witness xml:id="Kpc" n="pc"/></listWit></witness>
  <witness xml:id="N"/><witness xml:id="H"/></listWit>`, 'listWit').documentElement;
const drop = s => collate.dropIdentical(s, listWit);
const minor = (wit, s) => `<rdg type="minor" wit="${wit}">${s}</rdg>`;
// Saktumiva really writes no space before "select"
const lemma = (select, lem, ...minors) => `<app loc="1,9"><rdgGrp type="lemma"select="${select}"><lem>${lem}</lem>${minors.join('')}</rdgGrp></app>`;

test('a page break, a line break and a commented-out milestone are no difference (SS.1.14.35, K)', () => {
  assert.equal(drop(lemma('#A #K #N', 'samastair vā', minor('#K',
    '<!-- <milestone n="14r"/> --><pb ana="014r IMG_0079.JPG" facs="25" n="14r: 1"/><lb n="1"/>samastair vā'))),
  '<app loc="1,9"><lem wit="#A #K #N">samastair vā</lem></app>');
});

test('a sign of punctuation, a caesura and a space are no difference', () => {
  for (const s of ['<caesura/> tasya', 'ta<g ref="#newa-gap-filler"/><cb n="2"/>sya', 'tasya<metamark function="yati">,</metamark>', '<space quantity="14" unit="akṣara"/><lb n="2"/>tasya'])
    assert.equal(drop(lemma('#K', 'tasya', minor('#K', s))), '<app loc="1,9"><lem wit="#K">tasya</lem></app>', s);
});

test('markup that says something about the text keeps the reading', () => {
  for (const s of ['<unclear>ta</unclear>sya', 'tasya<gap n="1"/>', 'ta<sic/>sya', '<corr>ta</corr>sya', '<supplied>ta</supplied>sya'])
    assert.match(drop(lemma('#K', 'tasya', minor('#K', s))), /<rdgGrp type="lemma" select="#K"><lem>tasya<\/lem><rdg type="minor" wit="#K">/, s);
});

test('a different spelling keeps the reading; the same spelling twice is given once, without the breaks', () => {
  assert.equal(drop(lemma('#K #N #H', 'lavaṇa', minor('#K', 'lava<lb/>na'), minor('#N', 'lavana'), minor('#H', 'la<cb/>vaṇa'))),
    '<app loc="1,9"><rdgGrp type="lemma" select="#K #N #H"><lem>lavaṇa</lem><rdg type="minor" wit="#K #N">lavana</rdg></rdgGrp></app>');
});

test('the same under a variant; a witness with corrections gets its own siglum back', () => {
  assert.equal(drop('<app loc="1,9"><lem>tasya</lem><rdgGrp select="#Kac #Kpc #N"><rdg type="main">asya</rdg>' +
    minor('#Kac', 'a<lb/>sya') + '</rdgGrp></app>'),
  '<app loc="1,9"><lem>tasya</lem><rdg wit="#K #N">asya</rdg></app>');
});

test('nothing to drop: the apparatus is left exactly as it was', () => {
  const s = '<app loc="1,9"><lem wit="#N">tasya</lem><rdg wit="#K">a<lb/>sya</rdg></app>';
  assert.equal(drop(s), s);
  assert.equal(drop(''), '');
});

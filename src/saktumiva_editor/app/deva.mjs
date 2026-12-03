// IAST -> Devanagari, for display only (the TEI stays in IAST).
//
// Sanskrit only: e/o are long, ḷ is the vowel ऌ (ḻ is the consonant ळ). Besides the Devanagari string,
// toDeva() says where each IAST letter went, so that positions in the text (clicks, selections, lemma
// ranges) can be translated both ways, and where each akṣara starts, so that a string can be cut into
// pieces without leaving a vowel sign or a half conjunct on its own.
//
// Anything it does not know (Latin letters outside IAST, Devanagari, Siddham, ‡, †, ., -) is left as it is.

const VIRAMA = '्';
const CONS = {
  k: 'क', kh: 'ख', g: 'ग', gh: 'घ', 'ṅ': 'ङ',
  c: 'च', ch: 'छ', j: 'ज', jh: 'झ', 'ñ': 'ञ',
  'ṭ': 'ट', 'ṭh': 'ठ', 'ḍ': 'ड', 'ḍh': 'ढ', 'ṇ': 'ण',
  t: 'त', th: 'थ', d: 'द', dh: 'ध', n: 'न',
  p: 'प', ph: 'फ', b: 'ब', bh: 'भ', m: 'म',
  y: 'य', r: 'र', l: 'ल', v: 'व', 'ś': 'श', 'ṣ': 'ष', s: 'स', h: 'ह',
  'ḻ': 'ळ', 'ḻh': 'ळ्ह',
};
// independent vowel, vowel sign ('' for a)
const VOW = {
  a: ['अ', ''], 'ā': ['आ', 'ा'], i: ['इ', 'ि'], 'ī': ['ई', 'ी'], u: ['उ', 'ु'], 'ū': ['ऊ', 'ू'],
  'ṛ': ['ऋ', 'ृ'], 'ṝ': ['ॠ', 'ॄ'], 'ḷ': ['ऌ', 'ॢ'], 'ḹ': ['ॡ', 'ॣ'],
  e: ['ए', 'े'], ai: ['ऐ', 'ै'], o: ['ओ', 'ो'], au: ['औ', 'ौ'],
  'ï': ['इ', 'ि'], 'ü': ['उ', 'ु'],   // diaeresis marks hiatus: a-i, a-u
};
// signs that close an akṣara (they belong to the one before)
const MARK = {'ṃ': 'ं', 'ṁ': 'ं', 'm̐': 'ँ', 'ḥ': 'ः', 'ẖ': 'ᳵ', 'ḫ': 'ᳶ'};
// stand-alone signs
const SIGN = {"'": 'ऽ', '|': '।', '||': '॥', 0: '०', 1: '१', 2: '२', 3: '३', 4: '४', 5: '५', 6: '६', 7: '७', 8: '८', 9: '९'};

const TOKENS = new Map();
for (const [kind, table] of [['c', CONS], ['v', VOW], ['m', MARK], ['s', SIGN]])
  for (const [k, v] of Object.entries(table)) {
    TOKENS.set(k, [kind, v]);
    TOKENS.set(k.normalize('NFD'), [kind, v]);   // also decomposed input: a + U+0304 for ā etc.
  }
const MAXLEN = Math.max(...[...TOKENS.keys()].map(k => k.length));
const lower = c => { const l = c.toLowerCase(); return l.length === c.length ? l : c; };
const isCombining = c => /\p{M}/u.test(c);

// -> {out, at, owner, bound}
//   at[i]     where the output for IAST position i begins (i = 0 … s.length)
//   owner[j]  the IAST position whose letter produced output character j (j = 0 … out.length)
//   bound[j]  true where an akṣara (or anything else) starts in the output: a safe place to cut
export function toDeva(s) {
  const low = [...s].map(lower).join('');   // lowercase, keeping UTF-16 offsets
  let out = '';
  const at = new Array(s.length + 1), owner = [], bound = [true];
  let pending = -1;   // IAST position of a consonant still waiting for its vowel (or virāma)
  const emit = (str, from) => { for (const ch of str) { owner.push(from); out += ch; bound.push(false); } };
  const mark = () => { bound[out.length] = true; };
  const closeCons = () => { if (pending >= 0) { emit(VIRAMA, pending); pending = -1; } };
  let i = 0;
  while (i < s.length) {
    let tok = null, len = 1;
    for (let n = Math.min(MAXLEN, s.length - i); n >= 1; n--) {
      const t = TOKENS.get(low.slice(i, i + n));
      if (t) { tok = t; len = n; break; }
    }
    // a following combining mark that is not part of a token stays with what it follows (no cut before it)
    const [kind, val] = tok || [isCombining(s[i]) ? 'x' : 'o', s.slice(i, i + len)];
    if (kind === 'c') {
      if (pending >= 0) emit(VIRAMA, pending);   // conjunct: no akṣara boundary
      else mark();
      for (let k = i; k < i + len; k++) at[k] = out.length;
      emit(val, i);
      pending = i;
    } else if (kind === 'v') {
      if (pending >= 0) { for (let k = i; k < i + len; k++) at[k] = out.length; emit(val[1], i); pending = -1; }
      else { mark(); for (let k = i; k < i + len; k++) at[k] = out.length; emit(val[0], i); }
    } else if (kind === 'm' || kind === 'x') {
      if (kind === 'm') closeCons();
      for (let k = i; k < i + len; k++) at[k] = out.length;
      emit(val, i);
    } else {   // a sign, a space or anything unknown
      closeCons(); mark();
      for (let k = i; k < i + len; k++) at[k] = out.length;
      emit(val, i);
      mark();
    }
    i += len;
  }
  closeCons();
  at[s.length] = out.length;
  owner.push(s.length);
  bound[out.length] = true;
  return {out, at, owner, bound};
}

export const deva = s => toDeva(s).out;

// The smallest safe cut at or after j, and the greatest at or before j.
export const snapForward = (bound, j) => { while (j < bound.length - 1 && !bound[j]) j++; return j; };
export const snapBack = (bound, j) => { while (j > 0 && !bound[j]) j--; return j; };

// Convert pieces of one string together and cut the result where the pieces met. A cut that falls inside
// an akṣara moves to its end, so the whole akṣara is shown in the piece where it starts.
// -> per piece: {text, toShown(i), toSource(j)} translating offsets inside that piece.
export function devaPieces(pieces) {
  const whole = pieces.join('');
  const {out, at, owner, bound} = toDeva(whole);
  const starts = [0];
  for (const p of pieces) starts.push(starts[starts.length - 1] + p.length);
  const cuts = starts.map((b, k) => k === 0 ? 0 : k === pieces.length ? out.length : snapForward(bound, at[b]));
  for (let k = 1; k < cuts.length; k++) cuts[k] = Math.max(cuts[k], cuts[k - 1]);
  return pieces.map((p, k) => {
    const b = starts[k], c = cuts[k], text = out.slice(c, cuts[k + 1]);
    return {
      text,
      toShown: i => Math.min(text.length, Math.max(0, at[b + Math.min(Math.max(i, 0), p.length)] - c)),
      toSource: j => Math.min(p.length, Math.max(0, owner[c + Math.min(Math.max(j, 0), text.length)] - b)),
      // the akṣara boundaries inside the shown text
      bound: j => !!bound[c + j],
    };
  });
}

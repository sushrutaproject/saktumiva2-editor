// The Monier-Williams dictionary: "Look up in MW" beside a selected word, and the window with the entry, which
// can be moved and resized (floatwin.mjs). The server finds the entry and turns its markup into plain runs of
// text (dictionary.py); the dictionary is downloaded the first time it is wanted.
import { $, h, S, store, toast, apiFetch, postJSON } from './core.mjs';
import { fitBox, boxOf, placeBox, makeDraggable, makeResizable } from './floatwin.mjs';
import { deva } from './deva.mjs';
import { sourceOff } from './main.mjs';

const COLOGNE = 'https://www.sanskrit-lexicon.uni-koeln.de/scans/awork/apidev/';
const PLACES = '#passage, #witnesses, #apparatus';
const NOT_TEXT = '.chip, .mhead, .whead, .note, .sig, button, .muted';
const panel = () => $('#dict-panel');

// ---------------------------------------------------------------- the selected words
/** The Sanskrit of the selection, without chips, sigla and buttons, as it is written in the file: in the centre
 * panel the IAST, also when Devanagari is shown; in the witnesses, Devanagari if that is what is shown (the
 * server reads both). '' if nothing of the text is selected. */
export function selectedText() {
  const sel = window.getSelection();
  if (S.mode !== 'read' || !sel.rangeCount || sel.isCollapsed) return '';
  const r = sel.getRangeAt(0), box = r.commonAncestorContainer, el = box.nodeType === 1 ? box : box.parentElement;
  if (!el?.closest(PLACES)) return '';
  const texts = [];
  if (box.nodeType === 3) texts.push(box);
  else { const w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT); while (w.nextNode()) if (r.intersectsNode(w.currentNode)) texts.push(w.currentNode); }
  let out = '', block = null;
  for (const t of texts) {
    if (t.parentElement.closest(NOT_TEXT)) continue;
    const a = t === r.startContainer ? r.startOffset : 0, b = t === r.endContainer ? r.endOffset : t.data.length;
    const tn = S.h2t.get(t), at = t.parentElement.closest('div, section');
    if (block && at !== block) out += ' ';     // the next line or reading: not one word with the last
    block = at;
    out += tn ? tn.data.slice(sourceOff(t, a), sourceOff(t, b)) : t.data.slice(a, b);
  }
  return out;
}
const LETTER = /\p{L}/u;
export const wordsOf = s => s.split(/[\s|।॥,;]+/).filter(w => LETTER.test(w)).slice(0, 12);

// ---------------------------------------------------------------- the window
const rememberBox = () => store.set('dictBox', JSON.stringify(boxOf(panel())));
function open() {
  const p = panel();
  if (!p.hidden) return;
  let saved = null;
  try { saved = JSON.parse(store.get('dictBox') || 'null'); } catch { /* none */ }
  p.hidden = false;
  placeBox(p, fitBox(saved || {left: innerWidth - 544, top: innerHeight * 0.3, width: 520, height: innerHeight * 0.62}, innerWidth, innerHeight));
}
const close = () => { panel().hidden = true; };
const show = (...content) => { $('#dict-body').replaceChildren(...content); $('#dict-body').scrollTop = 0; };

let turn = 0;                 // only the latest request may write in the window
const back = [];              // what was looked up before: [{q, exact, words}]
let now = null;

/** Opens the window and looks the words up: the first at once, the others by their buttons. */
export function lookUp(text) {
  open();
  const words = wordsOf(text);
  if (words.length) go({q: words[0], words});
  else if (!now) { show(h('p', {class: 'muted'}, 'Select a word in the text and press “Look up in MW”, or type one above, in IAST or Devanagari.')); $('#dict-word').focus(); }
}
async function go(req, remember = true) {
  const mine = ++turn;
  if (remember && now) back.push(now);
  now = req;
  $('#btn-dict-back').disabled = !back.length;
  $('#dict-word').value = req.shown || req.q;
  try {
    if (!await ready(mine)) return;
    const r = await apiFetch(`/api/dictionary/lookup?q=${encodeURIComponent(req.q)}${req.exact ? '&exact=1' : ''}`, {cache: 'no-store'});
    if (!r.ok) throw new Error(`the editor answered ${r.status}`);
    const res = await r.json();
    if (mine === turn) render(req, res);
  } catch (e) {
    if (mine === turn) show(h('p', {class: 'error'}, `The word could not be looked up (${e.message}).`));
  }
}

/** Waits until the dictionary is on this computer, fetching it the first time. False if that failed, or if
 * something else was looked up in the meantime (that request now waits for the dictionary). */
async function ready(mine) {
  let st = await (await apiFetch('/api/dictionary/status', {cache: 'no-store'})).json();
  if (st.state === 'ready') return true;
  st = await postJSON('/api/dictionary/install', {});
  const bar = h('progress', {max: 1}), line = h('p', {id: 'dict-status'});
  show(h('p', {}, h('b', {}, 'Downloading the dictionary…')), bar, line,
    h('p', {class: 'muted'}, 'This happens only once: about 11 MB, which take up about 50 MB on your disk. Afterwards no internet connection is needed. You can go on working meanwhile.'));
  while (mine === turn) {
    if (st.state === 'ready') return true;
    if (st.state === 'error' || st.state === 'none') {
      show(h('p', {class: 'error'}, `The dictionary could not be downloaded: ${st.error || 'the download stopped'}.`),
        h('p', {}, 'Check your internet connection and try again.'),
        h('p', {}, h('button', {class: 'primary', id: 'btn-dict-retry', onclick: () => go(now, false)}, 'Try again')));
      return false;
    }
    if (st.state === 'indexing') { bar.removeAttribute('value'); line.textContent = 'Preparing it for use…'; }
    else {
      if (st.total) bar.value = st.done / st.total;
      line.textContent = `${(st.done / 1e6).toFixed(1)}${st.total ? ` of ${(st.total / 1e6).toFixed(1)}` : ''} MB`;
    }
    await new Promise(r => setTimeout(r, 300));
    st = await (await apiFetch('/api/dictionary/status', {cache: 'no-store'})).json();
  }
  return false;
}

// ---------------------------------------------------------------- the entry
const headwordButton = (o, words) => h('button', {class: 'dict-key', 'data-key': o.key, onclick: () => go({q: o.key, exact: true, shown: o.word, words})}, o.word);

function run([cls, text]) {
  if (cls === 'br') return h('br');
  if (!cls) return text;
  if (cls !== 's') return h('span', {class: `mw-${cls}`}, text);
  // Sanskrit words in an entry can be looked up in their turn; fragments (˚te, -bhavati) cannot
  const one = !/[\s˚√]|^-/.test(text.trim());
  return h('span', {class: one ? 'mw-s mw-link' : 'mw-s', title: one ? 'Look up' : null, onclick: one ? () => { if (window.getSelection().isCollapsed) go({q: text.replace(/[—-]/g, '')}); } : null}, text);
}
function render(req, res) {
  const parts = [];
  if (req.words?.length > 1) parts.push(h('div', {class: 'dict-words'}, h('span', {class: 'muted'}, 'Selected: '),
    ...req.words.map(w => h('button', {class: w === req.q ? 'dict-key current' : 'dict-key', onclick: () => go({q: w, words: req.words})}, w))));
  const e = res.entry;
  if (e) {
    parts.push(h('div', {class: 'dict-head'}, h('span', {class: 'dict-headword'}, e.word), ' ', h('span', {class: 'dict-deva', lang: 'sa-Deva'}, deva(e.word)),
      res.exact ? null : h('span', {class: 'muted'}, ` probably the headword of ${res.word}`)));
    if (res.others.length) parts.push(h('div', {class: 'dict-others'}, h('span', {class: 'muted'}, res.exact ? 'Also possible: ' : 'Or: '), ...res.others.map(o => headwordButton(o, req.words))));
    let page = null;
    const list = h('div', {class: 'dict-entry'});
    for (const rec of e.records) {
      const p = h('p', {class: rec.head ? 'mw-head' : 'mw-sense'}, ...rec.runs.map(run));
      if (rec.head) p.querySelector('.mw-s')?.classList.add('mw-key');
      if (rec.page !== page) {
        page = rec.page;
        const [n, col] = page.split(',');
        p.append(' ', h('a', {class: 'mw-page', href: `${COLOGNE}servepdf.php?dict=mw&page=${encodeURIComponent(n)}`, target: '_blank', rel: 'noopener', title: 'The scanned page, at Cologne'}, `[p. ${n}${col ? ', col. ' + col : ''}]`));
      }
      list.append(p);
    }
    parts.push(list, h('p', {class: 'dict-source muted'}, 'Monier-Williams, A Sanskrit-English Dictionary (1899). Text: ',
      h('a', {href: `${COLOGNE}listview.php?dict=mw&key=${encodeURIComponent(e.key)}&input=slp1&output=iast&accent=yes`, target: '_blank', rel: 'noopener'}, 'Cologne Digital Sanskrit Dictionaries'),
      ', © The Sanskrit Library and Thomas Malten, ', h('a', {href: 'https://creativecommons.org/licenses/by-nc-sa/3.0/', target: '_blank', rel: 'noopener'}, 'CC BY-NC-SA 3.0'), '.'));
  } else {
    parts.push(h('p', {}, h('b', {}, res.word || req.q), ' was not found.'),
      h('p', {class: 'muted'}, 'If it is a compound, or two words joined by sandhi, select or type only one part of it.'));
    if (res.near.length) parts.push(h('div', {class: 'dict-others'}, h('span', {class: 'muted'}, 'Headwords that begin alike: '), ...res.near.map(o => headwordButton(o, req.words))));
  }
  show(...parts);
}

// ---------------------------------------------------------------- buttons
export function lookUpSelection() {
  const text = selectedText();
  if (text && !wordsOf(text).length) { toast('No word is selected.', true); return; }
  $('#selection-pop').hidden = true;
  lookUp(text);
}
$('#btn-pop-dict').addEventListener('mousedown', e => e.preventDefault());    // keeps the selection
$('#btn-pop-dict').addEventListener('click', () => { const t = selectedText(); $('#selection-pop').hidden = true; lookUp(t); });
$('#btn-dict').addEventListener('mousedown', e => e.preventDefault());
$('#btn-dict').addEventListener('click', lookUpSelection);
$('#btn-dict-close').addEventListener('click', close);
$('#btn-dict-back').addEventListener('click', () => { const b = back.pop(); if (b) go(b, false); });
$('#dict-form').addEventListener('submit', e => { e.preventDefault(); const w = wordsOf($('#dict-word').value); if (w.length) go({q: w[0], words: w}); });
panel().addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } });
makeDraggable(panel(), $('#dict-panel .panel-head'), rememberBox);
makeResizable(panel(), rememberBox);
addEventListener('resize', () => { if (!panel().hidden) placeBox(panel(), fitBox(boxOf(panel()), innerWidth, innerHeight)); });

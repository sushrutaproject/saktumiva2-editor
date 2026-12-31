// The translation of the open passage, in a window of its own that is closed until it is asked for and then follows
// the passage. The server reads it from the LaTeX files (translation.py) and sends nested lists of text; nothing is
// ever written there. The button is shown only if a translation is found.
import { $, h, S, store, apiFetch } from './core.mjs';
import { fitBox, boxOf, placeBox, makeDraggable, makeResizable } from './floatwin.mjs';
import { deva } from './deva.mjs';

const panel = () => $('#trans-panel');
const body = () => $('#trans-body');
let turn = 0;            // only the latest request may write in the window
let shownIds = '';       // the passages it shows, to keep the place when the same ones are read again

// ---------------------------------------------------------------- the window
const rememberBox = () => store.set('transBox', JSON.stringify(boxOf(panel())));
function open() {
  let saved = null;
  try { saved = JSON.parse(store.get('transBox') || 'null'); } catch { /* none */ }
  panel().hidden = false;
  $('#btn-trans').setAttribute('aria-pressed', 'true');
  // at first over the witnesses, so that the text and the apparatus stay in view
  placeBox(panel(), fitBox(saved || {left: innerWidth - 484, top: 64, width: 460, height: innerHeight * 0.62}, innerWidth, innerHeight));
  showTranslation();
}
function close() {
  panel().hidden = true; turn++;
  $('#btn-trans').setAttribute('aria-pressed', 'false');
}
export const toggleTranslation = () => { if (panel().hidden) open(); else close(); };

/** Shows the translation of the open passage or passages, if the window is open. */
export async function showTranslation() {
  if (panel().hidden || !S.current) return;
  const mine = ++turn, ids = (S.selection.length ? S.selection : [S.current]).join(',');
  let res;
  try {
    const r = await apiFetch(`/api/translation?ids=${encodeURIComponent(ids)}`, {cache: 'no-store'});
    res = await r.json();
    if (!r.ok) throw new Error(res.errors?.[0] || `the editor answered ${r.status}`);
  } catch (e) { res = {error: e.message}; }
  if (mine !== turn) return;
  const top = ids === shownIds ? body().scrollTop : 0;
  shownIds = ids;
  body().replaceChildren(...content(res));
  body().scrollTop = top;
}

// ---------------------------------------------------------------- its content
const WHY = {
  none: 'There is no translation with this number.',
  empty: 'The number is there, but the passage has not been translated yet.',
  'no-file': 'There is no translation of this chapter yet.',
  'not-starred': 'This chapter is not starred in _data/sthanas.yml, so its translation is not shown.'
};
const inDeva = () => S.prefs?.script === 'deva';
const textOf = r => typeof r === 'string' ? r : Array.isArray(r[1]) ? r[1].map(textOf).join('') : '';

function run(r, notes) {
  if (typeof r === 'string') return r;
  const [cls, inner, title] = r;
  if (cls === 'br') return h('br');
  if (cls === 'fn') return h('button', {class: 't-fn', 'aria-label': `Note ${inner}`, onclick: () => {
    const n = notes[inner - 1];
    n.parentElement.querySelectorAll('.lit').forEach(x => x.classList.remove('lit'));
    n.classList.add('lit'); n.scrollIntoView({block: 'nearest'});
  }}, String(inner));
  if (cls === 'dev' && inDeva()) return h('span', {class: 't-dev', lang: 'sa-Deva'}, deva(textOf(r)));
  return h(cls === 'sup' ? 'sup' : 'span', {class: cls ? `t-${cls}` : null, title: title || null}, ...inner.map(x => run(x, notes)));
}
const block = (b, notes) => h('p', {class: `t-${b.kind}`}, ...b.runs.map(r => run(r, notes)));

function item(it, pid) {
  const notes = it.notes.map((blocks, i) => h('div', {class: 't-note'}, h('span', {class: 't-n'}, String(i + 1)), h('div', {}, ...blocks.map(b => block(b, [])))));
  return [
    ...it.headings.map(x => h('p', {class: 't-heading'}, ...x.map(r => run(r, [])))),
    // the number in the translation, where it is not simply the passage's own (10.add2–3, 40abc)
    pid.endsWith('.' + it.label) ? null : h('p', {class: 't-label'}, `Translated as ${it.label}`),
    ...it.blocks.map(b => block(b, notes)),
    notes.length ? h('div', {class: 't-notes'}, ...notes) : null
  ];
}
function content(res) {
  if (res.error) return [h('p', {class: 'error'}, `The translation could not be read (${res.error}).`)];
  if (!res.found) return [h('p', {class: 'muted'}, 'No translation was found.')];
  const out = [], several = res.passages.length > 1, places = [];
  for (const p of res.passages) {
    if (several) out.push(h('p', {class: 't-pid'}, p.id));
    if (WHY[p.state]) out.push(h('p', {class: 'muted'}, WHY[p.state]));
    else if (!p.items.length) out.push(h('p', {class: 'muted'}, 'Translated together with a passage above.'));
    for (const it of p.items) {
      out.push(...item(it, p.id));
      places.push(`${p.file}, line ${it.line}`);
    }
  }
  if (res.passages.some(p => p.file && !p.checked)) {
    out.unshift(h('p', {class: 't-unchecked'}, 'Numbering not yet checked in this chapter: compare the translation with the Sanskrit, it may belong to another passage.'));
  }
  if (places.length) out.push(h('p', {class: 't-source muted'}, `${places[0]}${places.length > 1 ? ' and further' : ''}. To change the translation, edit it there.`));
  if (res.unknown.length) out.push(h('p', {class: 't-source muted'}, `LaTeX commands not known here: ${res.unknown.join(' ')}`));
  return out.filter(Boolean);
}

// ---------------------------------------------------------------- buttons
$('#btn-trans').addEventListener('click', toggleTranslation);
$('#btn-trans-close').addEventListener('click', close);
panel().addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } });
makeDraggable(panel(), $('#trans-panel .panel-head'), rememberBox);
makeResizable(panel(), rememberBox);
addEventListener('resize', () => { if (!panel().hidden) placeBox(panel(), fitBox(boxOf(panel()), innerWidth, innerHeight)); });
addEventListener('focus', () => showTranslation());     // back from the LaTeX editor: read the file again

/** Shows the button if there is a translation (called once the section is loaded). */
export async function findTranslation() {
  try { $('#btn-trans').hidden = !(await (await apiFetch('/api/translation', {cache: 'no-store'})).json()).found; }
  catch { /* no button */ }
}

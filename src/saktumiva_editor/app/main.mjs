import { TEI_NS, KEY_ATTR, parseXML, xmlid, serializeEl, scanRaw, rangeFromCoords,
         collapseWithMap, mergeText, describeChange, patchElement } from './teiutil.mjs';
import { Collator, readSettings, settingsFromConfig, scriptRule, alignmentHasWitness } from './collate.mjs';
import { AlignMatrix } from './aligner.mjs';
import { setupMenu, checkForUpdates, showAbout } from './common.mjs';
import { $, h, S, teiEls, nfc, store, toast, apiFetch, fetchText, postJSON, ask } from './core.mjs';
import { findStemmata } from './stemma.mjs';
import { fitBox, defaultBox, boxOf, placeBox, makeDraggable, makeResizable } from './floatwin.mjs';
import { clickSelect, sortByDoc, selectionLabel, encodeSession, decodeSession } from './multi.mjs';
import { deva, devaPieces } from './deva.mjs';
import { mergeInFile, splitInFile, findPassage, textNodesOf, snapOffset, offsetPlace, offsetToCount,
         alignedParts, locateParts, validId } from './restructure.mjs';

// The editing screen is made of this file and of smaller ones that it loads here. Each of those holds one
// part of the screen (a dialog and its buttons) and wires its own buttons. They take the shared state and
// helpers from core.mjs, and from this file the few functions marked `export` below. Because this file and
// they import each other, they may use those functions only when something is clicked, not while loading.
import './publish.mjs';
import './settings.mjs';
import './dataexport.mjs';
import './help.mjs';
import { selectedText, wordsOf, lookUpSelection } from './dictionary.mjs';
import { findTranslation, showTranslation, toggleTranslation } from './translation.mjs';

// ================================================================ helpers
// Passage ids without the part every passage shares (e.g. "SS." or "ch1."), for the passage list
let idPrefix = '';
const commonPrefix = ids => {
  if (ids.length < 2) return '';
  let p = ids[0];
  for (const id of ids) while (p && !id.startsWith(p)) p = p.slice(0, -1);
  const cut = p.search(/[._-]/);   // only the first part: SS.3.1.1 -> 3.1.1, ch1.12 -> 12
  return cut >= 0 ? p.slice(0, cut + 1) : '';
};
const shortId = id => idPrefix && id.startsWith(idPrefix) ? id.slice(idPrefix.length) : id;

// ================================================================ state
// ================================================================ loading

async function load() {
  const resp = await apiFetch('/api/config', {cache: 'no-store'});
  if (resp.status === 409) { location.replace('/choose'); return; }
  const info = await resp.json();
  S.folder = info.folder; S.version = info.version;
  S.cfg = info.config; S.gitOn = info.git; S.editionFile = S.cfg.edition; S.publishTo = info.publishTo; S.renameTo = info.renameTo || null;
  try { S.prefs = (await (await apiFetch('/api/prefs', {cache: 'no-store'})).json()).prefs || {}; } catch { S.prefs = {}; }
  applyLayoutPrefs();
  $('#section').textContent = `— ${info.project && info.project !== info.section ? info.project + ' / ' : ''}${info.section} · ${S.editionFile}`;
  S.section = info.section;
  S.mtime = info.mtimes[S.editionFile];
  S.mtimes = info.mtimes;
  S.raw = await fetchText(S.editionFile);
  S.origDoc = parseXML(S.raw, S.editionFile);
  S.doc = S.origDoc.cloneNode(true);
  S.span = scanRaw(S.raw);

  let settingsDoc = null;
  if (S.cfg.settingsFrom) {
    try { settingsDoc = parseXML(await fetchText(S.cfg.settingsFrom), S.cfg.settingsFrom); S.settingsSource = S.cfg.settingsFrom; }
    catch (e) { S.badFiles.push({file: S.cfg.settingsFrom, error: e.message}); }
  }
  if (!S.settingsSource) S.settingsSource = 'built-in defaults';
  let settings = readSettings(settingsDoc);
  if (S.cfg.collation) { settings = settingsFromConfig(S.cfg.collation, settings); S.settingsSource = 'editor.config.json (set in Settings)'; }
  const edSiglum = S.origDoc.querySelector('idno[type="siglum"]')?.textContent.trim() || 'Ed';
  S.edSiglum = edSiglum;
  S.stemmata = findStemmata(S.origDoc);
  $('#btn-stemma').hidden = !S.stemmata.stemmata.length && !S.stemmata.commented;
  findTranslation();
  S.collator = new Collator({settings, extraIgnore: S.cfg.collation?.ignoreTags ? [] : (S.cfg.extraIgnoreTags || []),
                             apparatusOpts: S.cfg.apparatus || {}, scriptNoteRules: S.cfg.scriptNoteRules || {},
                             editionFile: S.editionFile, editionSiglum: edSiglum});

  for (const f of S.cfg.witnesses || []) {
    try {
      const raw = await fetchText(f);
      const doc = parseXML(raw, f);
      S.collator.addFile(f, doc);
      S.witnesses.push({file: f, doc, raw, span: scanRaw(raw), mtime: S.mtimes[f], siglum: doc.querySelector('idno[type="siglum"]')?.textContent.trim() || f,
        title: doc.querySelector('titleStmt > title')?.textContent.trim().replace(/\s+/g, ' ') || f,
        manifest: doc.querySelector('facsimile graphic')?.getAttribute('url') || null});
    } catch (e) { S.badFiles.push({file: f, error: e.message}); }
  }
  S.collator.setEdition(S.doc);
  assignKeys(S.doc);
  S.baseProblems = new Set(noteProblems(S.origDoc));
  reindex();
  for (const so of teiEls(S.doc, 'standOff')) if (so.getAttribute('type') && so.getAttribute('type') !== 'apparatus') S.noteTypes.add(so.getAttribute('type'));
  ['Notes', 'Emendation', 'Testimonia', 'Parallels', 'Sources'].forEach(t => S.noteTypes.add(t));
  $('#note-types').replaceChildren(...[...S.noteTypes].sort().map(t => h('option', {value: t})));

  rememberOriginal();
  const last = store.get(S.editionFile + ':current');
  const sess = decodeSession(sessionGet(), S.blocks);
  S.several = sess.several;
  renderList();
  const first = S.byId.has(last) ? last : S.blocks[0];
  if (sess.several && sess.selection.length > 1) showSeveral(sess.selection, sess.selection.includes(first) ? first : sess.selection[0]);
  else openPassage(first);
  updateStatus();
  if (S.badFiles.length) toast(`Some files could not be read: ${S.badFiles.map(b => b.file).join(', ')}. See Settings.`, true, 9000);
  await offerRecovery();
  const done = sessionTake('renamed');
  if (done) toast(done, false, 12000);
  else await renameWorkingFile();
}

// ================================================================ the working file's name
// The working file used to be named …_new.xml; it is now …_working.xml, and the published file has the plain
// name. A section with a working file named in the old way is asked, when it is opened, whether to rename it
// (the server renames it with git mv and changes editor.config.json and the alignment files, in one commit).
// "Keep the old name" is remembered in this browser; Settings > Files still offers the rename.
const sessionTake = k => { try { const v = sessionStorage.getItem('sktedit:' + k); sessionStorage.removeItem('sktedit:' + k); return v; } catch { return null; } };
export async function renameWorkingFile(asked = false) {
  if (!S.renameTo) return;
  if (!asked && store.get(S.editionFile + ':keepName')) return;
  if (S.log.length || S.mode !== 'read') {
    if (asked) toast('Save your changes first: the file is renamed as it is on disk.', true, 7000);
    return;
  }
  const answer = await ask('Rename the working file?', [
    `The file you edit in this section is called ${S.editionFile}. Working files are now called …_working.xml, so that ` +
    `the name says it is the file you edit, and the published file has the plain name.`,
    h('p', {}, 'Rename it to ', h('b', {}, S.renameTo), `? The published file (${S.publishTo}) keeps its name. ` +
      'The editor renames the file with git, so that its history goes with it, and changes editor.config.json and the ' +
      'alignment files to the new name, all in one commit. Afterwards, commit and push as usual.')],
    [[asked ? 'later' : 'keep', asked ? 'Cancel' : 'Keep the old name'], ...(asked ? [] : [['later', 'Not now']]), ['rename', `Rename to ${S.renameTo}`, true]]);
  if (answer === 'keep') {
    store.set(S.editionFile + ':keepName', '1');
    toast('The working file keeps its name. Settings > Files still offers the rename.', false, 7000);
  }
  if (answer !== 'rename') return;
  let r;
  try { r = await postJSON('/api/rename-working', {file: S.editionFile, baseMtime: S.mtime}); }
  catch { r = {ok: false, errors: ['the local server did not answer. Is it still running?']}; }
  if (!r.ok) { toast('Not renamed: ' + (r.errors || []).join(' '), true, 15000); return; }
  const last = store.get(S.editionFile + ':current');      // the passage this browser had open
  if (last) store.set(r.edition + ':current', last);
  try { sessionStorage.setItem('sktedit:renamed', `Renamed: the working file is now ${r.edition}${commitNote(r)}. Publish still writes ${r.publishTo}.`); } catch { /* the page shows the new name anyway */ }
  location.reload();
}

function noteProblems(doc) {
  const ids = new Set();
  for (const el of doc.getElementsByTagNameNS(TEI_NS, '*')) { const i = xmlid(el); if (i) ids.add(i); }
  const out = [];
  for (const so of teiEls(doc, 'standOff')) {
    if (so.getAttribute('type') === 'apparatus') continue;
    for (const n of [...so.children].filter(c => c.localName === 'note'))
      for (const t of (n.getAttribute('target') || '').split(/\s+/).filter(Boolean))
        if (!ids.has(t.replace(/^#/, ''))) out.push(`note target ${t} matches no xml:id`);
  }
  return out;
}
function assignKeys(doc) {
  const sos = teiEls(doc, 'standOff');
  sos.forEach((so, i) => so.setAttribute(KEY_ATTR, String(i)));
  S.keysOk = sos.length === S.span.standOffs.length;
}

function reindex() {
  const index = doc => {
    const m = new Map();
    for (const el of doc.getElementsByTagNameNS(TEI_NS, '*')) { const id = xmlid(el); if (id) m.set(id, el); }
    return m;
  };
  S.byId = index(S.doc);
  S.origById = index(S.origDoc);
  const text = S.doc.getElementsByTagNameNS(TEI_NS, 'text')[0];
  const isBlock = el => ['lg', 'p', 'l'].includes(el.localName) && xmlid(el);
  S.blocks = [];
  for (const el of text.getElementsByTagNameNS(TEI_NS, '*')) {
    if (!isBlock(el)) continue;
    let p = el.parentNode, nested = false;
    while (p && p !== text) { if (p.nodeType === 1 && isBlock(p)) { nested = true; break; } p = p.parentNode; }
    if (nested) continue;
    S.blocks.push(xmlid(el));
    const div = el.closest ? el.closest('div') : null;
    const head = div ? [...div.children].find(c => c.localName === 'head') : null;
    S.chapter.set(xmlid(el), head ? head.textContent.trim().replace(/[\[\]]/g, '') : '');
  }
  idPrefix = S.cfg.idPrefix ?? commonPrefix(S.blocks);
  // Verses made of several passages: an <lg> without an xml:id that holds two or more passages, as in
  // <lg n="26"><lg xml:id="…21b">…</lg><lg xml:id="…28">…</lg></lg>. The passages stay apart, each with its
  // own apparatus (a witness may have them in different places); the list shows them together.
  S.groups = new Map();   // passage id -> {ids, n}
  const inWrapper = new Map();
  for (const id of S.blocks) {
    const p = S.byId.get(id).parentNode;
    if (p && p.nodeType === 1 && p.localName === 'lg' && !xmlid(p)) { if (!inWrapper.has(p)) inWrapper.set(p, []); inWrapper.get(p).push(id); }
  }
  for (const [p, ids] of inWrapper) if (ids.length > 1) { const g = {ids, n: p.getAttribute('n') || ''}; for (const id of ids) S.groups.set(id, g); }
}
const verseName = g => g.n ? `verse ${g.n}` : 'one verse';
const groupOfSelection = ids => { const g = S.groups.get(ids[0]); return g && g.ids.length === ids.length && g.ids.every((id, i) => id === ids[i]) ? g : null; };

// ================================================================ passage list
const firstWords = el => {
  const clone = el.cloneNode(true);
  for (const t of [...clone.getElementsByTagNameNS(TEI_NS, '*')].filter(e => ['trailer', 'label', 'note', 'head'].includes(e.localName))) t.remove();
  return clone.textContent.replace(/\s+/g, ' ').trim().split(' ').slice(0, 6).join(' ');
};
function renderList() {
  const box = $('#passage-list');
  const q = nfc($('#filter').value.trim().toLowerCase());
  const frag = document.createDocumentFragment();
  const dirty = computeDirty();
  let lastCh = null;
  for (const id of S.blocks) {
    const el = S.byId.get(id);
    const words = firstWords(el);
    if (q && !id.toLowerCase().includes(q) && !el.textContent.replace(/\s+/g, ' ').toLowerCase().includes(q)) continue;
    const ch = S.chapter.get(id);
    if (ch !== lastCh) { frag.append(h('div', {class: 'chapter'}, ch || '—')); lastCh = ch; }
    const sel = isMulti() && S.selection.includes(id);
    const grp = S.groups.get(id);
    const gcls = grp ? ' grp' + (grp.ids[0] === id ? ' gfirst' : '') + (grp.ids[grp.ids.length - 1] === id ? ' glast' : '') : '';
    frag.append(h('div', {class: 'pitem' + (id === S.current ? ' current' : '') + (sel ? ' selected' : '') + gcls, 'data-id': id, role: 'option',
                          title: grp ? `Part of ${verseName(grp)} (${grp.ids.map(shortId).join(' + ')}): a click shows the parts together` : null,
                          'aria-selected': String(sel || id === S.current), onclick: e => listClick(e, id)},
      h('input', {type: 'checkbox', class: 'pcheck', tabindex: '-1', 'aria-label': `Show ${id} with the others`, checked: sel || (S.several && id === S.current),
                  title: 'Show this passage together with the others (or Ctrl-click / Cmd-click the passage)'}),
      h('span', {class: 'pid'}, shortId(id)), h('span', {class: 'pwords'}, shown(words)),
      h('span', {class: 'mark' + (dirty.has(id) ? ' dirty' : ''), title: 'unsaved changes'})));
  }
  box.replaceChildren(frag);
  markScript(box);
  box.classList.toggle('several', S.several);
  box.querySelector('.current')?.scrollIntoView({block: 'nearest'});
  updateSeveralButton();
}
function markList() {
  const dirty = computeDirty();
  const multi = isMulti();
  for (const it of document.querySelectorAll('.pitem')) {
    const id = it.dataset.id;
    const sel = multi && S.selection.includes(id);
    it.classList.toggle('current', id === S.current);
    it.classList.toggle('selected', sel);
    it.setAttribute('aria-selected', String(sel || id === S.current));
    it.querySelector('.pcheck').checked = sel || (S.several && id === S.current);
    it.querySelector('.mark').classList.toggle('dirty', dirty.has(id));
  }
  $('#passage-list').classList.toggle('several', S.several);
  for (const m of document.querySelectorAll('#passage .mhead .mark, #apparatus .ghead .mark')) m.classList.toggle('dirty', dirty.has(m.dataset.id));
  updateSeveralButton();
}

// ================================================================ several passages at once
// A plain click shows one passage; Shift-click a range, Ctrl/Cmd-click (or the tick box, with "Show several" on)
// adds or removes one. Editing works on one passage at a time: click a passage's heading to open it alone.
export const isMulti = () => S.selection.length > 1;
const sessionKey = () => 'sktedit:' + S.editionFile + ':several';
function sessionGet() { try { return sessionStorage.getItem(sessionKey()); } catch { return null; } }
function rememberSelection() {
  try { sessionStorage.setItem(sessionKey(), encodeSession({several: S.several, selection: isMulti() ? S.selection : []})); } catch { /* ignore */ }
}
function updateSeveralButton() {
  const b = $('#btn-several');
  b.setAttribute('aria-pressed', String(S.several));
  b.textContent = S.several ? 'Show several ✓' : 'Show several';
  $('#sel-count').textContent = isMulti() ? `${S.selection.length} shown` : S.several ? 'tick passages, or Shift-click' : '';
}
function listClick(e, id) {
  if (S.mode !== 'read') { e.preventDefault(); toast('Finish or cancel the current edit first.', true); markList(); return; }
  const onBox = e.target.classList?.contains('pcheck');
  const toggle = e.ctrlKey || e.metaKey || onBox;
  const shift = e.shiftKey;
  if (!toggle && !shift) {
    const grp = S.groups.get(id);   // a verse of several passages is shown whole
    if (grp) showSeveral(grp.ids, id, {keepScroll: true}); else openPassage(id);
    return;
  }
  if (shift) window.getSelection()?.removeAllRanges();   // Shift-click selects text in the list otherwise
  const order = [...document.querySelectorAll('#passage-list .pitem')].map(x => x.dataset.id);
  const r = clickSelect({selection: S.selection.length ? S.selection : [S.current], anchor: S.anchor ?? S.current,
                         order, all: S.blocks, id, shift, toggle});
  if (!S.several) { S.several = true; }
  S.anchor = r.anchor;
  if (r.selection.length < 2) openPassage(r.selection[0], {keepAnchor: true});
  else showSeveral(r.selection, r.focus, {keepScroll: true, keepAnchor: true});
}
function setSeveral(on) {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  S.several = on;
  if (!on && isMulti()) openPassage(S.current);
  else { rememberSelection(); markList(); }
}
// the controls above the text: the editing tools for one passage, or the way back to one passage
function setMultiUI(multi) {
  $('#centre').classList.toggle('multi', multi);
  $('#reading-tools').hidden = multi;
  $('#multi-tools').hidden = !multi;
  $('#wit-scope').textContent = multi ? 'these passages' : 'this passage';
  $('#btn-prev').hidden = multi; $('#btn-next').hidden = multi;
  $('#btn-align').hidden = multi;
}
function showSeveral(ids, focus, opts = {}) {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  ids = sortByDoc(ids.filter(id => S.byId.has(id)), S.blocks);
  if (ids.length < 2) { openPassage(ids[0] || focus); return; }
  dropBatch();
  S.selection = ids;
  S.current = ids.includes(focus) ? focus : ids[0];
  if (!opts.keepAnchor) S.anchor = S.current;
  store.set(S.editionFile + ':current', S.current);
  rememberSelection();
  setMultiUI(true);
  $('#passage-id').textContent = selectionLabel(ids, S.blocks);
  const grp = groupOfSelection(ids);
  $('#passage-chapter').textContent = grp ? `${verseName(grp)}, in ${ids.length} passages` : `${ids.length} passages`;
  focused = null;
  S.appRanges = [];
  renderPassage(); renderNotes(); renderWitnesses(); showTranslation();
  renderApparatusGroups();
  collateMulti();
  markList(); updateStatus();
  if (!opts.keepScroll) document.querySelector(`.pitem[data-id="${CSS.escape(S.current)}"]`)?.scrollIntoView({block: 'nearest'});
}
// re-show whatever is shown now (after a save, undo …)
function refreshView() {
  if (isMulti() && S.selection.every(id => S.byId.has(id))) showSeveral(S.selection, S.current, {keepScroll: true, keepAnchor: true});
  else openPassage(S.byId.has(S.current) ? S.current : S.blocks[0], {keepScroll: true});
}
const needOne = () => { toast('This works on one passage at a time: click a passage’s heading (its id) to open it alone.', false, 5000); };

// What became of a save's git commit, for the message after the save. A commit that git refused is
// said plainly and stays in the status line until a later commit succeeds, since that save is then
// not in the history (and cannot be reverted there).
export function commitNote(resp) {
  if (resp.commit) S.gitProblem = null;
  else if (resp.commitError) S.gitProblem = resp.commitError;
  updateStatus();
  return resp.commit ? ` — git commit ${resp.commit}`
    : resp.commitError ? ` — but NOT committed to git: ${resp.commitError}` : '';
}
const commitBad = resp => Boolean(resp.commitError);
const commitWait = (resp, ms) => resp.commitError ? Math.max(ms, 15000) : ms;

// ================================================================ dirty tracking
let origSer = new Map(), origNotes = new Map();
const notesByPassage = doc => {
  const m = new Map();
  for (const so of teiEls(doc, 'standOff')) {
    const c = (so.getAttribute('corresp') || '').replace(/^#/, '');
    m.set(c, (m.get(c) || '') + serializeEl(so));
  }
  return m;
};
function rememberOriginal() {
  origSer = new Map(S.blocks.map(id => [id, S.origById.get(id) ? serializeEl(S.origById.get(id)) : null]));
  origNotes = notesByPassage(S.origDoc);
}
function computeDirty() {
  const set = new Set();
  if (!S.log.length) return set;
  for (const id of S.blocks) { const el = S.byId.get(id); if (el && serializeEl(el) !== origSer.get(id)) set.add(id); }
  const cur = notesByPassage(S.doc);
  for (const k of new Set([...cur.keys(), ...origNotes.keys()])) if (cur.get(k) !== origNotes.get(k)) set.add(k);
  return set;
}

export function updateStatus() {
  const n = S.log.length;
  const st = $('#status');
  // a dot before the title shows unsaved changes even when the tab is behind others
  const title = `${n ? '● ' : ''}${S.section} · Saktumiva editor`;
  if (S.section && document.title !== title) document.title = title;
  if (n) { st.textContent = `${n} unsaved change${n > 1 ? 's' : ''}`; st.className = 'status dirty'; }
  else if (S.gitProblem) { st.textContent = 'Saved, but not committed to git'; st.className = 'status dirty'; }
  else { st.textContent = S.gitOn ? 'All saved' : 'All saved (no git)'; st.className = 'status saved'; }
  st.title = !n && S.gitProblem ? `git refused the last commit: ${S.gitProblem}. Commit the files yourself once git works again.` : '';
  $('#btn-save').disabled = n === 0 || S.mode !== 'read';
  $('#btn-publish').disabled = S.mode !== 'read' && S.mode !== 'publish';
  $('#btn-align').disabled = S.mode !== 'read' || isMulti() || !S.results.get(S.current)?.res.alignXML;
  $('#btn-undo').disabled = !S.undo.length || S.mode !== 'read';
  $('#btn-redo').disabled = !S.redo.length || S.mode !== 'read';
}

// ================================================================ unsaved changes kept safe
// While there are unsaved changes, the edition as it stands in this window is sent to the local server
// every few seconds, which keeps it with the editor's own files (not in the project). If the browser
// crashes or the window is closed, the changes are offered again when the section is next opened.
// Text being typed in a passage that is still open for editing is not part of it until "Done".
const RECOVERY_EVERY = 5000;
let recoveryOn = false, recoveryBusy = false, recoveryStored = false, recoverySent = null;
const clearRecovery = () => { recoveryStored = false; return postJSON('/api/recovery', {clear: true}).catch(() => {}); };
async function keepRecovery() {
  if (!recoveryOn || recoveryBusy) return;
  recoveryBusy = true;
  try {
    if (!S.log.length) { recoverySent = null; if (recoveryStored) await clearRecovery(); return; }
    const doc = new XMLSerializer().serializeToString(S.doc);
    if (doc === recoverySent) return;
    let content = null;
    try { content = buildRaw().content; } catch { /* the copy can still be restored into this file */ }
    const r = await postJSON('/api/recovery', {file: S.editionFile, base: S.mtime, doc, content, log: S.log});
    if (r.ok) { recoverySent = doc; recoveryStored = true; }
  } catch { /* the server is not answering: try again next time */ }
  finally { recoveryBusy = false; }
}
setInterval(keepRecovery, RECOVERY_EVERY);

const contentOf = stamp => String(stamp || '').split('-').slice(1).join('-');   // the fingerprint in a file's version
async function saveCopy(content) {
  let r;
  try { r = await postJSON('/api/save-copy', {file: S.editionFile, content}); }
  catch { r = {ok: false, errors: ['the local server did not answer. Is it still running?']}; }
  if (!r.ok) { toast('No copy was saved: ' + (r.errors || []).join(' '), true, 12000); return false; }
  toast(`Your version is saved as ${r.copy}, beside ${S.editionFile} (not in git). Compare the two files to bring your changes over.`, false, 20000);
  return true;
}
async function offerRecovery() {
  let rec = null;
  try { rec = (await (await apiFetch('/api/recovery', {cache: 'no-store'})).json()).recovery; } catch { /* none */ }
  recoveryOn = true;
  if (!rec || rec.file !== S.editionFile || !rec.log?.length) return;
  if (rec.content === S.raw) { await clearRecovery(); return; }   // they were saved after all
  const n = rec.log.length, what = `${n} unsaved change${n > 1 ? 's' : ''}`;
  const list = h('ul', {}, ...rec.log.slice(-8).map(l => h('li', {}, l)));
  const found = `The editor was last closed with ${what} to ${S.editionFile} (kept at ${rec.saved})${n > 8 ? '. The last of them:' : ':'}`;
  let doc = null;
  if (contentOf(rec.base) && contentOf(rec.base) === contentOf(S.mtime)) try { doc = parseXML(rec.doc, S.editionFile); } catch { /* not usable */ }
  if (doc) {
    const a = await ask('Unsaved changes found', [found, list, 'Restored changes are still unsaved: look them over, then Save.'],
      [['discard', 'Discard them'], ['restore', 'Restore them', true]]);
    if (a === 'restore') return restoreRecovery(doc, rec.log);
    if (a !== 'discard') return;
  } else if (rec.content) {
    const a = await ask('Unsaved changes found', [found, list,
      `${S.editionFile} has changed on disk since then, so they cannot be put back into it. They can be saved as a separate file beside it, for you to compare.`],
      [['discard', 'Discard them'], ['copy', 'Save them as a copy', true]]);
    if (a !== 'discard' && !(a === 'copy' && await saveCopy(rec.content))) return;   // not decided, or not written: ask again next time
  }
  await clearRecovery();
}
function restoreRecovery(doc, log) {
  S.undo.push({doc: S.doc.cloneNode(true), current: S.current, selection: [...S.selection], log: []});
  S.redo = [];
  S.doc = doc; S.log = [...log];
  S.collator.setEdition(S.doc);
  reindex();
  recoveryStored = true;
  renderList();
  const sel = S.selection.filter(id => S.byId.has(id));
  if (sel.length > 1) showSeveral(sel, S.byId.has(S.current) ? S.current : sel[0]);
  else openPassage(S.byId.has(S.current) ? S.current : S.blocks[0]);
  markList(); updateStatus();
  toast(`${log.length} unsaved change${log.length > 1 ? 's' : ''} restored. Undo takes them all away again.`, false, 8000);
}

// ================================================================ undo
function snapshot(label) {
  S.undo.push({doc: S.doc.cloneNode(true), current: S.current, selection: [...S.selection], log: [...S.log]});
  if (S.undo.length > 100) S.undo.shift();
  S.redo = [];
  S.log.push(label);
}
function swapDoc(entry, toStack) {
  toStack.push({doc: S.doc.cloneNode(true), current: S.current, selection: [...S.selection], log: [...S.log]});
  S.doc = entry.doc; S.log = entry.log;
  S.collator.setEdition(S.doc);
  reindex();
  // back to the view in which the change was made: one passage, or the same several
  const sel = (entry.selection || []).filter(id => S.byId.has(id));
  if (sel.length > 1) showSeveral(sel, entry.current, {keepScroll: true});
  else openPassage(S.byId.has(entry.current) ? entry.current : S.current, {keepScroll: true});
  markList(); updateStatus();
}
const doUndo = () => { if (S.undo.length && S.mode === 'read') { swapDoc(S.undo.pop(), S.redo); toast('Undone.'); } };
const doRedo = () => { if (S.redo.length && S.mode === 'read') { swapDoc(S.redo.pop(), S.undo); toast('Redone.'); } };

function changed(id) {
  S.collator.setEdition(S.doc); // the edition element objects are live, but refresh the text map
  if (isMulti()) {
    S.appRanges = S.appRanges.filter(a => a.pid !== id);   // its apparatus is out of date until collated again
    renderPassage(); renderNotes(); collateMulti(); markList(); updateStatus();
    return;
  }
  $('#collate-status').textContent = 'collating…';
  renderPassage(); collateCurrent(); renderNotes(); markList(); updateStatus();
}

// ================================================================ rendering the passage (read mode)
const CHIP = {
  caesura: () => '', anchor: el => '', gap: el => '‡'.repeat(parseInt(el.getAttribute('quantity')) || 1),
  metamark: el => '※', pb: el => `[${el.getAttribute('n') || 'pb'}]`, lb: () => '', cb: () => ''
};
const MUTED = new Set(['trailer', 'label', 'head', 'note']);
const SPANCLASS = {pc: 'pc', unclear: 'unclear', sic: 'sic', damage: 'damage', supplied: 'supplied', surplus: 'surplus', foreign: 'foreign'};

// ---------------------------------------------------------------- script of the reading text (display only)
// The TEI is in IAST. With Devanagari chosen, the reading text is converted for display, in read mode only:
// Edit text, TEI source and the aligner show IAST. In the centre panel each HTML text node keeps its TEI
// text node (S.t2h / S.h2t); S.off translates offsets between the two (TEI: IAST, shown: Devanagari).
const devaOn = () => S.prefs?.script === 'deva' && S.mode === 'read';
const shown = s => devaOn() ? deva(s) : s;
const markScript = el => el.classList.toggle('deva', devaOn());
export const sourceOff = (hn, j) => S.off?.get(hn)?.toSource(j) ?? j;
// an offset in a TEI text node -> in its HTML text node; dir -1 / 1 moves to the start / end of the akṣara
function shownOff(hn, i, dir = 0) {
  const p = S.off?.get(hn);
  if (!p) return i;
  let j = p.toShown(i);
  if (dir < 0) while (j > 0 && !p.bound(j)) j--;
  else if (dir > 0) while (j < hn.data.length && !p.bound(j)) j++;
  return j;
}
const xmlLang = el => el.getAttributeNS('http://www.w3.org/XML/1998/namespace', 'lang') || el.getAttribute('xml:lang') || '';
// only Sanskrit is converted: text in an element with another xml:lang (en, la, hi-Dev …) is left alone
// (only a lang set inside root counts: the page itself is lang="en")
const isSanskrit = (t, root) => { const el = t.parentElement.closest('[lang]'); return !el || !root.contains(el) || el === root || /^sa(-|$)/i.test(el.lang); };
// Convert the text nodes under root (those that keep() accepts) to Devanagari, a line or paragraph at a
// time, so that a word divided between spans is converted whole. -> Map(text node -> offset translation)
function toDevanagari(root, keep = () => true) {
  const groups = [];
  let cur = null, curBlock;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const t = w.currentNode;
    if (!keep(t) || !isSanskrit(t, root)) { cur = null; continue; }
    const block = t.parentElement.closest('div');
    if (!cur || block !== curBlock) { cur = []; groups.push(cur); curBlock = block; }
    cur.push(t);
  }
  const off = new Map();
  for (const g of groups) devaPieces(g.map(t => t.data)).forEach((p, k) => { g[k].data = p.text; off.set(g[k], p); });
  return off;
}
// in the centre panel: the edition's text, not notes or the headings of the several-passages view
const passageKeep = t => S.h2t.has(t) && !t.parentElement.closest('.note, .mhead');

function renderTEI(node, anchorLabels) {
  if (node.nodeType === 3) {
    const t = document.createTextNode(node.data);
    S.t2h.set(node, t); S.h2t.set(t, node);
    return t;
  }
  if (node.nodeType !== 1) return null;
  const n = node.localName;
  let el;
  if (n in CHIP) {
    el = h('span', {class: `chip ${n}`, 'data-label': CHIP[n](node), title: n === 'metamark' ? `metamark ${node.getAttribute('function') || ''}` : n === 'pb' ? 'page break' : null});
    if (n === 'anchor') {
      const id = xmlid(node);
      el.dataset.label = anchorLabels.get(id) || '•';
      el.dataset.anchor = id || '';
      el.title = id ? `note ${id}` : 'anchor';
    }
    return el;
  }
  if (n === 'lg') el = h('div', {class: 'lg'});
  else if (n === 'l') el = h('div', {class: 'l'});
  else if (n === 'p') el = h('div', {class: 'p'});
  else if (MUTED.has(n)) el = h('div', {class: n});
  else el = h('span', {class: SPANCLASS[n] || `tei-${n}`, title: ['unclear', 'sic', 'damage', 'supplied', 'surplus'].includes(n) ? n : null});
  const lang = xmlLang(node);
  if (lang) el.lang = lang;   // English trailers and notes stay as they are in Devanagari
  for (const c of node.childNodes) { const r = renderTEI(c, anchorLabels); if (r) el.append(r); }
  return el;
}

const anchorLabelsFor = el => {
  const m = new Map();
  teiEls(el, 'anchor').forEach((a, i) => { const id = xmlid(a); if (id) m.set(id, String(i + 1)); });
  return m;
};

// a passage's heading in the several-passages view: its id (click: open it alone), status and unsaved mark
function passageHeading(id, cls) {
  return h('div', {class: cls, 'data-id': id},
    h('button', {class: 'mopen', title: `Open ${id} alone, to edit it, its notes or its alignment`, onclick: () => openPassage(id)}, id),
    h('span', {class: 'mstatus muted', 'data-id': id}, multiStatus.get(id) || ''),
    h('span', {class: 'mark', 'data-id': id, title: 'unsaved changes'}));
}
function renderPassage() {
  const box = $('#passage');
  box.classList.remove('editing');
  S.t2h = new Map(); S.h2t = new Map(); S.off = new Map();
  markScript(box);
  if (isMulti()) {
    box.replaceChildren(...S.selection.map(id => {
      const el = S.byId.get(id);
      return h('section', {class: 'mpass', 'data-id': id}, passageHeading(id, 'mhead'),
        !el ? h('p', {class: 'muted'}, 'Passage not found.')
          : el.textContent.trim() ? renderTEI(el, anchorLabelsFor(el)) : h('p', {class: 'muted empty'}, '(no text)'));
    }));
    if (devaOn()) S.off = toDevanagari(box, passageKeep);
    paintHighlights();
    return;
  }
  const el = S.byId.get(S.current);
  if (!el) { box.replaceChildren(h('p', {class: 'muted'}, 'Passage not found.')); return; }
  box.replaceChildren(renderTEI(el, anchorLabelsFor(el)));
  if (devaOn()) S.off = toDevanagari(box, passageKeep);
  paintHighlights();
}

function openPassage(id, opts = {}) {
  if (!id) return;
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  if (isMulti()) dropBatch();
  S.current = id;
  S.selection = [id];
  if (!opts.keepAnchor) S.anchor = id;
  rememberSelection();
  setMultiUI(false);
  store.set(S.editionFile + ':current', id);
  $('#passage-id').textContent = id;
  $('#passage-chapter').textContent = S.chapter.get(id) || '';
  const i = S.blocks.indexOf(id);
  $('#btn-prev').disabled = i <= 0; $('#btn-next').disabled = i >= S.blocks.length - 1;
  renderPassage(); renderNotes(); renderWitnesses(); showTranslation();
  $('#apparatus').replaceChildren(); S.appRanges = []; focused = null;
  $('#collate-status').textContent = '';
  collateCurrent();
  markList();
  if (!opts.keepScroll) document.querySelector(`.pitem[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({block: 'nearest'});
}
const go = d => { if (isMulti()) return; const i = S.blocks.indexOf(S.current) + d; if (i >= 0 && i < S.blocks.length) openPassage(S.blocks[i]); };

// ================================================================ collation + apparatus
// Order of preference: this session's results, the editor's own cache, an existing
// Saktumiva alignment file that still matches the text, and finally a fresh alignment.
const hex = buf => [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
async function cacheKey(ser, id) {
  const wits = S.witnesses.map(w => { const el = witPassage(w.doc, id); return el ? serializeEl(el) : ''; });
  const data = [ser, S.collator.signature(), ...wits].join('\u0000');
  return hex(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(data)));
}
// fresh: collate again even where a current alignment file or cached result exists (hand-corrected
// alignments are still used); for Publish's "Collate all passages afresh"
export async function getResult(id, {priority = 'high', onProgress, fresh = false} = {}) {
  const el = S.byId.get(id); if (!el) return null;
  const ser = serializeEl(el);
  const mem = S.results.get(id);
  if (mem && mem.hash === ser && !(fresh && mem.res?.source !== 'collated' && !mem.res?.corrected)) return mem.res;
  const key = await cacheKey(ser, id);
  if (fresh) return computeResult(id, ser, key, {priority, onProgress, fresh});
  // share one computation between simultaneous requests for the same passage text
  const inflight = S.inflight.get(key);
  const RANK = {low: 0, batch: 1, high: 1};   // a batch job still running when its passage is opened alone is reused
  if (inflight && RANK[inflight.priority] >= RANK[priority]) return inflight.promise;
  const promise = computeResult(id, ser, key, {priority, onProgress});
  S.inflight.set(key, {priority, promise});
  try { return await promise; } finally { if (S.inflight.get(key)?.promise === promise) S.inflight.delete(key); }
}
async function computeResult(id, ser, key, {priority, onProgress, fresh = false}) {
  const t0 = performance.now();
  let res = null;
  const finish = (r, source, alignXML) => { r.source = source; r.alignXML = alignXML; r.ms = Math.round(performance.now() - t0); return r; };
  let staleCorrected = false;
  if (S.cfg.alignmentsDir && !S.forceFresh.has(id)) {
    let x = await alignFileText(id);
    if (x) {
      try {
        let r = S.collator.apparatus(id, x);
        // witnesses that now have this passage but are not in the alignment (e.g. ids added since).
        // A witness may be there under other names (Hac and Hpc for H): see alignmentHasWitness
        const missing = r.rows ? S.witnesses.filter(w => witPassage(w.doc, id) && !alignmentHasWitness(r, w)) : [];
        // a corrected alignment containing text of an element now ignored (e.g. <trailer>): remove that text, keep the corrections
        if (r.corrected && !r.compat.ok && !missing.length) {
          let y = null, r2 = null;
          try { y = S.collator.adaptIgnored(id, x); r2 = y && S.collator.apparatus(id, y); } catch (e) { console.warn('could not adapt', id, e); }
          if (r2 && !r2.error && !r2.mismatch && !r2.witMismatch && r2.compat.ok) {
            const resp = await (await apiFetch('/api/alignments', {method: 'POST', headers: {'Content-Type': 'application/json'},
              body: JSON.stringify({alignments: {[id]: y}, message: `Alignment for ${id}: text of newly ignored XML elements removed (hand corrections kept)`})})).json().catch(() => ({ok: false}));
            if (resp.ok) { S.alignFile.set(id, y); x = y; r = r2; }
          }
        }
        const current = !r.error && !r.mismatch && !r.witMismatch && !missing.length;
        if (current && (r.compat.ok || r.corrected) && (!fresh || r.corrected)) res = finish(r, 'file', x);
        else if (r.corrected) staleCorrected = true;
      } catch { /* unreadable alignment file: collate afresh */ }
    }
  }
  if (!res && !fresh) try {
    const c = await apiFetch(`/api/cache?block=${encodeURIComponent(id)}&key=${key}`, {cache: 'no-store'});
    if (c.ok) { const x = await c.text(); const r = S.collator.apparatus(id, x); if (!r.error && !r.mismatch && r.compat.ok) res = finish(r, 'cache', x); }
  } catch { /* no cache */ }
  if (!res) {
    const a = await S.collator.align(id, {priority, onProgress});
    if (!a) return null;              // a look-ahead that was interrupted
    if (a.none) res = finish(a, 'none', null);
    else {
      res = finish(S.collator.apparatus(id, a.alignXML), 'collated', a.alignXML);
      apiFetch('/api/cache', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({block: id, key, xml: a.alignXML})}).catch(() => {});
    }
  }
  res.staleCorrected = staleCorrected && res.source !== 'file';
  if (serializeEl(S.byId.get(id)) === ser) S.results.set(id, {hash: ser, res});
  return res;
}
// the passage's alignment file as it is on disk (null if there is none); fetched once per session
export async function alignFileText(id) {
  if (S.alignFile.has(id)) return S.alignFile.get(id);
  let x = null;
  try { x = await fetchText(`${S.cfg.alignmentsDir}/${id}.xml`); } catch { x = null; }
  S.alignFile.set(id, x);
  return x;
}
const fileIsCorrected = id => /<change[^>]*type="hand-corrected"/.test(S.alignFile.get(id) || '');

let collateTimer;
function collateCurrent() {
  clearTimeout(collateTimer);
  collateTimer = setTimeout(async () => {
    const id = S.current, el = S.byId.get(id);
    if (!el) return;
    const ser = serializeEl(el);
    if (!(S.results.get(id)?.hash === ser)) $('#collate-status').textContent = 'collating…';
    try {
      const res = await getResult(id, {priority: 'high', onProgress: p => { if (S.current === id && !isMulti()) $('#collate-status').textContent = `collating… ${Math.round(p * 100)}%`; }});
      if (!res) return;
      if (S.current === id && !isMulti() && serializeEl(S.byId.get(id)) === ser) { showApparatus(id, res); lookAhead(); }
    } catch (e) {
      console.error(e);
      if (S.current === id && !isMulti()) { $('#collate-status').textContent = ''; $('#apparatus').replaceChildren(h('p', {class: 'error'}, 'Collation failed: ' + e.message)); }
    }
  }, 120);
}
// quietly prepare the next two passages
async function lookAhead() {
  await flushAlignments();
  const i = S.blocks.indexOf(S.current);
  for (const id of S.blocks.slice(i + 1, i + 3)) { try { await getResult(id, {priority: 'low'}); } catch { /* ignore */ } }
}

// alignment files for saved passages whose collation was not ready at save time
let flushing = false;
async function flushAlignments() {
  if (flushing || !S.pendingAlign.size || S.cfg.writeAlignments === false) return;
  flushing = true;
  try {
    for (const id of [...S.pendingAlign]) {
      if (serializeEl(S.byId.get(id)) !== origSer.get(id)) { S.pendingAlign.delete(id); continue; } // edited again: next save handles it
      let res = null;
      try { res = await getResult(id, {priority: 'low'}); } catch { S.pendingAlign.delete(id); continue; }
      if (!res) continue;                     // interrupted; try again later
      S.pendingAlign.delete(id);
      if (!res.alignXML || serializeEl(S.byId.get(id)) !== origSer.get(id)) continue;
      S.alignFile.set(id, res.alignXML);
      const r = await (await apiFetch('/api/alignments', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({alignments: {[id]: res.alignXML}, message: `Alignment for ${id} (generated)`})})).json().catch(() => ({ok: false}));
      if (!r.ok) console.warn('alignment not written', id, r);
      else if (r.commitError) commitNote(r);
    }
  } finally { flushing = false; }
}

const sigla = str => (str || '').split(/\s+/).filter(Boolean).map(s => s.replace(/^#/, '')).join(' ');
const readingText = el => el.textContent.replace(/\s+/g, ' ').trim();
// A reading as shown in the apparatus: its text, with the markup that sets it apart from the lemma made visible
// ((unclear), […] for a gap, ¿sic? …, as on the published page). The marks are drawn by the style sheet, so they
// are not part of the text. Breaks and other layout are not shown.
const RDGMARK = {unclear: 'unclear', sic: 'sic', corr: 'corrected by the transcriber', ex: 'abbreviation expanded', supplied: 'supplied',
  surplus: 'surplus', damage: 'damaged', damageSpan: 'damage begins here', add: 'added', del: 'deleted', mod: 'altered by the scribe', gap: 'gap'};
function readingMarkTitle(el) {
  const g = a => el.getAttribute(a);
  const size = g('extent') || g('n') || g('quantity');
  const measure = el.localName === 'gap' && size ? ` of ${size}${g('unit') ? ' ' + g('unit') : ''}` : '';
  const why = [g('reason'), g('ana')].filter(Boolean).join('; ');
  return RDGMARK[el.localName] + measure + (why ? ` (${why})` : '');
}
function readingNodes(rdg) {
  const root = h('span', {class: 'rtext'});
  const walk = (node, into) => {
    for (const c of node.childNodes) {
      if (c.nodeType === 3) { into.append(c.data.replace(/\s+/g, ' ')); continue; }
      if (c.nodeType !== 1) continue;
      const n = c.localName;
      const el = Object.hasOwn(RDGMARK, n) ? h('span', {class: `m-${n}`, title: readingMarkTitle(c)}) : h('span');
      const lang = xmlLang(c);
      if (lang) el.lang = lang;
      walk(c, el);
      if (el.className || el.childNodes.length) into.append(el);
    }
  };
  walk(rdg, root);
  if (devaOn()) {
    const marked = [...root.querySelectorAll('[class^="m-"]')].filter(e => e.textContent.trim());
    const off = toDevanagari(root);
    // an akṣara is shown where it begins: if that leaves a mark empty (catur(bh)bhiḥ), mark the whole akṣara
    for (const el of marked) {
      if (el.textContent.trim()) continue;
      const before = [...off.keys()].filter(t => t.data && (t.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)).pop();
      if (!before) continue;
      let j = before.data.length - 1;
      while (j > 0 && !off.get(before).bound(j)) j--;
      el.append(before.data.slice(j));
      before.data = before.data.slice(0, j);
    }
  }
  return root;
}

// The apparatus of one passage: its entries, and the TEI ranges of their lemmata (for highlighting and "use")
function apparatusContent(id, res) {
  if (res.none) return {nodes: [h('p', {class: 'muted'}, res.reason)], status: '', ranges: [], legend: []};
  if (res.error) return {nodes: [h('p', {class: 'error'}, res.error)], status: '', ranges: [], legend: []};
  const status = S.mode === 'align' ? 'following your corrections'
    : res.source === 'collated' ? `collated in ${(res.ms / 1000).toFixed(1)} s`
    : res.source === 'file' ? (res.corrected ? 'from your corrected alignment' : 'from the existing alignment file') : 'collated (cached)';
  const passageEl = S.byId.get(id);
  const ignore = new Set(S.collator.ignore);
  const nodes = [], ranges = [];
  const apps = [...res.listApp.children].filter(a => a.localName === 'app');
  const omissions = [...res.listApp.children].filter(a => a.localName === 'listApp');
  if (!apps.length) nodes.push(h('p', {class: 'muted'}, 'No variants: all witnesses agree with the text.'));
  apps.forEach((app, i) => {
    const loc = (app.getAttribute('loc') || '0,0').split(',').map(Number);
    const r = rangeFromCoords(loc, passageEl, ignore);
    let range = null;
    if (r) { range = S.doc.createRange(); range.setStart(r.sNode, r.sOff); range.setEnd(r.eNode, r.eOff); }
    ranges.push({app, range, i, pid: id, key: appKey(id, i)});
    nodes.push(renderApp(app, i, id));
  });
  for (const om of omissions) for (const app of [...om.children]) nodes.push(h('div', {class: 'app'}, h('span', {class: 'muted'}, 'Long omission: '),
     h('span', {class: 'lem'}, shown(readingText(app.querySelector('lem')))), h('span', {class: 'bracket'}, ' ] om. '), h('span', {class: 'sig'}, sigla(app.querySelector('rdg')?.getAttribute('wit')))));
  const legend = res.listWit ? [...res.listWit.querySelectorAll(':scope > witness')].map(w => `${w.getAttribute('xml:id') || xmlid(w)} = ${w.querySelector('expan')?.textContent.trim() || ''}`) : [];
  if (res.warnings?.length) nodes.push(h('p', {class: 'muted'}, 'Collation warnings: ' + res.warnings.join('; ')));
  if (res.source === 'file' && res.corrected && res.compat && !res.compat.ok) nodes.unshift(h('p', {class: 'muted'}, 'Your corrected alignment was made with other collation settings (' + res.compat.why.join('; ') + '). It is used as it is.'));
  if (res.staleCorrected) nodes.unshift(h('p', {class: 'error'}, 'Your corrected alignment for this passage no longer fits its text (the text or a witness has changed). This is a fresh collation; use “Correct alignment” to redo the corrections.'));
  return {nodes, status, ranges, legend};
}

function showApparatus(id, res) {
  const box = $('#apparatus');
  const c = apparatusContent(id, res);
  S.appRanges = c.ranges;
  $('#collate-status').textContent = c.status;
  $('#btn-align').disabled = !res.alignXML || S.mode !== 'read';
  if (c.legend.length) c.nodes.push(h('div', {class: 'legend'}, c.legend.join(' · ')));
  box.replaceChildren(...c.nodes);
  markScript(box);
  paintHighlights();
}

// ---------------------------------------------------------------- the apparatus of several passages
// One group per passage, in document order. Each group fills in when its passage is ready, so a
// passage that has to be collated afresh does not hold up the others.
const multiStatus = new Map();    // passage id -> what its heading says (waiting, collating 40%, collated …)
const multiLegend = new Map();    // siglum -> "K = Kathmandu …", for all the passages shown
let multiRun = 0;
function setMultiStatus(id, text, cls = '') {
  multiStatus.set(id, text);
  for (const el of document.querySelectorAll(`.mstatus[data-id="${CSS.escape(id)}"]`)) { el.textContent = text; el.className = 'mstatus muted ' + cls; }
}
function renderApparatusGroups() {
  multiLegend.clear();
  $('#apparatus').replaceChildren(...S.selection.map(id => h('section', {class: 'appgroup', 'data-id': id},
    passageHeading(id, 'ghead'), h('div', {class: 'gbody'}, h('p', {class: 'muted'}, '…')))), h('div', {class: 'legend', id: 'multi-legend'}));
}
function showApparatusGroup(id, res) {
  const g = document.querySelector(`#apparatus .appgroup[data-id="${CSS.escape(id)}"] .gbody`);
  if (!g) return;
  const c = apparatusContent(id, res);
  S.appRanges = [...S.appRanges.filter(a => a.pid !== id), ...c.ranges];
  g.replaceChildren(...c.nodes);
  markScript($('#apparatus'));
  setMultiStatus(id, c.status || (res.none ? 'not collated' : ''), 'ok');
  for (const l of c.legend) multiLegend.set(l.split(' = ')[0], l);
  const lg = $('#multi-legend');
  if (lg) lg.textContent = [...multiLegend.values()].join(' · ');
  paintHighlights();
}
function multiProgress() {
  const n = S.selection.length, ready = S.selection.filter(id => S.results.get(id)?.hash === serializeEl(S.byId.get(id))).length;
  $('#collate-status').textContent = ready === n ? `all ${n} passages ready` : `${ready} of ${n} passages ready`;
}
// collate the passages shown (those not ready yet), all at once: ready ones appear at once, the others as they finish
function collateMulti() {
  const run = ++multiRun;
  const ids = [...S.selection];
  for (const id of ids) {
    const el = S.byId.get(id);
    if (!el) continue;
    const ser = serializeEl(el);
    const mem = S.results.get(id);
    if (mem && mem.hash === ser) { showApparatusGroup(id, mem.res); continue; }
    setMultiStatus(id, 'waiting…', 'busy');
    document.querySelector(`#apparatus .appgroup[data-id="${CSS.escape(id)}"] .gbody`)?.replaceChildren(h('p', {class: 'muted'}, 'Waiting for the collation of this passage…'));
    getResult(id, {priority: 'batch', onProgress: p => { if (run === multiRun) setMultiStatus(id, `collating… ${Math.round(p * 100)}%`, 'busy'); }})
      .then(res => {
        if (run !== multiRun || !isMulti() || !S.selection.includes(id) || serializeEl(S.byId.get(id)) !== ser) return;
        if (!res) { setMultiStatus(id, 'not collated', 'bad'); return; }
        showApparatusGroup(id, res); multiProgress(); updateStatus();
      })
      .catch(e => {
        console.error(e);
        if (run !== multiRun) return;
        setMultiStatus(id, 'collation failed', 'bad');
        document.querySelector(`#apparatus .appgroup[data-id="${CSS.escape(id)}"] .gbody`)?.replaceChildren(h('p', {class: 'error'}, 'Collation failed: ' + e.message));
      });
  }
  multiProgress();
}
// leaving the several-passages view: passages still waiting to be collated for it are dropped
function dropBatch() { multiRun++; multiStatus.clear(); S.collator?.dropQueued('batch'); }

const appKey = (pid, i) => `${pid}|${i}`;
function renderApp(app, i, pid) {
  const key = appKey(pid, i);
  const div = h('div', {class: 'app', 'data-key': key, onclick: () => focusApp(key, true)});
  const kids = [...app.children];
  const lemGrp = kids.find(k => k.localName === 'rdgGrp' && k.getAttribute('type') === 'lemma');
  const lem = lemGrp ? lemGrp.querySelector('lem') : kids.find(k => k.localName === 'lem');
  const lemWits = lemGrp ? lemGrp.getAttribute('select') : lem?.getAttribute('wit');
  div.append(h('span', {class: 'lem'}, shown(readingText(lem || app))), ' ', h('span', {class: 'sig'}, sigla(lemWits)), h('span', {class: 'bracket'}, ' ]'));
  const minor = [];
  if (lemGrp) for (const r of lemGrp.querySelectorAll('rdg')) minor.push(r);
  let first = true;
  for (const k of kids) {
    if (k === lemGrp || k.localName === 'lem') continue;
    if (k.localName === 'rdg') { if (!first) div.append(h('span', {class: 'semi'}, ';')); div.append(renderRdg(k, k.getAttribute('wit'), i, false, pid)); first = false; }
    else if (k.localName === 'rdgGrp') {
      const main = k.querySelector('rdg[type="main"]') || k.querySelector('rdg');
      if (!first) div.append(h('span', {class: 'semi'}, ';'));
      div.append(renderRdg(main, k.getAttribute('select'), i, false, pid)); first = false;
      for (const r of k.querySelectorAll('rdg')) if (r !== main) minor.push(r);
    }
  }
  if (minor.length && S.cfg.apparatus?.showMinor !== false) div.append(h('div', {class: 'minor'}, 'minor: ', ...minor.map(r => renderRdg(r, r.getAttribute('wit'), i, true, pid))));
  div.append(h('button', {class: 'totext', title: 'Back to this place in the text', 'aria-label': 'Back to the text',
    onclick: e => { e.stopPropagation(); showInText(key); }}, '↑ text'));
  return div;
}

// from an apparatus entry back to its lemma in the text
function showInText(key) {
  const entry = S.appRanges.find(a => a.key === key);
  const hr = entry && toHtmlRange(entry.range);
  if (focused !== key) focusApp(key, true);
  const el = hr && (hr.startContainer.nodeType === 1 ? hr.startContainer : hr.startContainer.parentElement);
  (el || document.querySelector('#passage'))?.scrollIntoView({block: 'center', behavior: 'smooth'});
}

function renderRdg(rdg, wits, appIndex, small = false, pid = S.current) {
  const txt = readingText(rdg);
  const body = readingNodes(rdg);
  const span = h('span', {class: 'rdg', title: 'Witnesses: ' + sigla(wits), 'data-wits': sigla(wits)},
    txt || body.querySelector('.m-gap') ? body : h('span', {class: 'om'}, 'om.'), ' ', h('span', {class: 'sig'}, sigla(wits)));
  if (S.mode === 'read') span.append(h('button', {class: 'use', title: txt ? 'Put this reading in the text' : 'Remove the lemma from the text (follow the omission)',
    onclick: e => { e.stopPropagation(); acceptReading(pid, appIndex, rdg, sigla(wits)); }}, txt ? 'use' : 'omit'));
  return span;
}

let focused = null;
function focusApp(key, sticky) {
  if (sticky) focused = (focused === key ? null : key);
  const show = key ?? focused;
  for (const d of document.querySelectorAll('.app')) d.classList.toggle('focus', d.dataset.key === focused);
  paintHighlights(show);
}

// Pointing at an apparatus entry frames it, lights up its lemma in the text and shows its "↑ text" button;
// pointing at a reading marks its witnesses. Only when the pointer itself has moved: after a jump from the
// text the apparatus scrolls under a pointer that is standing still, and the entry that happens to arrive
// under it must not look like the one jumped to. (So this is not left to CSS :hover or to mouseenter.)
let pointerAt = '', pointed = null, pointedWits = '';
function pointAt(target) {
  const el = target?.closest?.('#apparatus .app') || null;
  if (el !== pointed) {
    pointed?.classList.remove('pointed');
    pointed = el;
    el?.classList.add('pointed');
    focusApp(el ? el.dataset.key : null, false);
  }
  const wits = target?.closest?.('#apparatus .rdg')?.dataset.wits || '';
  if (wits !== pointedWits) { pointedWits = wits; highlightWits(wits); }
}
for (const type of ['mousemove', 'mousedown'])
  document.addEventListener(type, e => {
    const at = `${e.clientX},${e.clientY}`;
    if (at === pointerAt) return;          // the page moved, not the pointer
    pointerAt = at;
    pointAt(e.target);
  }, true);
document.documentElement.addEventListener('mouseleave', () => pointAt(null));

function toHtmlRange(r) {
  if (!r) return null;
  const s = S.t2h.get(r.startContainer), e = S.t2h.get(r.endContainer);
  if (!s || !e) return null;
  const hr = new Range();
  try { hr.setStart(s, shownOff(s, r.startOffset, -1)); hr.setEnd(e, shownOff(e, r.endOffset, 1)); } catch { return null; }
  return hr;
}
function paintHighlights(focusIndex = focused) {
  if (!window.CSS || !CSS.highlights || !['read', 'align'].includes(S.mode)) return;
  const all = [], foc = [];
  for (const {range, key} of S.appRanges) {
    const hr = toHtmlRange(range); if (!hr) continue;
    all.push(hr); if (key === focusIndex) foc.push(hr);
  }
  CSS.highlights.set('lemma', new Highlight(...all));
  CSS.highlights.set('lemma-focus', new Highlight(...foc));
}

function highlightWits(sig) {
  const set = new Set(sig.split(/\s+/).filter(Boolean).map(s => s.replace(/(ac|pc)$/, '')));
  for (const w of document.querySelectorAll('.wit')) w.classList.toggle('hl', set.has(w.dataset.siglum));
}

// clicking on a word in the text focuses its apparatus entry
$('#passage').addEventListener('click', e => {
  if (S.mode !== 'read') return;
  if (e.target.closest('.mhead')) return;
  const a = e.target.closest('.chip.anchor');
  if (a) { focusNote(a.dataset.anchor); return; }
  if (!window.getSelection().isCollapsed) return;
  const pos = document.caretPositionFromPoint ? document.caretPositionFromPoint(e.clientX, e.clientY) : null;
  const rng = pos ? null : document.caretRangeFromPoint?.(e.clientX, e.clientY);
  const node = pos ? pos.offsetNode : rng?.startContainer, off = pos ? pos.offset : rng?.startOffset;
  const tn = S.h2t.get(node);
  if (!tn) return;
  // The caret lies between two letters. Where one lemma follows another without a space (two parts of a
  // compound), it lies at the end of one and the start of the next: go by the letter that was clicked.
  // (Offsets in the HTML text node are translated to the TEI's: they differ when the text is shown in Devanagari.)
  const hi = letterAt(node, off, e.clientX, e.clientY), ci = hi === null ? null : sourceOff(node, hi);
  const hit = (ci !== null && S.appRanges.find(({range}) => range && range.isPointInRange(tn, ci) && range.isPointInRange(tn, Math.min(ci + 1, tn.data.length))))
    || S.appRanges.find(({range}) => range && range.isPointInRange(tn, Math.min(sourceOff(node, off), tn.data.length)));
  if (hit) {
    focusApp(hit.key, true);
    reveal(document.querySelector(`.app[data-key="${CSS.escape(hit.key)}"]`));
  }
});
// which letter of a text node is drawn at this point: the one after the caret, or the one before it (null: neither)
function letterAt(node, off, x, y) {
  const drawnHere = i => {
    if (i < 0 || i >= node.data.length) return false;
    const r = new Range(); r.setStart(node, i); r.setEnd(node, i + 1);
    return [...r.getClientRects()].some(b => x >= b.left && x <= b.right && y >= b.top && y <= b.bottom);
  };
  return drawnHere(off) ? off : drawnHere(off - 1) ? off - 1 : null;
}
// Bring an apparatus entry into view: not at all if it can be seen whole, otherwise to the middle of the
// window (at the very edge it is easily missed).
function reveal(el) {
  if (!el) return;
  const box = el.getBoundingClientRect(), view = (el.closest('#centre') || document.documentElement).getBoundingClientRect();
  const top = Math.max(view.top, 0), bottom = Math.min(view.bottom, window.innerHeight);
  if (box.top >= top && box.bottom <= bottom) return;
  el.scrollIntoView({block: 'center', behavior: 'smooth'});
}

// ================================================================ accept a reading
function readingFragment(rdg) {
  const frag = S.doc.createDocumentFragment();
  for (const c of rdg.childNodes) frag.append(S.doc.importNode(c, true));
  // witness-physical markup does not belong in the edition
  for (const x of [...frag.querySelectorAll('*')]) {
    if (['lb', 'pb', 'cb', 'milestone'].includes(x.localName)) x.remove();
  }
  // trim outer whitespace
  const first = frag.firstChild, last = frag.lastChild;
  if (first?.nodeType === 3) first.data = first.data.replace(/^\s+/, '');
  if (last?.nodeType === 3) last.data = last.data.replace(/\s+$/, '');
  return frag;
}

const KEEP_IN_LEMMA = new Set(['anchor', 'caesura', 'pb', 'lb', 'cb', 'metamark']);
async function acceptReading(pid, appIndex, rdg, wits) {
  const entry = S.appRanges.find(a => a.pid === pid && a.i === appIndex);
  if (!entry || !entry.range) { toast('Could not locate this lemma in the text.', true); return; }
  const range = entry.range;
  const oldText = range.toString().replace(/\s+/g, ' ').trim();
  const newText = readingText(rdg);
  if (!newText && await ask('Remove these words from the text?', [`“${oldText}” would be taken out of the text, following ${wits}.`],
    [['keep', 'Keep the words'], ['remove', 'Remove them', true]]) !== 'remove') return;
  snapshot(`${pid}: ${newText ? `read “${newText}” (${wits}) for “${oldText}”` : `omitted “${oldText}” (${wits})`}`);
  const kept = [...range.cloneContents().querySelectorAll('*')].filter(e => KEEP_IN_LEMMA.has(e.localName))
    .map(e => xmlid(e) ? S.byId.get(xmlid(e)) || e : e);
  range.deleteContents();
  const frag = readingFragment(rdg);
  const tail = S.doc.createDocumentFragment();
  for (const k of kept) tail.append(k.ownerDocument === S.doc ? k : S.doc.importNode(k, true));
  frag.append(tail);
  range.insertNode(frag);
  range.commonAncestorContainer.normalize?.();
  S.byId.get(pid).normalize();
  reindex();
  focused = null;
  changed(pid);
  toast(newText ? `Text now reads “${newText}”. Undo with Ctrl+Z.` : `“${oldText}” removed. Undo with Ctrl+Z.`);
}

// ================================================================ notes
function notesFor(id) {
  const passage = S.byId.get(id);
  if (!passage) return [];
  const labels = anchorLabelsFor(passage);
  const res = [];
  for (const so of teiEls(S.doc, 'standOff')) {
    const type = so.getAttribute('type') || '';
    if (type === 'apparatus') continue;
    const corr = (so.getAttribute('corresp') || '').replace(/^#/, '');
    for (const n of [...so.children].filter(c => c.localName === 'note')) {
      const tgt = (n.getAttribute('target') || '').replace(/^#/, '').split(/\s+/)[0];
      if (corr === id || labels.has(tgt)) res.push({note: n, standOff: so, type, target: tgt, label: labels.get(tgt) || ''});
    }
  }
  res.sort((a, b) => (Number(a.label) || 999) - (Number(b.label) || 999));
  return res;
}

const noteHTML = note => {
  const out = h('div', {class: 'nbody'});
  const walk = (n, into) => {
    for (const c of n.childNodes) {
      if (c.nodeType === 3) into.append(c.data);
      else if (c.nodeType === 1) {
        const cls = c.localName === 'foreign' ? 'foreign' : (c.localName === 'emph' || c.localName === 'title' || c.localName === 'hi') ? 'emph' : '';
        const s = h('span', {class: cls}); walk(c, s); into.append(s);
      }
    }
  };
  walk(note, out);
  return out;
};

const noteCard = (n, pid) => h('div', {class: 'note', 'data-target': n.target},
  h('div', {class: 'nhead'}, h('span', {class: 'nlabel'}, n.label || '—'), h('span', {class: 'ntype'}, n.type),
    h('span', {class: 'muted'}, n.target ? n.target : 'no anchor'), h('span', {class: 'spacer'}),
    h('button', {onclick: () => openNoteDialog({existing: n, pid})}, 'Edit')),
  noteHTML(n.note));
function renderNotes() {
  const box = $('#notes');
  if (isMulti()) {
    const groups = S.selection.map(id => ({id, list: notesFor(id)})).filter(g => g.list.length);
    const n = groups.reduce((a, g) => a + g.list.length, 0);
    $('#notes-count').textContent = n ? `${n}` : '';
    if (!n) { box.replaceChildren(h('p', {class: 'muted'}, 'No notes in these passages. To add one, open a passage alone (click its heading).')); return; }
    box.replaceChildren(...groups.map(g => h('section', {class: 'notegroup', 'data-id': g.id},
      h('div', {class: 'ghead'}, h('button', {class: 'mopen', title: `Open ${g.id} alone`, onclick: () => openPassage(g.id)}, g.id)),
      ...g.list.map(x => noteCard(x, g.id)))));
    return;
  }
  const list = notesFor(S.current);
  $('#notes-count').textContent = list.length ? `${list.length}` : '';
  if (!list.length) { box.replaceChildren(h('p', {class: 'muted'}, 'No notes. Select a word in the text and choose “Add note”.')); return; }
  box.replaceChildren(...list.map(n => noteCard(n, S.current)));
}

function focusNote(target) {
  for (const n of document.querySelectorAll('.note')) n.classList.toggle('focus', n.dataset.target === target);
  document.querySelector(`.note[data-target="${CSS.escape(target)}"]`)?.scrollIntoView({block: 'nearest', behavior: 'smooth'});
}

const nextAnchorId = id => {
  let k = 1;
  while (S.byId.has(`${id}-n${k}`)) k++;
  return `${id}-n${k}`;
};

// where a new standOff for passage `id` goes: after the last standOff of this or an earlier passage
function placeStandOff(so, id, outer = '\n') {
  const order = new Map(S.blocks.map((b, i) => [b, i]));
  const mine = order.get(id) ?? 0;
  const all = teiEls(S.doc, 'standOff').filter(s => s.getAttribute('type') !== 'apparatus');
  let after = null;
  for (const s of all) {
    const c = (s.getAttribute('corresp') || '').replace(/^#/, '');
    if ((order.get(c) ?? -1) <= mine) after = s;
  }
  const root = S.doc.documentElement;
  if (after) after.after(S.doc.createTextNode(outer), so);
  else if (all.length) all[0].before(S.doc.createTextNode(outer), so);
  else root.append(S.doc.createTextNode(outer), so, S.doc.createTextNode('\n'));
}

function noteElement(target, bodyXML) {
  const frag = parseXML(`<note xmlns="${TEI_NS}" xml:lang="en"${target ? ` target="#${target}"` : ''}>${bodyXML}</note>`, 'note').documentElement;
  const el = S.doc.importNode(frag, true);
  el.removeAttributeNS('http://www.w3.org/2000/xmlns/', 'xmlns');
  return el;
}

// the file's own indentation, read from an existing standOff
function standOffStyle() {
  const so = teiEls(S.doc, 'standOff').find(s => s.getAttribute('type') !== 'apparatus' && [...s.children].some(c => c.localName === 'note'));
  const ws = n => (n && n.nodeType === 3 && /^\s*$/.test(n.data)) ? n.data : null;
  if (!so) return {outer: '\n', inner: '\n', close: '\n'};
  const first = [...so.children].find(c => c.localName === 'note');
  return {outer: ws(so.previousSibling) ?? '\n', inner: ws(first.previousSibling) ?? '\n', close: ws(so.lastChild) ?? '\n'};
}
function addNoteTo(id, type, note) {
  const st = standOffStyle();
  const sos = teiEls(S.doc, 'standOff');
  let so = sos.find(s => s.getAttribute('corresp') === '#' + id && s.getAttribute('type') === type);
  if (so) {
    const last = so.lastChild;
    if (last && last.nodeType === 3 && /^\s*$/.test(last.data)) last.before(S.doc.createTextNode(st.inner), note);
    else so.append(S.doc.createTextNode(st.inner), note, S.doc.createTextNode(st.close));
    return;
  }
  so = S.doc.createElementNS(TEI_NS, 'standOff');
  so.setAttribute('corresp', '#' + id);
  so.setAttribute('type', type);
  so.append(S.doc.createTextNode(st.inner), note, S.doc.createTextNode(st.close));
  placeStandOff(so, id, st.outer);
}

function removeNote(n) {
  const so = n.parentNode;
  const prev = n.previousSibling;
  n.remove();
  if (prev && prev.nodeType === 3 && /^\s*$/.test(prev.data) && prev.previousSibling) prev.remove();
  if (![...so.children].some(c => c.localName === 'note')) {
    const ws = so.nextSibling;
    so.remove();
    if (ws && ws.nodeType === 3 && /^\s*$/.test(ws.data)) ws.remove();
  }
}

// selection in the reading view -> a point in the TEI
function teiPointFromSelection() {
  const sel = window.getSelection();
  if (!sel.rangeCount) return null;
  const r = sel.getRangeAt(0);
  if (!$('#passage').contains(r.endContainer)) return null;
  let node = r.endContainer, off = r.endOffset;
  if (node.nodeType !== 3) { // find the last text node before the point
    const walker = document.createTreeWalker($('#passage'), NodeFilter.SHOW_TEXT);
    let last = null;
    while (walker.nextNode()) { const t = walker.currentNode; const cmp = r.comparePoint(t, 0); if (cmp <= 0 || t === node) last = t; }
    if (!last) return null; node = last; off = last.data.length;
  }
  const tn = S.h2t.get(node);
  if (!tn) return null;
  off = sourceOff(node, off);
  // snap to the end of the word
  while (off < tn.data.length && /\S/.test(tn.data[off]) && !/[|।॥]/.test(tn.data[off])) off++;
  return {node: tn, offset: off, text: teiTextOf(r).replace(/\s+/g, ' ').trim()};
}
// the TEI (IAST) text of a range in the reading view: what is selected, as it is written in the file
function teiTextOf(r) {
  if (!S.off?.size) return r.toString();
  let out = '';
  const w = document.createTreeWalker($('#passage'), NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const t = w.currentNode, tn = S.h2t.get(t);
    if (!r.intersectsNode(t)) continue;
    const a = t === r.startContainer ? r.startOffset : 0, b = t === r.endContainer ? r.endOffset : t.data.length;
    out += tn ? tn.data.slice(sourceOff(t, a), sourceOff(t, b)) : t.data.slice(a, b);
  }
  return out;
}

let noteCtx = null;
function openNoteDialog(ctx) {
  if (!ctx.existing && isMulti()) { needOne(); return; }
  ctx.pid = ctx.pid || S.current;
  noteCtx = ctx;
  const d = $('#note-dialog');
  $('#note-error').hidden = true;
  if (ctx.existing) {
    const e = ctx.existing;
    $('#note-dialog-title').textContent = `Edit note ${e.label || ''}`;
    $('#note-where').textContent = `${ctx.pid}${e.target ? ' · anchor ' + e.target : ''}`;
    $('#note-type').value = e.type;
    $('#note-text').value = [...e.note.childNodes].map(c => c.nodeType === 1 ? serializeEl(c) : c.nodeValue).join('').replace(/\s+/g, ' ').trim();
    $('#btn-note-ok').textContent = 'Save note';
    $('#btn-note-delete').hidden = false;
  } else {
    $('#note-dialog-title').textContent = ctx.title || 'Add note';
    $('#note-where').textContent = ctx.point ? `${S.current} · after “${ctx.point.node.data.slice(0, ctx.point.offset).trim().split(/\s+/).slice(-2).join(' ')}”` : `${S.current} · at the end of the passage`;
    $('#note-type').value = ctx.type || store.get('lastNoteType') || 'Notes';
    $('#note-text').value = ctx.text || (ctx.point?.text ? `<foreign>${ctx.point.text}</foreign>: ` : '');
    $('#btn-note-ok').textContent = 'Add note';
    $('#btn-note-delete').hidden = true;
  }
  d.showModal();
  const ta = $('#note-text'); ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
}

$('#btn-note-cancel').addEventListener('click', () => { noteCtx = null; $('#note-dialog').close(); });
$('#btn-foreign').addEventListener('click', () => {
  const ta = $('#note-text'), a = ta.selectionStart, b = ta.selectionEnd;
  ta.setRangeText(`<foreign>${ta.value.slice(a, b)}</foreign>`, a, b, 'end'); ta.focus();
});

$('#note-form').addEventListener('submit', e => {
  const btn = e.submitter;
  if (!btn || btn.value !== 'ok') { noteCtx = null; return; }
  const type = $('#note-type').value.trim();
  const body = nfc($('#note-text').value.trim());
  let note;
  try { note = noteElement('x', body); }
  catch (err) { e.preventDefault(); $('#note-error').textContent = 'The note is not valid TEI: check that every <tag> is closed.'; $('#note-error').hidden = false; return; }
  store.set('lastNoteType', type);
  const ctx = noteCtx; noteCtx = null;
  if (ctx.existing) {
    const ex = ctx.existing;
    const oldBody = [...ex.note.childNodes].map(c => c.nodeType === 1 ? serializeEl(c) : c.nodeValue).join('').replace(/\s+/g, ' ').trim();
    if (oldBody === body.replace(/\s+/g, ' ') && type === ex.type) return;
    snapshot(`${ctx.pid}: edited note ${ex.target || ''}`);
    const fresh = noteElement(ex.target, body);
    for (const a of ex.note.attributes) if (!fresh.hasAttribute(a.name)) fresh.setAttribute(a.name, a.value);
    if (type === ex.type) ex.note.replaceWith(fresh);
    else { removeNote(ex.note); addNoteTo(ctx.pid, type, fresh); }
  } else {
    const id = S.current;
    const anchorId = nextAnchorId(id);
    snapshot(`${id}: added ${type} note ${anchorId}`);
    ctx.before?.();
    const anchor = S.doc.createElementNS(TEI_NS, 'anchor');
    anchor.setAttribute('xml:id', anchorId);
    if (ctx.point) {
      const {node, offset} = ctx.point;
      const rest = node.splitText(offset);
      rest.before(anchor);
    } else {
      const el = S.byId.get(id);
      const lines = teiEls(el, 'l'); const last = lines.length ? lines[lines.length - 1] : el;
      last.append(anchor);
    }
    addNoteTo(id, type, noteElement(anchorId, body));
    S.byId.get(id).normalize();
  }
  S.noteTypes.add(type);
  reindex();
  changed(ctx.pid);
  if (!ctx.existing) toast('Note added. Undo with Ctrl+Z.');
});

$('#btn-note-delete').addEventListener('click', async () => {
  const ex = noteCtx?.existing; if (!ex) return;
  if (await ask('Delete this note?', [ex.target ? 'The note and its anchor in the text would be deleted.' : 'The note would be deleted.'],
    [['keep', 'Keep the note'], ['delete', 'Delete the note', true]]) !== 'delete') return;
  const pid = noteCtx.pid || S.current;
  $('#note-dialog').close(); noteCtx = null;
  snapshot(`${pid}: deleted note ${ex.target || ''}`);
  removeNote(ex.note);
  if (ex.target) {
    const stillUsed = teiEls(S.doc, 'note').some(n => (n.getAttribute('target') || '').split(/\s+/).includes('#' + ex.target));
    if (!stillUsed) S.byId.get(ex.target)?.remove();
  }
  S.byId.get(pid)?.normalize();
  reindex();
  changed(pid);
  toast('Note deleted. Undo with Ctrl+Z.');
});

// floating "Add note here" and "Look up in MW" buttons: a note can be added in the text of one passage, a word
// looked up in the witnesses and the apparatus too
let popFor = null;   // the selection the buttons were last shown for
document.addEventListener('selectionchange', () => {
  const pop = $('#selection-pop');
  const sel = window.getSelection();
  const some = S.mode === 'read' && sel.rangeCount && !sel.isCollapsed;
  const note = some && !isMulti() && $('#passage').contains(sel.anchorNode), word = some && wordsOf(selectedText()).length > 0;
  if (!note && !word) { pop.hidden = true; popFor = null; return; }
  // A text field that is filled in (the dictionary's) sends this event too, though the selection is the same:
  // buttons that were used stay away until something else is selected
  const r0 = sel.getRangeAt(0);
  if (popFor && popFor.startContainer === r0.startContainer && popFor.startOffset === r0.startOffset
      && popFor.endContainer === r0.endContainer && popFor.endOffset === r0.endOffset) return;
  popFor = {startContainer: r0.startContainer, startOffset: r0.startOffset, endContainer: r0.endContainer, endOffset: r0.endOffset};
  $('#btn-pop-note').hidden = !note; $('#btn-pop-dict').hidden = !word;
  const rect = sel.getRangeAt(0).getBoundingClientRect();
  pop.hidden = false;
  pop.style.left = `${Math.max(8, Math.min(rect.right - 40, innerWidth - pop.offsetWidth - 8))}px`; pop.style.top = `${Math.min(rect.bottom + 6, innerHeight - pop.offsetHeight - 8)}px`;
});
$('#btn-pop-note').addEventListener('mousedown', e => e.preventDefault());
$('#btn-pop-note').addEventListener('click', () => { const p = teiPointFromSelection(); $('#selection-pop').hidden = true; openNoteDialog({point: p}); });
$('#btn-note').addEventListener('click', () => openNoteDialog({point: teiPointFromSelection()}));

// ================================================================ witnesses
const witPassage = (doc, id) => {
  const text = doc.getElementsByTagNameNS(TEI_NS, 'text')[0];
  if (!text) return null;
  for (const el of text.getElementsByTagNameNS(TEI_NS, '*')) {
    if (xmlid(el) === id || (el.getAttribute('corresp') || '').split(/\s+/).includes('#' + id)) return el;
  }
  return null;
};
const precedingPb = el => {
  const first = el.getElementsByTagNameNS(TEI_NS, 'pb')[0];
  const doc = el.ownerDocument;
  const pbs = teiEls(doc, 'pb');
  let last = null;
  for (const pb of pbs) { if (el.compareDocumentPosition(pb) & Node.DOCUMENT_POSITION_PRECEDING) last = pb; else break; }
  return {before: last, inside: first};
};
function witHTML(node, into) {
  for (const c of node.childNodes) {
    if (c.nodeType === 3) { into.append(c.data); continue; }
    if (c.nodeType !== 1) continue;
    const n = c.localName;
    if (['trailer', 'label', 'note', 'head'].includes(n)) continue;
    if (n === 'del') { const d = h('del'); witHTML(c, d); into.append(d); }
    else if (n === 'add') { const d = h('ins', {title: 'added'}); witHTML(c, d); into.append(d); }
    else if (n === 'pb') into.append(h('span', {class: 'chip pb', 'data-label': `[${c.getAttribute('n') || ''}]`}));
    else if (n === 'gap') into.append(h('span', {class: 'chip gap', 'data-label': '‡'.repeat(parseInt(c.getAttribute('quantity')) || 1)}));
    else if (n === 'caesura') into.append(h('span', {class: 'chip caesura'}));
    else if (n === 'lb' || n === 'cb') { /* line/column breaks: whitespace, if any, is already in the text */ }
    else if (n === 'l') { const d = h('div'); witHTML(c, d); into.append(d); }
    else { const s = h('span', {class: SPANCLASS[n] || ''}); const l = xmlLang(c); if (l) s.lang = l; witHTML(c, s); into.append(s); }
  }
}
// ---------------------------------------------------------------- layout: side panels and text size
const TEXT_SIZE = {min: 14, max: 40, step: 2, normal: 21};
export function savePrefs(changes) {
  S.prefs = {...(S.prefs || {}), ...changes};
  apiFetch('/api/prefs', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(changes)}).catch(() => {});
}
function applyLayoutPrefs() {
  const p = S.prefs || {};
  const L = $('#layout');
  L.classList.toggle('no-left', !!p.hideLeft);
  L.classList.toggle('no-right', !!p.hideRight);
  const tl = $('#btn-toggle-left'), tr = $('#btn-toggle-right');
  tl.setAttribute('aria-pressed', String(!p.hideLeft)); tl.title = (p.hideLeft ? 'Show' : 'Hide') + ' the passage list ([)';
  tr.setAttribute('aria-pressed', String(!p.hideRight)); tr.title = (p.hideRight ? 'Show' : 'Hide') + ' the witnesses (])';
  const size = Math.min(TEXT_SIZE.max, Math.max(TEXT_SIZE.min, Number(p.textSize) || TEXT_SIZE.normal));
  document.documentElement.style.setProperty('--text-size', size + 'px');
  $('#btn-text-reset').title = `Normal text size (now ${size}px)`;
  const dv = p.script === 'deva', bs = $('#btn-script');
  bs.setAttribute('aria-pressed', String(dv));
  bs.textContent = dv ? 'a' : 'अ';
  bs.title = dv ? 'Show the text in IAST (D)' : 'Show the text in Devanagari (D)';
}
// IAST / Devanagari: for reading only, the files stay in IAST
function toggleScript() {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  savePrefs({script: S.prefs?.script === 'deva' ? 'iast' : 'deva'});
  applyLayoutPrefs();
  renderPassage(); renderWitnesses(); renderList(); showTranslation();
  if (isMulti()) {
    for (const id of S.selection) { const r = S.results.get(id); if (r && r.hash === serializeEl(S.byId.get(id))) showApparatusGroup(id, r.res); }
  } else {
    const r = S.results.get(S.current);
    if (r && r.hash === serializeEl(S.byId.get(S.current))) showApparatus(S.current, r.res);
  }
  focusApp(null, false);
}
$('#btn-script').addEventListener('click', toggleScript);
function setTextSize(delta) {
  const now = Number(S.prefs?.textSize) || TEXT_SIZE.normal;
  const size = delta === 0 ? TEXT_SIZE.normal : Math.min(TEXT_SIZE.max, Math.max(TEXT_SIZE.min, now + delta));
  savePrefs({textSize: size}); applyLayoutPrefs();
}
const togglePanel = side => { savePrefs({[side]: !S.prefs?.[side]}); applyLayoutPrefs(); };
$('#btn-toggle-left').addEventListener('click', () => togglePanel('hideLeft'));
$('#btn-toggle-right').addEventListener('click', () => togglePanel('hideRight'));
$('#btn-text-smaller').addEventListener('click', () => setTextSize(-TEXT_SIZE.step));
$('#btn-text-larger').addEventListener('click', () => setTextSize(TEXT_SIZE.step));
$('#btn-text-reset').addEventListener('click', () => setTextSize(0));
document.addEventListener('keydown', e => {
  const typing = e.target.closest?.('input, textarea, select, [contenteditable="true"], dialog');
  if (!typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
    if (e.key === '[') { e.preventDefault(); togglePanel('hideLeft'); }
    else if (e.key === ']') { e.preventDefault(); togglePanel('hideRight'); }
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !typing) {
    if (e.key === '=' || e.key === '+') { e.preventDefault(); setTextSize(TEXT_SIZE.step); }
    else if (e.key === '-') { e.preventDefault(); setTextSize(-TEXT_SIZE.step); }
    else if (e.key === '0') { e.preventDefault(); setTextSize(0); }
  }
});

// Witness order: the user's own (dragged) order of sigla, kept in the editor's preferences for all projects;
// witnesses without the passage always go to the bottom.
function witnessRank(w) {
  const order = S.prefs?.witnessOrder || [];
  const i = order.indexOf(w.siglum);
  return i < 0 ? order.length + S.witnesses.indexOf(w) : i;
}
function orderedWitnesses(id) {
  return S.witnesses.map(w => ({w, el: witPassage(w.doc, id)}))
    .sort((a, b) => (!a.el - !b.el) || (witnessRank(a.w) - witnessRank(b.w)));
}
async function saveWitnessOrder(sigla) {
  // keep sigla of other projects that are not in this one, after those reordered here
  const others = (S.prefs?.witnessOrder || []).filter(s => !sigla.includes(s));
  S.prefs = {...(S.prefs || {}), witnessOrder: [...sigla, ...others]};
  try { await apiFetch('/api/prefs', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({witnessOrder: S.prefs.witnessOrder})}); }
  catch { /* the order still applies in this window */ }
}
let dragSig = null;
function witnessDrag(box, siglum) {
  // only the grip starts a drag, so the witness text can still be selected
  const grip = box.querySelector('.wgrip');
  grip.addEventListener('mousedown', () => { box.draggable = true; });
  grip.addEventListener('mouseup', () => { box.draggable = false; });
  box.addEventListener('dragstart', e => { dragSig = siglum; box.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', siglum); });
  box.addEventListener('dragend', () => { dragSig = null; box.draggable = false; box.classList.remove('dragging'); document.querySelectorAll('.wit.drop-before, .wit.drop-after').forEach(x => x.classList.remove('drop-before', 'drop-after')); });
  box.addEventListener('dragover', e => {
    if (!dragSig || dragSig === siglum) return;
    e.preventDefault(); e.dataTransfer.dropEffect = 'move';
    const r = box.getBoundingClientRect(), after = e.clientY > r.top + r.height / 2;
    box.classList.toggle('drop-after', after); box.classList.toggle('drop-before', !after);
  });
  box.addEventListener('dragleave', () => box.classList.remove('drop-before', 'drop-after'));
  box.addEventListener('drop', e => {
    e.preventDefault();
    const after = box.classList.contains('drop-after');
    box.classList.remove('drop-before', 'drop-after');
    if (!dragSig || dragSig === siglum) return;
    // the user's order of all this project's witnesses (also those not in this passage)
    const all = [...S.witnesses].sort((a, b) => witnessRank(a) - witnessRank(b)).map(w => w.siglum).filter(s => s !== dragSig);
    all.splice(all.indexOf(siglum) + (after ? 1 : 0), 0, dragSig);
    saveWitnessOrder(all);
    renderWitnesses();
  });
}

// several passages: each witness's text of every passage shown, under the passage's id
function renderWitnessesMulti() {
  const box = $('#witnesses');
  const ids = S.selection;
  const rows = S.witnesses.map(w => ({w, els: ids.map(id => witPassage(w.doc, id))}))
    .sort((a, b) => (!a.els.some(Boolean) - !b.els.some(Boolean)) || (witnessRank(a.w) - witnessRank(b.w)));
  box.replaceChildren(...rows.map(({w, els}) => {
    const grip = h('span', {class: 'wgrip', title: 'Drag to change the order of the witnesses', 'aria-hidden': 'true'}, '⠿');
    const head = h('div', {class: 'whead'}, grip, h('span', {class: 'wsig'}, w.siglum), h('span', {class: 'wtitle', title: w.title}, w.title));
    const present = els.filter(Boolean).length;
    if (!present) { const b = h('div', {class: 'wit absent', 'data-siglum': w.siglum}, head, h('div', {class: 'muted'}, 'none of these passages is in this witness')); witnessDrag(b, w.siglum); return b; }
    const firstEl = els.find(Boolean);
    const {before, inside} = precedingPb(firstEl);
    const pb = before || inside;
    if (pb && w.manifest && pb.getAttribute('facs')) head.append(h('button', {title: 'Show the manuscript page of the first of these passages', onclick: () => showImage(w, pb)}, `image ${pb.getAttribute('n') || ''}`));
    else if (pb) head.append(h('span', {class: 'muted'}, pb.getAttribute('n') || ''));
    if (present < ids.length) head.append(h('span', {class: 'muted wcount'}, `${present} of ${ids.length}`));
    const segs = ids.map((id, k) => {
      const t = h('div', {class: 'wtext'});
      if (els[k]) { witHTML(els[k], t); if (devaOn()) toDevanagari(t); } else t.append(h('span', {class: 'muted'}, 'not in this witness'));
      return h('div', {class: 'wseg', 'data-id': id},
        h('button', {class: 'wid mopen', title: `Open ${id} alone (to correct ${w.siglum}’s transcription of it: “edit”)`, onclick: () => openPassage(id)}, id), t);
    });
    const b = h('div', {class: 'wit', 'data-siglum': w.siglum}, head, ...segs);
    witnessDrag(b, w.siglum);
    return b;
  }));
  if (S.badFiles.length) box.append(h('p', {class: 'error'}, 'Not loaded: ' + S.badFiles.map(b => b.file).join(', ') + ' (see Settings).'));
}
function renderWitnesses() {
  markScript($('#witnesses'));
  if (isMulti()) { renderWitnessesMulti(); return; }
  const box = $('#witnesses');
  const id = S.current;
  box.replaceChildren(...orderedWitnesses(id).map(({w, el}) => {
    const grip = h('span', {class: 'wgrip', title: 'Drag to change the order of the witnesses', 'aria-hidden': 'true'}, '⠿');
    const head = h('div', {class: 'whead'}, grip, h('span', {class: 'wsig'}, w.siglum), h('span', {class: 'wtitle', title: w.title}, w.title));
    if (!el) { const b = h('div', {class: 'wit absent', 'data-siglum': w.siglum}, head, h('div', {class: 'muted'}, 'not in this witness')); witnessDrag(b, w.siglum); return b; }
    const {before, inside} = precedingPb(el);
    const pb = before || inside;
    if (pb && w.manifest && pb.getAttribute('facs')) {
      head.append(h('button', {title: 'Show the manuscript page', onclick: () => showImage(w, pb)}, `image ${pb.getAttribute('n') || ''}`));
    } else if (pb) head.append(h('span', {class: 'muted'}, pb.getAttribute('n') || ''));
    const t = h('div', {class: 'wtext'}); witHTML(el, t); if (devaOn()) toDevanagari(t);
    const box = h('div', {class: 'wit', 'data-siglum': w.siglum}, head, t);
    head.append(h('button', {title: `Correct ${w.siglum}'s transcription of this passage`, onclick: () => editWitness(w, el, box)}, 'edit'));
    witnessDrag(box, w.siglum);
    return box;
  }));
  if (S.badFiles.length) box.append(h('p', {class: 'error'}, 'Not loaded: ' + S.badFiles.map(b => b.file).join(', ') + ' (see Settings).'));
}

// IIIF image viewer (OpenSeadragon, as used by Saktumiva)
let OSD = null, viewer = null, viewerManifest = null;
const processManifest = data => {
  if (data.items) return data.items.map(c => { const m = c.items[0].items[0].body.service[0]; m['@context'] = 'http://iiif.io/api/image/3/context.json'; m.protocol = 'http://iiif.io/api/image'; m.height = c.height; m.width = c.width; return m; });
  if (data.sequences) return data.sequences[0].canvases.map(c => {
    if (c.images[0].resource.service) {
      const m = c.images[0].resource.service;
      if (m.profile === 'http://iiif.io/api/image/2/level0.json') return {type: 'image', url: c.images[0].resource['@id']};
      m['@context'] = 'http://iiif.io/api/image/2/context.json'; m.protocol = 'http://iiif.io/api/image'; m.width = c.width; m.height = c.height; return m;
    }
    const m = c.images[0].resource; m['@context'] = 'http://iiif.io/api/image/1/context.json'; m.protocol = 'http://iiif.io/api/image'; return m;
  });
  return [];
};
async function showImage(w, pb) {
  const page = (parseInt(pb.getAttribute('facs')) || 1) - 1;
  const floating = imageFloating();
  $('#image-panel').hidden = false;
  if (!floating && S.prefs?.hideRight) { savePrefs({hideRight: false}); applyLayoutPrefs(); }   // the image lives in the right-hand panel
  $('#image-title').textContent = `${w.siglum} · ${pb.getAttribute('n') || ''}`;
  try {
    if (!OSD) OSD = (await import('./saktumiva/editmode/openseadragon/openseadragon.min.mjs')).default;
    if (viewerManifest !== w.manifest) {
      viewer?.destroy(); viewer = null;
      $('#viewer').replaceChildren();
      const tiles = processManifest(await (await fetch(w.manifest)).json());
      // maxZoomPixelRatio: zoom in until one pixel of the photograph is 4 pixels on the screen, whatever the size of
      // the window (a fixed zoom level, as before 0.14, allowed less the smaller the window)
      viewer = OSD({element: $('#viewer'), prefixUrl: './saktumiva/editmode/openseadragon/images/', preserveViewport: true,
        visibilityRatio: 1, maxZoomPixelRatio: 4, sequenceMode: true, tileSources: tiles, initialPage: page});
      // the viewer's own "full page" button opens the movable window in place of filling the whole screen
      for (const ev of ['pre-full-screen', 'pre-full-page']) viewer.addHandler(ev, e => { e.preventDefaultAction = true; setImageFloating(!imageFloating()); });
      viewerManifest = w.manifest;
    } else viewer.goToPage(page);
    if (!floating) $('#image-panel').scrollIntoView({behavior: 'smooth', block: 'nearest'});
  } catch (e) {
    $('#viewer').replaceChildren(h('p', {class: 'error', style: 'padding:12px'}, `Could not load the images (${e.message}). They come from ${w.manifest}; check your internet connection.`));
  }
}
$('#btn-image-close').addEventListener('click', () => { $('#image-panel').hidden = true; });

// The image in a window of its own, over the page: moved by its title bar, resized at any edge or corner, so
// that it can be put wherever the text stays in view. Its place and size are remembered in this browser.
const imageFloating = () => $('#image-panel').classList.contains('floating');
function rememberImageBox() { if (imageFloating()) store.set('imageBox', JSON.stringify(boxOf($('#image-panel')))); }
function setImageFloating(on) {
  const p = $('#image-panel'), b = $('#btn-image-float');
  if (on === imageFloating()) return;
  if (on) {
    let saved = null;
    try { saved = JSON.parse(store.get('imageBox') || 'null'); } catch { /* none */ }
    document.body.append(p);   // out of the right-hand column, so that it stays when the column is hidden
    p.classList.add('floating');
    placeBox(p, fitBox(saved || defaultBox(innerWidth, innerHeight), innerWidth, innerHeight));
  } else {
    rememberImageBox();
    p.classList.remove('floating');
    for (const k of ['left', 'top', 'width', 'height']) p.style[k] = '';
    $('#right').append(p);
    if (!p.hidden && S.prefs?.hideRight) { savePrefs({hideRight: false}); applyLayoutPrefs(); }
  }
  b.textContent = on ? 'Dock' : 'Enlarge';
  b.title = on ? 'Put the image back beside the witnesses'
    : 'Show the image in a large window that you can move (drag its title bar) and resize (drag any edge or corner)';
  b.setAttribute('aria-pressed', String(on));
}
$('#btn-image-float').addEventListener('click', () => setImageFloating(!imageFloating()));
makeDraggable($('#image-panel'), $('#image-panel .panel-head'), rememberImageBox);
makeResizable($('#image-panel'), rememberImageBox);
addEventListener('resize', () => { if (imageFloating()) placeBox($('#image-panel'), fitBox(boxOf($('#image-panel')), innerWidth, innerHeight)); });

// ================================================================ correcting the alignment
let AL = null;   // {id, m: AlignMatrix, hist: [], base, mark: {s, g, k} | null (the marked syllable of a witness)}
function startAligner() {
  if (S.mode !== 'read') return;
  if (isMulti()) { needOne(); return; }
  const id = S.current;
  const r = S.results.get(id);
  if (!r || r.hash !== serializeEl(S.byId.get(id)) || !r.res.alignXML) { toast('Wait for the collation to finish first.', true); return; }
  let m;
  try { m = new AlignMatrix(r.res.alignXML, S.collator.siglum); } catch (e) { toast('Cannot read this alignment: ' + e.message, true); return; }
  S.mode = 'align';
  AL = {id, m, hist: [], base: S.collator.siglum, mark: null};
  $('#aligner').hidden = false;
  $('#reading-tools').style.visibility = 'hidden';
  $('#btn-align').disabled = true;
  if (S.prefs?.script === 'deva') renderPassage();   // the text above the aligner in IAST, as in the aligner
  renderAligner();
  updateStatus();
  $('#aligner').scrollIntoView({behavior: 'smooth', block: 'start'});
}

function alApply(fn) {
  const snap = AL.m.snapshot();
  let ok = false;
  try { ok = fn(); } catch (e) { AL.m.restore(snap); toast('Not done: ' + e.message, true); return; }
  if (!ok) { AL.m.restore(snap); return; }
  AL.hist.push(snap);
  renderAligner();
}

// Mark the k-th syllable of witness s in column g: ‹ then moves everything up to it, › everything from it on.
// The same syllable again, or no argument, takes the mark away.
function alMark(s = null, g = 0, k = 0) {
  const old = AL.mark;
  AL.mark = s === null || (old && old.s === s && old.g === g && old.k === k) ? null : {s, g, k};
  for (const td of document.querySelectorAll('#al-table td[data-s]')) {
    const on = AL.mark && td.dataset.s === AL.mark.s && Number(td.dataset.g) === AL.mark.g;
    td.classList.toggle('marked', !!on);
    td.querySelectorAll('.wtok').forEach((t, i) => {
      t.classList.toggle('mark', !!on && i === AL.mark.k);
      t.classList.toggle('upto', !!on && i <= AL.mark.k);
      t.classList.toggle('from', !!on && i >= AL.mark.k);
    });
    for (const b of td.querySelectorAll('.sh')) b.title = shiftTitle(td.dataset.s, Number(b.dataset.dir), !!on);
  }
}
const shiftTitle = (s, dir, marked) => dir < 0
  ? `Move ${s}'s ${marked ? 'syllables up to and including the marked one' : 'first syllable here'} into the previous column`
  : `Move ${s}'s ${marked ? 'syllables from the marked one on' : 'last syllable here'} into the next column`;
// how many syllables ‹ or › moves: one, or the run that the mark sets off
function shiftCount(s, g, dir) {
  const k = AL.mark;
  if (!k || k.s !== s || k.g !== g) return 1;
  return dir < 0 ? k.k + 1 : AL.m.filled(s, g).length - k.k;
}

function renderAligner() {
  AL.mark = null;
  const m = AL.m, base = AL.base;
  const rows = [base, ...m.rows.filter(s => s !== base)].filter(s => m.rows.includes(s));
  // break the columns into lines of about 60 characters of the first row
  const lines = []; let cur = [], len = 0;
  m.groups.forEach((g, i) => {
    const w = Math.max(...rows.map(s => m.cellText(s, i).length), 4);
    if (cur.length && len + w > 62) { lines.push(cur); cur = []; len = 0; }
    cur.push(i); len += w + 3;
  });
  if (cur.length) lines.push(cur);
  const last = m.groups.length - 1;
  const tables = lines.map(idx => h('table', {class: 'al-line'},
    h('thead', {}, h('tr', {}, h('th'), ...idx.map(g => h('td', {}, String(g + 1),
      g < last ? h('button', {'data-op': 'merge', 'data-g': g, title: 'Join this column with the next one (one apparatus entry)'}, 'join →') : null)))),
    h('tbody', {}, ...rows.map(s => h('tr', {class: s === base ? 'base' : ''}, h('th', {class: 'sig'}, s),
      ...idx.map(g => {
        const text = m.cellText(s, g);
        const td = h('td', {class: text.trim() ? '' : 'empty', ...(s === base ? {} : {'data-s': s, 'data-g': g})});
        if (s === base) {
          // syllables, with cut points where the column may be split
          const cuts = new Set(m.cutPoints(g));
          m.baseCells(base, g).forEach((t, k) => {
            if (cuts.has(k)) td.append(h('span', {class: 'cut', 'data-op': 'split', 'data-g': g, 'data-k': k, title: 'Split the column here'}));
            if (t) td.append(h('span', {class: 'tokb'}, t));
          });
          if (!text.trim()) td.append('–');
        } else if (text.trim()) {
          m.filled(s, g).forEach((c, k) => td.append(h('span', {class: 'wtok', 'data-op': 'mark', 'data-s': s, 'data-g': g, 'data-k': k,
            title: 'Click to mark: ‹ then moves everything up to here, › everything from here on'}, c.cells[s].text)));
        } else td.append('–');
        if (text.trim()) {
          if (g > 0) td.append(h('button', {class: 'sh l', 'data-op': 'shift', 'data-s': s, 'data-g': g, 'data-dir': -1, title: shiftTitle(s, -1, false)}, '‹'));
          if (g < last) td.append(h('button', {class: 'sh r', 'data-op': 'shift', 'data-s': s, 'data-g': g, 'data-dir': 1, title: shiftTitle(s, 1, false)}, '›'));
        }
        return td;
      }))))));
  $('#al-table').replaceChildren(...tables);
  $('#btn-al-undo').disabled = !AL.hist.length;
  $('#btn-al-save').disabled = !AL.hist.length;
  $('#al-status').textContent = AL.hist.length ? `${AL.hist.length} change${AL.hist.length > 1 ? 's' : ''}` : '';
  // the apparatus follows the corrections
  try {
    const xml = m.toXML();
    const r = S.collator.apparatus(AL.id, xml);
    showApparatus(AL.id, {...r, alignXML: xml, source: 'editing'});
  } catch (e) { $('#apparatus').replaceChildren(h('p', {class: 'error'}, 'Apparatus could not be built: ' + e.message)); }
}

$('#al-table').addEventListener('click', e => {
  const b = e.target.closest('[data-op]'); if (!b || !AL) return;
  const g = Number(b.dataset.g);
  if (b.dataset.op === 'merge') alApply(() => AL.m.merge(g));
  else if (b.dataset.op === 'split') alApply(() => AL.m.split(g, Number(b.dataset.k)));
  else if (b.dataset.op === 'mark') alMark(b.dataset.s, g, Number(b.dataset.k));
  else if (b.dataset.op === 'shift') {
    const s = b.dataset.s, dir = Number(b.dataset.dir);
    alApply(() => AL.m.shift(s, g, dir, shiftCount(s, g, dir)));
  }
});
$('#btn-al-undo').addEventListener('click', () => { if (AL?.hist.length) { AL.m.restore(AL.hist.pop()); renderAligner(); } });
$('#btn-al-cancel').addEventListener('click', () => endAligner());
$('#btn-al-save').addEventListener('click', saveAlignment);
$('#btn-align').addEventListener('click', startAligner);

function endAligner() {
  S.mode = 'read'; AL = null;
  $('#aligner').hidden = true;
  $('#reading-tools').style.visibility = '';
  if (S.prefs?.script === 'deva') renderPassage();
  updateStatus();
  const r = S.results.get(S.current);
  if (r) showApparatus(S.current, r.res); else collateCurrent();
}

async function saveAlignment() {
  if (!AL) return;
  const id = AL.id;
  const xml = AL.m.toXML({corrected: true});
  const resp = await (await apiFetch('/api/alignments', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({alignments: {[id]: xml}, message: `Alignment for ${id} corrected by hand`})})).json().catch(e => ({ok: false, errors: [e.message]}));
  if (!resp.ok) { toast('Not saved: ' + (resp.errors || []).join(' '), true, 9000); return; }
  S.alignFile.set(id, xml);
  S.forceFresh.delete(id);
  const r = S.collator.apparatus(id, xml);
  S.results.set(id, {hash: serializeEl(S.byId.get(id)), res: {...r, alignXML: xml, source: 'file'}});
  endAligner();
  toast(`Corrected alignment saved to ${S.cfg.alignmentsDir}/${id}.xml${commitNote(resp)}. The editor will use it from now on.`, commitBad(resp), commitWait(resp, 7000));
}

// ================================================================ correcting a witness transcription
function editWitness(w, el, box) {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  if (isMulti()) { needOne(); return; }
  S.mode = 'witness';
  updateStatus();
  const ta = h('textarea', {class: 'wit-src', spellcheck: 'false'});
  ta.value = serializeEl(el);
  const apply = h('button', {class: 'primary'}, `Save to ${w.file}`);
  const cancel = h('button', {}, 'Cancel');
  const note = h('p', {class: 'muted'}, `This corrects the transcription of ${w.siglum} itself and is saved straight away to its file (with a git commit). The passage is then collated again.`);
  box.replaceChildren(note, ta, h('div', {class: 'edit-bar'}, h('span', {class: 'spacer'}), cancel, apply));
  ta.focus();
  cancel.addEventListener('click', () => { S.mode = 'read'; updateStatus(); renderWitnesses(); });
  apply.addEventListener('click', () => saveWitness(w, el, nfc(ta.value)));
}

async function saveWitness(w, el, txt) {
  const id = S.current;
  let node;
  try {
    const wrap = parseXML(`<wrap xmlns="${TEI_NS}">${txt}</wrap>`, 'passage').documentElement;
    const els = [...wrap.children];
    if (els.length !== 1) throw new Error('the box must contain exactly one element');
    node = els[0];
    if (node.localName !== el.localName || (xmlid(node) || '') !== (xmlid(el) || '') || (node.getAttribute('corresp') || '') !== (el.getAttribute('corresp') || ''))
      throw new Error('the outer element, its xml:id and corresp must stay the same');
  } catch (e) { toast('Not saved: ' + e.message, true, 7000); return; }
  const before = serializeEl(el);
  const imported = w.doc.importNode(node, true);
  imported.removeAttributeNS('http://www.w3.org/2000/xmlns/', 'xmlns');
  if (serializeEl(imported) === before) { S.mode = 'read'; updateStatus(); renderWitnesses(); return; }
  const xid = xmlid(el);
  const span = xid ? w.span.ids.get(xid) : null;
  const corr = (el.getAttribute('corresp') || '').split(/\s+/)[0];
  const sp = span || (corr ? w.span.corresps.get(corr) : null);
  if (!sp) { toast(`Cannot find this passage in ${w.file}.`, true); return; }
  if (fileIsCorrected(id) && await ask('Replace the corrected alignment?', [
    `The alignment of ${id} was corrected by hand. After changing ${w.siglum}'s transcription it will be replaced by a fresh collation (the corrected one stays in git history).`],
    [['back', 'Go back to editing'], ['replace', 'Save and replace the alignment', true]]) !== 'replace') return;
  const content = w.raw.slice(0, sp[0]) + patchElement(w.raw.slice(sp[0], sp[1]), before, serializeEl(imported)) + w.raw.slice(sp[1]);
  let check;
  try { check = parseXML(content, w.file); } catch (e) { toast('Not saved: ' + e.message, true, 8000); return; }
  const resp = await (await apiFetch('/api/save', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({file: w.file, baseMtime: w.mtime, content, message: `${w.siglum} (${w.file}): corrected transcription of ${id}`})})).json().catch(e => ({ok: false, errors: [e.message]}));
  if (!resp.ok) { toast('Not saved: ' + (resp.errors || []).join(' '), true, 10000); return; }
  w.raw = content; w.mtime = resp.mtime; w.span = scanRaw(content); w.doc = check;
  S.collator.setFile(w.file, check);
  S.results.delete(id);
  S.forceFresh.add(id);
  if (S.cfg.alignmentsDir) S.pendingAlign.add(id);
  S.mode = 'read'; updateStatus();
  renderWitnesses();
  collateCurrent();
  toast(`Saved ${w.file}${commitNote(resp)}. Collating the passage again.`, commitBad(resp), commitWait(resp, 6000));
}

// ================================================================ edit text (visual)
const TOKEN_LABEL = {
  caesura: () => '|', anchor: el => '◆' + (xmlid(el) || '').replace(/^.*-n/, 'n'), gap: el => '‡', metamark: () => '※',
  pb: el => `[${el.getAttribute('n') || 'pb'}]`, lb: () => '⏎', cb: () => '¦'
};
let editCtx = null;

function editableLines(el) {
  if (['l', 'p'].includes(el.localName)) return [el];
  const ls = [...el.children].filter(c => ['l', 'p'].includes(c.localName));
  return ls.length ? ls : [el];
}

function startEdit() {
  if (S.mode !== 'read') return;
  if (isMulti()) { needOne(); return; }
  const el = S.byId.get(S.current);
  if (!el) return;
  S.mode = 'edit';
  CSS.highlights?.clear();
  const box = $('#passage');
  box.classList.add('editing');
  markScript(box);
  const lines = editableLines(el);
  const rows = [];
  const model = lines.map(L => {
    const items = []; // {type:'text', node} | {type:'chip', node}
    for (const c of L.childNodes) {
      if (c.nodeType === 3) items.push({type: 'text', node: c});
      else if (c.nodeType === 1 && !MUTED.has(c.localName)) items.push({type: 'chip', node: c});
      else if (c.nodeType === 1) items.push({type: 'fixed', node: c});
    }
    return {L, items};
  });
  for (const m of model) {
    const row = h('div', {class: 'erow', contenteditable: 'true', spellcheck: 'false'});
    m.items.forEach((it, k) => {
      if (it.type === 'text') row.append(collapseWithMap(it.node.data).out);
      else if (it.type === 'chip') {
        const n = it.node.localName;
        const label = TOKEN_LABEL[n] ? TOKEN_LABEL[n](it.node) : it.node.textContent.replace(/\s+/g, ' ') || n;
        row.append(h('span', {class: 'tok' + (TOKEN_LABEL[n] ? '' : ' texty') + (n === 'anchor' ? ' anchor' : ''), contenteditable: 'false',
          'data-k': k, title: TOKEN_LABEL[n] ? `<${n}>` : `<${n}> — use TEI source to change the words inside`}, label));
      }
    });
    rows.push(row);
  }
  const trailers = [...el.children].filter(c => MUTED.has(c.localName)).map(c => h('div', {class: 'trailer'}, c.textContent.trim()));
  box.replaceChildren(...rows, ...trailers);
  editCtx = {el, model, rows, before: serializeEl(el)};
  $('#edit-bar').hidden = false; $('#chk-emend').checked = false;
  $('#reading-tools').style.visibility = 'hidden';
  updateStatus();
  rows[0]?.focus();
}

function readRow(row) {
  // -> [{type:'text', s}, {type:'chip', k}] with consecutive text merged
  const out = [];
  const push = s => { if (out.length && out[out.length - 1].type === 'text') out[out.length - 1].s += s; else out.push({type: 'text', s}); };
  const walk = n => {
    for (const c of n.childNodes) {
      if (c.nodeType === 3) push(c.data);
      else if (c.nodeType === 1 && c.classList.contains('tok')) out.push({type: 'chip', k: Number(c.dataset.k)});
      else if (c.nodeType === 1 && c.tagName === 'BR') push(' ');
      else if (c.nodeType === 1) walk(c);
    }
  };
  walk(row);
  return out;
}

function finishEdit(commit) {
  if (S.mode !== 'edit' || !editCtx) return;
  const {el, model, rows, before} = editCtx;
  if (!commit) { endEdit(); return; }
  // plan the new children of each line, checking that markup tokens kept their order
  const plans = [];
  for (let r = 0; r < rows.length; r++) {
    const items = model[r].items;
    const edited = readRow(rows[r]);
    const chipsNew = edited.filter(x => x.type === 'chip').map(x => x.k);
    const ok = chipsNew.every((k, i) => i === 0 || k > chipsNew[i - 1]);
    if (!ok) { toast('Markup tokens (grey boxes) cannot be moved or duplicated here. Use “TEI source” for that.', true, 6000); return; }
    // region j = original items strictly between surviving chip j-1 and chip j
    const bounds = [-1, ...chipsNew, items.length];
    const segs = []; let cur = '';
    for (const x of edited) { if (x.type === 'text') cur += x.s; else { segs.push(cur); cur = ''; } }
    segs.push(cur);
    const newKids = [];
    for (let j = 0; j < bounds.length - 1; j++) {
      const lo = bounds[j], hi = bounds[j + 1];
      const raw = items.slice(lo + 1, hi).filter(it => it.type === 'text').map(it => it.node.data).join('');
      const fixed = items.slice(lo + 1, hi).filter(it => it.type === 'fixed').map(it => it.node);
      const merged = nfc(mergeText(raw, nfc(segs[j])));
      if (merged) newKids.push(merged);
      newKids.push(...fixed);
      if (hi < items.length) newKids.push(items[hi].node);
    }
    plans.push({L: model[r].L, newKids});
  }
  const oldPlain = el.textContent;
  // apply
  const undoDoc = S.doc.cloneNode(true);
  for (const {L, newKids} of plans) {
    L.replaceChildren(...newKids.map(k => typeof k === 'string' ? S.doc.createTextNode(k) : k));
  }
  const after = serializeEl(el);
  if (after === before) { endEdit(); return; }
  S.undo.push({doc: undoDoc, current: S.current, log: [...S.log]}); S.redo = [];
  const {from, to} = describeChange(oldPlain.replace(/\s+/g, ' '), el.textContent.replace(/\s+/g, ' '));
  S.log.push(`${S.current}: changed “${from}” to “${to}”`);
  const emend = $('#chk-emend').checked;
  endEdit();
  reindex();
  changed(S.current);
  if (emend) {
    // anchor goes after the last changed word
    const point = findWordEnd(el, to);
    openNoteDialog({title: 'Record the emendation', type: 'Emendation', point,
      text: `We emend <foreign>${from || '…'}</foreign> to <foreign>${to || '…'}</foreign> .`.replace(' .', '.')});
  } else toast('Text changed. Undo with Ctrl+Z.');
}

function findWordEnd(el, words) {
  const last = (words || '').trim().split(/\s+/).pop();
  if (!last) return null;
  const walker = el.ownerDocument.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  let found = null;
  while (walker.nextNode()) {
    const t = walker.currentNode;
    if (t.parentNode && MUTED.has(t.parentNode.localName)) continue;
    const i = t.data.lastIndexOf(last);
    if (i >= 0) found = {node: t, offset: i + last.length, text: last};
  }
  return found;
}

function endEdit() {
  S.mode = 'read'; editCtx = null;
  $('#edit-bar').hidden = true; $('#source-box').hidden = true;
  $('#reading-tools').style.visibility = '';
  renderPassage(); updateStatus();
}

// ================================================================ edit TEI source
function startSource() {
  if (S.mode !== 'read') return;
  if (isMulti()) { needOne(); return; }
  const el = S.byId.get(S.current);
  S.mode = 'source';
  $('#source-text').value = serializeEl(el);
  $('#source-box').hidden = false;
  $('#reading-tools').style.visibility = 'hidden';
  if (S.prefs?.script === 'deva') renderPassage();
  updateStatus();
  $('#source-text').focus();
}
function applySource() {
  const el = S.byId.get(S.current);
  const txt = nfc($('#source-text').value);
  let node;
  try {
    const wrap = parseXML(`<wrap xmlns="${TEI_NS}">${txt}</wrap>`, 'passage').documentElement;
    const els = [...wrap.children];
    if (els.length !== 1) throw new Error('the box must contain exactly one element');
    node = els[0];
    if (xmlid(node) !== S.current) throw new Error(`the xml:id must stay "${S.current}"`);
    const ids = [...node.getElementsByTagNameNS(TEI_NS, '*')].map(xmlid).filter(Boolean);
    const clash = ids.find(i => S.byId.has(i) && !el.contains(S.byId.get(i)));
    if (clash) throw new Error(`xml:id "${clash}" is already used elsewhere`);
  } catch (e) { toast('Not applied: ' + e.message, true, 7000); return; }
  if (serializeEl(node) === serializeEl(el)) { endEdit(); return; }
  snapshot(`${S.current}: edited TEI source`);
  el.replaceWith(S.doc.importNode(node, true));
  endEdit(); reindex(); changed(S.current);
  toast('Passage updated. Undo with Ctrl+Z.');
}

// ================================================================ merging and splitting passages
// Both change the edition and every witness file together and are saved straight away, as one git commit
// (like a correction to a witness). There is nothing left to undo in the page, so they wait until all is saved.
function restructureReady() {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return false; }
  if (S.log.length) { toast('Save your changes first: merging and splitting rewrite the edition and the witness files straight away.', true, 7000); return false; }
  if (S.badFiles.some(b => (S.cfg.witnesses || []).includes(b.file))) {
    toast(`Not possible while a witness file cannot be read (${S.badFiles.map(b => b.file).join(', ')}): its passages would be left behind.`, true, 9000); return false; }
  return true;
}
const sectionFiles = () => [
  {file: S.editionFile, raw: S.raw, doc: S.origDoc, span: S.span, mtime: S.mtime, edition: true, siglum: S.collator.siglum, title: 'the edition'},
  ...S.witnesses.map(w => ({file: w.file, raw: w.raw, doc: w.doc, span: w.span, mtime: w.mtime, siglum: w.siglum, title: w.title, w}))];
const onFiles = fn => sectionFiles().map(f => { try { return {f, res: fn(f)}; } catch (e) { return {f, error: e.message}; } });
const filesReport = rows => h('table', {}, ...rows.map(r => h('tr', {'data-file': r.f.file, 'data-status': r.error ? 'error' : r.res.status},
  h('td', {class: 'sig'}, r.f.siglum), h('td', {class: 'muted'}, r.f.file),
  h('td', {class: r.error ? 'error' : r.res.status === 'unchanged' ? 'muted' : ''}, r.error ? `Cannot be done: ${r.error}.` : r.res.why))));
const wayBack = () => h('p', {class: 'muted'}, 'This is written to the files straight away',
  S.gitOn ? ', as one git commit. Ctrl+Z does not undo it: to go back, revert that commit in git.'
          : '. This folder is not under git, so there is no way back: make a copy of the folder first.',
  S.cfg.alignmentsDir && S.cfg.writeAlignments !== false ? ' The alignment files of these passages are replaced by fresh collations.' : '');
let rsGo = null;
function restructureDialog(action, ...content) {
  $('#rs-body').replaceChildren(...content.filter(Boolean));
  $('#rs-error').hidden = true;
  $('#btn-rs-go').textContent = action; $('#btn-rs-go').disabled = false;
  if (!$('#restructure-dialog').open) $('#restructure-dialog').showModal();
}
const rsError = msg => { const e = $('#rs-error'); e.textContent = msg; e.hidden = !msg; };
async function correctedAlignments(ids) {
  if (!S.cfg.alignmentsDir) return [];
  await Promise.all(ids.map(alignFileText));
  return ids.filter(fileIsCorrected);
}
// Write the new files, then take them as what is on disk (as after Save and after a witness correction).
// `gone`: passages that no longer exist; `fresh`: passages whose text is new and must be collated again.
async function commitRestructure(rows, {gone, fresh, message}) {
  const changed = rows.filter(r => r.res.content !== r.f.raw);
  const writeAl = !!S.cfg.alignmentsDir && S.cfg.writeAlignments !== false;
  $('#btn-rs-go').disabled = true;
  let resp;
  try {
    resp = await (await apiFetch('/api/restructure', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({files: changed.map(r => ({file: r.f.file, baseMtime: r.f.mtime, content: r.res.content})),
                            removeAlignments: writeAl ? [...new Set([...gone, ...fresh])] : [], message})})).json();
  } catch (e) { resp = {ok: false, errors: ['the local server did not answer. Is it still running?']}; }
  $('#btn-rs-go').disabled = false;
  if (!resp.ok) { rsError('Nothing was changed: ' + (resp.errors || []).join(' ')); return null; }
  for (const r of changed) {
    const mtime = resp.mtimes[r.f.file];
    S.mtimes[r.f.file] = mtime;
    if (r.f.edition) {
      S.raw = r.res.content; S.mtime = mtime; S.origDoc = r.res.doc; S.span = scanRaw(S.raw);
      S.doc = S.origDoc.cloneNode(true);
      assignKeys(S.doc);
      S.collator.setEdition(S.doc);
      S.undo = []; S.redo = []; S.log = [];
      S.baseProblems = new Set(noteProblems(S.origDoc));
    } else {
      const w = r.f.w;
      w.raw = r.res.content; w.mtime = mtime; w.span = scanRaw(w.raw); w.doc = r.res.doc;
      S.collator.setFile(w.file, w.doc);
    }
  }
  S.chapter = new Map();
  reindex();
  rememberOriginal();
  for (const id of [...gone, ...fresh]) {
    S.results.delete(id); S.forceFresh.delete(id); S.pendingAlign.delete(id);
    if (writeAl) S.alignFile.set(id, null); else S.alignFile.delete(id);
  }
  if (writeAl) for (const id of fresh) S.pendingAlign.add(id);
  $('#restructure-dialog').close();
  return resp;
}

// ---------------------------------------------------------------- merge the passages shown
async function openMerge() {
  if (!restructureReady()) return;
  const ids = [...S.selection];
  if (ids.length < 2) { toast('Show the passages to merge first (Shift-click in the passage list).'); return; }
  const i0 = S.blocks.indexOf(ids[0]);
  if (!ids.every((id, k) => S.blocks[i0 + k] === id)) { toast('Only passages that follow one another can be merged. Shift-click selects such a run.', true, 7000); return; }
  const keep = ids[0];
  const rows = onFiles(f => mergeInFile({...f, ids, name: f.file}));
  const corrected = await correctedAlignments(ids);
  const warnings = [...new Set(rows.flatMap(r => r.res?.warnings || []))];
  const bad = rows.some(r => r.error);
  restructureDialog('Merge',
    h('h3', {}, `Merge ${ids.length} passages into ${keep}`),
    h('p', {}, `The text of ${selectionLabel(ids, S.blocks)} becomes one passage with the xml:id `, h('b', {}, keep),
      ', in the edition and in every witness that has these passages. Their notes go with them. No text is changed: only the tags between the passages are removed.'),
    filesReport(rows),
    bad ? h('p', {class: 'error'}, 'Nothing can be merged until the files marked above are put right (for instance with a witness’s “edit”, or in your XML editor); then reload this page.') : null,
    warnings.length ? h('ul', {}, ...warnings.map(w => h('li', {}, w))) : null,
    rows.some(r => r.res?.reordered) ? h('p', {}, `${rows.filter(r => r.res?.reordered).map(r => r.f.siglum).join(', ')}: these passages stand in another order than in the edition. Their text is joined as it stands in the file, in that order; the apparatus of ${keep} will show the transposition.`) : null,
    corrected.length ? h('p', {class: 'error'}, `The alignment of ${corrected.join(', ')} was corrected by hand. It will be replaced by a fresh collation of the merged passage (the corrected one stays in git history).`) : null,
    wayBack());
  $('#btn-rs-go').disabled = bad;
  rsGo = async () => {
    const resp = await commitRestructure(rows, {gone: ids.slice(1), fresh: [keep], message: `Passages ${ids.join(', ')} merged into ${keep}`});
    if (!resp) return;
    S.selection = [keep]; S.current = keep;
    renderList(); openPassage(keep); updateStatus();
    toast(`Merged into ${keep}: ${resp.written.length} file(s) changed${commitNote(resp)}.`, commitBad(resp), commitWait(resp, 7000));
    flushAlignments();
  };
}

// ---------------------------------------------------------------- split the passage shown
// The place is chosen in the edition's text; the alignment then says where that falls in each witness.
// Every witness is shown so that its place can be checked and moved.
let SP = null;   // {id, rows: [{f, el, text, offset, manual, guess}]}
function openSplit() {
  if (!restructureReady()) return;
  if (isMulti()) { needOne(); return; }
  const id = S.current;
  const rows = sectionFiles().map(f => ({f, el: findPassage(f.doc, id)})).filter(r => r.el)
    .map(r => ({...r, text: textNodesOf(r.el).map(t => t.data).join(''), offset: null, manual: false, guess: ''}));
  if (!rows.length || !rows[0].f.edition) return;
  if (!rows[0].text.trim()) { toast('This passage has no text to split.', true); return; }
  // start from the word last clicked or selected in the text, if any
  let start = null;
  const pt = teiPointFromSelection(), nodes = textNodesOf(S.byId.get(id));
  if (pt && nodes.includes(pt.node)) start = nodes.slice(0, nodes.indexOf(pt.node)).reduce((a, t) => a + t.data.length, 0) + pt.offset;
  SP = {id, rows, list: h('div', {id: 'sp-rows'})};
  const first = h('input', {id: 'sp-first', value: id, spellcheck: 'false'}), second = h('input', {id: 'sp-second', value: id + 'b', spellcheck: 'false'});
  restructureDialog('Split',
    h('h3', {}, `Split ${id} in two`),
    h('p', {}, 'Click in the text of the edition where the second passage is to begin. Each witness is then marked at the matching place, going by the alignment: ',
      'check them, and click in a witness (or use ‹ ›, « » for a word) to move its mark. The shaded text becomes the second passage. ',
      'A witness marked at its very beginning or end keeps its text whole, in the second or the first passage.'),
    h('div', {class: 'ids'}, h('label', {}, 'xml:id of the first part', first), h('label', {}, 'xml:id of the second part', second)),
    SP.list, wayBack());
  if (start !== null && offsetPlace(rows[0].el, snapOffset(rows[0].el, start)) === 'inside') setSplitOffset(rows[0], start);
  else renderSplit();
  correctedAlignments([id]).then(c => { if (c.length && SP?.id === id) SP.list.after(h('p', {class: 'error'},
    `The alignment of ${id} was corrected by hand. It will be replaced by fresh collations of the two parts (the corrected one stays in git history).`)); });
  rsGo = runSplit;
}
function setSplitOffset(row, offset, manual = false) {
  row.offset = snapOffset(row.el, offset);
  if (row.f.edition) suggestSplit(); else { row.manual = manual; row.guess = ''; }
  renderSplit();
}
function suggestSplit() {
  const ed = SP.rows[0], ignore = new Set(S.collator.ignore);
  let parts = new Map();
  const r = S.results.get(SP.id);
  if (r?.res.alignXML && r.hash === serializeEl(S.byId.get(SP.id))) {
    try { parts = alignedParts(r.res.alignXML, S.collator.siglum, offsetToCount(ed.el, ed.offset, ignore)); } catch (e) { console.warn('no suggestion from the alignment', e); }
  }
  for (const row of SP.rows.slice(1)) {
    if (row.manual) continue;
    // a witness with corrections has two rows in the alignment (Kac, Kpc): its corrected text is followed
    const part = [row.f.siglum, row.f.siglum + 'pc', row.f.siglum + 'ac'].map(k => parts.get(k)).find(Boolean);
    const at = part ? locateParts(row.el, part, ignore) : null;
    if (at) { row.offset = at.offset; row.guess = at.sure ? 'by the alignment' : 'by the alignment — please check'; }
    else {   // no alignment to go by: the same proportion of the text, at the next word
      let o = Math.round(row.text.length * ed.offset / Math.max(1, ed.text.length));
      while (o < row.text.length && /\S/.test(row.text[o])) o++;
      row.offset = snapOffset(row.el, o); row.guess = 'a rough guess (no alignment): please check';
    }
  }
}
function splitNudge(row, kind) {
  const s = row.text; let o = row.offset ?? 0;
  if (kind === 'char-') { o--; while (o > 0 && /\s/.test(s[o])) o--; }
  if (kind === 'char+') o++;
  if (kind === 'word-') { o--; while (o > 0 && /\s/.test(s[o])) o--; while (o > 0 && /\S/.test(s[o - 1])) o--; }
  if (kind === 'word+') { while (o < s.length && /\S/.test(s[o])) o++; }
  setSplitOffset(row, Math.max(0, o), true);
}
function splitText(row) {
  const box = h('div', {class: 'sptext'}), starts = new Map();
  let flat = 0, placed = row.offset === null;
  const mark = () => h('span', {class: 'split-mark', title: 'the second passage begins here'});
  const put = (into, text, start) => {
    if (!text) return;
    const t = document.createTextNode(text); starts.set(t, start);
    into.append(row.offset !== null && start >= row.offset ? h('span', {class: 'part2'}, t) : t);
  };
  const walk = (n, into) => {
    for (const c of n.childNodes) {
      if (c.nodeType === 3) {
        const a = flat; flat += c.data.length;
        if (!placed && row.offset >= a && row.offset < flat) {
          put(into, c.data.slice(0, row.offset - a), a); into.append(mark()); placed = true; put(into, c.data.slice(row.offset - a), row.offset);
        } else put(into, c.data, a);
      } else if (c.nodeType === 1) {
        const name = c.localName;
        if (name in CHIP) { into.append(h('span', {class: `chip ${name}`, 'data-label': CHIP[name](c) || (name === 'anchor' ? '•' : '')})); continue; }
        const el = ['lg', 'l', 'p'].includes(name) || MUTED.has(name) ? h('div', {class: name}) : h('span', {class: SPANCLASS[name] || `tei-${name}`});
        walk(c, el); into.append(el);
      }
    }
  };
  walk(row.el, box);
  if (!placed) box.append(mark());
  box.addEventListener('click', e => {
    const pos = document.caretPositionFromPoint ? document.caretPositionFromPoint(e.clientX, e.clientY) : null;
    const rng = !pos && document.caretRangeFromPoint ? document.caretRangeFromPoint(e.clientX, e.clientY) : null;
    const node = pos ? pos.offsetNode : rng?.startContainer, off = pos ? pos.offset : rng?.startOffset;
    if (node && starts.has(node)) setSplitOffset(row, starts.get(node) + off, true);
  });
  return box;
}
function renderSplit() {
  const ed = SP.rows[0];
  SP.list.replaceChildren(...SP.rows.map((row, i) => {
    if (i && ed.offset === null) return null;
    const place = row.offset === null ? null : offsetPlace(row.el, row.offset);
    const where = row.offset === null ? 'click where the second passage begins'
      : place === 'start' ? 'all of this goes to the second passage' : place === 'end' ? 'all of this stays in the first passage' : row.guess;
    const nudge = (label, kind, title) => h('button', {title, disabled: row.offset === null, onclick: () => splitNudge(row, kind)}, label);
    return h('div', {class: 'sprow' + (i ? '' : ' edition'), 'data-siglum': row.f.siglum},
      h('div', {class: 'sphead'}, h('span', {class: 'wsig sig'}, row.f.siglum), h('span', {class: 'wtitle', title: row.f.title}, i ? row.f.title : 'the edition'),
        h('span', {class: 'spacer'}), h('span', {class: 'spwhere'}, where),
        nudge('«', 'word-', 'A word earlier'), nudge('‹', 'char-', 'A letter earlier'), nudge('›', 'char+', 'A letter later'), nudge('»', 'word+', 'A word later')),
      splitText(row));
  }));
  const missing = S.witnesses.filter(w => !SP.rows.some(r => r.f.w === w)).map(w => w.siglum);
  if (missing.length) SP.list.append(h('p', {class: 'muted'}, `Not in ${missing.join(', ')}.`));
  rsError('');
}
async function runSplit() {
  const {id} = SP, ed = SP.rows[0];
  const firstId = nfc($('#sp-first').value.trim()), secondId = nfc($('#sp-second').value.trim());
  if (ed.offset === null) { rsError('Click in the text of the edition where the second passage is to begin.'); return; }
  for (const n of [firstId, secondId]) if (!validId(n)) { rsError(`“${n}” cannot be an xml:id: use letters, digits, full stops, hyphens and underscores, beginning with a letter.`); return; }
  const offsets = new Map(SP.rows.map(r => [r.f.file, r.offset]));
  const rows = onFiles(f => splitInFile({...f, id, firstId, secondId, offset: offsets.get(f.file), name: f.file}));
  const bad = rows.filter(r => r.error);
  if (bad.length) { rsError('Nothing was changed. ' + bad.map(r => `${r.f.siglum} (${r.f.file}): ${r.error}.`).join(' ')); return; }
  const warnings = [...new Set(rows.flatMap(r => r.res.warnings))];
  const resp = await commitRestructure(rows, {gone: firstId === id ? [] : [id], fresh: [firstId, secondId],
    message: `Passage ${id} split into ${firstId} and ${secondId}`});
  if (!resp) return;
  SP = null;
  S.selection = [firstId]; S.current = firstId;
  renderList(); showSeveral([firstId, secondId], firstId); updateStatus();
  toast(`${id} is now ${firstId} and ${secondId}: ${resp.written.length} file(s) changed${commitNote(resp)}.`
    + (warnings.length ? ' Note: ' + warnings.join('; ') : ''), commitBad(resp), commitWait(resp, warnings.length ? 12000 : 7000));
  flushAlignments();
}

// ================================================================ saving
function buildRaw() {
  const edits = [];
  const raw = S.raw;
  // passages
  for (const id of S.blocks) {
    const cur = S.byId.get(id), old = S.origById.get(id);
    if (!old) continue;
    const a = serializeEl(cur), b = serializeEl(old);
    if (a !== b) {
      const span = S.span.ids.get(id);
      if (!span) throw new Error(`cannot find ${id} in the file`);
      edits.push({start: span[0], end: span[1], text: patchElement(raw.slice(span[0], span[1]), b, a), order: 0});
    }
  }
  // standOffs (notes)
  const origSO = teiEls(S.origDoc, 'standOff');
  const curSO = teiEls(S.doc, 'standOff');
  const byKey = new Map(curSO.filter(s => s.hasAttribute(KEY_ATTR)).map(s => [s.getAttribute(KEY_ATTR), s]));
  const touchedNotes = curSO.some(s => !s.hasAttribute(KEY_ATTR)) || origSO.some((o, k) => !byKey.has(String(k)) || serializeEl(byKey.get(String(k))) !== serializeEl(o));
  if (touchedNotes && !S.keysOk) throw new Error('the notes in this file could not be matched to the file text, so notes cannot be saved');
  origSO.forEach((o, k) => {
    const [s, e] = S.span.standOffs[k];
    const c = byKey.get(String(k));
    if (!c) { // deleted: also remove the line break before it
      let s2 = s; while (s2 > 0 && /[ \t]/.test(raw[s2 - 1])) s2--; if (raw[s2 - 1] === '\n') s2--;
      edits.push({start: s2, end: e, text: '', order: 0});
    } else if (serializeEl(c) !== serializeEl(o)) edits.push({start: s, end: e, text: patchElement(raw.slice(s, e), serializeEl(o), serializeEl(c)), order: 0});
  });
  curSO.forEach((so, i) => {
    if (so.hasAttribute(KEY_ATTR)) return;
    let pos = null, text = null;
    const ws = so.previousSibling && so.previousSibling.nodeType === 3 && /^\s+$/.test(so.previousSibling.data) ? so.previousSibling.data : '\n';
    for (let j = i - 1; j >= 0; j--) if (curSO[j].hasAttribute(KEY_ATTR)) { pos = S.span.standOffs[Number(curSO[j].getAttribute(KEY_ATTR))][1]; text = ws + serializeEl(so); break; }
    if (pos === null) for (let j = i + 1; j < curSO.length; j++) if (curSO[j].hasAttribute(KEY_ATTR)) { pos = S.span.standOffs[Number(curSO[j].getAttribute(KEY_ATTR))][0]; text = serializeEl(so) + ws; break; }
    if (pos === null) { pos = S.span.teiEnd; text = serializeEl(so) + '\n'; }
    edits.push({start: pos, end: pos, text, order: i + 1});
  });
  edits.sort((x, y) => (y.start - x.start) || (y.order - x.order));
  let out = raw;
  for (const e of edits) out = out.slice(0, e.start) + e.text + out.slice(e.end);
  return {content: out, nEdits: edits.length};
}

async function save() {
  if (S.mode !== 'read' || !S.log.length) return;
  let built;
  try { built = buildRaw(); } catch (e) { toast('Not saved: ' + e.message, true, 8000); return; }
  // check our own result before sending
  let check;
  try { check = parseXML(built.content, S.editionFile); } catch (e) { toast('Not saved: ' + e.message, true, 8000); return; }
  const changedIds = S.blocks.filter(id => S.origById.get(id) && serializeEl(S.byId.get(id)) !== serializeEl(S.origById.get(id)));
  // alignment files that are ready go with this save; the others follow when collated. Those are only
  // put on the waiting list once the save is done: a collation that finishes while the save is on its way
  // looks at that list, finds the passage still unsaved, and would strike it off for good.
  const alignments = {}, alignLater = [];
  // a hand-corrected alignment that no longer fits the changed text is only replaced with permission
  const corrected = changedIds.filter(id => fileIsCorrected(id) && !(S.results.get(id)?.res.source === 'file' && S.results.get(id)?.hash === serializeEl(S.byId.get(id))));
  let keepOld = new Set();
  if (corrected.length) {
    const a = await ask('A corrected alignment no longer fits', [
      `You have corrected the alignment of ${corrected.join(', ')} by hand, and your text changes mean it no longer fits.`,
      'A fresh collation replaces it (the corrected one stays in git history). If you keep your corrected alignment, it is flagged until you redo it.'],
      [['cancel', 'Do not save yet'], ['keep', 'Keep my corrected alignment'], ['replace', 'Replace with a fresh collation', true]]);
    if (a === 'keep') keepOld = new Set(corrected);
    else if (a !== 'replace') { updateStatus(); return; }
  }
  if (S.cfg.writeAlignments !== false) for (const id of changedIds) {
    if (keepOld.has(id)) continue;
    const r = S.results.get(id);
    if (r && r.hash === serializeEl(S.byId.get(id)) && r.res.alignXML) alignments[id] = r.res.alignXML;
    else alignLater.push(id);
  }
  const newProblems = noteProblems(check).filter(p => !S.baseProblems.has(p));
  if (newProblems.length && await ask('Notes that point nowhere', ['This save would leave notes that point nowhere:', h('ul', {}, ...newProblems.map(p => h('li', {}, p)))],
    [['cancel', 'Do not save yet'], ['save', 'Save anyway', true]]) !== 'save') { updateStatus(); return; }
  const lines = [...new Set(S.log)];
  const message = (lines.length === 1 ? lines[0] : `${lines.length} edits in ${S.editionFile}`) + (lines.length > 1 ? '\n\n' + lines.map(l => '- ' + l).join('\n') : '');
  $('#btn-save').disabled = true; $('#status').textContent = 'Saving…';
  let resp;
  try {
    resp = await (await apiFetch('/api/save', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({file: S.editionFile, baseMtime: S.mtime, content: built.content, alignments, message})})).json();
  } catch (e) { toast('Not saved: the local server did not answer. Is it still running?', true, 9000); updateStatus(); return; }
  if (!resp.ok && resp.conflict) {
    updateStatus();
    const n = S.log.length;
    const a = await ask('Not saved: the file has changed on disk', [
      `${S.editionFile} is no longer the file this window opened (another editor changed it, or Dropbox brought in a newer version), so your ${n} change${n > 1 ? 's were' : ' was'} not saved.`,
      'They are still here in this window, and they would be lost by reloading the page. You can save your version of the edition as a separate file beside it, then reload and compare the two.'],
      [['later', 'Not now'], ['copy', 'Save my version as a copy', true]]);
    if (a === 'copy' && await saveCopy(built.content)) { await clearRecovery(); recoverySent = new XMLSerializer().serializeToString(S.doc); }
    return;
  }
  if (!resp.ok) { toast('Not saved: ' + resp.errors.join(' '), true, 12000); updateStatus(); return; }
  // adopt the saved file as the new baseline
  S.raw = built.content; S.mtime = resp.mtime;
  S.origDoc = check; S.span = scanRaw(S.raw);
  S.doc = S.origDoc.cloneNode(true);
  assignKeys(S.doc);
  S.collator.setEdition(S.doc);
  S.undo = []; S.redo = []; S.log = [];
  S.baseProblems = new Set(noteProblems(S.origDoc));
  reindex();
  rememberOriginal();
  refreshView();
  renderList();
  updateStatus();
  const extra = Object.keys(alignments).length ? ` and ${Object.keys(alignments).length} alignment file(s)` : '';
  for (const [id, xml] of Object.entries(alignments)) { S.pendingAlign.delete(id); S.alignFile.set(id, xml); }
  toast(`Saved ${S.editionFile}${extra}${commitNote(resp)}.`, commitBad(resp), commitWait(resp, 6000));
  keepRecovery();     // nothing is unsaved now: the recovery copy goes
  for (const id of alignLater) S.pendingAlign.add(id);
  flushAlignments();
}

// ================================================================ wiring
setupMenu($('#help-menu'));
setupMenu($('#file-menu'));
$('#btn-updates').addEventListener('click', checkForUpdates);
$('#btn-about').addEventListener('click', showAbout);
$('#btn-projects').addEventListener('click', () => { location.href = '/choose'; });  // beforeunload warns about unsaved changes
$('#btn-prev').addEventListener('click', () => go(-1));
$('#btn-next').addEventListener('click', () => go(1));
$('#btn-edit').addEventListener('click', startEdit);
$('#btn-edit-cancel').addEventListener('click', () => finishEdit(false));
$('#btn-edit-done').addEventListener('click', () => finishEdit(true));
$('#btn-source').addEventListener('click', startSource);
$('#btn-source-cancel').addEventListener('click', () => endEdit());
$('#btn-source-apply').addEventListener('click', applySource);
$('#btn-save').addEventListener('click', save);
$('#btn-undo').addEventListener('click', doUndo);
$('#btn-redo').addEventListener('click', doRedo);
$('#filter').addEventListener('input', () => renderList());
$('#btn-several').addEventListener('click', () => setSeveral(!S.several));
$('#btn-single').addEventListener('click', () => openPassage(S.current));
$('#btn-merge').addEventListener('click', openMerge);
$('#btn-split').addEventListener('click', openSplit);
$('#btn-rs-cancel').addEventListener('click', () => $('#restructure-dialog').close());
$('#btn-rs-go').addEventListener('click', () => rsGo?.());
$('#restructure-dialog').addEventListener('close', () => { SP = null; rsGo = null; });
$('#passage').addEventListener('dblclick', e => { if (S.mode === 'read' && !e.target.closest('.chip')) { window.getSelection().removeAllRanges(); startEdit(); } });

document.addEventListener('keydown', e => {
  if ($('#ask-dialog').open) return;      // a question is waiting for its answer (Esc puts it away)
  const inField = e.target.closest('input, textarea, [contenteditable="true"], dialog');
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); if (S.mode === 'edit') finishEdit(true); else if (S.mode === 'source') applySource(); else save(); return; }
  if (e.key === 'Escape' && S.mode === 'edit') { finishEdit(false); return; }
  if (e.key === 'Escape' && S.mode === 'source') { endEdit(); return; }
  if (e.key === 'Escape' && S.mode === 'align') { if (AL?.mark) alMark(); else endAligner(); return; }
  if (e.key === 'Escape' && S.mode === 'read' && isMulti() && !inField) { openPassage(S.current); return; }
  if (S.mode === 'edit' && e.key === 'Enter') { e.preventDefault(); if (e.ctrlKey || e.metaKey) finishEdit(true); return; }
  if (inField) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? doRedo() : doUndo(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); doRedo(); return; }
  if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); go(1); return; }
  if (e.altKey && e.key === 'ArrowUp') { e.preventDefault(); go(-1); return; }
  if (e.key === 'e' && !e.ctrlKey && !e.altKey) { e.preventDefault(); startEdit(); return; }
  if (e.key === 'a' && !e.ctrlKey && !e.altKey) { e.preventDefault(); startAligner(); return; }
  if (e.key === 'n' && !e.ctrlKey && !e.altKey) { e.preventDefault(); openNoteDialog({point: teiPointFromSelection()}); return; }
  if (e.key === 'l' && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); lookUpSelection(); return; }
  if (e.key === 't' && !e.ctrlKey && !e.altKey && !e.metaKey && !$('#btn-trans').hidden) { e.preventDefault(); toggleTranslation(); return; }
  if (e.key === 'd' && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); toggleScript(); }
});
window.addEventListener('beforeunload', e => { if (S.log.length || (S.mode === 'align' && AL?.hist.length)) { e.preventDefault(); e.returnValue = ''; } });

load().catch(e => {
  console.error(e);
  $('#status').textContent = 'Could not load';
  $('#passage').replaceChildren(h('p', {class: 'error'}, e.message));
});

// expose for testing in the browser console
window.__editor = {S, save, setImageFloating, get viewer() { return viewer; }, buildRaw, keepRecovery, computeDirty, showSeveral, openPassage, showApparatus, toggleScript, get AL() { return AL; },
  get SP() { return SP; }, setSplitOffset};

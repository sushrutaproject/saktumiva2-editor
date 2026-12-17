// What every part of the editing screen shares: its state, small helpers, requests to the local server,
// and the small dialogs. This module imports nothing from the other parts of the screen.
import { TEI_NS } from './teiutil.mjs';
import { $, h } from './common.mjs';
export { $, h };

export const teiEls = (root, name) => [...root.getElementsByTagNameNS(TEI_NS, name)];
export const nfc = s => s.normalize('NFC');
export const store = {
  get: k => { try { return localStorage.getItem('sktedit:' + k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem('sktedit:' + k, v); } catch { /* ignore */ } }
};
let toastTimer;
export const toast = (msg, bad = false, ms = 3500) => {
  const t = $('#toast'); t.textContent = msg; t.className = bad ? 'bad' : ''; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, ms);
};

// ---------------------------------------------------------------- state: one object, shared by every module
export const S = {
  cfg: null, editionFile: null, raw: '', mtime: null, gitOn: false,
  gitProblem: null,      // why git refused the last commit (null: the last save is in git)
  origDoc: null, doc: null, span: null, byId: new Map(), origById: new Map(), blocks: [], chapter: new Map(),
  witnesses: [], badFiles: [], collator: null, settingsSource: '',
  current: null, mode: 'read',
  selection: [], anchor: null, several: false,   // several passages shown at once (selection.length > 1)
  undo: [], redo: [], log: [],
  results: new Map(),    // passage id -> {hash, res}
  alignFile: new Map(), forceFresh: new Set(), inflight: new Map(), pendingAlign: new Set(),
  appRanges: [],         // for current passage: [{app, range(TEI)}]
  t2h: new Map(), h2t: new Map(),
  noteTypes: new Set(), keysOk: true
};

// ---------------------------------------------------------------- requests to the local server
// Every request names the section this window is editing, so that a window left open after
// switching to another section (in another window) cannot write into the wrong files.
export const apiFetch = (url, opts = {}) => fetch(url, {...opts,
  headers: {...(opts.headers || {}), 'X-Saktumiva-Folder': encodeURIComponent(S.folder || '')}}).then(r => {
  if (r.status === 409 && r.headers.get('Content-Type')?.startsWith('application/json')) r.clone().json().then(j => {
    if (j.stale) { toast(j.errors[0], true, 15000); $('#status').textContent = 'Switched elsewhere — reload'; }
  }).catch(() => {});
  return r;
});
export const fetchText = async path => {
  const r = await apiFetch('/project/' + path.split('/').map(encodeURIComponent).join('/'), {cache: 'no-store'});
  if (!r.ok) throw new Error(`could not read ${path} (${r.status})`);
  return r.text();
};
export const postJSON = (url, body) => apiFetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(r => r.json());

// ---------------------------------------------------------------- small dialogs, downloads
// A question with named buttons. `buttons`: [[answer, label, primary?], …]. Resolves to the answer,
// or to null when the question is put away with Esc (nothing is decided then).
export function ask(title, body, buttons) {
  return new Promise(resolve => {
    const dlg = $('#ask-dialog');
    $('#ask-body').replaceChildren(h('h3', {}, title), ...body.map(b => typeof b === 'string' ? h('p', {}, b) : b));
    $('#ask-buttons').replaceChildren(h('span', {class: 'spacer'}), ...buttons.map(([answer, label, primary]) =>
      h('button', {type: 'button', class: primary ? 'primary' : null, 'data-answer': answer, onclick: () => { dlg.close(); resolve(answer); }}, label)));
    dlg.oncancel = () => resolve(null);
    dlg.showModal();
  });
}
export function showInfo(title, ...content) {
  $('#info-body').replaceChildren(h('h3', {}, title), ...content);
  $('#info-dialog').showModal();
}
export const download = (name, text, type = 'text/plain') => {
  const a = h('a', {href: URL.createObjectURL(new Blob([text], {type: `${type};charset=utf-8`})), download: name});
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};

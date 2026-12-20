// The Settings dialog (files, collation settings, tags to ignore) and History.
import { $, S, apiFetch, h, showInfo, store } from './core.mjs';
import { renameWorkingFile } from './main.mjs';
import { conflictMessages, filterCatalogue, settingsToConfig } from './collate.mjs';
import saktumivaIgnoreTags from './saktumiva/lib/tagfilters.mjs';
import { TEI_NS } from './teiutil.mjs';

// ---------------------------------------------------------------- settings
const GROUP_LABEL = {general: 'General', sanskrit: 'Sanskrit', pali: 'Pali', tamil: 'Tamil', sinhalese: 'Sinhalese'};
const DIST = {ngrams: 'n-grams', ncd: 'compression distance (NCD)'};
const TOK = {grapheme: 'Eḻuttu (without conjuncts)', aksara: 'Akṣara (conjuncts and vowels together)', character: 'Consonants and vowels separate', whitespace: 'Whitespace-delimited (words)'};
function filesTable() {
  const rows = [
    ['Section folder', S.section],
    ['Edition (saved to)', S.renameTo ? h('span', {}, S.editionFile + ' ',
      h('button', {type: 'button', id: 'btn-rename-working', onclick: () => { $('#info-dialog').close(); renameWorkingFile(true); }}, `Rename to ${S.renameTo}…`)) : S.editionFile],
    ['Witnesses', S.witnesses.map(w => `${w.siglum}: ${w.file}`).join('\n')],
    ['Not loaded', S.badFiles.length ? S.badFiles.map(b => `${b.file}: ${b.error}`).join('\n') : 'none'],
    ['Existing problems in the edition', S.baseProblems.size ? [...S.baseProblems].join('\n') : 'none found'],
    ['Collation settings from', S.settingsSource],
    ['Alignment files', S.cfg.writeAlignments === false ? 'not written' : `written to ${S.cfg.alignmentsDir || 'alignments'}/ for passages you change`],
    ['Publish writes', S.publishTo + ' (set "publishTo" in editor.config.json to change)'],
    ['Versioning', S.gitOn ? 'every save is a git commit' : 'folder is not a git repository: saves are not versioned']
  ];
  return h('table', {}, ...rows.map(([k, v]) => h('tr', {}, h('th', {}, k), h('td', {style: 'white-space:pre-wrap'}, v || ''))));
}
// elements occurring inside <text> in the edition and witnesses: name -> {n, files}
let tagStatsCache = null;
const STRUCTURAL = new Set(['text', 'body', 'front', 'back', 'group', 'div', 'p', 'lg', 'l', 'ab', 'app', 'lem', 'rdg', 'rdgGrp']);
function tagStats() {
  if (tagStatsCache) return tagStatsCache;
  const m = new Map();
  const add = (doc, label) => {
    for (const t of doc.getElementsByTagNameNS(TEI_NS, 'text'))
      for (const el of t.getElementsByTagNameNS('*', '*')) {
        if (STRUCTURAL.has(el.localName)) continue;
        const e = m.get(el.localName) || {n: 0, files: new Set()};
        e.n++; e.files.add(label); m.set(el.localName, e);
      }
  };
  add(S.origDoc, 'edition');
  for (const w of S.witnesses) add(w.doc, w.siglum);
  return (tagStatsCache = m);
}
function tagChecklist(ignored) {
  const stats = tagStats(), on = new Set(ignored);
  const names = [...saktumivaIgnoreTags, ...[...stats.keys()].filter(t => !saktumivaIgnoreTags.includes(t)).sort((a, b) => stats.get(b).n - stats.get(a).n)];
  return h('div', {class: 'cols tags'}, ...names.map(t => {
    const st = stats.get(t);
    return h('label', {class: 'chk', title: st ? 'in: ' + [...st.files].join(', ') : 'not found in your files'},
      h('input', {type: 'checkbox', 'data-tag': t, checked: on.has(t)}), ' ', h('code', {}, `<${t}>`), ' ',
      h('span', {class: 'muted'}, st ? `${st.n}×` : '—'), saktumivaIgnoreTags.includes(t) ? h('span', {class: 'muted'}, ' · Saktumiva default') : '');
  }));
}
function openSettings() {
  tagStatsCache = null;
  const C = S.collator, st = C.settings, ap = S.cfg.apparatus || {};
  const on = new Set(C.selectedIndices);   // what is ticked, also where one normalization overrides another
  const box = (attrs, label, title) => h('label', {class: 'chk', title}, h('input', {type: 'checkbox', ...attrs}), ' ', label);
  // normalizations, grouped as in Saktumiva
  const groups = {};
  for (const f of filterCatalogue) (groups[f.group] ??= []).push(f);
  const filterSet = (g, open) => h('details', {open: open || groups[g].some(f => on.has(f.i)) || null},
    h('summary', {}, GROUP_LABEL[g] || g, ' ', h('span', {class: 'muted'}, `(${groups[g].filter(f => on.has(f.i)).length} of ${groups[g].length} on)`)),
    h('div', {class: 'cols'}, ...groups[g].map(f => box({'data-filter': f.i, checked: on.has(f.i)}, f.name))));
  // witnesses' script notes
  const witRows = S.witnesses.map(w => {
    const rules = C.witRules.get(w.file) || [];
    return h('tr', {}, h('th', {}, w.siglum), h('td', {}, rules.length ? h('div', {}, ...rules.map(r => h('div', {}, h('code', {}, r.id), ' → ',
      r.label ? r.label : h('span', {class: 'error'}, 'not understood (see Help below)')))) : h('span', {class: 'muted'}, 'none')));
  });
  const num = (id, v, step = 'any') => h('input', {type: 'number', id, value: v, step, class: 'num'});
  const body = h('div', {id: 'settings-form', onkeydown: e => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') e.preventDefault(); }},
    h('h3', {}, 'Settings'),
    h('h4', {}, 'Variants to leave out of the apparatus'),
    h('p', {class: 'muted'}, 'Readings that differ from the text only in these ways are not given as variants; Saktumiva keeps them as “minor” readings under the lemma. Turning one on takes effect at once. Turning one off that was used for an existing alignment means that passage is collated again.'),
    ...Object.keys(groups).sort((a, b) => (a === 'general' ? -1 : b === 'general' ? 1 : a === 'sanskrit' ? -1 : b === 'sanskrit' ? 1 : 0)).map(g => filterSet(g, g === 'sanskrit')),
    h('div', {id: 'set-filter-conflicts', class: 'warning', hidden: true}),
    h('label', {}, 'Letters treated as the same in all witnesses',
      h('input', {id: 'set-same', value: ap.sameLetters || '', placeholder: 'e.g.  ś=s, ṇ=n'})),
    h('h4', {}, 'Witnesses’ own script notes'),
    box({id: 'set-script', checked: ap.scriptNotes !== false}, 'Obey the <scriptNote>s in each witness’s <scriptDesc>', 'Only for that witness: e.g. script-ba-va makes b and v the same in that manuscript'),
    h('table', {class: 'small'}, ...witRows),
    h('h4', {}, 'Apparatus'),
    box({id: 'set-normlem', checked: ap.normlem ?? true}, 'Use normalized readings (needed for the normalizations above)'),
    box({id: 'set-merge', checked: ap.mergerdgs ?? true}, 'Merge groups (one entry per word group, as in the alignment)'),
    h('label', {class: 'chk'}, h('input', {type: 'checkbox', id: 'set-maxom', checked: ap.maxomlength > 0}), ' Separate note for omissions over ',
      h('input', {type: 'number', id: 'set-maxomlen', value: ap.maxomlength > 0 ? ap.maxomlength : 20, min: 1, class: 'num'}), ' characters'),
    box({id: 'set-minor', checked: ap.showMinor !== false}, 'Show minor readings in the editor’s apparatus panel (display only)'),
    h('details', {}, h('summary', {}, h('b', {}, 'Alignment'), ' ', h('span', {class: 'muted'}, '(changing these means every passage is collated again, unless you corrected its alignment by hand)')),
      h('label', {}, 'Tokenization', h('select', {id: 'set-tok'}, ...Object.entries(TOK).map(([k, v]) => h('option', {value: k, selected: st.tokenization === k}, v)))),
      h('div', {class: 'row'},
        h('label', {}, 'Match', num('set-match', st.scoring.match)), h('label', {}, 'Mismatch', num('set-mismatch', st.scoring.mismatch)),
        h('label', {}, 'Gap opening', num('set-gapo', st.scoring.gap_open)), h('label', {}, 'Gap extension', num('set-gape', st.scoring.gap_extend))),
      h('div', {class: 'row'},
        h('label', {}, 'Realign depth', num('set-depth', st.scoring.realigndepth, 1)),
        h('label', {}, 'Distance function', h('select', {id: 'set-dist'}, ...Object.entries(DIST).map(([k, v]) => h('option', {value: k, selected: st.scoring.distancefunc === k}, v))))),
      box({id: 'set-rec', checked: st.scoring.recursive}, 'Recursive scoring (score the consonants and vowels within each unit)')),
    h('h4', {}, 'XML elements'),
    h('p', {class: 'muted'}, 'A ticked element is left out of the collation together with everything inside it (as Saktumiva’s “Ignore <…>” options). Saktumiva’s defaults come first, then the other elements found inside <text> in your files, with how often they occur. Changing this means passages are collated again.'),
    tagChecklist(C.ignore),
    h('label', {}, 'Other elements to ignore', h('input', {id: 'set-tags-other', placeholder: 'element names, separated by commas',
      value: C.ignore.filter(t => !tagStats().has(t) && !saktumivaIgnoreTags.includes(t)).join(', ')})),
    h('details', {}, h('summary', {class: 'muted'}, 'What Saktumiva always does with XML'),
      h('ul', {class: 'muted'},
        h('li', {}, '<add> and <del>: the witness is collated twice, ante correctionem (without <add>) and post correctionem (without <del>), e.g. Hac and Hpc.'),
        h('li', {}, '<app> with <rdg wit="…">: each reading counts as the text of the witness(es) named.'),
        h('li', {}, '<gap>: replaced by a placeholder (one per unit of @quantity), except reason="ellipsis".'),
        h('li', {}, '<lb break="no">, <pb break="no">: the word continues across the break.'),
        h('li', {}, 'Comments are ignored; other markup (<unclear>, <sic>, <g> …) keeps its text in the collation unless ticked above.'))),
    h('details', {}, h('summary', {}, h('b', {}, 'Files')), filesTable(), h('p', {class: 'muted'}, 'These come from editor.config.json in the section folder.')),
    h('details', {}, h('summary', {}, h('b', {}, 'Help: script notes')),
      h('p', {}, 'A note whose xml:id has the form ', h('code', {}, 'script-X-Y'), ' (e.g. script-ba-va, script-śa-sa, script-na-ṇa) makes X and Y the same letter for that witness. ',
        h('code', {}, 'svarna-nasals'), ' (or savarna-nasals) treats anusvāra and the nasal of the same class, and final m and ṃ, as the same.'),
      h('p', {}, 'For any other note, add a rule to editor.config.json, e.g. ', h('code', {}, '"scriptNoteRules": {"script-ya-ja": "y=j", "my-note": ""}'), ' (an empty rule ignores the note).')),
    h('p', {id: 'set-error', class: 'error', hidden: true}),
    h('div', {class: 'dialog-buttons'}, h('span', {class: 'spacer'}),
      h('button', {type: 'button', onclick: () => $('#info-dialog').close()}, 'Cancel'),
      h('button', {type: 'button', class: 'primary', onclick: applySettings}, 'Apply')));
  // normalizations that cannot both apply (e.g. "remove avagrahas" and "avagrahas to short a"): say which one wins
  const showConflicts = () => {
    const msgs = conflictMessages([...body.querySelectorAll('[data-filter]')].filter(b => b.checked).map(b => Number(b.dataset.filter)));
    const box = body.querySelector('#set-filter-conflicts');
    box.replaceChildren(...msgs.map(m => h('p', {}, '⚠ ' + m)));
    box.hidden = !msgs.length;
  };
  body.addEventListener('change', e => { if (e.target.matches?.('[data-filter]')) showConflicts(); });
  showConflicts();
  $('#info-body').replaceChildren(body);
  $('#info-dialog').classList.add('wide');
  $('#info-dialog').querySelector('.dialog-buttons.outer').hidden = true;
  $('#info-dialog').showModal();
}
async function applySettings() {
  const v = id => $('#' + id);
  const err = msg => { const e = v('set-error'); e.textContent = msg; e.hidden = false; };
  if (S.log.length) return err('Please save (or undo) your changes first: applying settings reloads the editor.');
  if (S.mode !== 'read') return err('Please finish the current editing first.');
  const filters = [...document.querySelectorAll('#settings-form [data-filter]')].filter(b => b.checked)
    .map(b => filterCatalogue[Number(b.dataset.filter)].name);
  const st = S.collator.settings;
  const n = id => { const x = parseFloat(v(id).value); return isNaN(x) ? null : x; };
  const scoring = {match: n('set-match'), mismatch: n('set-mismatch'), gap_open: n('set-gapo'), gap_extend: n('set-gape'),
    realigndepth: n('set-depth'), recursive: v('set-rec').checked, distancefunc: v('set-dist').value};
  if (Object.values(scoring).some(x => x === null)) return err('Please give a number in each scoring field.');
  const collation = settingsToConfig({...st, tokenization: v('set-tok').value, scoring: {...st.scoring, ...scoring}, filternames: filters,
    tagfilters: [...new Set([...[...document.querySelectorAll('#settings-form [data-tag]')].filter(b => b.checked).map(b => b.dataset.tag),
      ...v('set-tags-other').value.split(/[\s,]+/).filter(Boolean)])]});
  const apparatus = {...(S.cfg.apparatus || {}), normlem: v('set-normlem').checked, mergerdgs: v('set-merge').checked,
    maxomlength: v('set-maxom').checked ? Math.max(1, parseInt(v('set-maxomlen').value) || 20) : null,
    scriptNotes: v('set-script').checked, sameLetters: v('set-same').value.trim(), showMinor: v('set-minor').checked};
  const r = await (await apiFetch('/api/config', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({collation, apparatus})})).json().catch(e => ({ok: false, errors: [e.message]}));
  if (!r.ok) return err('Not saved: ' + (r.errors || []).join(' '));
  store.set(S.editionFile + ':current', S.current);
  location.reload();
}
$('#btn-info').addEventListener('click', openSettings);
$('#info-dialog').addEventListener('close', () => { $('#info-dialog').classList.remove('wide'); $('#info-dialog').querySelector('.dialog-buttons.outer').hidden = false; });
$('#btn-history').addEventListener('click', async () => {
  const r = await (await apiFetch('/api/history', {cache: 'no-store'})).json();
  showInfo(`Saved versions of ${S.editionFile}`, r.commits.length
    ? h('table', {}, ...r.commits.map(([hsh, d, m]) => h('tr', {}, h('td', {}, h('code', {}, hsh)), h('td', {}, d), h('td', {}, m))))
    : h('p', {}, S.gitOn ? 'No commits yet.' : 'This folder is not a git repository.'),
    h('p', {class: 'muted'}, 'To go back to a version, use git (e.g. git checkout <id> -- <file>) or ask Claude.'));
});

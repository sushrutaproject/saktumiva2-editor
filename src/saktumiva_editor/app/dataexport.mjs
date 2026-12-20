// The Stemma drawing and the Data export menu: NEXUS for SplitsTree, and the PDF of a chapter.
import { $, S, apiFetch, download, h, teiEls, toast } from './core.mjs';
import { selectionLabel } from './multi.mjs';
import { buildNexus } from './nexus.mjs';
import { chapterTitle, chapterXML, inlineApparatus } from './pdfexport.mjs';
import { layoutTree, renderSVG, sigla as stemmaSigla } from './stemma.mjs';
import { xmlid } from './teiutil.mjs';
import { alignFileText, getResult, isMulti, savePrefs } from './main.mjs';

// ---------------------------------------------------------------- stemma (teiHeader > xenoData > stemma[format=nexml])
// What a siglum stands for: the section's witnesses, the edition itself, and the <listWit> of the edition's header.
function siglumNames() {
  const m = new Map(S.witnesses.map(w => [w.siglum, w.title]));
  if (S.edSiglum && !m.has(S.edSiglum)) m.set(S.edSiglum, `the edition (${S.editionFile})`);
  for (const wit of teiEls(S.origDoc, 'witness')) {
    const sig = wit.querySelector('abbr[type="siglum"]')?.textContent.trim() || xmlid(wit);
    if (sig && !m.has(sig)) m.set(sig, wit.textContent.replace(/\s+/g, ' ').trim());
  }
  return m;
}
const stemmaOpts = () => ({proportional: S.prefs?.stemma?.proportional ?? true, lines: S.prefs?.stemma?.lines || 'straight'});
let stemmaSVG = null;
function drawStemma() {
  const all = S.stemmata.stemmata, sel = $('#stemma-which');
  const st = all.find(x => x.key === sel.value) || all[0];
  const fig = $('#stemma-figure'), notes = [];
  const lengthsBox = $('#stemma-lengths');
  stemmaSVG = null;
  $('#btn-stemma-svg').disabled = true;
  $('#stemma-asfile-box').hidden = true;
  lengthsBox.disabled = false;
  if (S.stemmata.commented) notes.push(`${S.stemmata.commented === 1 ? 'A <stemma>' : S.stemmata.commented + ' <stemma> elements'} in the teiHeader ${S.stemmata.commented === 1 ? 'is' : 'are'} inside a comment (<!-- … -->) and so not read. Remove the comment marks around it to show it here.`);
  if (!st) {
    fig.replaceChildren(h('p', {}, 'The edition’s teiHeader has no stemma that can be read.'));
  } else if (st.error) {
    fig.replaceChildren(h('p', {class: 'error'}, `${st.title}: ${st.error}.`));
  } else {
    const t = st.tree, o = stemmaOpts();
    const asFile = $('#stemma-asfile').checked;
    if (t.leafRoot) {
      $('#stemma-asfile-box').hidden = false;
      if (!asFile) notes.push(`In the file the tree is rooted at ${t.root.label}, which has a single branch (SplitsTree roots its trees at the first witness); it is drawn here as a leaf. Tick “Root as in the file” to draw it as the root.`);
    }
    const root = t.leafRoot && !asFile ? t.leafRoot : t.root;
    lengthsBox.disabled = t.lengths === 'none';
    const lay = layoutTree(root, {proportional: o.proportional && t.lengths !== 'none'});
    if (t.lengths === 'none') notes.push('The tree has no branch lengths: one step per generation.');
    else if (lay.proportional) notes.push('The vertical distance shows the length of each branch (scale at the left). Point at a branch for its length.');
    if (t.lengths === 'some') notes.push('Some branches have no length; they are drawn with length 0.');
    if (t.negative) notes.push(`${t.negative} branch${t.negative > 1 ? 'es have' : ' has'} a negative length, drawn as 0.`);
    const names = siglumNames();
    const describe = sig => names.get(sig) || '';
    const inTree = stemmaSigla(root);
    // labelled inner nodes (α, β … : lost exemplars of a stemma codicum) are not witnesses
    const leafSigla = [];
    (function go(n) { if (!n.children.length && n.label) leafSigla.push(n.label); n.children.forEach(go); })(root);
    const unknown = leafSigla.filter(x => !names.has(x));
    const missing = S.witnesses.map(w => w.siglum).filter(x => !inTree.includes(x));
    if (unknown.length) notes.push(`Not a witness of this section: ${unknown.join(', ')}.`);
    if (missing.length) notes.push(`Witnesses of this section not in the stemma: ${missing.join(', ')}.`);
    fig.innerHTML = renderSVG(lay, {lines: o.lines, describe});
    stemmaSVG = {svg: renderSVG(lay, {lines: o.lines, describe, standalone: true}), title: st.title};
    $('#btn-stemma-svg').disabled = false;
  }
  $('#stemma-notes').replaceChildren(...notes.map(n => h('p', {}, n)));
}
function openStemma() {
  const all = S.stemmata.stemmata, sel = $('#stemma-which');
  sel.replaceChildren(...all.map(x => h('option', {value: x.key}, x.title)));
  sel.hidden = all.length < 2;
  // nothing to draw (only a commented-out stemma, or ones that cannot be read): no drawing options
  const drawable = all.some(x => x.tree);
  for (const el of $('#stemma-dialog .stemma-bar').children) if (el !== sel && el.id !== 'stemma-asfile-box') el.hidden = !drawable;
  $('#stemma-title').textContent = all.length > 1 ? `Stemmata (${all.length})`
    : all.length && !/^Stemma \d+$/.test(all[0].title) ? `Stemma: ${all[0].title}` : 'Stemma';   // no name of its own
  const o = stemmaOpts();
  $('#stemma-lengths').checked = o.proportional;
  $('#stemma-lines').value = o.lines;
  drawStemma();
  $('#stemma-dialog').showModal();
}
const setStemmaOpt = changes => { savePrefs({stemma: {...stemmaOpts(), ...changes}}); drawStemma(); };
$('#btn-stemma').addEventListener('click', openStemma);
$('#btn-stemma-close').addEventListener('click', () => $('#stemma-dialog').close());
$('#stemma-which').addEventListener('change', () => { $('#stemma-asfile').checked = false; drawStemma(); });
$('#stemma-lengths').addEventListener('change', e => setStemmaOpt({proportional: e.target.checked}));
$('#stemma-lines').addEventListener('change', e => setStemmaOpt({lines: e.target.value}));
$('#stemma-asfile').addEventListener('change', drawStemma);
$('#btn-stemma-svg').addEventListener('click', () => {
  if (!stemmaSVG) return;
  const name = `${S.editionFile.replace(/\.[^.]+$/, '')}_${stemmaSVG.title.replace(/[^\p{L}\p{N}]+/gu, '-')}.svg`;
  const a = h('a', {href: URL.createObjectURL(new Blob([stemmaSVG.svg], {type: 'image/svg+xml'})), download: name});
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

// ---------------------------------------------------------------- data export: NEXUS for SplitsTree
// The alignments of the passages (collating those not yet collated, as Publish does) -> one character matrix.
const nexusOpts = () => ({normalize: true, mergeGroups: true, gapsSignificant: false, ...(S.prefs?.nexus || {})});
let nexusRun = null;
function openNexus() {
  const o = nexusOpts();
  $('#nexus-normalize').checked = o.normalize;
  $('#nexus-merge').checked = o.mergeGroups;
  $('#nexus-gaps').checked = o.gapsSignificant;
  $(`#nexus-dialog input[name="nexus-corr"][value="${o.corrections === 'pc' ? 'pc' : 'ac'}"]`).checked = true;
  $('#nexus-all-label').textContent = `All ${S.blocks.length} passages of ${S.editionFile}`;
  $('#nexus-current-label').textContent = isMulti() ? `The ${S.selection.length} passages shown (${selectionLabel(S.selection, S.blocks)})` : `This passage only (${S.current})`;
  $('#nexus-files-label').textContent = `The saved alignment files (${S.cfg.alignmentsDir || 'alignments'}/) as they are`;
  // the witnesses, and the edition itself (off: it is the editor's reconstruction, not a witness)
  const wits = [...S.witnesses.map(w => [w.siglum, w.title, true]), [S.edSiglum, `the edition (${S.editionFile})`, false]];
  $('#nexus-wits').replaceChildren(...wits.map(([sig, title, on]) =>
    h('label', {class: 'chk', title}, h('input', {type: 'checkbox', value: sig, ...(on ? {checked: ''} : {})}), ' ', sig)));
  $('#nexus-progress').hidden = true;
  $('#nexus-status').textContent = '';
  $('#nexus-form').inert = false;
  $('#btn-nexus-go').disabled = false;
  $('#nexus-dialog').showModal();
}
async function runNexus() {
  const taxa = [...$('#nexus-wits').querySelectorAll('input:checked')].map(i => i.value);
  if (taxa.length < 2) { $('#nexus-status').textContent = 'Choose at least two witnesses.'; return; }
  const opts = {normalize: $('#nexus-normalize').checked, mergeGroups: $('#nexus-merge').checked, gapsSignificant: $('#nexus-gaps').checked,
                corrections: $('#nexus-dialog input[name="nexus-corr"]:checked').value};
  savePrefs({nexus: opts});
  const all = $('#nexus-dialog input[name="nexus-scope"]:checked').value === 'all';
  const ids = all ? S.blocks : isMulti() ? [...S.selection] : [S.current];
  const part = all ? '' : ids.length > 1 ? `${ids[0]}-${ids[ids.length - 1]}` : ids[0];
  const asSaved = $('#nexus-dialog input[name="nexus-source"]:checked').value === 'files';
  const run = nexusRun = {cancel: false};
  $('#nexus-form').inert = true;
  $('#btn-nexus-go').disabled = true;
  const bar = $('#nexus-progress'), status = $('#nexus-status');
  bar.hidden = false; bar.value = 0;
  const passages = [], none = [];
  const t0 = performance.now();
  for (const [k, id] of ids.entries()) {
    if (run.cancel) return;
    const left = k ? Math.round((performance.now() - t0) / k * (ids.length - k) / 60000) : 0;
    status.textContent = `${id} — ${k + 1} of ${ids.length}${left > 0 ? ` (about ${left} min left)` : ''}`;
    bar.value = k / ids.length;
    if (asSaved) {
      const x = S.cfg.alignmentsDir ? await alignFileText(id) : null;
      if (x) passages.push({id, xml: x}); else none.push([id, 'no alignment file']);
      continue;
    }
    let res = null;
    try { res = await getResult(id, {priority: 'high'}); } catch (e) { none.push([id, e.message]); continue; }
    if (!res || res.none || !res.alignXML) { none.push([id, res?.reason || 'no alignment']); continue; }
    passages.push({id, xml: res.alignXML});
  }
  if (run.cancel) return;
  bar.value = 1;
  const how = [opts.normalize ? 'normalized spellings' : 'spellings as written', opts.mergeGroups ? 'one character per word group' : 'one character per aligned cell',
    opts.gapsSignificant ? 'gaps significant' : 'gaps not significant', opts.corrections === 'pc' ? 'post correctionem' : 'ante correctionem',
    asSaved ? 'saved alignment files' : 'alignments up to date with the texts'];
  const r = buildNexus(passages, taxa, {...opts, title: `${S.editionFile}${all ? '' : ', ' + (ids.length > 1 ? ids.join(' ') : part)}: ${taxa.join(', ')}; ${how.join(', ')}. Saktumiva editor ${S.version || ''}`.trim()});
  none.push(...r.skipped);
  const base = S.editionFile.replace(/\.[^.]+$/, '');
  if (r.nchar) download(`${base}${all ? '' : '_' + part}.nex`, r.text);
  status.replaceChildren(
    r.nchar ? `Saved ${base}${all ? '' : '_' + part}.nex (in your downloads): ${r.ntax} witnesses, ${r.nchar} characters from ${r.passages} passage${r.passages === 1 ? '' : 's'}.`
            : 'Nothing to export: no passage has an alignment.',
    ...(r.tooMany ? [h('br'), `${r.tooMany} character(s) have more readings than NEXUS symbols (54); the extra readings are written as ?.`] : []),
    ...(none.length ? [h('br'), `Left out (${none.length}): ${none.slice(0, 8).map(([id, why]) => `${id} (${why})`).join('; ')}${none.length > 8 ? ' …' : ''}`] : []));
  $('#btn-nexus-cancel').textContent = 'Close';
  nexusRun = null;
}
$('#btn-export-nexus').addEventListener('click', () => { $('#btn-nexus-cancel').textContent = 'Cancel'; openNexus(); });
$('#btn-nexus-go').addEventListener('click', runNexus);
$('#btn-nexus-cancel').addEventListener('click', () => { if (nexusRun) nexusRun.cancel = true; nexusRun = null; $('#nexus-dialog').close(); });
$('#nexus-dialog').addEventListener('close', () => { if (nexusRun) nexusRun.cancel = true; nexusRun = null; });

// ================================================================ data export: PDF
// The chapter of the open passage, typeset by the server (pdfexport.py) as a critical edition in Devanagari.
let pdfRun = null;
// the chapter's passages: those in the same <div> as the open one
function pdfChapter() {
  const div = S.origById.get(S.current)?.closest('div') || null;
  const ids = S.blocks.filter(id => { const el = S.origById.get(id); return el && (el.closest('div') || null) === div; });
  const stem = ids.length > 1 ? ids.reduce((p, id) => { while (p && !id.startsWith(p)) p = p.slice(0, -1); return p; }).replace(/[^A-Za-z0-9]+$/, '') : '';
  return {div, ids, title: chapterTitle(div), name: stem || S.editionFile.replace(/\.[^.]+$/, '')};
}
function pdfSettings() {
  const saved = S.cfg.pdf || {};
  // without a saved choice: a witness that looks like a printed edition has a layer of its own
  const printed = S.witnesses.filter(w => /vulgate|print|edition|\bed\./i.test(`${w.file} ${w.title}`));
  const separate = saved.separate || printed.map(w => w.siglum);
  const year = printed.length === 1 ? `${printed[0].file} ${printed[0].title}`.match(/\b(1[5-9]|20)\d\d\b/)?.[0] : null;
  return {
    runningHead: saved.runningHead ?? (S.origDoc.querySelector('titleStmt > title')?.textContent.replace(/\s+/g, ' ').trim().split(',')[0] || ''),
    variantsLabel: saved.variantsLabel ?? 'MS variants',
    separate,
    separateLabel: saved.separateLabel ?? (year ? `Variants from the ${year} edition` : 'Variants from the printed edition'),
    font: saved.font || '',   // '': Sanskrit 2003, which comes with the editor
    romanFont: saved.romanFont || '',   // '': TeX Gyre Pagella
    pageNumbers: saved.pageNumbers === 'alternating' ? 'alternating' : '',   // '': running, 1, 2, 3 …
    // the page, in mm, and the font sizes, in pt; '': as in the book (155 × 235 mm, text area 95 × 185 mm)
    ...Object.fromEntries(PDF_PAGE.map(k => [k, saved[k] ?? ''])),
  };
}
const PDF_PAGE = ['paperWidth', 'paperHeight', 'textWidth', 'textHeight', 'textSize', 'notesSize', 'firstPage'];
const PDF_FIELDS = {paperWidth: '#pdf-paper-w', paperHeight: '#pdf-paper-h', textWidth: '#pdf-text-w', textHeight: '#pdf-text-h',
  textSize: '#pdf-text-size', notesSize: '#pdf-notes-size', firstPage: '#pdf-first-page'};
// the paper chosen in the dialog, [width, height] in mm; [] for the book's
function pdfPaper() {
  const v = $('#pdf-paper').value;
  $('#pdf-paper-other').hidden = v !== 'other';
  return v === 'other' ? [$('#pdf-paper-w').value, $('#pdf-paper-h').value].map(Number) : v ? v.split('x').map(Number) : [];
}
// an empty text area keeps the book's proportions: the placeholders show what it will be
function pdfTextArea() {
  const [w, h] = pdfPaper();
  $('#pdf-text-w').placeholder = String(Math.round((w || 155) * 95 / 155 * 10) / 10);
  $('#pdf-text-h').placeholder = String(Math.round((h || 235) * 185 / 235 * 10) / 10);
}
$('#pdf-paper').addEventListener('change', pdfTextArea);
$('#pdf-paper-w').addEventListener('input', pdfTextArea);
$('#pdf-paper-h').addEventListener('input', pdfTextArea);
// Whether XeLaTeX is on this computer ({xelatex, reason} from the server; null where that is not known).
// Without it "Make PDF" is greyed out with "TeX installation required" as its tooltip; the LaTeX
// source can still be saved. Asked when the editor starts and each time the dialog opens.
let tex = null;
const MENU_TITLE = $('#btn-export-pdf').title;
function showTeX(info) {
  tex = info && typeof info.xelatex === 'boolean' ? info : null;
  const none = tex?.xelatex === false, go = $('#btn-pdf-go');
  if (none) go.setAttribute('aria-disabled', 'true'); else go.removeAttribute('aria-disabled');
  go.title = none ? 'TeX installation required' : '';
  $('#pdf-notex').hidden = !none;
  $('#btn-export-pdf').title = none ? 'TeX installation required for the PDF; the LaTeX source can still be saved' : MENU_TITLE;
}
async function checkTeX() {
  try { showTeX(await (await apiFetch('/api/tex', {cache: 'no-store'})).json()); }
  catch { showTeX(null); }     // not known: the server says so when the PDF is asked for
  return tex;
}
function openPdf() {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  if (S.log.length) { toast('Save your changes first; the PDF is made from the saved edition.', true, 6000); return; }
  if (!S.current) return;
  const ch = pdfChapter(), o = pdfSettings();
  $('#pdf-intro').textContent = `${ch.title || 'The text'}: ${ch.ids.length} passage${ch.ids.length === 1 ? '' : 's'}, set as a critical edition with the text in Devanagari, ` +
    `numbered lines, and the apparatus and notes at the foot of the page. Passages whose alignment is missing or out of date are collated first.`;
  $('#pdf-head').value = o.runningHead;
  $('#pdf-variants').value = o.variantsLabel;
  $('#pdf-separate-label').value = o.separateLabel;
  $('#pdf-font').value = [...$('#pdf-font').options].some(op => op.value === o.font) ? o.font : '';
  $('#pdf-roman-font').value = [...$('#pdf-roman-font').options].some(op => op.value === o.romanFont) ? o.romanFont : '';
  for (const k of PDF_PAGE) $(PDF_FIELDS[k]).value = o[k];
  $('#pdf-page-numbers').value = o.pageNumbers;
  const paper = o.paperWidth === '' && o.paperHeight === '' ? '' : `${o.paperWidth || 155}x${o.paperHeight || 235}`;
  $('#pdf-paper').value = [...$('#pdf-paper').options].some(op => op.value === paper) ? paper : 'other';
  pdfTextArea();
  $('#pdf-separate').replaceChildren(...S.witnesses.map(w =>
    h('label', {class: 'chk', title: w.title}, h('input', {type: 'checkbox', value: w.siglum, ...(o.separate.includes(w.siglum) ? {checked: ''} : {})}), ' ', w.siglum)));
  $('#pdf-progress').hidden = true; $('#pdf-status').textContent = '';
  $('#pdf-form').inert = false; $('#btn-pdf-go').disabled = false; $('#btn-pdf-source').disabled = false;
  $('#btn-pdf-cancel').textContent = 'Cancel';
  $('#pdf-dialog').showModal();
  checkTeX();
}
async function runPdf(source) {
  const ch = pdfChapter();
  const pdf = {runningHead: $('#pdf-head').value.trim(), variantsLabel: $('#pdf-variants').value.trim() || 'MS variants',
    separate: [...$('#pdf-separate').querySelectorAll('input:checked')].map(i => i.value), separateLabel: $('#pdf-separate-label').value.trim(),
    font: $('#pdf-font').value, romanFont: $('#pdf-roman-font').value,
    pageNumbers: $('#pdf-page-numbers').value};
  const paper = $('#pdf-paper').value;
  if (paper !== 'other') [$('#pdf-paper-w').value, $('#pdf-paper-h').value] = paper ? paper.split('x') : ['', ''];
  for (const k of PDF_PAGE) { const v = $(PDF_FIELDS[k]).value.trim(); pdf[k] = v === '' ? '' : Number(v); }
  const bad = Object.values(PDF_FIELDS).map(s => $(s)).find(i => !i.checkValidity());
  if (bad) { $('#pdf-status').textContent = `${bad.getAttribute('aria-label')}: ${bad.validationMessage}`; bad.focus(); return; }
  const changed = JSON.stringify(pdf) !== JSON.stringify(pdfSettings());
  const run = pdfRun = {cancel: false};
  $('#pdf-form').inert = true; $('#btn-pdf-go').disabled = true; $('#btn-pdf-source').disabled = true;
  const bar = $('#pdf-progress'), status = $('#pdf-status');
  bar.hidden = false; bar.value = 0;
  const done = (...content) => { status.replaceChildren(...content); $('#btn-pdf-cancel').textContent = 'Close'; $('#pdf-form').inert = false;
    $('#btn-pdf-go').disabled = false; $('#btn-pdf-source').disabled = false; pdfRun = null; };
  // the choices are kept with the section's settings
  if (changed) {
    const r = await (await apiFetch('/api/config', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({pdf})})).json().catch(() => ({}));
    if (r.ok) S.cfg.pdf = pdf;
  }
  const doc = S.origDoc.cloneNode(true);
  for (const so of [...teiEls(doc, 'standOff')].filter(s => s.getAttribute('type') === 'apparatus')) so.remove();
  const none = [];
  const t0 = performance.now();
  for (const [k, id] of ch.ids.entries()) {
    if (run.cancel) return;
    const left = k ? Math.round((performance.now() - t0) / k * (ch.ids.length - k) / 60000) : 0;
    status.textContent = `${id} — ${k + 1} of ${ch.ids.length}${left > 0 ? ` (about ${left} min left)` : ''}`;
    bar.value = k / ch.ids.length * 0.9;
    let res = null;
    try { res = await getResult(id, {priority: 'high'}); } catch (e) { none.push([id, e.message]); continue; }
    if (!res || res.none || !res.alignXML) { if (res && !res.none) none.push([id, res.reason || 'no alignment']); continue; }
    try { S.collator.publishInto(doc, id, res.alignXML, `${S.cfg.alignmentsDir || 'alignments'}/${id}.xml`); } catch (e) { none.push([id, e.message]); }
  }
  if (run.cancel) return;
  bar.value = 0.9;
  status.textContent = source ? 'Writing the LaTeX file…' : 'Typesetting (this takes a little while)…';
  let resp;
  try {
    inlineApparatus(doc, new Set(S.collator.ignore));
    const first = [...teiEls(doc, '*')].find(e => xmlid(e) === ch.ids[0]);
    const xml = chapterXML(doc, first?.closest('div') || null, ch.ids);
    resp = await (await apiFetch('/api/export-pdf', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({xml, name: ch.name, source, options: {...pdf, title: 'Critical edition' + (ch.title ? ' of\n' + ch.title : '')}})})).json();
  } catch (e) { resp = {ok: false, errors: [e.message]}; }
  if (run.cancel) return;
  bar.value = 1;
  if (!resp.ok) return done('Not made: ' + (resp.errors || []).join(' '));
  const url = '/api/export-file?name=' + encodeURIComponent(resp.file);
  const left = none.length ? [h('br'), `Without apparatus (${none.length}): ${none.slice(0, 8).map(([id, why]) => `${id} (${why})`).join('; ')}${none.length > 8 ? ' …' : ''}`] : [];
  const loose = resp.loose ? [h('br'), `${resp.loose} apparatus entr${resp.loose === 1 ? 'y begins or ends' : 'ies begin or end'} inside other markup: ${resp.loose === 1 ? 'it is' : 'they are'} in the apparatus, but not tied to ${resp.loose === 1 ? 'its' : 'their'} words.`] : [];
  if (resp.noTeX) showTeX({xelatex: false});         // TeX was there when the dialog opened, and is not now
  if (resp.kind === 'pdf') {
    window.open(url, '_blank');
    return done('The PDF is ready: ', h('a', {href: url, target: '_blank'}, `open ${resp.file}`), ' · ', h('a', {href: url, download: resp.file}, 'save it'), '.', ...left, ...loose);
  }
  const a = h('a', {href: url, download: resp.file}, resp.file);
  const why = source ? [] : [resp.noTeX
    ? 'TeX installation required: this computer has no XeLaTeX, so the PDF could not be made here. '
    : (resp.fontMissing ? `${resp.reason} Choose another font above, or install that one. ` : `XeLaTeX stopped: ${resp.reason} `), h('br')];
  done(...why, 'The LaTeX source is ready: ', a, '. Typeset it with XeLaTeX, or upload the zip file to Overleaf (New Project → Upload Project; Menu → Compiler → XeLaTeX).', ...left, ...loose);
  if (source) a.click();
}
$('#btn-export-pdf').addEventListener('click', openPdf);
$('#btn-pdf-go').addEventListener('click', () => { if (tex?.xelatex !== false) runPdf(false); });   // greyed out: nothing
$('#btn-pdf-source').addEventListener('click', () => runPdf(true));
$('#btn-pdf-cancel').addEventListener('click', () => { if (pdfRun) pdfRun.cancel = true; pdfRun = null; $('#pdf-dialog').close(); });
$('#pdf-dialog').addEventListener('close', () => { if (pdfRun) pdfRun.cancel = true; pdfRun = null; });
checkTeX();

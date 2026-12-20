// Publish: the edition with Saktumiva's apparatus for every passage, written to a file of its own.
import { $, S, apiFetch, h, teiEls, toast } from './core.mjs';
import { elementSpanAfter, parseXML, patchElement, scanRaw, serializeEl } from './teiutil.mjs';
import { alignFileText, commitNote, getResult, updateStatus } from './main.mjs';

// ================================================================ publishing
// The edition file plus a Saktumiva apparatus (<standOff type="apparatus">) for every passage,
// written to a separate file so that the working file holds only what you wrote.
let pub = null;
// Whether the section's XML files are in a git repository with a GitHub remote ({github, repo, reason} from
// the server; null where that is not known). Publish needs one: the published edition goes on the web from
// GitHub. Without it "Publish" in the dialog is greyed out with "GitHub repository required" as its tooltip,
// and the dialog says why. Asked when the editor starts and each time the dialog opens.
let gh = null;
const MENU_TITLE = $('#btn-publish').title;
function showGitHub(info) {
  gh = info && typeof info.github === 'boolean' ? info : null;
  const none = gh?.github === false, go = $('#btn-pub-start');
  if (none) go.setAttribute('aria-disabled', 'true'); else go.removeAttribute('aria-disabled');
  go.title = none ? 'GitHub repository required' : '';
  $('#pub-nogithub').hidden = !none;
  $('#pub-nogithub-why').textContent = none ? (gh.reason || '') : '';
  $('#btn-publish').title = none ? 'GitHub repository required: the XML files must be in a repository on GitHub to publish' : MENU_TITLE;
}
async function checkGitHub() {
  try { showGitHub(await (await apiFetch('/api/github', {cache: 'no-store'})).json()); }
  catch { showGitHub(null); }     // not known: Publish is left as it is
  return gh;
}
function openPublish() {
  if (S.mode !== 'read') { toast('Finish or cancel the current edit first.', true); return; }
  if (S.log.length) { toast('Save your changes first; publishing uses the saved edition.', true, 6000); return; }
  pub = null;
  $('#pub-intro').textContent = `This writes ${S.publishTo}: your edition (${S.editionFile}) with its notes, followed by Saktumiva's apparatus for each of its ${S.blocks.length} passages. ` +
    `Corrected alignments are used as they are; other passages are collated if needed (the first time this can take a while for long prose passages). ` +
    `Alignment files in ${S.cfg.alignmentsDir || 'alignments'}/ are brought up to date. Your edition file itself is not changed.`;
  $('#pub-fresh').checked = false; $('#pub-fresh').disabled = false;
  $('#pub-progress').value = 0; $('#pub-status').textContent = ''; $('#pub-result').replaceChildren();
  $('#btn-pub-start').hidden = false; $('#btn-pub-close').hidden = true; $('#btn-pub-cancel').hidden = false; $('#btn-pub-cancel').textContent = 'Cancel';
  $('#publish-dialog').showModal();
  checkGitHub();
}

async function runPublish() {
  if (gh?.github === false) return;       // greyed out: nothing
  pub = {cancel: false};
  S.mode = 'publish'; updateStatus();
  $('#btn-pub-start').hidden = true;
  const fresh = $('#pub-fresh').checked; $('#pub-fresh').disabled = true;
  let kept = 0, recollated = 0;
  const only = new URLSearchParams(location.search).get('publishOnly'); // for testing a part
  const ids = S.blocks.filter(id => !only || id.startsWith(only));
  const doc = S.origDoc.cloneNode(true);
  for (const so of [...teiEls(doc, 'standOff')].filter(s => s.getAttribute('type') === 'apparatus')) so.remove();
  const alignments = {}, skipped = [], warned = [];
  const t0 = performance.now();
  let done = 0;
  for (const id of ids) {
    if (pub.cancel) break;
    const left = done ? Math.round((performance.now() - t0) / done * (ids.length - done) / 60000) : null;
    $('#pub-status').textContent = `${id} — ${done + 1} of ${ids.length}${left !== null && left > 0 ? ` (about ${left} min left)` : ''}`;
    $('#pub-progress').value = done / ids.length;
    let res = null;
    try { res = await getResult(id, {priority: 'high', fresh}); } catch (e) { skipped.push([id, e.message]); done++; continue; }
    if (!res || res.none || !res.alignXML) { skipped.push([id, res?.reason || 'no alignment']); done++; continue; }
    if (fresh) { if (res.source === 'collated') recollated++; else if (res.corrected) kept++; }
    try {
      const w = S.collator.publishInto(doc, id, res.alignXML, `${S.cfg.alignmentsDir || 'alignments'}/${id}.xml`);
      if (w.length) warned.push([id, w.join('; ')]);
      if (S.cfg.writeAlignments !== false && !sameAlignment(await alignFileText(id), res.alignXML)) alignments[id] = res.alignXML;
    } catch (e) { skipped.push([id, e.message]); }
    done++;
  }
  if (pub.cancel) { S.mode = 'read'; updateStatus(); $('#publish-dialog').close(); toast('Publishing cancelled; nothing was written.'); return; }
  $('#pub-progress').value = 1;
  $('#pub-status').textContent = 'Writing…';
  let out;
  try { out = splicePublished(doc); } catch (e) { S.mode = 'read'; updateStatus(); $('#pub-status').textContent = 'Not written: ' + e.message; $('#btn-pub-cancel').hidden = true; $('#btn-pub-close').hidden = false; return; }
  const n = ids.length - skipped.length;
  const resp = await (await apiFetch('/api/publish', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({content: out, alignments, message: `Published ${S.publishTo}: apparatus for ${n} passages` + (only ? ` (only ${only}…)` : '') +
      (fresh ? ` (all collated afresh: ${recollated}; ${kept} corrected by hand kept)` : '')})}))
    .json().catch(e => ({ok: false, errors: [e.message]}));
  S.mode = 'read'; updateStatus();
  $('#btn-pub-cancel').hidden = true; $('#btn-pub-close').hidden = false;
  if (!resp.ok) { $('#pub-status').textContent = 'Not written: ' + (resp.errors || []).join(' '); return; }
  for (const [id, xml] of Object.entries(alignments)) S.alignFile.set(id, xml);
  $('#pub-status').textContent = `Written: ${resp.target} with the apparatus of ${n} passages` +
    (fresh ? `; ${recollated} passage${recollated === 1 ? '' : 's'} collated afresh, ${kept} alignment${kept === 1 ? '' : 's'} corrected by hand kept as ${kept === 1 ? 'it is' : 'they are'}` : '') +
    (Object.keys(alignments).length ? `, and ${Object.keys(alignments).length} alignment files brought up to date` : '') +
    commitNote(resp) + '.';
  const parts = [];
  if (skipped.length) parts.push(h('p', {}, `${skipped.length} passage(s) have no apparatus:`), h('ul', {}, ...skipped.map(([id, why]) => h('li', {}, `${id}: ${why}`))));
  if (warned.length) parts.push(h('p', {}, `Saktumiva reported problems in ${warned.length} passage(s) (also recorded as comments in the file):`), h('ul', {}, ...warned.map(([id, w]) => h('li', {}, `${id}: ${w}`))));
  $('#pub-result').replaceChildren(...parts);
}
// Two alignment files are the same alignment if they differ only in the guide tree Saktumiva adds to the
// header (<xenoData><stemma>), whose node ids are new random ones each time: then the file is not rewritten.
const sameAlignment = (a, b) => a === b ||
  (!!a && !!b && a.replace(/<xenoData>[\s\S]*?<\/xenoData>/, '') === b.replace(/<xenoData>[\s\S]*?<\/xenoData>/, ''));

// The published file is the edition file exactly as written, plus: the header lines Saktumiva's
// pages need, any witnesses added to <listWit>, and the apparatus blocks before </TEI>.
function splicePublished(doc) {
  let raw = S.raw;
  if (/<standOff[^>]*type="apparatus"/.test(raw)) throw new Error(`${S.editionFile} already contains apparatus blocks; publishing from it would duplicate them. Publish from the file without apparatus.`);
  const edits = [];
  // witnesses added by Saktumiva to sourceDesc/listWit
  const oldSD = S.origDoc.querySelector('sourceDesc'), newSD = doc.querySelector('sourceDesc');
  if (oldSD && newSD && serializeEl(oldSD) !== serializeEl(newSD)) {
    const at = raw.search(/<sourceDesc\b/);
    const span = at >= 0 ? elementSpanAfter(raw, at, 'sourceDesc') : null;
    if (!span) throw new Error('cannot find <sourceDesc> in the edition file');
    edits.push([span[0], span[1], patchElement(raw.slice(span[0], span[1]), serializeEl(oldSD), serializeEl(newSD))]);
  }
  // Saktumiva's display shows only note blocks of type notes1-notes4: map the edition's note types onto
  // those in the published file (the original type is kept as @subtype). Configurable as "publishNoteTypes".
  const NOTE_SLOTS = S.cfg.publishNoteTypes || {Notes: 'notes1', Note: 'notes1', notes: 'notes1',
    Emendation: 'notes2', Emendations: 'notes2', Testimonia: 'notes3', Parallels: 'notes3', Sources: 'notes3'};
  const slotFor = t => /^notes[1-4]$/.test(t) ? null : (NOTE_SLOTS[t] || 'notes4');
  for (const m of raw.matchAll(/<standOff\b[^>]*>/g)) {
    const tag = m[0], t = tag.match(/\stype="([^"]*)"/)?.[1];
    if (!t || t === 'apparatus' || !slotFor(t)) continue;
    let nt = tag.replace(/\stype="[^"]*"/, ` type="${slotFor(t)}"`);
    if (!/\ssubtype="/.test(nt)) nt = nt.replace(/\s*\/?>$/, e => ` subtype="${t}"` + e.trimStart());
    edits.push([m.index, m.index + tag.length, nt]);
  }
  // apparatus blocks, in the format Saktumiva writes
  const apps = [...teiEls(doc, 'standOff')].filter(so => so.getAttribute('type') === 'apparatus').map(serializeEl).join('');
  const end = scanRaw(raw).teiEnd;
  if (end < 0) throw new Error('cannot find </TEI> in the edition file');
  if (apps) edits.push([end, end, (/\n\s*$/.test(raw.slice(0, end)) ? '' : '\n') + apps]);
  edits.sort((a, b) => b[0] - a[0]);
  for (const [a, b, t] of edits) raw = raw.slice(0, a) + t + raw.slice(b);
  // header: XML declaration, stylesheet and the polyfill Saktumiva's pages use
  raw = raw.replace(/^\uFEFF?\s*<\?xml\s[^?]*\?>\s*/, '').replace(/<\?xml-stylesheet[^>]*\?>\s*/g, '');
  // The script is loaded relative to the edition file; lib/ sits one folder up,
  // as in edition.xsl's <xsl:import href="../lib/…">. A string gives another path.
  const polyfill = typeof S.cfg.publishPolyfill === 'string' ? S.cfg.publishPolyfill : '../lib/js/xslt-polyfill.min.js';
  // It goes in <teiHeader><xenoData>, where TEI allows elements of other
  // namespaces (directly under <TEI> it fails TEI validation); browsers run it there too.
  if (S.cfg.publishPolyfill !== false && !/<xenoData\b[^>]*>\s*<script\b[^>]*xslt-polyfill/.test(raw)) {
    raw = raw.replace(/[ \t]*<script\b[^>]*xslt-polyfill[^>]*?(?:\/>|>\s*<\/script>)[ \t]*\n?/g, '');
    const tag = `<script src="${polyfill}" xmlns="http://www.w3.org/1999/xhtml"></script>`;
    if (/<\/fileDesc>/.test(raw))
      raw = raw.replace(/([ \t]*)<\/fileDesc>/, (m, ind) => `${m}\n${ind}<xenoData>\n${ind}    ${tag}\n${ind}</xenoData>`);
    else raw = raw.replace(/<TEI\b[^>]*>/, m => m + '\n' + tag);
  }
  const sheet = S.cfg.publishStylesheet ?? 'edition.xsl';
  raw = '<?xml version="1.0" encoding="UTF-8"?>\n' + (sheet ? `<?xml-stylesheet type="text/xsl" href="${sheet}"?>\n` : '') + raw;
  parseXML(raw, S.publishTo);   // must be well-formed
  return raw;
}
$('#btn-publish').addEventListener('click', openPublish);
$('#btn-pub-start').addEventListener('click', runPublish);
$('#btn-pub-cancel').addEventListener('click', () => { if (pub && S.mode === 'publish') { pub.cancel = true; $('#btn-pub-cancel').textContent = 'Stopping…'; } else $('#publish-dialog').close(); });
$('#btn-pub-close').addEventListener('click', () => $('#publish-dialog').close());
$('#publish-dialog').addEventListener('cancel', e => { if (S.mode === 'publish') e.preventDefault(); });
checkGitHub();

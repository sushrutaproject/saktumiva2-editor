// A chapter for the PDF export: Saktumiva's apparatus is moved from its <standOff type="apparatus">
// blocks into the text, as Saktumiva's own LaTeX export does (lib/export.mjs), so that the server
// (pdfexport.py) can turn it into reledmac's \edtext. Before each lemma comes an
// <anchor type="lemma" n="X"/>, after it the <app corresp="X">.
import { TEI_NS, xmlid, serializeEl, rangeFromCoords } from './teiutil.mjs';

const kids = (el, name) => [...el.children].filter(c => c.localName === name);
const escAttr = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');

// Moves every apparatus entry of `doc` into the text of its passage. `ignore`: the tags the collation
// leaves out, used where an apparatus block does not name them itself.
export function inlineApparatus(doc, ignore = new Set()) {
  const byId = new Map();
  for (const el of doc.getElementsByTagNameNS(TEI_NS, '*')) { const i = xmlid(el); if (i) byId.set(i, el); }
  for (const so of [...doc.getElementsByTagNameNS(TEI_NS, 'standOff')].filter(s => s.getAttribute('type') === 'apparatus')) {
    const id = (so.getAttribute('corresp') || '').replace(/^#/, '');
    const block = byId.get(id), listApp = kids(so, 'listApp')[0];
    if (block && listApp) {
      const ed = block.querySelector('[type="edition"]') || block;
      const own = [...so.querySelectorAll('[type="tagfilters"] > tag')].map(t => t.textContent);
      const skip = own.length ? new Set(own) : ignore;
      // from the last entry to the first, so that the places of the earlier ones stay as counted
      kids(listApp, 'app').reverse().forEach((app, k) => {
        const n = `${id}-a${k}`;
        const anchor = doc.createElementNS(TEI_NS, 'anchor');
        anchor.setAttribute('type', 'lemma'); anchor.setAttribute('n', n);
        app.setAttribute('corresp', n);
        const loc = (app.getAttribute('loc') || '0,0').split(',').map(Number);
        const r = rangeFromCoords(loc, ed, skip);
        if (!r) { ed.insertBefore(app, ed.firstChild); ed.insertBefore(anchor, app); return; }
        const end = doc.createRange(); end.setStart(r.eNode, r.eOff); end.collapse(true); end.insertNode(app);
        const start = doc.createRange(); start.setStart(r.sNode, r.sOff); start.collapse(true); start.insertNode(anchor);
      });
    }
    so.remove();
  }
}

const headText = div => (div ? kids(div, 'head')[0]?.textContent || '' : '').replace(/[\[\]]/g, '').replace(/\s+/g, ' ').trim();

// "Śārīrasthāna 5" for the fifth chapter of the Śārīrasthāna; the chapter's own heading where it stands alone
export function chapterTitle(div) {
  if (!div) return '';
  const par = div.parentNode?.localName === 'div' ? headText(div.parentNode) : '';
  return par ? `${par} ${div.getAttribute('n') || headText(div)}` : headText(div);
}

// The chapter `div` (or the whole text, where it has no chapters) with the notes of its passages, as a
// small TEI document. The enclosing divisions are kept, with their headings only.
export function chapterXML(doc, div, ids) {
  const want = new Set(ids);
  let open = '', close = '';
  for (let p = div?.parentNode; p && p.localName === 'div'; p = p.parentNode) {
    const head = kids(p, 'head')[0];
    open = `<div${p.getAttribute('n') ? ` n="${escAttr(p.getAttribute('n'))}"` : ''}>${head ? serializeEl(head) : ''}` + open;
    close += '</div>';
  }
  const body = div || doc.getElementsByTagNameNS(TEI_NS, 'body')[0];
  const anchors = new Set([...body.getElementsByTagNameNS(TEI_NS, 'anchor')].map(xmlid).filter(Boolean));
  const notes = [...doc.getElementsByTagNameNS(TEI_NS, 'standOff')].filter(so => so.getAttribute('type') !== 'apparatus' &&
    (want.has((so.getAttribute('corresp') || '').replace(/^#/, '')) ||
     kids(so, 'note').some(n => anchors.has((n.getAttribute('target') || '').replace(/^#/, '')))));
  return `<TEI xmlns="${TEI_NS}"><text><body>${open}${serializeEl(body)}${close}</body></text>${notes.map(serializeEl).join('')}</TEI>`;
}

"""A chapter of the edition as a PDF: a critical edition set with reledmac, the text in Devanagari.

The editor (app/pdfexport.mjs) sends the chapter with Saktumiva's apparatus placed in the text:
before each lemma an <anchor type="lemma" n="X"/>, after it the <app corresp="X">. Here that
becomes LaTeX for pdf/saktumiva-edition.sty, and XeLaTeX is run on it if it is installed.
The text stays in IAST in the .tex file; the font mapping RomDev makes it Devanagari.
"""

import glob
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PureWindowsPath

TEI = '{http://www.tei-c.org/ns/1.0}'
XID = '{http://www.w3.org/XML/1998/namespace}id'
XLANG = '{http://www.w3.org/XML/1998/namespace}lang'
SUPPORT = Path(__file__).parent / 'pdf'
SUPPORT_FILES = ('saktumiva-edition.sty', 'RomDev.tec', 'sanskrit-hyphenations.tex', 'Sanskrit2003.ttf')

CONS = 'kgṅcjñṭḍṇtdnpbmyrlvśṣshḷ'
VOW = 'aāiīuūṛṝḹeo'
# Commands stand in the text as private-use characters while the text rules are applied
Z0, B0 = 0xE200, 0xF000          # B0: a line break, which nothing is moved across
ZW = '[\uE200-\uEFFF]'
UNCLEAR = ('\uE100', '\uE101')


def ln(e):
    return e.tag.rsplit('}', 1)[-1] if isinstance(e.tag, str) else ''


def esc(s):
    for a, b in (('\\', r'\textbackslash '), ('&', r'\&'), ('%', r'\%'), ('$', r'\$'), ('#', r'\#'),
                 ('_', r'\_'), ('{', r'\{'), ('}', r'\}'), ('~', r'\textasciitilde '), ('^', r'\^{}')):
        s = s.replace(a, b)
    return s


def dandas(s):
    """RomDev makes / and // the daṇḍas."""
    return s.replace('|', '/').replace('---', '—').replace('--', '–')


def join_words(s):
    """In Devanagari a word that ends in a consonant is written together with the next one."""
    s = ' '.join(s.split())
    s = re.sub(rf"(?<=[{CONS}]) (?=[{CONS}{VOW}'])", '', s)
    return re.sub(rf" (?='[{CONS}{VOW}])", '', s)


class Converter:
    def __init__(self, root, opts=None):
        o = opts or {}
        self.root = root
        self.parent = {c: p for p in root.iter() for c in p}
        self.separate = set(o.get('separate') or [])
        self.join = o.get('joinWords', True) is not False
        self.number = o.get('numbers', True) is not False
        self.notes = {}
        for so in root.iter(TEI + 'standOff'):
            for n in so.iter(TEI + 'note'):
                tg = (n.get('target') or '').lstrip('#')
                if tg:
                    self.notes[tg] = ' '.join(self.note_tex(n).split())
        self.skipped = 0     # apparatus entries that could not be attached to their words

    # ------------------------------------------------------------ apparatus
    def inline(self, e):
        """The text of a lemma or reading."""
        out = e.text or ''
        for c in e:
            t = ln(c)
            if t in ('g', 'cb', 'pb', 'lb', 'metamark', 'milestone', 'caesura', 'anchor', 'note'):
                pass
            elif t == 'unclear':
                x = self.inline(c)
                if x.strip():
                    out += UNCLEAR[0] + x + UNCLEAR[1]
            else:
                out += self.inline(c)
            out += c.tail or ''
        return out

    def reading(self, s):
        s = join_words(s) if self.join else ' '.join(s.split())
        return dandas(esc(s)).replace(UNCLEAR[0], r'\uwave{').replace(UNCLEAR[1], '}')

    @staticmethod
    def sigla(wits):
        out = []
        for w in wits:
            w = w.lstrip('#')
            m = re.fullmatch(r'(.+?)(ac|pc)', w)
            out.append(rf'\sig[{m.group(2)}]{{{esc(m.group(1))}}}' if m else rf'\sig{{{esc(w)}}}')
        return ' '.join(out)

    def is_separate(self, w):
        return re.sub(r'(ac|pc)$', '', w.lstrip('#')) in self.separate

    def app(self, app):
        """The second argument of \\edtext for one <app>, or None if it has nothing to say."""
        lem = app.find(f'.//{TEI}lem')
        grp = self.parent.get(lem) if lem is not None else None
        if grp is not None and ln(grp) != 'rdgGrp':
            grp = None
        lemwits = ((lem.get('wit') if lem is not None else None) or (grp.get('select') if grp is not None else '') or '').split()
        lemtext = ' '.join(self.inline(lem).split()) if lem is not None else ''
        readings = []
        for c in app:
            if ln(c) == 'rdg' and c.get('type') != 'minor':
                readings.append((' '.join(self.inline(c).split()), (c.get('wit') or '').split()))
            elif ln(c) == 'rdgGrp' and c.get('type') != 'lemma':
                r = [x for x in c if ln(x) == 'rdg' and x.get('type') != 'minor']
                if r:
                    readings.append((' '.join(self.inline(r[0]).split()), (c.get('select') or r[0].get('wit') or '').split()))
        part = lambda keep: [(t, ws) for t, ws in ((t, [w for w in ws if keep(w)]) for t, ws in readings) if ws]
        ms, sep = part(lambda w: not self.is_separate(w)), part(self.is_separate)
        empty = lemtext == ''
        words = lemtext.split()
        if len(words) > 4:
            lemprint = self.reading(words[0]) + r'\textenglish{\,…\,}' + self.reading(words[-1])
        else:
            lemprint = self.reading(lemtext)
        sub = lem.get('subtype') if lem is not None else None
        if sub in ('infix', 'suffix'):
            lemprint = '°' + lemprint
        if sub in ('infix', 'prefix'):
            lemprint += '°'

        def rd(t, ws):
            if t == '':
                return rf'\omit\ {self.sigla(ws)}'
            return (r'\add\ ' if empty else '') + rf'{self.reading(t)} {self.sigla(ws)}'

        notes = ''
        nosep = '[nosep]' if empty else ''
        lem_ms = [w for w in lemwits if not self.is_separate(w)]
        if ms or (not lem_ms and not empty):
            if not lemwits and not empty:
                pre = r'\emended; '
            elif any(self.is_separate(w) for w in lemwits) or any(re.search(r'(ac|pc)$', w) for w in lemwits):
                pre = self.sigla(lemwits) + '; '
            else:
                pre = ''
            notes += rf'\Afootnote{nosep}{{' + (pre + '; '.join(rd(t, ws) for t, ws in ms)).rstrip('; ') + '.}'
        if sep:
            notes += rf'\Dfootnote{nosep}{{' + '; '.join(rd(t, ws) for t, ws in sep) + '.}'
        return r'\lemma{' + lemprint + '}' + notes if notes else None

    # ------------------------------------------------------------ notes
    def note_tex(self, n):
        q = lambda x: esc(x).replace('``', '“').replace("''", '”')
        out = q(n.text or '')
        for c in n:
            t, x = ln(c), self.note_tex(c)
            if t == 'foreign':
                if 'Latn' in (c.get(XLANG) or ''):
                    out += r'\emph{' + x.strip() + '}'
                else:
                    out += r'\textsanskrit{' + dandas(join_words(x) if self.join else ' '.join(x.split())) + '}'
            elif t in ('title', 'emph', 'hi', 'term'):
                out += r'\emph{' + x + '}'
            else:
                out += x
            out += q(c.tail or '')
        return out

    # ------------------------------------------------------------ the text
    def walk(self, el, tok, kids=None):
        """Tokens of a passage: ('t', text), ('r', a command), ('b',) a line break."""
        if kids is None:
            kids = list(el)
            if el.text:
                tok.append(('t', el.text))
        t_ = lambda s: tok.append(('t', s)) if s else None
        i, prev_l = 0, False
        while i < len(kids):
            c = kids[i]
            t = ln(c)
            if t == 'anchor' and c.get('type') == 'lemma':
                j = next((k for k in range(i + 1, len(kids)) if ln(kids[k]) == 'app' and kids[k].get('corresp') == c.get('n')), None)
                if j is not None:
                    a = self.app(kids[j])
                    if a:
                        tok.append(('r', r'\edtext{'))
                    t_(c.tail)
                    self.walk(None, tok, kids[i + 1:j])
                    if a:
                        tok.append(('r', '}{' + a + '}'))
                    t_(kids[j].tail)
                    i = j + 1
                    continue
                t_(c.tail)
            elif t == 'anchor':
                if c.get(XID) in self.notes:
                    tok.append(('r', r'\Note{' + self.notes[c.get(XID)] + '}'))
                t_(c.tail)
            elif t == 'app':
                # its lemma begins or ends inside other markup: the entry is given, on this line
                a = self.app(c)
                if a:
                    tok.append(('r', r'\edtext{}{' + a + '}'))
                    self.skipped += 1
                t_(c.tail)
            elif t == 'caesura':
                tok.append(('b',))
                t_(c.tail)
            elif t in ('trailer', 'note', 'label', 'head', 'milestone', 'pb', 'lb', 'cb'):
                t_(c.tail)
            else:
                if t == 'l' and prev_l:
                    tok.append(('b',))
                prev_l = prev_l or t == 'l'
                self.walk(c, tok)
                t_(c.tail)
            i += 1

    def render(self, tok, number=None, side=None):
        """(LaTeX, is it verse) of one passage, or (None, False) if it has no text."""
        s, raw = '', []
        for k in tok:
            if k[0] == 't':
                s += k[1]
            elif k[0] == 'r':
                raw.append(k[1])
                s += chr(Z0 + len(raw) - 1)
            else:
                s += chr(B0)
        s = re.sub(r'\s+', ' ', s).strip()
        plain = re.sub(f'{ZW}|{chr(B0)}', '', s).strip()
        if not plain:
            return None, False
        if self.join:
            # a final consonant goes to the next word, also across the commands between them
            s = re.sub(rf"([{CONS}]+)((?:{ZW})*) ((?:{ZW})*)(?=[{CONS}{VOW}'])", r'\2\3\1', s)
            s = re.sub(rf"([{CONS}]+)((?:{ZW})+)(?=[{CONS}{VOW}])", r'\2\1', s)
            s = re.sub(rf"((?:{ZW})*) ((?:{ZW})*)(?='[{CONS}{VOW}])", r'\1\2', s)
        # a line break with no text before it, after it, or between it and the last one would stop LaTeX
        gap, br = rf'((?:{ZW}|\s)*)', chr(B0)
        while True:
            t = re.sub(rf'^{gap}{br}', r'\1', s)
            t = re.sub(rf'{br}{gap}$', r'\1', t)
            t = re.sub(rf'{br}{gap}{br}', rf'{br}\1', t)
            if t == s:
                break
            s = t
        segs = [re.sub(ZW, '', x).strip() for x in s.split(br)]
        verse = len(segs) > 1 and all(len(x) <= 95 for x in segs)
        out = ''
        for ch in s:
            o = ord(ch)
            out += raw[o - Z0] if Z0 <= o < Z0 + len(raw) else '\\\\\n' if o == B0 else dandas(esc(ch))
        out = re.sub(r' *\\\\\n *', lambda m: '\\\\\n', out)
        tail = ''
        # not where the text gives its own number (… || 16 ||)
        if number and self.number and not re.search(r'[|/।॥]\s*[\d०-९]+[a-z]?\s*[|/।॥]+\s*$', plain):
            tail = dandas(('' if plain.endswith('|') else ' ||') + number + '||')
        else:
            # the text's own number: its letter (55a) stays roman as well
            out = re.sub(r'(/\s*[\d०-९]+)([a-z])(\s*/+\s*(?:\\Note\{.*)?)$', r'\1\\textenglish{\2}\3', out, flags=re.S)
        # RomDev would make the letter of a number (55a) Devanagari
        tail = re.sub(r'(\d)([a-z])(?=/)', r'\1\\textenglish{\2}', tail)
        # the number goes before a note mark that closes the passage
        m = re.search(r'((?:\\Note\{(?:[^{}]|\{[^{}]*\})*\})+)$', out)
        out = out[:m.start()] + tail + m.group(1) if m else out + tail
        if side:
            out += r'\EdMargin{' + esc(side) + '}'
        return out, verse

    def blocks(self, el):
        for c in el:
            t = ln(c)
            if t in ('lg', 'p') or (t == 'l' and c.get(XID)):
                yield c
            elif t in ('div', 'body', 'ab'):
                yield from self.blocks(c)

    def body(self):
        body = self.root.find(f'.//{TEI}text/{TEI}body')
        out, pending, intro = [], [], []
        if body is None:
            return '', intro
        for d in body.iter(TEI + 'div'):
            for n in d:
                if ln(n) == 'note':
                    intro.append(' '.join(self.note_tex(n).split()))
        for el in self.blocks(body):
            tok = []
            self.walk(el, tok)
            tr = el.find(TEI + 'trailer')
            side = None
            if tr is not None:
                tx = ' '.join(''.join(tr.itertext()).split())
                m = re.search(r'\d+\.\d+\.[\w.–-]+', tx)
                side = m.group(0).rstrip('.') if m else tx.strip('[]')
            num = None
            if ln(el) != 'p':
                m = re.search(r'\.(\d+[a-z]?)$', el.get(XID) or '')
                num = m.group(1) if m else None
            tex, verse = self.render(tok, num, side or None)
            if tex is None:
                # a passage the edition leaves empty: what the witnesses have there is noted on the next one
                for a in el.iter(TEI + 'app'):
                    for r in a.iter(TEI + 'rdg'):
                        tx = ' '.join(self.inline(r).split())
                        if tx:
                            ws = (r.get('wit') or '').split()
                            series = 'D' if ws and all(self.is_separate(w) for w in ws) else 'A'
                            pending.append(rf'\edtext{{}}{{\lemma{{\inserted}}\{series}footnote{{' + self.reading(tx) + ' ' + self.sigla(ws) + '.}}')
                continue
            if pending:
                tex, pending = ''.join(pending) + tex, []
            if verse:
                out.append('\\pstart\n\\begin{sloka}\n' + tex + '\n\\end{sloka}\n\\pend\\bigskip\n')
            else:
                out.append('\\pstart\n' + tex + '\n\\pend\\EdProseSkip\n')
        return '\n'.join(out), intro


# The Roman fonts that TeX Live has, as saktumiva-edition.sty knows them (\EdRomanFont). Any other
# name is that of a font installed on the computer (Brill, say).
ROMAN_FONTS = {'pagella': 'TeX Gyre Pagella', 'termes': 'TeX Gyre Termes', 'bonum': 'TeX Gyre Bonum',
               'schola': 'TeX Gyre Schola', 'heros': 'TeX Gyre Heros', 'adventor': 'TeX Gyre Adventor',
               'libertinus': 'Libertinus Serif', 'junicode': 'Junicode'}


def roman_font(o):
    """The Roman font the options ask for: None for the style file's own (TeX Gyre Pagella)."""
    v = ' '.join(str((o or {}).get('romanFont') or '').split())
    return None if v.lower() in ('', 'pagella') else v.lower() if v.lower() in ROMAN_FONTS else v


# The page of the book: 155 x 235 mm, a text area of 95 x 185 mm, 20 mm above it and 30 mm below.
BOOK_PAGE = (155, 235)
BOOK_TEXT = (95, 185)


def number(o, key, low, high, what):
    """An option that is a number (mm or pt), or None where it is not given."""
    v = o.get(key)
    if v in (None, ''):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f'{what} is not a number: {v}') from None
    if not low <= v <= high:
        raise ValueError(f'{what} must be between {low:g} and {high:g}: {v:g}')
    return round(v, 2)


def page_setup(o):
    r"""What the page options make of \EdGeometry, \EdTextSize and \EdNotesSize: a list of
    (name, LaTeX), empty when nothing differs from the book. Raises ValueError."""
    pw = number(o, 'paperWidth', 80, 500, 'The paper width')
    ph = number(o, 'paperHeight', 80, 700, 'The paper height')
    tw = number(o, 'textWidth', 30, 480, 'The width of the text area')
    th = number(o, 'textHeight', 30, 680, 'The height of the text area')
    ts = number(o, 'textSize', 6, 36, 'The size of the text')
    ns = number(o, 'notesSize', 5, 24, 'The size of the apparatus')
    defs = []
    if (pw, ph, tw, th) != (None,) * 4:
        pw, ph = pw or BOOK_PAGE[0], ph or BOOK_PAGE[1]
        # without a text area of its own, the page keeps the book's proportions
        tw = tw or round(pw * BOOK_TEXT[0] / BOOK_PAGE[0], 1)
        th = th or round(ph * BOOK_TEXT[1] / BOOK_PAGE[1], 1)
        # the line numbers go in the left margin and the references in the right: 15 mm each at least
        if tw > pw - 30 or th > ph - 30:
            raise ValueError(f'The text area ({tw:g} × {th:g} mm) leaves too little margin on {pw:g} × {ph:g} mm paper: '
                             f'it can be {pw - 30:g} × {ph - 30:g} mm at most.')
        # centred across the page; the margin below is half as large again as the one above
        defs.append(('EdGeometry', f'paperwidth={pw:g}mm,paperheight={ph:g}mm,textwidth={tw:g}mm,'
                                   f'textheight={th:g}mm,hmarginratio=1:1,vmarginratio=2:3'))
    # the leading as in the book: 22 pt on 17.28 pt for the text, 11 on 9 for the notes
    if ts:
        defs.append(('EdTextSize', rf'\fontsize{{{ts:g}pt}}{{{round(ts * 22 / 17.28, 2):g}pt}}\selectfont'))
    fp = number(o, 'firstPage', 1, 9999, 'The number of the first page')
    if fp is not None and fp != int(fp):
        raise ValueError(f'The number of the first page must be a whole number: {fp:g}')
    if fp and fp != 1:
        defs.append(('EdFirstPage', f'{int(fp)}'))
    # alternating: 1, 3, 5 …, the pages of one side where a translation faces the text
    if o.get('pageNumbers') == 'alternating':
        defs.append(('EdPageStep', '2'))
    if ns:
        defs.append(('EdNotesSize', rf'\fontsize{{{ns:g}pt}}{{{round(ns * 11 / 9, 2):g}pt}}\selectfont'))
    return defs


def to_latex(xml, opts=None):
    """LaTeX for the chapter the editor prepared. Returns (tex, info). Raises ValueError for a
    page option that is out of bounds."""
    o = opts or {}
    page = page_setup(o)
    conv = Converter(ET.fromstring(xml), o)
    body, intro = conv.body()
    line = lambda s: esc(' '.join(str(s or '').split()))
    title = r'\\ '.join(line(x) for x in str(o.get('title') or 'Critical edition').split('\n') if x.strip())
    defs = [('EdRunningHead', o.get('runningHead')), ('EdVariantsLabel', o.get('variantsLabel')),
            ('EdSeparateLabel', o.get('separateLabel')), ('EdNotesLabel', o.get('notesLabel')),
            ('EdDevanagariFont', o.get('font')), ('EdRomanFont', roman_font(o))]
    tex = (r'''% Written by the Saktumiva editor. Typeset with XeLaTeX (three times, for the line numbers);
% saktumiva-edition.sty, RomDev.tec, sanskrit-hyphenations.tex and Sanskrit2003.ttf must be beside this file.
\documentclass[11pt]{book}
''' + ''.join(rf'\newcommand{{\{k}}}{{{line(v)}}}' + '\n' for k, v in defs if v)
           + ''.join(rf'\newcommand{{\{k}}}{{{v}}}' + '\n' for k, v in page) + r'''\usepackage{saktumiva-edition}
''' + ('' if o.get('textHeight') not in (None, '') else '\\addtolength{\\textheight}{-5ex}\n') + r'''\begin{document}
\input{sanskrit-hyphenations}
\begin{sanskrit}
\EdTextSize
\sloppy
\chapter[\empty]{\textenglish{\parbox[t]{0.6\textwidth}{''' + title + r'''}}}
''' + ''.join(r'{\normalsize\textenglish{\emph{' + x + '}}\\par}\\bigskip\n' for x in intro) + r'''
\lineation{section}
\begingroup
\beginnumbering

''' + body + r'''
\endnumbering
\endgroup
\end{sanskrit}
\end{document}
''')
    return tex, {'passages': body.count(r'\pstart'), 'loose': conv.skipped}


# ---------------------------------------------------------------- typesetting
def xelatex_places(env=None, home=None, platform=None):
    """Where TeX Live and MiKTeX put xelatex, for a program started without them on its PATH (a Mac
    app opened from the Finder, say): the newest TeX Live year first."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    platform = platform or sys.platform
    newest = lambda pattern: sorted(glob.glob(str(pattern)), reverse=True)
    if platform == 'win32':
        W = PureWindowsPath
        places = newest(W(env.get('SystemDrive', 'C:') + '\\', 'texlive', '*', 'bin', '*', 'xelatex.exe'))
        for base, sub in ((env.get('LOCALAPPDATA'), ('Programs', 'MiKTeX')), (env.get('ProgramFiles'), ('MiKTeX',)),
                          (env.get('ProgramFiles(x86)'), ('MiKTeX',))):
            if base:
                places += [str(W(base, *sub, 'miktex', 'bin', 'x64', 'xelatex.exe')), str(W(base, *sub, 'miktex', 'bin', 'xelatex.exe'))]
        return places
    places = ['/Library/TeX/texbin/xelatex'] if platform == 'darwin' else []
    places += newest('/usr/local/texlive/*/bin/*/xelatex') + newest(home / 'texlive' / '*' / 'bin' / '*' / 'xelatex')
    return places + ['/usr/local/bin/xelatex', '/opt/homebrew/bin/xelatex', '/usr/bin/xelatex']


def find_xelatex():
    exe = shutil.which('xelatex')
    if exe:
        return exe
    for p in xelatex_places():
        if Path(p).is_file():
            return p
    return None


def tex_status(timeout=30):
    """Whether this computer can make the PDF: {'xelatex': True, 'path': …, 'version': …} where XeLaTeX
    is found and answers, or {'xelatex': False, 'reason': …}. Asked each time the PDF dialog opens, so
    that TeX installed (or removed) while the editor runs is noticed."""
    exe = find_xelatex()
    if not exe:
        return {'xelatex': False, 'reason': 'XeLaTeX was not found on this computer.'}
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
    try:
        r = subprocess.run([exe, '--version'], capture_output=True, timeout=timeout, **flags)
    except subprocess.TimeoutExpired:
        return {'xelatex': False, 'path': exe, 'reason': f'XeLaTeX ({exe}) did not answer.'}
    except OSError as e:
        return {'xelatex': False, 'path': exe, 'reason': f'XeLaTeX ({exe}) could not be started: {e}'}
    if r.returncode != 0:
        return {'xelatex': False, 'path': exe, 'reason': f'XeLaTeX ({exe}) does not work.'}
    first = (r.stdout.decode('utf-8', 'replace').strip().splitlines() or [''])[0]
    return {'xelatex': True, 'path': exe, 'version': first}


def font_missing(reason):
    return bool(reason) and reason.startswith('The font ')


def source_zip(name, tex, font=None, roman=None):
    """The LaTeX file and what it needs, to typeset elsewhere (on Overleaf, say)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'{name}.tex', tex)
        for f in SUPPORT_FILES:
            z.write(SUPPORT / f, f)
        z.writestr('README.txt', f'''{name}.tex was written by the Saktumiva editor.

To make the PDF, typeset {name}.tex with XeLaTeX three times (the line numbers need that).
On Overleaf: New Project > Upload Project, choose this zip file, then Menu > Compiler > XeLaTeX.

''' + (f'''The Devanagari font is {font}, named at the top of {name}.tex (\\EdDevanagariFont). It is not in this
zip file: it has to be installed where the file is typeset. On Overleaf, upload the font's file to
the project and put the file's name (with .ttf or .otf) in place of the font's name. Without that
line the edition is set in Sanskrit 2003 (Sanskrit2003.ttf, in this zip file).
''' if font else '''The Devanagari font is Sanskrit 2003 (Sanskrit2003.ttf, in this zip file; it is in the public domain).
''') + (f'''
The Roman font is {roman}, named at the top of {name}.tex (\\EdRomanFont). It is not in this zip file
and not part of TeX Live: it has to be installed where the file is typeset. On Overleaf, upload the
font's files to the project and see the fontspec manual for naming them. Without that line the
Roman font is TeX Gyre Pagella.
''' if roman and roman not in ROMAN_FONTS else f'''
The Roman font is {ROMAN_FONTS[roman]}, which is part of TeX Live.
''' if roman else ''))
    return buf.getvalue()


def explain(log):
    """The first errors of a LaTeX log, with a plain reason where one is known."""
    m = re.search(r'The font "([^"]+)"\s+cannot be\s+(?:\(fontspec\)\s+)?found', log)
    if m:
        return f'The font “{" ".join(m.group(1).split())}” is not installed on this computer.'
    m = re.search(r"^! LaTeX Error: File `([^']+)' not found", log, re.M)
    if m:
        return f'Your TeX installation lacks {m.group(1)}. Install the package it belongs to (with TeX Live: tlmgr install …).'
    lines = log.splitlines()
    for i, l in enumerate(lines):
        if l.startswith('!'):
            return ' '.join(x.strip() for x in lines[i:i + 4] if x.strip())[:400]
    return 'XeLaTeX stopped without saying why.'


# -no-shell-escape: the document cannot run programs (\write18), whatever this computer's TeX settings say
XELATEX_FLAGS = ('-interaction=nonstopmode', '-halt-on-error', '-no-shell-escape')


def typeset(name, tex, exe=None, passes=3, timeout=300):
    """Run XeLaTeX. Returns (pdf bytes, None) or (None, reason)."""
    exe = exe or find_xelatex()
    if not exe:
        return None, 'XeLaTeX is not installed on this computer.'
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
    with tempfile.TemporaryDirectory(prefix='saktumiva-pdf-') as d:
        d = Path(d)
        (d / f'{name}.tex').write_text(tex, encoding='utf-8')
        for f in SUPPORT_FILES:
            shutil.copy(SUPPORT / f, d / f)
        log = d / f'{name}.log'
        for _ in range(passes):
            try:
                r = subprocess.run([exe, *XELATEX_FLAGS, f'{name}.tex'], cwd=d,
                                   capture_output=True, timeout=timeout, **flags)
            except subprocess.TimeoutExpired:
                return None, 'XeLaTeX took too long and was stopped.'
            except OSError as e:
                return None, f'XeLaTeX could not be started: {e}'
            if r.returncode != 0:
                text = log.read_text(encoding='utf-8', errors='replace') if log.exists() else r.stdout.decode('utf-8', 'replace')
                return None, explain(text)
        pdf = d / f'{name}.pdf'
        if not pdf.exists():
            return None, 'XeLaTeX made no PDF.'
        return pdf.read_bytes(), None

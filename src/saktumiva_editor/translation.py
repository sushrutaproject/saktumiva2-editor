"""The translation of the open passage, read from the LaTeX files in which it is written.

The LaTeX stays the master copy: this module only reads it. A chapter is a file  chapters/translation 3-02.tex
(sthāna 3, adhyāya 2), in which the translation is a list,

    \\begin{translation} \\item[3] ... \\item[10.add2--3] ... \\end{translation}

and the label of an item is the end of the passage's xml:id: \\item[3] is the passage SS.3.2.3. A label can also stand
for several passages (10.add2--3) or for parts of verses (40d--41abc).

The page gets the text as nested lists, never as HTML:
    a run    'text'  or  [class, [run, ...], title or None]  or  ['fn', number]  or  ['br']
    a block  {'kind': 'p' | 'quote' | 'li', 'runs': [run, ...]}
Commands that are not known print their arguments, and their names are reported.
"""

import re
import unicodedata
from pathlib import Path

# The chapters that can be shown. This is a trial: in some other chapters the numbers of the translation are not
# yet those of the edition, and the wrong passage would be shown.
TRIAL_CHAPTERS = {(3, 2)}

ID_RE = re.compile(r'^(?:[A-Za-z]+\.)?(\d+)\.(\d+)\.(.+)$')


# ------------------------------------------------------------------ finding the files

def is_translation(folder: Path) -> bool:
    try:
        return any((folder / 'chapters').glob('translation *.tex'))
    except OSError:
        return False


def find_folder(root: Path, chosen=None):
    """The folder with the translation: the one the user chose; else a folder `translation` in the project folder
    or in a folder beside it. None if there is none."""
    if chosen and is_translation(Path(chosen)):
        return Path(chosen)
    try:
        near = [root / 'translation'] + sorted(p / 'translation' for p in root.parent.iterdir() if p.is_dir())
    except OSError:
        near = [root / 'translation']
    return next((p for p in near if is_translation(p)), None)


def chapter_file(folder: Path, sthana: int, adhyaya: int) -> Path:
    return folder / 'chapters' / f'translation {sthana}-{adhyaya:02d}.tex'


# ------------------------------------------------------------------ passage numbers

_KEY = re.compile(r'(\d+)((?:\.[A-Za-z0-9]+)*)([a-f]*)$')


def parse_key(s: str):
    """'10.add2' -> (10, '.add2', ''); '40abc' -> (40, '', 'abc'). None if it is not a passage number."""
    m = _KEY.match(s.strip())
    return (int(m[1]), m[2], m[3]) if m else None


def label_keys(label: str) -> list:
    """The passages an item's label stands for: '40d--41abc' -> [(40, '', 'def'), (41, '', 'abc')]."""
    out = []
    for part in re.split(r'\s*(?:,|\\?&)\s*', label.strip()):
        ends = [e.strip() for e in re.split(r'\s*(?:-{1,3}|–|—)\s*', part)]
        a = parse_key(ends[0])
        if not a or len(ends) > 2:
            continue
        if len(ends) == 1:
            out.append(a)
            continue
        end = ends[1]
        m = re.match(r'(\.(?:[a-z]*))(\d+)$', a[1])
        if m and (n := re.match(r'(?:[a-z]*)(\d+)$', end)):         # 10.add2--3, 10.add2--add3, 35.1--4
            out += [(a[0], f'{m[1]}{i}', '') for i in range(int(m[2]), min(int(n[1]), int(m[2]) + 200) + 1)]
            continue
        if re.fullmatch('[a-f]+', end):                              # 14c–f
            out.append((a[0], a[1], ''.join(c for c in 'abcdef' if a[2][:1] <= c <= end[-1])))
            continue
        b = parse_key(end)
        if not b or b[0] < a[0] or b[0] - a[0] > 200:
            out.append(a)
            continue
        for i in range(a[0], b[0] + 1):
            letters = 'abcdef'
            if i == a[0]:
                letters = letters[letters.index(a[2][0]):] if a[2] else letters
            if i == b[0]:
                letters = letters[:letters.index(b[2][-1]) + 1] if b[2] else letters
            whole = letters == 'abcdef'
            out.append((i, a[1] if i == a[0] else b[1] if i == b[0] else '', '' if whole else letters))
    return out


def same_passage(a, b) -> bool:
    """Whether two passage numbers are the same or overlap: 40 and 40abc do, 40ab and 40cd do not."""
    return a[0] == b[0] and a[1] == b[1] and (not a[2] or not b[2] or bool(set(a[2]) & set(b[2])))


# ------------------------------------------------------------------ LaTeX -> a tree

def strip_comments(tex: str):
    """The text without comments, and for each character of it the line it came from. As TeX does, a comment also
    swallows the end of its line, but an empty line after it still ends the paragraph."""
    out, lines = [], []
    src = tex.replace('\r\n', '\n').split('\n')
    for n, line in enumerate(src, 1):
        m = re.search(r'(?<!\\)(?:\\\\)*%', line)
        if m:
            s = line[:m.end() - 1]
            if n < len(src) and not src[n].strip():
                s += '\n'
        else:
            s = line + '\n'
        if out and out[-1][-1:] != '\n':
            s = s.lstrip(' \t')
        if s:
            out.append(s)
            lines += [n] * len(s)
    return ''.join(out), lines


class Cmd:
    def __init__(self, name, pos):
        self.name, self.pos = name, pos
        self.opts, self.args = [], []       # each a list of nodes


class Env:
    def __init__(self, name, pos, body):
        self.name, self.pos, self.body = name, pos, body


class Group:
    def __init__(self, body):
        self.body = body


# command: (how many [optional] arguments at most, how many {arguments})
_CITES = {'cite', 'citep', 'citet', 'parencite', 'textcite', 'footcite', 'citeauthor', 'citeyear', 'citetitle'}
_VOLCITES = {'volcite', 'pvolcite', 'tvolcite', 'fvolcite'}
_MULTICITES = {'cites', 'parencites', 'textcites', 'footcites'}
ARGS = {
    'item': (1, 0), 'footnote': (1, 1), 'emph': (0, 1), 'textit': (0, 1), 'textbf': (0, 1), 'texttt': (0, 1),
    'textsuperscript': (0, 1), 'textsc': (0, 1), 'dev': (0, 1), 'skt': (0, 1), 'textcolor': (0, 2), 'diff': (0, 1),
    'se': (0, 2), 'saneng': (0, 2), 'sed': (0, 2), 'sanengdev': (0, 2), 'sepl': (0, 2), 'sse': (0, 2), 'seEngOnly': (0, 2),
    'gls': (0, 1), 'Gls': (0, 1), 'glspl': (0, 1), 'Glspl': (0, 1), 'egls': (0, 1),
    'Su': (0, 2), 'SuComma': (0, 2), 'Ca': (0, 2), 'As': (0, 2), 'Ah': (0, 2), 'Ka': (0, 2), 'Cakra': (0, 2), 'Dalhana': (0, 2),
    'gvdb': (0, 1), 'gvdbt': (0, 1), 'q': (0, 1), 'label': (0, 1), 'ref': (0, 1), 'pageref': (0, 1), 'marginpar': (0, 1),
    'index': (1, 1), 'section': (1, 1), 'subsection': (1, 1), 'subsubsection': (1, 1), 'paragraph': (1, 1),
    'href': (0, 2), 'url': (0, 1), 'includegraphics': (1, 1), 'vspace': (0, 1), 'hspace': (0, 1), 'b': (0, 1),
    **{c: (2, 1) for c in _CITES},
}


class Reader:
    def __init__(self, s):
        self.s, self.i = s, 0

    def _space(self, newlines=True):
        """Skips spaces, and at most one line end (an empty line would be a new paragraph)."""
        m = re.compile(r'[ \t]*(?:\n[ \t]*(?!\n))?' if newlines else r'[ \t]*').match(self.s, self.i)
        self.i = m.end()

    def nodes(self, stop=None):
        """The nodes up to `stop` ('}', ']' or ('end', name)), which is passed over."""
        s, out = self.s, []
        while self.i < len(s):
            c = s[self.i]
            if c == '}' or (c == ']' and stop == ']'):
                self.i += 1
                if c == stop:
                    return out
                continue                                   # a stray brace
            if c == '{':
                self.i += 1
                out.append(Group(self.nodes('}')))
            elif c == '\\':
                at = self.i
                m = re.compile(r'\\([A-Za-z]+)\*?|\\(.)', re.S).match(s, at)
                if not m:
                    self.i += 1
                    continue
                self.i = m.end()
                name = m[1] or m[2]
                if name in ('begin', 'end'):
                    e = re.compile(r'\s*\{([^}]*)\}').match(s, self.i)
                    if not e:
                        continue
                    self.i = e.end()
                    if name == 'end':
                        if stop == ('end', e[1]):
                            return out
                        continue                           # closes something that was never opened
                    out.append(Env(e[1], at, self.nodes(('end', e[1]))))
                    continue
                out.append(self._command(Cmd(name, at), bool(m[1])))
            else:
                m = re.compile(r'[^\\{}\]]+|\]').match(s, self.i)
                self.i = m.end()
                out.append(m[0])
        return out

    def _group(self, opening):
        """The argument that comes next, if it begins with `opening`; else None, and nothing is read."""
        back = self.i
        self._space()
        if self.s[self.i:self.i + 1] == opening:
            self.i += 1
            return self.nodes({'{': '}', '[': ']'}[opening])
        self.i = back
        return None

    def _command(self, cmd, word):
        if not word:
            return cmd
        if cmd.name in _MULTICITES:
            while True:
                opts = []
                while len(opts) < 2 and (o := self._group('[')) is not None:
                    opts.append(o)
                key = self._group('{')
                if key is None:
                    return cmd
                cmd.args.append(key)
                cmd.opts.append(opts)
        if cmd.name in _VOLCITES:                          # \volcite[before]{volume}[pages]{key}
            pre, vol = self._group('['), self._group('{')
            pages, key = self._group('['), self._group('{')
            cmd.opts, cmd.args = [pages or []], [vol or [], key or []]
            if pre:
                cmd.opts.append(pre)
        elif cmd.name in ARGS:
            nopt, nargs = ARGS[cmd.name]
            while len(cmd.opts) < nopt and (o := self._group('[')) is not None:
                cmd.opts.append(o)
            while len(cmd.args) < nargs and (a := self._group('{')) is not None:
                cmd.args.append(a)
        else:
            while self.s[self.i:self.i + 1] == '{' and (a := self._group('{')) is not None:
                cmd.args.append(a)
        if cmd.name == 'b' and not cmd.args:               # an accent on the next letter: \b n
            self._space()
            cmd.args.append([self.s[self.i:self.i + 1]])
            self.i += 1
        if not cmd.args and not cmd.opts:
            self._space()                                  # a space after \SS is not printed
        return cmd


def plain(nodes) -> str:
    """The text of an argument that is a name or a number."""
    out = []
    for n in nodes or []:
        if isinstance(n, str):
            out.append(n)
        elif isinstance(n, Group):
            out.append(plain(n.body))
        elif isinstance(n, Cmd):
            out.append({'&': '&', ',': ' ', ' ': ' '}.get(n.name, plain([x for a in n.args for x in a])))
    return ''.join(out).strip()


# ------------------------------------------------------------------ glossary, bibliography, numbers of the PDF

def _braced(s, i):
    """The text of the braces that open at s[i], and the place after them."""
    depth, j = 0, i
    while j < len(s):
        if s[j] == '\\':
            j += 2
            continue
        depth += {'{': 1, '}': -1}.get(s[j], 0)
        j += 1
        if depth == 0:
            return s[i + 1:j - 1], j
    return s[i + 1:], len(s)


def read_glossary(files) -> dict:
    """The English names from bib2gls's files: {'vidārī': {'name': 'Indian kudzu', 'plural': None}}."""
    out = {}
    for f in files:
        s = f.read_text(encoding='utf-8', errors='replace')
        for m in re.finditer(r'^\\bibglsnewentry(?=\{)', s, re.M):
            i, parts = m.end(), []
            while len(parts) < 3:
                j = re.compile(r'(?:\s|%[^\n]*\n)*').match(s, i).end()
                if s[j:j + 1] != '{':
                    break
                part, i = _braced(s, j)
                parts.append(part)
            if len(parts) == 3:
                pl = re.search(r'(?:^|,)\s*plural=\{([^{}]*)\}', parts[1])
                out[parts[0]] = {'name': parts[2], 'plural': pl[1] if pl else None}
    return out


def _surname(name):
    name = name.strip()
    while m := re.fullmatch(r'\{(.*)\}', name):
        name = m[1]
    if ',' in name:
        return name.split(',')[0].strip()
    return name.split()[-1] if name.split() else ''


def read_bibliography(f: Path) -> dict:
    """{key: {'name': 'Das', 'year': '2003', 'short': None, 'title': '…'}} from the .bib file."""
    try:
        s = f.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return {}
    out = {}
    for m in re.finditer(r'^@\w+(?=\{)', s, re.M):
        body, _ = _braced(s, m.end())
        key, _, rest = body.partition(',')
        fields, i = {}, 0
        for fm in iter(lambda: re.compile(r'\s*,?\s*([\w-]+)\s*=\s*').match(rest, i), None):
            i = fm.end()
            if rest[i:i + 1] == '{':
                v, i = _braced(rest, i)
            else:
                v = re.compile(r'"[^"]*"|[^,\n]*').match(rest, i)
                v, i = v[0].strip('" '), v.end()
            fields[fm[1].lower()] = ' '.join(v.split())
        names = [_surname(n) for n in re.split(r'\s+and\s+', fields.get('author') or fields.get('editor') or '') if n]
        if len(names) > 3 or 'others' in names:
            name = f'{names[0]} et al.'
        else:
            name = ' and '.join([', '.join(names[:-1]), names[-1]] if len(names) > 1 else names)
        year = fields.get('date') or fields.get('year') or ''
        year = '–'.join(y.strip()[:4] for y in year.split('/') if y.strip())
        out[key.strip()] = {'name': name, 'year': year, 'short': fields.get('shorthand'),
                            'title': re.sub(r'\\[a-z]+\s*|[{}]', '', fields.get('title') or '')}
    return out


def read_labels(files) -> dict:
    r"""{label: (number, page)} as they were when the PDF was last made, from the .aux files."""
    out = {}
    for f in files:
        for m in re.finditer(r'\\newlabel\{([^{}]*)\}\{\{([^{}]*)\}\{([^{}]*)\}', f.read_text(encoding='utf-8', errors='replace')):
            out[m[1]] = (m[2], m[3])
    return out


# ------------------------------------------------------------------ the tree -> blocks of runs

SYMBOLS = {'ldots': '…', 'dots': '…', 'dag': '†', 'ddag': '‡', 'S': '§', 'root': '√', 'surd': '√', 'slash': '/', 'copyright': '©',
           'textbullet': '•', 'rightarrow': '→', 'leftarrow': '←', 'times': '×', 'P': '¶', 'textasciitilde': '~',
           ' ': ' ', '\n': ' ', ',': '\u2009', ';': '\u2009', '&': '&', '%': '%', '#': '#', '$': '$', '_': '_', '{': '{', '}': '}',
           '-': '', '/': '', '@': '', '!': ''}
WORKS = {'SS': 'Suśrutasaṃhitā', 'AS': 'Aṣṭāṅgasaṅgraha', 'AH': 'Aṣṭāṅgahṛdayasaṃhitā', 'AHS': 'Aṣṭāṅgahṛdayasaṃhitā',
         'CS': 'Carakasaṃhitā', 'Utt': 'Uttaratantra'}
EDITIONS = {'Su': 'vulgate', 'SuComma': 'vulgate', 'Ca': 'cara-trikamji3', 'As': 'atha-1980', 'Ah': 'kunt-1939', 'Ka': 'hema-1938',
            'Cakra': 'acar-1939', 'Dalhana': 'vulgate'}
STYLES = {'emph': 'em', 'textit': 'em', 'skt': 'em', 'textbf': 'b', 'diff': 'diff', 'dev': 'dev', 'textsuperscript': 'sup'}
SILENT = {'sse', 'index', 'label', 'marginpar', 'vspace', 'hspace', 'bigskip', 'medskip', 'smallskip', 'newpage', 'clearpage', 'noindent',
          'raggedright', 'centering', 'small', 'footnotesize', 'normalsize', 'protect', 'relax', 'gottohere', 'rm', 'tt', 'em', 'it',
          'mdseries', 'normalfont', 'sloppy', 'item'}
QUOTES = {'quote', 'quotation', 'quoting', 'verse', 'sloka'}
LISTS = {'itemize', 'enumerate', 'description'}
THROUGH = {'em', 'tt', 'it', 'prose', 'bhavanti', 'small', 'raggedright', 'multicols', 'sanskrit'}


def typeset(s: str) -> str:
    """TeX's ways of writing quotation marks and dashes."""
    s = s.replace('$', '').replace('---', '—').replace('--', '–').replace('~', '\u00a0')
    s = s.replace('``', '“').replace("''", '”').replace('"', '”').replace('`', '‘').replace("'", '’')
    return re.sub(r'[ \t\n]+', ' ', s)


class Writer:
    """Turns one item of the translation into blocks, its footnotes numbered from 1."""

    def __init__(self, gloss, bib, labels, unknown):
        self.gloss, self.bib, self.labels, self.unknown = gloss, bib, labels, unknown
        self.notes = []

    # -------- blocks
    def blocks(self, nodes, kind='p', in_note=False):
        out = [{'kind': kind, 'runs': []}]

        def new(k=kind):
            if out[-1]['runs']:
                out.append({'kind': k, 'runs': []})
            else:
                out[-1]['kind'] = k

        def walk(nodes):
            for n in nodes:
                if isinstance(n, str):
                    for j, part in enumerate(re.split(r'\n[ \t]*\n\s*', n)):
                        if j:
                            new()
                        if part:
                            self._add(out[-1]['runs'], typeset(part))
                elif isinstance(n, Env):
                    if n.name in THROUGH:
                        walk(n.body)
                    elif n.name in QUOTES or n.name in LISTS:
                        inner = 'quote' if n.name in QUOTES else 'li'
                        parts = [[]]
                        for x in n.body:
                            if inner == 'li' and isinstance(x, Cmd) and x.name == 'item':
                                parts.append(list(x.opts[0]) + [' '] if x.opts else [])
                            else:
                                parts[-1].append(x)
                        new()
                        for p in parts:
                            out.extend(self.blocks(p, inner, in_note))
                        out.append({'kind': kind, 'runs': []})
                    else:
                        new()
                        out[-1]['runs'].append(['muted', [f'[{n.name}: see the PDF]'], None])
                        new()
                elif isinstance(n, Cmd) and n.name == 'par':
                    new()
                elif isinstance(n, Group):
                    walk(n.body)
                else:
                    for r in self.command(n, in_note):
                        self._add(out[-1]['runs'], r)
        walk(nodes)
        return [b for b in map(self._trim, out) if b['runs']]

    @staticmethod
    def _add(runs, r):
        if isinstance(r, str) and runs and isinstance(runs[-1], str):
            r = runs.pop() + r
        if isinstance(r, str):
            r = re.sub(r' {2,}', ' ', r)
        if r:
            runs.append(r)

    @staticmethod
    def _trim(b):
        runs = b['runs']
        while runs and isinstance(runs[0], str) and not runs[0].strip():
            runs.pop(0)
        while runs and isinstance(runs[-1], str) and not runs[-1].strip():
            runs.pop()
        if runs and isinstance(runs[0], str):
            runs[0] = runs[0].lstrip(' ')
        if runs and isinstance(runs[-1], str):
            runs[-1] = runs[-1].rstrip(' ')
        return b

    # -------- runs
    def runs(self, nodes, in_note=False):
        """The nodes on one line: paragraphs are joined."""
        out = []
        for b in self.blocks(nodes, 'p', in_note):
            if out:
                self._add(out, ' ')
            for r in b['runs']:
                self._add(out, r)
        # the spaces at the ends matter here: \emph{ a}
        if nodes and isinstance(nodes[0], str) and nodes[0][:1].isspace():
            out.insert(0, ' ')
        if nodes and isinstance(nodes[-1], str) and nodes[-1][-1:].isspace():
            out.append(' ')
        return out

    def _name(self, key, plural=False, capital=False):
        g = self.gloss.get(key)
        if not g:
            return ['missing', [f'[{key}]'], 'Not in the glossary files made with the last PDF']
        name = typeset((g['plural'] or g['name'] + 's') if plural else g['name'])
        name = re.sub(r'\\[A-Za-z]+\s*|[{}]', '', name)
        return ['gls', [name[:1].upper() + name[1:] if capital else name], key]

    def _work(self, key):
        """(how a work is cited, the runs of its shorthand or None)"""
        b = self.bib.get(key)
        if b and b['short']:
            m = re.fullmatch(r'\\emph\{(.*)\}', b['short'])
            short = typeset(re.sub(r'\\,', ' ', m[1] if m else re.sub(r'\$_(\w)\$', r'\1', b['short'])))
            return b, ['em', [short], b['title'] or None] if m else ['cite', [short], b['title'] or None]
        return b, None

    def cite(self, key, pre=None, post=None, textual=False):
        """'pre Name Year: post', or 'pre Name (Year: post)'."""
        out = []
        if pre:
            out += [*pre, ' ']
        keys = [k.strip() for k in key.split(',') if k.strip()]
        for i, k in enumerate(keys):
            last = i == len(keys) - 1
            if i:
                out.append('; ')
            b, short = self._work(k)
            tail = [': ', *post] if post and last else []
            if short:
                out += [short, *tail]
            elif not b:
                out += [['missing', [f'[{k}]'], 'Not in the bibliography'], *tail]
            elif textual:
                out += [['cite', [f"{b['name']} ({b['year']}"], b['title'] or None], *tail, ')']
            else:
                out += [['cite', [f"{b['name']} {b['year']}"], b['title'] or None], *tail]
        return out

    def _note(self, runs_or_nodes, ready=False):
        self.notes.append(None)
        n = len(self.notes)
        self.notes[n - 1] = [{'kind': 'p', 'runs': runs_or_nodes}] if ready else self.blocks(runs_or_nodes, 'p', True)
        return ['fn', n]

    def _opts(self, opts, in_note):
        """[post] or [pre][post], as biblatex reads them."""
        r = [self.runs(o, in_note) for o in opts]
        return (r[0] or None, r[1] or None) if len(r) > 1 else (None, r[0] if r else None)

    def command(self, c, in_note=False):
        n, a = c.name, c.args
        run = lambda x: self.runs(x, in_note)  # noqa: E731
        if n in SILENT:
            return []
        if n in SYMBOLS and not a:
            return [SYMBOLS[n]]
        if n == '\\':
            return [['br']]
        if n in WORKS:
            return [['em', [WORKS[n]], None]]
        if n == 'footnote' and a:
            return [' (', *run(a[0]), ')'] if in_note else [self._note(a[0])]
        if n in STYLES and a:
            return [[STYLES[n], run(a[0]), None]]
        if n == 'textcolor' and len(a) == 2:
            return [['diff' if plain(a[0]) == 'red' else '', run(a[1]), None]]
        if n in ('texttt', 'textsc') and a:
            return run(a[0])
        if n in ('se', 'saneng', 'sepl', 'sed', 'sanengdev') and len(a) == 2:
            skt = ['dev' if n in ('sed', 'sanengdev') else 'em', run(a[0]), None]
            return [*run(a[1]), 's' if n == 'sepl' else '', ' (', skt, ')']
        if n == 'seEngOnly' and len(a) == 2:
            return run(a[1])
        if n in ('gls', 'Gls', 'glspl', 'Glspl', 'egls') and a:
            key = unicodedata.normalize('NFC', plain(a[0]))
            r = self._name(key, n.lower() == 'glspl', n[0] == 'G')
            return [r, ' (', ['em', [key], None], ')'] if n == 'egls' else [r]
        if n in EDITIONS and len(a) == 2:
            ref = self.cite(EDITIONS[n], None, run(a[1]))
            who = {'Cakra': 'Cakrapāṇidatta on ', 'Dalhana': 'Ḍalhaṇa on '}.get(n, '')
            return [who, *run(a[0]), ', ', *ref] if n == 'SuComma' else [who, *run(a[0]), ' (', *ref, ')']
        if n in ('gvdb', 'gvdbt') and a:
            return self.cite('gvdb', None, run(a[0]), n == 'gvdbt')
        if n in _CITES and a:
            key, (pre, post) = plain(a[0]), self._opts(c.opts, in_note)
            if n in ('citeauthor', 'citeyear', 'citetitle'):
                b = self.bib.get(key)
                return [b[{'citeauthor': 'name', 'citeyear': 'year', 'citetitle': 'title'}[n]]] if b else [f'[{key}]']
            r = self.cite(key, pre, post, n in ('citet', 'textcite'))
        elif n in _VOLCITES and len(a) == 2:
            pages = run(c.opts[0])
            r = self.cite(plain(a[1]), run(c.opts[1]) if len(c.opts) > 1 else None, [*run(a[0]), *([', ', *pages] if pages else [])], n == 'tvolcite')
        elif n in _MULTICITES and a:
            r = []
            for key, opts in zip(a, c.opts):
                pre, post = self._opts(opts, in_note)
                r += [*(['; '] if r else []), *self.cite(plain(key), pre, post, n == 'textcites')]
        elif n == 'q' and a:
            return [['query', ['[', *run(a[0]), ']'], 'A query in the margin of the PDF']]
        elif n in ('ref', 'pageref') and a:
            num = self.labels.get(plain(a[0]))
            return [['ref', [num[n == 'pageref']], 'The number in the PDF when it was last made']] if num and num[n == 'pageref'] else ['??']
        elif n == 'b' and a:
            return [unicodedata.normalize('NFC', plain(a[0]) + '\u0331')]
        elif n == 'href' and len(a) == 2:
            return run(a[1])
        elif n == 'url' and a:
            return [plain(a[0])]
        elif n == 'includegraphics':
            return [['muted', ['[picture: see the PDF]'], None]]
        else:
            self.unknown.add('\\' + n)
            return [r for x in a for r in run(x)]
        if n.startswith(('foot', 'fvol')):
            return [' (', *r, ')'] if in_note else [self._note([*r, '.'], True)]
        return ['(', *r, ')'] if n in ('citep', 'parencite', 'pvolcite', 'parencites') else r


# ------------------------------------------------------------------ a chapter

HEADINGS = {'section', 'subsection', 'subsubsection', 'paragraph'}


def read_items(tex: str) -> list:
    """The items of the translation: [{'label', 'keys', 'line', 'headings': [nodes], 'body': [nodes]}]."""
    text, lines = strip_comments(tex)
    tree = Reader(text).nodes()
    items, headings = [], []

    def has_items(nodes):
        return any((isinstance(n, Cmd) and n.name == 'item' and n.opts) or (isinstance(n, Env) and n.name in THROUGH and has_items(n.body))
                   for n in nodes)

    def walk(nodes):
        for n in nodes:
            if isinstance(n, Cmd) and n.name == 'item':
                label = plain(n.opts[0]) if n.opts else ''
                items.append({'label': label, 'keys': label_keys(label), 'line': lines[n.pos], 'headings': list(headings), 'body': []})
                headings.clear()
            elif isinstance(n, Cmd) and n.name in HEADINGS and n.args:
                headings.append(n.args[0])
            elif isinstance(n, Env) and n.name in THROUGH and has_items(n.body):
                walk(n.body)
            elif items:
                items[-1]['body'].append(n)

    def lists(nodes):
        for n in nodes:
            if isinstance(n, Env):
                if n.name == 'translation':
                    walk(n.body)
                else:
                    lists(n.body)
    lists(tree)
    return items


_kept = {}        # the files as last read: {(kind, paths): (their times, the content)}


def _cached(kind, files, read):
    files = [f for f in files if f.is_file()]
    stamp = tuple((str(f), f.stat().st_mtime_ns) for f in files)
    if _kept.get(kind, (None,))[0] != stamp:
        _kept[kind] = (stamp, read(files))
    return _kept[kind][1]


def lookup(folder: Path, ids: list) -> dict:
    """The translation of the passages with these xml:ids:
    {'folder', 'passages': [{'id', 'state', 'file', 'items': [{'label', 'line', 'headings', 'blocks', 'notes'}]}], 'unknown'}.
    An item that stands for several of the passages is given once, with the first. state: 'ok', 'empty' (the number is in the
    file, but nothing is written there), 'none' (no such number), 'no-file', 'not-in-trial'."""
    gloss = _cached('gloss', sorted(folder.glob('*.glstex')), read_glossary)
    bibs = [f for f in sorted(folder.glob('*.bib'))]
    bib = _cached('bib', bibs, lambda fs: {k: v for f in fs for k, v in read_bibliography(f).items()})
    labels = _cached('labels', [*sorted(folder.glob('*.aux')), *sorted((folder / 'chapters').glob('*.aux'))], read_labels)
    out, unknown, given = [], set(), set()
    for pid in ids:
        p = {'id': pid, 'state': 'none', 'file': None, 'items': []}
        out.append(p)
        m = ID_RE.match(pid)
        if not m:
            continue
        ch = (int(m[1]), int(m[2]))
        if ch not in TRIAL_CHAPTERS:
            p['state'] = 'not-in-trial'
            continue
        f = chapter_file(folder, *ch)
        if not f.is_file():
            p['state'] = 'no-file'
            continue
        p['file'] = f.name
        key = parse_key(m[3])
        items = _cached('chapter', [f], lambda fs: read_items(fs[0].read_text(encoding='utf-8', errors='replace')))
        found = [(n, it) for n, it in enumerate(items) if key and any(same_passage(key, k) for k in it['keys'])]
        for n, it in found:
            if (ch, n) in given:
                p['state'] = 'ok'
                continue
            given.add((ch, n))
            w = Writer(gloss, bib, labels, unknown)
            blocks = w.blocks(it['body'])
            shown = any(not (isinstance(r, list) and r[0] == 'query') for b in blocks for r in b['runs'])
            p['state'] = 'ok' if shown or p['state'] == 'ok' else 'empty'
            p['items'].append({'label': typeset(it['label']), 'line': it['line'], 'blocks': blocks, 'notes': w.notes,
                               'headings': [Writer(gloss, bib, labels, unknown).runs(h) for h in it['headings']]})
    return {'folder': str(folder), 'passages': out, 'unknown': sorted(unknown)}

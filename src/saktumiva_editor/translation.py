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

# The chapters whose numbers have been compared with those of the edition. In others the wrong passage could be shown, and
# the window says so. Which chapters are shown is decided by the stars in _data/sthanas.yml (see `starred`); in a project
# without that file, only these are.
CHECKED = {*((1, a) for a in (1, 6, 13, 14, 16)), (2, 1), *((3, a) for a in (1, 2, 3, 4, 9)), (4, 4), (4, 5),
           *((5, a) for a in range(1, 9)), (6, 64)}

# The translation has these two chapters in the order of the Nepalese manuscripts, the edition numbers them as the
# vulgate does: SS.5.6 is in the file  translation 5-07.tex.
FILES = {(5, 6): (5, 7), (5, 7): (5, 6)}

# Labels that do not mean the passage with the same number: {chapter of the edition: {label: passages}}. In 1.6, 1.16
# and 6.64 the translation has the numbers printed in the text of the edition (||15||), not those of the xml:ids. A
# table is used only as long as all its labels are in the file, so that it lapses if the translation is renumbered.
_PRINTED = {
    (1, 6): '1 3 4 5 6 7 8 9 9.add 10 11 12 13 14 15 16 17 19 20 37',
    (1, 16): '1 3 4 5 6 7 8 9 10 15 16 17 18 19 20 22,23 26.0 25 27 28 29 30 31',
    (6, 64): '1 1.add 3cd 5 6 7 8 9 10 11a 11c 11e 13a,13cd 12ab 16a 16c 16e 16g 16i 16k 16m 17ab 18cd 19a 20a 21b,28 29 30 '
             '25ab 25cd 27.add2 27.add4 31ab 31.add2 31.add4 31.add6 31.add8 31.add10 32 33 34 35 36 37ab 39cd 39.add1 '
             '39.add3 39.add5 39.add7 39.add9 39.add12 41.add1 41.add3 41.add6 44cd 41cd 42b 45.add 46.add1 46.add3 '
             '46.add5 46.add8 46.add10 46.add12 46.add14 48 48.add,47cd 50 51b 52b 53b 54b 55a 55c 55cd 56b 57 58 59 60 '
             '61 62 63 64 65 66 67 68 69 70 72ab 71 72cd 73 75cd 74 75ab 76 77 78 79 80 82ab 81 82cd 83 84 84.add',
}
_OTHER = {
    (1, 1): {'2': '3', '3': '4', '4': '4b'},
    (1, 13): {'2': '3', '3': '4', '4': '5', '5': '5.1', '23': '22.1, 22b', '24': '23', '25': '23.1', '26': '24'},
    (1, 14): {'36a': '37ab'},
    (3, 4): {'31': '31.1--2'},
    (5, 2): {'5': '5a', **{c: '5' + c.lower() for c in 'BCDEFGH'}},
    (5, 3): {'5': ', '.join(f'5.{n}' for n in range(1, 15)), '3.40cd--3.43ab': '40cd--43ab'},
}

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


def starred(root: Path) -> set:
    """The chapters starred for the website in the project's _data/sthanas.yml: {(1, 1), (1, 2), ...}. The lines read are

        - code: 1
          starred: [1, 2, 6]

    Without that file: CHECKED."""
    try:
        text = (root / '_data' / 'sthanas.yml').read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return CHECKED
    text = re.sub(r'(^|\s)#.*', r'\1', text)
    out, codes = set(), False
    for entry in re.split(r'^(?=-\s)', text, flags=re.M):
        code = re.search(r'^[-\s]\s*code:\s*["\']?(\d+)', entry, re.M)
        stars = re.search(r'^[-\s]\s*starred:\s*(\[[^\]:]*\]|(?:\n\s+-\s*\d+[ \t]*)+)', entry, re.M)
        codes = codes or bool(code)
        if code and stars:
            out |= {(int(code[1]), int(a)) for a in re.findall(r'\d+', stars[1])}
    return out if codes else CHECKED


def chapter_file(folder: Path, sthana: int, adhyaya: int) -> Path:
    """The file with the translation of this chapter of the edition."""
    sthana, adhyaya = FILES.get((sthana, adhyaya), (sthana, adhyaya))
    return folder / 'chapters' / f'translation {sthana}-{adhyaya:02d}.tex'


# ------------------------------------------------------------------ passage numbers

_KEY = re.compile(r'(\d+)((?:\.[A-Za-z0-9]+)*)([a-z]*)$')


def parse_key(s: str):
    """'10.add2' -> (10, '.add2', ''); '40abc' -> (40, '', 'abc'). None if it is not a passage number."""
    m = _KEY.match(_plain_key(s))
    return (int(m[1]), m[2], m[3]) if m else None


def _plain_key(s: str) -> str:
    """The ways of writing the same number: 34.add-1, 125 add 1, 28-verse-2, 43CD."""
    s = re.sub(r'(?<=\d)\s*[.\s-]\s*(add|verse)s?(?:\s*-\s*|\s+)?(?=\d|$|\W)', r'.\1', s.strip())
    return re.sub(r'(?<=\d)[A-F]+$', lambda m: m[0].lower(), s)


def label_keys(label: str) -> list:
    """The passages an item's label stands for: '40d--41abc' -> [(40, '', 'def'), (41, '', 'abc')]."""
    out = []
    label = re.sub(r'(\d+),?\s*verses\s+([\d,\s-]+)$',         # 28, verses 1, 2
                   lambda m: ','.join(f'{m[1]}.verse{v.strip()}' for v in m[2].split(',')), _plain_key(re.sub(r'(?<=\d),? verses (?=\d)', ', verses ', label)))
    label = re.sub(r'(\d[a-f]+)(\d+[a-f]*)$', r'\1-\2', re.sub(r'(add|verse)-(?=\d)', r'\1', label))   # 71cd72; 21.add-1
    for part in re.split(r'\s*(?:,|\\?&)\s*', label):
        part = re.sub(r'\s+(add|verse)s?\s*', r'.\1', part)
        ends = [e.strip() for e in re.split(r'\s*(?:-{1,3}|–|—)\s*', part)]
        a = parse_key(ends[0])
        if not a or len(ends) > 2:
            continue
        if len(ends) == 1:
            out.append(a)
            continue
        end = ends[1]
        m = re.match(r'(\.(?:[a-z]*))(\d+)$', a[1])
        if m and (n := re.match(r'(?:[a-z]*)(\d+)$', end)) and (end[0].isalpha() or int(n[1]) < a[0]):         # 10.add2--3, 10.add2--add3, 35.1--4
            out += [(a[0], f'{m[1]}{i}', '') for i in range(int(m[2]), min(int(n[1]), int(m[2]) + 200) + 1)]
            continue
        if re.fullmatch('[a-f]+', end):                              # 14c–f
            letters = ''.join(c for c in 'abcdef' if a[2][:1] <= c <= end[-1])
            out.append((a[0], a[1], letters or a[2] + end))           # 16cd--ab, which the edition has in that order
            continue
        b = parse_key(end)
        if b and b[0] == a[0] and b[1] and not a[1]:                  # 60--60.1
            out += [a, b]
            continue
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
            if a[0] < i < b[0]:
                out.append((i, '*', ''))                              # 23--26 also holds 25.1
    return out


def same_passage(a, b) -> bool:
    """Whether two passage numbers are the same or overlap: 40 and 40abc do, 40ab and 40cd do not."""
    return a[0] == b[0] and (a[1] == b[1] or (b[1] == '*' and bool(a[1]))) and (not a[2] or not b[2] or bool(set(a[2]) & set(b[2])))


def items_for(passage: str, items: list) -> list:
    """The places in the list of the items that translate the passage ('3', '10.add2', '28-verse-1')."""
    keys = label_keys(passage)

    def having(keys):
        return [n for n, it in enumerate(items) if any(same_passage(k, i) for k in keys for i in it['keys'])]
    found = having(keys)
    if not found and len(keys) == 1:
        n, rest, letters = keys[0]
        if m := re.fullmatch(r'\.add(\d+)', rest):                    # 34.add-1 may be called 34.1
            found = having([(n, f'.{m[1]}', letters)])
        elif rest.startswith('.verse') and not any(k[0] == n and k[1].startswith('.verse') for it in items for k in it['keys']):
            found = having([(n, '', '')])                             # 27-verse may be called 27
    # beside an item with just this number, 26 or 26a, another such as 26a or 26 is another passage; a range is not
    if any(items[n]['keys'] == keys for n in found):
        found = [n for n in found if items[n]['keys'] == keys or len(items[n]['keys']) > 1]
    return found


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
_VOLMULTICITES = {'volcites'}
ARGS = {
    'item': (1, 0), 'footnote': (1, 1), 'emph': (0, 1), 'enquote': (0, 1), 'textit': (0, 1), 'textbf': (0, 1), 'texttt': (0, 1),
    'textsuperscript': (0, 1), 'textsc': (0, 1), 'dev': (0, 1), 'skt': (0, 1), 'textcolor': (0, 2), 'diff': (0, 1),
    'se': (0, 2), 'saneng': (0, 2), 'sed': (0, 2), 'sanengdev': (0, 2), 'sepl': (0, 2), 'sse': (0, 2), 'seEngOnly': (0, 2),
    'gls': (0, 1), 'Gls': (0, 1), 'glspl': (0, 1), 'Glspl': (0, 1), 'egls': (0, 1),
    'Su': (0, 2), 'SuComma': (0, 2), 'Ca': (0, 2), 'As': (0, 2), 'Ah': (0, 2), 'Ka': (0, 2), 'Cakra': (0, 2), 'Dalhana': (0, 2),
    'gvdb': (0, 1), 'gvdbt': (0, 1), 'q': (0, 1), 'label': (0, 1), 'ref': (0, 1), 'pageref': (0, 1), 'marginpar': (0, 1),
    'ssaneng': (0, 2), 'sskt': (0, 2), 'Cs': (0, 2), 'MS': (0, 1), 'MScite': (1, 1), 'MSsilent': (0, 1), 'glsplural': (0, 1),
    'caption': (1, 1), 'index': (1, 1), 'section': (1, 1), 'subsection': (1, 1), 'subsubsection': (1, 1), 'paragraph': (1, 1),
    'href': (0, 2), 'url': (0, 1), 'includegraphics': (1, 1), 'vspace': (0, 1), 'hspace': (0, 1), 'b': (0, 1),
    **{c: (2, 1) for c in _CITES},
}


ACCENTS = {"'": '\u0301', 'b': '\u0331', 'd': '\u0323', '=': '\u0304'}
_DEFINITIONS = re.compile(r'\\(?:re)?newcommand\*?\s*(?:\{\\\w+\}|\\\w+)\s*(?:\[[^\]]*\]\s*)*(?=\{)|\\newenvironment\s*\{\w+\}\s*(?=\{)|'
                          r'\\let\s*\\\w+\s*=?\s*\\\w+')


def blank_definitions(text: str) -> str:
    """The text with the definitions of commands overwritten by spaces, so that every character keeps its place."""
    out, i = [], 0
    for m in _DEFINITIONS.finditer(text):
        if m.start() < i:
            continue
        end = m.end()
        for _ in range(2 if m[0].startswith('\\newenv') else 0 if m[0].startswith('\\let') else 1):
            end = re.compile(r'\s*').match(text, end).end()
            if text[end:end + 1] == '{':
                end = _braced(text, end)[1]
        out += [text[i:m.start()], ' ' * (end - m.start())]
        i = end
    return ''.join(out) + text[i:]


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
        if not word and cmd.name in ACCENTS:               # \={a} or \=a
            a = self._group('{')
            if a is None:
                a, self.i = [self.s[self.i:self.i + 1]], self.i + 1
            cmd.args.append(a)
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
        if cmd.name in _VOLMULTICITES:                     # \\volcites{volume}[pages]{key}{volume}[pages]{key}
            while (vol := self._group('{')) is not None:
                pages = self._group('[')
                cmd.args.append(self._group('{') or [])
                cmd.opts.append([vol, pages or []])
            return cmd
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
        if cmd.name in ACCENTS and not cmd.args:           # an accent on the next letter: \b n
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
    name = name.replace('ı\u0304', 'ī')
    name = re.sub(r"\\([db='^\"])\s*(?:\{\s*)?\\?([A-Za-z])", lambda m: unicodedata.normalize('NFC', m[2] + _BIB_ACCENTS[m[1]]), name.strip())
    if ',' in name:
        name = name.split(',')[0]
    elif m := re.search(r'\{([^{}]*)\}\W*$', name):                     # K. {Kunhan Raja}
        name = m[1]
    else:
        name = name.split()[-1] if name.split() else ''
    return re.sub(r'[{}]', '', name).strip()


_BIB_ACCENTS = {'d': '\u0323', 'b': '\u0331', '=': '\u0304', "'": '\u0301', '^': '\u0302', '"': '\u0308'}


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
           'textbullet': '•', 'CE': 'CE', 'BCE': 'BCE', 'leftrightarrow': '↔', 'rightarrow': '→', 'leftarrow': '←', 'times': '×', 'P': '¶', 'textasciitilde': '~',
           ' ': ' ', '\n': ' ', ',': '\u2009', ';': '\u2009', '&': '&', '%': '%', '#': '#', '$': '$', '_': '_', '{': '{', '}': '}',
           '-': '', '/': '', '@': '', '!': ''}
WORKS = {'SS': 'Suśrutasaṃhitā', 'AS': 'Aṣṭāṅgasaṅgraha', 'AH': 'Aṣṭāṅgahṛdayasaṃhitā', 'AHS': 'Aṣṭāṅgahṛdayasaṃhitā',
         'PYS': 'Pātañjalayogaśāstra', 'CS': 'Carakasaṃhitā', 'Utt': 'Uttaratantra'}
EDITIONS = {'Su': 'vulgate', 'SuComma': 'vulgate', 'Ca': 'cara-trikamji3', 'Cs': 'cara-trikamji3', 'As': 'atha-1980', 'Ah': 'kunt-1939', 'Ka': 'hema-1938',
            'Cakra': 'acar-1939', 'Dalhana': 'vulgate'}
STYLES = {'emph': 'em', 'textit': 'em', 'skt': 'em', 'textbf': 'b', 'diff': 'diff', 'dev': 'dev', 'textsuperscript': 'sup'}
SILENT = {'sse', 'ssaneng', 'sskt', 'MSsilent', 'nocite', 'strut', 'uncertain', 'index', 'label', 'marginpar', 'vspace', 'hspace', 'bigskip', 'medskip', 'smallskip', 'newpage', 'clearpage', 'noindent',
          'raggedright', 'centering', 'small', 'footnotesize', 'normalsize', 'protect', 'relax', 'gottohere', 'rm', 'tt', 'em', 'it',
          'mdseries', 'normalfont', 'sloppy', 'item'}
QUOTES = {'quote', 'quotation', 'quoting', 'verse', 'sloka'}
LISTS = {'itemize', 'enumerate', 'description'}
THROUGH = {'center', 'em', 'tt', 'it', 'prose', 'bhavanti', 'small', 'raggedright', 'multicols', 'sanskrit'}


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
                        walk(n.body[1:] if n.name == 'multicols' and n.body and isinstance(n.body[0], Group) else n.body)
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
                    elif n.name == 'longtable':
                        out.extend(self._rows(n.body, in_note))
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

    def _rows(self, nodes, in_note):
        """A table that is part of the text: each row as a line, its cells joined by dashes."""
        heads = [i for i, n in enumerate(nodes) if isinstance(n, Cmd) and n.name in ('endfirsthead', 'endhead', 'endfoot', 'endlastfoot')]
        nodes = nodes[heads[-1] + 1:] if heads else nodes[next((i + 1 for i, n in enumerate(nodes) if isinstance(n, Group)), 0):]
        joined = []                                                   # the reader ends a string at every ]
        for n in nodes:
            if isinstance(n, str) and joined and isinstance(joined[-1], str):
                joined[-1] += n
            else:
                joined.append(n)
        nodes, rows = joined, [[[]]]
        for i, n in enumerate(nodes):
            if isinstance(n, Cmd) and n.name == '\\':
                rows.append([[]])
            elif isinstance(n, str):
                if i and isinstance(nodes[i - 1], Cmd) and nodes[i - 1].name == '\\':
                    n = re.sub(r'^\s*\[[^\]]*\]', '', n)              # \\\\[2ex]
                first, *more = n.split('&')
                rows[-1][-1].append(first)
                rows[-1] += [[x] for x in more]
            elif not (isinstance(n, Cmd) and n.name in ('caption', 'toprule', 'midrule', 'bottomrule', 'hline')):
                rows[-1][-1].append(n)
        out = []
        for row in rows:
            runs = []
            for cell in row:
                r = self._trim({'runs': self.runs(cell, in_note)})['runs']
                if r and runs:
                    self._add(runs, ' ' if isinstance(runs[-1], str) and runs[-1].endswith(':') else ' — ')
                for x in r:
                    self._add(runs, x)
            if runs:
                out.append({'kind': 'li', 'runs': runs})
        return out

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
        if n == 'enquote' and a:
            return ['“', *run(a[0]), '”']
        if n in STYLES and a:
            return [[STYLES[n], run(a[0]), None]]
        if n == 'textcolor' and len(a) == 2:
            return [['diff' if plain(a[0]) == 'red' else '', run(a[1]), None]]
        if n in ('texttt', 'textsc', 'MS', 'MScite', 'textgreek', 'textbengali', 'texttamil') and a:
            return run(a[0])
        if n in ('se', 'saneng', 'sepl', 'sed', 'sanengdev') and len(a) == 2:
            skt = ['dev' if n in ('sed', 'sanengdev') else 'em', run(a[0]), None]
            return [*run(a[1]), 's' if n == 'sepl' else '', ' (', skt, ')']
        if n == 'seEngOnly' and len(a) == 2:
            return run(a[1])
        if n in ('gls', 'Gls', 'glspl', 'Glspl', 'glsplural', 'egls') and a:
            key = unicodedata.normalize('NFC', plain(a[0]))
            r = self._name(key, n.lower() in ('glspl', 'glsplural'), n[0] == 'G')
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
        elif n == 'volcites' and a:
            r = []
            for key, (vol, pages) in zip(a, c.opts):
                where = [*run(vol), *([', '] if vol and pages else []), *run(pages)]
                r += [*(['; '] if r else []), *self.cite(plain(key), None, where)]
        elif n == 'frac' and len(a) == 2:
            return [f' {plain(a[0])}/{plain(a[1])}']
        elif n in ACCENTS and a:
            return [unicodedata.normalize('NFC', plain(a[0]) + ACCENTS[n])]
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
    text = blank_definitions(text)
    tree = Reader(text).nodes()
    items, headings = [], []

    def has_items(nodes):
        return any((isinstance(n, Cmd) and n.name == 'item' and n.opts) or (isinstance(n, Env) and n.name in THROUGH and has_items(n.body))
                   for n in nodes)

    def goes_on(nodes):
        """Whether a list or quotation in an item holds the next items of the translation: it was not closed before them."""
        here = [k[0] for k in items[-1]['keys']] if items else []
        for n in nodes:
            if isinstance(n, Cmd) and n.name == 'item':
                k = label_keys(plain(n.opts[0])) if n.opts else []
                return bool(k and here and here[-1] <= k[0][0] <= here[-1] + 9)
            if isinstance(n, Env) and goes_on(n.body):
                return True
        return False

    def walk(nodes):
        for n in nodes:
            if isinstance(n, Env) and n.name in QUOTES | LISTS and goes_on(n.body):
                walk(n.body)
            elif isinstance(n, Cmd) and n.name == 'item':
                label = plain(n.opts[0]) if n.opts else ''
                # 3.3.7--8 in chapter 3.3; a number with three parts has no other meaning
                number = re.sub(r'^[1-6]\.\d+\.(?=\d)', '', label)
                items.append({'label': label, 'number': number, 'keys': label_keys(number), 'line': lines[n.pos], 'headings': list(headings), 'body': []})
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


def renumber(items: list, chapter: tuple) -> list:
    """The same items, with the passages of the edition where the labels do not name them (see _PRINTED and _OTHER)."""
    table = _OTHER.get(chapter, {})
    if chapter in _PRINTED:
        ids = _PRINTED[chapter].split()
        table = {str(n): i for n, i in enumerate(ids, 1)}
    labels = {it['label'] for it in items}
    if chapter in _PRINTED:                                           # some labels stand for several: 6--8ab
        there = max((k[0] for it in items for k in it['keys']), default=0) == len(ids)
    else:
        there = set(table) <= labels
    if not table or not there:
        return items
    out = []
    for it in items:
        number = it['number']
        if chapter in _PRINTED:
            parts = [table[str(k[0])] for k in it['keys'] if str(k[0]) in table and k[1] != '*']
            number = ', '.join(dict.fromkeys(parts)) or number
        else:
            number = table.get(it['label'], number)
        out.append({**it, 'number': number, 'keys': label_keys(number)})
    return out


_kept = {}        # the files as last read: {(kind, paths): (their times, the content)}


def _cached(kind, files, read):
    files = [f for f in files if f.is_file()]
    stamp = tuple((str(f), f.stat().st_mtime_ns) for f in files)
    if _kept.get(kind, (None,))[0] != stamp:
        _kept[kind] = (stamp, read(files))
    return _kept[kind][1]


def lookup(folder: Path, ids: list, chapters=None) -> dict:
    """The translation of the passages with these xml:ids:
    {'folder', 'passages': [{'id', 'state', 'file', 'checked', 'items': [{'label', 'line', 'headings', 'blocks', 'notes'}]}], 'unknown'}.
    An item that stands for several of the passages is given once, with the first. state: 'ok', 'empty' (the number is in the
    file, but nothing is written there), 'none' (no such number), 'no-file', 'not-starred' (not one of `chapters`, if
    these are given). checked: whether the chapter's numbers have been compared with the edition's."""
    gloss = _cached('gloss', sorted(folder.glob('*.glstex')), read_glossary)
    bibs = [f for f in sorted(folder.glob('*.bib'))]
    bib = _cached('bib', bibs, lambda fs: {k: v for f in fs for k, v in read_bibliography(f).items()})
    labels = _cached('labels', [*sorted(folder.glob('*.aux')), *sorted((folder / 'chapters').glob('*.aux'))], read_labels)
    out, unknown, given = [], set(), set()
    for pid in ids:
        p = {'id': pid, 'state': 'none', 'file': None, 'checked': True, 'items': []}
        out.append(p)
        m = ID_RE.match(pid)
        if not m:
            continue
        ch = (int(m[1]), int(m[2]))
        p['checked'] = ch in CHECKED
        if chapters is not None and ch not in chapters:
            p['state'] = 'not-starred'
            continue
        f = chapter_file(folder, *ch)
        if not f.is_file():
            p['state'] = 'no-file'
            continue
        p['file'] = f.name
        items = _cached('chapter', [f], lambda fs: renumber(read_items(fs[0].read_text(encoding='utf-8', errors='replace')), ch))
        for n in items_for(m[3], items):
            it = items[n]
            if (ch, n) in given:
                p['state'] = 'ok'
                continue
            given.add((ch, n))
            w = Writer(gloss, bib, labels, unknown)
            blocks = w.blocks(it['body'])
            shown = any(not (isinstance(r, list) and r[0] == 'query') for b in blocks for r in b['runs'])
            p['state'] = 'ok' if shown or p['state'] == 'ok' else 'empty'
            p['items'].append({'label': typeset(it['label']), 'number': typeset(it['number']), 'line': it['line'], 'blocks': blocks, 'notes': w.notes,
                               'headings': [Writer(gloss, bib, labels, unknown).runs(h) for h in it['headings']]})
    return {'folder': str(folder), 'passages': out, 'unknown': sorted(unknown)}

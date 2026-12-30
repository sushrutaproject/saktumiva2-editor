"""Monier-Williams, "A Sanskrit-English Dictionary" (1899), for looking up words of the text.

The text is the Cologne Digital Sanskrit Dictionaries' own (github.com/sanskrit-lexicon/csl-orig). It is licensed
CC BY-NC-SA 3.0, which does not go with the editor's GPL, so it is not part of the editor: the editor downloads it
from GitHub the first time a word is looked up (about 11 MB) and makes a small database of it among its own files
(paths.cache_dir()). After that no internet connection is needed.

Everything inside this module is in SLP1, the encoding of the source (one letter per sound: A = ā, K = kh, S = ś,
z = ṣ …), which is why the sandhi and the endings below can be written so simply. Words come in as IAST or
Devanagari, and entries go out in IAST.

The dictionary lists stems; a text has inflected words. candidates() undoes the common final sandhi and takes off
the common endings; whatever it proposes is offered only if the dictionary has it. It guesses, and it does not
divide compounds: the user selects the part of the compound that is wanted.
"""

import re
import sqlite3
import threading
import unicodedata
import urllib.error
import urllib.request
import uuid
import zlib
from contextlib import closing
from pathlib import Path

from . import __version__, paths, updates

SOURCE_URL = 'https://raw.githubusercontent.com/sanskrit-lexicon/csl-orig/HEAD/v02/mw/mw.txt'
DB_NAME = 'monier-williams-1.sqlite'      # another number when the layout of the database changes
MIN_RECORDS = 200_000                     # the dictionary has about 286,500: fewer is not the whole file
MAX_WORD = 200


# ------------------------------------------------------------------ transliteration

_IAST = {
    'a': 'a', 'ā': 'A', 'i': 'i', 'ī': 'I', 'u': 'u', 'ū': 'U', 'ṛ': 'f', 'ṝ': 'F', 'ḷ': 'x', 'ḹ': 'X',
    'e': 'e', 'ai': 'E', 'o': 'o', 'au': 'O', 'ï': 'i', 'ü': 'u',
    'k': 'k', 'kh': 'K', 'g': 'g', 'gh': 'G', 'ṅ': 'N', 'c': 'c', 'ch': 'C', 'j': 'j', 'jh': 'J', 'ñ': 'Y',
    'ṭ': 'w', 'ṭh': 'W', 'ḍ': 'q', 'ḍh': 'Q', 'ṇ': 'R', 't': 't', 'th': 'T', 'd': 'd', 'dh': 'D', 'n': 'n',
    'p': 'p', 'ph': 'P', 'b': 'b', 'bh': 'B', 'm': 'm', 'y': 'y', 'r': 'r', 'l': 'l', 'v': 'v',
    'ś': 'S', 'ṣ': 'z', 's': 's', 'h': 'h', 'ḻ': '|', 'ṃ': 'M', 'ṁ': 'M', 'm̐': '~', 'ḥ': 'H', 'ẖ': 'H', 'ḫ': 'H',
    "'": "'", '’': "'",
}
_TO_IAST = {v: k for k, v in reversed(list(_IAST.items()))} | {'L': 'ḻ', "'": '’'}
_VOWELS = 'aAiIuUfFxXeEoO'
_ACCENT = {'/': '\u0301', '\\': '\u0300', '^': '\u0302'}

_DEVA_CONS = dict(zip('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ', 'kKgGNcCjJYwWqQRtTdDnpPbBmyrlvSzsh|'))
_DEVA_VOW = dict(zip('अआइईउऊऋॠऌॡएऐओऔ', _VOWELS))
_DEVA_SIGN = dict(zip('ािीुूृॄॢॣेैोौ', _VOWELS[1:]))
_DEVA_MARK = {'ं': 'M', 'ः': 'H', 'ँ': '~', 'ᳵ': 'H', 'ᳶ': 'H', 'ऽ': "'"}


def _deva_to_slp(s: str) -> str:
    out, bare = [], False          # bare: the last thing written is a consonant that still has its inherent a
    for ch in s:
        if ch in _DEVA_SIGN:
            out.append(_DEVA_SIGN[ch])
            bare = False
            continue
        if ch == '्':
            bare = False
            continue
        if bare:
            out.append('a')
        bare = ch in _DEVA_CONS
        out.append(_DEVA_CONS.get(ch) or _DEVA_VOW.get(ch) or _DEVA_MARK.get(ch) or ch)
    return ''.join(out) + ('a' if bare else '')


def to_slp(word: str) -> str:
    """IAST or Devanagari -> SLP1. What is not a letter of either (brackets, hyphens, digits …) is left out."""
    if re.search('[\u0900-\u097f]', word):
        s = _deva_to_slp(unicodedata.normalize('NFC', word))
        return re.sub(r"[^A-Za-z|~']", '', s)
    # Vedic accents are taken off the vowels; the marks that make a letter (ś, ṃ, ṛ, ñ …) stay
    s = unicodedata.normalize('NFD', word.lower())
    s = re.sub('(?<=[aeiou])([\u0304\u0323\u0325\u0308]*)[\u0300\u0301\u0302]', r'\1', s).replace('\u0325', '\u0323')
    s = re.sub('([rl][\u0323\u0304]*)[\u0300\u0301]', r'\1', s)
    s = unicodedata.normalize('NFC', s)
    out, i = [], 0
    while i < len(s):
        for n in (2, 1):
            if s[i:i + n] in _IAST and len(s[i:i + n]) == n:
                out.append(_IAST[s[i:i + n]])
                i += n
                break
        else:
            i += 1
    return ''.join(out)


def to_iast(s: str) -> str:
    """SLP1 with accents, as in the source -> IAST. Other characters (hyphens, ˚, √ …) stay."""
    return unicodedata.normalize('NFC', ''.join(_ACCENT.get(c) or _TO_IAST.get(c, c) for c in s))


_NASAL_OF = {c: n for n, group in {'N': 'kKgG', 'Y': 'cCjJ', 'R': 'wWqQ', 'n': 'tTdD', 'm': 'pPbB'}.items() for c in group}


def fold(s: str) -> str:
    """One spelling for spellings that mean the same: saṃgraha = saṅgraha, karmma = karma, tattva = tatva."""
    s = re.sub(r"['~]", lambda m: 'M' if m[0] == '~' else '', s)
    s = re.sub(r'[NYRnm](?=([kKgGcCjJwWqQtTdDpPbB]))', lambda m: 'M' if _NASAL_OF[m[1]] == m[0] else m[0], s)
    s = re.sub(r'(?<=r)([a-zA-Z])\1', r'\1', s)                          # karmma, sarvva
    s = re.sub(r'(?<=r)(kK|gG|cC|jJ|tT|dD|pP|bB|wW|qQ)', lambda m: m[0][1], s)   # arddha
    return re.sub(r'([tdjc])\1(?=[vyr])', r'\1', s)                      # tattva / tatva


# ------------------------------------------------------------------ from an inflected word to its stem

# Pronouns, and the commonest verb forms and numerals that no rule reaches
_PRONOUNS = {'tad', 'etad', 'yad', 'ka', 'idam', 'adas', 'mad', 'asmad', 'tvad', 'yuzmad'}
_IRREGULAR = {}
for _stem, _forms in {
    'tad': 'sa saH so sA tat tam tAm tena tayA tasmE tasyE tasmAt tasyAH tasya tasmin tasyAm tO te tAByAm tayoH tAn tAH tAni tEH tABiH teByaH tAByaH tezAm tAsAm tezu tAsu',
    'etad': 'eza ezaH ezA etat etam etAm etena etayA etasmE etasyE etasmAt etasyAH etasya etasmin etasyAm etO ete etAByAm etayoH etAn etAH etAni etEH etABiH eteByaH etAByaH etezAm etAsAm etezu etAsu',
    'yad': 'yaH yo yA yat yam yAm yena yayA yasmE yasyE yasmAt yasyAH yasya yasmin yasyAm yO ye yAByAm yayoH yAn yAH yAni yEH yABiH yeByaH yAByaH yezAm yAsAm yezu yAsu',
    'ka': 'kaH ko kA kam kAm kena kayA kasmE kasmAt kasya kasyAH kasmin kO ke kayoH kAn kAH kAni kEH keByaH kezAm kezu',
    'idam': 'ayam iyam imam imAm imO ime imAn imAH imAni anena anayA asmE asyE asmAt asyAH asya asmin asyAm AByAm anayoH eBiH ABiH eByaH AByaH ezAm AsAm ezu Asu',
    'adas': 'asO amum amUm amunA amuyA amuzmE amuzmAt amuzya amuzmin amI amUn amUH amUni amIBiH amIzAm amIzu',
    'mad': 'aham mAm mayA mahyam mat mama mayi me',
    'asmad': 'vayam asmAn asmABiH asmaByam asmat asmAkam asmAsu naH',
    'tvad': 'tvam tvAm tvayA tuByam tvat tava tvayi te',
    'yuzmad': 'yUyam yuzmAn yuzmABiH yuzmaByam yuzmat yuzmAkam yuzmAsu vaH',
    'as': 'asti santi asi asmi smaH sTa syAt syuH astu santu AsIt Asan Asa AsuH san sat santaH',
    'kf': 'karoti kurute kurvanti kurvate kuryAt kurvIta karotu kuru kurvantu akarot akurvan cakAra cakruH cakre karizyati kriyate kftvA kartum kurvan',
    'vac': 'uvAca UcuH ucyate ucyante uktvA vaktum vakzyAmi vakzyAmaH vakzyati vakzyate avocat',
    'ah': 'Aha AhuH',
    'gam': 'gacCati gacCet gacCanti gacCatu gatvA gantum jagAma jagmuH',
    'dfS': 'dfzwvA drazwum dadarSa dfSyate dfSyante',
    'grah': 'gfhItvA gfhRIyAt grahItum',
    'dA': 'dadyAt dadAti dattvA dAtum dIyate',
    'DA': 'daDAti hitvA DAtum DIyate daDyAt',
    'BU': 'babUva baBUva baBUvuH BUtvA Bavitum',
    'mahat': 'mahAn mahAntam mahAntaH mahAntO',
    'paTin': 'panTAH paTA paTaH paTi',
    'puMs': 'pumAn pumAMsam pumAMsaH puMsaH puMsAm puMsA puMsi',
    'ap': 'ApaH apaH apAm adBiH apsu adByaH',
    'dvi': 'dvO dve dvAByAm dvayoH', 'tri': 'trayaH trIn trIRi triBiH trayARAm trizu tisraH',
    'catur': 'catvAraH caturaH catvAri caturBiH caturRAm caturzu catasraH',
    'paYcan': 'paYca paYcaBiH paYcAnAm paYcasu', 'azwan': 'azwO azwa azwABiH azwAnAm azwasu',
    'zaz': 'zaw zaqBiH zaqByaH zaRRAm zawsu',
}.items():
    for _f in _forms.split():
        _IRREGULAR.setdefault(_f, []).append(_stem)

# (endings, what stands in their place in the stem), the likelier stems first
_ENDINGS = [
    ('aH am ena eRa Aya At asya e O AByAm ayoH AH An AnAm ARAm EH eByaH ezu Ani ARi A ezAm asmE asmAt asmin asyAm asyAH asyE', 'a'),
    ('A Am ayA AyE AyAH AyAm e AH ABiH AByaH AnAm ARAm Asu ayoH', 'A'),
    ('iH im inA iRA aye eH O ayaH In iBiH iByaH InAm IRAm izu yoH I Ini IRi iByAm yaH', 'i'),
    ('I inam iRam inA iRA ine iRe inaH iRaH ini iRi inO iRO inAm iRAm iBiH iByaH izu i', 'in'),
    ('I IH Im yA yE yAH yAm IBiH IByaH InAm IRAm Izu yO yaH i', 'I'),
    ('uH um unA uRA ave oH O avaH Un uBiH uByaH UnAm URAm uzu voH U Uni URi uByAm vaH', 'u'),
    ('UH Um vA vE vAH vAm UBiH UByaH UnAm Uzu vO vaH', 'U'),
    ('A Aram aram ArO arO rA re uH ari AraH araH FRAm FnAm fn Fn fBiH fByaH fzu roH aH', 'f'),
    ('A a Anam ARam AnO ARO AnaH ARaH anA aRA ane aRe anaH aRaH ani aRi anAm aRAm nA RA ne Re naH RaH ni Ri nAm RAm aBiH aByaH asu Ani ARi an YA Ye YaH Yi YAm YoH', 'an'),
    ('An antam antO antaH atA ate ataH ati atAm atoH adBiH adByaH atsu anti atI atIm atyA atyAH atyaH Antam AntaH at', 'at'),
    ('aH AH asam asO asaH asA ase asi asAm oBiH oByaH assu aHsu AMsi A', 'as'),
    ('iH izA ize izaH izi izAm irBiH irByaH iHzu IMzi', 'is'),
    ('uH uzA uze uzaH uzi uzAm urBiH urByaH uHzu UMzi', 'us'),
    ('AMsam AMsaH AMsO asA ase asaH asi asAm An IyAn', 'as'),
    ('A am O aH e i Am A BiH ByaH su zu', ''),                                          # consonant stems
]
_BY_ENDING = {}
for _rank, (_ends, _stem) in enumerate(_ENDINGS):
    for _e in _ends.split():
        _BY_ENDING.setdefault(_e, []).append((_rank, _stem))
_LONGEST = max(map(len, _BY_ENDING))

# Endings of the present system -> the third person singular that the dictionary quotes under the root
_VERB = [('anti', 'ati'), ('ante', 'ate'), ('asi', 'ati'), ('ase', 'ate'), ('Ami', 'ati'), ('AmaH', 'ati'), ('Amahe', 'ate'),
         ('atu', 'ati'), ('antu', 'ati'), ('atAm', 'ate'), ('antAm', 'ate'), ('et', 'ati'), ('eyuH', 'ati'), ('eta', 'ate'),
         ('eran', 'ate'), ('eyam', 'ati'), ('a', 'ati'), ('ataH', 'ati'), ('ate', 'ati'), ('ati', 'ate'), ('e', 'ate'),
         ('ayitvA', 'ayati'), ('ayitum', 'ayati'), ('ya', 'ayati'), ('ayizyati', 'ayati'), ('oti', 'oti'), ('uyAt', 'oti'), ('IyAt', 'Ati'), ('yAt', 'ti')]
_ROOT = ['yate', 'yante', 'yeta', 'yeran', 'yatAm', 'tvA', 'ya', 'tum', 'itvA', 'itum', 'tavyam', 'tavyaH', 'itavyaH', 'itavyam', 'itaH', 'itam', 'izyati', 'syati', 'zyati']
_PREVERBS = sorted(['ati', 'aDi', 'anu', 'anv', 'apa', 'api', 'apy', 'aBi', 'aBy', 'ava', 'A', 'ud', 'ut', 'un', 'upa', 'dus', 'dur', 'nis', 'nir', 'niz', 'ni', 'ny', 'parA', 'pari', 'pary', 'pra', 'prati', 'praty', 'vi', 'vy', 'sam', 'saM', 'su', 'aty', 'aDy'], key=len, reverse=True)
_PREVERB = {'anv': 'anu', 'apy': 'api', 'aBy': 'aBi', 'ut': 'ud', 'un': 'ud', 'ny': 'ni', 'pary': 'pari', 'praty': 'prati', 'vy': 'vi', 'saM': 'sam', 'aty': 'ati', 'aDy': 'aDi'}
# what a form quoted under a verb ends in, if it is a verb form and not some other word mentioned there
_FINITE = re.compile(r'(?:t[iueE]|t|tAm|nti|uH|us|tvA|tum|[a-zA-Z]{2}[aeO])$')
_NOT_VERBS = {'iti', 'iva', 'eva', 'api', 'atra', 'tatra', 'yatra', 'saha', 'vinA', 'tena', 'yena'}


def final_forms(w: str) -> list:
    """The word as it may have been before final sandhi, likeliest first: ``vAto`` -> ``vAtaH`` …"""
    out = [w]
    def add(*xs):
        out.extend(x for x in xs if x and x not in out)
    body, z = w[:-1], w[-1:]
    if z == 'o':
        add(body + 'aH')
    elif z in ('r', 'S', 'z', 's'):
        add(body + 'H', body + 'r')
    elif z == 'M':
        add(body + 'm')
    elif z in 'YRN' and body:
        add(body + 'n', body + 'm')
    elif z == 'n' and body:
        add(*([body] if body.endswith('n') else []), body + 't')
    elif z in 'djclq' and body:
        add(body + {'q': 'w', 'l': 'l'}.get(z, 't'))
        if z == 'c':
            add(body + 'H')
    elif z in 'gb':
        add(body + {'g': 'k', 'b': 'p'}[z])
    elif z in 'yv' and body:
        add(body + {'y': 'i', 'v': 'u'}[z], body + {'y': 'I', 'v': 'U'}[z])
        if w.endswith('Av'):
            add(w[:-2] + 'O')
    elif z == 'A':
        add(w + 'H')
    elif z == 'a':
        add(w + 'H', body + 'e')
    if len(w) > 2 and w.endswith('nn'):
        add(w[:-1])
    if z == 'm' and len(w) > 1:
        add(body + 'n')
    return out


def candidates(w: str) -> list:
    """[(cost, stem)] that the word may be a form of, the likelier first. Not yet checked against the dictionary."""
    found = {}
    def add(cost, stem):
        if len(stem) > 1 or stem in ('f',):
            found[stem] = min(cost, found.get(stem, 99))
    for i, v in enumerate(final_forms(w)):
        far = min(i, 3) * 0.2
        add(1 if i else 0, v)
        for stem in _IRREGULAR.get(v, ()):
            add(-1 if stem in _PRONOUNS else 0.5, stem)
        for n in range(1, min(_LONGEST, len(v) - 1) + 1):
            for rank, stem in _BY_ENDING.get(v[-n:], ()):
                base = v[:-n]
                # a longer ending says more than a short one (-asya: a stem in -a), so it counts as likelier
                add(3 + far + rank * 0.05 - n * 0.4, base + stem)
                if stem == '' and base:       # vAcaH -> vAc, diSaH -> diS; vAgBiH -> vAc is left to the user
                    add(5 + far, base)
    return sorted((c, s) for s, c in found.items())


def verb_forms(w: str) -> list:
    """Third persons singular (as the dictionary quotes them) that the verb form may belong to."""
    out = []
    for v in final_forms(w):
        out.append(v)
        for end, third in _VERB:
            if v.endswith(end) and len(v) > len(end) + 1:
                out.append(v[:-len(end)] + third)
    return list(dict.fromkeys(out))


def bare_roots(w: str) -> list:
    out = []
    for v in final_forms(w):
        out += [v[:-len(e)] for e in _ROOT if v.endswith(e) and len(v) > len(e) + 1]
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ the source file

_HEAD = re.compile(r'<L>([^<]*)<pc>([^<]*)<k1>([^<]*)<k2>([^<\n]*)(?:<h>([^<]*))?(?:<e>([^<\n]*))?')
_TAG = re.compile(r'<(/?)([A-Za-z][A-Za-z0-9]*)(\s[^<>]*)?(/?)>')
# the elements that are shown in a style of their own; the text of any other element is simply shown
_STYLED = {'s', 's1', 'lex', 'ab', 'ls', 'hom', 'gk', 'etym', 'i', 'bot', 'bio', 'lang'}


def runs(body: str) -> list:
    """The text of a record as [[class, text], …], which the page shows without interpreting any markup in it.
    'br' begins a new line. Sanskrit ('s') is turned into IAST; corrected words are given as corrected."""
    body = re.sub(r'<old>.*?</old>', '', body, flags=re.DOTALL)
    body = re.sub(r'<div n="[^"]*"/>|<br\s*/>', '\0', re.sub(r'\s*\n\s*', ' ', body.replace('¦', '')))
    out, stack, pos = [], [], 0

    def text(t):
        cls = next((x for x in reversed(stack) if x in _STYLED), '')
        for k, part in enumerate(t.split('\0')):
            if k:
                out.append(['br', ''])
            part = to_iast(part) if cls == 's' else part
            if part and out and out[-1][0] == cls:
                out[-1][1] += part
            elif part:
                out.append([cls, part])
    for m in _TAG.finditer(body):
        text(body[pos:m.start()])
        pos = m.end()
        if m[4]:
            continue                                            # <info …/>, <srs/>, <pb …/>
        if not m[1]:
            stack.append(m[2])
        elif m[2] in stack:
            del stack[len(stack) - 1 - stack[::-1].index(m[2]):]
    text(body[pos:])
    while out and out[0][0] in ('', 'br') and not out[0][1].strip():
        out.pop(0)
    for r in out:
        r[1] = re.sub(r' {2,}', ' ', r[1])
    if out:
        out[0][1] = out[0][1].lstrip()
        out[-1][1] = out[-1][1].rstrip()
    return out


def quoted_forms(key: str, body: str) -> set:
    """The forms quoted under a verb (gacCati, jagAma … under gam), by which such a form leads to its root."""
    if not re.search(r'<ab>(?:cl|P|Ā|Caus|Pass|pf|Intens|Desid)\.</ab>', body):
        return set()
    prefix = ''
    m = re.match(r'\s*(?:<hom>[^<]*</hom>\s*)?<s>([^<]*)√', body)
    if m:
        prefix = re.sub(r'[^A-Za-z]', '', m[1])
    out = set()
    for s in re.findall(r'<s>([^<]*)</s>', body.replace('<srs/>', '')):
        s = re.sub(r'[/\\^]', '', s)
        if re.fullmatch(r'-?[A-Za-z]{3,}', s):
            if s.startswith('-'):
                if prefix:
                    out.add(prefix + s[1:])
            elif not prefix and s != key and _FINITE.search(s) and s not in _NOT_VERBS:
                out.add(s)
    return out


def _build(source, target: Path, progress=lambda n: None):
    """Reads the source text (an iterable of lines) into a new database."""
    with closing(sqlite3.connect(target)) as db:
        db.executescript('''
            PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;
            CREATE TABLE entry (key TEXT PRIMARY KEY, fold TEXT, records INTEGER, body BLOB) WITHOUT ROWID;
            CREATE TABLE form (form TEXT, key TEXT, PRIMARY KEY (form, key)) WITHOUT ROWID;''')
        entries, forms, n, cur = {}, set(), 0, None
        for line in source:
            if line.startswith('<L>'):
                cur = [line.rstrip('\n')]
            elif line.startswith('<LEND>') and cur:
                m = _HEAD.match(cur[0])
                if m:
                    entries.setdefault(m[3], []).append('\n'.join(cur))
                    forms.update((fold(f), m[3]) for f in quoted_forms(m[3], '\n'.join(cur[1:])))
                    n += 1
                    if n % 5000 == 0:
                        progress(n)
                cur = None
            elif cur:
                cur.append(line.rstrip('\n'))
        if n < MIN_RECORDS:
            raise ValueError(f'the file is not complete: it has only {n} entries')
        db.executemany('INSERT INTO entry VALUES (?, ?, ?, ?)',
                       ((k, fold(k), len(v), zlib.compress('\n\n'.join(v).encode('utf-8'))) for k, v in sorted(entries.items())))
        db.executemany('INSERT INTO form VALUES (?, ?)', sorted(forms))
        db.execute('CREATE INDEX entry_fold ON entry (fold)')
        db.commit()


# ------------------------------------------------------------------ download, once

_lock = threading.Lock()
_job = {'state': 'none'}       # none | downloading (done, total) | indexing | error (error)


def db_path() -> Path:
    return paths.cache_dir() / 'dictionaries' / DB_NAME


def status() -> dict:
    if db_path().is_file():
        return {'state': 'ready'}
    with _lock:
        return dict(_job)


def install() -> dict:
    """Starts the download unless the dictionary is there or on its way; status() tells how it goes."""
    global _job
    if db_path().is_file():
        return {'state': 'ready'}
    with _lock:
        if _job['state'] not in ('downloading', 'indexing'):
            _job = {'state': 'downloading', 'done': 0, 'total': 0}
            threading.Thread(target=_install, daemon=True).start()
        return dict(_job)


def _set(**job):
    global _job
    with _lock:
        _job = job


def _install():
    folder = db_path().parent
    tag = uuid.uuid4().hex[:8]                     # two editors may be downloading at once
    raw, new = folder / f'{tag}.txt.part', folder / f'{tag}.sqlite.part'
    try:
        folder.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(SOURCE_URL, headers={'Accept-Encoding': 'gzip', 'User-Agent': f'saktumiva-editor/{__version__}'})
        with urllib.request.urlopen(req, timeout=30, context=updates.ssl_context()) as r, open(raw, 'wb') as f:
            total, done = int(r.headers.get('Content-Length') or 0), 0
            unzip = zlib.decompressobj(31) if (r.headers.get('Content-Encoding') or '') == 'gzip' else None
            while chunk := r.read(1 << 17):
                done += len(chunk)
                f.write(unzip.decompress(chunk) if unzip else chunk)
                _set(state='downloading', done=done, total=total)
            if unzip:
                f.write(unzip.flush())
            if (total and done < total) or (unzip and not unzip.eof):
                raise ValueError('the download broke off')
        _set(state='indexing')
        with open(raw, encoding='utf-8') as f:
            _build(f, new)
        new.replace(db_path())
        _set(state='none')
    except urllib.error.HTTPError as e:
        _set(state='error', error=f'GitHub answered {e.code} {e.reason}')
    except (urllib.error.URLError, OSError, ValueError, zlib.error, sqlite3.Error) as e:
        _set(state='error', error=str(getattr(e, 'reason', None) or e))
    finally:
        for p in (raw, new):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass


# ------------------------------------------------------------------ lookup

def _keys(db, word: str) -> list:
    """The headwords spelled like the word (saṅgraha finds saṃgraha), the exact one first."""
    f = fold(word)
    return sorted((r[0] for r in db.execute('SELECT key FROM entry WHERE fold = ?', (f,))), key=lambda k: (k != word, k))


def _entry(db, key: str) -> dict:
    row = db.execute('SELECT body FROM entry WHERE key = ?', (key,)).fetchone()
    records = []
    for rec in zlib.decompress(row[0]).decode('utf-8').split('\n\n'):
        head, _, body = rec.partition('\n')
        m = _HEAD.match(head)
        # A record without a head of its own ("¦ …") goes on with the senses of the one before
        records.append({'page': m[2], 'head': bool(body.split('¦')[0].strip()), 'runs': runs(body)})
    return {'key': key, 'word': to_iast(key), 'records': records}


def _proposals(db, w: str) -> list:
    """Headwords that the word may be a form of, the likeliest first (the word itself, if it is a headword)."""
    scored = {}

    def add(cost, key):
        scored[key] = min(cost, scored.get(key, 99))

    def quoted(form):
        return [k for (k,) in db.execute('SELECT key FROM form WHERE form = ?', (fold(form),))]

    for cost, stem in candidates(w):
        for k in _keys(db, stem):
            add(cost, k)
    forms = verb_forms(w)
    for form in forms:
        for k in quoted(form):
            # -e and -a are more often the ending of a noun
            add(2.6 if w[-1] in 'ae' else 1.2 if form == w else 1.6, k)
    for root in bare_roots(w):
        for k in _keys(db, root):
            add(2.5, k)
    # a verb with a preverb, whose forms the dictionary often gives only under the simple verb
    for p in _PREVERBS:
        for form in forms:
            if form.startswith(p) and len(form) > len(p) + 2:
                rest = form[len(p):]
                for root in _IRREGULAR.get(rest, []) + quoted(rest):
                    for k in _keys(db, _PREVERB.get(p, p) + root):
                        add(1.8 if w[-1] not in 'ae' else 2.7, k)
    if not scored:
        return []
    size = {k: db.execute('SELECT records FROM entry WHERE key = ?', (k,)).fetchone()[0] for k in scored}
    # of two that are about as likely, the one with the longer entry is the commoner word
    rank = {k: c if k == w or c < 0 else c - 0.15 * min(5, size[k].bit_length()) for k, c in scored.items()}
    order = sorted(rank, key=lambda k: (rank[k], len(k), k))
    return [k for k in order if rank[k] <= rank[order[0]] + 3.2]


def lookup(word: str, exact: bool = False, limit: int = 8) -> dict:
    """{word, entry, exact, others: [{key, word}], near: […]}. `exact`: the word is a headword (in SLP1) chosen from
    a list, to be shown as it is."""
    word = word[:MAX_WORD]
    with closing(sqlite3.connect(f'{db_path().as_uri()}?mode=ro', uri=True)) as db:
        if exact:
            has = db.execute('SELECT 1 FROM entry WHERE key = ?', (word,)).fetchone()
            return {'word': to_iast(word), 'entry': _entry(db, word) if has else None, 'exact': True, 'others': [], 'near': []}
        w = to_slp(word)
        bare = w.strip("'")
        out = {'word': to_iast(w), 'entry': None, 'exact': False, 'others': [], 'near': []}
        if not bare:
            return out
        keys = _proposals(db, bare)
        if w.startswith("'"):                                  # 'pi: an a was dropped after e or o
            keys = list(dict.fromkeys(_proposals(db, 'a' + bare) + keys))
        listed = lambda ks: [{'key': k, 'word': to_iast(k)} for k in ks]
        if keys:
            out.update(entry=_entry(db, keys[0]), exact=fold(keys[0]) == fold(w if bare == w else 'a' + bare), others=listed(keys[1:limit]))
            return out
        # Nothing: the headwords that begin alike
        f = fold(bare)
        while len(f) >= 3:
            near = [r[0] for r in db.execute('SELECT key FROM entry WHERE fold >= ? AND fold < ? ORDER BY length(key), key LIMIT ?',
                                             (f, f + '\U0010ffff', limit))]
            if near:
                out['near'] = listed(near)
                break
            f = f[:-1]
        return out

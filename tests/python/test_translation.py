"""Reading the LaTeX translation (translation.py)."""
import pytest

from saktumiva_editor import translation as T
from translation_sample import translated, write  # noqa: F401 - fixture


def text(r):
    if isinstance(r, str):
        return r
    return f'^{r[1]}' if r[0] == 'fn' else '' if r[0] == 'br' else ''.join(map(text, r[1]))


def read(folder, *keys):
    return T.lookup(folder, [f'SS.3.2.{k}' for k in keys])


def lines(blocks):
    return [(b['kind'], ''.join(map(text, b['runs']))) for b in blocks]


@pytest.mark.parametrize('label, keys', [
    ('3', [(3, '', '')]),
    ('6.1', [(6, '.1', '')]),
    ('12cd', [(12, '', 'cd')]),
    ('10.add2--3', [(10, '.add2', ''), (10, '.add3', '')]),
    ('35.add1--add3', [(35, '.add1', ''), (35, '.add2', ''), (35, '.add3', '')]),
    ('35.1--4', [(35, '.1', ''), (35, '.2', ''), (35, '.3', ''), (35, '.4', '')]),
    ('40d--41abc', [(40, '', 'def'), (41, '', 'abc')]),
    ('41d--42', [(41, '', 'def'), (42, '', '')]),
    ('14c–f', [(14, '', 'cdef')]),
    ('4--6', [(4, '', ''), (5, '', ''), (5, '*', ''), (6, '', '')]),
    ('60--60.1', [(60, '', ''), (60, '.1', '')]), ('58.1--60', [(58, '.1', ''), (59, '', ''), (59, '*', ''), (60, '', '')]),
    ('125 add 1', [(125, '.add1', '')]), ('21.add-1', [(21, '.add1', '')]), ('43CD', [(43, '', 'cd')]), ('16cd--ab', [(16, '', 'cdab')]),
    ('28, verses 1, 2', [(28, '.verse1', ''), (28, '.verse2', '')]), ('27-verse', [(27, '.verse', '')]),
    (r'40 \& 41', [(40, '', ''), (41, '', '')]),
    ('*3', []), ('B', []), ('', []),
])
def test_what_a_label_stands_for(label, keys):
    assert T.label_keys(label) == keys


def test_which_passages_are_the_same():
    k = T.parse_key
    assert T.same_passage(k('40'), k('40abc')) and T.same_passage(k('31a'), k('31'))
    assert not T.same_passage(k('14ab'), k('14cd'))
    assert not T.same_passage(k('6'), k('6.1')) and not T.same_passage(k('10.add2'), k('10.add20'))


def test_text_notes_names_and_citations(translated):  # noqa: F811
    r = read(translated, '1', '3', '4')
    one, three, four = [p['items'][0] for p in r['passages']]
    assert lines(one['blocks']) == [('p', 'Now the chapter on seed (śukra) and blood (śoṇita).')]
    assert lines(three['blocks']) == [('p', 'Drink Indian kudzu with Neem and mangoes.^1[check]')]
    assert lines(three['notes'][0]) == [
        ('p', 'The reading pibet “should drink”; (see Doe and Roe 1990: 38 et passim).'),
        ('p', 'Again, 3.2.3 ([vulgate]: 345) and BIG: IA, 70; Doe and Roe 1990: 5; Roe 2001.')]
    assert [''.join(map(text, h)) for h in four['headings']] == ['Two kinds']
    assert lines(four['blocks']) == [('li', 'One—the “first”.'), ('li', 'Two [unheardof].'), ('p', 'And so:'),
                                     ('quote', 'A verse.^1'), ('quote', 'More Suśrutasaṃhitā and odd text, 5% of it.')]
    assert r['unknown'] == ['\\wibble']
    assert one['line'] == 5 and three['line'] == 10


def test_several_passages_and_gaps(translated):  # noqa: F811
    r = read(translated, '2', '10.add2', '10.add3', '10.add5', '40', '41')
    assert [p['state'] for p in r['passages']] == ['none', 'ok', 'ok', 'empty', 'ok', 'ok']
    assert [[i['label'] for i in p['items']] for p in r['passages']] == [[], ['10.add2–3'], [], ['10.add5'], ['40abc', '40d–41abc'], []]
    # the numbers of the last PDF, where they are known
    assert lines(r['passages'][1]['items'][0]['blocks']) == [('p', 'Together, see note 290, p.\u00a0103 and ??.')]
    # alone, the second passage of a range shows the whole
    assert [i['label'] for i in read(translated, '10.add3')['passages'][0]['items']] == ['10.add2–3']


def test_only_the_starred_chapters(translated):  # noqa: F811
    r = T.lookup(translated, ['SS.3.10.1', 'SS.3.1.1', 'nonsense', 'SS.3.2.trailer'], {(3, 1), (3, 2)})
    assert [p['state'] for p in r['passages']] == ['not-starred', 'no-file', 'none', 'none']
    chapter(translated, '3-10', '\\item[1] Ten.')
    ten, two = T.lookup(translated, ['SS.3.10.1', 'SS.3.2.1'], {(3, 10), (3, 2)})['passages']
    assert (ten['state'], ten['checked']) == ('ok', False) and two['checked']


@pytest.mark.parametrize('text, stars', [
    ('# starred: [9]\n\n- code: 1\n  name: S  # starred: [8]\n  starred: [1, 2]  # 3\n  volumes:\n    - label: 1–31\n'
     '- code: 3\n  starred: []\n- code: 6\n  starred: [64]\n', {(1, 1), (1, 2), (6, 64)}),
    ('- name: S\n  starred:\n    - 4\n    - 15  # new\n  code: "4"\n- code: 5\n  starred: [1,\n    2]\n', {(4, 4), (4, 15), (5, 1), (5, 2)}),
    ('- code: 1\n  starred: [1, 2\n  volumes: [3]\n- code: 2\n  starred: [1]\n', {(2, 1)}),      # half written
    ('- code: 1\n', set()), ('', T.CHECKED), (None, T.CHECKED),
])
def test_the_stars_in_sthanas_yml(tmp_path, text, stars):
    (tmp_path / '_data').mkdir()
    if text is not None:
        (tmp_path / '_data' / 'sthanas.yml').write_text(text, encoding='utf-8')
    assert T.starred(tmp_path) == stars


def chapter(folder, name, body):
    (folder / 'chapters' / f'translation {name}.tex').write_text('\\begin{translation}' + body + '\\end{translation}', encoding='utf-8')


def labels(folder, *ids):
    return [[i['label'] for i in p['items']] for i_ in ids for p in T.lookup(folder, [i_])['passages']]


def test_chapters_in_another_order(translated):  # noqa: F811
    chapter(translated, '5-06', '\\item[1] Rats. \\begin{itemize}\\item[5.7.2--3] More.\\end{itemize}')
    chapter(translated, '5-07', '\\item[1] The drum.')
    assert T.lookup(translated, ['SS.5.6.1'])['passages'][0]['file'] == 'translation 5-07.tex'
    # items in a list that was opened inside the item before them; a label with the whole number
    assert labels(translated, 'SS.5.7.1', 'SS.5.7.3') == [['1'], ['5.7.2–3']]


def test_labels_that_count_the_printed_numbers(translated):  # noqa: F811
    items = ''.join(f'\\item[{n}] x{n}' for n in range(1, 24))
    chapter(translated, '1-16', items)
    assert labels(translated, 'SS.1.16.3', 'SS.1.16.22', 'SS.1.16.31') == [['2'], ['16'], ['23']]
    # renumbered as the edition: the table lapses
    chapter(translated, '1-16', items + '\\item[31] last')
    assert labels(translated, 'SS.1.16.3', 'SS.1.16.22', 'SS.1.16.31') == [['3'], ['22'], ['31']]
    chapter(translated, '1-01', '\\item[2] a \\item[3] b \\item[4] c \\item[5] d')
    assert labels(translated, 'SS.1.1.3', 'SS.1.1.4', 'SS.1.1.4b', 'SS.1.1.5') == [['2'], ['3'], ['4'], ['5']]


def test_other_ways_of_writing_a_number(translated):  # noqa: F811
    chapter(translated, '5-08', '\\item[27] a \\item[28, verses 1, 2] b \\item[34.1] c \\item[36] d \\item[36a] e \\item[40--42] f')
    assert labels(translated, 'SS.5.8.27-verse', 'SS.5.8.28-verse-2', 'SS.5.8.34.add-1', 'SS.5.8.36', 'SS.5.8.36a', 'SS.5.8.41.1') == \
        [['27'], ['28, verses 1, 2'], ['34.1'], ['36'], ['36a'], ['40–42']]


def test_tables_definitions_and_accents():
    it = T.read_items(r'''\begin{translation}\item[1] \newcommand\x[2]{gone {#1}}\let\y=\x A \begin{longtable}{lp{3cm}}
        head & head \\ \endhead  one: & big \& small\footnote{N.} \\[2ex] two & \d{D}alha\d na & \\ \end{longtable} b\={a}l\end{translation}''')[0]
    w = T.Writer({}, {}, {}, set())
    assert lines(w.blocks(it['body'])) == [('p', 'A'), ('li', 'one: big & small^1'), ('li', 'two — Ḍalhaṇa'), ('p', 'bāl')]
    assert not w.unknown


def test_a_change_in_the_file_is_seen_at_once(translated):  # noqa: F811
    read(translated, '1')
    f = translated / 'chapters' / 'translation 3-02.tex'
    f.write_text(f.read_text(encoding='utf-8').replace('Now the chapter', 'Here is the longer chapter'), encoding='utf-8')
    assert lines(read(translated, '1')['passages'][0]['items'][0]['blocks'])[0][1].startswith('Here is')


@pytest.mark.parametrize('tex', ['', '\\begin{translation}', '\\begin{translation}\\item[1] {a \\footnote{b', '}}\\end{x}\\item[1] \\',
                                 '\\begin{translation}\\item[1] a ] b \\cites \\volcite{1} \\se{x} $\\end{translation}'])
def test_broken_latex_is_read_as_far_as_it_goes(tex):
    for it in T.read_items(tex):
        T.Writer({}, {}, {}, set()).blocks(it['body'])


def test_the_server_finds_it_and_never_writes(server, sushruta, translated):  # noqa: F811
    before = {p: p.read_bytes() for p in translated.rglob('*') if p.is_file()}
    server.post('/api/open', {'folder': str(sushruta / '03-su.sa')})
    st, r = server.get('/api/translation')
    assert st == 200 and r['found'] and r['folder'] == str(translated.resolve())
    st, r = server.get('/api/translation?ids=SS.3.2.1,SS.3.2.3')
    assert st == 200 and [p['state'] for p in r['passages']] == ['ok', 'ok'] and r['passages'][0]['file'] == 'translation 3-02.tex'
    assert {p: p.read_bytes() for p in translated.rglob('*') if p.is_file()} == before


def test_no_translation_or_one_named_in_the_settings(server, sushruta, tmp_path):
    import json
    server.post('/api/open', {'folder': str(sushruta / '03-su.sa')})
    assert server.get('/api/translation?ids=SS.3.2.1')[1] == {'ok': True, 'found': False}
    write(tmp_path / 'far' / 'away')
    f = sushruta / '03-su.sa' / 'editor.config.json'
    f.write_text(json.dumps({**json.loads(f.read_text(encoding='utf-8')), 'translation': '../../far/away'}), encoding='utf-8')
    assert server.get('/api/translation')[1]['found']


@pytest.mark.parametrize('name, surname', [('Jane Doe', 'Doe'), ('Doe, Jane', 'Doe'), ('{Some Institute}', 'Some Institute'), ('K. {Kunhan Raja}', 'Kunhan Raja'),
                                           ("Ga{\\d n}apati{\\'s}{\\=a}str{\\=\\i}, T.", 'Gaṇapatiśāstrī')])
def test_surnames(name, surname):
    assert T._surname(name) == surname

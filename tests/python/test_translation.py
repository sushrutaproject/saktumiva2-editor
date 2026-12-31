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
    ('4--6', [(4, '', ''), (5, '', ''), (6, '', '')]),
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
    assert lines(four['blocks']) == [('li', 'One—the first.'), ('li', 'Two [unheardof].'), ('p', 'And so:'),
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


def test_only_the_trial_chapter(translated):  # noqa: F811
    r = T.lookup(translated, ['SS.3.1.1', 'nonsense', 'SS.3.2.trailer'])
    assert [p['state'] for p in r['passages']] == ['not-in-trial', 'none', 'none']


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

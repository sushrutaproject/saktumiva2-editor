"""The Monier-Williams lookup: transliteration, from inflected words to headwords, the entry, the download."""
import time

import pytest

from mw_sample import mw_source  # noqa: F401 - fixture
from saktumiva_editor import dictionary


def wait(server):
    for _ in range(200):
        st = server.get('/api/dictionary/status')[1]
        if st['state'] in ('ready', 'error'):
            return st
        time.sleep(0.05)
    raise AssertionError(st)


@pytest.fixture
def mw(mw_source):  # noqa: F811
    dictionary._install()
    assert dictionary.status() == {'state': 'ready'}


@pytest.mark.parametrize('word, slp', [
    ('śleṣmā', 'SlezmA'), ('kḷpta', 'kxpta'), ('bhágavat', 'Bagavat'), ('vā́ta', 'vAta'), ('ṛ́ṣi', 'fzi'),
    ('ṛ', 'f'), ('saṁgraha', 'saMgraha'), ('r̥ṣi', 'fzi'), ('vī(rya)-', 'vIrya'), ("’pi", "'pi"), ('Vāyuḥ', 'vAyuH'),
    ('वायुः', 'vAyuH'), ('ऋषिभ्याम्', 'fziByAm'), ('कर्म', 'karma'), ('ऽपि', "'pi"), ('', ''), ('123', ''),
])
def test_iast_and_devanagari_are_read(word, slp):
    import unicodedata
    assert dictionary.to_slp(word) == slp
    assert dictionary.to_slp(unicodedata.normalize('NFD', word)) == slp


def test_spellings_that_mean_the_same():
    for a, b in [('saMgraha', 'saNgraha'), ('karmma', 'karma'), ('tattva', 'tatva'), ('saMcaya', 'saYcaya')]:
        assert dictionary.fold(a) == dictionary.fold(b)
    assert dictionary.fold('vAta') != dictionary.fold('vata')


@pytest.mark.parametrize('word, headword', [
    ('vāyuḥ', 'vāyu'), ('vāto', 'vāta'), ('vātāś', 'vāta'), ('bhagavantam', 'bhagavat'), ('karmaṇā', 'karman'), ('manasā', 'manas'),
    ('pitaraṃ', 'pitṛ'), ('rājñā', 'rājan'), ('vyādhayaḥ', 'vyādhi'), ('agnir', 'agni'), ('saṅgrahaḥ', 'saṃgraha'),
    ('bhavati', 'bhū'), ('bhavanti', 'bhū'), ('babhūva', 'bhū'), ('prabhavanti', 'prabhū'), ('tasya', 'tad'), ("'pi", 'api'), ('वायुना', 'vāyu'),
])
def test_an_inflected_word_leads_to_its_headword(mw, word, headword):
    assert dictionary.lookup(word)['entry']['word'] == headword


def test_the_entry_is_plain_text_in_named_runs(mw):
    r = dictionary.lookup('agni')
    assert r['exact'] and [x['page'] for x in r['entry']['records']] == ['1,1', '2,1']
    first, second = r['entry']['records']
    assert first['head'] and first['runs'] == [['s', 'agní'], ['', ' '], ['lex', 'm.'], ['', ' fire, '], ['ls', 'RV.'], ['', ' &c.']]
    assert not second['head'] and second['runs'] == [['', 'digestion; right &lt;b&gt;']]     # corrected; no markup gets through
    assert ['br', ''] in dictionary.lookup('bhū')['entry']['records'][0]['runs']


def test_a_word_that_is_not_there(mw):
    r = dictionary.lookup('vātakaphau')
    assert r['entry'] is None and [n['word'] for n in r['near']] == ['vāta']
    for w in ['', '???', "'", 'x' * 5000]:
        assert dictionary.lookup(w)['entry'] is None


def test_download_once_then_lookup(server, mw_source):  # noqa: F811
    assert server.get('/api/dictionary/status')[1] == {'state': 'none'}
    assert server.get('/api/dictionary/lookup?q=agni')[0] == 409
    assert server.post('/api/dictionary/install', {})[0] == 200
    assert wait(server) == {'state': 'ready'}
    assert [f.name for f in dictionary.db_path().parent.iterdir()] == [dictionary.DB_NAME]     # nothing left over
    mw_source.unlink()                                                                         # no more "internet"
    assert server.post('/api/dictionary/install', {})[1] == {'state': 'ready'}
    st, r = server.get('/api/dictionary/lookup?q=v%C4%81yu%E1%B8%A5')
    assert st == 200 and r['entry']['word'] == 'vāyu' and not r['exact']
    assert server.get('/api/dictionary/lookup?q=vAyu&exact=1')[1]['entry']['word'] == 'vāyu'
    assert server.get('/api/dictionary/lookup?q=agni', headers={'Sec-Fetch-Site': 'cross-site'})[0] == 403


def test_a_failed_or_incomplete_download_leaves_nothing_and_can_be_repeated(server, mw_source, monkeypatch):  # noqa: F811
    monkeypatch.setattr(dictionary, 'MIN_RECORDS', 1000)
    server.post('/api/dictionary/install', {})
    st = wait(server)
    assert st['state'] == 'error' and 'not complete' in st['error']
    assert list(dictionary.db_path().parent.iterdir()) == []
    monkeypatch.setattr(dictionary, 'MIN_RECORDS', 1)
    server.post('/api/dictionary/install', {})
    assert wait(server) == {'state': 'ready'}

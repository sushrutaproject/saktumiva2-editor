"""A tiny dictionary in the format of Cologne's mw.txt, for the tests. The entries are written for the tests, not
copied: the real text is under a licence of its own (CC BY-NC-SA)."""
import pytest

from saktumiva_editor import dictionary

ENTRIES = [
    # headword, spelling with accents, record
    ('agni', 'agni/', '<s>agni/</s> ¦ <lex>m.</lex> fire, <ls>RV.</ls> &c.<info lex="m"/>'),
    ('agni', 'agni/', '¦ digestion; <chg type="chg" n="1" src="mw"><old>wrong</old><new>right</new></chg> <b onclick="x">&lt;b&gt;</b><info lex="inh"/>'),
    ('api', 'a/pi', '<s>a/pi</s> ¦ <lex>ind.</lex> also'),
    ('Bagavat', 'Ba/gavat', '<hom>2.</hom> <s>Ba/gavat</s> ¦ <lex>mfn.</lex> (See <s>Ba/ga</s>) fortunate<info lex="m:f:n"/>'),
    ('Baga', 'Ba/ga', '<s>Ba/ga</s> ¦ <lex>m.</lex> fortune'),
    ('BU', 'BU', '<hom>1.</hom> <s>BU</s> ¦ <ab>cl.</ab> 1. <ab>P.</ab> <s>Ba/vati</s>, <ab>pf.</ab> <s>baBU/va</s>,\nto become\n<div n="to"/>to be'),
    ('praBU', 'pra-BU', '<s>pra-√ BU</s> ¦ <ab>P.</ab> <s>-Bavati</s>, to come forth'),
    ('karman', 'ka/rman', '<s>ka/rman</s> ¦ <lex>n.</lex> act'),
    ('manas', 'ma/nas', '<s>ma/nas</s> ¦ <lex>n.</lex> mind'),
    ('mAnava', 'mAnava/', '<s>mAnava/</s> ¦ <lex>m.</lex> a man'),
    ('pitf', 'pitf/', '<s>pitf/</s> ¦ <lex>m.</lex> father'),
    ('rAjan', 'rA/jan', '<s>rA/jan</s> ¦ <lex>m.</lex> king'),
    ('saMgraha', 'saM-graha', '<s>saM-graha</s> ¦ <lex>m.</lex> collection'),
    ('tad', 'ta/d', '<s>ta/d</s> ¦ he, she, it'),
    ('vAta', 'vA/ta', '<s>vA/ta</s> ¦ <lex>m.</lex> wind'),
    ('vAyu', 'vAyu/', '<s>vAyu/</s> ¦ <lex>m.</lex> wind, air'),
    ('vyADi', 'vy-ADi', '<s>vy-ADi</s> ¦ <lex>m.</lex> disease'),
]


def text():
    return ''.join(f'<L>{i}<pc>{i},1<k1>{k1}<k2>{k2}<e>1\n{body}\n<LEND>\n' for i, (k1, k2, body) in enumerate(ENTRIES, 1))


@pytest.fixture
def mw_source(tmp_path, monkeypatch):
    """The sample is what "GitHub" has; nothing is downloaded from the internet."""
    f = tmp_path / 'mw.txt'
    f.write_text(text(), encoding='utf-8')
    monkeypatch.setattr(dictionary, 'SOURCE_URL', f.as_uri())
    monkeypatch.setattr(dictionary, 'MIN_RECORDS', len(ENTRIES))
    monkeypatch.setattr(dictionary, '_job', {'state': 'none'})
    return f

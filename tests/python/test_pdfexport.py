import io
import zipfile

import pytest

from saktumiva_editor import pdfexport
from test_server import setup_and_open

# A chapter as app/pdfexport.mjs sends it: each lemma between an <anchor type="lemma"> and its <app>.
CHAPTER = '''<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div n="3"><head>[Śārīrasthāna]</head>
<div n="5"><head>[Adhyāya 5]</head><note xml:lang="en">A draft &amp; no more.</note>
<lg xml:id="SS.3.5.1"><l>athātaḥ <anchor type="lemma" n="a1"/>śārīram<app corresp="a1"><lem wit="#A">śārīram</lem><rdg wit="#H">śārītam</rdg></app> vyākhyāsyāmaḥ ||</l>
  <trailer xml:lang="en">[cf. 1938 ed. 3.5.1]</trailer></lg>
<lg xml:id="SS.3.5.2"><anchor type="lemma" n="b0"/><app corresp="b0"><lem/><rdg wit="#A">yathovāca bhagavān</rdg></app><l/></lg>
<lg xml:id="SS.3.5.3"><l>garbha ity <anchor type="lemma" n="c1"/>ucyate<app corresp="c1"><lem wit="#H">ucyate</lem><rdg wit="#A"/></app> |
  nāsā<anchor type="lemma" n="c2"/>civuka<app corresp="c2"><lem wit="#H" subtype="infix">civuka</lem><rdg wit="#A">cibuka</rdg><rdg wit="#Kac">civu<unclear>ka</unclear></rdg></app>grīvā
  <anchor type="lemma" n="c3"/>tam<app corresp="c3"><lem>tam</lem><rdg wit="#H">ta</rdg></app> acetanam ||<anchor xml:id="SS.3.5.3-n1"/></l></lg>
<lg xml:id="SS.3.5.4"><l>tasmāc ciravinaṣṭe 'pi tvagmāṃse tu śarīriṇāṃ | <caesura/> asthīni na vinaśyanti ||</l></lg>
</div></div></body></text>
<standOff type="Note" corresp="#SS.3.5.3"><note target="#SS.3.5.3-n1">Read <foreign xml:lang="sa">tam eva</foreign> with ``care''.</note></standOff>
</TEI>'''


def latex(**opts):
    return pdfexport.to_latex(CHAPTER, {'separate': ['A'], 'title': 'Critical edition of\nŚārīrasthāna 5', **opts})


def test_text_apparatus_and_notes():
    tex, info = latex(runningHead='The Nepalese Suśrutasaṃhitā', separateLabel='Variants from Su 1938')
    assert info == {'passages': 3, 'loose': 0}
    assert r'\newcommand{\EdSeparateLabel}{Variants from Su 1938}' in tex
    assert r'Critical edition of\\ Śārīrasthāna 5' in tex
    assert r'\emph{A draft \& no more.}' in tex
    # the lemma is from A against the manuscript: both are named in the manuscripts' layer.
    # Its final m is written with the next word; the passage number and the margin close the passage.
    assert r'athātaḥ \edtext{śārīra}{\lemma{śārīram}\Afootnote{\sig{A}; śārītam \sig{H}.}}mvyākhyāsyāmaḥ //1//\EdMargin{3.5.1}' in tex
    # a witness with a layer of its own; an omission; part of a compound; a reading before correction
    assert r'\edtext{tyucyate}{\lemma{ucyate}\Dfootnote{\omit\ \sig{A}.}} /' in tex
    assert r'\lemma{°civuka°}\Afootnote{civu\uwave{ka} \sig[ac]{K}.}\Dfootnote{cibuka \sig{A}.}' in tex
    # no witness has the lemma: an emendation
    assert r'\lemma{tam}\Afootnote{\emended; ta \sig{H}.}' in tex
    # the note follows the number; Sanskrit in it is set in Devanagari
    assert r'//3//\Note{Read \textsanskrit{tameva} with “care”.}' in tex
    # what a witness has where the edition has nothing is noted on the next passage
    assert r'\pstart' + '\n' + r'\edtext{}{\lemma{\inserted}\Dfootnote{yathovāca bhagavān \sig{A}.}}garbha' in tex
    # a verse: one line for each part, the avagraha joined to the word before
    assert '\\begin{sloka}\ntasmācciravinaṣṭe\'pi tvagmāṃse tu śarīriṇāṃ /\\\\\nasthīni na vinaśyanti //4//\n\\end{sloka}' in tex


def test_one_layer_and_words_apart():
    tex, _ = pdfexport.to_latex(CHAPTER, {'joinWords': False, 'numbers': False})
    assert r'\Dfootnote' not in tex and r'\EdSeparateLabel' not in tex
    assert r'\edtext{śārīram}{\lemma{śārīram}\Afootnote{śārītam \sig{H}.}} vyākhyāsyāmaḥ //\EdMargin{3.5.1}' in tex


def test_entry_whose_lemma_is_not_between_anchor_and_app():
    xml = CHAPTER.replace('<anchor type="lemma" n="c1"/>', '')
    tex, info = pdfexport.to_latex(xml, {'separate': ['A']})
    assert info['loose'] == 1
    assert r'\edtext{}{\lemma{ucyate}\Dfootnote{\omit\ \sig{A}.}}' in tex


def test_source_zip():
    tex, _ = latex()
    z = zipfile.ZipFile(io.BytesIO(pdfexport.source_zip('SS.3.5', tex)))
    assert sorted(z.namelist()) == ['README.txt', 'RomDev.tec', 'SS.3.5.tex', 'Sanskrit2003.ttf', 'saktumiva-edition.sty', 'sanskrit-hyphenations.tex']
    assert z.read('SS.3.5.tex').decode() == tex
    assert 'Tiro' not in z.read('README.txt').decode()


def test_font():
    tex, _ = latex()
    assert 'EdDevanagariFont' not in tex   # the style file's own: Sanskrit 2003
    tex, _ = latex(font='Tiro Devanagari Sanskrit')
    assert r'\newcommand{\EdDevanagariFont}{Tiro Devanagari Sanskrit}' in tex
    readme = zipfile.ZipFile(io.BytesIO(pdfexport.source_zip('SS.3.5', tex, 'Tiro Devanagari Sanskrit'))).read('README.txt').decode()
    assert 'Tiro Devanagari Sanskrit' in readme and 'has to be installed' in readme
    why = pdfexport.explain('! Package fontspec Error: The font "No Such" cannot be\n(fontspec) found;')
    assert pdfexport.font_missing(why) and not pdfexport.font_missing('XeLaTeX made no PDF.') and not pdfexport.font_missing(None)


def test_page():
    tex, _ = latex()
    # untouched: the book's page and sizes, from the style file
    assert r'\newcommand{\EdGeometry' not in tex and r'\newcommand{\EdTextSize' not in tex and 'EdNotesSize' not in tex
    assert r'\addtolength{\textheight}{-5ex}' in tex and '\\EdTextSize\n' in tex
    # another paper: the text area in the book's proportions
    tex, _ = latex(paperWidth=210, paperHeight=297, textSize='14', notesSize=8)
    assert (r'\newcommand{\EdGeometry}{paperwidth=210mm,paperheight=297mm,textwidth=128.7mm,textheight=233.8mm,'
            r'hmarginratio=1:1,vmarginratio=2:3}') in tex
    assert r'\newcommand{\EdTextSize}{\fontsize{14pt}{17.82pt}\selectfont}' in tex
    assert r'\newcommand{\EdNotesSize}{\fontsize{8pt}{9.78pt}\selectfont}' in tex
    # a text area of one's own is taken as it is
    tex, _ = latex(textWidth=100, textHeight='190')
    assert 'paperwidth=155mm,paperheight=235mm,textwidth=100mm,textheight=190mm' in tex and '-5ex' not in tex
    for bad in ({'textWidth': 130}, {'paperWidth': 170, 'textWidth': 160}, {'paperWidth': 'wide'}, {'textSize': 60}):
        with pytest.raises(ValueError):
            latex(**bad)


def test_explain():
    assert 'Sanskrit 2003' in pdfexport.explain('! Package fontspec Error: The font "Sanskrit 2003" cannot be\n(fontspec) found;')
    assert 'reledmac.sty' in pdfexport.explain("! LaTeX Error: File `reledmac.sty' not found.")
    assert pdfexport.explain('a\n! Undefined control sequence.\nl.5 \\foo\n').startswith('! Undefined control sequence.')


def test_without_xelatex_the_source_is_offered(server, rasendra, monkeypatch):
    setup_and_open(server, rasendra / 'chapter1')
    monkeypatch.setattr(pdfexport, 'find_xelatex', lambda: None)
    st, r = server.post('/api/export-pdf', {'xml': CHAPTER, 'name': 'SS 3/5', 'options': {'separate': ['A']}})
    assert st == 200 and r['ok'] and r['kind'] == 'zip' and r['noTeX'] and r['file'] == 'SS_3_5-latex.zip'
    st, data = server.get('/api/export-file?name=' + r['file'])
    assert st == 200 and 'SS_3_5.tex' in zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert server.get('/api/export-file?name=../x.pdf')[0] == 404
    st, r = server.post('/api/export-pdf', {'xml': '<TEI><oops></TEI>', 'name': 'x'})
    assert st == 400 and not r['ok']


@pytest.mark.skipif(pdfexport.find_xelatex() is None, reason='XeLaTeX is not installed')
def test_typeset(server, rasendra):
    setup_and_open(server, rasendra / 'chapter1')
    st, r = server.post('/api/export-pdf', {'xml': CHAPTER, 'name': 'SS.3.5', 'options': {'separate': ['A']}})
    assert st == 200 and r['ok'], r
    if r['kind'] == 'zip':   # XeLaTeX is there, but not the fonts or packages the edition needs
        pytest.skip(r['reason'])
    st, data = server.get('/api/export-file?name=SS.3.5.pdf')
    assert st == 200 and data.startswith(b'%PDF')


def test_empty_verse_lines_and_own_numbers():
    T = 'http://www.tei-c.org/ns/1.0'
    xml = (f'<TEI xmlns="{T}"><text><body><div><lg xml:id="X.1.16g"><l><caesura/> śītaṃ kaṣāyam | </l><l><caesura/></l>'
           '<l>sasarpir yutaṃ || 18 ||</l></lg><lg xml:id="X.1.19"><l>atha khalu |</l><l>iti ha</l></lg></div></body></text></TEI>')
    tex, _ = pdfexport.to_latex(xml, {})
    body = tex.split(r'\beginnumbering')[1]
    br = '\\\\\n'   # a line break as LaTeX has it
    assert br + br not in body and r'\begin{sloka}' + '\n' + br not in body   # none without a line
    assert body.count(br) == 2
    assert '// 18 //\n' in body and '16g' not in body                 # the text's own number stands
    assert 'iti ha //19//' in body
    log = "Package reledmac Warning: File `X.1.1' not found on input line 18.\n! LaTeX Error: There's no line here to end.\n"
    assert pdfexport.explain(log).startswith("! LaTeX Error: There's no line here")


def test_letter_of_a_number_stays_roman():
    # RomDev would make the a of 55a Devanagari
    xml = CHAPTER.replace('SS.3.5.4', 'SS.3.5.55a')
    assert r'vinaśyanti //55\textenglish{a}//' in pdfexport.to_latex(xml)[0]
    # also where the text gives the number itself
    xml = CHAPTER.replace('na vinaśyanti ||', 'na vinaśyanti || 55a ||')
    assert r'vinaśyanti // 55\textenglish{a} //' in pdfexport.to_latex(xml)[0]


def test_prose_paragraphs():
    tex, _ = latex()
    assert '\\pend\\EdProseSkip\n' in tex and '\\end{sloka}\n\\pend\\bigskip\n' in tex


def test_roman_font():
    assert 'EdRomanFont' not in latex()[0] and 'EdRomanFont' not in latex(romanFont='pagella')[0]
    assert r'\newcommand{\EdRomanFont}{junicode}' in latex(romanFont='Junicode')[0]
    tex, _ = latex(romanFont='Brill')
    assert r'\newcommand{\EdRomanFont}{Brill}' in tex
    readme = lambda roman: zipfile.ZipFile(io.BytesIO(pdfexport.source_zip('SS.3.5', tex, None, roman))).read('README.txt').decode()
    assert 'Roman font' not in readme(None)
    assert 'The Roman font is Libertinus Serif, which is part of TeX Live.' in readme('libertinus')
    assert 'The Roman font is Brill' in readme('Brill') and 'has to be installed' in readme('Brill')


@pytest.mark.skipif(pdfexport.find_xelatex() is None, reason='no XeLaTeX')
@pytest.mark.parametrize('font', list(pdfexport.ROMAN_FONTS))
def test_roman_fonts_typeset(font):
    pdf, reason = pdfexport.typeset('x', latex(romanFont=font)[0], passes=1)
    assert pdf and not reason
    pdf, reason = pdfexport.typeset('x', latex(romanFont='No Such Roman')[0], passes=1) if font == 'pagella' else (None, 'The font ')
    assert not pdf and pdfexport.font_missing(reason)


def test_page_numbers():
    assert 'EdFirstPage' not in latex()[0] and 'EdPageStep' not in latex(firstPage=1, pageNumbers='running')[0]
    tex, _ = latex(firstPage=12, pageNumbers='alternating')
    assert r'\newcommand{\EdFirstPage}{12}' in tex and r'\newcommand{\EdPageStep}{2}' in tex
    for bad in (0, 2.5, 'x'):
        with pytest.raises(ValueError):
            latex(firstPage=bad)


def test_xelatex_is_run_without_shell_commands(monkeypatch):
    """Whatever the computer's TeX settings, the document must not be able to run programs."""
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        raise OSError('stop here')
    monkeypatch.setattr(pdfexport.subprocess, 'run', run)
    pdf, reason = pdfexport.typeset('x', '\\documentclass{article}\\begin{document}x\\end{document}', exe='xelatex')
    assert pdf is None and 'could not be started' in reason
    assert calls and '-no-shell-escape' in calls[0] and '-shell-escape' not in calls[0]


# ---------------------------------------------------------------- is there TeX on this computer?
def test_xelatex_places_on_each_system(tmp_path):
    """XeLaTeX is looked for where TeX Live, MiKTeX and MacTeX put it, for a program started without them on
    its PATH (a Mac app opened from the Finder, say)."""
    win = pdfexport.xelatex_places(env={'SystemDrive': 'C:', 'LOCALAPPDATA': r'C:\Users\d\AppData\Local',
                                        'ProgramFiles': r'C:\Program Files'}, home=tmp_path, platform='win32')
    assert r'C:\Users\d\AppData\Local\Programs\MiKTeX\miktex\bin\x64\xelatex.exe' in win
    assert r'C:\Program Files\MiKTeX\miktex\bin\x64\xelatex.exe' in win
    assert all(p.endswith('xelatex.exe') for p in win)
    mac = pdfexport.xelatex_places(env={}, home=tmp_path, platform='darwin')
    assert mac[0] == '/Library/TeX/texbin/xelatex' and '/opt/homebrew/bin/xelatex' in mac
    # a TeX Live of one's own (~/texlive/YEAR): the newest year first
    for year in ('2025', '2026'):
        exe = tmp_path / 'texlive' / year / 'bin' / 'x86_64-linux' / 'xelatex'
        exe.parent.mkdir(parents=True)
        exe.write_text('')
    linux = pdfexport.xelatex_places(env={}, home=tmp_path, platform='linux')
    mine = [p for p in linux if p.startswith(str(tmp_path))]
    assert [p.split('texlive')[1][1:5] for p in mine] == ['2026', '2025']
    assert '/Library/TeX/texbin/xelatex' not in linux and '/usr/bin/xelatex' in linux


def test_xelatex_is_found_off_the_path(tmp_path, monkeypatch):
    exe = tmp_path / 'xelatex'
    exe.write_text('')
    monkeypatch.setattr(pdfexport.shutil, 'which', lambda name: None)
    monkeypatch.setattr(pdfexport, 'xelatex_places', lambda: [str(tmp_path / 'nothing'), str(exe)])
    assert pdfexport.find_xelatex() == str(exe)
    monkeypatch.setattr(pdfexport, 'xelatex_places', lambda: [str(tmp_path / 'nothing')])
    assert pdfexport.find_xelatex() is None


class Done:
    def __init__(self, code, out=b''):
        self.returncode, self.stdout = code, out


def test_tex_status(monkeypatch):
    monkeypatch.setattr(pdfexport, 'find_xelatex', lambda: None)
    assert pdfexport.tex_status() == {'xelatex': False, 'reason': 'XeLaTeX was not found on this computer.'}
    monkeypatch.setattr(pdfexport, 'find_xelatex', lambda: '/tex/xelatex')
    calls = []

    def answers(cmd, **kw):
        calls.append(cmd)
        return Done(0, b'XeTeX 3.141592653-2.6-0.999998 (TeX Live 2026)\nkpathsea version 6.4.2\n')
    monkeypatch.setattr(pdfexport.subprocess, 'run', answers)
    st = pdfexport.tex_status()
    assert st == {'xelatex': True, 'path': '/tex/xelatex', 'version': 'XeTeX 3.141592653-2.6-0.999998 (TeX Live 2026)'}
    assert calls == [['/tex/xelatex', '--version']]          # only asked for its version: nothing is typeset

    # found, but it does not work: no PDF either
    monkeypatch.setattr(pdfexport.subprocess, 'run', lambda cmd, **kw: Done(1))
    assert pdfexport.tex_status()['xelatex'] is False

    def broken(cmd, **kw):
        raise OSError('Exec format error')
    monkeypatch.setattr(pdfexport.subprocess, 'run', broken)
    st = pdfexport.tex_status()
    assert st['xelatex'] is False and 'could not be started' in st['reason']

    def hangs(cmd, **kw):
        raise pdfexport.subprocess.TimeoutExpired(cmd, kw.get('timeout'))
    monkeypatch.setattr(pdfexport.subprocess, 'run', hangs)
    assert 'did not answer' in pdfexport.tex_status()['reason']


def test_the_page_asks_whether_there_is_tex(server, monkeypatch):
    monkeypatch.setattr(pdfexport, 'find_xelatex', lambda: None)
    st, r = server.get('/api/tex')
    assert st == 200 and r['xelatex'] is False
    monkeypatch.setattr(pdfexport, 'find_xelatex', lambda: '/tex/xelatex')
    monkeypatch.setattr(pdfexport.subprocess, 'run', lambda cmd, **kw: Done(0, b'XeTeX 3.14\n'))
    st, r = server.get('/api/tex')
    assert st == 200 and r['xelatex'] is True and r['version'] == 'XeTeX 3.14'
    # asked from another website, it is refused like the rest of the API
    st, _ = server.get('/api/tex', headers={'Sec-Fetch-Site': 'cross-site'})
    assert st == 403

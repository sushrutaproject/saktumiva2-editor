"""The IAST / Devanagari toggle, in a real browser: a display setting only.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import subprocess

import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from test_browser_several import SECTION, SLOW, browser, page  # noqa: E402,F401 - fixtures
from test_browser_apparatus import open_passage  # noqa: E402

DEVA = '[ऀ-ॿ]'
TEI = 'new XMLSerializer().serializeToString(window.__editor.S.doc)'
# what the reader sees: the text, the apparatus, the witnesses and the passage list
SHOWN = """() => ['#passage', '#apparatus', '#witnesses', '.pitem.current'].map(s => document.querySelector(s).innerText)"""
# the middle of each lemma as drawn (the highlights are in the order of S.appRanges)
LEMMATA = """() => [...CSS.highlights.get('lemma')].map((r, i) => { const b = r.getClientRects()[0];
    return {key: window.__editor.S.appRanges[i].key, shown: r.toString(), x: b.left + b.width / 2, y: b.top + b.height / 2}; })"""


def files(folder):
    return {f.name: f.read_bytes() for f in sorted(folder.iterdir()) if f.is_file()}


def toggle(page):
    page.locator('#btn-script').click()


def test_toggle_shows_devanagari_and_back_exactly_without_touching_the_tei(page, sushruta, server):
    folder = sushruta / SECTION
    before_files = files(folder)
    open_passage(page, 'SS.3.1.15')
    iast, tei = page.evaluate(SHOWN), page.evaluate(TEI)
    caesurae = page.locator('#passage .chip.caesura').count()
    assert caesurae == 2
    sigla = page.locator('#apparatus .sig').first.inner_text()
    assert sorted(sigla.split()) == ['A', 'H', 'N']

    toggle(page)
    assert page.locator('#btn-script').get_attribute('aria-pressed') == 'true'
    text = page.locator('#passage').inner_text()
    assert text.startswith('भवति चात्र ॥')
    assert 'स्थितिः ॥' in text
    assert '[cf. 1938 ed. 3.1.15]' in text                      # the English trailer stays as it is
    assert page.locator('#passage .chip.caesura').count() == caesurae   # one pāda per line, as before
    assert page.locator('#apparatus .lem').first.inner_text() == 'भवति'
    assert page.locator('#apparatus .sig').first.inner_text() == sigla   # sigla stay
    assert page.locator('.pitem.current .pwords').inner_text().startswith('भवति')
    assert 'गृह्णाति' in page.locator('#witnesses').inner_text()
    assert page.locator('#passage.deva').count() == 1
    assert page.evaluate(TEI) == tei
    assert page.evaluate('window.__editor.S.log.length') == 0

    toggle(page)
    assert page.evaluate(SHOWN) == iast
    assert page.evaluate(TEI) == tei

    # the setting is kept by the editor (like the text size) and is there after a restart
    toggle(page)
    st, r = server.get('/api/prefs')
    assert r['prefs']['script'] == 'deva'
    page.reload()
    page.wait_for_function('window.__editor && window.__editor.S.current')
    open_passage(page, 'SS.3.1.15')
    assert page.locator('#btn-script').get_attribute('aria-pressed') == 'true'
    assert page.locator('#passage').inner_text().startswith('भवति')

    page.keyboard.press('Control+s')
    page.wait_for_timeout(300)
    assert files(folder) == before_files
    assert subprocess.run(['git', 'status', '--porcelain'], cwd=sushruta, capture_output=True, text=True).stdout == ''


def test_word_click_and_add_note_work_on_devanagari(page):
    open_passage(page, 'SS.3.1.15')
    toggle(page)
    lemmata = page.evaluate(LEMMATA)
    assert [x['shown'] for x in lemmata[:3]] == ['भवति', 'चात्र', 'इन्द्रियैर्']
    for lem in lemmata:
        page.mouse.click(lem['x'], lem['y'])
        assert page.locator('#apparatus .app.focus').get_attribute('data-key') == lem['key']
        page.mouse.click(lem['x'], lem['y'])   # unfocus again

    # a word selected in Devanagari: the note goes after it, and quotes it as it is in the file (IAST)
    page.evaluate("""() => { const w = document.createTreeWalker(document.querySelector('#passage'), NodeFilter.SHOW_TEXT);
        let t; while ((t = w.nextNode()) && !t.data.includes('मानवः'));
        const i = t.data.indexOf('मानवः'), r = new Range(); r.setStart(t, i); r.setEnd(t, i + 'मानवः'.length);
        getSelection().removeAllRanges(); getSelection().addRange(r); }""")
    page.locator('#btn-note').click()
    assert page.locator('#note-text').input_value() == '<foreign>mānavaḥ</foreign>: '
    assert 'after “gṛhṇāti mānavaḥ”' in page.locator('#note-where').inner_text()


def test_editing_and_aligning_show_iast_and_return_to_devanagari(page):
    open_passage(page, 'SS.3.1.15')
    toggle(page)
    text = lambda: page.locator('#passage').inner_text()  # noqa: E731
    page.locator('#btn-edit').click()
    assert 'bhavati cātra' in text() and not page.locator('#passage .erow').first.inner_text().startswith('भ')
    page.keyboard.press('Escape')
    assert text().startswith('भवति')
    page.locator('#btn-align').click()
    assert text().startswith('bhavati') and page.locator('#apparatus .lem').first.inner_text() == 'bhavati'
    page.keyboard.press('Escape')
    assert text().startswith('भवति') and page.locator('#apparatus .lem').first.inner_text() == 'भवति'
    # the D key toggles too (not while typing)
    page.locator('body').press('d')
    assert text().startswith('bhavati')

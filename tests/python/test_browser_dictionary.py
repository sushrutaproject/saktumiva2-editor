"""Looking a word up in Monier-Williams, in a real browser: the button beside the selection, the download, the
window. A tiny dictionary stands in for the real one, so no internet is needed.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from mw_sample import mw_source  # noqa: E402,F401 - fixture
from saktumiva_editor import dictionary  # noqa: E402
from test_browser_several import SECTION, SLOW, browser, page  # noqa: E402,F401 - fixtures
from test_browser_apparatus import open_passage  # noqa: E402

PANEL = '#dict-panel'
SELECT = """([where, word]) => { const w = document.createTreeWalker(document.querySelector(where), NodeFilter.SHOW_TEXT);
    let t; while ((t = w.nextNode()) && !t.data.includes(word));
    const i = t.data.indexOf(word), r = new Range(); r.setStart(t, i); r.setEnd(t, i + word.length);
    getSelection().removeAllRanges(); getSelection().addRange(r); }"""


def select(page, where, word):
    page.evaluate(SELECT, [where, word])


def headword(page):
    return page.locator('.dict-headword')


def test_select_download_read_and_follow(page, mw_source):  # noqa: F811
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    open_passage(page, 'SS.3.1.15')
    select(page, '#passage', 'mānavaḥ')
    assert page.locator('#btn-pop-note').is_visible() and page.locator('#btn-pop-dict').is_visible()
    page.locator('#btn-pop-dict').click()
    headword(page).wait_for()                                   # the first time: after the download
    assert dictionary.db_path().exists()
    assert page.locator('#selection-pop').is_hidden()           # used, so out of the way
    assert headword(page).inner_text() == 'mānava'
    assert page.locator('.dict-deva').inner_text() == 'मानव'
    assert 'probably the headword of mānavaḥ' in page.locator('.dict-head').inner_text()

    # a word typed in the window; a Sanskrit word in the entry; back again
    page.locator('#dict-word').fill('bhagavantam')
    page.locator('#dict-word').press('Enter')
    page.wait_for_function("document.querySelector('.dict-headword')?.textContent === 'bhagavat'")
    page.locator('.mw-link', has_text='bhága').last.click()
    page.wait_for_function("document.querySelector('.dict-headword')?.textContent === 'bhaga'")
    page.locator('#btn-dict-back').click()
    page.wait_for_function("document.querySelector('.dict-headword')?.textContent === 'bhagavat'")

    # what is not there
    page.locator('#dict-word').fill('vātakaphau')
    page.locator('#dict-word').press('Enter')
    page.locator('#dict-body', has_text='was not found').wait_for()
    page.locator('.dict-others button', has_text='vāta').click()
    headword(page).wait_for()
    page.locator('#dict-word').press('Escape')
    assert page.locator(PANEL).is_hidden()
    assert page.evaluate('window.__editor.S.log.length') == 0
    assert errors == []


def test_devanagari_and_the_witnesses(page, mw_source):  # noqa: F811
    open_passage(page, 'SS.3.1.15')
    page.locator('#btn-script').click()
    select(page, '#passage', 'मानवः')
    page.locator('#btn-pop-dict').wait_for()                    # the page has noticed the selection
    page.keyboard.press('l')                                    # the L key does the same
    headword(page).wait_for()
    assert headword(page).inner_text() == 'mānava' and page.locator('#dict-word').input_value() == 'mānavaḥ'
    assert page.locator('#selection-pop').is_hidden()
    page.locator('#btn-dict-close').click()
    select(page, '#witnesses', 'भवति')
    page.locator('#btn-pop-dict').wait_for()
    assert page.locator('#btn-pop-note').is_hidden()            # notes belong to the edition's text
    page.locator('#btn-pop-dict').click()
    page.wait_for_function("document.querySelector('.dict-headword')?.textContent === 'bhū'")


def test_the_window_moves_and_resizes_and_stays_where_it_was_put(page, mw_source):  # noqa: F811
    open_passage(page, 'SS.3.1.15')
    page.locator('#btn-dict').click()
    box = lambda: page.locator(PANEL).bounding_box()  # noqa: E731
    b0 = box()

    def drag(sel, dx, dy):
        g = page.locator(sel).bounding_box()
        x, y = g['x'] + g['width'] / 2, g['y'] + g['height'] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx, y + dy, steps=5)
        page.mouse.up()
    drag('#dict-title', -300, -100)
    b1 = box()
    assert abs(b1['x'] - b0['x'] + 300) <= 2 and abs(b1['y'] - b0['y'] + 100) <= 2 and abs(b1['width'] - b0['width']) <= 1
    drag(f'{PANEL} .grip-se', 80, 60)
    b2 = box()
    assert abs(b2['width'] - b1['width'] - 80) <= 2 and abs(b2['height'] - b1['height'] - 60) <= 2
    page.locator('#btn-dict-close').click()
    page.locator('#btn-dict').click()
    assert box() == b2


def test_a_download_that_fails_can_be_tried_again(page, mw_source):  # noqa: F811
    text = mw_source.read_bytes()
    mw_source.unlink()
    page.locator('#btn-dict').click()
    page.locator('#dict-word').fill('agni')
    page.locator('#dict-word').press('Enter')
    page.locator('#dict-body .error', has_text='could not be downloaded').wait_for()
    mw_source.write_bytes(text)
    page.locator('#btn-dict-retry').click()
    headword(page).wait_for()
    assert headword(page).inner_text() == 'agni'

"""Questions with named buttons in place of OK and Cancel, and the unsaved mark in the tab's title,
in a real browser.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import time

import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from test_browser_several import SECTION, SLOW, browser, page  # noqa: E402,F401 - fixtures
from test_browser_apparatus import open_passage, status  # noqa: E402

LOG = 'window.__editor.S.log.length'
TEXT = "id => window.__editor.S.byId.get(id).textContent"


def question(page):
    dlg = page.locator('#ask-dialog[open]')
    dlg.wait_for()
    return dlg


def answer(page, name):
    question(page).locator(f'button[data-answer="{name}"]').click()
    page.locator('#ask-dialog[open]').wait_for(state='detached')


def labels(page):
    return question(page).locator('#ask-buttons button').all_inner_texts()


def use_reading(page, pid, kind='use'):
    """Click the first "use" (or "omit") of the passage's apparatus; False if there is none."""
    open_passage(page, pid)
    page.wait_for_selector('#apparatus .rdg .use', state='attached', timeout=SLOW)
    btn = page.locator('#apparatus .rdg .use', has_text=kind).first
    if not btn.count():
        return False
    btn.locator('xpath=ancestor::*[contains(@class,"rdg")][1]').hover()
    btn.click()
    return True


def test_the_tab_title_marks_unsaved_changes(page):
    assert page.title() == f'{SECTION} · Saktumiva editor'
    assert use_reading(page, 'SS.3.1.1')
    page.wait_for_function(LOG + ' === 1')
    assert page.title() == f'● {SECTION} · Saktumiva editor'
    page.locator('#btn-undo').click()
    assert page.title() == f'{SECTION} · Saktumiva editor'
    page.locator('#btn-redo').click()
    assert page.title().startswith('● ')
    page.locator('#btn-save').click()
    page.wait_for_function(LOG + ' === 0')
    assert page.title() == f'{SECTION} · Saktumiva editor'
    # the settings still name the folder alone
    assert page.evaluate('window.__editor.S.section') == SECTION


def test_omitting_words_asks_with_named_buttons(page):
    ids = page.evaluate('window.__editor.S.blocks.slice(0, 12)')
    pid = next((i for i in ids if use_reading(page, i, 'omit')), None)
    if pid is None:
        pytest.skip('no reading in the first passages omits anything')
    before = page.evaluate(TEXT, pid)
    assert labels(page) == ['Keep the words', 'Remove them']
    assert 'would be taken out of the text' in question(page).inner_text()
    answer(page, 'keep')
    assert page.evaluate(LOG) == 0 and page.evaluate(TEXT, pid) == before
    assert use_reading(page, pid, 'omit')
    page.keyboard.press('Escape')                       # putting the question away decides nothing
    page.locator('#ask-dialog[open]').wait_for(state='detached')
    assert page.evaluate(LOG) == 0 and page.evaluate(TEXT, pid) == before
    assert use_reading(page, pid, 'omit')
    answer(page, 'remove')
    page.wait_for_function(LOG + ' === 1')
    assert page.evaluate(TEXT, pid) != before


def test_deleting_a_note_asks_with_named_buttons(page):
    open_passage(page, 'SS.3.1.1')
    notes = page.locator('#notes .note')
    n = notes.count()
    assert n >= 1
    notes.first.locator('button', has_text='Edit').click()
    page.locator('#btn-note-delete').click()
    assert labels(page) == ['Keep the note', 'Delete the note']
    answer(page, 'keep')
    assert page.locator('#note-dialog[open]').count() == 1 and page.evaluate(LOG) == 0     # back in the note
    page.locator('#btn-note-delete').click()
    answer(page, 'delete')
    page.wait_for_function(LOG + ' === 1')
    assert page.locator('#note-dialog[open]').count() == 0
    assert page.locator('#notes .note').count() == n - 1


def test_a_corrected_alignment_that_no_longer_fits_is_kept_or_replaced_by_name(page, sushruta):
    pid = 'SS.3.4.90cd'
    align = sushruta / SECTION / 'alignments' / f'{pid}.xml'
    open_passage(page, pid)
    page.locator('#btn-align').click()
    page.wait_for_selector('#al-table button[data-op="merge"]')
    page.locator('#al-table button[data-op="merge"]').first.click()
    page.locator('#btn-al-save').click()
    page.wait_for_function('document.querySelector("#aligner").hidden')
    assert status(page) == 'from your corrected alignment'
    corrected = align.read_text(encoding='utf-8')
    assert 'hand-corrected' in corrected
    edition = sushruta / SECTION / page.evaluate('window.__editor.S.editionFile')
    on_disk = edition.read_bytes()

    # a change to the text: the corrected alignment no longer fits it
    assert use_reading(page, pid)
    page.wait_for_function(LOG + ' === 1')
    page.locator('#btn-save').click()
    assert labels(page) == ['Do not save yet', 'Keep my corrected alignment', 'Replace with a fresh collation']
    page.keyboard.press('Control+s')                    # no second save starts behind the question
    assert page.locator('#ask-dialog[open]').count() == 1
    answer(page, 'cancel')
    assert page.evaluate(LOG) == 1 and edition.read_bytes() == on_disk      # nothing saved

    page.locator('#btn-save').click()
    answer(page, 'keep')
    page.wait_for_function(LOG + ' === 0')
    assert edition.read_bytes() != on_disk
    assert align.read_text(encoding='utf-8') == corrected                   # the corrected file is as it was

    # a second change, and this time a fresh collation takes its place
    assert use_reading(page, pid)
    page.wait_for_function(LOG + ' === 1')
    page.locator('#btn-save').click()
    answer(page, 'replace')
    page.wait_for_function(LOG + ' === 0')
    for _ in range(100):
        if 'hand-corrected' not in align.read_text(encoding='utf-8'):
            break
        time.sleep(0.2)
    assert 'hand-corrected' not in align.read_text(encoding='utf-8')

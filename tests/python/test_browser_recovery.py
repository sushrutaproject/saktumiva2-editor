"""Unsaved changes are kept safe, in a real browser: restored after the window is closed or the
browser crashes, and saved as a copy when the file has changed on disk.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from test_browser_several import SECTION, SLOW, browser, page  # noqa: E402,F401 - fixtures

PID = 'SS.3.1.1'
READY = 'window.__editor && window.__editor.S.current && window.__editor.S.collator'
TEXT = "id => window.__editor.S.byId.get(id).textContent"
DIRTY = "() => [...window.__editor.computeDirty()]"


def edit(page):
    """Adopt a variant reading in the passage: one unsaved change. Returns the passage text after it."""
    page.locator(f'.pitem[data-id="{PID}"]').click()
    page.wait_for_selector('#apparatus .rdg .use', state='attached', timeout=SLOW)
    before = page.evaluate(TEXT, PID)
    rdg = page.locator('#apparatus .app .rdg').first
    rdg.hover()
    rdg.locator('.use').click()
    page.wait_for_function('window.__editor.S.log.length === 1')
    after = page.evaluate(TEXT, PID)
    assert after != before
    return before, after


def keep(page):
    page.evaluate('window.__editor.keepRecovery()')
    page.wait_for_function("fetch('/api/recovery').then(r => r.json()).then(j => !!j.recovery)")


def reopen(page):
    page.reload()                       # the page fixture agrees to "leave with unsaved changes?"
    page.wait_for_function(READY)


def answer(page, name):
    page.locator('#ask-dialog[open]').wait_for()
    page.locator(f'#ask-dialog button[data-answer="{name}"]').click()


def test_unsaved_changes_come_back_after_the_window_is_closed(page, server, sushruta):
    edition = sushruta / SECTION / server.get('/api/config')[1]['config']['edition']
    on_disk = edition.read_bytes()
    before, after = edit(page)
    log, dirty = page.evaluate('window.__editor.S.log'), page.evaluate(DIRTY)
    keep(page)
    assert edition.read_bytes() == on_disk                      # kept, not saved
    reopen(page)
    # the changes are named, and nothing is restored until asked for
    dlg = page.locator('#ask-dialog')
    dlg.wait_for()
    assert '1 unsaved change' in dlg.inner_text() and log[0] in dlg.inner_text()
    assert page.evaluate(TEXT, PID) == before
    answer(page, 'restore')
    assert page.evaluate(TEXT, PID) == after
    assert page.evaluate('window.__editor.S.log') == log
    assert page.evaluate(DIRTY) == dirty == [PID]               # that passage and no other counts as changed
    assert page.locator('#status').inner_text() == '1 unsaved change'
    # restored changes are saved like any others, and then there is nothing more to restore
    page.locator('#btn-save').click()
    page.wait_for_function('window.__editor.S.log.length === 0')
    saved = edition.read_bytes()
    assert saved != on_disk
    page.wait_for_function("fetch('/api/recovery').then(r => r.json()).then(j => !j.recovery)")
    reopen(page)
    assert page.locator('#ask-dialog[open]').count() == 0
    assert page.evaluate(TEXT, PID) == after and edition.read_bytes() == saved


def test_restored_changes_can_be_undone_and_discarded_ones_are_gone(page, server):
    before, after = edit(page)
    keep(page)
    reopen(page)
    answer(page, 'restore')
    assert page.evaluate(TEXT, PID) == after
    page.locator('#btn-undo').click()
    assert page.evaluate(TEXT, PID) == before and page.evaluate('window.__editor.S.log.length') == 0
    # a new change, this time thrown away when it is offered
    edit(page)
    keep(page)
    reopen(page)
    answer(page, 'discard')
    assert page.evaluate(TEXT, PID) == before
    page.wait_for_function("fetch('/api/recovery').then(r => r.json()).then(j => !j.recovery)")
    reopen(page)
    assert page.locator('#ask-dialog[open]').count() == 0


def test_a_file_changed_on_disk_gets_a_copy_of_the_unsaved_version(page, server, sushruta):
    folder = sushruta / SECTION
    edition = folder / server.get('/api/config')[1]['config']['edition']
    before, after = edit(page)
    mine = page.evaluate('window.__editor.buildRaw().content')
    theirs = edition.read_text(encoding='utf-8').replace('</TEI>', '<!-- changed in another editor -->\n</TEI>')
    edition.write_text(theirs, encoding='utf-8')
    # Save is refused, says why, and the changes stay in the window
    page.locator('#btn-save').click()
    dlg = page.locator('#ask-dialog')
    dlg.wait_for()
    assert 'has changed on disk' in dlg.inner_text() and 'was not saved' in dlg.inner_text()
    answer(page, 'later')
    assert page.evaluate('window.__editor.S.log.length') == 1 and page.evaluate(TEXT, PID) == after
    # the second time, the version in the window is written beside the file
    page.locator('#btn-save').click()
    answer(page, 'copy')
    page.wait_for_function("document.querySelector('#toast').textContent.includes('.unsaved-')")
    copies = list(folder.glob(edition.stem + '.unsaved-*' + edition.suffix))
    assert len(copies) == 1 and copies[0].read_text(encoding='utf-8') == mine
    assert edition.read_text(encoding='utf-8') == theirs
    # with the copy made, a reload brings the new file and no further question
    reopen(page)
    assert page.locator('#ask-dialog[open]').count() == 0
    assert page.evaluate(TEXT, PID) == before


def test_changes_kept_for_an_older_version_of_the_file_are_offered_as_a_copy(page, server, sushruta):
    folder = sushruta / SECTION
    edition = folder / server.get('/api/config')[1]['config']['edition']
    before, after = edit(page)
    mine = page.evaluate('window.__editor.buildRaw().content')
    keep(page)
    edition.write_text(edition.read_text(encoding='utf-8').replace('</TEI>', '<!-- newer -->\n</TEI>'), encoding='utf-8')
    reopen(page)
    dlg = page.locator('#ask-dialog')
    dlg.wait_for()
    assert 'cannot be put back' in dlg.inner_text()
    assert dlg.locator('button[data-answer="restore"]').count() == 0
    answer(page, 'copy')
    page.wait_for_function("document.querySelector('#toast').textContent.includes('.unsaved-')")
    copies = list(folder.glob(edition.stem + '.unsaved-*' + edition.suffix))
    assert len(copies) == 1 and copies[0].read_text(encoding='utf-8') == mine
    assert page.evaluate(TEXT, PID) == before and page.evaluate('window.__editor.S.log.length') == 0

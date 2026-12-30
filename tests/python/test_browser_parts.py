"""The parts of the editing screen that live in files of their own (Publish, Settings and History, Data
export, Help) are loaded and wired to their buttons, in a real browser.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from test_browser_several import SECTION, SLOW, browser, page  # noqa: E402,F401 - fixtures
from test_browser_apparatus import open_passage  # noqa: E402


@pytest.fixture()
def errors(page):
    seen = []
    page.on('pageerror', lambda e: seen.append(str(e)))        # an exception in the page's own code
    return seen


def file_menu(page, item):
    """Choose an item of the File menu."""
    page.locator('#btn-file-menu').click()
    page.locator(item).click()
    assert page.locator('#file-menu [role="menu"]').is_hidden()          # the menu closes behind the choice


def test_the_file_menu_holds_publish_history_and_data_export(page):
    bar = page.locator('#topbar')
    assert bar.locator(':scope > button:visible, :scope > .menu > button:visible').all_inner_texts() == [
        '☰', 'Undo', 'Redo', 'Save', 'File ▾', 'Dictionary', 'Settings', 'Projects', 'Help ▾', '☰']
    items = page.locator('#file-menu [role="menu"]')
    assert items.is_hidden()
    page.locator('#btn-file-menu').click()
    assert items.locator('button').all_inner_texts() == ['Publish…', 'History', 'PDF of this chapter…', 'NEXUS for SplitsTree…']
    assert page.evaluate('document.activeElement.id') == 'btn-publish'  # the keyboard works: arrows, Enter, Esc
    page.keyboard.press('ArrowDown')
    assert page.evaluate('document.activeElement.id') == 'btn-history'
    page.keyboard.press('Escape')
    assert items.is_hidden() and page.evaluate('document.activeElement.id') == 'btn-file-menu'
    # it fits a narrow laptop window without the bar's buttons being cut off
    page.set_viewport_size({'width': 1024, 'height': 700})
    box = page.locator('#btn-toggle-right').bounding_box()
    assert box['x'] + box['width'] <= 1024


def test_every_part_of_the_screen_is_loaded(page, server):
    for name in ('main', 'core', 'publish', 'settings', 'dataexport', 'dictionary', 'help'):
        st, body = server.get(f'/{name}.mjs')
        assert st == 200 and body, name
    loaded = page.evaluate("performance.getEntriesByType('resource').map(r => r.name.split('/').pop())")
    for name in ('core.mjs', 'publish.mjs', 'settings.mjs', 'dataexport.mjs', 'help.mjs'):
        assert name in loaded


def test_settings_history_and_help_open(page, errors):
    page.locator('#btn-info').click()
    page.locator('#info-dialog[open]').wait_for()
    body = page.locator('#info-body').text_content()            # (the Files table is folded away at first)
    assert 'Section folder' in body and SECTION in body and 'Variants to leave out of the apparatus' in body
    page.keyboard.press('Escape')
    file_menu(page, '#btn-history')
    page.locator('#info-dialog[open]').wait_for()
    page.keyboard.press('Escape')
    page.locator('#help-menu [aria-haspopup]').click()
    page.locator('#btn-help').click()
    page.locator('#info-dialog[open]').wait_for()
    assert 'Choosing readings' in page.locator('#info-body').inner_text()
    page.keyboard.press('Escape')
    assert errors == []


def test_data_export_dialogs_open_and_nexus_is_made_for_a_passage(page, errors):
    open_passage(page, 'SS.3.1.1')
    file_menu(page, '#btn-export-pdf')
    page.locator('#pdf-dialog[open]').wait_for()
    page.locator('#btn-pdf-cancel').click()
    file_menu(page, '#btn-export-nexus')
    page.locator('#nexus-dialog[open]').wait_for()
    assert page.locator('#nexus-wits input').count() > 0          # the witnesses to choose from
    page.locator('input[name="nexus-scope"][value="current"]').check()
    with page.expect_download(timeout=SLOW) as dl:
        page.locator('#btn-nexus-go').click()
    assert dl.value.suggested_filename.endswith('.nex')
    assert open(dl.value.path(), encoding='utf-8').read().upper().startswith('#NEXUS')
    assert errors == []


def tex_answer(page, there):
    """The server's answer to "is there TeX on this computer?", whatever this computer has."""
    page.unroute('**/api/tex')
    page.route('**/api/tex', lambda route: route.fulfill(
        json={'xelatex': True, 'path': '/tex/xelatex', 'version': 'XeTeX'} if there else
             {'xelatex': False, 'reason': 'XeLaTeX was not found on this computer.'}))


def test_without_tex_make_pdf_is_greyed_out(page, errors):
    open_passage(page, 'SS.3.1.1')
    go, note = page.locator('#btn-pdf-go'), page.locator('#pdf-notex')
    tex_answer(page, False)
    file_menu(page, '#btn-export-pdf')                    # the dialog asks again each time it opens
    page.locator('#pdf-dialog[open]').wait_for()
    note.wait_for(state='visible')
    assert 'TeX installation required' in note.inner_text() and 'LaTeX source' in note.inner_text()
    assert go.get_attribute('aria-disabled') == 'true' and go.get_attribute('title') == 'TeX installation required'
    assert float(go.evaluate('b => getComputedStyle(b).opacity')) < 1          # greyed out
    assert page.locator('#btn-pdf-source').is_enabled()                       # the LaTeX source can still be saved
    assert 'TeX installation required' in page.locator('#btn-export-pdf').get_attribute('title')
    go.click(force=True)                                                      # a click does nothing
    page.wait_for_timeout(300)
    assert page.locator('#pdf-progress').is_hidden() and page.locator('#pdf-status').inner_text() == ''
    page.locator('#btn-pdf-cancel').click()
    # TeX installed meanwhile: found when the dialog opens again
    tex_answer(page, True)
    file_menu(page, '#btn-export-pdf')
    page.locator('#pdf-dialog[open]').wait_for()
    note.wait_for(state='hidden')
    assert go.get_attribute('aria-disabled') is None and not go.get_attribute('title')
    assert 'TeX installation required' not in (page.locator('#btn-export-pdf').get_attribute('title') or '')
    page.locator('#btn-pdf-cancel').click()
    assert errors == []


def github_answer(page, there):
    """The server's answer to "are the XML files in a repository on GitHub?", whatever the test folder has."""
    page.unroute('**/api/github')
    page.route('**/api/github', lambda route: route.fulfill(
        json={'github': True, 'repo': 'owner/edition', 'remote': 'origin'} if there else
             {'github': False, 'reason': 'The git repository of the section folder has no remote on GitHub.'}))


def test_without_a_github_repository_publish_is_greyed_out(page, errors):
    go, note = page.locator('#btn-pub-start'), page.locator('#pub-nogithub')
    github_answer(page, False)
    file_menu(page, '#btn-publish')                        # the dialog asks again each time it opens
    page.locator('#publish-dialog[open]').wait_for()
    note.wait_for(state='visible')
    text = note.inner_text()
    assert 'GitHub repository required' in text and 'no remote on GitHub' in text and 'tutorial' in text
    assert go.get_attribute('aria-disabled') == 'true' and go.get_attribute('title') == 'GitHub repository required'
    assert float(go.evaluate('b => getComputedStyle(b).opacity')) < 1          # greyed out
    assert 'GitHub repository required' in page.locator('#btn-publish').get_attribute('title')
    go.click(force=True)                                                      # a click does nothing
    page.wait_for_timeout(300)
    assert go.is_visible() and page.locator('#pub-status').inner_text() == ''
    assert page.evaluate('window.__editor.S.mode') == 'read'
    page.locator('#btn-pub-cancel').click()
    # the repository connected to GitHub meanwhile: found when the dialog opens again
    github_answer(page, True)
    file_menu(page, '#btn-publish')
    page.locator('#publish-dialog[open]').wait_for()
    note.wait_for(state='hidden')
    assert go.get_attribute('aria-disabled') is None and not go.get_attribute('title')
    assert 'GitHub repository required' not in (page.locator('#btn-publish').get_attribute('title') or '')
    page.locator('#btn-pub-cancel').click()
    assert errors == []


def test_publish_opens_and_refuses_while_there_are_unsaved_changes(page, errors):
    file_menu(page, '#btn-publish')
    page.locator('#publish-dialog[open]').wait_for()
    assert 'Your edition file itself is not changed' in page.locator('#pub-intro').inner_text()
    page.locator('#btn-pub-cancel').click()
    page.locator('#publish-dialog[open]').wait_for(state='detached')
    # with an unsaved change, Publish says so and opens nothing (it uses the main file's state and helpers)
    page.evaluate("window.__editor.S.log.push('a change')")
    file_menu(page, '#btn-publish')
    page.wait_for_function("document.querySelector('#toast').textContent.includes('Save your changes first')")
    assert page.locator('#publish-dialog[open]').count() == 0
    page.evaluate('window.__editor.S.log.pop()')
    assert errors == []

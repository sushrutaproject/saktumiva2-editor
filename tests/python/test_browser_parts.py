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


def test_every_part_of_the_screen_is_loaded(page, server):
    for name in ('main', 'core', 'publish', 'settings', 'dataexport', 'help'):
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
    page.locator('#btn-history').click()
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
    page.locator('#export-menu [aria-haspopup]').click()
    page.locator('#btn-export-pdf').click()
    page.locator('#pdf-dialog[open]').wait_for()
    page.locator('#btn-pdf-cancel').click()
    page.locator('#export-menu [aria-haspopup]').click()
    page.locator('#btn-export-nexus').click()
    page.locator('#nexus-dialog[open]').wait_for()
    assert page.locator('#nexus-wits input').count() > 0          # the witnesses to choose from
    page.locator('input[name="nexus-scope"][value="current"]').check()
    with page.expect_download(timeout=SLOW) as dl:
        page.locator('#btn-nexus-go').click()
    assert dl.value.suggested_filename.endswith('.nex')
    assert open(dl.value.path(), encoding='utf-8').read().upper().startswith('#NEXUS')
    assert errors == []


def test_publish_opens_and_refuses_while_there_are_unsaved_changes(page, errors):
    page.locator('#btn-publish').click()
    page.locator('#publish-dialog[open]').wait_for()
    assert 'Your edition file itself is not changed' in page.locator('#pub-intro').inner_text()
    page.locator('#btn-pub-cancel').click()
    page.locator('#publish-dialog[open]').wait_for(state='detached')
    # with an unsaved change, Publish says so and opens nothing (it uses the main file's state and helpers)
    page.evaluate("window.__editor.S.log.push('a change')")
    page.locator('#btn-publish').click()
    page.wait_for_function("document.querySelector('#toast').textContent.includes('Save your changes first')")
    assert page.locator('#publish-dialog[open]').count() == 0
    page.evaluate('window.__editor.S.log.pop()')
    assert errors == []

"""A working file named in the old way (…_new.xml) is renamed …_working.xml when asked, in a real browser.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import json
import subprocess

import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from test_browser_several import SECTION, browser  # noqa: E402,F401 - fixtures

OLD, NEW = 'provisional-edition_sarirasthana_new.xml', 'provisional-edition_sarirasthana_working.xml'
READY = 'window.__editor && window.__editor.S.current'


def asked(page):
    dlg = page.locator('#ask-dialog[open]')
    dlg.wait_for()
    return dlg


def answer(page, name):
    asked(page).locator(f'button[data-answer="{name}"]').click()
    page.locator('#ask-dialog[open]').wait_for(state='detached')


def test_the_old_style_working_file_is_renamed_when_asked(browser, server, sushruta):
    folder = sushruta / SECTION
    st, r = server.post('/api/open', {'folder': str(folder)})
    assert st == 200, r
    ctx = browser.new_context(viewport={'width': 1400, 'height': 900})
    page = ctx.new_page()
    page.goto(server.base + '/')
    page.wait_for_function(READY)
    # asked when the section is opened; "Not now" changes nothing and asks again next time
    dlg = asked(page)
    assert NEW in dlg.inner_text() and 'provisional-edition_sarirasthana.xml' in dlg.inner_text()
    answer(page, 'later')
    assert (folder / OLD).exists() and not (folder / NEW).exists()
    page.reload()
    page.wait_for_function(READY)
    # "Keep the old name": not asked again in this browser
    answer(page, 'keep')
    page.reload()
    page.wait_for_function(READY)
    page.wait_for_timeout(500)
    assert page.locator('#ask-dialog[open]').count() == 0
    # Settings > Files still offers it
    page.locator('#btn-info').click()
    page.locator('#info-dialog summary', has_text='Files').click()
    page.locator('#btn-rename-working').click()
    answer(page, 'rename')
    page.wait_for_function(f"window.__editor && window.__editor.S.editionFile === '{NEW}' && window.__editor.S.current")
    assert 'Renamed' in page.locator('#toast').inner_text() and 'git commit' in page.locator('#toast').inner_text()
    assert NEW in page.locator('#section').inner_text()
    assert (folder / NEW).exists() and not (folder / OLD).exists()
    assert json.loads((folder / 'editor.config.json').read_text(encoding='utf-8'))['edition'] == NEW
    log = subprocess.run(['git', 'log', '-1', '--format=%s'], cwd=sushruta, capture_output=True, text=True).stdout
    assert log.startswith('Working file renamed')
    # and the editor no longer asks
    page.reload()
    page.wait_for_function(READY)
    page.wait_for_timeout(500)
    assert page.locator('#ask-dialog[open]').count() == 0
    ctx.close()

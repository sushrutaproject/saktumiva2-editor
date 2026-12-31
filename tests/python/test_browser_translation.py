"""The translation window, in a real browser. Skipped unless Playwright is installed (see test_browser_several.py)."""
import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from translation_sample import translated  # noqa: E402,F401 - fixture
from test_browser_several import browser, item, page  # noqa: E402,F401 - fixtures


def body(page):
    return page.locator('#trans-body')


def test_no_button_without_a_translation(page):  # noqa: F811
    assert page.locator('#btn-trans').is_hidden()
    page.keyboard.press('t')
    assert page.locator('#trans-panel').is_hidden()


def test_opens_follows_and_closes(translated, page):  # noqa: F811
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.locator('#btn-trans').wait_for()
    assert page.locator('#trans-panel').is_hidden()             # closed until it is asked for
    item(page, 'SS.3.2.3').click()
    page.keyboard.press('t')
    body(page).locator('.t-gls', has_text='Indian kudzu').wait_for()
    assert body(page).locator('.t-gls').first.get_attribute('title') == 'vidārī'
    assert body(page).locator('.t-dev').inner_text() == 'pibet'
    body(page).locator('.t-fn').click()
    assert body(page).locator('.t-note.lit').count() == 1

    page.locator('#btn-script').click()                         # Devanagari, as for the text
    page.wait_for_function("document.querySelector('.t-dev')?.textContent === 'पिबेत्'")
    page.locator('#btn-script').click()

    item(page, 'SS.3.2.4').click()                              # it follows the passage
    body(page).locator('.t-li').first.wait_for()
    item(page, 'SS.3.2.2').click()
    body(page).get_by_text('no translation with this number').wait_for()
    item(page, 'SS.3.10.1').click()
    body(page).get_by_text('This chapter is not starred').wait_for()

    item(page, 'SS.3.2.10.add2').click()                        # several passages, translated together
    item(page, 'SS.3.2.10.add3').click(modifiers=['Shift'])
    body(page).get_by_text('Translated together with a passage above.').wait_for()
    assert body(page).locator('.t-pid').all_inner_texts() == ['SS.3.2.10.add2', 'SS.3.2.10.add3']

    page.locator('#btn-trans-close').click()
    assert page.locator('#trans-panel').is_hidden()
    assert page.evaluate('window.__editor.S.log.length') == 0
    assert errors == []


def test_a_change_in_the_latex_is_shown_on_coming_back(translated, page):  # noqa: F811
    page.locator('#btn-trans').wait_for()
    item(page, 'SS.3.2.1').click()
    page.locator('#btn-trans').click()
    body(page).get_by_text('Now the chapter').wait_for()
    f = translated / 'chapters' / 'translation 3-02.tex'
    f.write_text(f.read_text(encoding='utf-8').replace('Now the chapter', 'Here begins the chapter'), encoding='utf-8')
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    body(page).get_by_text('Here begins the chapter').wait_for()


def test_a_star_in_sthanas_yml_is_enough(translated, sushruta, page):  # noqa: F811
    page.locator('#btn-trans').wait_for()
    (translated / 'chapters' / 'translation 3-10.tex').write_text('\\begin{translation}\\item[1] Ten.\\end{translation}', encoding='utf-8')
    item(page, 'SS.3.10.1').click()
    page.locator('#btn-trans').click()
    body(page).get_by_text('This chapter is not starred').wait_for()
    (sushruta / '_data').mkdir()
    (sushruta / '_data' / 'sthanas.yml').write_text('- code: 3\n  starred: [2, 10]\n', encoding='utf-8')
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    body(page).get_by_text('Ten.').wait_for()
    assert body(page).locator('.t-unchecked').count() == 1      # its numbers have not been compared with the edition's
    item(page, 'SS.3.2.1').click()
    body(page).get_by_text('Now the chapter').wait_for()
    assert body(page).locator('.t-unchecked').count() == 0

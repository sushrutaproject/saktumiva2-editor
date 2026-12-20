"""The manuscript image in a window of its own, which can be moved (by its title bar) and resized (at any edge
or corner) while the text stays in view, and zoomed in to the photograph's own resolution and beyond, in a real browser. The archive's IIIF server is stood in for by a small manifest and image
served by the test, so no internet is needed.

Skipped unless Playwright is installed (see test_browser_several.py).
"""
import json
import re
import struct
import zlib

import pytest

sync_api = pytest.importorskip('playwright.sync_api')

from test_browser_several import SECTION, SLOW, browser, page  # noqa: E402,F401 - fixtures
from test_browser_apparatus import open_passage  # noqa: E402

PANEL = '#image-panel'


def png(width=400, height=600):
    """A plain grey PNG."""
    row = b'\x00' + b'\x80\x80\x80' * width
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(row * height)) + chunk(b'IEND', b''))


IMAGE = 'https://images.example/page.png'


def manifest(n=100):
    """A IIIF 2 manifest of n canvases, each the same simple image (level 0: no tiles)."""
    canvas = {'width': 400, 'height': 600, 'images': [{'resource': {
        '@id': IMAGE, 'service': {'@id': 'https://images.example/page', 'profile': 'http://iiif.io/api/image/2/level0.json'}}}]}
    return {'sequences': [{'canvases': [canvas] * n}]}


@pytest.fixture
def errors(page):
    seen = []
    page.on('pageerror', lambda e: seen.append(str(e)))
    return seen


@pytest.fixture
def image(page):
    """Opens the page image of the first witness that has one, from the stand-in IIIF server."""
    page.route(re.compile(r'^https://(iiif\.archive\.org|iiif\.wellcomecollection\.org)/'),
               lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(manifest())))
    page.route(IMAGE, lambda r: r.fulfill(status=200, content_type='image/png', body=png()))
    open_passage(page, 'SS.3.1.1')
    page.locator('#witnesses .whead button', has_text=re.compile(r'^image')).first.click()
    page.locator(f'{PANEL}:visible').wait_for()
    page.locator('#viewer .openseadragon-canvas').wait_for(timeout=SLOW)
    return page.locator(PANEL)


def box(page):
    return page.locator(PANEL).bounding_box()


def drag_title(page, dx, dy):
    t = page.locator('#image-title').bounding_box()
    x, y = t['x'] + 20, t['y'] + t['height'] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=5)
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


def drag_grip(page, edge, dx, dy):
    g = page.locator(f'{PANEL} .grip-{edge}').bounding_box()
    x, y = g['x'] + g['width'] / 2, g['y'] + g['height'] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=5)
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


MAX_ZOOM = '(() => { const v = window.__editor.viewer.viewport; return v.viewportToImageZoom(v.getMaxZoom()); })()'


def test_the_image_zooms_in_as_far_in_any_window(page, image):
    """Fully zoomed in, one pixel of the photograph is 4 on the screen, in the column and in the window alike
    (before, the limit was a zoom level relative to the viewer's width, so a narrower viewer allowed less)."""
    page.wait_for_function('window.__editor.viewer && window.__editor.viewer.world.getItemCount() > 0')
    assert abs(page.evaluate(MAX_ZOOM) - 4) < 0.05
    page.locator('#btn-image-float').click()
    page.wait_for_timeout(300)                     # the viewer notices its new size
    assert abs(page.evaluate(MAX_ZOOM) - 4) < 0.05


def test_the_image_window_can_be_moved_and_put_back(page, image, errors):
    float_btn = page.locator('#btn-image-float')
    assert float_btn.inner_text() == 'Enlarge'
    docked = box(page)
    float_btn.click()
    assert 'floating' in image.get_attribute('class')
    assert page.evaluate(f"document.querySelector('{PANEL}').parentElement === document.body")
    assert float_btn.inner_text() == 'Dock'
    b0 = box(page)
    assert b0['width'] > docked['width'] and b0['height'] > docked['height']     # larger than in the column

    # dragged by its title bar
    drag_title(page, -500, 120)
    b1 = box(page)
    assert abs(b1['x'] - (b0['x'] - 500)) <= 2 and abs(b1['y'] - (b0['y'] + 120)) <= 2
    assert abs(b1['width'] - b0['width']) <= 1                                      # same size

    # it cannot be lost above the top of the screen
    title_y = page.locator('#image-title').bounding_box()['y']
    drag_title(page, 0, -(title_y + 5))     # the pointer to the very top: the window's top edge would go above it
    assert box(page)['y'] == 0
    drag_title(page, 0, 150)

    # resized at its left edge (the right edge stays) and at its lower left corner
    b = box(page)
    drag_grip(page, 'w', -100, 0)
    r = box(page)
    assert abs(r['x'] - (b['x'] - 100)) <= 2 and abs(r['width'] - (b['width'] + 100)) <= 2
    assert abs((r['x'] + r['width']) - (b['x'] + b['width'])) <= 2 and abs(r['height'] - b['height']) <= 1
    drag_grip(page, 'sw', 60, -80)
    r2 = box(page)
    assert abs(r2['width'] - (r['width'] - 60)) <= 2 and abs(r2['height'] - (r['height'] - 80)) <= 2
    assert abs(r2['y'] - r['y']) <= 1

    # dragging the image itself moves the image in the window, not the window
    b2 = box(page)
    v = page.locator('#viewer').bounding_box()
    page.mouse.move(v['x'] + v['width'] / 2, v['y'] + v['height'] / 2)
    page.mouse.down()
    page.mouse.move(v['x'] + v['width'] / 2 + 80, v['y'] + v['height'] / 2 + 80, steps=5)
    page.mouse.up()
    assert box(page) == b2

    # the text can be worked on beside it, and hiding the witnesses column does not hide the image
    page.locator('#btn-toggle-right').click()
    assert page.locator('#right').is_hidden() and image.is_visible()

    # back beside the witnesses, which come back too
    float_btn.click()
    assert 'floating' not in (image.get_attribute('class') or '')
    assert page.evaluate(f"document.querySelector('{PANEL}').parentElement.id") == 'right'
    assert page.locator('#right').is_visible() and image.is_visible()
    assert float_btn.inner_text() == 'Enlarge'

    # enlarged again, it opens where it was left
    float_btn.click()
    b3 = box(page)
    assert abs(b3['x'] - b2['x']) <= 2 and abs(b3['y'] - b2['y']) <= 2

    # × closes it, enlarged or not; the next image opens in the window
    page.locator('#btn-image-close').click()
    assert image.is_hidden()
    page.locator('#witnesses .whead button', has_text=re.compile(r'^image')).first.click()
    page.locator(f'{PANEL}:visible').wait_for()
    assert 'floating' in image.get_attribute('class')
    assert errors == []


def test_the_viewers_full_page_button_opens_the_movable_window(page, image, errors):
    page.locator('#viewer').hover()
    page.locator('#viewer [title="Toggle full page"]').click()
    assert 'floating' in image.get_attribute('class')
    assert page.evaluate('document.fullscreenElement') is None            # not the whole screen any more
    assert page.locator('#passage').is_visible()
    page.locator('#viewer').hover()
    page.locator('#viewer [title="Toggle full page"]').click()
    assert 'floating' not in (image.get_attribute('class') or '')
    assert errors == []

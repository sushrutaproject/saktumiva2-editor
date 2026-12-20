// The movable window for the manuscript image (app/floatwin.mjs): where it opens, how it is kept on screen,
// dragging it by its title bar and resizing it at its edges and corners.
import test from 'node:test';
import assert from 'node:assert/strict';
import { JSDOM } from 'jsdom';
import { fitBox, defaultBox, makeDraggable, makeResizable, resizeBox, placeBox, KEEP, MIN, EDGES } from '../../src/saktumiva_editor/app/floatwin.mjs';

test('a box that fits the screen is left as it is', () => {
  const b = {left: 100, top: 50, width: 600, height: 400};
  assert.deepEqual(fitBox(b, 1400, 900), b);
});

test('the title bar never leaves the screen, and some of the window always stays on it', () => {
  assert.equal(fitBox({left: 0, top: -200, width: 600, height: 400}, 1400, 900).top, 0);             // not above the top
  assert.equal(fitBox({left: 0, top: 5000, width: 600, height: 400}, 1400, 900).top, 900 - KEEP);    // not below the bottom
  assert.equal(fitBox({left: -5000, top: 0, width: 600, height: 400}, 1400, 900).left, KEEP - 600);  // a strip on the left
  assert.equal(fitBox({left: 5000, top: 0, width: 600, height: 400}, 1400, 900).left, 1400 - KEEP);  // a strip on the right
});

test('a window larger than the screen, or too small to use, is resized', () => {
  const big = fitBox({left: 0, top: 0, width: 3000, height: 2000}, 1400, 900);
  assert.equal(big.width, 1400); assert.equal(big.height, 900);
  const small = fitBox({left: 0, top: 0, width: 10, height: 10}, 1400, 900);
  assert.ok(small.width >= 240 && small.height >= 160);
  // a remembered box that is no box at all still gives one
  const none = fitBox({}, 1400, 900);
  assert.ok(none.width >= 240 && none.height >= 160);
});

test('the window first opens large, on the right, clear of the middle of the screen', () => {
  const b = defaultBox(1400, 900);
  assert.ok(b.width >= 600 && b.height >= 600);
  assert.ok(b.left > 1400 / 3 && b.left + b.width <= 1400);
  assert.deepEqual(fitBox(b, 1400, 900), b);
});

function screen() {
  const dom = new JSDOM(`<body><div id="p" class="floating"><div class="panel-head"><h2>Image</h2><button>×</button></div><div id="viewer"></div></div></body>`);
  const {window} = dom, doc = window.document, p = doc.getElementById('p');
  placeBox(p, {left: 300, top: 100, width: 500, height: 400});
  const moved = [];
  makeDraggable(p, p.querySelector('.panel-head'), b => moved.push(b));
  makeResizable(p, b => moved.push(b));
  const fire = (target, type, x, y) => target.dispatchEvent(new window.PointerEvent(type,
    {bubbles: true, cancelable: true, button: 0, pointerId: 1, clientX: x, clientY: y}));
  return {window, doc, p, moved, fire};
}

test('dragging the title bar moves the window', () => {
  const {doc, p, moved, fire} = screen();
  fire(p.querySelector('h2'), 'pointerdown', 400, 110);
  assert.ok(doc.body.classList.contains('dragging-window'));
  fire(doc.body, 'pointermove', 250, 160);    // the pointer may be anywhere while dragging
  assert.equal(p.style.left, '150px'); assert.equal(p.style.top, '150px');
  fire(doc.body, 'pointerup', 250, 160);
  assert.ok(!doc.body.classList.contains('dragging-window'));
  assert.deepEqual(moved, [{left: 150, top: 150, width: 500, height: 400}]);
  // after the drag the pointer moves without moving the window
  fire(doc.body, 'pointermove', 900, 500);
  assert.equal(p.style.left, '150px');
});

test('a drag cannot take the title bar off the screen', () => {
  const {window, doc, p, fire} = screen();
  fire(p.querySelector('h2'), 'pointerdown', 400, 110);
  fire(doc.body, 'pointermove', 400, -500);
  assert.equal(p.style.top, '0px');
  fire(doc.body, 'pointermove', 400, 99999);
  assert.equal(p.style.top, window.innerHeight - KEEP + 'px');
  fire(doc.body, 'pointerup', 0, 0);
});

test('the buttons in the title bar do not start a drag, nor does a window that is not floating', () => {
  const {doc, p, moved, fire} = screen();
  fire(p.querySelector('button'), 'pointerdown', 400, 110);
  fire(doc.body, 'pointermove', 100, 300);
  fire(doc.body, 'pointerup', 100, 300);
  assert.equal(p.style.left, '300px');
  p.classList.remove('floating');
  fire(p.querySelector('h2'), 'pointerdown', 400, 110);
  fire(doc.body, 'pointermove', 100, 300);
  fire(doc.body, 'pointerup', 100, 300);
  assert.equal(p.style.left, '300px');
  assert.deepEqual(moved, []);
});

const B = {left: 300, top: 100, width: 500, height: 400};

test('each edge resizes from its own side, the opposite side staying put', () => {
  assert.deepEqual(resizeBox(B, 'e', 50, 0, 1400, 900), {left: 300, top: 100, width: 550, height: 400});
  assert.deepEqual(resizeBox(B, 'w', -50, 0, 1400, 900), {left: 250, top: 100, width: 550, height: 400});
  assert.deepEqual(resizeBox(B, 's', 0, 30, 1400, 900), {left: 300, top: 100, width: 500, height: 430});
  assert.deepEqual(resizeBox(B, 'n', 0, -30, 1400, 900), {left: 300, top: 70, width: 500, height: 430});
  assert.deepEqual(resizeBox(B, 'nw', 20, 20, 1400, 900), {left: 320, top: 120, width: 480, height: 380});
  assert.deepEqual(resizeBox(B, 'se', -20, 40, 1400, 900), {left: 300, top: 100, width: 480, height: 440});
  // moving the pointer up and down does nothing to a side edge
  assert.deepEqual(resizeBox(B, 'e', 0, 300, 1400, 900), B);
});

test('a resize stops at the smallest size and at the edges of the screen', () => {
  const small = resizeBox(B, 'w', 5000, 0, 1400, 900);
  assert.equal(small.width, MIN.width); assert.equal(small.left + small.width, 800);
  const tall = resizeBox(B, 'n', 0, -5000, 1400, 900);
  assert.equal(tall.top, 0); assert.equal(tall.top + tall.height, 500);
  assert.equal(resizeBox(B, 'e', 5000, 0, 1400, 900).width, 1100);
  assert.equal(resizeBox(B, 's', 0, 5000, 1400, 900).height, 800);
});

test('dragging a grip on an edge or a corner resizes the window', () => {
  const {doc, p, moved, fire} = screen();
  assert.deepEqual([...p.querySelectorAll('.grip')].map(g => g.dataset.edge), EDGES);
  fire(p.querySelector('.grip-w'), 'pointerdown', 300, 300);
  fire(doc.body, 'pointermove', 200, 320);
  fire(doc.body, 'pointerup', 200, 320);
  assert.deepEqual(moved, [{left: 200, top: 100, width: 600, height: 400}]);
  fire(p.querySelector('.grip-ne'), 'pointerdown', 800, 100);
  fire(doc.body, 'pointermove', 850, 60);
  fire(doc.body, 'pointerup', 850, 60);
  assert.deepEqual(moved[1], {left: 200, top: 60, width: 650, height: 440});
  // the grip on the top edge resizes; it does not move the window as the title bar would
  fire(p.querySelector('.grip-n'), 'pointerdown', 500, 60);
  fire(doc.body, 'pointermove', 500, 100);
  fire(doc.body, 'pointerup', 500, 100);
  assert.deepEqual(moved[2], {left: 200, top: 100, width: 650, height: 400});
  // a docked panel is not resized
  p.classList.remove('floating');
  fire(p.querySelector('.grip-e'), 'pointerdown', 850, 300);
  fire(doc.body, 'pointermove', 1000, 300);
  fire(doc.body, 'pointerup', 1000, 300);
  assert.equal(moved.length, 3);
});

// A panel that can float over the page as a window of its own: moved by dragging its title bar, resized at
// its lower right corner (CSS resize). Used for the manuscript image (main.mjs), so that the image can be put
// wherever it leaves the text in view. This module imports nothing from the other parts of the screen.

export const KEEP = 48;              // pixels of the window that always stay on screen, so that it can be got back
export const MIN = {width: 240, height: 160};

/** The box {left, top, width, height} made to fit a screen of vw × vh pixels: no larger than the screen, its
 * title bar never above the top or below the bottom, and never wholly off to the left or right. */
export function fitBox(box, vw, vh, keep = KEEP) {
  const width = Math.max(MIN.width, Math.min(Number(box.width) || 0, vw));
  const height = Math.max(MIN.height, Math.min(Number(box.height) || 0, vh));
  const left = Math.min(Math.max(Number(box.left) || 0, keep - width), vw - keep);
  const top = Math.min(Math.max(Number(box.top) || 0, 0), vh - keep);
  return {left: Math.round(left), top: Math.round(top), width: Math.round(width), height: Math.round(height)};
}

/** Where the window first opens: a large window on the right of the screen, where the witnesses are,
 * so that the text in the middle stays in view. */
export function defaultBox(vw, vh) {
  const width = Math.min(900, vw * 0.55), height = vh * 0.75;
  return fitBox({left: vw - width - 24, top: Math.min(64, vh * 0.1), width, height}, vw, vh);
}

/** The box as it is shown now. */
export function boxOf(panel) {
  return {left: parseFloat(panel.style.left) || 0, top: parseFloat(panel.style.top) || 0,
    width: panel.offsetWidth || parseFloat(panel.style.width) || 0, height: panel.offsetHeight || parseFloat(panel.style.height) || 0};
}

export function placeBox(panel, box) {
  Object.assign(panel.style, {left: box.left + 'px', top: box.top + 'px', width: box.width + 'px', height: box.height + 'px'});
}

/** Lets the panel be moved by dragging `handle` while the panel has the class `floating`. The buttons in the
 * handle keep working. `onMoved(box)` is called when a drag ends. */
export function makeDraggable(panel, handle, onMoved = () => {}) {
  const win = panel.ownerDocument.defaultView;
  handle.addEventListener('pointerdown', e => {
    if (e.button !== 0 || !panel.classList.contains('floating') || e.target.closest('button, a, input, select, textarea')) return;
    e.preventDefault();
    const start = {x: e.clientX, y: e.clientY, box: boxOf(panel)};
    try { handle.setPointerCapture?.(e.pointerId); } catch { /* not every pointer can be captured */ }
    panel.ownerDocument.body.classList.add('dragging-window');
    // listened to on the window, in the capture phase, so that the image viewer under the pointer cannot keep the moves
    const move = ev => {
      if (ev.pointerId !== e.pointerId) return;
      const b = fitBox({...start.box, left: start.box.left + ev.clientX - start.x, top: start.box.top + ev.clientY - start.y},
        win.innerWidth, win.innerHeight);
      panel.style.left = b.left + 'px'; panel.style.top = b.top + 'px';
    };
    const end = ev => {
      if (ev.pointerId !== e.pointerId) return;
      win.removeEventListener('pointermove', move, true);
      win.removeEventListener('pointerup', end, true);
      win.removeEventListener('pointercancel', end, true);
      panel.ownerDocument.body.classList.remove('dragging-window');
      onMoved(boxOf(panel));
    };
    win.addEventListener('pointermove', move, true);
    win.addEventListener('pointerup', end, true);
    win.addEventListener('pointercancel', end, true);
  });
}

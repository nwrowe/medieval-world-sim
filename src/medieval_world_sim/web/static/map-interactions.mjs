/* Mouse/pen drag panning for the scrollable SVG atlas. A short, stationary
   press is still a destination click. Touch and wheel scrolling stay native. */
export function installMapDrag(root, host, onPan = () => {}) {
  let gesture = null;
  let suppressClick = false;
  const threshold = 5;

  function finish() {
    const previous = gesture;
    gesture = null;
    if (!previous) return;
    previous.map.classList.remove("is-panning");
    if (previous.map.hasPointerCapture?.(previous.id))
      previous.map.releasePointerCapture(previous.id);
  }

  root.addEventListener("pointerdown", event => {
    if (gesture && !gesture.map.isConnected) finish();
    if (gesture) return;
    suppressClick = false;
    if (event.isPrimary === false || event.button !== 0 ||
        !["mouse", "pen"].includes(event.pointerType)) return;
    // Leave the viewport's native scrollbars usable.
    const svg = event.target.closest?.(".terrain-atlas-svg");
    const map = svg?.closest(".terrain-map-scroll");
    if (!map) return;
    gesture = {map, id:event.pointerId, x:event.clientX, y:event.clientY,
      left:map.scrollLeft, top:map.scrollTop, dragging:false};
  });

  host.addEventListener("pointermove", event => {
    if (!gesture || event.pointerId !== gesture.id) return;
    const g = gesture;
    if (!g.map.isConnected || !(event.buttons & 1)) {
      finish();
      return;
    }
    const dx = event.clientX - g.x, dy = event.clientY - g.y;
    if (!g.dragging) {
      if (Math.hypot(dx, dy) < threshold) return;
      g.dragging = true;
      suppressClick = true;
      g.map.classList.add("is-panning");
      onPan();
      g.map.setPointerCapture?.(g.id);
    }
    // Scroll in CSS pixels, independently of zoom level.
    g.map.scrollLeft = g.left - dx;
    g.map.scrollTop = g.top - dy;
    if (event.cancelable) event.preventDefault();
  });

  const end = event => {
    if (gesture && event.pointerId === gesture.id) finish();
  };
  host.addEventListener("pointerup", end);
  host.addEventListener("pointercancel", end);
  root.addEventListener("lostpointercapture", event => {
    if (event.target === gesture?.map) end(event);
  });
  host.addEventListener("blur", finish);

  // Pointer capture commonly retargets the browser's click to the scroll
  // container. Also explicitly swallow it, even on browsers that click the
  // original tile. Keyboard-generated clicks (detail === 0) remain usable.
  root.addEventListener("click", event => {
    if (!suppressClick || event.detail === 0) return;
    suppressClick = false;
    if (event.target.closest?.(".terrain-map-scroll")) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);
  root.addEventListener("dragstart", event => {
    if (event.target.closest?.(".terrain-atlas-svg")) event.preventDefault();
  });

  return {isEngaged: () => Boolean(gesture?.map.isConnected)};
}

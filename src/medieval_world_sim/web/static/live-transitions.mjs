/* Detect the two server transitions that invalidate private projections.
 * Live activity updates intentionally do not send map tiles or full courses.
 * Refreshing the authoritative snapshot only at these boundaries keeps the
 * map responsive without re-requesting expensive route quotes each tick.
 */
export function travelJustArrived(previousDestination, nextDestination) {
  return Boolean(previousDestination) && !nextDestination;
}

export function activeCourseEnded(previous, next) {
  return Boolean(previous) && (!next ||
    previous.school !== next.school || previous.index !== next.index);
}

// Compare renderer output, not the live DOM: guide classes, focus and other
// presentation updates must not invalidate otherwise identical quest markup.
// Weak keys discard the baseline automatically when navigation removes a pane.
export function createLiveMarkupTracker() {
  const previous = new WeakMap();
  return {
    remember(node, markup = node.innerHTML) {
      previous.set(node, markup);
    },
    update(node, markup) {
      if (previous.get(node) === markup) return false;
      previous.set(node, markup);
      if (node.innerHTML === markup) return false;
      node.innerHTML = markup;
      return true;
    },
  };
}

// Expansion is local presentation state. Keep it outside the raw-render
// baseline, so opening a journal does not cause a live refresh to remount it.
export function createDisclosureMemory(selector, attribute) {
  const open = new Set();
  return {
    remember(container) {
      for (const node of container.querySelectorAll(selector)) {
        const key = node.getAttribute(attribute);
        if (!key) continue;
        if (node.open) open.add(key);
        else open.delete(key);
      }
    },
    restore(container) {
      for (const node of container.querySelectorAll(selector)) {
        const expanded = open.has(node.getAttribute(attribute));
        if (node.open !== expanded) node.open = expanded;
      }
    }
  };
}

/* Presentation-only defensive damage playback. A full snapshot or SSE delta
 * can contain multiple atomic hit records. Never change the player's true HP. */
export function createDefensiveHitPlayback({onChange, schedule = setTimeout,
    cancel = clearTimeout, interval = 1000} = {}) {
  let scope = null, watermark = 0, current = null, queue = [], timer = null;
  function clear() {
    if (timer !== null) cancel(timer);
    timer = null; current = null; queue = [];
  }
  function advance() {
    timer = null;
    current = queue.shift() || null;
    onChange(current);
    if (current) timer = schedule(advance, interval);
  }
  function observe(nextScope, events, visible = true) {
    const latest = events.reduce((id, e) => Math.max(id, e.id), 0);
    if (scope !== nextScope || !visible) {
      const changed = current !== null;
      clear();
      watermark = scope === nextScope ? Math.max(watermark, latest) : latest;
      scope = nextScope;
      if (changed) onChange(null);
      return;
    }
    const fresh = events.filter(e => e.id > watermark)
      .sort((a, b) => a.id - b.id);
    watermark = Math.max(watermark, latest);
    for (const event of fresh) {
      for (const hit of event.defensive_hits || []) {
        if (hit.damage > 0) queue.push(hit);
      }
    }
    if (timer === null && queue.length) advance();
  }
  function reset() {
    clear(); scope = null; watermark = 0;
  }
  return {observe, reset, get current() {return current;}};
}

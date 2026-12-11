// Apply an authorized projection patch with structural sharing. A malformed
// patch or missing base row throws, allowing the caller to request a full view.
export function applyProjectionPatch(old, patch) {
  if (patch === null) return old;
  if (!patch || typeof patch !== "object") throw Error("Invalid projection patch");
  if (Object.hasOwn(patch, "value")) return patch.value;
  if (Object.hasOwn(patch, "fields")) {
    if (!old || typeof old !== "object" || Array.isArray(old)) throw Error("Missing projection object");
    const result = {...old};
    for (const key of patch.remove) delete result[key];
    for (const [key, change] of Object.entries(patch.fields)) {
      if (["__proto__", "constructor", "prototype"].includes(key)) throw Error("Invalid projection field");
      result[key] = applyProjectionPatch(result[key], change);
    }
    return result;
  }
  if (!Array.isArray(old) || !["id", "node_id", "key", "move"].includes(patch.key))
    throw Error("Missing projection collection");
  const key = patch.key;
  const rows = new Map(old.map(row => [row[key], row]));
  for (const row of patch.upsert) rows.set(row[key], row);
  const order = patch.order ?? old.map(row => row[key]);
  if (new Set(order).size !== order.length || order.some(id => !rows.has(id)))
    throw Error("Missing projection row");
  return order.map(id => rows.get(id));
}

export function mergeActionProjection(state, response) {
  if (!state || response.actor_id !== state.actor_id ||
      response.base_revision !== state.projection_base ||
      response.activity_revision < (state.activity_revision || 0))
    throw Error("Stale projection base");
  return {...applyProjectionPatch(state, response.patch),
    activity_revision: response.activity_revision,
    projection_base: response.projection_base,
    next_world_tick_seconds: response.next_world_tick_seconds,
    map_clock: response.map_clock};
}

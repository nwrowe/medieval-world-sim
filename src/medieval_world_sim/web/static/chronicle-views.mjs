/* Pure, presentation-only grouping for durable combat encounter projections.
 * Incoming events are newest first. Never mutate the journal-derived actions.
 */
export function groupCombatChronicle(events) {
  const grouped = new Map();
  const result = [];
  for (const event of events || []) {
    if (event.encounter_id == null || event.kind === "combat_encounter") {
      result.push(event);
      continue;
    }
    const key = String(event.encounter_id);
    let entry = grouped.get(key);
    if (!entry) {
      entry = {
        id: "encounter-" + key, kind: "combat_encounter",
        category: "Combat", minute: event.minute,
        recorded_at: event.recorded_at,
        text: String(event.encounter_attacker || "Unknown adventurer") +
          " attacked " + String(event.encounter_defender || "Unknown adventurer") +
          " · " + String(event.encounter_outcome || "In progress"),
        actions: [],
      };
      grouped.set(key, entry);
      result.push(entry);
    }
    entry.actions.push(event);
  }
  for (const entry of grouped.values()) entry.actions.reverse();
  return result;
}

/* Group only adjacent Travel entries, before combat grouping or filtering can
 * remove intervening events. Oldest action ID keeps an open stack stable as
 * more travel events arrive. */
export function groupChronicle(events) {
  const rows = [];
  let travel = [];
  const flushTravel = () => {
    if (travel.length === 1) {
      rows.push(travel[0]);
    } else if (travel.length > 1) {
      const latest = travel[0];
      rows.push({
        id: "travel-" + travel[travel.length - 1].id,
        kind: "travel_group", category: "Travel",
        minute: latest.minute, recorded_at: latest.recorded_at,
        text: latest.text, actions: travel.slice().reverse(),
      });
    }
    travel = [];
  };
  for (const event of events || []) {
    if (event.category === "Travel" && event.kind !== "travel_group" && !event.actions?.length) {
      travel.push(event);
    } else {
      flushTravel();
      rows.push(event);
    }
  }
  flushTravel();
  return groupCombatChronicle(rows);
}

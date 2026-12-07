/* Pure notice ordering and Chronicle history helpers. Acknowledgements are
 * monotone and account-scoped; displaying a notice does not acknowledge it. */
export function caravanNoticeKey(state) {
  return "oathmere.caravan.read." + (state.actor_id || "hero:" + (state.notice_scope || state.name));
}

export function unreadCaravanNotices(notices = [], marker = 0) {
  return notices.filter(e => e.id > marker).sort((a, b) => a.id - b.id);
}

export function caravanChronicleEvents(events = [], notices = []) {
  const unique = new Map(events.map(e => [e.id, e]));
  for (const notice of notices) unique.set(notice.id, notice);
  return Array.from(unique.values()).sort((a, b) => b.id - a.id);
}

export function caravanNoticeTitle(event) {
  switch (event.kind) {
    case "caravan_raid": return event.defense_succeeded ? "Caravan defended" : "Caravan ambushed";
    case "caravan_player_battle": return event.draw_reason ? "Caravan raid drawn" : event.side === "raid" ? (event.raid_succeeded ? "Caravan raid succeeded" : "Caravan raid failed") : event.defense_succeeded ? "Caravan defended" : "Caravan attacked";
    case "caravan_escort_completed": return "Caravan delivered";
    case "caravan_escort_failed": return "Escort failed";
    case "caravan_raid_cancelled": return "Raid cancelled";
    default: return "Caravan report";
  }
}

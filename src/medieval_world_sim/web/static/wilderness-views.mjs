/* Local activities are separate location services, never part of the map. */
export function gatherFeedback(result) {
  const item = String(result.item).replaceAll("_", " ");
  const collected = result.quantity.toLocaleString() + " " + item;
  return result.stamina_spent == null ? "You collected " + collected + "." :
    "You spent " + result.stamina_spent.toLocaleString() + " stamina and collected " + collected + ".";
}

export function wildernessLocationName(area) {
  return area?.location_name || area?.village?.name || area?.sites?.map(site => site.name).join(" / ") || "Wilderness";
}

export function wildernessServiceLinks(state) {
  const area = state?.wilderness;
  if (!area || state.player.destination || area.village) return [];
  const links = [{id:"gathering",icon:"✿",title:"Gather resources"}];
  if (area.sites?.length) links.unshift({id:"investigation",icon:"◇",title:"Investigate"});
  return links;
}

export function dungeonMarkup(dungeon, {esc, button, disabled, isBusy}) {
  if (!dungeon) return "";
  const busy = isBusy();
  const status = dungeon.status;
  const rows = dungeon.rooms.map((room, i) =>
    '<div class="quest-objective"><div><strong>' + (i < dungeon.cleared ? "✓ " : "") +
    esc(room) + '</strong>' + (i === dungeon.cleared && status === "active" ? '<small>Next chamber</small>' : '') +
    '</div></div>').join("");
  const progress = dungeon.cleared + "/" + dungeon.total + " chambers cleared";
  let action = "";
  if (status === "available" || status === "active") {
    action = (status === "available" ? '<p>Defeat the guardians and recover the crypt’s treasure. Your health and mana carry between encounters. Retreat or defeat ends the run until midnight.</p>' :
      '<p>Next opponent: <strong>' + esc(dungeon.next_enemy) + '</strong></p>') +
      button(status === "available" ? "Enter dungeon" : "Continue dungeon",
        'data-wilderness="dungeon-fight" data-site-id="' + esc(dungeon.site_id) + '"' +
        disabled(busy || !dungeon.can_fight), "gold");
  } else if (status === "ready") {
    const loot = dungeon.loot;
    action = '<p>Treasure: <strong>' + esc(loot.quantity + " × " + loot.name) + '</strong>' +
      (loot.quality ? ' · Quality ' + loot.quality : '') + '</p>' +
      (dungeon.cargo_full ? '<p class="small">Make room in your inventory before collecting the treasure.</p>' : '') +
      button("Collect treasure", 'data-wilderness="dungeon-claim" data-site-id="' + esc(dungeon.site_id) + '"' +
        disabled(busy || !dungeon.can_claim), "gold");
  } else {
    action = '<p>' + (status === "claimed" ? "Treasure collected." : "The expedition ended.") +
      ' Return after midnight (Oathmere time).</p>';
  }
  return '<div class="wilderness-resolution" data-dungeon><strong>Dungeon · ' + esc(progress) +
    '</strong><div class="quest-objectives">' + rows + '</div>' + action + '</div>';
}

export function createWildernessViews(ctx) {
  const { esc, pretty, button, disabled, panel, isBusy } = ctx;
  const gatherCost = area => Number(area.gather_cost?.["1"]) || 5;
  function localArea() {
    const state = ctx.getState();
    return state?.player?.destination ? null : state?.wilderness;
  }

  function renderGathering() {
    const area = localArea();
    if (!area) return "";
    const busy = isBusy();
    const resources = (area.resources || []).map(r => {
      const enough = r.available > 0 && !busy;
      return '<div class="wilderness-row">' +
        '<div><strong>' + esc(pretty(r.item)) + '</strong>' +
        '<p class="small">' + (r.quest_supply ? '' : 'Local potential: ' + r.potential +
        '/100 · ') + 'Available: ' + r.available + (r.quest_supply ? ' · Quest supply' : '') + '</p></div>' +
        '<div class="wilderness-buttons">' +
        button("Gather · " + gatherCost(area) + " stamina",
          'type="button" data-wilderness="gather" data-item="' + esc(r.item) +
          '" data-quantity="1"' +
          disabled(!enough || area.stamina < gatherCost(area) ||
            area.cargo >= area.cargo_limit), "secondary") + '</div></div>';
    }).join("");
    return '<div data-location-service="gathering">' +
      panel("Gather resources", wildernessLocationName(area) + " · " + pretty(area.biome),
        resources || '<p>No resources available here.</p>') + '</div>';
  }

  function renderInvestigation() {
    const area = localArea();
    if (!area?.sites?.length) return "";
    const busy = isBusy();
    const siteCards = area.sites.map(site => {
      const cooldown = area.investigation_cooldown || 0;
      const e = site.encounter;
      const encounter = e ? '<div data-pve-encounter class="wilderness-resolution"><strong>' +
        esc(e.enemy) + '</strong> · <span class="pve-tier pve-tier-' + e.tier + '">Tier ' + e.tier + '</span> ' +
        (e.cooldown ? '<p class="small">Available in ' + e.cooldown + ' min</p>' :
        button("Fight", 'data-wilderness="encounter" data-site-id="' + esc(site.id) + '"' +
          disabled(!e.available || busy || area.stamina < 20), "gold")) + '</div>' : "";
      const result = cooldown ?
        '<p class="wilderness-resolution">You can investigate again in ' + cooldown + ' min.</p>' : "";
      const actions = (site.choices || []).map(opt =>
        button(opt.label + " · " + opt.stamina + " stamina · " +
          opt.chance + "% success",
          'type="button" data-wilderness="investigate" data-site-id="' +
          esc(site.id) + '" data-approach="' + esc(opt.id) + '"' +
          disabled(!opt.available || cooldown > 0 || busy), "secondary")
      ).join("");
      return '<div class="wilderness-site"><div class="section-kicker">' +
        esc(pretty(site.kind)) + (e ? "" : ' · Danger ' + site.danger + "/10") + "</div>" +
        '<h4>' + esc(site.name) + '</h4><p>' + esc(site.clue) + '</p>' +
        encounter + dungeonMarkup(site.dungeon, ctx) + result +
        (actions ? '<div class="wilderness-buttons">' + actions + '</div>' : "") +
        '</div>';
    }).join("");
    return '<div data-location-service="investigation">' +
      panel("Investigate", "", siteCards) + '</div>';
  }

  function handleWildernessClick(element) {
    const kind = element?.dataset?.wilderness;
    if (!kind) return false;
    const area = localArea();
    if (!area || isBusy()) return true;
    const siteId = element.dataset.siteId;
    if (kind === "dungeon-fight" || kind === "dungeon-claim") {
      const dungeon = area.sites?.find(s => s.id === siteId)?.dungeon;
      if (kind === "dungeon-fight" && dungeon?.can_fight)
        ctx.action("fight_dungeon", {site_id:siteId}, null);
      if (kind === "dungeon-claim" && dungeon?.can_claim)
        ctx.action("claim_dungeon_loot", {site_id:siteId},
          r => "You recovered " + r.quantity + " × " + r.name + ".");
      return true;
    }
    if (kind === "encounter") {
      if (area.sites?.some(s => s.id === siteId && s.encounter?.available))
        ctx.action("start_encounter", {site_id:siteId}, null);
      return true;
    }
    if (kind === "gather") {
      const quantity = Number(element.dataset.quantity);
      const item = element.dataset.item;
      if (quantity !== 1 ||
          !(area.resources || []).some(r => r.item === item)) return true;
      ctx.action("wilderness_gather", {item, quantity}, gatherFeedback);
      return true;
    }
    if (kind === "investigate") {
      const site = (area.sites || []).find(s => s.id === siteId);
      if (!site || area.investigation_cooldown ||
          !(site.choices || []).some(a => a.id === element.dataset.approach && a.available)) return true;
      ctx.action("investigate_site", {
        site_id: siteId, approach: element.dataset.approach,
      }, "Site investigation completed");
      return true;
    }
    return false;
  }

  return { renderGathering, renderInvestigation, handleWildernessClick };
}

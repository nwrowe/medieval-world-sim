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
        '<p class="small">Local potential: ' + r.potential +
        '/100 · Available: ' + r.available + '</p></div>' +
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
        encounter + result +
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

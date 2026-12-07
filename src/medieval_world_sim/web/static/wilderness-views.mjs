/* Terrain-based wilderness activities.
 * Only uses current-hex server projections. All state changes go through
 * authenticated actions with server-side stamina, location and roll checks.
 */
export function createWildernessViews(ctx) {
  const { esc, pretty, button, disabled, panel, isBusy } = ctx;
  let bypassedSite = null;
  const gatherCost = area => Number(area.gather_cost?.["1"]) || 5;

  function renderWilderness() {
    const state = ctx.getState();
    const area = state?.wilderness;
    if (!area || state.player.destination) {
      bypassedSite = null;
      return "";
    }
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
    const siteCards = (area.sites || []).map(site => {
      const prior = site.resolved;
      const e = site.encounter;
      const encounter = e ? '<div data-pve-encounter class="wilderness-resolution"><strong>' +
        esc(e.enemy) + '</strong> · <span class="pve-tier pve-tier-' + e.tier + '">Tier ' + e.tier + '</span> ' +
        (e.cooldown ? '<p class="small">Available in ' + e.cooldown + ' min</p>' :
        button("Fight", 'data-wilderness="encounter" data-site-id="' + esc(site.id) + '"' +
          disabled(!e.available || busy || area.stamina < 2), "gold")) + '</div>' : "";
      if (bypassedSite === site.id && !prior) {
        return '<div class="wilderness-site">' +
          '<h4>' + esc(site.name) + '</h4>' +
          '<p class="small">You passed by without spending stamina. ' +
          'Choose another hex on the map to continue traveling.</p>' +
          button("Reconsider this site",
            'type="button" data-wilderness="reconsider" data-site-id="' +
            esc(site.id) + '"', "ghost") + '</div>';
      }
      const result = prior ?
        '<p class="wilderness-resolution"><strong>Already investigated:</strong> ' +
        esc(pretty(prior.approach)) + ' — ' +
        (prior.success ? 'success' : 'no find') +
        (prior.quantity ? ' · +' + prior.quantity + ' ' +
          esc(pretty(prior.item)) : '') +
        (prior.damage ? ' · -' + prior.damage + ' health' : '') +
        '. This site cannot be rerolled by this character.</p>' : "";
      const actions = !prior ? (site.choices || []).map(opt =>
        button(opt.label + " · " + opt.stamina + " stamina · " +
          opt.chance + "% success",
          'type="button" data-wilderness="investigate" data-site-id="' +
          esc(site.id) + '" data-approach="' + esc(opt.id) + '"' +
          disabled(!opt.available || busy), "secondary")
      ).join("") +
        button("Go around · free",
          'type="button" data-wilderness="bypass" data-site-id="' +
          esc(site.id) + '"', "ghost") : "";
      return '<div class="wilderness-site"><div class="section-kicker">' +
        esc(pretty(site.kind)) + (e ? "" : ' · Danger ' + site.danger + "/10") + "</div>" +
        '<h4>' + esc(site.name) + '</h4><p>' + esc(site.clue) + '</p>' +
        encounter + result +
        (actions ? '<div class="wilderness-buttons">' + actions + '</div>' : "") +
        '<p class="small">One investigation per character. Any failed attempt ' +
        'still consumes stamina; exploring deeper can cause minor injuries.</p>' +
        '</div>';
    }).join("");
    return panel(area.village?.name || "Wilderness · " + pretty(area.biome),
      esc(pretty(area.geology)) + ' · ' + area.elevation_m + ' m' +
      (area.river ? ' · River corridor' : ''),
      resources +
      (siteCards ? '<h3 class="wilderness-sites-title">Places to investigate</h3>' +
        siteCards : ''));
  }

  function handleWildernessClick(element) {
    const kind = element?.dataset?.wilderness;
    if (!kind) return false;
    const state = ctx.getState();
    if (!state || !state.wilderness || state.player.destination) return true;
    const siteId = element.dataset.siteId;
    if (kind === "bypass" || kind === "reconsider") {
      bypassedSite = kind === "bypass" ? siteId : null;
      ctx.render();
      return true;
    }
    if (isBusy()) return true;
    if (kind === "encounter") {
      ctx.action("start_encounter", {site_id:siteId}, null);
      return true;
    }
    if (kind === "gather") {
      const quantity = Number(element.dataset.quantity);
      const item = element.dataset.item;
      if (quantity !== 1 ||
          !(state.wilderness.resources || []).some(r => r.item === item)) return true;
      ctx.action("wilderness_gather", {item, quantity}, "Resources harvested");
      return true;
    }
    if (kind === "investigate") {
      const site = (state.wilderness.sites || []).find(s => s.id === siteId);
      if (!site || site.resolved ||
          !(site.choices || []).some(a => a.id === element.dataset.approach)) return true;
      ctx.action("investigate_site", {
        site_id: siteId, approach: element.dataset.approach,
      }, "Site investigation completed");
      return true;
    }
    return false;
  }

  return { renderWilderness, handleWildernessClick };
}

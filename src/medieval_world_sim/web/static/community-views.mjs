import { dungeonMarkup } from "./wilderness-views.mjs";

// Present the first action of an atomically committed turn before its
// automatic counter. No client-side combat decisions or resource mutation.
export function beforeCombatCounter(before, after) {
  const result = after.duel || after.last_duel;
  if (!result) return null;
  const own = after.actor_id || "hero";
  const counter = (result.impacts || []).find(hit => hit.target === own && hit.attacker !== own);
  const priorRound = before.duel?.round || 0;
  const round = result.round ?? result.rounds;
  if (!counter || round <= priorRound) return null;
  const reportLog = [...(result.report_log || result.log || [])];
  // One caravan row per strike; ordinary duels combine both actions.
  if (result.caravan) {
    const counterIndex = reportLog.findLastIndex(line => line.startsWith("Round " + counter.round + ":"));
    if (counterIndex >= 0) reportLog.splice(counterIndex,1);
    else if (reportLog.length) reportLog.pop();
  } else {
    while (reportLog.length && !/^Round \d+:/.test(reportLog.at(-1))) reportLog.pop();
    if (reportLog.length) reportLog[reportLog.length-1] = reportLog.at(-1).split(/\. (?=\[\[)/)[0] + ".";
  }
  const foe = (after.users || []).find(u => u.id === result.opponent_id);
  const duel = {...(before.duel || {}), ...result, round, role:"attacker", attack_started:true,
    opponent_name: result.opponent_name || before.duel?.opponent_name || foe?.name || "Opponent",
    opponent_hp: result.opponent_hp ?? foe?.hp,
    opponent_max_hp: result.opponent_max_hp ?? foe?.max_hp,
    opponent_mana: result.opponent_mana ?? foe?.mana,
    opponent_max_mana: result.opponent_max_mana ?? foe?.max_mana,
    max_rounds: result.max_rounds ?? before.duel?.max_rounds ?? 15,
    turns_remaining: result.turns_remaining ?? 1,
    impacts: (result.impacts || []).filter(hit => hit.target !== own),
    report_log: reportLog, log:reportLog};
  const player = {...after.player, hp:Math.min(after.player.max_hp, after.player.hp + counter.damage),
    defeated_until:before.player.defeated_until};
  return {...after, player, duel};
}
// Group reports carry every strike in authoritative order. Present only
// newly committed counterattacks, including those triggered by another raider.
export function groupCombatFrames(before, after) {
  const result = after.duel || after.last_duel;
  if (!before.duel?.group_rounds || !result?.group_rounds ||
      before.duel.opponent_id !== result.opponent_id) return [];
  const own = after.actor_id || "hero";
  const strikes = result.strikes || [];
  const previous = before.duel.strikes?.length || 0;
  const defenders = new Set((result.targets || []).map(t => t.id));
  const first = strikes.findIndex((s,i) => i >= previous && defenders.has(s.attacker));
  if (first < 0) return [];
  const reports = result.report_log || result.log || [];
  const frames = [];
  for (let n = first; n <= strikes.length; n++) {
    const shown = strikes.slice(0,n);
    const last = shown.at(-1);
    const hidden = strikes.slice(n);
    const hp = id => hidden.reduce((sum,s) => sum + (s.target === id ? s.damage : 0),0);
    const impacts = last && "region" in last ? [last] : [];
    frames.push({
      damage: n > first && last.target === own ? last.damage : 0,
      state: {...after, player:{...after.player,
        hp:Math.min(after.player.max_hp,after.player.hp + hp(own)),
        defeated_until:before.player.defeated_until},
        duel:{...before.duel,...result,round:result.round ?? result.rounds,
          role:"attacker",attack_started:true,waiting_for_party:true,
          opponent_name:result.opponent_name || before.duel.opponent_name,
          targets:(result.targets || []).map(t=>({...t,hp:Math.min(t.max_hp,t.hp+hp(t.id))})),
          strikes:shown,impacts,report_log:reports.slice(0,n),log:reports.slice(0,n)}}});
  }
  return frames;
}
export function combatTimeRemaining(deadline, now = Date.now()) {
  const seconds = Math.max(0, Math.ceil((deadline - now)/1000));
  return Math.floor(seconds/60) + ":" + String(seconds%60).padStart(2,"0");
}
// The checkpoint is an authoritative run state, so reconnects restore the
// choice and an unattended/claimed checkpoint automatically removes it.
export function gauntletDecisionMarkup(state, {esc, money, button, disabled}, pending = false) {
  const run = state?.arena?.gauntlet?.active;
  if (!run || run.fighting || !run.cleared || state.duel) return "";
  const opponent = state.arena.gauntlet.opponents?.find(o => o.stage === run.cleared);
  return '<div class="travel-confirm-overlay gauntlet-decision" role="presentation">' +
    '<section class="travel-confirm-card" role="dialog" aria-modal="true" aria-labelledby="gauntlet-decision-title">' +
    '<h2 id="gauntlet-decision-title">Victory</h2><p>' + esc(opponent?.name || "Opponent") +
    ' defeated · ' + run.cleared + '/10</p><p><strong>' + esc(money(run.purse)) +
    '</strong> in winnings.</p><div class="travel-confirm-actions">' +
    button("Take winnings & leave", 'data-ui="gauntlet-claim"' + disabled(pending), "secondary") +
    button("Continue", 'data-ui="gauntlet-continue"' + disabled(pending), "gold") +
    '</div></section></div>';
}

// A single outcome description is shared by the final report and popups.
export function combatOutcome(state, result = state?.last_duel) {
  if (!result || result.outcome === "ongoing") return null;
  const own = state.name || "You";
  const ownId = state.actor_id || "hero";
  const foeId = result.opponent_id;
  const opponent = result.caravan ? "the caravan" : result.opponent_name ||
    (state.users || []).find(u => u.id === foeId)?.name || "the opponent";
  const ownToken = "[[" + ownId + "]]";
  const foeToken = result.caravan || !foeId ? opponent : "[[" + foeId + "]]";
  const make = (title,tone,message,report = message) => ({title,tone,message,report});
  if (result.dungeon) {
    const d = result.dungeon;
    if (result.outcome === "won") {
      return d.status === "ready" ?
        make("Dungeon cleared", "success", d.name + " cleared.") :
        make("Chamber cleared", "success", opponent + " defeated · " + d.cleared + "/" + d.total + " chambers cleared.");
    }
    return make("Dungeon ended", result.outcome === "lost" ? "danger" : "neutral",
      d.name + ": expedition ended. " + d.cleared + "/" + d.total + " chambers cleared.");
  }
  if (result.arena) {
    const g = result.gauntlet;
    if (g?.status === "completed") return make("Run the Gauntlet","success","All ten opponents defeated · "+g.gold+"g earned.");
    if (result.outcome === "won") return make("Gauntlet victory","success",opponent+" defeated · "+g.cleared+"/10 · Purse "+g.purse+"g.");
    return make("Gauntlet ended",result.outcome==="lost"?"danger":"neutral",g.cleared+"/10 defeated · Purse forfeited.");
  }
  if (result.outcome === "won") {
    const rewards = [];
    if (result.gold) rewards.push(result.gold + " gold");
    const xp = result.xp_awarded ?? result.xp;
    if (xp) rewards.push(xp + " experience");
    if (result.war_honor) rewards.push(result.war_honor + " Honor");
    for (const drop of result.item_drops || []) {
      rewards.push(drop.quantity === 1 ? (/^[aeiou]/i.test(drop.name) ? "an " : "a ") + drop.name :
        drop.quantity + " × " + drop.name);
    }
    const suffix = (result.pve && result.gold ? " and claimed a bounty" : "") +
      (rewards.length ? ", earning " + rewards.join(" and ") : "") + ".";
    return make("Victory","success",own + " defeated " + opponent + suffix,
      ownToken + " defeated " + foeToken + suffix);
  }
  if (result.outcome === "lost") {
    if (result.caravan) return make("Defeat","danger","The caravan held the field.");
    const suffix = (result.gold && !result.pve ? ", claiming " + result.gold + " gold" : "") + ".";
    return make("Defeat","danger",opponent + " defeated " + own + suffix,
      foeToken + " defeated " + ownToken + suffix);
  }
  if (result.outcome === "fled") return make("Escaped","neutral","You successfully escaped.");
  if (result.outcome === "opponent_fled") return make("Opponent retreated","neutral",opponent + " escaped.",foeToken + " escaped.");
  if (result.outcome === "draw") return make("Draw","neutral",
    result.draw_reason === "timeout" ? "Time expired. Combat ended in a draw." : "Combat ended in a draw.");
  return null;
}

import {characterMarkup,playerVisual} from "./character-renderer/adapter.mjs";
/* Character search, profiles, person-to-person trade, and duel presentation.
 * All views are projections of caller-provided state. No credentials,
 * network traffic, trading decisions or authoritative mutations live here.
 */
export function createCommunityViews(ctx) {
  const { esc, pretty, money, dur, button, disabled, isBusy,
    heading, panel, characterRow, progress, chip } = ctx;

  function presenceBadge(value) {
    const status = ["active", "away", "offline"].includes(value) ? value : "offline";
    return '<span class="player-presence ' + status + '" title="' +
      esc("Player is " + status) + '" aria-label="' +
      esc("Player is " + status) + '"><span class="presence-dot"></span>' +
      (status[0].toUpperCase() + status.slice(1)) + '</span>';
  }
  function renderPeople() {
    const state = ctx.getState();
    const peopleQuery = ctx.getPeopleQuery();
    const searchScope = ctx.getSearchScope();
    const multiMode = ctx.getMultiMode();
    const query = peopleQuery.trim().toLowerCase();
    const players = (state.users || []).filter(person =>
      person.city === state.player.city && !person.destination &&
      person.name.toLowerCase().includes(query));
    const market = (state.quotes || []).filter(quote =>
      (quote.locally_produced || quote.stock > 0) &&
      pretty(quote.item).toLowerCase().includes(query));
    const bountyRows = (state.player.destination ? [] : (state.wilderness?.sites || []))
      .filter(site => site.encounter?.enemy.toLowerCase().includes(query))
      .map(site => {
        const e = site.encounter;
        return '<div class="equipment-item"><div><h3>' + esc(e.enemy) +
          '</h3><p>Active bounty · ' + esc(site.name) + ' · Tier ' + e.tier +
          (e.cooldown ? ' · Available in ' + e.cooldown + ' min' : '') +
          '</p></div>' + button("Attack", 'data-wilderness="encounter" data-site-id="' +
            esc(site.id) + '"' + disabled(!e.available || isBusy()), "secondary") + '</div>';
      }).join("");
    const rows = searchScope === "players" ?
      bountyRows + players.map(person => {
        const self = person.id === (state.actor_id || "hero");
        const recovering = person.recovering_minutes > 0;
        const text = self ? "Your character" :
          recovering ? "Incapacitated" : person.can_attack ? "Attack" :
          person.kind === "human" ? "View profile" : "Out of reach";
        const profileOnly = person.kind === "human" && !self && !person.can_attack;
        return '<div class="equipment-item"><div><h3>' +
          '<button type="button" class="character-name-link" data-ui="profile-open" ' +
          'data-character="' + esc(person.id) + '">' + esc(person.name) + '</button>' +
          (multiMode && person.kind === "human" ?
            presenceBadge(person.presence) : "") +
          '</h3><p>' + esc(pretty(person.city)) + ' · Level ' + person.level +
          ' · ' + (self ? 'You' : person.kind === "npc" ?
            'NPC adventurer' : 'Player') + ' · HP ' +
          person.hp + '/' + person.max_hp +
          (recovering ? ' · Recovering ' + dur(person.recovering_minutes) : '') +
          '</p></div>' +
          button(text, (profileOnly ?
            'data-ui="profile-open" data-character="' + esc(person.id) + '"' :
            'data-ui="player-attack" data-player="' + esc(person.id) + '"') +
            disabled((!profileOnly && !person.can_attack) || isBusy()), "secondary") +
          '</div>';
      }).join('') :
      (state.world_items || []).filter(item =>
        (pretty(item.id) + " " + item.category).toLowerCase().includes(query)).map(item => {
        const low = item.lowest_buy, high = item.highest_sell;
        return '<div class="equipment-item search-price"><div><h3>' +
          esc(pretty(item.id)) + '</h3><p>' + esc(item.category) + '</p>' +
          (item.description ? '<p>' + esc(item.description) + '</p>' : '') +
          (item.source ? '<p><strong>Source:</strong> ' + esc(item.source) + '</p>' : '') +
          (item.use ? '<p><strong>Use:</strong> ' + esc(item.use) + '</p>' : '') +
          '<p><strong>Lowest purchase price (merchant):</strong> ' +
          (low ? esc(money(low.price) + ' · ' + pretty(low.city)) : 'No current vendor') +
          '</p><p><strong>Highest resale price (merchant):</strong> ' +
          (high ? esc(money(high.price) + ' · ' + pretty(high.city)) : 'No current buy quote') +
          '</p><p><strong>Lowest listed ask:</strong> ' +
          (item.market_ask ? esc(money(item.market_ask.price) + ' · ' + pretty(item.market_ask.city)) :
            'No known listing') + '</p>' +
          '<p class="small"><strong>Observed market price:</strong> ' +
          (item.market_value != null ? esc(String(item.market_value) + ' g · ' + item.market_sales +
             ' sale(s), ' + item.market_volume + ' units') :
            item.category === "Equipment" ? 'Individual quality and condition vary' : 'No recorded market sales') + '</p></div>' +
          ((low?.city === state.player.city && item.category === 'Resource') || item.market_ask?.city === state.player.city ?
            button('Market', 'data-tab="market"', "secondary") :
            item.category === 'Equipment' && (state.equipment_catalog || []).some(gear => gear.kind === item.id) ?
            button('Armory', 'data-tab="armory"', "secondary") : '') +
          '</div>';
      }).join('');
    const hint = searchScope === "players" ? "" :
      'Search by item name or category. Merchant quotes and asking prices are not sale prices. ' +
      'Observed market prices are the volume-weighted average of up to 20 completed market purchases; ' +
      'private trades and individually graded equipment are excluded. Prices reflect the last refreshed game state.';
    const suggestions = searchScope === "players" && query ?
      players.slice(0, 8).map(person =>
        '<button type="button" class="search-suggestion" data-ui="profile-open" ' +
        'data-character="' + esc(person.id) + '">' +
        '<strong>' + esc(person.name) + '</strong><small>' +
        (person.kind === "npc" ? "NPC adventurer" : "Player") +
        ' · Level ' + person.level + '</small></button>').join("") : "";
    return heading("", "Search", "") +
      '<section class="panel search-results-panel">' +
      '<div class="search-panel">' +
      '<label for="people-query">Find</label>' +
      '<div class="search-type" role="group" aria-label="Search category">' +
      button("Characters", 'data-ui="search-type" data-scope="players" aria-pressed="' +
        (searchScope === "players") + '"', searchScope === "players" ? "secondary" : "ghost") +
      button("Items", 'data-ui="search-type" data-scope="market" aria-pressed="' +
        (searchScope === "market") + '"', searchScope === "market" ? "secondary" : "ghost") +
      '</div><div class="button-group"><div class="people-search-field">' +
      '<input id="people-query" class="field" type="search" maxlength="64" ' +
      'autocomplete="off" aria-controls="people-suggestions" placeholder="' +
      (searchScope === "players" ? "Character name" : "Item name") +
      '" value="' + esc(peopleQuery) + '">' +
      '<div id="people-suggestions" class="search-suggestions" ' +
      'aria-label="Matching characters"' + (suggestions ? "" : " hidden") + '>' +
      suggestions + '</div></div>' +
      button("Search", 'data-ui="find-people"', "secondary") +
      '</div></div><div class="search-matches">' +
      (rows || '<p class="empty">No matches.</p>') +
      (hint ? '<p class="small mt-13">' + esc(hint) + '</p>' : '') +
      '</div></section>';
  }

  function renderProfile(profileId = null, combat = false) {
    const state = ctx.getState();
    const selectedCharacterId = profileId || ctx.getSelectedCharacterId();
    const multiMode = ctx.getMultiMode();
    const pending = ctx.getPending();
    const person = (state.users || []).find(user => user.id === selectedCharacterId);
    if (!person) return heading("", "Character unavailable", "") +
      panel("Search for characters", "", '<p class="small">This character is no longer available.</p>');
    const self = person.id === (state.actor_id || "hero");
    const isNpc = person.kind === "npc";
    const reachable = !self && person.can_attack;
    const recovering = Number(person.recovering_minutes) > 0;
    return '<div class="profile-grid"><section class="panel character-public-profile">' +
      '<div class="section-kicker">' +
      (isNpc ? 'NPC adventurer' : self ? 'Your character' : 'Player adventurer') +
      '</div>' +
      '<h3 data-profile-heading>' + esc(person.name) +
      (multiMode && !isNpc ? presenceBadge(person.presence) : "") + '</h3>' +
      (person.visual ? characterMarkup(person.visual, person.id, esc) : "") +
      '<div data-profile-details>' + characterRow("Level", person.level) +
      characterRow("Health", person.hp + " / " + person.max_hp) +
      characterRow("Location", pretty(person.city)) +
      characterRow("Status", recovering ?
        "Recovering (" + dur(person.recovering_minutes) + ")" :
        person.hp > 0 ? "Active" : "Defeated") +
      '</div></section>' +
      (combat ? '' : '<div data-profile-interactions>' + panel("Interactions", "",
        '<div class="button-group">' +
        button("Attack", 'data-ui="player-attack" data-player="' + esc(person.id) + '"' +
          disabled(!reachable || pending || isBusy()), "gold") +
        button("Chat", 'data-ui="profile-chat" data-character="' + esc(person.id) + '"' +
          disabled(self || (multiMode && isNpc)), "secondary") +
        button("Trade", 'data-ui="profile-trade" data-character="' + esc(person.id) + '"' +
          disabled(self || (multiMode && isNpc)), "secondary") +
        '</div><p class="small">' + (isNpc ?
          'This is a computer-controlled adventurer. Direct messaging and trade is disabled' :
          (self ? 'You are viewing your own public profile.' :
           (multiMode ? 'Player duels use the same weapons and spells as NPC battles. ' +
            'Defenders automatically counterattack; the fight ends on defeat, retreat, or a timed or fifteen-round draw.' :
            'Messaging and trading with players requires authenticated multiplayer accounts.'))) + '</p>') + '</div>') + '</div>';
  }

  function refreshProfile(content) {
    const template = document.createElement("template");
    template.innerHTML = renderProfile();
    const next = template.content;
    const currentProfile = content.querySelector(".character-public-profile");
    const nextProfile = next.querySelector(".character-public-profile");
    if (!currentProfile || !nextProfile) {
      if (content.innerHTML !== template.innerHTML) content.replaceChildren(next);
      return;
    }
    for (const selector of ["[data-profile-heading]", "[data-profile-details]"]) {
      const old = content.querySelector(selector), fresh = next.querySelector(selector);
      if (old && fresh && old.innerHTML !== fresh.innerHTML) old.innerHTML = fresh.innerHTML;
    }
    // Keep focused buttons mounted, even if their attack availability changes.
    const oldButtons = content.querySelectorAll("[data-profile-interactions] button");
    const newButtons = next.querySelectorAll("[data-profile-interactions] button");
    for (let i = 0; i < oldButtons.length; i++) {
      if (newButtons[i] && oldButtons[i].disabled !== newButtons[i].disabled)
        oldButtons[i].disabled = newButtons[i].disabled;
    }
    const viewer = currentProfile.querySelector("oathmere-character");
    const freshViewer = nextProfile.querySelector("oathmere-character");
    if (viewer && freshViewer) {
      const visual = freshViewer.getAttribute("data-visual");
      if (viewer.getAttribute("data-visual") !== visual) viewer.setAttribute("data-visual", visual);
    }
  }

  function tradeAssetSummary(bundle, gear) {
    const parts = [];
    if (bundle.gold) parts.push(bundle.gold + " gold");
    for (const line of bundle.items || []) {
      parts.push(line.quantity + " × " + pretty(line.item));
    }
    for (const item of gear || []) {
      parts.push(pretty(item.kind) + " #" + item.id +
        " (quality " + item.quality + ", durability " + item.durability + ")");
    }
    return parts.length ? parts.map(esc).join(" · ") : "Nothing";
  }

  function renderTrade() {
    const state = ctx.getState();
    const multiMode = ctx.getMultiMode();
    const selectedCharacterId = ctx.getSelectedCharacterId();
    const pending = ctx.getPending();
    if (!multiMode) return heading("", "Trade", "") +
      panel("Unavailable", "Requires authenticated multiplayer accounts", "");
    const me = state.actor_id;
    const partners = (state.users || []).filter(person =>
      person.kind === "human" && person.id !== me);
    const partner = partners.find(p => p.id === selectedCharacterId) || partners[0];
    const incoming = state.trades || [];
    const partnerOptions = partners.map(person =>
      '<option value="' + esc(person.id) + '"' +
      (partner && partner.id === person.id ? ' selected' : '') + '>' +
      esc(person.name + " · " + pretty(person.city)) + '</option>').join('');
    const offeredItems = Object.entries(state.player.inventory || {})
      .filter(pair => pair[1] > 0)
      .map(([name, quantity]) => '<option value="' + esc(name) + '">' +
        esc(pretty(name) + " · owned " + quantity) + '</option>').join('');
    const requestedItems = (state.world_items || [])
      .filter(item => item.category !== "Equipment")
      .map(item => '<option value="' + esc(item.id) + '">' +
        esc(pretty(item.id)) + '</option>').join('');
    const equippedGear = (state.gear || []).map(item =>
      '<option value="' + item.id + '">' +
      esc(pretty(item.kind) + " #" + item.id + " · Q" + item.quality +
        " · durability " + item.durability) + '</option>').join('');
    const form = partners.length ?
      '<form id="tradeOfferForm" class="trade-compose">' +
      '<label for="trade-recipient">Trade with</label>' +
      '<select id="trade-recipient" class="field">' + partnerOptions + '</select>' +
      '<div class="trade-terms"><fieldset><legend>You offer</legend>' +
      '<label for="trade-offer-gold">Gold</label>' +
      '<input id="trade-offer-gold" class="field" type="number" min="0" ' +
      'max="1000000000000" step="1" value="0">' +
      '<label for="trade-offer-item">Item</label>' +
      '<select id="trade-offer-item" class="field"><option value="">None</option>' +
      offeredItems + '</select>' +
      '<label for="trade-offer-quantity">Quantity</label>' +
      '<input id="trade-offer-quantity" class="field" type="number" min="0" ' +
      'max="100000" step="1" value="0">' +
      '<label for="trade-offer-gear">Equipment</label>' +
      '<select id="trade-offer-gear" class="field"><option value="">None</option>' +
      equippedGear + '</select></fieldset>' +
      '<fieldset><legend>You request</legend>' +
      '<label for="trade-request-gold">Gold</label>' +
      '<input id="trade-request-gold" class="field" type="number" min="0" ' +
      'max="1000000000000" step="1" value="0">' +
      '<label for="trade-request-item">Item</label>' +
      '<select id="trade-request-item" class="field"><option value="">None</option>' +
      requestedItems + '</select>' +
      '<label for="trade-request-quantity">Quantity</label>' +
      '<input id="trade-request-quantity" class="field" type="number" min="0" ' +
      'max="100000" step="1" value="0">' +
      '<label for="trade-request-gear">Specific equipment ID (optional)</label>' +
      '<input id="trade-request-gear" class="field" type="number" min="0" ' +
      'step="1" value="0"></fieldset></div>' +
      '<p class="small">Both players must be in the same city. Your offered assets ' +
      'are held in escrow until the other player accepts, or either player cancels. ' +
      'The terms cannot be edited after sending.</p>' +
      '<button class="button gold" type="submit">Send trade offer</button>' +
      '</form>' : '<p class="small">Another human account must register to trade.</p>';
    const existing = incoming.map(trade => {
      const mine = trade.maker === me;
      const headline = mine ?
        "To " + trade.recipient_name : "From " + trade.maker_name;
      const controls = mine ? button("Cancel offer",
        'data-ui="trade-close" data-trade-id="' + trade.id + '"' +
        disabled(pending || isBusy()), "secondary") :
        button("Accept exact terms",
          'data-ui="trade-accept" data-trade-id="' + trade.id +
          '" data-terms-hash="' + esc(trade.terms_hash) + '"' +
          disabled(pending || isBusy()), "gold") +
        button("Decline", 'data-ui="trade-close" data-trade-id="' + trade.id +
          '"' + disabled(pending || isBusy()), "secondary");
      return panel("Trade #" + trade.id + " · " + headline,
        "City: " + pretty(trade.city),
        '<div class="trade-asset-details"><p><strong>' +
        esc(trade.maker_name) + " offers:</strong> " +
        tradeAssetSummary(trade.offer, trade.offer_gear) +
        '</p><p><strong>' + esc(trade.recipient_name) + " provides:</strong> " +
        tradeAssetSummary(trade.request, trade.request_gear) + '</p></div>' +
        '<div class="button-group">' + controls + '</div>');
    }).join('');
    return heading("", "Trade", "") +
      '<div class="stack">' +
      panel("Propose a trade", "Gold, goods and equipment", form) +
      panel("Open offers", "Review the exact assets before acceptance",
        '<div id="trade-offers-list">' +
        (existing || '<p class="small">No pending offers.</p>') + '</div>') +
      '</div>';
  }

  function combatName(id, name, state) {
    const person = (state.users || []).find(u => u.id === id);
    const label = esc(person?.name || name || "Unknown adventurer");
    return person ? '<button type="button" class="combat-name combat-name-link" data-ui="profile-open" data-character="' +
      esc(id) + '">' + label + '</button>' : '<span class="combat-name">' + label + '</span>';
  }
  function combatantPortrait(person, state, impacts, own = false) {
    const id = person.id;
    const hit = (impacts || []).filter(impact => impact.target === id).at(-1) || null;
    const publicPerson = (state.users || []).find(u => u.id === id);
    const visual = own ? playerVisual(state) : (person.visual || publicPerson?.visual || {});
    const mana = person.mana ?? publicPerson?.mana ?? 0;
    const maxMana = person.max_mana ?? publicPerson?.max_mana ?? 0;
    return '<section class="panel combatant"><div class="panel-head"><h3>' +
      combatName(id, person.name, state) + '</h3></div>' +
      characterMarkup(visual, "combat:" + id, esc, {front:true, impact:hit}) +
      progress(person.hp, person.max_hp) + '<p>' + person.hp + ' / ' + person.max_hp + ' HP</p>' +
      (!state.player.story?.hidden_pages?.includes("magic") ?
        '<div class="combat-mana">' + progress(mana, maxMana) +
        '<p>' + mana + ' / ' + maxMana + ' mana</p></div>' : '') + '</section>';
  }

  function combatPortraits(state, target, impacts = []) {
    if (!target) return "";
    const own = {...state.player, id:state.actor_id || "hero", name:state.name};
    return '<div class="combat-vitals combat-portraits">' +
      combatantPortrait(own, state, impacts, true) +
      combatantPortrait(target, state, impacts) + '</div>';
  }

  function combatLog(report, state, finished = false) {
    const order = ctx.getCombatLogOrder?.() || (finished ? "oldest" : "newest");
    const rounds = [];
    const own = state.actor_id || "hero";
    const renderAction = action => {
      const source = /^\[\[([^\]]+)\]\]/.exec(action.trim())?.[1];
      const tone = source === own ? "dealt" : action.includes("hit [[" + own + "]]") ? "taken" : "";
      return action.split(/(\[\[[^\]]+\]\]|Caravan guard \d+|\d+ damage)/g).map(part => {
        const id = /^\[\[([^\]]+)\]\]$/.exec(part)?.[1];
        if (id) return combatName(id, id === own ? state.name : id === report?.opponent_id && report.pve ? report.opponent_name : id.startsWith("npc:war:") ? "Sparring Guard " + id.split(":").at(-1) : undefined, state);
        if (/^Caravan guard \d+$/.test(part)) return combatName(null, part, state);
        if (tone && /^\d+ damage$/.test(part) && !action.includes("damage absorbed"))
          return '<span class="combat-damage-' + tone + '">' + esc(part) + '</span>';
        return esc(part);
      }).join("");
    };
    for (const line of report?.report_log || report?.log || []) {
      const match = /^Round (\d+):\s*/.exec(line);
      const number = match?.[1];
      const body = line.slice(match?.[0].length || 0).replace(/ · \d+ HP$/g, "");
      const actions = body.split(/\. (?=\[\[|Caravan guard )/g);
      const last = rounds.at(-1);
      if (last && number === last.number) last.actions.push(...actions);
      else rounds.push({number, actions});
    }
    if (order === "newest") rounds.reverse();
    const outcome = finished ? combatOutcome(state, report) : null;
    const conclusion = outcome ? '<p class="combat-result-summary ' + outcome.tone + '">' + renderAction(outcome.report) + '</p>' : "";
    return '<div class="combat-log-toolbar">' +
      button(order === "newest" ? "Newest first ↓" : "Oldest first ↑", 'data-ui="combat-log-order" aria-label="Change battle report order"', "secondary") +
      '</div>' + (order === "newest" ? conclusion : "") + '<div class="combat-log">' + rounds.map(group =>
        '<section class="combat-log-round">' + (group.number ? '<h4>Round ' + esc(group.number) + '</h4>' : '') +
        group.actions.map(action => '<p>' + renderAction(action) + '</p>').join("") + '</section>').join("") + '</div>' + (order === "newest" ? "" : conclusion);
  }
  function renderDuel() {
    const profileId = ctx.getCombatProfileId?.();
    const profile = profileId && ctx.getState().duel ? '<div class="combat-profile-overlay"><section class="panel combat-profile-card" role="dialog" aria-modal="true" aria-label="Character profile">' +
      button("Return to battle", 'data-ui="combat-profile-close"', "secondary") +
      renderProfile(profileId, true) + '</section></div>' : "";
    return '<div class="combat-screen">'+renderDuelContent()+profile+'</div>';
  }
  function combatTimer(duel) {
    if (!Number.isFinite(duel.deadline_at)) return "";
    return '<div class="combat-timer"><strong>Time remaining</strong> ' +
      '<span data-combat-deadline="' + esc(duel.deadline_at) + '">' +
      '–:–</span></div>';
  }
  function renderDuelContent() {
    const state = ctx.getState();
    const pending = ctx.getPending();
    const duel = state.duel;
    const p = state.player;
    const previewId = ctx.getDuelPreviewTarget?.();
    const entryCost = duel ? (duel.entry_stamina ?? state.combat_stamina_cost ?? 20) : 20;
    const canPay = p.stamina >= entryCost;
    if (!duel && previewId) {
      const target = (state.users || []).find(u => u.id === previewId);
      if (!target || !target.can_attack)
        return heading("", "Attack unavailable",
          "The target has moved or is no longer available.");
      const options = (state.combat_moves || []).filter(option =>
        ["strike", "fists", "dagger"].includes(option.move));
      return heading("", "Attack · " + target.name, "") +
        combatPortraits(state, target, [], false) +
        panel("Opening attack", "",
          '<div class="combat-actions">' +
          options.map(option => button(option.move === "strike" ? "Attack" : option.label,
            'data-ui="duel-engage" data-move="' + option.move + '"' +
            disabled(pending || !canPay),
            option.move === "strike" ? "gold" : "secondary")).join('') +
          '</div>');
    }
    if (!duel) {
      const result = state.last_duel;
      const title = result ? (
        result.outcome === "won" ? "Victory" :
        result.outcome === "lost" ?
          (result.war_id ? "Routed" :
            ((p.defeated_until || 0) > state.minute ? "Incapacitated" : "Defeat")) :
        result.outcome === "draw" ? "Draw" :
        result.outcome === "opponent_fled" ? "Opponent retreated" : "Retreated"
      ) : "No active duel";
      const opponent = result && (state.users || []).find(u => u.id === result.opponent_id);
      const text = result?.arena ? combatOutcome(state,result)?.message : result?.pve ? (result.outcome === "won" ? combatOutcome(state, result)?.message : result.outcome === "draw" ? (result.draw_reason === "timeout" ? "Time expired." : "Fifteen rounds completed.") : result.outcome === "lost" ? "You were incapacitated." : "You withdrew.") : result?.caravan ? (result.outcome === "won" ?
        "Caravan defeated · " + money(result.gold) + " earned" :
        result.outcome === "draw" ? (result.draw_reason === "timeout" ? "Time expired." : "Round limit reached.") + " The caravan continues. No spoils." :
        result.outcome === "fled" ? "You withdrew from the raid." : "The caravan held the field.") :
        result ? (result.outcome === "won" ?
        (result.war_id ? 'War victory · +' + (result.war_honor || 0) +
          ' Honor. Opponent routed.' :
          'You claimed ' + money(result.gold) + ' from ' +
          (opponent ? opponent.name : "your opponent") + '.') :
        result.outcome === "lost" ?
          (result.war_id ?
            'Routed from Banner Clash. Recovery: ' +
              dur(state.guilds?.war?.my_routed || 0) +
              '. Open Guilds for healing and war progress.' :
            'Your opponent took ' + money(result.gold) +
            '. ' + ((p.defeated_until || 0) > state.minute ?
              'Recovery: ' + dur(p.defeated_until - state.minute) + '.' :
              'You have recovered.')) :
        result.outcome === "draw" ? (result.draw_reason === "timeout" ? "Time expired." :
          result.draw_reason === "round_limit" ? "Fifteen rounds completed." : "Both fighters survived ten rounds.") + " No loot or incapacitation." :
        result.outcome === "opponent_fled" ? 'Your opponent withdrew. No loot or incapacitation.' :
        'You escaped without loot or incapacitation.') : 'Search for someone to fight.';
      const logs = combatLog(result, state, true);
      const finalTarget = result?.caravan ?
        result.targets?.find(t => t.id === result.last_target_id) :
        result?.pve ? {id:result.opponent_id,name:result.opponent_name,hp:result.opponent_hp,max_hp:result.opponent_max_hp,mana:result.opponent_mana,max_mana:result.opponent_max_mana} : opponent;
      const checkpoint = result?.arena && state.arena?.gauntlet?.active;
      const dungeon = result?.dungeon && state.wilderness?.sites?.find(s => s.id === result.dungeon.site_id)?.dungeon;
      const dungeonActions = dungeon ? dungeonMarkup(dungeon, {esc, button, disabled, isBusy:()=>pending}) : "";

      const arenaActions = result?.arena && !checkpoint ? '<div class="combat-actions">'+button("Arena",'data-tab="track"',"secondary")+'</div>' : "";
      return heading("", result?.arena || result?.dungeon ? combatOutcome(state,result)?.title : title, result?.arena || result?.dungeon ? (combatOutcome(state,result)?.message || text) : result?.outcome === "won" && !result.war_id ? "" : text) +
        combatPortraits(state, finalTarget, result?.impacts) + arenaActions + dungeonActions +
        panel("Battle report", result ? result.rounds + " rounds" + (result.xp ? " · " + result.xp + " combat XP" : "") : "", logs);
    }
    const defending = duel.role === "defender";
    if (duel.caravan) {
      const targets = duel.targets || [];
      const living = targets.filter(t => t.hp > 0);
      // Keep a defeated target visible long enough to see the final hit.
      // Selecting another defender immediately changes the portrait.
      const selected = targets.find(t => t.id === ctx.getCaravanRaidTarget?.()) ||
        targets.find(t => t.id === duel.last_target_id) || living[0];
      const blocked = pending || duel.waiting_for_party || p.hp <= 0 || duel.turns_remaining <= 0 || duel.withdrawn || !selected || selected.hp <= 0;
      const choices = selected?.hp === 0 ? [selected, ...living] : living;
      const targetOptions = choices.map(t => '<option value="' + esc(t.id) + '"' +
        (selected?.id === t.id ? ' selected' : '') + (t.hp <= 0 ? ' disabled' : '') + '>' + esc(t.name) + ' · ' +
        esc(t.hp) + '/' + esc(t.max_hp) + ' HP</option>').join("");
      const targetRows = targets.map(t => '<div><strong>' + esc(t.name) + '</strong>' +
        progress(t.hp,t.max_hp) + '<span>' + esc(t.hp) + '/' + esc(t.max_hp) + ' HP</span></div>').join("");
      const casts = (state.magic_nodes || []).filter(n => n.castable && n.tier > 0).map(n => {
        const cost = entryCost;
        return button(n.title, 'data-ui="duel-cast" data-node="' + esc(n.node_id) + '" title="' + esc(n.description || n.title) + '"' +
          disabled(blocked || p.mana < n.mana_cost || p.stamina < cost), "secondary");
      }).join("");
      return heading("", "Combat · " + duel.opponent_name, "") + combatTimer(duel) +
        combatPortraits(state, selected, duel.impacts) +
        '<div class="combat-lower"><div class="combat-control-stack">' +
        panel("Choose your move", "", '<label for="caravan-raid-target">Target</label> ' +
          '<select class="field" id="caravan-raid-target"' + disabled(pending || p.hp <= 0 || duel.turns_remaining <= 0 || duel.withdrawn || !living.length) + '>' + targetOptions + '</select>' +
          '<div class="combat-actions">' + (state.combat_moves || []).map(option =>
          button(option.label, 'data-ui="duel-swing" data-move="' + esc(option.move) + '"' +
          disabled(blocked || !canPay), option.move === "strike" ? "gold" : "secondary")).join("") +
          button("Guard", 'data-ui="duel-guard"' + disabled(blocked || !canPay), "secondary") +
          button("Flee", 'data-ui="duel-flee"' + disabled(pending || duel.waiting_for_party || p.hp <= 0 || duel.withdrawn || duel.turns_remaining <= 0), "secondary") + '</div>' +
          (casts ? '<div class="combat-actions">' + casts + '</div>' : '') +
          (duel.group_rounds && duel.waiting_for_party ?
            '<p role="status">' + (pending ? "Resolving round…" : "Waiting for other raiders…") + '</p>' : '') +
          '<p>Rounds against target: ' + esc(duel.target_rounds?.[selected?.id] || 0) + ' / 15</p>') +
        panel("Defenders", "", '<div class="combat-defender-list">' + targetRows + '</div>') +
        '</div><div class="combat-round-chronicle">' + panel("Battle report", "", combatLog(duel, state)) + '</div></div>';
    }
    const learned = state.magic_nodes.filter(n => n.castable && n.tier > 0);
    const casts = learned.map(n => {
      return button(n.title + ' · ' + n.mana_cost + ' mana',
        'data-ui="duel-cast" data-node="' + esc(n.node_id) + '" title="' + esc(n.description || n.title) + '"' +
        disabled(pending || p.mana < n.mana_cost ||
          !canPay), "secondary");
    }).join('');
    const logs = duel.log.length ?
      combatLog(duel, state) :
      '<p class="small">No combat rounds recorded yet.</p>';
    return heading("", (duel.arena ? "Gauntlet · "+duel.stage+"/10 · " : duel.dungeon ? duel.dungeon.name + " · " + duel.dungeon.stage + "/" + duel.dungeon.total + " · " : "Combat · ") + duel.opponent_name,
      (defending ? "Defending automatically · " : "") +
      "Round " + (duel.round + 1) +
      (duel.max_rounds ? " of " + duel.max_rounds : "") +
      "") + combatTimer(duel) +
      combatPortraits(state, {id:duel.opponent_id || "opponent",
        name:duel.opponent_name, hp:duel.opponent_hp, max_hp:duel.opponent_max_hp, mana:duel.opponent_mana, max_mana:duel.opponent_max_mana}, duel.impacts) +
      '<div class="combat-lower"><div class="combat-control-stack">' +
      (defending ?
        panel("Automatic defense",
          "Your character counterattacks every attacking move without spending stamina.",
          '<p>Your opponent controls the offensive turns. You can watch the battle ' +
          'or flee at any time; you do not need to respond manually.</p>' +
          button("Flee", 'data-ui="duel-flee" title="50% escape chance; a failed attempt invites a counterattack."' +
            disabled(pending), "secondary")) :
      panel("Choose your move", "",
        '<div class="combat-actions">' +
        (state.combat_moves || []).map(option =>
          button(option.move === "strike" ? "Attack" : option.label,
            'data-ui="duel-swing" data-move="' + option.move + '"' +
            disabled(pending || !canPay),
            option.move === "strike" ? "gold" : "secondary")).join('') +
        button("Guard",
          'data-ui="duel-guard"' + disabled(pending ||
            !canPay), "secondary") +
        button("Flee", 'data-ui="duel-flee" title="50% escape chance; a failed attempt invites a counterattack."' +
            disabled(pending), "secondary") +
        '</div>' + (casts ? '<div class="combat-actions">' + casts + '</div>' : '') +
        (duel.pending_ward ? chip("Prepared ward: " +
          duel.pending_ward + " damage") : ""))) +
      '</div><div class="combat-round-chronicle">' +
      panel("Battle report", "", logs) + '</div></div>';
  }

  return { renderPeople, renderProfile, refreshProfile, renderTrade, renderDuel };
}

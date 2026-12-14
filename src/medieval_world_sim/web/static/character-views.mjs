import {playerVisual,characterMarkup,visualGear} from "./character-renderer/adapter.mjs";
const EQUIPMENT_ICONS = {
  all: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  weapon: '<path d="M5 19 19 5l1-3-3 1L3 17m1-4 7 7m-6-1-2 2"/>',
  secondary: '<path d="m6 18 5-5 6-9 3-1-1 3-9 10-5 5m-1-7 6 6"/>',
  offhand: '<path d="M12 2 21 6v6c0 5-9 10-9 10S3 17 3 12V6zM12 6v11"/>',
  helm: '<path d="M4 18V10a8 8 0 0 1 16 0v8h-5v-5H9v5zM4 10h16"/>',
  body: '<path d="m8 3-5 3-1 5 5 2v8h10v-8l5-2-1-5-5-3-4 4zM7 14h10"/>',
  gloves: '<path d="M7 19 4 13V8a1.5 1.5 0 0 1 3 0v3V4a1.5 1.5 0 0 1 3 0v5-6a1.5 1.5 0 0 1 3 0v6-5a1.5 1.5 0 0 1 3 0v6-3a1.5 1.5 0 0 1 3 0v7l-3 5v3H7z"/>',
  greaves: '<path d="M5 3h14l-1 8 2 10h-6l-2-12-2 12H4l2-10z"/>',
  boots: '<path d="M7 3h9v11l5 3v4H3v-4l4-3zM7 7h9M3 18h18"/>',
  ring: '<circle cx="12" cy="14" r="7"/><path d="m8 6 4-4 4 4-4 3z"/>',
  amulet: '<path d="M3 3q0 12 9 12t9-12M12 12l4 5-4 5-4-5z"/>',
  tool: '<path d="M3 6q9-8 18 0l-3 3-6-3-6 3zM12 6v15"/>'
};
const equipmentIcon = slot => '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + EQUIPMENT_ICONS[slot] + '</svg>';
/* Private player's character, inventory, equipment and regional armory pages.
 * All mutations remain in the authenticated server and app.js action handlers.
 */
export function createCharacterViews(ctx) {
  const { esc, pretty, money, button, disabled, isBusy, isPersonalBusy = isBusy, heading,
    panel, characterRow } = ctx;

  function renderInventory() {
    const state = ctx.getState();
    const p = state.player;
    const atCity = !p.destination && !state.world_map?.in_wilderness;
    const stash = atCity ? (p.stored_here || {}) : {};
    const carried = Object.entries(p.inventory).filter(([, qty]) => qty > 0).sort();
    const questItems = Object.entries(p.quest_items || {}).filter(([, qty]) => qty > 0);
    const stored = Object.entries(stash).filter(([, qty]) => qty > 0).sort();
    const carryRows = carried.map(([item, qty]) => {
      const consumable = (p.consumables || []).find(c => c.item === item);
      const track = consumable && p.cooldowns && p.cooldowns[consumable.channel];
      const effect = consumable?.effects;
      const needed = effect ? (
        (effect.health > 0 && p.hp < p.max_hp) ||
        (effect.stamina > 0 && p.stamina < p.max_stamina) ||
        (effect.hunger > 0 && p.hunger > 0) ||
        (effect.mana > 0 && p.mana < p.max_mana)) :
        consumable?.channel === "food" ?
          (p.hp < p.max_hp || p.stamina < p.max_stamina || p.hunger > 0) :
          consumable?.item === "mana_tonic" ? p.mana < p.max_mana : p.hp < p.max_hp;
      const canUse = consumable && track && atCity && p.hp > 0 && !p.defeated_until &&
        track.remaining_minutes + consumable.cooldown_minutes <= track.max_minutes && needed;
      const effects = effect ? Object.entries(effect).filter(([, n])=>n>0)
        .map(([key,n]) => (key === "hunger" ? "−" : "+") + n + " " + key).join(" · ") : "";
      return '<div class="stash-row"><div><strong>' + esc(pretty(item)) +
      '</strong><p>' + qty + ' carried' + (effects ? ' · ' + esc(effects) : '') + '</p></div>' +
      (consumable ? button("Use", 'data-ui="consume" data-item="' +
        esc(item) + '"' + disabled(!canUse || isBusy()), "s secondary") : '') +
      '<label class="sr" for="store-' + esc(item) + '">Quantity</label>' +
      '<input class="qty" id="store-' + esc(item) +
      '" type="number" min="1" max="' + qty + '" value="1">' +
      (atCity ? button("Store", 'data-ui="store" data-item="' + esc(item) + '"' +
        disabled(isBusy()), "s secondary") : '') +
      button("Discard", 'data-ui="discard" data-item="' + esc(item) + '"' +
        disabled(isBusy() || !!p.destination), "s ghost") + '</div>';
    }).join("") ||
      '<p class="empty">No carried goods</p>';
    const stashRows = stored.map(([item, qty]) =>
      '<div class="stash-row"><div><strong>' + esc(pretty(item)) +
      '</strong><p>' + qty + ' in this city</p></div>' +
      '<label class="sr" for="retrieve-' + esc(item) + '">Retrieve quantity</label>' +
      '<input class="qty" id="retrieve-' + esc(item) +
      '" type="number" min="1" max="' + qty + '" value="1">' +
      button("Retrieve", 'data-ui="retrieve" data-item="' + esc(item) + '"' +
        disabled(isBusy()), "s secondary") + '</div>').join("") ||
      '<p class="empty">Nothing stored in this city.</p>';
    return heading("", "Inventory", "") + '<div class="stack">' +
      panel("Carried goods", "", carryRows) +
      (questItems.length ? panel("Quest items", "", questItems.map(([item, qty]) =>
        '<div class="stash-row"><div><strong>' + esc(pretty(item)) + '</strong><p>' + qty + ' carried</p></div></div>').join("")) : "") +
      panel("Stored Goods", atCity ? "Available in " + pretty(p.city) : "",
        atCity ? stashRows : '<p class="empty">Storage is unavailable outside a city.</p>') +
      '</div>';
  }

  function homeMagicPanel(state) {
    const p = state.player;
    // Only mastered spells are learned; inactive specializations remain listed.
    // the same authenticated field-cast action handles all Home casts.
    const learned = (state.magic_nodes || []).filter(
      node => node.tier > 0 && node.unlocked && node.mastered);
    const spells = learned.length ? '<div class="home-spell-list">' +
      learned.map(node => {
        const usable = node.castable &&
          p.mana >= node.mana_cost && !isPersonalBusy();
        const note = !node.active ? pretty(node.school) + ' · Attunement required' :
          pretty(node.school) + ' · ' + node.mana_cost + ' mana';
        return '<div class="home-spell"><div class="home-spell-description">' +
          '<strong>' + esc(node.title) + '</strong><small>' + esc(note) +
          '</small>' + (node.description ? '<small>'+esc(node.description)+'</small>' : '') + '</div>' +
          button("Cast", 'data-ui="field-cast" data-node="' + esc(node.node_id) +
            '"' + disabled(!usable), "secondary") +
          '</div>';
      }).join('') + '</div>' :
      '<p class="small">You have not learned any spells yet</p>';
    return panel("Magic", "", '<div class="immersive-magic' + (learned.length ? '' : ' is-empty') + '">' + spells + '</div>');
  }

  function renderCharacter() {
    const state = ctx.getState();
    const p = state.player, w = p.work;
    const xpNext = 10 * p.level * p.level;
    const career = Object.entries(w.experience).map(([key, xp]) =>
      characterRow(pretty(key), xp + " XP")).join('');
    const homeName = state.housing.tier ? (state.housing.name || state.homes?.find(x => x.id === state.housing.tier)?.name || pretty(state.housing.tier)) +
      " · " + pretty(state.housing.city) : "No residence";
    const lineage = (state.lineage_options || []).find(x => x.id === p.lineage);
    return '<div class="profile-grid home-grid">' +
      panel("Character State", "",
        '<div class="immersive-character-crest" aria-hidden="true"></div>' +
        characterRow("Name", state.name) +
        characterRow("Level", p.level) +
        characterRow("Experience toward next level", p.level_xp + " / " + xpNext) +
        characterRow("Health", p.hp + " / " + p.max_hp) +
        characterRow("Stamina", p.stamina + " / " + p.max_stamina) +
        (p.story?.hidden_pages?.includes("magic") ? "" : characterRow("Mana", p.mana + " / " + p.max_mana)) +
        characterRow("Age", p.age_days + (p.age_days === 1 ?
          " day" : " days"))) +
      panel("Combat Attributes", "",
        ["strength", "defense", "precision", "agility", "focus", "resolve"].map(key => {
          const base = p[key] ?? 1;
          const effective = p.effective_combat_stats?.[key] ?? base;
          return characterRow(pretty(key), effective !== base ? base + " (" + effective + " effective)" : base);
        }).join("") +
        characterRow("Critical Rate", (p.critical_rate ?? 10) + "%") +
        characterRow("Combat experience", p.combat_xp + " XP")) +
      panel("Work Attributes", "",
        characterRow("Manual", w.manual) +
        characterRow("Intelligence", w.intelligence) +
        characterRow("Endurance", w.endurance) +
        characterRow("Completed shifts", w.shifts) +
        (career || '<p class="small">No occupational experience yet.</p>')) +
      panel("Lineage & Trait", "",
        characterRow("Lineage", lineage ? lineage.name : "Unchosen") +
        characterRow("Unique trait", lineage ? lineage.trait : "None") +
        characterRow("Trait status", p.lineage_trait_unlocked ? "Unlocked" :
          "Unlocks at level 3") +
        (lineage ? '<p class="small">' + esc(lineage.trait_description) + '</p>' : '')) +
      panel("Assets", "",
        characterRow("Gold", money(p.gold)) +
        characterRow("Estimated net worth", money(state.net_worth_estimate)) +
        characterRow("Residence", homeName)) +
      (p.story?.hidden_pages?.includes("magic") ? "" : homeMagicPanel(state)) + '</div>';
  }
  const modifierText = mods => Object.entries(mods || {}).map(([attr, pct]) =>
    (pct > 0 ? "+" : "") + pct + "% " + pretty(attr)).join(" · ");
  const gearDetails = gear => {
    const parts = [gear.material, gear.armor_class || gear.family, modifierText(gear.modifiers)].filter(Boolean);
    const set = gear.set_id && pretty(gear.set_id) + " five-piece bonus: " + modifierText(gear.set_bonus);
    return (parts.length ? '<small class="armory-spec">' + esc(parts.join(" · ")) + '</small>' : '') +
      (set ? '<small class="armory-spec">' + esc(set) + '</small>' : '');
  };

  function renderEquipment() {
    const state = ctx.getState();
    const p = state.player;
    const owned = state.gear || [];
    const equipped = state.equipped || {};
    const slots = ["weapon", "secondary", "offhand", "helm", "body",
      "gloves", "greaves", "boots", "ring", "amulet", "tool"];
    const category = ctx.getEquipmentCategory?.() || "all";
    const filters = '<div class="equipment-filters" role="group" aria-label="Filter owned equipment">' +
      ["all", ...slots].map(slot => {
        const label = slot === "all" ? "All equipment" : pretty(slot);
        return '<button type="button" class="equipment-filter' + (category === slot ? ' active' : '') +
          '" data-ui="equipment-category" data-category="' + slot + '" title="' + esc(label) +
          '" aria-label="' + esc(label) + '" aria-pressed="' + (category === slot) + '">' +
          equipmentIcon(slot) + '</button>';
      }).join('') + '</div>';
    const slotRows = '<div class="equipped-grid" aria-label="Currently equipped">' + slots.map(slot => {
      const gear = owned.find(g => g.id === equipped[slot]);
      const label = pretty(slot);
      const name = gear ? pretty(gear.kind) : "Empty";
      return '<div class="equipped-chip' + (gear ? ' filled' : '') + '" title="' +
        esc(label + ': ' + name) + '" aria-label="' + esc(label + ': ' + name) + '">' +
        equipmentIcon(slot) + '<span>' + esc(label) + '</span><strong>' +
        (gear ? esc(name) : '—') + '</strong></div>';
    }).join('') + '</div>';
    const gearRows = owned.filter(gear => category === "all" || gear.slot === category).map(gear => {
      const inUse = equipped[gear.slot] === gear.id;
      return '<div class="equipment-item owned-equipment-item' + (inUse ? ' is-equipped' : '') + '"><div><h3>' + esc(pretty(gear.kind)) +
        ' · #' + gear.id + '</h3><p>Slot: ' + esc(pretty(gear.slot)) +
        ' · Quality ' + gear.quality + ' · Durability ' + gear.durability +
        '/' + gear.max_durability +
        ' · Attack +' + gear.attack + ' · Defense +' + gear.defense +
        '</p>' + gearDetails(gear) + '</div>' +
        '<div class="button-group">' +
        (inUse ? button("Unequip", 'data-ui="unequip" data-slot="' + esc(gear.slot) + '"' + disabled(isPersonalBusy()), "s secondary") :
          button("Equip", 'data-ui="equip" data-gear-id="' + gear.id + '"' + disabled(isPersonalBusy()), "s secondary")) +
        '<button type="button" class="button s ghost equipment-trash" data-ui="discard-gear" data-gear-id="' +
          gear.id + '" title="Discard equipment" aria-label="Discard ' +
          esc(pretty(gear.kind)) + '"' + disabled(isBusy() || !!p.destination) +
          '><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button>' +
        '</div></div>';
    }).join('') || (owned.length ? '<p class="empty">No items in this category.</p>' : '<p class="empty">You own no equipment yet. Starter gear is sold at regional armories.</p>');
    const storedGear = (state.stored_gear_here || []).map(gear =>
      '<div class="equipment-item"><div><h3>' +
      esc(pretty(gear.kind)) + ' · #' + gear.id + '</h3><p>Quality ' +
      gear.quality + ' · Durability ' + gear.durability +
      ' · Stored in ' + esc(pretty(p.city)) + '</p></div>' +
      button("Retrieve", 'data-ui="retrieve-gear" data-gear-id="' +
        gear.id + '"' + disabled(isBusy() || state.world_map?.in_wilderness), "s secondary") + '</div>').join('') ||
      '<p class="small">No equipment stored in this city.</p>';
    const otherStores = Object.entries(p.stored_gear_cities || {})
      .filter(([city, count]) => city !== p.city && count > 0)
      .map(([city, count]) => esc(pretty(city)) + ': ' + count).join(' · ');
    const activeSets = (p.active_equipment_sets || []).map(pretty).join(", ");
    const artPending = visualGear(playerVisual(state)).unavailable.length ?
      '<p class="small">Some equipped pieces do not have 3D artwork yet. Their stats still apply.</p>' : '';
    const totalModifiers = modifierText(p.equipment_modifiers);
    const bonuses = '<p class="small">' + esc(totalModifiers || "No active equipment modifiers.") +
      (activeSets ? ' · Complete sets: ' + esc(activeSets) : '') + '</p>';
    return heading("", "Equipment", "") +
      '<div class="profile-grid">' +
      panel("Equipped Gear", "", characterMarkup(playerVisual(state), state.actor_id || "hero", esc) + artPending + slotRows + bonuses) +
      panel("Owned Equipment", "", filters + gearRows) +
      '</div><div class="equipment-storage-panel">' +
      panel("Stored Equipment", "Unlimited in Crownreach and other settlements; retrieve it in the same city.", storedGear +
        (otherStores ? '<p class="small">Other city armories: ' + otherStores + '</p>' : '')) +
      '</div>';
  }
  function renderArmory() {
    const state = ctx.getState();
    const p = state.player;
    const atCity = !p.destination && !state.world_map?.in_wilderness;
    const categories = [
      { id: "weapons", label: "Weapons", slots: ["weapon", "secondary"] },
      { id: "armor", label: "Armor & Shields",
        slots: ["body", "helm", "gloves", "greaves", "boots", "offhand"] },
      { id: "tools", label: "Tools", slots: ["tool"] },
    ];
    const selected = categories.find(group => group.id === (ctx.getArmoryCategory ?
      ctx.getArmoryCategory() : "weapons")) ||
      categories[0];
    const goods = (state.equipment_catalog || []).filter(item =>
      selected.slots.includes(item.slot));
    const tabs = '<div class="armory-tabs" role="group" aria-label="Equipment category">' +
      categories.map(group => button(group.label + ' · ' +
        (state.equipment_catalog || []).filter(item => group.slots.includes(item.slot)).length,
        'type="button" data-ui="armory-tab" data-category="' + group.id +
        '" aria-pressed="' + (selected.id === group.id) + '"',
        selected.id === group.id ? "secondary active" : "ghost")).join("") +
      '</div>';
    const catalog = goods.map(item =>
      '<div class="inventory-row"><span><strong>' + esc(pretty(item.kind)) +
      '</strong><small class="armory-spec">' + esc(pretty(item.slot)) +
      ' · Attack +' + item.attack + ' · Defense +' + item.defense +
      ' · Durability ' + item.durability + ' · Quality ' + item.quality +
      '</small>' + gearDetails(item) + '</span>' +
      button("Buy · " + money(item.price),
        'data-ui="buy-starter" data-kind="' + esc(item.kind) + '"' +
        disabled(!atCity || isBusy() || p.gold < item.price),
        "s secondary") + '</div>').join("") ||
        '<p class="small">No ' + esc(selected.label.toLowerCase()) +
        ' are currently stocked.</p>';
    const repairRows = (state.gear || []).filter(gear => gear.repair_price > 0).map(gear =>
      '<div class="inventory-row"><span><strong>' + esc(pretty(gear.kind)) + ' · #' + gear.id +
      '</strong><small class="armory-spec">Durability ' + gear.durability + '/' + gear.max_durability +
      '</small></span>' + button("Repair · " + money(gear.repair_price),
      'data-ui="repair-gear" data-gear-id="' + gear.id + '"' +
      disabled(!atCity || isPersonalBusy() || p.gold < gear.repair_price), "s secondary") + '</div>').join("") ||
      '<p class="small">No carried equipment needs repair.</p>';
    return heading("", "Armory & Blacksmith", "") +
      (atCity ?
        '<div class="stack">' + panel("Available Equipment", "Stock varies by city.", tabs + catalog) +
        panel("Repair Equipment", "Restore durability to its maximum.", repairRows) + '</div>' :
        panel("No armory here", "",
          '<p class="small">Visit a settlement to purchase or repair equipment.</p>' +
          button("World Map", 'data-tab="world"', "secondary")));
  }

  return { renderInventory, renderCharacter, renderEquipment, renderArmory };
}

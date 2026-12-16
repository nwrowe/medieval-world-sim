/* Pure view-module checks; no DOM, network or browser globals required. */
import assert from "node:assert/strict";
import { createCommunityViews, beforeCombatCounter, groupCombatFrames, combatTimeRemaining, combatOutcome, gauntletDecisionMarkup } from "../src/medieval_world_sim/web/static/community-views.mjs";
import { createCityViews, trainingFeedback, meadFeedback, raceFrame, paintRaceFrame, raceGeometry, raceCompletionMessage, raceActivity } from "../src/medieval_world_sim/web/static/city-views.mjs";
import { groupCombatChronicle, groupChronicle } from "../src/medieval_world_sim/web/static/chronicle-views.mjs";
import { createCharacterViews } from "../src/medieval_world_sim/web/static/character-views.mjs";
import { createWorldViews, learnedSpellMessage } from "../src/medieval_world_sim/web/static/world-views.mjs";

let query = "", scope = "players", selected = "player:bob", travelIntent = null;
let state = {
  name: "Alice", minute: 0, actor_id: "player:alice", multiplayer: true,
  users: [
    { id: "player:alice", name: "Alice", kind: "human", city: "crownreach",
      hp: 24, max_hp: 24, level: 1, can_attack: false, recovering_minutes: 0 },
    { id: "player:bob", name: "Bob", kind: "human", city: "crownreach",
      hp: 20, max_hp: 24, level: 2, can_attack: true, recovering_minutes: 0,
      presence: "active" },
  ],
  quotes: [], world_items: [], trades: [], gear: [], duel: null, last_duel: null,
  combat_moves: [], magic_nodes: [], contracts: [], guilds: {
    my_guild: null, directory: [], rules: { notice_minutes: 1440, duration_minutes: 1440 }
  },
  merits: { balance: 0, total_earned: 0, achievements: [], upgrades: [] },
  church: { price: 20, available: false }, track: { horses: [], race_cost: 15, entry_fee: 10 },
  arena: { horses: [], riding_level: 1, riding_xp: 0, race_cost: 15, entry_fee: 10, train_cost: 5, cooldown_remaining: 0, courses: [], attributes: [], gauntlet: { opponents: [], active: null, available: true } },
  training_hall: { active: null, schools: [] },
  player: {
    city: "crownreach", gold: 200, hp: 24, max_hp: 24, stamina: 100,
    max_stamina: 100, mana: 100, inventory: {}, work: {
      manual: 0, intelligence: 0, endurance: 0, shifts: 0
    }
  }
};
const encounterRows = groupCombatChronicle([
  { id: 9, kind:"duel_draw", category:"Combat", minute:11,
    encounter_id:1, encounter_attacker:"Alden", encounter_defender:"Bryn",
    encounter_outcome:"Draw", text:"Ended in a draw" },
  { id: 8, kind:"duel_round", category:"Combat", minute:10,
    encounter_id:1, encounter_attacker:"Alden", encounter_defender:"Bryn",
    encounter_outcome:"Draw", text:"Second strike" },
  { id: 7, kind:"duel_fled", category:"Combat", minute:9,
    encounter_id:5, encounter_attacker:"Carol", encounter_defender:"Dale",
    encounter_outcome:"Attacker retreated", text:"Retreated" },
  { id: 5, kind:"duel_started", category:"Combat", minute:5,
    encounter_id:5, encounter_attacker:"Carol", encounter_defender:"Dale",
    encounter_outcome:"Attacker retreated", text:"Started" },
  { id: 1, kind:"duel_started", category:"Combat", minute:1,
    encounter_id:1, encounter_attacker:"Alden", encounter_defender:"Bryn",
    encounter_outcome:"Draw", text:"Started" },
]);
assert.equal(encounterRows.length, 2);
assert.equal(encounterRows[0].id, "encounter-1");
assert.equal(encounterRows[0].actions.length, 3);
assert.equal(encounterRows[0].actions[0].id, 1);
assert.match(encounterRows[0].text, /Alden attacked Bryn.*Draw/);
assert.equal(encounterRows[1].actions.length, 2);
assert.match(encounterRows[1].text, /Carol attacked Dale.*retreated/);
// Consecutive travel entries form expandable, chronological stacks; combat
// actions between them stay boundaries even if moved into an earlier stack.
const travelEvent = (id, text) => Object.freeze({id, category:"Travel",
  kind:"hex_arrived", minute:id, recorded_at:"time-" + id, text});
const travel1 = travelEvent(14, "Arrived at hex 3, 4");
const travel2 = travelEvent(13, "Arrived at hex 2, 4");
const travel3 = travelEvent(11, "Arrived at hex 1, 4");
const travel4 = travelEvent(9, "Departed for Crownreach");
const other = {id:8, category:"Trade", text:"Bought bread"};
const combat = id => ({id, category:"Combat", kind:"duel_round",
  encounter_id:42, text:"Strike"});
const events = [combat(15), travel1, travel2, combat(12), travel3, combat(10), travel4, other];
const travelRows = groupChronicle(events);
assert.deepEqual(travelRows.map(e => e.id), ["encounter-42", "travel-13", 11, 9, 8]);
assert.deepEqual(travelRows[1].actions, [travel2, travel1]);
assert.equal(travelRows[1].category, "Travel");
assert.equal(travelRows[1].text, travel1.text);
assert.equal(travelRows[1].recorded_at, travel1.recorded_at);
assert.equal(groupChronicle([travelEvent(16, "New arrival"), travel1, travel2])[0].id, "travel-13");
assert.deepEqual(groupChronicle([travel1, other, travel2]), [travel1, other, travel2]);
assert.deepEqual(groupChronicle([]), []);
const helpers = {
  esc: value => String(value),
  pretty: value => String(value),
  money: value => Number(value) + "g",
  dur: value => String(value) + "m",
  button: (label, attrs = "") => "<button " + attrs + ">" + label + "</button>",
  disabled: flag => flag ? " disabled" : "",
  isBusy: () => false,
  heading: (_kicker, title) => "<h2>" + title + "</h2>",
  panel: (title, _description, content) => "<section><h3>" + title + "</h3>" + content + "</section>",
  characterRow: (label, value) => "<div>" + label + ":" + value + "</div>",
  progress: (value, max) => "<progress value='" + value + "' max='" + max + "'></progress>",
  chip: label => "<span>" + label + "</span>"
};
const community = createCommunityViews({
  ...helpers, getState: () => state, getPeopleQuery: () => query,
  getSearchScope: () => scope, getMultiMode: () => true,
  getSelectedCharacterId: () => selected, getPending: () => false
});
const city = createCityViews({
  ...helpers, getState: () => state, getLatestContract: () => null,
  getExpandedUniversitySchool: () => null, getPending: () => false,
  getSecureWorldClock: () => true,
  timerAttrs: (_label, seconds) => 'data-timer-fixed="' + seconds + '"',
  timerText: seconds => String(seconds / 60).padStart(2, "0") + ":00"
});
for (const name of ["renderPeople", "renderProfile", "renderTrade", "renderDuel"]) {
  assert.equal(typeof community[name], "function");
  assert.ok(community[name]().length > 35, name + " must render meaningful markup");
}
assert.match(community.renderPeople(), /Bob/);
assert.match(community.renderPeople(), />Attack<\/button>/);
assert.doesNotMatch(community.renderPeople(), /Attack · no entry cost|Both players and NPCs use/);
const profile = community.renderProfile();
assert.match(profile, /Bob/);
assert.doesNotMatch(profile, /Back to Search|personal finances are private|<h2>Bob<\/h2>/);
state.users.push({
  id: "npc:test", name: "Town Guard", kind: "npc", city: "crownreach",
  hp: 24, max_hp: 24, level: 2, can_attack: true,
  recovering_minutes: 0
});
selected = "npc:test";
assert.match(community.renderProfile(),
  /This is a computer-controlled adventurer\. Direct messaging and trade is disabled/);
selected = "player:bob";
state.users.push({
  id: "npc:dara", name: "Dara Flint", kind: "npc", city: "crownreach",
  hp: 24, max_hp: 24, level: 1, can_attack: true, recovering_minutes: 0
});
query = "dar";
const liveSearch = community.renderPeople();
assert.match(liveSearch, /id="people-suggestions"/);
assert.match(liveSearch, /data-ui="profile-open" data-character="npc:dara"/);
assert.match(liveSearch, /Dara Flint/);
assert.doesNotMatch(liveSearch, /To attack, be in the same city/);
query = "";
state.wilderness = {sites:[{id:"crypt",name:"Sunken Crypt",encounter:{enemy:"Restless Sentry",tier:1,available:true}}]};
assert.match(community.renderPeople(), /Restless Sentry/);
assert.match(community.renderPeople(), /data-wilderness="encounter" data-site-id="crypt"/);
query = "restless";
assert.match(community.renderPeople(), /Restless Sentry/);
state.wilderness.sites[0].encounter = null;
assert.doesNotMatch(community.renderPeople(), /Restless Sentry/);
delete state.wilderness;
state.world_items = [{id:"old_coin",category:"Collectible",description:"Worn coin",source:"Investigate crypts",use:"Collect and trade",
  lowest_buy:null,highest_sell:null,market_ask:{price:25,city:"crownreach"},market_value:12.5,market_sales:3,market_volume:4},
  {id:"moonleaf",category:"Resource",market_value:null}];
scope = "market"; query = "collectible";
const catalogSearch = community.renderPeople();
assert.match(catalogSearch,/old_coin/);
assert.match(catalogSearch,/Investigate crypts/);
assert.match(catalogSearch,/25g/);
assert.match(catalogSearch,/12.5 g · 3 sale\(s\), 4 units/);
assert.doesNotMatch(catalogSearch,/moonleaf/);
query = "moonleaf";
assert.match(community.renderPeople(),/No recorded market sales/);
scope = "players"; query = ""; state.world_items = [];
assert.match(community.renderTrade(), /Propose a trade/);
assert.match(community.renderDuel(), /No active duel/);
assert.equal(combatTimeRemaining(90000,0),"1:30");
assert.equal(combatTimeRemaining(180000,1),"3:00");
assert.equal(combatTimeRemaining(500,1500),"0:00");
const afterStrike = {...state,player:{...state.player,hp:20},duel:{
  role:"attacker",round:1,opponent_id:"player:bob",opponent_hp:16,opponent_max_hp:24,
  report_log:["Round 1: [[player:alice]] (Sword) hit [[player:bob]] in the head for 4 damage. [[player:bob]] (Fists) hit [[player:alice]] in the chest for 4 damage."],
  impacts:[{attacker:"player:alice",target:"player:bob",damage:4},{attacker:"player:bob",target:"player:alice",damage:4}]}};
const staged = beforeCombatCounter(state,afterStrike,"duel_turn");
assert.equal(staged.player.hp,24);
assert.equal(staged.duel.opponent_hp,16);
assert.equal(staged.duel.impacts.length,1);
assert.doesNotMatch(staged.duel.report_log[0],/Fists/);
assert.equal(afterStrike.player.hp,20,"authoritative snapshot unchanged");
// Caravan party counters are staged from the committed strike records, not
// inferred from a round number (two party updates can share one round).
const guard1 = {id:"guard1",name:"Caravan guard 1",hp:15,max_hp:18};
const guard2 = {id:"guard2",name:"Caravan guard 2",hp:18,max_hp:18};
const guard3 = {id:"guard3",name:"Caravan guard 3",hp:18,max_hp:18};
const groupBefore = {...state, player:{...state.player,hp:24},duel:{
  group_rounds:true,caravan:true,opponent_id:"trip",opponent_name:"Merchant caravan",
  round:1, waiting_for_party:true, strikes:[{attacker:"player:alice",target:"guard1",damage:3,round:1,region:"chest"}]}};
const groupStrikes = [...groupBefore.duel.strikes,
  {attacker:"player:bob",target:"guard2",damage:2,round:1,region:"head"},
  {attacker:"guard1",target:"player:alice",damage:4,round:1,region:"chest"},
  {attacker:"guard2",target:"player:bob",damage:2,round:1,region:"head"},
  {attacker:"guard3",target:"player:alice",damage:6,round:1,region:"left_arm"}];
const groupAfter = {...groupBefore,player:{...groupBefore.player,hp:14},duel:{
  ...groupBefore.duel,waiting_for_party:false,targets:[guard1,{...guard2,hp:16},guard3],
  strikes:groupStrikes,report_log:groupStrikes.map((_,i)=>"Round 1: strike "+i)}};
const frames = groupCombatFrames(groupBefore,groupAfter);
assert.deepEqual(frames.map(f=>f.state.player.hp),[24,20,20,14]);
assert.deepEqual(frames.map(f=>f.damage),[0,4,0,6]);
assert.deepEqual(frames.map(f=>f.state.duel.report_log.length),[2,3,4,5]);
assert.equal(frames[1].state.duel.impacts[0].attacker,"guard1");
assert.equal(frames[3].state.duel.impacts[0].attacker,"guard3");
assert.equal(groupAfter.player.hp,14);
assert.deepEqual(groupCombatFrames(groupAfter,groupAfter),[]);
const finishedFrames=groupCombatFrames(groupBefore,{...groupAfter,duel:null,last_duel:{...groupAfter.duel,outcome:"lost",rounds:1}});
assert.equal(finishedFrames.at(-1).state.duel.report_log.length,5);
const beforeCombat = state;
state = { ...state, player: { ...state.player, mana: 8, max_mana: 10 },
  combat_moves: [{ move: "strike", label: "Sword", stamina: 4, available: true }],
  magic_stamina_cost: 0, guard_stamina_cost: 2 };
const previewViews = createCommunityViews({
  ...helpers, getState: () => state, getDuelPreviewTarget: () => "player:bob",
  getPending: () => false
});
const attackPreview = previewViews.renderDuel();
assert.match(attackPreview, /24 \/ 24 HP/);
assert.match(attackPreview, /20 \/ 24 HP/);
assert.equal((attackPreview.match(/data-view="front"/g)||[]).length, 2);
assert.doesNotMatch(attackPreview,
  /Choose an opening attack|You can leave this screen|duel-preview-back/);
const battleViews = createCommunityViews({
  ...helpers, getState: () => state, getDuelPreviewTarget: () => null,
  getPending: () => false,
  // Preserve the report's descriptive subtitle so recovery text is testable.
  heading: (_kicker, title, subtitle = "") =>
    "<h2>" + title + "</h2><p>" + subtitle + "</p>"
});
state = { ...state, duel: {
  role: "attacker", opponent_id: "player:bob", opponent_name: "Bob", opponent_hp: 16,
  impacts:[{id:"swing1",target:"player:bob",outcome:"hit",region:"left_arm",damage:4}],
  opponent_max_hp: 24, log: ["Alice strikes"], round: 1, max_rounds: 10
} };
const spellsForCombat = [
  {node_id:"restoration.soothe_wounds", title:"Soothe Wounds", tier:1, unlocked:true, active:true, mastered:true, castable:true, mana_cost:8},
  {node_id:"warding.minor_shield", title:"Minor Shield", tier:1, unlocked:true, active:true, mastered:false, castable:false, mana_cost:8}
];
state.magic_nodes=spellsForCombat;
const inCombat = battleViews.renderDuel();
assert.match(inCombat, /data-ui="duel-cast" data-node="restoration.soothe_wounds"/);
assert.doesNotMatch(inCombat, /data-ui="duel-cast" data-node="warding.minor_shield"/);
assert.match(inCombat, /24 \/ 24 HP/);
assert.match(inCombat, /8 \/ 10 mana/);
assert.doesNotMatch(inCombat, /24 \/ 24 HP · [^<]*stamina/);
assert.match(inCombat, /class="combat-round-chronicle"/);
assert.equal((inCombat.match(/data-view="front"/g)||[]).length, 2);
assert.doesNotMatch(inCombat, /combat-impact-readout/);
assert.match(inCombat, /data-impact="[^>]*left_arm/);
const paidState = {...state, player:{...state.player,stamina:0},
  duel:{...state.duel,entry_stamina:0},combat_moves:[{move:"strike",label:"Sword",stamina:20,available:false}]};
const paidHtml=createCommunityViews({...helpers,getState:()=>paidState,getPending:()=>false}).renderDuel();
assert.doesNotMatch(paidHtml,/data-ui="duel-swing" data-move="strike" disabled/);
assert.doesNotMatch(paidHtml,/data-ui="duel-guard" disabled/);
const unpaidHtml=createCommunityViews({...helpers,getState:()=>({...paidState,duel:{...paidState.duel,entry_stamina:20}}),getPending:()=>false}).renderDuel();
assert.match(unpaidHtml,/data-ui="duel-swing" data-move="strike" disabled/);
assert.doesNotMatch(unpaidHtml,/stamina to enter combat/);

state = { ...state, duel: { caravan:true, role:"attacker", opponent_name:"Merchant caravan",
  turns_remaining:9, targets:[{id:"guard-1",name:"Guard 1",hp:12,max_hp:18},
    {id:"guard-2",name:"Guard 2",hp:18,max_hp:18},{id:"guard-3",name:"Guard 3",hp:0,max_hp:18}],
  log:["Round 1: Sword hit Guard 1","Round 2: Axe hit Guard 2","Round 2: Guard 2 countered"], round:2 } };
state.duel.report_log = [
  "Round 1: [[player:alice]] (Sword) hit Caravan guard 1 in the chest for 4 damage · 14 HP",
  "Round 2: [[player:alice]] (Axe) hit Caravan guard 2 in the head for 3 damage · 15 HP",
  "Round 2: Caravan guard 2 (Fists) hit [[player:alice]] in the right arm for 2 damage · 22 HP"
];
const detailed = battleViews.renderDuel();
assert.equal((detailed.match(/<h4>Round 2<\/h4>/g)||[]).length,1);
assert.ok(detailed.indexOf("<h4>Round 2") < detailed.indexOf("<h4>Round 1"));
assert.match(detailed, /combat-damage-dealt">3 damage/);
assert.match(detailed, /combat-damage-taken">2 damage/);
assert.match(detailed, /combat-name">Caravan guard 2<\/span>/);
assert.match(detailed, /data-ui="profile-open" data-character="player:alice">Alice/);
assert.doesNotMatch(detailed, /damage · 22 HP/);
assert.match(detailed, /0 \/ 0 mana/);
state.duel.group_rounds = true;
state.duel.waiting_for_party = true;
const waiting = battleViews.renderDuel();
assert.match(waiting,/Waiting for other raiders/);
assert.match(waiting,/data-ui="duel-swing"[^>]* disabled/);
assert.match(waiting,/data-ui="duel-flee"[^>]* disabled/);
delete state.duel.group_rounds;
delete state.duel.waiting_for_party;
const ascending = createCommunityViews({...helpers,getState:()=>state,getPending:()=>false,getCombatLogOrder:()=>"oldest"});
assert.ok(ascending.renderDuel().indexOf("<h4>Round 1") < ascending.renderDuel().indexOf("<h4>Round 2"));
const completedState = {...state,duel:null,last_duel:{outcome:"lost",caravan:true,gold:0,xp:0,rounds:2,report_log:state.duel.report_log}};
const completed = createCommunityViews({...helpers,getState:()=>completedState,getPending:()=>false}).renderDuel();
assert.ok(completed.indexOf("<h4>Round 1") < completed.indexOf("<h4>Round 2"));
assert.doesNotMatch(completed, /0 combat XP/);
delete state.duel.report_log;
const caravanCombat = battleViews.renderDuel();
assert.match(caravanCombat, /data-ui="duel-cast" data-node="restoration.soothe_wounds"/);
assert.doesNotMatch(caravanCombat, /data-ui="duel-cast" data-node="warding.minor_shield"/);
state.magic_nodes=[];
assert.match(caravanCombat, /id="caravan-raid-target"/);
assert.match(caravanCombat, /<option value="guard-1" selected>/);
assert.match(caravanCombat, /<option value="guard-2">/);
assert.doesNotMatch(caravanCombat, /<option value="guard-3"/);
assert.match(caravanCombat, /data-ui="duel-swing" data-move="strike"/);
assert.match(caravanCombat, /data-ui="duel-guard"/);
assert.match(caravanCombat, /data-ui="duel-flee"/);
assert.match(caravanCombat, /Sword hit Guard 1/);
assert.match(caravanCombat, /class="combat-lower"/);
assert.ok(caravanCombat.indexOf("Axe hit Guard 2") < caravanCombat.indexOf("Guard 2 countered"));
assert.ok(caravanCombat.indexOf("Guard 2 countered") < caravanCombat.indexOf("Sword hit Guard 1"));
assert.equal((caravanCombat.match(/data-view="front"/g)||[]).length, 2);
state.duel = {...state.duel,last_target_id:"guard-3",
  impacts:[{id:"final-guard",target:"guard-3",outcome:"hit",region:"head",damage:3}]};
assert.match(battleViews.renderDuel(), /<option value="guard-3" selected disabled>/);
assert.match(battleViews.renderDuel(), /data-impact="[^>]*head/);
const switchedViews = createCommunityViews({...helpers,getState:()=>state,getPending:()=>false,
  getCaravanRaidTarget:()=>"guard-2"});
const switched = switchedViews.renderDuel();
assert.match(switched, /data-character-key="combat:guard-2"/);
assert.doesNotMatch(switched, /data-impact="[^>]*head/);
state = { ...state, duel: null, minute: 0,
  player: { ...state.player, defeated_until: 5 },
  last_duel: { outcome: "lost", gold: 3, rounds: 2,
    xp: 1, opponent_id: "player:bob", log: ["Defeated"] } };
const hospitalReport = battleViews.renderDuel();
assert.match(hospitalReport, /Incapacitated/);
assert.doesNotMatch(hospitalReport, /Return to Search/);
state = { ...state, minute: 6 };
const recoveredReport = battleViews.renderDuel();
assert.match(recoveredReport, /Defeat/);
assert.match(recoveredReport, /You have recovered/);
assert.doesNotMatch(recoveredReport, /Incapacitated/);
state = { ...state, duel: null, last_duel: {
  outcome: "won", gold: 0, war_id: "practice:1", war_honor: 14,
  rounds: 3, xp: 5, opponent_id: "player:bob", log: []
} };
assert.match(battleViews.renderDuel(), /War victory · \+14 Honor/);
assert.doesNotMatch(battleViews.renderDuel(), /claimed 0g/);
state = { ...state, guilds: { war: { my_routed: 11 } },
  last_duel: { outcome: "lost", gold: 0, war_id: "practice:1",
    war_honor: 0, rounds: 3, xp: 0,
    opponent_id: "player:bob", log: [] } };
assert.match(battleViews.renderDuel(), /Routed from Banner Clash/);
assert.match(battleViews.renderDuel(), /Recovery: 11m/);
state = beforeCombat;
query = "nonexistent";
assert.doesNotMatch(community.renderPeople(), /profile-open.*Bob/);
const cityNames = [
  "renderStables", "renderChurch", "renderTrack",
  "renderGuilds", "renderMerits", "renderCityHall", "renderJob",
  "renderTraining", "renderTavern", "renderHarbor"
];
for (const name of cityNames) {
  assert.equal(typeof city[name], "function", name);
  assert.ok(city[name]().length > 35, name + " must render meaningful markup");
}
const harbor = city.renderHarbor();
assert.match(harbor, /Crownreach waterfront/);
assert.match(harbor, /Boats and fishing/);
assert.match(harbor, /no voyages, fishing actions, or trades available/);
state = { ...state, player: { ...state.player, city: "ironvale" } };
assert.match(city.renderHarbor(), /Visit Crownreach to explore its harbor/);
state = { ...state, player: { ...state.player, city: "crownreach" } };
state = { ...state, training_hall: { active: {
  school: "rhetoric", index: 0, remaining_minutes: 4320, ends_at: 5760
}, schools: [{
  id: "rhetoric", name: "Rhetoric", stat: "intelligence",
  completed: 0, total: 8, courses: [
    { name: "The Spoken Word", days: 4, tuition: 8, stat_bonus: 1,
      active: true, available: false, completed: false },
    { name: "Memorable Arguments", days: 6, tuition: 12, stat_bonus: 1,
      active: false, available: false, completed: false }
  ]
}] } };
const coursePage = city.renderTraining();
assert.match(coursePage, /data-university-countdown/);
assert.match(coursePage, /value="1440" max="5760"/);
assert.match(coursePage, /25% complete/);
assert.match(coursePage, /university-progress-meter/);
assert.match(coursePage, /data-total-minutes="5760"/);
assert.match(coursePage, /university-school is-active/);
assert.match(coursePage, /university-course is-active/);
assert.doesNotMatch(coursePage, /Graduation: 1 merit|Tuition 8g|simulated days remaining/);
assert.match(coursePage, /Enroll · 12g/);
state.training_hall.schools[0].courses.push({
  name: "Master of Rhetoric", days: 30, tuition: 50, stat_bonus: 5,
  available: false, completed: false, active: false,
  prerequisites_missing: [0,1,2,3,4,5,6]
});
const masterPage = city.renderTraining();
assert.match(masterPage, /data-ui="course-enroll" data-school="rhetoric" data-index="2" disabled/);
assert.doesNotMatch(masterPage, />Locked<|Complete the other 7 courses to unlock/);
state = { ...state, training_hall: { active: null, schools: [] } };

state = { ...state, player: { ...state.player, work: {
  ...state.player.work, manual: 57 } } };
state = { ...state, merits: {
  balance: 1, total_earned: 1,
  achievements: [{ id: "first_steps", name: "First Steps",
    description: "Create your character", award: 1,
    eligible: false, claimed: true }],
  upgrades: [{ id: "roadcraft", name: "Roadcraft", cost: 2,
    level: 1, max_level: 5, next_id: "roadcraft_2",
    description: "5% shorter road journeys", next_description: "10% shorter road journeys" }]
} };
const guildFounding = city.renderGuilds();
assert.match(guildFounding, /minlength="3"/);
assert.match(guildFounding, /Guild names must contain between 3 and 40 characters/);
state = { ...state, guilds: {
  ...state.guilds, my_guild: {
    id: "guild:1", name: "Gray Dawn", role: "leader",
    members: {"player:alice": "leader"},
    rating: 1000, wins: 0, losses: 0
  }
}};
assert.match(city.renderGuilds(), /data-ui="guild-leave"/);
state = { ...state, guilds: {
  ...state.guilds,
  rules: {gain_hits: 10, break_hits: 7},
  my_guild: {...state.guilds.my_guild,
    my_rights: ["invite", "enlist", "milestones", "spoils"],
    enlisted: false, rights: {}},
  war: {
    id:"practice:1", practice:true, status:"live",
    mine:"guild:1", guild_a:"guild:1", guild_b:"practice:guild:1",
    name_a:"Gray Dawn", name_b:"Ashen Company",
    progress_a:25, progress_b:14, advantage:"guild:1",
    pressure_a:0, pressure_b:2, remaining_minutes:60,
    my_routed:0, my_dressings:2, dressing_cooldown:0,
    restore_cooldown:0, present:true,
    roster_a:[{id:"player:alice", name:"Alice", present:true,
      routed_remaining:0, honor:20}],
    roster_b:[{id:"npc:war:1", name:"Sparring Guard 1", present:true,
      routed_remaining:0, honor:5}],
    unlocks:{"guild:1":["field_hospital"]}, used:{"guild:1":[]},
    assistable:[], recent:["Alice defeated Sparring Guard 1"]
  }
}};
const warPage = city.renderGuilds();
assert.match(warPage, /Banner Clash/);
assert.match(warPage, /25%/);
assert.match(warPage, /data-ui="war-milestone" data-power="field_hospital"/);
assert.match(warPage, /data-ui="war-attack" data-target="npc:war:1"/);
assert.match(warPage, /Honor ledger/);
assert.doesNotMatch(warPage, /Ranked wars — framework|administration panel/);
state = { ...state, guilds: {
  ...state.guilds, my_guild: null, war:null
}};
const meritPage = city.renderMerits();
assert.match(meritPage, /Your Renown ledger|First Steps/);
assert.match(meritPage, /Buy · 2 Renown/);
assert.match(meritPage, /data-perk="roadcraft_2"/);
assert.match(meritPage, /1 of 5 levels/);
const claimedFixture = state.merits.achievements[0];
state.merits.achievements[0] = { ...claimedFixture, claimed: false, eligible: true };
assert.match(city.renderMerits(), />Claim<\/button>/);
assert.match(meritPage, /class="button ghost merit-claimed">Claimed<\/span>/);
state.merits.achievements[0] = {...claimedFixture, claimed: false, eligible: false};
assert.doesNotMatch(city.renderMerits(), />Locked<|data-ui="merit-claim" data-achievement="first_steps"/);
state.merits.achievements[0] = claimedFixture;
assert.doesNotMatch(meritPage, /Your merit ledger|Claim merit|Buy · \d+ merits/);
assert.match(meritPage, /class="merits-layout"/);
assert.match(meritPage, /class="merits-columns"/);
assert.doesNotMatch(meritPage, /<h2>Merits<\/h2>|Honor your milestones|Merits are earned once|\+1 merit/);
assert.match(city.renderJob(), /Manual:57/);
assert.match(city.renderJob(), /Occupation/);
state = {...state,tavern:{
  room_price:12,room_available:true,room_cooldown_remaining:0,
  room_boost_remaining:0,mead_price:3,mead_available:true,
  mead_limit:6,mead_remaining:6
}};
assert.match(city.renderTavern(), /Rent room · 12g|Rent room · 12/);
assert.doesNotMatch(createCityViews({...helpers, getState: () => state,
  getSecureWorldClock: () => false, getPending: () => false}).renderTavern(), /Pass time|data-ui="advance"/i);
assert.match(city.renderTavern(), /Buy mead/);
assert.match(city.renderTavern(), /data-tavern-status="room" hidden/);
assert.equal(trainingFeedback({attribute:"strength", stamina:25, gain:6}),
  "You trained 25 stamina and gained 6 strength.");
assert.equal(trainingFeedback({attribute:"resolve", stamina:5, gain:1}),
  "You trained 5 stamina and gained 1 resolve.");
assert.equal(meadFeedback({stamina_gained:4, health_lost:2}),
  "You downed a glass of mead. +4 Stamina · −2 Life.");
assert.equal(meadFeedback({stamina_gained:0, health_lost:2}),
  "You downed a glass of mead. +0 Stamina · −2 Life.");
state = {...state, merits:{...state.merits, upgrades:[
  {id:"strength",name:"Strength",category:"Training",level:0,max_level:5,cost:1,next_id:"strength_1",next_description:"+2%"}
]}};
assert.doesNotMatch(city.renderMerits(), /class="chronicle-tag"/);
state = {...state, tavern:{...state.tavern, room_cooldown_remaining:1430, room_boost_remaining:20, room_available:false}};
assert.match(city.renderTavern(), /data-tavern-status="room">Another room in/);
state = {...state,tavern:{...state.tavern,mead_available:false,mead_remaining:0}};
assert.match(city.renderTavern(), /Cut off/);
assert.doesNotMatch(city.renderTavern(), /until noon/i);
state = {...state,tavern:{...state.tavern,mead_available:true,mead_remaining:6}};
assert.doesNotMatch(city.renderJob(), /Available Work|Complete contract/);
state = {...state, arena: {...state.arena, attributes: ["speed"], horses:[
  {id:"moor_pony", name:"Moor Pony", price:45, owned:false, xp:0, attributes:{speed:46}},
  {id:"valley_runner",name:"Valley Runner",price:90,owned:true,xp:12,attributes:{speed:66}}
], courses:[{id:"meadowring",name:"Meadowring",furlongs:9,condition:"Fast"}]}};
assert.match(city.renderStables(), /Moor Pony/);
assert.match(city.renderStables(), /data-ui="horse-buy"/);
assert.doesNotMatch(city.renderTrack(), /data-ui="horse-buy"|horse-train|Moor Pony/);
assert.match(city.renderTrack(), /Valley Runner/);
assert.doesNotMatch(city.renderTrack(), /data-race-course|Entry 10/);
assert.match(city.renderTrack(), /Custom races/);
assert.match(city.renderTrack(), /Archery/);
const archeryCity=createCityViews({...helpers,getState:()=>state,getArenaSection:()=>"archery"});
assert.match(archeryCity.renderTrack(), /Enter archery contest/);
state.arena.archery={active:{score:2,shots:[{distance:20,points:2,x:.2,y:.3}]}};
assert.match(archeryCity.renderTrack(), /Arrows remaining: 4/);
assert.match(archeryCity.renderTrack(), /60 yd · 15 max points/);
assert.match(archeryCity.renderTrack(), /Arrow 1 · 20 yards/);
const multiplayerArcheryCity=createCityViews({...helpers,getState:()=>state,getArenaSection:()=>"archery",getArcherySection:()=>"multiplayer"});
state.arena.archery={};
state.arena.archery_multiplayer={waiting:[{id:7,host:"Bob"}],match:null,last:null};
assert.match(multiplayerArcheryCity.renderTrack(),/Two-player matchmaking/);
assert.match(multiplayerArcheryCity.renderTrack(),/Bob/);
assert.match(multiplayerArcheryCity.renderTrack(),/data-ui="archery-match-join" data-match="7"/);
const alice=state.actor_id,bob="player:bob";
state.arena.archery_multiplayer.match={id:8,players:[alice],names:{[alice]:"Alice"},scores:{[alice]:0},shots:{[alice]:[]},turn_number:0};
assert.match(multiplayerArcheryCity.renderTrack(),/Waiting for an opponent/);
assert.match(multiplayerArcheryCity.renderTrack(),/Cancel match/);
state.arena.archery_multiplayer.match={id:8,players:[alice,bob],names:{[alice]:"Alice",[bob]:"Bob"},scores:{[alice]:0,[bob]:0},shots:{[alice]:[],[bob]:[]},turn_number:0};
assert.match(multiplayerArcheryCity.renderTrack(),/Your turn/);
assert.match(multiplayerArcheryCity.renderTrack(),/data-ui="archery-match-shoot" data-match="8" data-turn="0"/);
state.arena.archery_multiplayer.match.turn_number=1;
state.arena.archery_multiplayer.match.shots[alice]=[{distance:20,points:3,x:.2,y:.4}];
state.arena.archery_multiplayer.match.scores[alice]=3;
assert.match(multiplayerArcheryCity.renderTrack(),/Waiting for Bob/);
assert.match(multiplayerArcheryCity.renderTrack(),/3 points · 1\/5 arrows/);
state.arena.archery_multiplayer.last={...state.arena.archery_multiplayer.match,winner:alice,reason:"forfeit"};
state.arena.archery_multiplayer.match=null;
assert.match(multiplayerArcheryCity.renderTrack(),/You won! · Forfeit/);
assert.match(city.renderStables(), /Your current horses/);
assert.match(city.renderStables(), /Horses for sale at this location/);
assert.match(city.renderStables(), /data-ui="horse-sell"/);
state.economy = {stable_training:{providers:[{id:"trainer",name:"Silver Stables",price:12,facility:1,shifts:3,can_book:true}],remaining_minutes:0}};
assert.match(city.renderStables(), /Silver Stables/);
assert.match(city.renderStables(), /data-ui="stable-book" data-company="trainer" data-price="12"/);
state.economy.stable_training.booking={company_name:"Silver Stables",breed:"moor_pony",price:12,city:"crownreach",expires_in_minutes:1440};
assert.match(city.renderStables(), /data-ui="stable-cancel"/);
delete state.economy;
// Each track's SVG path has the same measured length for every lane,
// distinct staggered starts, a shared finish line, and real-time duration.
for (const [id, furlongs, oval_furlongs, straight_fraction, stretch_m] of [
  ["meadowring",18,9,.49,348.7], ["crownfield",20,8,.53,376.4],
  ["flintcourse",19,8,.46,351.1], ["longreach",24,12,.47,334.4]
]) {
  const standings = Array.from({length:6},(_,i)=>({id:i?"rival-"+i:"player",name:"Horse "+i,time_ms:120000+i*1000,splits_ms:[60000+i*500,60000+i*500]}));
  state={...state,arena:{...state.arena,last_result:{name:id,course:id,furlongs,oval_furlongs,straight_fraction,stretch_m,standings,breed:"moor_pony",race_id:1,placing:1,prize:30,xp:5,condition:"Fast"}}};
  assert.doesNotMatch(city.renderTrack(), /data-race-presentation|Latest race/);
  const pending={...state.arena.last_result,start_at:Date.now()+60000,finish_at:Date.now()+200000};
  state={...state,arena:{...state.arena,pending_race:pending}};
  const markup=city.renderTrack();
  const paths=[...markup.matchAll(/<path data-race-path="[^"]+" d="([^"]+)"/g)];
  assert.equal(paths.length,6);
  const measurements=paths.map(([,path])=>{
    const segments=[...path.matchAll(/([MLA])([^MLA]+)/g)];
    let prior, length=0, start;
    for(const [,cmd,params] of segments){
      const a=params.trim().split(/\s+/).map(Number), next=a.slice(-2);
      if(cmd==="M") start=next;
      else {
        const chord=Math.hypot(next[0]-prior[0],next[1]-prior[1]);
        length+=cmd==="L"?chord:2*a[0]*Math.asin(Math.min(1,chord/(2*a[0])));
      }
      prior=next;
    }
    return {length,start,end:prior};
  });
  assert.ok(Math.max(...measurements.map(p=>p.length))-Math.min(...measurements.map(p=>p.length))<.001);
  assert.ok(Math.max(...measurements.map(p=>p.end[0]))-Math.min(...measurements.map(p=>p.end[0]))<.001);
  assert.equal(new Set(measurements.map(p=>p.start[0])).size,6);
  const geom=raceGeometry(pending);
  assert.ok(measurements.every(p=>Math.abs(p.length-geom.distance*geom.scale)<.001));
  assert.ok(Math.abs(geom.station(0,1)-geom.station(5,1))<1e-8);
  assert.ok(geom.station(5,.2)>geom.station(0,.2));
  // Stagger shifts the visible leader forward even though it has traveled
  // slightly less distance. Rank must track the same position as the map.
  const comparable={...pending,standings:[
    {id:"player",name:"P",time_ms:100000,splits_ms:[100000]},
    {id:"rival-0",name:"R",time_ms:100100,splits_ms:[100100]}]};
  const frame=raceFrame(comparable,20000);
  assert.equal(frame[0].id,"rival-0");
  assert.ok(frame[0].progress<frame[1].progress);
  assert.ok(frame[0].station>frame[1].station);
  assert.equal(raceFrame(comparable,100001)[0].id,"player");
  assert.match(markup,/data-race-marker="player"[^>]*scale\(1.12\)/);
  assert.match(markup,/data-race-marker="rival-1"[^>]*scale\(0\.8\)/);
  assert.match(markup,/Alice \(Horse 0\)/);
  assert.doesNotMatch(markup,/arena-race-legend|Replace race|Replay race/);
  pending.condition="Sloppy";
  const pre=city.renderTrack();
  assert.match(pre,/Race conditions are expected to be Sloppy\. Wet footing will slow the field, favoring agile, composed horses\./);
  assert.match(pre,/Race starts in/);
  assert.match(pre,/0.0%/);
  assert.doesNotMatch(pre,/120.00s/);
  state.arena.pending_race=null;
}
assert.deepEqual(raceActivity({start_at:60000,finish_at:180000},0),{label:"Race starts in",seconds:60});
assert.deepEqual(raceActivity({start_at:60000,finish_at:180000},60500),{label:"Racing",seconds:120});
assert.deepEqual(raceActivity({start_at:60000,finish_at:180000},180000),{label:"Race finishing",seconds:0});
assert.equal(raceActivity(null),null);
assert.match(raceCompletionMessage({name:"Crownfield",placing:2,standings:Array(6)}),/Crownfield race and finished 2nd of 6/);
const race = {standings:[{id:"player",time_ms:100,splits_ms:[70,30]}, {id:"rival-0",time_ms:120,splits_ms:[30,90]}]};
assert.equal(raceFrame(race,35)[0].id,"rival-0");
assert.equal(raceFrame(race,101)[0].id,"player");
assert.equal(raceFrame(race,101)[0].finished,true);
assert.equal(raceFrame(race,101)[1].finished,false);
assert.equal(raceFrame(race,-60000)[0].progress,0);
// Exercise actual paint ordering and value updates with stand-in DOM nodes.
const fakeText=()=>({textContent:""});
const fakeRows=race.standings.map(e=>{
  const rank=fakeText(),value=fakeText();
  return {dataset:{raceRow:e.id},rank,value,querySelector:sel=>sel.includes("rank")?rank:value};
});
const fakeList={children:[...fakeRows],insertBefore(row,before){
  this.children.splice(this.children.indexOf(row),1);
  const i=before?this.children.indexOf(before):this.children.length;
  this.children.splice(i,0,row);
}};
const fakeStatus=fakeText();
const fakeMarkers=race.standings.map(e=>({dataset:{raceMarker:e.id},setAttribute(_,v){this.transform=v}}));
const fakePaths=race.standings.map(e=>({dataset:{racePath:e.id},getTotalLength:()=>100,getPointAtLength:n=>({x:n,y:0})}));
const fakeContainer={
  querySelectorAll:sel=>sel.includes("row")?fakeRows:sel.includes("marker")?fakeMarkers:fakePaths,
  querySelector:sel=>sel.includes("status")?fakeStatus:fakeList
};
paintRaceFrame(fakeContainer,race,35);
assert.equal(fakeList.children[0].dataset.raceRow,"rival-0");
assert.match(fakeList.children[0].value.textContent,/%$/);
assert.match(fakeMarkers[0].transform,/translate/);
paintRaceFrame(fakeContainer,race,101);
assert.equal(fakeList.children[0].dataset.raceRow,"player");
assert.equal(fakeList.children[0].value.textContent,"0.10s");
assert.match(fakeList.children[1].value.textContent,/%$/);
paintRaceFrame(fakeContainer,race,121);
assert.equal(fakeStatus.textContent,"Race complete");
assert.equal(fakeList.children[1].value.textContent,"0.12s");
// Character pages include inventory, public character attributes, and gear UI.
// They must use fresh state projections instead of caching player inventories.
state = { ...state, name: "Alice", net_worth_estimate: 200,
  housing: { tier: null, city: null }, equipped: {}, gear: [],
  equipment_catalog: [], player: { ...state.player,
    max_stamina: 100, max_mana: 100, cargo: 0, cargo_limit: 12,
    stored_here: {}, storage_cities: {}, consumables: [], cooldowns: {},
    school_xp: { restoration: 0 }, level: 1, level_xp: 0,
    combat_xp: 0, strength: 1, defense: 1,
    work: { ...state.player.work, experience: {} } } };
let equipmentCategory = "all";
const character = createCharacterViews({
  ...helpers, clock: minute => String(minute),
  getEquipmentCategory: () => equipmentCategory,
  getState: () => state
});
for (const name of ["renderInventory", "renderCharacter", "renderEquipment", "renderArmory"]) {
  assert.equal(typeof character[name], "function", name);
  assert.ok(character[name]().length > 35, name + " must render meaningful markup");
}
assert.match(character.renderInventory(), /Inventory/);
assert.match(character.renderInventory(), /Stored Goods/);
assert.match(character.renderInventory(), /No carried goods<\/p>/);
assert.doesNotMatch(character.renderInventory(), /Visit the market or gather resources/);
assert.doesNotMatch(character.renderInventory(), /Equipment & vehicles|Your stored goods/);
assert.doesNotMatch(character.renderInventory(), /Carrying .*Road limit|Crownreach offers unlimited goods storage/);
assert.match(character.renderEquipment(), /Equipped Gear/);
assert.match(character.renderEquipment(), /equipment-storage-panel/);
assert.doesNotMatch(character.renderCharacter(), /oathmere-character|characterAppearanceForm/);
assert.match(character.renderCharacter(), /immersive-character-crest/);
assert.match(character.renderEquipment(), /equipment-filters/);
assert.doesNotMatch(character.renderEquipment(), /Only carried equipment counts/);
const previousState = state;
state = {...state, player:{...state.player, mana:0, max_mana:10, hp:24, max_hp:24,
  inventory:{moonleaf_tonic:1}, cooldowns:{potion:{remaining_minutes:0,max_minutes:1440}},
  consumables:[{item:"moonleaf_tonic",channel:"potion",cooldown_minutes:180,effects:{mana:16,health:0,stamina:0,hunger:0}}]}};
assert.match(character.renderInventory(),/\+16 mana/);
assert.match(character.renderInventory(),/data-ui="consume" data-item="moonleaf_tonic">Use/);
state.player.mana=10;
assert.match(character.renderInventory(),/data-ui="consume" data-item="moonleaf_tonic" disabled>Use/);
state=previousState;
state = {...state, equipped:{helm:12}, gear:[
  {id:12,slot:"helm",kind:"iron_helm",quality:10,durability:20,max_durability:20,attack:0,defense:2},
  {id:13,slot:"body",kind:"plate_armor",quality:10,durability:30,max_durability:30,attack:0,defense:8}
]};
equipmentCategory = "helm";
let equipment = character.renderEquipment();
assert.match(equipment, /data-category="helm" title="helm" aria-label="helm" aria-pressed="true"/);
assert.match(equipment, /data-ui="unequip" data-slot="helm"/);
assert.doesNotMatch(equipment, /data-gear-id="13"/);
assert.match(equipment, /equipped-grid/);
assert.match(equipment, /owned-equipment-item is-equipped/);
assert.match(equipment, /equipment-trash.*data-ui="discard-gear".*aria-label="Discard iron_helm"/);
assert.doesNotMatch(equipment, /data-ui="store-gear"|equipment-figure|Unarmored adventurer/);
equipmentCategory = "body";
equipment = character.renderEquipment();
assert.match(equipment, /data-ui="equip" data-gear-id="13"/);
assert.doesNotMatch(equipment, /data-ui="unequip"/);
equipmentCategory = "tool";
assert.match(character.renderEquipment(), /No items in this category/);
equipmentCategory = "all";
state = previousState;
state = { ...state, equipment_catalog: [
  { kind: "iron_sword", slot: "weapon", attack: 4, defense: 0,
    durability: 10, quality: 10, price: 25 },
  { kind: "leather_helm", slot: "helm", attack: 0, defense: 3,
    durability: 10, quality: 10, price: 15 },
  { kind: "pickaxe", slot: "tool", attack: 0, defense: 0,
    durability: 10, quality: 10, price: 12 }
] };
let category = "armor";
const categorizedArmory = createCharacterViews({
  ...helpers, getState: () => state, getArmoryCategory: () => category
});
assert.match(categorizedArmory.renderArmory(), /Armor & Shields/);
assert.match(categorizedArmory.renderArmory(), /leather_helm/);
assert.doesNotMatch(categorizedArmory.renderArmory(), /iron_sword/);
category = "weapons";
assert.match(categorizedArmory.renderArmory(), /iron_sword/);
assert.doesNotMatch(categorizedArmory.renderArmory(), /leather_helm/);
category = "tools";
assert.match(categorizedArmory.renderArmory(), /pickaxe/);
state = { ...state, player: { ...state.player, inventory: { grain: 3 } } };
assert.match(character.renderInventory(), /3 carried/);
assert.match(character.renderInventory(), /data-ui="discard"/);
state = {...state,world_map:{in_wilderness:true}};
assert.match(character.renderInventory(), /Storage is unavailable outside a city/);
assert.doesNotMatch(character.renderInventory(), /data-ui="store" data-item/);
state = {...state}; delete state.world_map;
const world = createWorldViews({
  ...helpers, getState: () => state, getPending: () => false,
  getSecureWorldClock: () => true,
  getTravelIntent: () => travelIntent,
  getSchool: () => "restoration", setSchool: () => {},
  getSelectedAttunements: () => new Set(),
  getLatestPractice: () => null
});
const beforeStoryState = state;
state = {...state, player:{...state.player,story:{
  status:"active", title:"The Fallen Star", completed:1,total:5,
  current:{id:"steel",title:"Steel and Resolve",text:"Train and equip.",button:"Continue",ready:false,
    objectives:[{label:"Train combat attributes",progress:5,target:10,page:"training-yard"},
                {label:"Equip a weapon",progress:1,target:1,page:"equipment"}]},
  journal:[{title:"A Stranger at the Gates",conclusion:"Welcome.",lore_title:"The Fall",lore:"A star fell."}]
}}};
const storyPage = city.renderCityHall();
assert.match(storyPage,/Chapter 2 of 5/);
assert.match(storyPage,/5\/10/);
assert.match(storyPage,/data-tab="training-yard"/);
assert.match(storyPage,/data-ui="story-advance" data-chapter="steel" disabled/);
assert.match(storyPage,/Lore discovered/);
assert.match(storyPage,/The Fall/);
state.player.story.current.ready = true;
assert.doesNotMatch(city.renderCityHall(),/data-ui="story-advance" data-chapter="steel" disabled/);
state.player.story = {status:"complete",completed:5,total:5,journal:[]};
assert.match(city.renderCityHall(),/Story complete/);
assert.doesNotMatch(city.renderCityHall(),/data-ui="story-advance"/);
state.player.story = {version:"fallen_star_v4",status:"active",chapter:1,total:7,
 quests:[{id:"shelter", title:"A Door Still Open", text:"Find Elin.", status:"accepted",
 guide:"tavern", ready:false, objectives:[{label:"Speak with Elin",progress:0,target:1}]}],journal:[]};
const newQuestPage = city.renderCityHall();
assert.match(newQuestPage,/data-ui="quest-complete" data-quest="shelter" disabled/);
assert.doesNotMatch(newQuestPage,/data-tab="tavern"|The Fallen Star/);
state.player.story = {version:"fallen_star_v6",status:"active",chapter:4,total:7,title:"An edited story",
 quests:[{id:"thief",title:"An edited quest",text:"Find the thief.",status:"accepted",can_fight:true,
 encounter:{intro:"A revised confrontation.",button:"Face the thief"},ready:false,objectives:[]}],journal:[]};
assert.match(city.renderCityHall(),/An edited story · Chapter 4 of 7/);
assert.match(city.renderCityHall(),/Face the thief/);
state.player.story = {version:"fallen_star_v6",status:"complete",chapter:8,total:7,title:"An edited story",
 quests:[],ending:{title:"A new ending",text:"Your tale continues."},journal:[]};
assert.match(city.renderCityHall(),/A new ending/);
assert.match(city.renderCityHall(),/Your tale continues/);

// Completed arcs belong only in the journal. Parallel quests share a
// chapter disclosure; their conclusions and the finale remain readable.
state.player.story = {version:"fallen_star_v7",status:"complete",chapter:8,total:7,
  title:"The Fallen Star",quests:[],ending:{title:"Origins of Oathmere",text:"Your tale continues."},
  journal:[
    {id:"shelter",chapter:1,title:"A Stranger at Dusk",conclusion:"Elin offered a room."},
    {id:"training",chapter:4,title:"Steel and Resolve",conclusion:"You trained."},
    {id:"letter",chapter:4,title:"The Waykeeper's Guidance",conclusion:"Mara marked the route."},
    {id:"oath",chapter:7,title:"Origins of Oathmere",conclusion:"You learned the history."}
  ]};
const archivePage = city.renderCityHall();
assert.match(archivePage,/Story journal/);
assert.match(archivePage,/<details class="story-journal-arc"[^>]*><summary><span class="story-journal-title">The Fallen Star/);
assert.match(archivePage,/Story complete · 7 chapters/);
assert.equal((archivePage.match(/<details class="story-journal-chapter"/g)||[]).length,3);
assert.match(archivePage,/Chapter 4 · 2 quests/);
assert.match(archivePage,/Steel and Resolve/);
assert.match(archivePage,/Mara marked the route/);
assert.match(archivePage,/Your tale continues/);
assert.doesNotMatch(archivePage,/<details[^>]* open[ >]|class="story-panel"|data-ui="quest-(complete|accept)"/);
state.player.story = {...state.player.story,status:"active",chapter:2,journal:state.player.story.journal.slice(0,1),
  quests:[{id:"firewood",title:"An Honest Day's Work",text:"Bring timber.",status:"available",can_accept:true,objectives:[]}]};
const activeJournal = city.renderCityHall();
assert.match(activeJournal,/Chapter 2 of 7/);
assert.match(activeJournal,/Current story/);
assert.match(activeJournal,/A Stranger at Dusk/);
assert.doesNotMatch(activeJournal,/The Fallen Star|Origins of Oathmere/);
assert.ok(activeJournal.indexOf('data-ui="quest-accept"') < activeJournal.indexOf("Story journal"));

state.player.story = {version:"fallen_star_v7",status:"active",chapter:7,total:7,
 quests:[{id:"oath",title:"Origins of Oathmere",text:"The survivors rebuilt.",status:"available",continue_only:true,can_accept:true,objectives:[]}],journal:[]};
const endingPage = city.renderCityHall();
assert.match(endingPage,/data-ui="quest-complete" data-quest="oath">Continue/);
assert.doesNotMatch(endingPage,/Accept quest|Complete quest/);
state.player.story.dialogue = {node:"unopened"};
assert.equal(city.renderTavern(),"");
state.player.story.dialogue.node = "greeting";
assert.match(city.renderTavern(),/Temporarily enhance stat recovery/);
assert.doesNotMatch(city.renderTavern(),/until noon/i);
state.player.quest_items = {stolen_coin_pouch:1};
const inventoryWithPouch = character.renderInventory();
assert.match(inventoryWithPouch,/Quest items/);
assert.match(inventoryWithPouch,/stolen[ _]coin[ _]pouch/i);
assert.doesNotMatch(inventoryWithPouch,/data-item="stolen_coin_pouch"/);
delete state.player.quest_items;

state = beforeStoryState;
// Mission cards use their individual issue day, progress and eligibility.
state = {...state,player:{...state.player,story:{status:"complete",total:7,journal:[]},daily_missions:{
  day:3,status:"open",capacity:3,missions:[
    {day:1,id:"frontier",title:"Frontier Patrol",description:"Win two encounters.",target:2,gold:30,available:true,status:"active",progress:1},
    {day:2,id:"supplies",title:"Supplies for the Road",description:"Gather four resources.",target:4,gold:30,available:true,status:"available",progress:0},
    {day:3,id:"arena",title:"Arena Trial",description:"Win three Gauntlet bouts.",target:3,gold:30,available:false,status:"available",progress:0,unavailable_reason:"The local treasury cannot fund this mission"}
  ]
}}};
const questHub = city.renderCityHall();
assert.match(questHub, /Story quests/);
assert.match(questHub, /No new story quests available yet/);
assert.match(questHub, /Daily missions \(3\/3\)/);
assert.ok(questHub.indexOf("Story quests") < questHub.indexOf("Daily missions"));
assert.ok(questHub.indexOf("Daily missions") < questHub.indexOf("Story journal"));
assert.match(city.renderCityHall(), /data-ui="daily-mission-accept" data-mission="supplies" data-day="2"/);
assert.match(city.renderCityHall(), /data-mission="arena" data-day="3" disabled/);
assert.match(city.renderCityHall(), /local treasury/);
assert.match(city.renderCityHall(), /1\/2/);
assert.doesNotMatch(city.renderCityHall(), /data-ui="daily-mission-claim"/);
state.player.daily_missions.missions[0].status = "ready";
state.player.daily_missions.missions[0].progress = 2;
assert.match(city.renderCityHall(), /data-ui="daily-mission-claim" data-day="1"/);
state.player.daily_missions.missions = [];
assert.match(city.renderCityHall(), /No outstanding missions/);
assert.doesNotMatch(city.renderCityHall(), /data-ui="daily-mission-(accept|claim)"/);
state.player.daily_missions = {status:"locked"};
assert.doesNotMatch(city.renderCityHall(), /Daily missions/);
state.player.story = {version:"fallen_star_v7",status:"active",chapter:1,total:7,quests:[],journal:[]};
assert.doesNotMatch(city.renderCityHall(), /No new story quests available yet/);
state = beforeStoryState;
const oldPropertyState = state;
state = {...state,
  player:{...state.player, gold:1000, inventory:{planks:4}, rested:{status:"Rested",bonus_pct:5,effort_remaining:12,remaining_minutes:100,cooldown_remaining:100}},
  housing:{tier:"room",city:"crownreach",name:"Oak Hollow",facility_slots:1,trade_in:90,facilities:[],vehicles:[]},
  homes:[{id:"room",name:"Modest Dwelling",price:180,facility_slots:1,rested_bonus_pct:5,rested_effort:18},
    {id:"cottage",name:"Cottage",price:800,facility_slots:2,rested_bonus_pct:5,rested_effort:22}],
  facilities:[{id:"comfortable_bed",name:"Comfortable Bed",price:120,min_home_tier:1,materials:{planks:4},description:"Rest better"},
    {id:"stable",name:"Private Stable",price:650,min_home_tier:2,materials:{planks:12},description:"Supports horses"}],
  vehicles:[]
};
const property = world.renderHome();
assert.match(property,/Oak Hollow/);
assert.match(property,/0 of 1 facility slots used/);
assert.match(property,/Comfortable Bed/);
assert.doesNotMatch(property,/Private Stable/);
assert.match(property,/Replace · 710g/);
assert.match(property,/12 efforts remaining/);
assert.match(property,/data-ui="home-rest" disabled/);
assert.match(property,/data-ui="build-facility" data-facility="comfortable_bed"/);
state = oldPropertyState;
const novice = {
  node_id: "restoration.soothe_wounds", title: "Soothe wounds",
  school: "restoration", tier: 1, role: "healing", description: "Mend minor injuries.",
  prerequisites: [], school_xp: 80, required_xp: 0,
  mana_cost: 8, practice_stamina_cost: 8, unlocked: true,
  eligible: false, active: true, mastered: true,
  can_practice: false, castable: true
};
state = { ...state, cities: [
    { id: "crownreach", name: "Crownreach",
      is_current: true, discovered: true, minutes: 0 },
    { id: "ironvale", name: "Ironvale", reachable: true,
      is_current: false, discovered: true, minutes: 90 }
  ], gatherable: {},
  magic_schools: ["restoration"], magic_nodes: [novice],
  player: { ...state.player, attuned_paths: [],
    school_xp: { restoration: 80 }, mana: 100,
    cargo: 14, cargo_limit: 12 } };
const mastered = world.renderMagic();
assert.match(mastered, /Mastered/);
assert.match(mastered, /data-ui="practice"[^>]+disabled/);
assert.doesNotMatch(mastered, /data-ui="field-cast"/);
assert.match(mastered, /data-ui="practice"/);
assert.match(world.renderWorld(), /Travel cargo exceeded/);
travelIntent = "ironvale";
let modal = world.renderTravelConfirmation();
assert.match(modal, /Travel to Ironvale/);
assert.match(modal, /Estimated journey: <strong>90m<\/strong>/);
assert.match(modal, /data-ui="travel-cancel"/);
assert.match(modal, /data-ui="travel-confirm" data-target="ironvale" disabled/);
state = { ...state, player: { ...state.player, cargo: 2 },
  stored_gear_here: [{ id: 94, kind: "sword", quality: 10,
    durability: 20, slot: "weapon" }] };
assert.match(character.renderEquipment(), /data-ui="retrieve-gear"/);
modal = world.renderTravelConfirmation();
assert.match(modal, /data-ui="travel-confirm" data-target="ironvale"/);
assert.doesNotMatch(modal, /data-ui="travel-confirm" data-target="ironvale" disabled/);
travelIntent = null;
assert.equal(world.renderTravelConfirmation(), "");
// The displayed 100/100 threshold must match the authoritative 80-XP cap.
state = { ...state, player: { ...state.player,
  school_xp: { restoration: 30 } },
  magic_nodes: [{ ...novice, mastered: false, can_practice: true,
    practice_ready_minute: 0, school_xp: 30 }] };
const magicPage = world.renderMagic();
assert.match(magicPage, /37\/100/);
assert.match(magicPage, /Restoration channels life-giving energy/);
assert.doesNotMatch(magicPage, /Practice using mana|gradual XP|usable spell|XP needed/);
state = { ...state, magic_nodes: [
  { ...novice, mastered: false, can_practice: true,
    school_xp: 30, castable: false },
  { ...novice, node_id: "restoration.field_healing", title: "Field Healing",
    tier: 2, unlocked: false, active: false, mastered: false,
    eligible: false, required_xp: 30,
    prerequisites: ["restoration.soothe_wounds"] }
] };
assert.doesNotMatch(world.renderMagic(), /Field Healing|Tier 2|Specializations|Insight/);
assert.match(world.renderMagic(), /Mend minor injuries/);
state = {...state, player:{...state.player,school_xp:{restoration:80}},
  magic_nodes:[novice, {...state.magic_nodes[1],eligible:true}]};
assert.match(world.renderMagic(), /Field Healing/);
assert.match(world.renderMagic(), /Begin study/);
assert.doesNotMatch(world.renderMagic(), /Specializations|Tier 3/);
const applied={...state.magic_nodes[1],unlocked:true,active:true,mastered:true,castable:true};
const specialist={...applied,node_id:"restoration.revival",title:"Revival Arts",tier:3,eligible:true,unlocked:false,active:false,mastered:false,castable:false,prerequisites:[applied.node_id]};
const advanced={...specialist,node_id:"restoration.master_healer",title:"Master Healer",tier:4,prerequisites:[specialist.node_id]};
state={...state,player:{...state.player,school_xp:{restoration:180}},magic_nodes:[novice,applied,specialist,advanced]};
let tierThree=world.renderMagic();
assert.match(tierThree,/Tier 3[\s\S]*Revival Arts[\s\S]*magic-specialization[\s\S]*<aside class="magic-practice"/);
assert.doesNotMatch(tierThree,/Master Healer|Tier 4/);
assert.equal(learnedSpellMessage([novice.node_id],[novice]),"You have learned Soothe wounds!");
assert.equal(learnedSpellMessage([],[novice]),"");
assert.doesNotMatch(world.renderMagic(), /XP needed/);
state = { ...state, minute: 0, player:{...state.player,school_xp:{restoration:30},mana:0,stamina:8}, magic_nodes: [{
  ...novice, mastered: false, can_practice: true,
  practice_ready_minute: 120, school_xp: 30
}] };
const staminaOnly = world.renderMagic();
assert.match(staminaOnly, /Practice · 8 stamina/);
assert.doesNotMatch(staminaOnly, /ready in 120m/);
assert.doesNotMatch(staminaOnly, /data-ui="practice"[^>]+disabled/);
state = { ...state, player: { ...state.player, mana: 100, stamina: 7 } };
assert.match(world.renderMagic(), /data-ui="practice"[^>]+disabled/);
// Casting belongs to the Home screen, not the Magic training screen.
state = { ...state, player: { ...state.player, mana: 100, hp: 18,
    work: { ...state.player.work, experience: {} }, discovered_cities: ["crownreach"],
    lineage: "human", lineage_trait_unlocked: false, level: 1,
    level_xp: 0, combat_xp: 0, strength: 1, defense: 1 },
  magic_nodes: [{ ...novice, unlocked: true, active: true, castable: true },
    { ...novice, node_id: "warding.shelter", title: "Shelter",
      school: "warding", active: false, castable: false, mana_cost: 10 }] };
let homeMagic = character.renderCharacter();
assert.match(homeMagic, /<h3>Magic<\/h3>/);
assert.match(homeMagic, /profile-grid home-grid/);
assert.doesNotMatch(homeMagic, /No magical studies|Study magic|Oathmere days|profile-magic-panel/);
assert.match(homeMagic, /data-ui="field-cast" data-node="restoration.soothe_wounds"/);
assert.match(homeMagic, /data-ui="field-cast" data-node="warding.shelter" disabled/);
assert.doesNotMatch(world.renderMagic(), /data-ui="field-cast"/);
state = { ...state, magic_nodes: [
  { ...novice, unlocked: true, active: true, castable: false, mastered: false }
] };
const studying = character.renderCharacter();
assert.match(studying, /You have not learned any spells yet/);
assert.doesNotMatch(studying, /data-ui="field-cast" data-node="restoration.soothe_wounds"/);
state = { ...state, magic_nodes: [{ ...novice, castable: true }] };
state = { ...state, player: { ...state.player, mana: 0 } };
homeMagic = character.renderCharacter();
assert.match(homeMagic, /data-ui="field-cast" data-node="restoration.soothe_wounds" disabled/);
state = { ...state, player: { ...state.player, mana: 100 },
  magic_nodes: [novice] };
let latestPracticeNode = "restoration.soothe_wounds";
const practiceContext = createWorldViews({
  ...helpers, getState: () => state, getPending: () => false,
  getSecureWorldClock: () => true, getTravelIntent: () => null,
  getSchool: () => "restoration", setSchool: () => {},
  getSelectedAttunements: () => new Set(),
  getLatestPractice: () => ({
    nodeId: latestPracticeNode, success: true,
    xp_gained: 1, mana_spent: 0, stamina_spent: 8, roll: 7, chance: 95,
    learned_spells: []
  })
});
const practiceResult = practiceContext.renderMagic();
assert.match(practiceResult, /<aside class="magic-practice"><section class="practice-report"/);
assert.match(practiceResult, /In the church infirmary/);
latestPracticeNode = "divination.read_omens";
const omenResult = practiceContext.renderMagic();
assert.match(omenResult, /You lay a handful of old coins beneath a candle and search their shifting shadows for a pattern\./);
assert.doesNotMatch(omenResult, /In the archive tower/);
assert.doesNotMatch(practiceResult, /practice-rewards|practice-note|\+1 XP|−8 stamina|rolled \/|Practice has no wage/);
console.log("Community, city, magic and storage view modules passed smoke tests");

// Finished reports and popups share the same outcome, including bounty and XP.
const bountyVictory={...state,duel:null,last_duel:{
  outcome:"won",pve:true,opponent_id:"pve:site-1:player:alice",opponent_name:"Restless Sentry",
  opponent_hp:0,opponent_max_hp:24,gold:8,xp:9,xp_awarded:10,rounds:2,
  report_log:["Round 2: [[player:alice]] (Sword) hit [[pve:site-1:player:alice]] for 4 damage"]}};
assert.equal(combatOutcome(bountyVictory).message,"Alice defeated Restless Sentry and claimed a bounty, earning 8 gold and 10 experience.");
assert.equal(combatOutcome(bountyVictory).tone,"success");
assert.equal(combatOutcome(bountyVictory,{outcome:"won",pve:true,opponent_name:"Restless Sentry",
  dungeon:{name:"Hollowmere Crypt",status:"active",cleared:1,total:3}}).title,"Chamber cleared");
assert.equal(combatOutcome(bountyVictory,{outcome:"won",pve:true,opponent_name:"Hollowmere Guardian",
  dungeon:{name:"Hollowmere Crypt",status:"ready",cleared:3,total:3}}).title,"Dungeon cleared");

assert.equal(combatOutcome(bountyVictory,{outcome:"won",pve:true,opponent_name:"Elin’s Pickpocket",xp:11,
  item_drops:[{item:"stolen_coin_pouch",name:"stolen coin pouch",quantity:1}]}).message,
  "Alice defeated Elin’s Pickpocket, earning 11 experience and a stolen coin pouch.");
const winHtml=createCommunityViews({...helpers,getState:()=>bountyVictory,getPending:()=>false}).renderDuel();
assert.match(winHtml,/combat-result-summary success/);
assert.match(winHtml,/and claimed a bounty, earning 8 gold and 10 experience/);
assert.doesNotMatch(winHtml,/Return to map/);
assert.equal(combatOutcome(bountyVictory,{outcome:"lost",opponent_id:"player:bob",gold:2}).tone,"danger");
assert.equal(combatOutcome(bountyVictory,{outcome:"fled"}).message,"You successfully escaped.");
assert.equal(combatOutcome(bountyVictory,{outcome:"won",opponent_id:"player:bob",gold:5,xp:3}).message,"Alice defeated Bob, earning 5 gold and 3 experience.");

// Live public-profile updates must not replace the mounted renderer or buttons.
const oldViewer={visual:"old",getAttribute(){return this.visual},setAttribute(_,value){this.visual=value}};
const nextViewer={getAttribute(){return "new"}};
const oldHeading={innerHTML:"Alice"}, newHeading={innerHTML:"Alice"};
const oldDetails={innerHTML:"Health: 24"}, newDetails={innerHTML:"Health: 23"};
const oldButton={disabled:false}, newButton={disabled:true};
const mockProfile=(viewer,head,details,button)=>({
  querySelector(selector){
    if(selector===".character-public-profile")return this;
    if(selector==="oathmere-character")return viewer;
    if(selector==="[data-profile-heading]")return head;
    if(selector==="[data-profile-details]")return details;
    return null;
  },
  querySelectorAll(){return [button]},
  replaceChildren(){throw new Error("Live profile must not replace its contents")}
});
const liveProfile=mockProfile(oldViewer,oldHeading,oldDetails,oldButton);
const freshProfile=mockProfile(nextViewer,newHeading,newDetails,newButton);
const priorDocument=globalThis.document;
globalThis.document={createElement(){return {innerHTML:"",content:freshProfile}}};
try {
  const profileViews=createCommunityViews({...helpers,getState:()=>bountyVictory,getSelectedCharacterId:()=>"player:alice",getMultiMode:()=>true,getPending:()=>false});
  profileViews.refreshProfile(liveProfile);
  assert.equal(liveProfile.querySelector("oathmere-character"),oldViewer);
  assert.equal(liveProfile.querySelectorAll()[0],oldButton);
  assert.equal(oldDetails.innerHTML,"Health: 23");
  assert.equal(oldButton.disabled,true);
  assert.equal(oldViewer.visual,"new");
} finally {globalThis.document=priorDocument}

// Victory checkpoints are exclusive modal choices, restored on reconnect.
const checkpointState = {player:{stamina:20},arena:{gauntlet:{active:{
  cleared:1,purse:5,fighting:false},opponents:[{stage:1,name:"Arena Recruit"}]}}};
const decision = gauntletDecisionMarkup(checkpointState,helpers);
assert.match(decision,/role="dialog"/);
assert.match(decision,/Arena Recruit defeated/);
assert.match(decision,/Take winnings &amp; leave|Take winnings & leave/);
assert.match(decision,/data-ui="gauntlet-continue"/);
assert.doesNotMatch(gauntletDecisionMarkup({...checkpointState,player:{stamina:0}},helpers),/data-ui="gauntlet-continue" disabled/);
assert.equal(gauntletDecisionMarkup({...checkpointState,duel:{arena:true}},helpers),"");
assert.equal(gauntletDecisionMarkup({arena:{gauntlet:{active:null}}},helpers),"");

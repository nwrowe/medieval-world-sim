/* Headless browser-page contract checks. Run with node tests/test_browser_views.mjs.
 * The page module accepts data and formatting callbacks, not DOM or game actions.
 */
import assert from "node:assert/strict";
import { createWorldViews, pinchMapZoom, zoomAnchorScroll, mapSightFootprint, mapMarkerTransform } from "../src/medieval_world_sim/web/static/world-views.mjs";
import { travelJustArrived, activeCourseEnded } from
  "../src/medieval_world_sim/web/static/live-transitions.mjs";
import { readFileSync } from "node:fs";

let school = "restoration";
let hexIntent = {x:1,y:0};
let selectedCaravan = null;
let ordinaryTravelBusy = false;
let personalBusy = false;
let state = {
  minute: 0,
  cities: [{ id: "crownreach", name: "Crownreach", is_current: true, minutes: 0 }],
  gatherable: {},
  quotes: [],
  magic_schools: ["restoration"],
  magic_nodes: [],
  housing: { city: null, tier: null, facilities: [], vehicles: [], active_vehicle: null },
  homes: [], facilities: [], vehicles: [],
  player: {
    hp: 24, max_hp: 24, defeated_until: null, city: "crownreach",
    destination: null, ready_minute: 0, inventory: {}, gold: 240,
    mana: 100, school_xp: { restoration: 0 }, attuned_paths: [],
  },
};
const views = createWorldViews({
  getState: () => state,
  getHexIntent: () => hexIntent,
  getCaravanSelection: () => selectedCaravan,
  getPending: () => false,
  getSecureWorldClock: () => true,
  getMapZoom: () => 2.5,
  getSchool: () => school,
  setSchool: value => { school = value; },
  getLatestPractice: () => null,
  getSelectedAttunements: () => new Set(),
  esc: v => String(v),
  pretty: v => String(v),
  dur: v => String(v) + "m",
  disabled: flag => flag ? " disabled" : "",
  button: (text, attributes = "") => "<button " + attributes + ">" + text + "</button>",
  panel: (_title, _subtitle, body) => "<section>" + body + "</section>",
  heading: (_kicker, title) => "<h2>" + title + "</h2>",
  isBusy: () => ordinaryTravelBusy || personalBusy,
  isPersonalBusy: () => personalBusy,
  progress: (v, max) => "<progress max='" + max + "' value='" + v + "'></progress>",
  money: v => String(v) + "g",
});
for (const name of ["renderWorld", "renderMarket", "renderMagic", "renderHome"]) {
  assert.equal(typeof views[name], "function", name + " must be exposed");
  assert.ok(views[name]().length > 50, name + " must render");
}
assert.match(views.renderWorld(), /<h2>Map<\/h2>/);
assert.match(views.renderMarket(), /Market/);
assert.match(views.renderMagic(), /Magic/);
assert.match(views.renderHome(), /Property/);
assert.doesNotMatch(views.renderHome(), /Invest in your future/);
// Mutable state is read fresh on every render; there must be no stale snapshot.
state = { ...state, gatherable: { grain: 2 },
  world_map: {
    width: 3, height: 3, relief: Array(9).fill(1), roads: [[1,2],[1,4]],
    paved_edges: [[1,2]], crossings: [[1,4,"bridge"]],
    tiles: [{i: 1, biome: "forest", elevation_m: 120, visible: true,
             sites: [{name: "Old Ruin",kind:"ruin"}]},
             {i: 4, biome: "grassland", elevation_m: 100, visible: false, sites: [{name:"Stone Bridge",kind:"bridge"}]}],
    towns: [{id:"riverwatch",name:"Riverwatch",x:2,y:1}],
    position: [0,0], sight_radius: 2, explored_percent: 3.2,
    caravans: [{id:"caravan-test", name:"Merchant caravan", tier:2,
      origin:"Crownreach", destination:"Riverwatch", position:[0,0],
      marker_position:[0.25,0], cargo:{grain:12, timber:4}, guards:4, remaining_minutes:9}],
    steps: [{x:1,y:0,minutes:4,label:"Old Ruin",path:[[0,0],[1,0]]},
            {x:2,y:1,minutes:12,label:"Riverwatch"}],
  }
};
state.world_map.towns.push({id:"crownreach",name:"Crownreach",x:0,y:0});
const crownMap = views.renderWorld();
// Verify the label is due east of the marker, not northeast.
const crownLabel = crownMap.match(/<text x="([\d.]+)" y="([\d.]+)" dominant-baseline="middle"[^>]*>Crownreach<\/text>/);
assert.ok(crownLabel);
const previousCityMarker = crownMap.slice(0,crownLabel.index).match(/transform="translate\(([\d.]+) ([\d.]+)\)"/g).at(-1);
const crownCenter = previousCityMarker.match(/translate\(([\d.]+) ([\d.]+)\)/);
assert.ok(Math.abs(Number(crownLabel[1])-Number(crownCenter[1])-10) < 1e-6);
assert.equal(crownLabel[2],crownCenter[2]);
state.world_map.towns.pop();
// Alderwick is the sole village with a southwest-anchored name.
state.world_map.tiles[0].sites.push({name:"Alderwick",kind:"village"});
const alderwickMap = views.renderWorld();
const alderwickLabel = alderwickMap.match(/<text x="([\d.-]+)" y="([\d.-]+)" text-anchor="end"[^>]*>Alderwick<\/text>/);
assert.ok(alderwickLabel);
const alderwickCenter = alderwickMap.slice(0,alderwickLabel.index).match(/transform="translate\(([\d.-]+) ([\d.-]+)\)"/g).at(-1).match(/translate\(([\d.-]+) ([\d.-]+)\)/);
assert.ok(Number(alderwickLabel[1]) < Number(alderwickCenter[1]));
assert.ok(Number(alderwickLabel[2]) > Number(alderwickCenter[2]));
state.world_map.tiles[0].sites.pop();
const map = views.renderWorld();
assert.match(map, /<h2>Map<\/h2>/);
assert.match(map, /map-key-city/);
assert.match(map, /map-key-caravan/);
assert.match(map, /data-caravan-count>Caravans in sight: 1/);
assert.match(map, /class="survey-caravan" data-ui="caravan-inspect" data-caravan-id="caravan-test"/);
assert.doesNotMatch(map, /class="caravan-inspector"/);
assert.ok(map.indexOf('class="survey-remembered"') < map.indexOf('class="survey-caravans"'));
selectedCaravan = "caravan-test";
const inspected = views.renderCaravanInspector();
assert.match(inspected, /Merchant caravan/);
assert.match(inspected, /Crownreach → Riverwatch/);
assert.match(inspected, /grain <strong>12<\/strong>/);
assert.match(inspected, /4<\/strong> guards/);
assert.match(inspected, /9m<\/strong> to arrival/);
assert.match(inspected, /data-ui="caravan-close"/);
assert.match(views.renderCaravanMarkers(), /aria-pressed="true"/);
selectedCaravan = "lost-contact";
assert.equal(views.renderCaravanInspector(), "");
selectedCaravan = null;
assert.match(map, /map-key-poi/);
assert.match(map, /map-compass.*Compass: north is up/);
assert.match(map, /map-road-paved.*stroke-dasharray="0.8 2.1"/);
assert.match(map, /map-road-dirt.*stroke-dasharray="1.4 3.5"/);
assert.match(map, /class="map-bridge" transform="rotate\(60.0\)"/);
assert.match(map, /class="map-ruin"/);
assert.match(map, /Explored: 3.2%/);
assert.match(map, /feGaussianBlur stdDeviation="1.7"/);
const remembered = map.match(/<g class="survey-remembered"[^>]*>(.*?)<\/g>/);
assert.ok(remembered, "remembered fog layer must be present even without browser canvas");
assert.match(remembered[0], /fill="#263840" opacity="\.64"/);
assert.match(remembered[0], /pointer-events="none"/);
// Only the two explored cells may receive remembered shading, never
// the seven uncharted ones. The translating mask cuts out current sight.
assert.equal((remembered[1].match(/<polygon/g) || []).length, 2);
assert.match(remembered[0], /mask="url\(#map-continuous-sight\)"/);
assert.ok(map.includes('class="survey-sight-window" transform="'+mapMarkerTransform(state.world_map)+'"'));
assert.match(map, /<mask id="map-continuous-sight" maskUnits="userSpaceOnUse"/);
for (let r=0; r<=7; r++) {
  const path=mapSightFootprint(r);
  const vertices=path.slice(1,-1).split("L").map(p=>p.split(" ").map(Number));
  assert.equal(vertices.length,6*(2*r+1));
  // Perimeter area equals 1+3r(r+1) pointy-top hexagons. No holes or seams.
  const area=Math.abs(vertices.reduce((s,[x,y],i)=>{
    const [u,v]=vertices[(i+1)%vertices.length]; return s+x*v-y*u;
  },0))/2;
  assert.ok(Math.abs(area-(1+3*r*(r+1))*96*Math.sqrt(3))<.1);
}
assert.ok(map.indexOf('class="survey-towns"') < map.indexOf('class="survey-remembered"'));
assert.ok(map.indexOf('class="survey-remembered"') < map.indexOf('class="survey-player"'));
assert.match(map, /Explored · out of sight/);
assert.match(views.renderHexConfirmation(), /data-ui="hex-travel-confirm">Travel<\/button>/);
assert.match(views.renderHexConfirmation(), /Travel to Old Ruin\?/);
const namedStep = state.world_map.steps[0];
state.world_map.steps[0]={...namedStep,label:"Hex (1,0)"};
assert.match(views.renderHexConfirmation(), /Travel to \(1, 0\)\?/);
state.world_map.steps[0]=namedStep;
assert.match(map, /Hotlist · 1 discovered destinations/);
assert.match(map, /Est. 12m/);
assert.match(map, /data-ui="explore-hex" data-x="2" data-y="1"/);
assert.match(map, /survey-site-marker map-destination/);
assert.match(map, /survey-city-marker map-destination/);
assert.match(map, /pointer-events="all"/);
assert.doesNotMatch(map, /Roads and destinations|Gather nearby resources|Time and recovery|Return to a settlement for commerce/i);
assert.doesNotMatch(map, /Exploration and Awareness|A growing atlas/i);
assert.doesNotMatch(map, /Click any highlighted land hex|Journeys use the cost/);
assert.doesNotMatch(map, /grain/);
// No route overlays even if an older payload includes path data.
assert.doesNotMatch(map, /class="survey-journey"/);
assert.match(map, /class="survey-player"/);
assert.match(map, /data-ui="travel" data-target="riverwatch"/);
assert.doesNotMatch(map, /travel-confirm-overlay/);
const healthyState = state;
state = {...state, player:{...state.player, hp:0, defeated_until:state.minute+50}};
const incapacitatedMap = views.renderWorld();
assert.match(incapacitatedMap, /class="survey-player incapacitated"/);
assert.match(incapacitatedMap, /<title>Incapacitated<\/title>/);
state = healthyState;
const idle = state;
// Selection, idle, moving and paused all use the same single toolbar slot
// above the map viewport. Nothing is inserted ahead of the atlas.
function assertFixedJourneySlot(markup, expected) {
  const toolbar = markup.indexOf('class="terrain-map-toolbar"');
  const slot = markup.indexOf('class="map-journey-slot"');
  const zoom = markup.indexOf('class="map-zoom-controls"');
  const viewport = markup.indexOf('class="terrain-map-viewport"');
  assert.ok(toolbar >= 0 && toolbar < slot && slot < zoom && zoom < viewport);
  assert.equal((markup.match(/class="map-journey-slot"/g) || []).length, 1);
  assert.match(markup.slice(slot, zoom), expected);
  assert.doesNotMatch(markup.slice(0, slot), /class="journey(?: |")/);
}
assertFixedJourneySlot(map, /data-ui="hex-travel-confirm"/);
hexIntent = null;
assertFixedJourneySlot(views.renderWorld(), /Ready to travel/);
state = {...idle, player:{...idle.player,destination:"crownreach"}, world_map:{
  ...idle.world_map,steps:[],marker_position:[0.5,0],journey:{label:"Old Ruin",elapsed:2,duration:4}}};
const moving = views.renderWorld();
assertFixedJourneySlot(moving, /data-ui="travel-stop"/);
assert.match(moving, /data-ui="travel-stop"/);
assert.match(moving, /aria-label="Journey progress" value="2" max="4"/);
assert.doesNotMatch(moving, /survey-journey|Complete journey/);
assert.match(moving, /data-journey-remaining/);
state = {...idle,world_map:{...idle.world_map,journey:{paused:true,label:"Old Ruin",reachable:true}}};
assertFixedJourneySlot(views.renderWorld(), /data-ui="travel-resume"/);
assert.match(views.renderWorld(), /data-ui="travel-resume">Resume journey/);
assert.match(views.renderWorld(), /data-ui="travel-abandon">Cancel journey/);
state = idle;
assertFixedJourneySlot(views.renderWorld(), /Ready to travel/);
// The final travel push transitions destination to null. The browser must
// make exactly one final private-map fetch rather than stopping at the prior hex.
assert.equal(travelJustArrived("crownreach", null), true);
assert.equal(travelJustArrived(null, null), false);
assert.equal(travelJustArrived("crownreach", "crownreach"), false);
assert.equal(activeCourseEnded({school:"rhetoric",index:0}, null), true);
assert.equal(activeCourseEnded({school:"rhetoric",index:0},
  {school:"rhetoric",index:0,remaining_minutes:5}), false);
assert.equal(activeCourseEnded(null, null), false);
assert.equal(activeCourseEnded({school:"rhetoric",index:0},
  {school:"rhetoric",index:1}), true);
const appSource = readFileSync(
  new URL("../src/medieval_world_sim/web/static/app.js", import.meta.url), "utf8");
const indexSource = readFileSync(
  new URL("../src/medieval_world_sim/web/static/index.html", import.meta.url), "utf8");
const stylesSource = readFileSync(
  new URL("../src/medieval_world_sim/web/static/styles.css", import.meta.url), "utf8");
assert.match(stylesSource, /\.map-journey-slot \{ height:68px; min-width:0; \}/);
assert.match(stylesSource, /@container \(max-width:460px\) \{\s*\.map-journey-slot \{ height:100px; \}/);
assert.match(stylesSource, /\.shell:has\(\.map-journey-slot\) \.activity-strip \{ display:flex; min-height:34px; \}/);
assert.match(appSource, /mapTravelSettlePending = true/);
assert.match(appSource, /action\("explore_hex", destination, null\)/);
assert.doesNotMatch(appSource, /Hex journey started/i);
assert.match(appSource, /!state\.player\.destination && !mapTravelSettlePending/);
assert.match(appSource, /universityNeedsRefresh = true/);
assert.match(appSource, /refreshFinishedUniversityCourse\(\)/);
assert.match(appSource, /data-encounter-id/);
assert.match(appSource, /chronicleOpenEncounters\.has/);
assert.match(appSource, /chronicleVisibleCount = 50/);
assert.match(appSource, /chronicle-more/);
assert.match(appSource, /groupChronicle\(caravanChronicleEvents/);
assert.match(appSource, /chronicleTag\(e.category\)/);
assert.match(indexSource, /<title>Oathmere<\/title>/);
assert.doesNotMatch(indexSource, /The Five Cities/);
assert.match(stylesSource, /\.profile-magic-panel \{ margin-top:18px/);
assert.match(stylesSource, /\.chat-dock \{[^\n]+width:210px/);
assert.match(stylesSource, /\.chat-game-refresh:first-child/);
assert.match(appSource, /<label for="registerUsername">Email Address<\/label>/);
assert.match(appSource, /<label for="loginUsername">Email Address<\/label>/);
assert.match(appSource, /title: "Renown"/);
// Routine practice is reported in the Magic panel; only mastery gets a toast.
assert.match(appSource, /case "practice": action\("practice_magic", \{ node_id: node \}, null\)/);
const refreshMagicStart = appSource.indexOf('    if (tab === "magic" && !pending) {');
const refreshMagicEnd = appSource.indexOf('    if (tab === "training-yard") {', refreshMagicStart);
assert.ok(refreshMagicStart >= 0 && refreshMagicEnd > refreshMagicStart);
const practiceControl = {dataset:{node:"restoration.soothe_wounds"},disabled:false};
const liveMagic = {player:{stamina:7,mana:100},magic_nodes:[{node_id:practiceControl.dataset.node,can_practice:true,practice_stamina_cost:8}]};
const refreshMagic = new Function("state","root","tab","pending","isBusy",appSource.slice(refreshMagicStart,refreshMagicEnd));
const practiceRoot = {querySelectorAll:()=>[practiceControl]};
refreshMagic(liveMagic,practiceRoot,"magic",false,()=>false);
assert.equal(practiceControl.disabled,true);
liveMagic.player.stamina=8;
liveMagic.player.mana=0;
refreshMagic(liveMagic,practiceRoot,"magic",false,()=>false);
assert.equal(practiceControl.disabled,false);

assert.match(appSource, /learnedSpellMessage\(result\.result\.learned_spells/);
assert.doesNotMatch(appSource, /"Practice completed"/);
assert.match(appSource, /id: "harbor", icon: "⚓", title: "Harbor", onlyCity: "crownreach"/);
assert.match(appSource, /cityhall: \(\) => renderCityHall\(\)/);
assert.match(stylesSource, /\.shell \{\s*background:\s*radial-gradient\(/);
assert.match(stylesSource, /:root\[data-theme="dark"\] \.shell \{/);
assert.match(appSource, /available \+ ' Renown available'/);
assert.doesNotMatch(appSource, /available \+ ' Renown'\s*\+/);
assert.match(appSource, /"Renown earned"/);
assert.doesNotMatch(appSource, /title: "Merits"|"Merit earned"|unspent merit/);
assert.match(appSource, /type="email" autocomplete="email"/);
assert.match(appSource, /a star fell from the heavens/);
assert.match(appSource, /setInterval\(checkServerConnection, 5000\)/);
assert.match(appSource, /cache: "no-store", signal: controller.signal/);
assert.match(appSource, /function markServerDisconnected\(\)/);
assert.match(appSource, /stopLiveEvents\(\);\s*stopPresence\(\);\s*render\(\)/);
assert.match(appSource, /if \(offline\) root.innerHTML = offlinePage\(\)/);
assert.match(appSource, /if \(offline\) await load\(true\)/);
assert.match(appSource, /<h1>Server disconnected<\/h1>/);
assert.doesNotMatch(appSource, /Try reconnecting|Oathmere cannot reach the game server/);
assert.match(appSource, /passwordToggle\("loginPassword"\)/);
assert.match(appSource, /passwordToggle\("registerPassword"\)/);
assert.match(appSource, /passwordToggle\("access"\)/);
assert.match(appSource, /case "toggle-password":/);
assert.match(appSource, /data-activity-key="hospital"/);
assert.match(appSource, /compactWallTime\(Math.max\(1, timerSeconds\(hospitalMinutes \* 60\)\)\)/);
assert.match(stylesSource, /\.merits-columns \{display:grid;grid-template-columns:repeat\(2/);
assert.match(stylesSource, /:root\[data-theme="dark"\] \.entry-card h1/);
assert.match(stylesSource, /:root\[data-theme="dark"\] \.character-name-link:hover/);
assert.match(stylesSource, /:root\[data-theme="dark"\] \.side-nav \.nav-button:disabled/);
assert.doesNotMatch(appSource, /Your account is registered/);
assert.doesNotMatch(appSource, /Level ' \+ spec\.trait_level \+ ' trait/);
assert.doesNotMatch(appSource, /<legend>Choose your lineage<\/legend>/);
const characterSource = readFileSync(
  new URL("../src/medieval_world_sim/web/static/character-views.mjs", import.meta.url),
  "utf8");
assert.match(characterSource, /characterRow\("Age", p\.age_days/);
assert.doesNotMatch(characterSource, /World age \(shared\)/);
assert.doesNotMatch(characterSource, /characterRow\("Birthright"/);
console.log("Browser page module smoke tests passed");

assert.match(appSource,/event\.target\.closest\("#characterAppearanceForm"\)/);
assert.match(appSource,/if \(!pending\) action\("change_appearance"/);
assert.match(appSource,/await action\("change_appearance", \{appearance: next\}, null\)/);
assert.match(appSource,/refreshOnboardingAppearance\(current, playerVisual\(state\)/);
assert.doesNotMatch(appSource,/Appearance updated/);
assert.doesNotMatch(appSource,/Lineage is fixed at registration\.|Saved locally in this browser|panel\("Account & security", "Local development"/);


// Trackpad zoom stays within the existing controls' bounds and preserves the
// world coordinate under the pointer instead of recentering every wheel event.
assert.ok(pinchMapZoom(2.5, -25) > 2.5);
assert.ok(pinchMapZoom(2.5, 25) < 2.5);
assert.equal(pinchMapZoom(2.5, -10000), 4);
assert.equal(pinchMapZoom(2.5, 10000), 1);
assert.equal(pinchMapZoom(2.5, 1, 1), pinchMapZoom(2.5, 16));
assert.equal(zoomAnchorScroll(100, 250, 1000, 2000), 350);
assert.equal(zoomAnchorScroll(350, 500, 2000, 1000), 100);
assert.match(appSource,/!event.ctrlKey/);
assert.match(appSource,/moveMapMarker\(motionSight, atlas, now\)/);
assert.match(appSource,/function animateMapFrame\(now\) \{[^}]*refreshJourneyProgress\(now\)/);
assert.match(appSource,/\{passive: false\}/);

// Selected destinations stay outlined independently of hover; caravan
// interception and reservation share the same explicit server command.
state = {...idle,world_map:{...idle.world_map,
  caravans:[{...idle.world_map.caravans[0],slots:2,
    escort:{target:[1,0],meet_minutes:3,reward:9}}],
  departures:[{id:"next-caravan",name:"Supply wagon",tier:1,destination:"Riverwatch",
    departure_in:12,slots:2,escort:{reward:14}}]}};
hexIntent={x:1,y:0};
assert.match(views.renderWorld(), /class="survey-active-hex"[^>]*pointer-events="none"/);
hexIntent=null;
assert.doesNotMatch(views.renderWorld(), /class="survey-active-hex"/);
selectedCaravan="caravan-test";
assert.match(views.renderCaravanInspector(), />Escort<\/button>/);
assert.doesNotMatch(views.renderCaravanInspector(), /Intercept &|Ambushes are possible|defend automatically/i);
assert.match(views.renderCaravanInspector(), /data-ui="caravan-escort" data-caravan-id="caravan-test"/);
assert.match(views.renderCaravanDepartures(), />Accept<\/button>/);
assert.match(views.renderCaravanMarkers(), /data-tier="[1-4]"/);
state.world_map.caravans[0].escort.meet_minutes=0;
assert.match(views.renderCaravanInspector(), /Join escort/);
assert.doesNotMatch(views.renderCaravanInspector(), /Rendezvous now/);
state.world_map.caravans[0].escort.meet_minutes=3;
state={...state,minute:10,player:{...state.player,destination:"caravan",arrival_minute:14},
  world_map:{...state.world_map,journey:{duration:4},escort:{id:"caravan-test",
    name:"Merchant caravan",phase:"approaching",rendezvous:[1,0],join_minute:14,
    arrival_minute:30,destination:"Unknown settlement",reward:9}}};
assert.match(views.renderWorld(), /Intercepting/);
assert.match(views.renderWorld(), /class="survey-active-hex"/);
assert.match(views.renderWorld(), /data-ui="caravan-abandon"/);
state={...state,minute:14,player:{...state.player,arrival_minute:30},world_map:{
  ...state.world_map,escort:{...state.world_map.escort,phase:"escorting"}}};
assert.match(views.renderWorld(), /Escorting/);
const escortingState = state;
state = {...state, player: {...state.player, hp: 1, defeated_until: 74}};
assert.match(views.renderJourneyControls(), /Escorting · Incapacitated/);
state = escortingState;
assert.doesNotMatch(views.renderJourneyControls(), /Incapacitated/);
assert.match(views.renderCaravanInspector(), /data-ui="caravan-abandon">Abandon escort/);
assert.doesNotMatch(views.renderWorld(), /class="survey-active-hex"/);

// Escort battles update independently without changing the map toolbar height.
state={...state,events:[{id:102,kind:"caravan_raid",minute:14,
  text:"Merchant caravan ambushed · caravan defended · 2 player escorts"}]};
assert.doesNotMatch(views.renderWorld(), /Latest caravan encounter|caravan defended/);
state.world_map.caravans[0].raid_survived=true;
assert.doesNotMatch(views.renderCaravanInspector(), /Survived a road ambush/);
assert.doesNotMatch(appSource, /renderCaravanBattle\(\)/);

// Player raids share a physical rendezvous and use a fixed activity slot.
state={...idle,world_map:{...idle.world_map,escort:null,raid:null,
  caravans:[{...idle.world_map.caravans[0],slots:2,escort:{target:[1,0],meet_minutes:3,reward:9},raid:{target:[1,0],meet_minutes:3,
    stake:5,max_spoils:20,members:0,capacity:3}}]}};
assert.match(views.renderCaravanInspector(), />Raid<\/button>/);
assert.doesNotMatch(views.renderCaravanInspector(), /Plan raid/i);
assert.match(appSource, /requestConfirmation\(\{title:"Are you sure you want to raid this caravan\?",\s*button:"Raid",command:"raid_caravan"/);
const caravanIdle = state;
state = {...state, player:{...state.player,destination:"riverwatch"}};
ordinaryTravelBusy = true;
assert.match(views.renderCaravanInspector(), /data-ui="caravan-escort"/);
assert.match(views.renderCaravanInspector(), /data-ui="caravan-raid"/);
assert.doesNotMatch(views.renderCaravanInspector(), /Finish your current journey first/);
personalBusy = true;
assert.doesNotMatch(views.renderCaravanInspector(), /data-ui="caravan-(escort|raid)"/);
personalBusy = ordinaryTravelBusy = false;
state = caravanIdle;
assert.doesNotMatch(views.renderCaravanInspector(), /stake|at risk|shared spoils|difficulty adjustment/i);
state.world_map.caravans[0].raid.members=1;
assert.match(views.renderCaravanInspector(), /Join raid/);
state={...state,minute:10,player:{...state.player,destination:"caravan",arrival_minute:13},
  world_map:{...state.world_map,journey:{duration:3},raid:{id:"caravan-test",
    name:"Merchant caravan",phase:"approaching",rendezvous:[1,0],join_minute:13,stake:5,members:2}}};
assert.match(views.renderWorld(), /2 raiders/);
assert.doesNotMatch(views.renderWorld(), /at risk/);
assert.match(views.renderWorld(), /class="survey-active-hex"/);
assert.match(views.renderCaravanInspector(), /Abandon raid/);
state={...state,events:[{id:103,kind:"caravan_player_battle",minute:13,text:"Raid defeated"}]};
assert.doesNotMatch(views.renderWorld(), /Raid defeated|Latest caravan delivery/);

// An in-flight survey generates only the already-authorized overlay layers,
// never the full static polygon grid or a replacement progress meter.
const {applyMapSurvey} = await import("../src/medieval_world_sim/web/static/world-views.mjs");
const priorSurvey = {...idle.world_map};
state = {...idle, player:{...idle.player,destination:"riverwatch"},
  world_map:{...priorSurvey,tiles:[...priorSurvey.tiles,
    {i:5,biome:"hills",elevation_m:210,sites:[]}],explored_percent:4.1,
    relief:new Proxy([], {get(){throw Error("partial survey must not enumerate public relief");}})}};
const partial = views.renderMapSurvey();
assert.equal(partial.tiles.length,3);
assert.equal(partial.tiles.find(t=>t.i===5).title,"Hex 2,1 — hills, 210 m");
assert.ok(!Object.keys(partial.layers).includes(".survey-hexes"));
assert.ok(Object.values(partial.layers).every(markup=>!markup.includes("journey-progress")));
const hexes=Array.from({length:9},()=>({
  title:{textContent:"Unexplored terrain"}, attrs:{},
  querySelector(){return this.title;}, setAttribute(k,v){this.attrs[k]=v;}
}));
const rememberedLayer={added:"",insertAdjacentHTML(_,markup){this.added+=markup;}};
const sight={path:"old",getAttribute(){return this.path;},setAttribute(_,value){this.path=value;}};
const nodes=new Map(Object.keys(partial.layers).map(k=>[k,{innerHTML:"old"}]));
nodes.set(".survey-hexes",{children:hexes});
nodes.set(".survey-remembered",rememberedLayer);
nodes.set(".survey-sight-window path",sight);
const marker={};
nodes.set(".survey-player",marker);
const svg={querySelector:k=>nodes.get(k)||null};
assert.ok(applyMapSurvey(svg,partial,priorSurvey));
assert.equal(hexes[5].title.textContent,"Hex 2,1 — hills, 210 m");
assert.equal(hexes[0].title.textContent,"Unexplored terrain");
assert.equal((rememberedLayer.added.match(/<polygon/g)||[]).length,1);
assert.equal(svg.querySelector(".survey-player"),marker);
const oldRemembered=rememberedLayer.added;
assert.ok(applyMapSurvey(svg,partial,state.world_map));
assert.equal(rememberedLayer.added,oldRemembered,"unchanged survey is not regenerated");
assert.equal(applyMapSurvey(svg,{...partial,tiles:[]},state.world_map),false,
  "never retain a survey outside the current authorized terrain");
console.log("Incremental survey keeps the map grid, marker and meter mounted.");

assert.match(appSource, /year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit"/);
assert.match(appSource, /"Travel", "Gathering", "University"/);

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const app = readFileSync(new URL("../src/medieval_world_sim/web/static/app.js", import.meta.url), "utf8");
const start = app.indexOf("  function openingQuestOverlay()");
const end = app.indexOf("  function refreshQuestGuides()", start);
assert.ok(start >= 0 && end > start);
const helpers = new Function("state", "esc", "button", "disabled", "isBusy", `
  let openingQuestDismissed = false, openingScene = 0, openingSceneActor = null;
  ${app.slice(start, end)}
  return { openingQuestOverlay, tutorialPagePrompt, next: () => openingScene++ };
`);
const quest = {id:"shelter", title:"A Stranger at Dusk", status:"available", can_accept:true, objectives:[{label:"Speak with the tavern innkeeper"}]};
const story = {version:"fallen_star_v6", opening_scenes:["First scene", "Second scene", "Third scene"], quests:[quest]};
const state = {actor_id:"hero", player:{story}};
const esc = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll('"',"&quot;");
const {openingQuestOverlay:opening, tutorialPagePrompt:prompt, next} = helpers(state,esc,
  (label,attrs) => '<button '+attrs+'>'+label+'</button>', value => value?" disabled":"", () => false);
for (const text of ["First scene","Second scene"]) {
  const html = opening();
  assert.ok(html.includes(text));
  if (text === "First scene") {
    assert.match(html,/Chapter 1/);
    assert.match(html,/<h2>A Stranger at Dusk<\/h2>/);
  } else {
    assert.doesNotMatch(html,/Chapter 1|A Stranger at Dusk/);
  }
  assert.match(html,/data-ui="quest-opening-continue"/);
  assert.doesNotMatch(html,/Accept quest|The Fallen Star|Your first step|Later/);
  assert.equal((html.match(/<button/g)||[]).length, 1);
  next();
}
assert.match(opening(),/Third scene/);
assert.match(opening(),/Your first step/);
assert.match(opening(),/Speak with the tavern innkeeper/);
assert.doesNotMatch(opening(),/Chapter 1|A Stranger at Dusk/);
assert.match(opening(),/data-ui="quest-accept" data-quest="shelter"/);
assert.doesNotMatch(opening(),/quest-opening-continue|The Fallen Star/);
quest.status = "accepted";
quest.can_interact = true;
quest.interact_page = "tavern";
story.dialogue = {node:"greeting",text:"Elin greets you.",options:[{id:"no_coin",label:"I have none"},{id:"where",label:"Where am I?"}]};
assert.equal(opening(),"");
assert.match(prompt("tavern"),/data-choice="no_coin"/);
assert.match(prompt("tavern"),/data-choice="where"/);
assert.equal(prompt("world"),"");
story.dialogue = {node:"welcome",text:"Welcome to Alderwick.",options:[]};
assert.match(prompt("tavern"),/data-ui="quest-complete" data-quest="shelter">Continue/);
story.dialogue = null;
story.quests = [{id:"firewood", status:"available", can_accept:true, text:"Gather four bundles."}];
assert.match(prompt("tavern"),/quest-morning/);
assert.match(prompt("tavern"),/data-ui="quest-accept" data-quest="firewood"/);
story.quests = [{id:"thief", status:"accepted", title:"A Debt in Steel", can_fight:true}];
assert.match(prompt("world"),/You spot the cutpurse near the trees and raise your dagger/);
const mara = {id:"letter",status:"accepted",title:"The Waykeeper's Guidance",can_interact:true,interact_page:"tavern",interaction:{intro:"A woman sits at a table in the corner.",label:"Approach Mara Venn",response:"Mara pulls down her hood."}};
story.quests = [mara];
assert.match(prompt("tavern"),/A woman sits at a table/);
assert.match(prompt("tavern"),/Approach Mara Venn/);
mara.can_interact = false;
mara.ready = true;
assert.match(prompt("tavern"),/Mara pulls down her hood/);
assert.match(prompt("tavern"),/data-ui="quest-complete" data-quest="letter"/);
story.chapter = 5;
story.quests = [];
story.journal = [{title:"The Waykeeper's Guidance",conclusion:"You look at your map: the road to Crownreach lies southwest."}];
assert.match(prompt("tavern"),/road to Crownreach lies southwest/);
const armorer = {id:"armory",title:"Tools of the Trade",status:"accepted",can_interact:true,interact_page:"armory",interaction:{intro:"The armorer looks up.",label:"Speak with the armorer",response:"Quality and durability determine effectiveness and condition."}};
story.chapter = 6;
story.quests = [armorer];
assert.match(prompt("armory"),/Speak with the armorer/);
armorer.can_interact = false;
armorer.ready = true;
assert.match(prompt("armory"),/Quality and durability/);
assert.match(prompt("armory"),/data-ui="quest-complete" data-quest="armory"/);
const confirmStart = app.indexOf("  function gameConfirmation()");
const confirmEnd = app.indexOf("  function guildLeaveConfirmation()", confirmStart);
const confirm = new Function("confirmationIntent", "esc", "button", app.slice(confirmStart, confirmEnd) + "\nreturn gameConfirmation();");
const modal = confirm({title:"Quest item received", description:"You received a rusty dagger.", button:"Acknowledge", acknowledgeOnly:true}, esc, (label,attrs) => '<button '+attrs+'>'+label+'</button>');
assert.match(modal,/role="dialog"/);
assert.match(modal,/You received a rusty dagger/);
assert.match(modal,/data-ui="game-confirm-accept">Acknowledge/);
assert.doesNotMatch(modal,/Cancel/);
assert.match(app,/accept_quest" && result.result\?\.reward_message/);
assert.match(app,/case "quest-dialogue":\s*action\("quest_dialogue"/);
assert.match(app,/const overnight = body\?\.action === "rent_tavern_room"/);
assert.match(app,/if \(overnight\) tutorialNight = true/);
assert.match(app,/dawn\.className = "quest-dawn-fade"/);
assert.match(app,/secureWorldClock = storyPreview \|\|/);
assert.match(app,/data-activity-key="travel"[\s\S]{0,600}<strong' \+ \(secureWorldClock \? ' data-timer-display'/);
const guideStart = app.indexOf("  function refreshQuestGuides()");
const guideEnd = app.indexOf("  function storyPreviewControls()", guideStart);
const guide = app.slice(guideStart, guideEnd);
assert.match(guide, /querySelectorAll\("\.nav-button\[data-tab\]"\)/);
assert.doesNotMatch(guide,/city-service-link|data-city-service/);
assert.match(guide,/quest-map-guide/);
console.log("Three-scene opening, dialogue, morning quest, and quest guidance markup passed");

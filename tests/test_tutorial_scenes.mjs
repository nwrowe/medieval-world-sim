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
const story = {version:"fallen_star_v5", opening_scenes:["First scene", "Second scene", "Third scene"], quests:[quest]};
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
console.log("Three-scene opening, dialogue options, and morning quest markup passed");

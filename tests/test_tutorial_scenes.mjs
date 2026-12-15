import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createLiveMarkupTracker, createDisclosureMemory } from "../src/medieval_world_sim/web/static/live-transitions.mjs";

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
const story = {version:"fallen_star_v7", opening_scenes:["First scene", "Second scene", "Third scene"], quests:[quest]};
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
story.quests = [{id:"firewood", status:"accepted", guide:"world", title:"An Honest Day’s Work", map_target:[20,22]}];
assert.match(prompt("world"),/Travel to the highlighted region \(20, 22\)/);
story.quests = [{id:"thief", status:"accepted", title:"A Debt in Steel", can_fight:true}];
assert.match(prompt("world"),/You spot the cutpurse near the trees and raise your dagger/);
story.quests[0].encounter = {intro:"An author-written confrontation.",button:"Face the thief"};
assert.match(prompt("world"),/An author-written confrontation/);
assert.match(prompt("world"),/Face the thief/);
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
story.journal = [{id:"letter",title:"Renamed by the writer",conclusion:"You look at your map: the road to Crownreach lies southwest."}];
assert.doesNotMatch(prompt("tavern"),/road to Crownreach lies southwest/);
const armorer = {id:"armory",title:"Tools of the Trade",status:"accepted",can_interact:true,interact_page:"armory",interaction:{intro:"The armorer looks up.",label:"Speak with the armorer",response:"Quality and durability determine effectiveness and condition."}};
story.chapter = 6;
story.quests = [armorer];
assert.match(prompt("armory"),/Speak with the armorer/);
armorer.can_interact = false;
armorer.ready = true;
assert.match(prompt("armory"),/Quality and durability/);
assert.match(prompt("armory"),/data-ui="quest-complete" data-quest="armory"/);
story.quests = [{id:"guilds",status:"accepted",title:"A new guild quest",text:"The guild greets you.",interact_page:"guilds",can_interact:true,interaction_button:"Talk with the guild"}];
assert.match(prompt("guilds"),/Talk with the guild/);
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
const guideBehavior = new Function("state","root","tab","combatNavigationLocked", guide+"\nrefreshQuestGuides();");
const glow = new Set();
const room = {dataset:{ui:"tavern-room"},disabled:false,matches:selector=>selector.includes("tavern-room"),
  classList:{toggle:(name,on)=>on?glow.add(name):glow.delete(name)}};
const fakeRoot = {querySelectorAll:selector=>selector.includes("tavern-room")?[room]:[]};
story.quests = [{id:"letter",status:"accepted",guide:"tavern",objectives:[{key:"waykeeper",progress:0,target:1}]}];
guideBehavior(state,fakeRoot,"tavern",()=>false);
assert.equal(glow.has("quest-guide"), false);
story.quests = [{id:"rest",status:"accepted",guide:"tavern",objectives:[{key:"room",progress:0,target:1}]}];
guideBehavior(state,fakeRoot,"tavern",()=>false);
assert.equal(glow.has("quest-guide"), true);
const introStart=app.indexOf("  function introductionPage()");
const introEnd=app.indexOf("  function passwordToggle(",introStart);
const intro=new Function("state","button",app.slice(introStart,introEnd)+"\nreturn introductionPage();");
assert.match(intro(state,(label)=>label),/Step 4 of 4/);
assert.match(intro(state,(label)=>label),/Welcome to Oathmere/);
assert.match(intro(state,(label)=>label),/Enter Oathmere/);
const appearanceClick=app.slice(app.indexOf('case "onboarding-appearance-done":'),app.indexOf('case "enter-oathmere":'));
assert.doesNotMatch(appearanceClick,/completeIntroduction/);
assert.match(app,/night.className = "quest-night-fade"/);
console.log("Three-scene opening, dialogue, morning quest, and quest guidance markup passed");

// The first live event after navigation must not replace the morning card.
// Subsequent guide decoration must not be mistaken for changed quest content.
const tracker = createLiveMarkupTracker();
story.dialogue = null;
story.quests = [{id:"firewood",status:"available",can_accept:true,text:"Gather four bundles."}];
function surface(markup) {
  let html = markup, writes = 0;
  return {
    get innerHTML() { return html; },
    set innerHTML(value) { html = value; writes++; },
    decorate(value) { html = value; },
    get writes() { return writes; },
  };
}
const morning = prompt("tavern");
const tavern = surface(morning);
tracker.remember(tavern, morning);
assert.equal(tracker.update(tavern,prompt("tavern")),false);
assert.equal(tavern.writes,0);
tavern.decorate(morning.replace("<button ",'<button class="quest-guide" '));
assert.equal(tracker.update(tavern,prompt("tavern")),false);
assert.equal(tavern.writes,0);
story.quests[0].status = "accepted";
assert.equal(tracker.update(tavern,prompt("tavern")),true);
assert.equal(tavern.writes,1);
assert.equal(tavern.innerHTML,"");
assert.equal(tracker.update(tavern,prompt("tavern")),false);
assert.equal(tavern.writes,1);
for (const label of ["quest journal","gathering page","another quest dialog"]) {
  const markup = '<button>Complete</button>';
  const panel = surface(markup);
  tracker.remember(panel);
  panel.decorate('<button class="quest-guide">Complete</button>');
  assert.equal(tracker.update(panel,markup),false,label);
  assert.equal(panel.writes,0,label);
  assert.equal(tracker.update(panel,'<button disabled>Complete</button>'),true,label);
  assert.equal(panel.writes,1,label);
}
assert.match(app,/questMarkup\.remember\(prompt, tutorialPagePrompt\(tab\)\)/);
assert.match(app,/questMarkup\.update\(prompt, tutorialPagePrompt\(tab\)\)/);
assert.match(app,/questMarkup\.update\(current, fresh\.innerHTML\)/);
// Native disclosure state does not change the raw markup baseline, and
// expanded rows survive genuinely changed content or a full page render.
const memory = createDisclosureMemory("details", "data-key");
const disclosure = (key, open=false) => ({open,getAttribute:()=>key});
const oldArc = disclosure("actor1:active:arc",true);
const oldChapter = disclosure("actor1:active:chapter1",true);
memory.remember({querySelectorAll:()=>[oldArc,oldChapter]});
const newArc = disclosure("actor1:active:arc");
const newChapter = disclosure("actor1:active:chapter1");
const newChapter2 = disclosure("actor1:active:chapter2");
const archivedArc = disclosure("actor1:complete:arc");
const otherActor = disclosure("actor2:active:arc");
const nodes = {querySelectorAll:()=>[newArc,newChapter,newChapter2,archivedArc,otherActor]};
memory.restore(nodes);
assert.deepEqual([newArc,newChapter,newChapter2,archivedArc,otherActor].map(x=>x.open),[true,true,false,false,false]);
newChapter.open=false;
memory.remember(nodes);
const rebuilt = disclosure("actor1:active:chapter1",true);
memory.restore({querySelectorAll:()=>[rebuilt]});
assert.equal(rebuilt.open,false);
assert.match(app,/storyJournalExpansion\.remember\(current\)/);
assert.match(app,/storyJournalExpansion\.restore\(current\)/);
assert.match(app,/storyJournalExpansion\.remember\(root\)/);
assert.match(app,/storyJournalExpansion\.restore\(root\)/);
const styles = readFileSync(new URL("../src/medieval_world_sim/web/static/styles.css",import.meta.url),"utf8");
assert.doesNotMatch(styles,/quest-morning-in/);
assert.match(styles,/quest-dawn-in/);
const account = app.slice(app.indexOf("  async function accountSubmit("),app.indexOf("  function newCharacterPage()"));
assert.match(account,/authMessage = error.message/);
assert.doesNotMatch(account,/notify\(error.message/);
assert.match(app,/action\("choose_lineage", \{ lineage \}, null\)/);
const levelSource = app.slice(app.indexOf("  function levelUpOverlay()"),app.indexOf("  function chatReadKey("));
const level = new Function("levelCelebration","state","button", levelSource+"\nreturn levelUpOverlay();");
const celebration = level({from:1,to:2,hp:4,strength:2,defense:1,mana:2},state,label=>label);
assert.match(celebration,/LEVEL 2!/);
assert.match(celebration,/\+4 Health Capacity/);
assert.doesNotMatch(celebration,/\+1 level/i);
console.log("Quest live refresh and notification polish passed");

import assert from "node:assert/strict";
import {playerVisual,visualGear,normalizeVisual,characterMarkup,appearanceForm,refreshOnboardingAppearance,restoreCharacterElement} from "../src/medieval_world_sim/web/static/character-renderer/adapter.mjs";
const state={player:{lineage:"human"},gear:[{id:1,kind:"plate_armor"},{id:2,kind:"leather_cap"},{id:3,kind:"iron_boots"}],equipped:{body:1,helm:2}};
const visual=playerVisual(state);
assert.deepEqual(visualGear(visual).gear,{helm:"leather",body:"steel",gloves:"none",greaves:"none",boots:"none"});
assert.deepEqual(visualGear({...visual,lineage:"elf"}).unavailable,["leather_cap"]);
assert.equal(visualGear({...visual,lineage:"elf"}).gear.helm,"none");
assert.equal(normalizeVisual({lineage:"orc"}).appearance.skinTone,"orcGreen");
assert.equal(normalizeVisual({lineage:"x",appearance:{hair:"evil"}}).appearance.hair,"short02");
assert.match(characterMarkup(visual,"hero",s=>String(s).replaceAll('"',"&quot;")),/data-character-key="hero"/);
console.log("Character appearance/gear adapter checks passed.");
const oath={lineage:"human",worn:{body:"oathbound_armor",gloves:"oathbound_gauntlets"}};
assert.equal(visualGear(oath).gear.body,"oath");
assert.equal(visualGear(oath).gear.gloves,"oath");
assert.deepEqual(visualGear({...oath,lineage:"orc"}).unavailable,["oathbound_armor","oathbound_gauntlets"]);

const form=appearanceForm(visual,String);
assert.equal((form.match(/<select /g)||[]).length,4);
assert.doesNotMatch(form,/<button|Save appearance/i);
assert.equal((appearanceForm(visual,String,true).match(/ disabled>/g)||[]).length,4);
assert.doesNotMatch(characterMarkup(visual,"hero",String),/character-art-fallback|equipment-figure/);

// A cosmetic update keeps the original viewer and form controls mounted;
// a queued selection isn't overwritten by an earlier server response.
const fields=[{name:"hair",value:"bob02"},{name:"hairColor",value:"silver"},{name:"eyeColor",value:"green"},{name:"skinTone",value:"purple"}];
let serialized=JSON.stringify(visual),updates=0;
const viewer={dataset:{characterKey:"hero"},getAttribute:()=>serialized,setAttribute:(attr,value)=>{assert.equal(attr,"data-visual");serialized=value;updates++;}};
const continueButton={disabled:false};
const formNode={querySelectorAll:()=>fields};
const nodes={"oathmere-character":viewer,"#characterAppearanceForm":formNode,'[data-ui="onboarding-appearance-done"]':continueButton};
const container={querySelector:key=>nodes[key]};
assert.equal(refreshOnboardingAppearance(container,visual,"hero",true),true);
assert.equal(fields[0].value,"bob02");
assert.equal(continueButton.disabled,true);
assert.equal(updates,0);
const saved={...visual,appearance:{hair:"bob02",hairColor:"silver",eyeColor:"blue",skinTone:"purple"}};
assert.equal(refreshOnboardingAppearance(container,saved,"hero",true),true);
assert.equal(fields[2].value,"green");
assert.equal(updates,1);
assert.equal(refreshOnboardingAppearance(container,saved,"hero",false),true);
assert.equal(fields[2].value,"blue");
assert.equal(continueButton.disabled,false);
assert.equal(updates,1);
assert.equal(refreshOnboardingAppearance(container,saved,"other",false),false);
console.log("Onboarding controls preserve drafts and viewer identity while saving.");

// Combat viewers are keyed independently; reusing the unchanged WebGL
// elements preserves the character and prevents old hits replaying.
function fakeCharacter(key,impact,visual="{}"){
 const attrs=new Map([["data-impact",impact],["data-visual",visual]]);
 return {dataset:{characterKey:key,view:"front"},attrs,replacements:[],writes:[],
  getAttribute:k=>attrs.get(k)??null,
  setAttribute(k,v){attrs.set(k,v);this.writes.push(k)},
  removeAttribute:k=>attrs.delete(k),
  replaceWith(v){this.replacements.push(v)}};
}
const self = fakeCharacter("combat:hero","null");
const foe = fakeCharacter("combat:guard1","null");
const nextSelf = fakeCharacter("combat:hero",'{"id":"counter"}');
const nextFoe = fakeCharacter("combat:guard1",'{"id":"strike"}');
restoreCharacterElement({querySelectorAll:()=>[nextSelf,nextFoe]},[self,foe]);
assert.equal(nextSelf.replacements[0],self);
assert.equal(nextFoe.replacements[0],foe);
assert.deepEqual(self.writes,["data-impact"]);
assert.deepEqual(foe.writes,["data-impact"]);
const newTarget=fakeCharacter("combat:guard2","null");
restoreCharacterElement({querySelectorAll:()=>[nextSelf,newTarget]},[self,foe]);
assert.equal(newTarget.replacements.length,0);
assert.equal(self.writes.length,1);
console.log("Both combat renderers survive updates without restarting the hit animation.");

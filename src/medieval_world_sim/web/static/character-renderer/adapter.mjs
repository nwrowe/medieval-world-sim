// No Three.js imports here: the rest of the game loads zero 3D files.
export const ART_VERSION = "phase8c-v1";
export const ARMOR_SLOTS = ["helm","body","gloves","greaves","boots"];
const STEEL = {helm:"iron_helm",body:"plate_armor",gloves:"iron_gauntlets",greaves:"iron_greaves",boots:"iron_boots"};
const OATH = {helm:"oathbound_helm",body:"oathbound_armor",gloves:"oathbound_gauntlets",greaves:"oathbound_greaves",boots:"oathbound_boots"};
const LEATHER = {helm:"leather_cap",body:"leather_armor",gloves:"leather_gloves",greaves:"leather_greaves",boots:"leather_boots"};
export const APPEARANCE = {
 hair:{short02:"Short, swept",short04:"Short, cropped",bob02:"Bob",bald:"Bald"},
 hairColor:{brown:"Brown",black:"Black",auburn:"Auburn",blond:"Blond",silver:"Silver"},
 eyeColor:{brown:"Brown",blue:"Blue",green:"Green",black:"Black"},
 skinTone:{fair:"Fair",light:"Light",medium:"Medium",tan:"Tan",deep:"Deep",orcGreen:"Orc green",purple:"Purple"}
};
export function normalizeVisual(data={}) {
 const lineage=["human","elf","dwarf","orc"].includes(data.lineage)?data.lineage:"human";
 const defaults={hair:"short02",hairColor:"brown",eyeColor:"brown",skinTone:lineage==="orc"?"orcGreen":"fair"};
 const appearance=Object.fromEntries(Object.keys(APPEARANCE).map(k=>[k,Object.hasOwn(APPEARANCE[k],data.appearance?.[k])?data.appearance[k]:defaults[k]]));
 const worn=Object.fromEntries(ARMOR_SLOTS.map(slot=>[slot,typeof data.worn?.[slot]==="string"?data.worn[slot]:""]));
 return {lineage,appearance,worn};
}
export function visualGear(data) {
 const {lineage,worn}=normalizeVisual(data),unavailable=[];
 const gear=Object.fromEntries(ARMOR_SLOTS.map(slot=>{
  const kind=worn[slot];
  if(kind===STEEL[slot])return [slot,"steel"];
  if(kind===OATH[slot]&&lineage==="human")return [slot,"oath"];
  if(kind===LEATHER[slot]&&lineage==="human")return [slot,"leather"];
  if(kind)unavailable.push(kind);
  return [slot,"none"];
 }));
 return {gear,unavailable};
}
export function playerVisual(state) {
 const ids=new Map((state.gear||[]).map(g=>[g.id,g.kind]));
 return normalizeVisual({lineage:state.player?.lineage,appearance:state.player?.appearance,
  worn:Object.fromEntries(ARMOR_SLOTS.map(slot=>[slot,ids.get(state.equipped?.[slot])||""]))});
}
export function characterMarkup(visual,key,esc,{front=false,impact=null}={}) {
 const data=normalizeVisual(visual);
 return '<oathmere-character data-character-key="'+esc(key)+'" data-visual="'+esc(JSON.stringify(data))+'"'+
  (front?' data-view="front" data-impact="'+esc(JSON.stringify(impact))+'"':"")+'></oathmere-character>';
}
export function appearanceForm(visual,esc,pending=false) {
 const {appearance}=normalizeVisual(visual);
 const labels={hair:"Hair style",hairColor:"Hair color",eyeColor:"Eye color",skinTone:"Skin tone"};
 return '<form id="characterAppearanceForm" class="character-appearance-form">'+Object.keys(APPEARANCE).map(k=>
  '<label>'+labels[k]+'<select name="'+k+'"'+(pending?' disabled':'')+'>'+Object.entries(APPEARANCE[k]).map(([v,label])=>
   '<option value="'+esc(v)+'"'+(v===appearance[k]?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>').join('')+
  '</form>';
}
// Keep the actual dropdowns and turntable mounted while onboarding saves.
export function refreshOnboardingAppearance(container, visual, key, saving) {
 const viewer=container.querySelector("oathmere-character");
 const form=container.querySelector("#characterAppearanceForm");
 const next=container.querySelector('[data-ui="onboarding-appearance-done"]');
 if(!viewer||!form||!next||viewer.dataset.characterKey!==String(key))return false;
 const normalized=normalizeVisual(visual),serialized=JSON.stringify(normalized);
 if(viewer.getAttribute("data-visual")!==serialized)viewer.setAttribute("data-visual",serialized);
 // Do not overwrite a newer draft while an earlier request is being saved.
 if(!saving)for(const field of form.querySelectorAll("select")){
  if(Object.hasOwn(normalized.appearance,field.name)&&field.value!==normalized.appearance[field.name])
   field.value=normalized.appearance[field.name];
 }
 next.disabled=saving;
 return true;
}
// A bounded, appearance-keyed cache shares pending and completed renders
// across guards, encounters and target switches. Equipment/appearance changes
// automatically get a new key; health/hit state never invalidates the art.
export function createPortraitCache(render, limit=40) {
 const cache=new Map();
 return visual=>{
  const data=normalizeVisual(visual),key=JSON.stringify(data);
  if(cache.has(key)){const item=cache.get(key);cache.delete(key);cache.set(key,item);return item}
  const promise=Promise.resolve().then(()=>render(data)).catch(error=>{
   if(cache.get(key)===promise)cache.delete(key);
   throw error;
  });
  cache.set(key,promise);
  while(cache.size>limit)cache.delete(cache.keys().next().value);
  return promise;
 };
}
const combatPortrait=createPortraitCache(async visual=>{
 const {renderCombatPortrait}=await import("./viewer.mjs");
 return renderCombatPortrait(visual);
});
export function prewarmCombatPortrait(visual){void combatPortrait(visual).catch(()=>{})}
export function portraitImpactPosition(portrait,region,outcome,width,height){
 const position=portrait?.positions[outcome==="miss"?"miss":region]||portrait?.positions.chest;
 if(!position||!width||!height)return null;
 const scale=Math.min(width/portrait.width,height/portrait.height);
 const w=portrait.width*scale,h=portrait.height*scale;
 return {x:((width-w)/2+position.x*w/100)/width*100,
         y:((height-h)/2+position.y*h/100)/height*100};
}
function createCombatPortraitViewer(stage,onResize){
 const image=document.createElement("img");
 image.className="combat-portrait-image";image.alt="";image.draggable=false;stage.append(image);
 let current=null,revision=0,disposed=false;
 const observer=new ResizeObserver(onResize);observer.observe(stage);
 return {
  async update(visual){
   const ticket=++revision,portrait=await combatPortrait(visual);
   if(disposed||ticket!==revision)return null;
   current=portrait;image.src=portrait.src;
   return {unavailable:portrait.unavailable};
  },
  impactPosition(region,outcome){return portraitImpactPosition(current,region,outcome,stage.clientWidth,stage.clientHeight)},
  dispose(){disposed=true;revision++;observer.disconnect();image.remove()}
 };
}
// Custom element remains mounted across shell re-renders. Generation guards
// prevent older async equipment loads from replacing newer player state.
export function registerCharacterElement() {
 if(typeof customElements==="undefined"||customElements.get("oathmere-character"))return;
 class CharacterElement extends HTMLElement {
  static observedAttributes=["data-visual","data-impact"];
  #viewer=null;#loading=null;#timer=null;#version=0;#last="";#status=null;#stage=null;#marker=null;#impactId=null;
  connectedCallback(){
   clearTimeout(this.#timer);if(!this.#loading&&!this.#viewer)this.#start();
   else if(this.#viewer){this.#refresh();this.#paintImpact()}
  }
  disconnectedCallback(){
   this.#timer=setTimeout(()=>{
    this.#version++;this.#viewer?.dispose();this.#viewer=null;this.#last="";this.#loading=null;
    this.#stage?.remove();this.#status?.remove();this.#stage=null;this.#status=null;this.#marker=null;this.#impactId=null;
   },50);
  }
  attributeChangedCallback(name){
   if(!this.isConnected||!this.#viewer)return;
   if(name==="data-impact")this.#paintImpact();else this.#refresh();
  }
  #paintImpact(){
   if(!this.#marker||!this.#viewer)return;
   let hit;try{hit=JSON.parse(this.getAttribute("data-impact")||"null")}catch{return}
   if(!hit){this.#marker.hidden=true;this.#impactId=null;return}
   const point=this.#viewer.impactPosition(hit.region,hit.outcome);
   if(!point)return;
   const marker=this.#marker;
   marker.style.left=point.x+"%";marker.style.top=point.y+"%";
   marker.dataset.outcome=hit.outcome;
   marker.textContent="×";
   marker.hidden=false;
   if(hit.id!==this.#impactId){
    this.#impactId=hit.id;
    marker.classList.remove("combat-impact-pulse");void marker.offsetWidth;marker.classList.add("combat-impact-pulse");
   }
  }
  async #start(){
   const ticket=++this.#version;
   this.#stage?.remove();this.#status?.remove();
   const front=this.dataset.view==="front";
   const stage=document.createElement("div");stage.className="character-art-stage";
   if(!front)stage.tabIndex=0;
   stage.setAttribute("aria-label",front?"Front-facing combat character":"3D character view. Drag horizontally or use left and right arrows to turn.");
   if(front){
    this.#marker=document.createElement("span");this.#marker.className="combat-impact-marker";this.#marker.hidden=true;
    this.#marker.setAttribute("aria-hidden","true");
    this.#marker.addEventListener("animationend",e=>e.currentTarget.classList.remove("combat-impact-pulse"));
    stage.append(this.#marker);
   }
   const status=document.createElement("p");status.className="character-art-status";status.setAttribute("aria-live","polite");status.textContent="Loading character…";
   this.#stage=stage;this.#status=status;this.append(stage,status);
   this.#loading=(async()=>{
    try{
     const onResize=()=>this.#paintImpact();
     const viewer=front?createCombatPortraitViewer(stage,onResize):
      await import("./viewer.mjs").then(({createViewer})=>this.isConnected&&ticket===this.#version?createViewer(stage,{onResize}):null);
     if(!viewer)return;
     if(!this.isConnected||ticket!==this.#version){viewer.dispose();return}
     this.#viewer=viewer;await this.#refresh();
    }catch(e){
     if(ticket===this.#version&&this.isConnected){stage.hidden=true;status.textContent="3D preview unavailable. Install the character art pack or use a WebGL2 browser."}
    }finally{if(ticket===this.#version)this.#loading=null}
   })();
  }
  async #refresh(){
   const next=this.getAttribute("data-visual")||"{}";
   if(next===this.#last)return;this.#last=next;
   const status=this.#status,stage=this.#stage;
   status.textContent="Updating character…";
   try{
    const result=await this.#viewer.update(normalizeVisual(JSON.parse(next)));
    if(!this.isConnected||next!==this.#last||!result)return;
    stage.hidden=false;this.#paintImpact();
    status.textContent=(result.unavailable.length?"Art not fitted: "+result.unavailable.map(x=>x.replaceAll("_"," ")).join(", "):"");
   }catch(e){
    if(this.isConnected&&next===this.#last){stage.hidden=true;status.textContent="Character preview could not load."}
   }
  }
 }
 customElements.define("oathmere-character",CharacterElement);
}
// Retain every matching viewer, including both combatants. A changed target
// receives a fresh viewer; unchanged models and hit animations stay mounted.
export function restoreCharacterElement(root, previous) {
 const viewers=Array.isArray(previous)?previous:previous?[previous]:[];
 const prior=new Map(viewers.map(v=>[v.dataset.characterKey,v]));
 for(const next of root.querySelectorAll("oathmere-character")){
  const old=prior.get(next.dataset.characterKey);
  if(!old||old.dataset.view!==next.dataset.view)continue;
  for(const attribute of ["data-visual","data-impact"]){
   const value=next.getAttribute(attribute);
   if(value===null)old.removeAttribute(attribute);
   else if(old.getAttribute(attribute)!==value)old.setAttribute(attribute,value);
  }
  next.replaceWith(old);
 }
}
export function replaceCharacterMarkup(root, markup) {
 const prior=[...root.querySelectorAll("oathmere-character")];
 const fragment=document.createElement("template");
 fragment.innerHTML=markup;
 restoreCharacterElement(fragment.content,prior);
 root.replaceChildren(fragment.content);
}

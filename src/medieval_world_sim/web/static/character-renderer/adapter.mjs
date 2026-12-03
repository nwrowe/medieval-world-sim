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
export function characterMarkup(visual,key,esc,fallback="") {
 const data=normalizeVisual(visual);
 return '<oathmere-character data-character-key="'+esc(key)+'" data-visual="'+esc(JSON.stringify(data))+'">'+
 '<div class="character-art-fallback">'+(fallback||'<p class="small">Character preview is unavailable.</p>')+'</div></oathmere-character>';
}
export function appearanceForm(visual,esc) {
 const {appearance}=normalizeVisual(visual);
 const labels={hair:"Hair style",hairColor:"Hair color",eyeColor:"Eye color",skinTone:"Skin tone"};
 return '<form id="characterAppearanceForm" class="character-appearance-form" data-saved="'+esc(JSON.stringify(appearance))+'">'+Object.keys(APPEARANCE).map(k=>
  '<label>'+labels[k]+'<select name="'+k+'">'+Object.entries(APPEARANCE[k]).map(([v,label])=>
   '<option value="'+esc(v)+'"'+(v===appearance[k]?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>').join('')+
  '<button class="button secondary" type="submit">Save appearance</button></form>';
}
// Custom element remains mounted across shell re-renders. Generation guards
// prevent older async equipment loads from replacing newer player state.
export function registerCharacterElement() {
 if(typeof customElements==="undefined"||customElements.get("oathmere-character"))return;
 class CharacterElement extends HTMLElement {
  static observedAttributes=["data-visual"];
  #viewer=null;#loading=null;#timer=null;#version=0;#last="";#status=null;#stage=null;
  connectedCallback(){
   clearTimeout(this.#timer);if(!this.#loading&&!this.#viewer)this.#start();
   else if(this.#viewer)this.#refresh();
  }
  disconnectedCallback(){
   this.#timer=setTimeout(()=>{
    this.#version++;this.#viewer?.dispose();this.#viewer=null;this.#last="";this.#loading=null;
    this.#stage?.remove();this.#status?.remove();this.#stage=null;this.#status=null;
   },50);
  }
  attributeChangedCallback(){if(this.isConnected&&this.#viewer)this.#refresh()}
  async #start(){
   const ticket=++this.#version;
   this.#stage?.remove();this.#status?.remove();
   const stage=document.createElement("div");stage.className="character-art-stage";stage.tabIndex=0;stage.setAttribute("aria-label","3D character view. Drag horizontally or use left and right arrows to turn.");
   const status=document.createElement("p");status.className="character-art-status";status.setAttribute("aria-live","polite");status.textContent="Loading character…";
   this.#stage=stage;this.#status=status;this.append(stage,status);stage.hidden=true;
   this.#loading=(async()=>{
    try{
     const {createViewer}=await import("./viewer.mjs");
     if(!this.isConnected||ticket!==this.#version)return;
     const viewer=await createViewer(stage);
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
    stage.hidden=false;this.querySelector(".character-art-fallback").hidden=true;
    status.textContent=(result.unavailable.length?"Art not fitted: "+result.unavailable.map(x=>x.replaceAll("_"," ")).join(", "):"");
   }catch(e){
    if(this.isConnected&&next===this.#last){stage.hidden=true;this.querySelector(".character-art-fallback").hidden=false;status.textContent="Character preview could not load."}
   }
  }
 }
 customElements.define("oathmere-character",CharacterElement);
}
// Keep a matching element instance, even when app.js replaces the full shell.
export function restoreCharacterElement(root, previous) {
 if(!previous)return;
 const next=root.querySelector("oathmere-character");
 if(next&&next.dataset.characterKey===previous.dataset.characterKey){
  const fallback=previous.querySelector(".character-art-fallback");
  const freshFallback=next.querySelector(".character-art-fallback");
  if(fallback&&freshFallback) fallback.replaceChildren(...freshFallback.childNodes);
  previous.setAttribute("data-visual",next.getAttribute("data-visual"));
  next.replaceWith(previous);
 }
}

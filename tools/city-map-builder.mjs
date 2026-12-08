import {CROWNREACH,CITY_LAYOUTS,MAP_SERVICE_NAMES} from "../src/medieval_world_sim/web/static/city-layouts.mjs";
import {renderCitySvg,projection,elevationAt,generateDistricts} from "../src/medieval_world_sim/web/static/city-renderer.mjs";
import {History,parseLayout,clone,ARRAY_LAYERS,WALL_MATERIALS,ROOF_MATERIALS} from "./city-builder-model.mjs";
const el=id=>document.getElementById(id);
const ns="http://www.w3.org/2000/svg";
const STORAGE="oathmere.city-builder.v1";
let initial=CROWNREACH;
try{const draft=localStorage.getItem(STORAGE);if(draft)initial=parseLayout(draft)}catch{}
const history=new History(parseLayout(JSON.stringify(initial)));
let layout=history.value,layer="landmarks",index=0,vertex=0,place=false,drag=null;
const isArray=()=>ARRAY_LAYERS.includes(layer);
const feature=()=>isArray()?layout[layer][index]:layout[layer];
const outlineKey=()=>layer==="roads"||layer==="rivers"||layer==="walls"?"points":layer==="districts"||layer==="scenery"?"polygon":null;
const vertices=()=>layer==="land"?layout.land:feature()?.[outlineKey()];
const selectedProps=()=>feature()&&typeof feature()==="object"&&!Array.isArray(feature())?feature():{};
function status(message,error=false){el("status").textContent=message;el("status").classList.toggle("error",error);}
function attempt(work){try{work();}catch(e){status(e.message,true);}}
function commit(next,msg="Updated layout"){layout=history.replace(next);sync();render();status(msg);}
function setFeature(next,value){if(isArray())next[layer][index]=value;else next[layer]=value;}
function writeCamera(){
  el("city-id").value=layout.id;el("city-name").value=layout.name;el("subtitle").value=layout.subtitle;
  for(const k of ["angle","elevation","scale"])el(k).value=layout.camera[k];
  el("seed").value=layout.seed;el("origin-x").value=layout.camera.origin[0];el("origin-y").value=layout.camera.origin[1];
}
function sync(){
  el("layer").value=layer;
  el("feature-control").hidden=!isArray();
  const features=isArray()?layout[layer]:[];
  index=Math.max(0,Math.min(index,features.length-1));
  el("feature").replaceChildren(...features.map((f,i)=>new Option(f.name||f.id,String(i))));
  el("feature").value=String(index);el("remove").disabled=!features.length;
  el("feature-json").value=JSON.stringify(feature()??null,null,2);
  const nums=el("numbers");nums.replaceChildren();
  for(const [k,v] of Object.entries(selectedProps())){
    if(typeof v!=="number"&&!(typeof v==="string"&&/^#[\da-f]{6}$/i.test(v)))continue;
    const label=document.createElement("label"),input=document.createElement("input");
    label.textContent=k;input.type=typeof v==="number"?"number":"color";input.step="any";input.value=v;
    input.addEventListener("change",()=>attempt(()=>{const next=clone(layout),f=clone(feature());f[k]=input.type==="number"?Number(input.value):input.value;setFeature(next,f);commit(next);}));
    label.append(input);nums.append(label);
  }
  // Material choices are optional overrides; older layouts retain the
  // architectural defaults. Export includes only explicitly selected values.
  if(["landmarks","extras"].includes(layer)&&feature()){
    for(const [key,title,choices] of [["material","Wall material",WALL_MATERIALS],["roofMaterial","Roof material",ROOF_MATERIALS]]){
      const label=document.createElement("label"),select=document.createElement("select");
      label.textContent=title;
      select.add(new Option("Automatic",""));for(const v of choices)select.add(new Option(v[0].toUpperCase()+v.slice(1),v));
      select.value=feature()[key]||"";
      select.addEventListener("change",()=>attempt(()=>{const next=clone(layout),f=next[layer][index];if(select.value)f[key]=select.value;else delete f[key];commit(next);}));
      label.append(select);nums.append(label);
    }
  }
  if(layer==="extras"&&feature()?.kind==="ship"){
    const label=document.createElement("label"),select=document.createElement("select");
    label.textContent="Sail rig";
    select.add(new Option("Square","square"));select.add(new Option("Lateen","lateen"));
    select.value=feature().rig||"square";
    select.addEventListener("change",()=>attempt(()=>{const next=clone(layout);next.extras[index].rig=select.value;commit(next);}));
    label.append(select);nums.append(label);
  }
  if(layer==="scenery"&&feature()){
    const label=document.createElement("label"),select=document.createElement("select");
    label.textContent="Scenery type";
    for(const [value,title] of [["forest","Forest"],["garden","Urban garden"],["fields","Fields"]])select.add(new Option(title,value));
    select.value=feature().kind;
    select.addEventListener("change",()=>attempt(()=>{const next=clone(layout);next.scenery[index].kind=select.value;commit(next);}));
    label.append(select);nums.append(label);
  }
  // A service selector makes the important routing assignment discoverable.
  if(layer==="landmarks"&&feature()){
    const label=document.createElement("label"),select=document.createElement("select");
    label.textContent="Service";for(const [k,v] of Object.entries(MAP_SERVICE_NAMES))select.add(new Option(v,k));
    select.value=feature().service;select.addEventListener("change",()=>attempt(()=>{const next=clone(layout);next.landmarks[index].service=select.value;commit(next);}));
    label.append(select);nums.append(label);
  }
  const verts=vertices();el("points-control").hidden=!verts;
  if(verts){vertex=Math.min(vertex,verts.length-1);el("vertex").replaceChildren(...verts.map((v,i)=>new Option((i+1)+": "+v.join(", "),String(i))));el("vertex").value=String(vertex);}
  el("place").disabled=!(verts||Number.isFinite(feature()?.x));
  el("place").classList.toggle("active",place);
  el("place").textContent=place?"Click the map to place":"Place selected here";
  el("undo").disabled=!history.past.length;el("redo").disabled=!history.future.length;
  writeCamera();
}
const svgEl=(tag,attrs)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);return n;};
function screenPoint([x,y],ground=true){
  return projection(layout.camera).project([x,y,ground?elevationAt(layout,x,y):0]);
}
function drawOverlay(){
  const svg=el("preview").querySelector("svg");
  if(!svg)return;
  svg.querySelector("#editor-overlay")?.remove();
  if(!el("handles").checked)return;
  const overlay=svgEl("g",{id:"editor-overlay"});
  const verts=vertices(),f=feature();
  function handle(p,i,number){
    const c=svgEl("circle",{cx:p[0],cy:p[1],r:7.5,fill:i===vertex?"#f4d189":"#d9ead5",stroke:"#274a3d","stroke-width":2,"data-handle":i});
    overlay.append(c);
    if(number){const t=svgEl("text",{x:p[0],y:p[1]+3,"font-size":8,"font-family":"system-ui","text-anchor":"middle",fill:"#22392e","pointer-events":"none"});t.textContent=i+1;overlay.append(t);}
  }
  if(verts){
    const path=verts.map(v=>screenPoint(v,layer!=="land"));
    overlay.append(svgEl(["land","districts","scenery"].includes(layer)?"polygon":"polyline",{points:path.map(x=>x.join(",")).join(" "),fill:"none",stroke:"#f3dd82","stroke-width":2.6,"stroke-dasharray":"5 4"}));
    path.forEach((p,i)=>handle(p,i,true));
  }else if(Number.isFinite(f?.x)){
    const [x,y]=screenPoint([f.x,f.y]);
    overlay.append(svgEl("circle",{cx:x,cy:y,r:13,fill:"none",stroke:"#f6d48a","stroke-width":3}));
    handle([x,y],0,false);
  }
  svg.append(overlay);
}
function render(){
  el("preview").innerHTML=renderCitySvg(layout,{markers:el("pins").checked,editor:true});
  el("summary").textContent=layout.name+" · "+generateDistricts(layout).length+" generated houses · "+layout.landmarks.length+" service landmarks";
  drawOverlay();
}
function worldAt(event,z=0){
  const svg=el("preview").querySelector("svg"),p=svg.createSVGPoint();p.x=event.clientX;p.y=event.clientY;
  const q=p.matrixTransform(svg.getScreenCTM().inverse()),projector=projection(layout.camera);
  let xy=projector.unproject([q.x,q.y],z);
  if(layer!=="land")for(let i=0;i<4;i++)xy=projector.unproject([q.x,q.y],elevationAt(layout,...xy));
  return xy.map(n=>Math.round(n*10)/10);
}
function moveTo(event){
  const xy=worldAt(event),next=clone(layout);
  if(vertices()){
    if(layer==="land")next.land[vertex]=xy;
    else next[layer][index][outlineKey()][vertex]=xy;
  }else if(Number.isFinite(feature()?.x)){
    next[layer][index].x=xy[0];next[layer][index].y=xy[1];
  }else return;
  place=false;commit(next,"Position updated");
}
el("layer").addEventListener("change",()=>{layer=el("layer").value;index=0;vertex=0;place=false;sync();drawOverlay();});
el("feature").addEventListener("change",()=>{index=Number(el("feature").value);vertex=0;sync();drawOverlay();});
el("vertex").addEventListener("change",()=>{vertex=Number(el("vertex").value);drawOverlay();});
el("apply").addEventListener("click",()=>attempt(()=>{const next=clone(layout);setFeature(next,JSON.parse(el("feature-json").value));commit(next);}));
el("apply-camera").addEventListener("click",()=>attempt(()=>{
  const next=clone(layout);next.id=el("city-id").value;next.name=el("city-name").value;next.subtitle=el("subtitle").value;
  for(const k of ["angle","elevation","scale"])next.camera[k]=Number(el(k).value);
  next.seed=Number(el("seed").value);next.camera.origin=[Number(el("origin-x").value),Number(el("origin-y").value)];commit(next);
}));
el("place").addEventListener("click",()=>{place=!place;sync();status(place?"Select a position on the map.":"Placement cancelled.");});
el("preview").addEventListener("pointerdown",event=>{
  const handle=event.target.closest("[data-handle]");
  if(handle){vertex=Number(handle.dataset.handle);drag={id:event.pointerId};el("preview").setPointerCapture(event.pointerId);event.preventDefault();return;}
  if(place){attempt(()=>moveTo(event));return;}
  const object=event.target.closest("[data-city-object]")?.dataset.cityObject;
  if(object){
    const exact=ARRAY_LAYERS.flatMap(l=>layout[l].map((v,i)=>({l,i,id:v.id}))).find(v=>v.id===object);
    const match=exact||ARRAY_LAYERS.flatMap(l=>layout[l].map((v,i)=>({l,i,id:v.id})))
      .filter(v=>object.startsWith(v.id+"-")).sort((a,b)=>b.id.length-a.id.length)[0];
    if(match){layer=match.l;index=match.i;vertex=0;sync();drawOverlay();}
  }
});
el("preview").addEventListener("pointermove",event=>{
  if(!drag||drag.id!==event.pointerId)return;
  const c=el("preview").querySelector('[data-handle="'+vertex+'"]');
  if(c){const p=screenPoint(worldAt(event),layer!=="land");c.setAttribute("cx",p[0]);c.setAttribute("cy",p[1]);}
});
el("preview").addEventListener("pointerup",event=>{
  if(drag&&drag.id===event.pointerId){drag=null;attempt(()=>moveTo(event));}
});
el("preview").addEventListener("pointercancel",()=>{drag=null;drawOverlay();});
el("point-add").addEventListener("click",()=>attempt(()=>{
  const next=clone(layout),v=layer==="land"?next.land:next[layer][index][outlineKey()];
  const a=v[vertex],b=v[vertex+1]||v[0];v.splice(vertex+1,0,a.map((n,i)=>Math.round((n+b[i])/2)));
  vertex++;commit(next);
}));
el("point-remove").addEventListener("click",()=>attempt(()=>{
  const next=clone(layout),v=layer==="land"?next.land:next[layer][index][outlineKey()];v.splice(vertex,1);commit(next);
}));
const nextId=layer=>{let i=1;while(layout[layer].some(f=>f.id==="new-"+layer+"-"+i))i++;return "new-"+layer+"-"+i;};
el("add").addEventListener("click",()=>attempt(()=>{
  const next=clone(layout),id=nextId(layer),center={id,x:600,y:600};
  const newFeature={
    hills:{...center,r:120,height:20},roads:{id,width:12,points:[[600,600],[660,650]]},rivers:{id,width:45,points:[[400,600],[800,650]]},
    walls:{id,height:24,width:13,points:[[600,600],[660,650]]},gates:{...center,angle:0,name:"New Gate"},
    landmarks:{...center,kind:"house",service:Object.keys(MAP_SERVICE_NAMES).find(k=>!layout.landmarks.some(b=>b.service===k)),w:34,d:23,h:22,angle:0,roof:"#9a6d51",name:"New Landmark"},
    districts:{id,polygon:[[550,550],[650,550],[650,650],[550,650]],count:20,min:10,max:20},
    scenery:{id,kind:"forest",polygon:[[550,550],[650,550],[650,650],[550,650]],count:20},
    extras:{...center,kind:"house",w:24,d:18,h:20,angle:0,roof:"#9a6d51"},
    labels:{...center,kind:"district",text:"NEW DISTRICT"}
  }[layer];
  if(!newFeature||layer==="landmarks"&&!newFeature.service)throw new Error("All city service types are already assigned. Add decorative buildings under Extras.");
  next[layer].push(newFeature);index=next[layer].length-1;commit(next);
}));
el("remove").addEventListener("click",()=>attempt(()=>{const next=clone(layout);next[layer].splice(index,1);index=Math.max(0,index-1);commit(next);}));
for(const [id,method] of [["undo","undo"],["redo","redo"]])el(id).addEventListener("click",()=>{layout=history[method]();sync();render();status(id==="undo"?"Undone":"Redone");});
el("save").addEventListener("click",()=>attempt(()=>{localStorage.setItem(STORAGE,JSON.stringify(layout));status("Draft saved in this browser.");}));
function download(name,content,type){const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
el("download").addEventListener("click",()=>download(layout.id+".json",JSON.stringify(layout,null,2),"application/json"));
el("svg").addEventListener("click",()=>download(layout.id+".svg",renderCitySvg(layout,{markers:el("pins").checked,editor:true}),"image/svg+xml"));
el("import").addEventListener("click",()=>el("layout-file").click());
el("layout-file").addEventListener("change",async()=>{try{const file=el("layout-file").files[0];if(file){if(file.size>1e6)throw new Error("Layout JSON exceeds 1 MB.");commit(parseLayout(await file.text()),"Layout imported.");}}catch(e){status(e.message,true);}finally{el("layout-file").value="";}});
el("settlement").replaceChildren(...Object.values(CITY_LAYOUTS).map(d=>new Option(d.name,d.id)));
el("settlement").value=layout.id;
el("reset").addEventListener("click",()=>{const original=CITY_LAYOUTS[el("settlement").value];if(original&&confirm("Load the original "+original.name+" layout? You can undo this."))commit(parseLayout(JSON.stringify(original)),"Original restored.");});
el("pins").addEventListener("change",render);el("handles").addEventListener("change",drawOverlay);
el("zoom").addEventListener("input",()=>{el("preview").style.width=el("zoom").value+"%";});
sync();render();status("Ready · select a layer or click a building.");

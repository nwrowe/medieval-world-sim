/* Local-editor validation. Inputs are data, never executable JavaScript. */
import {MAP_SERVICE_NAMES} from "../src/medieval_world_sim/web/static/city-layouts.mjs";
const num=(v,min=-2000,max=3000)=>Number.isFinite(v)&&v>=min&&v<=max;
const str=(v,max=80)=>typeof v==="string"&&v.length<=max;
const color=v=>typeof v==="string"&&/^#[\da-f]{6}$/i.test(v);
const xy=v=>Array.isArray(v)&&v.length===2&&v.every(n=>num(n));
const points=(v,min)=>Array.isArray(v)&&v.length>=min&&v.length<=100&&v.every(xy);
export const WALL_MATERIALS=["plaster","timber","stone"];
export const ROOF_MATERIALS=["thatch","clay","slate"];
const kinds=new Set(["house","castle","cathedral","academy","market","board","yard","track","amphitheater","harbor",
  "barracks","stable","forge","workshop","tavern","hall","pier","ship","tower","bridge","mountain","herb-garden"]);
export const ARRAY_LAYERS=["hills","roads","rivers","walls","gates","landmarks","districts","scenery","extras","labels"];
export function validateLayout(d){
  const fail=(msg)=>{throw new Error(msg);};
  if(!d||!str(d.id,60)||!d.id.match(/^[a-z0-9-]+$/)||!str(d.name,60)||!d.name.trim()||!str(d.subtitle,100)||!Number.isInteger(d.seed)||!num(d.seed,0,4294967295))fail("Invalid city ID, name, subtitle or seed.");
  const c=d.camera;
  if(!c||!num(c.angle,-180,180)||!num(c.elevation,15,85)||!num(c.scale,.3,3)||!xy(c.origin)||
     !Array.isArray(c.view)||c.view.length!==4||!num(c.view[0])||!num(c.view[1])||!num(c.view[2],300,3000)||!num(c.view[3],200,3000))fail("Invalid camera.");
  if(!points(d.land,3))fail("The coastline needs 3–100 valid vertices.");
  const p=d.palette;
  if(!p||!["sea","shallow","land","grass","road","stone","ink"].every(k=>color(p[k]))||
     !Array.isArray(p.roof)||!p.roof.length||p.roof.length>16||!p.roof.every(color)||ROOF_MATERIALS.some(k=>p[k]!=null&&(!Array.isArray(p[k])||!p[k].length||p[k].length>16||!p[k].every(color))))fail("Use six-digit hex colors in the material palette.");
  if(d.rivers==null)d.rivers=[]; // normalize legacy exports
  if(d.urban!=null&&(!Array.isArray(d.urban)||d.urban.length>20||!d.urban.every(p=>points(p,3))))fail("Invalid paved urban areas.");
  const seen=new Set(), services=new Set();
  for(const layer of ARRAY_LAYERS){
    if(!Array.isArray(d[layer])||d[layer].length>100)fail("Invalid or oversized "+layer+" layer.");
    for(const f of d[layer]){
      if(!f||!str(f.id,70)||!f.id.match(/^[\w-]+$/)||seen.has(layer+":"+f.id))fail("Each feature in "+layer+" needs a unique ID.");
      seen.add(layer+":"+f.id);
      if(["hills","gates","landmarks","extras","labels"].includes(layer)&&!xy([f.x,f.y]))fail("Invalid position: "+f.id);
      if(layer==="hills"&&(!num(f.r,5,1000)||!num(f.height,0,250)))fail("Invalid hill.");
      if(["roads","rivers"].includes(layer)&&(!points(f.points,2)||!num(f.width,1,100)))fail("Invalid road.");
      if(layer==="walls"&&(!points(f.points,2)||!num(f.height,1,100)||(f.width!=null&&!num(f.width,8,18))))fail("Invalid wall.");
      if(layer==="gates"&&(!num(f.angle,-360,360)||!str(f.name)))fail("Invalid gate.");
      if(["landmarks","extras"].includes(layer)){
        if(!kinds.has(f.kind)||!num(f.w,3,400)||!num(f.d,3,400)||!num(f.h,1,200)||!num(f.angle,-360,360)||
          (f.roof!=null&&!color(f.roof))||(f.wall!=null&&!color(f.wall))||(f.pin!=null&&!xy(f.pin))||
          (f.material!=null&&!WALL_MATERIALS.includes(f.material))||(f.roofMaterial!=null&&!ROOF_MATERIALS.includes(f.roofMaterial))||(f.rig!=null&&!["square","lateen"].includes(f.rig)))fail("Invalid building: "+f.id);
        if(layer==="landmarks"){
          if(!Object.hasOwn(MAP_SERVICE_NAMES,f.service)||services.has(f.service))fail("Each landmark must have a distinct service ID.");
          services.add(f.service);
        }
      }
      if(["districts","scenery"].includes(layer)&&(!points(f.polygon,3)||!Number.isInteger(f.count)||!num(f.count,0,200)))fail("Invalid district or scenery area.");
      if(layer==="districts"&&(!num(f.min,5,80)||!num(f.max,f.min,100)))fail("Invalid house sizes.");
      if(layer==="scenery"&&!["forest","fields","garden"].includes(f.kind))fail("Scenery must be forest, garden or fields.");
      if(layer==="labels"&&(!str(f.text,90)||!["water","district"].includes(f.kind)))fail("Invalid label.");
    }
  }
  if(d.districts.reduce((a,b)=>a+b.count,0)>1400||d.scenery.reduce((a,b)=>a+b.count,0)>1000)fail("Too many generated objects.");
  return d;
}
export const clone = d=>JSON.parse(JSON.stringify(d));
export function parseLayout(raw) {return validateLayout(JSON.parse(raw));}
export class History {
  constructor(initial){this.value=clone(initial);this.past=[];this.future=[];}
  replace(next){validateLayout(next);this.past.push(clone(this.value));if(this.past.length>50)this.past.shift();this.value=clone(next);this.future=[];return this.value;}
  undo(){if(this.past.length){this.future.push(this.value);this.value=this.past.pop();}return this.value;}
  redo(){if(this.future.length){this.past.push(this.value);this.value=this.future.pop();}return this.value;}
}

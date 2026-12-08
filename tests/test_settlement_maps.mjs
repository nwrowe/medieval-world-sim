import assert from "node:assert/strict";
import {CITY_LAYOUTS,CITY_SERVICE_NAMES,VILLAGE_SERVICE_NAMES} from "../src/medieval_world_sim/web/static/city-layouts.mjs";
import {renderCitySvg,generateDistricts,riverClearance,inPolygon,projection} from "../src/medieval_world_sim/web/static/city-renderer.mjs";
import {validateLayout,clone} from "../tools/city-builder-model.mjs";
const layouts=Object.values(CITY_LAYOUTS);
assert.equal(layouts.length,13,"all world cities and the starter village");
const services=Object.keys(CITY_SERVICE_NAMES).filter(s=>!["companies","armory","harbor"].includes(s));
for(const l of layouts){
  assert.equal(validateLayout(clone(l)).id,l.id);
  if(l.id==="crownreach")continue; // extensively checked in test_city_renderer
  const expected=l.kind==="village"?["training-yard","gathering"]:services;
  assert.deepEqual(new Set(l.landmarks.map(b=>b.service)),new Set(expected),l.name);
  const houses=generateDistricts(l);
  assert.ok(houses.length>(l.kind==="village"?18:55),l.name+" has a populated settlement");
  for(const b of houses){
    assert.ok(inPolygon([b.x,b.y],l.land));
    assert.ok(riverClearance(l,[b.x,b.y])>=Math.hypot(b.w,b.d)/2+3.9);
  }
  const svg=renderCitySvg(l);
  assert.doesNotMatch(svg,/NaN|Infinity/);
  assert.equal((svg.match(/data-city-service=/g)||[]).length,expected.length);
  for(const id of expected)assert.match(svg,new RegExp('data-city-service="'+id+'"'));
  const proj=projection(l.camera),[vx,vy,vw,vh]=l.camera.view;
  for(const b of l.landmarks){
    const [x,y]=proj.project([b.x,b.y,0]);
    assert.ok(x>vx&&x<vx+vw&&y>vy&&y<vy+vh,l.name+" landmark "+b.id+" is in camera frame");
  }
  if(l.rivers?.length)assert.match(svg,/data-layer="waterways"/);
  if(l.geography.mountains?.length)assert.match(svg,/data-landscape="mountain"/);
  if(l.geography.biome==="desert")assert.ok(houses.some(h=>h.flat));
  if(l.kind==="village")assert.equal(l.walls.length,0);
}
const mist=CITY_LAYOUTS["settlement-01"];
assert.equal(mist.extras.filter(b=>b.kind==="bridge").length,3);
assert.equal(mist.rivers.length,1);
assert.ok(mist.landmarks.some(b=>b.y<400)&&mist.landmarks.some(b=>b.y>520));
assert.equal((renderCitySvg(mist).match(/data-landmark-detail="stone-bridge"/g)||[]).length,3);
console.log("Regional atlas layouts, village services, waterways, terrain and bridge rendering passed.");

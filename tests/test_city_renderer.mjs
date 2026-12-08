import assert from "node:assert/strict";
import {CITY_LAYOUTS,CROWNREACH,CITY_SERVICE_NAMES} from "../src/medieval_world_sim/web/static/city-layouts.mjs";
import {projection,generateDistricts,renderCitySvg,inPolygon,nearestRoad,elevationAt} from "../src/medieval_world_sim/web/static/city-renderer.mjs";
import {History,clone,parseLayout,validateLayout} from "../tools/city-builder-model.mjs";
assert.equal(CITY_LAYOUTS.crownreach,CROWNREACH);
assert.equal(CROWNREACH.camera.elevation,45);
assert.deepEqual(CROWNREACH.geography.hex,[15,27]);
assert.deepEqual(CROWNREACH.geography.ocean,["west","northwest"]);
assert.equal(CROWNREACH.landmarks.length,Object.keys(CITY_SERVICE_NAMES).length);
assert.deepEqual(new Set(CROWNREACH.landmarks.map(l=>l.service)),new Set(Object.keys(CITY_SERVICE_NAMES)));
assert.equal(validateLayout(CROWNREACH),CROWNREACH);
const p=projection(CROWNREACH.camera);
const pos=[450,555,20],projected=p.project(pos);
assert.ok(p.project([450,555,0])[1]>projected[1]);
const inverse=p.unproject(projected,pos[2]);
assert.ok(Math.hypot(inverse[0]-pos[0],inverse[1]-pos[1])<.1);
assert.ok(elevationAt(CROWNREACH,639,329)>=45);
assert.equal(elevationAt(CROWNREACH,100,900),0);
const houses=generateDistricts(CROWNREACH);
assert.ok(houses.length>=180);
assert.deepEqual(new Set(houses.map(h=>h.roofMaterial)),new Set(["thatch","clay","slate"]));
assert.deepEqual(new Set(houses.map(h=>h.material)),new Set(["plaster","timber","stone"]));
assert.ok(houses.filter(h=>h.roofMaterial==="thatch").length>houses.length/2,"thatch dominates residential roofs");
assert.deepEqual(houses,generateDistricts(CROWNREACH),"same seed and layout produce identical houses");
for(const h of houses){
  const p=[h.x,h.y],road=nearestRoad(CROWNREACH,p);
  assert.ok(inPolygon(p,CROWNREACH.land));
  assert.ok(road.distance>=road.width/2+Math.hypot(h.w,h.d)/2+1.9);
}
for(let i=0;i<houses.length;i++)for(let j=i+1;j<houses.length;j++){
  const a=houses[i],b=houses[j];
  assert.ok(Math.hypot(a.x-b.x,a.y-b.y)>=Math.hypot(a.w,a.d)/2+Math.hypot(b.w,b.d)/2+1.2);
}
const svg=renderCitySvg(CROWNREACH);
assert.ok(svg.startsWith("<svg "));
assert.ok(svg.includes('data-layer="terrain"')&&svg.includes('data-layer="roads"')&&svg.includes('data-layer="structures"'));
assert.ok(svg.includes('data-city-object="ship-one"')&&svg.includes('data-city-object="royal-citadel"'));
assert.equal((svg.match(/data-city-service=/g)||[]).length,14);
assert.doesNotMatch(svg,/NaN|Infinity/);
for(const roof of ["thatch","clay","slate"])assert.ok(svg.includes('data-roof-material="'+roof+'"'));
for(const wall of ["plaster","timber","stone"])assert.ok(svg.includes('data-wall-material="'+wall+'"'));
assert.ok((svg.match(/data-fortification="walkway"/g)||[]).length>25);
for(const gate of CROWNREACH.gates)for(const i of [0,1])assert.ok(svg.includes('data-city-object="'+gate.id+'-tower-'+i+'"'));
assert.ok(!svg.includes('data-city-object="north-curtain-tower-7"'),"gate tower replaces adjacent curtain endpoint");
assert.ok(!svg.includes('data-city-object="east-curtain-tower-0"'),"no duplicate gate towers");
// Road joins use a single outline and surface per material, not one per lane.
for(const surface of ["border","earth","cobble"])assert.equal((svg.match(new RegExp('data-road-surface="'+surface+'"','g'))||[]).length,1);
assert.equal((svg.match(/data-fortification="gate-flag"/g)||[]).length,CROWNREACH.gates.length*2);
assert.ok(svg.includes('data-terrain-relief="shaded-heightfield"'));
for(const detail of ["church-nave-and-steeple","university-quadrangle","market-stalls"])assert.ok(svg.includes('data-landmark-detail="'+detail+'"'));
assert.ok(!svg.includes('data-city-object="harbor-warehouse"'));
assert.ok((svg.match(/data-city-object="(?:cathedral-close|hill-grove|market-green|west-green)-\d+"/g)||[]).length>=8);
assert.ok(svg.includes('data-landmark-detail="stone-amphitheater"'));
assert.ok(svg.includes('data-city-service="track"'),"arena preserves existing Track service");
for(let tier=1;tier<=5;tier++)assert.equal((svg.match(new RegExp('data-arena-tier="'+tier+'"','g'))||[]).length,44,"two curved seating banks");
assert.equal((svg.match(/data-harbor-detail="planked-pier"/g)||[]).length,3);
assert.equal((svg.match(/data-harbor-detail="sailing-ship"/g)||[]).length,4);
assert.equal((svg.match(/data-ship-rig="square"/g)||[]).length,3);
assert.equal((svg.match(/data-ship-rig="lateen"/g)||[]).length,1);
assert.doesNotMatch(svg,/>MERCHANT QUARTER<|>The Crown of the Western Sea</);
assert.deepEqual(CROWNREACH.camera.view,[60,97.5,1140,652.5]);
const waterLabel=CROWNREACH.labels.find(l=>l.id==="western-sea"),[labelX,labelY]=p.project([waterLabel.x,waterLabel.y,0]);
const [viewX,viewY,viewW,viewH]=CROWNREACH.camera.view;
assert.ok(labelX-70>viewX&&labelX+70<viewX+viewW&&labelY-19>viewY&&labelY+3<viewY+viewH,"sea label remains within the cropped view");
assert.ok(labelX-70>viewX+320,"sea label clears the title cartouche");
for(const boat of CROWNREACH.extras.filter(e=>e.kind==="ship")){
  const angle=boat.angle*Math.PI/180,boatCorners=[];
  for(const x of [-boat.w*.65,boat.w*.65])for(const y of [-boat.d,boat.d])for(const z of [0,boat.h+4]){
    boatCorners.push(p.project([boat.x+x*Math.cos(angle)-y*Math.sin(angle),boat.y+x*Math.sin(angle)+y*Math.cos(angle),z]));
  }
  const minX=Math.min(...boatCorners.map(v=>v[0])),maxX=Math.max(...boatCorners.map(v=>v[0])),minY=Math.min(...boatCorners.map(v=>v[1])),maxY=Math.max(...boatCorners.map(v=>v[1]));
  assert.ok(labelX+70<minX||labelX-70>maxX||labelY+3<minY||labelY-19>maxY,"sea label stays off the boats");
  assert.ok(maxX<viewX+30||minX>viewX+320||maxY<viewY+24||minY>viewY+78,"title cartouche stays off the boats");
}
const university=CROWNREACH.landmarks.find(l=>l.id==="university");
assert.ok(university.w<=55,"narrow university leaves the gate road clear");
function segmentClearance(p,lines){
  return Math.min(...lines.flatMap(l=>l.points.slice(1).map((q,i)=>{
    const a=l.points[i],dx=q[0]-a[0],dy=q[1]-a[1],t=Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)));
    return Math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)-l.width/2;
  })));
}
for(const building of [university,CROWNREACH.landmarks.find(l=>l.id==="harbor")]){
  const a=building.angle*Math.PI/180;
  for(let u=-1;u<=1;u+=.25)for(let v=-1;v<=1;v+=.25){
    if(Math.abs(u)!==1&&Math.abs(v)!==1)continue;
    const p=[building.x+u*building.w/2*Math.cos(a)-v*building.d/2*Math.sin(a),building.y+u*building.w/2*Math.sin(a)+v*building.d/2*Math.cos(a)];
    assert.ok(segmentClearance(p,CROWNREACH.roads)>1,"landmark clear of road");
    assert.ok(segmentClearance(p,CROWNREACH.walls)>1,"landmark clear of wall");
  }
}
const lowAngle=clone(CROWNREACH);lowAngle.camera.elevation=27;
assert.doesNotMatch(renderCitySvg(lowAngle,{markers:false}),/NaN|Infinity/);
assert.equal(svg,renderCitySvg(CROWNREACH),"render deterministic");
const edited=clone(CROWNREACH);edited.landmarks[1].x+=24;edited.camera.angle=20;
const altered=renderCitySvg(edited,{services:[{id:"church",title:"Church"}]});
assert.notEqual(altered,svg);
assert.equal((altered.match(/data-city-service=/g)||[]).length,1);
assert.doesNotMatch(renderCitySvg(CROWNREACH,{markers:false}),/data-city-service=/);
const history=new History(CROWNREACH);
history.replace(edited);assert.equal(history.value.camera.angle,20);
assert.equal(history.undo().camera.angle,12);assert.equal(history.redo().camera.angle,20);
assert.deepEqual(parseLayout(JSON.stringify(edited)),edited);
const invalid=clone(CROWNREACH);invalid.landmarks[0].roof='" onclick="alert(1)';
assert.throws(()=>validateLayout(invalid),/Invalid building/);
const badMaterial=clone(CROWNREACH);badMaterial.landmarks[0].roofMaterial="asphalt";
assert.throws(()=>validateLayout(badMaterial),/Invalid building/);
const invalidRig=clone(CROWNREACH);invalidRig.extras.find(e=>e.kind==="ship").rig="invalid";
assert.throws(()=>validateLayout(invalidRig),/Invalid building/);
const badPalette=clone(CROWNREACH);badPalette.palette.thatch=[];
assert.throws(()=>validateLayout(badPalette),/material palette/);
const dupe=clone(CROWNREACH);dupe.landmarks[0].service=dupe.landmarks[1].service;
assert.throws(()=>validateLayout(dupe),/distinct service/);
const bad=clone(CROWNREACH);bad.land=[];
assert.throws(()=>validateLayout(bad),/coastline/);
console.log("Oblique projection, geography, district generation, SVG markers and editor validation passed.");

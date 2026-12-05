import assert from "node:assert/strict";
import { terrainPixels, terrainDecoration, roadPaths, riverPaths } from "../src/medieval_world_sim/web/static/map-terrain.mjs";
const map={width:5,height:4,cell_km:3,relief:"11111123401123401111",tiles:[
  {i:0,biome:"forest",elevation_m:120},
  {i:1,biome:"taiga",elevation_m:120},
  {i:2,biome:"wetland",elevation_m:80}
],towns:[],rivers:[]};
const a=terrainPixels(map,8),b=terrainPixels(map,8);
assert.equal(a.rgba.length,a.width*a.height*4);
assert.deepEqual(a,b);
assert.notDeepEqual(a.rgba,terrainPixels({...map,tiles:[]},8).rgba);
assert.ok(a.rgba.every((v,i)=>i%4!==3||v===255));
// At a discovery boundary, the pixel is a genuine blend of known
// pigment and coarse public relief, not a binary nearest-hex switch.
const fogMap={width:7,height:5,cell_km:3,relief:"1".repeat(35),towns:[],rivers:[]};
const allTiles=Array.from({length:35},(_,i)=>({i,biome:"forest",elevation_m:125}));
const fog=terrainPixels({...fogMap,tiles:allTiles.filter(t=>t.i%7<=2)});
const blank=terrainPixels({...fogMap,tiles:[]});
const full=terrainPixels({...fogMap,tiles:allTiles});
const rgb=(image,x,y)=>Array.from(image.rgba.slice((y*image.width+x)*4,(y*image.width+x)*4+3));
assert.deepEqual(rgb(fog,35,56),rgb(full,35,56));
assert.deepEqual(rgb(fog,128,56),rgb(blank,128,56));
const edge=rgb(fog,72,56);
assert.notDeepEqual(edge,rgb(blank,72,56));
assert.notDeepEqual(edge,rgb(full,72,56));
let sparse={...map,tiles:Array.from({length:20},(_,i)=>({i,biome:"taiga"}))};
assert.doesNotMatch(terrainDecoration(sparse,(x,y)=>[x*10,y*10]),/ellipse/);
assert.match(roadPaths([[0,1],[1,2]],i=>[i*10,0]),/Q10.0,0.0/);
assert.match(riverPaths([[0,1,23]],i=>[i*10,0]),/C/);
const large={width:80,height:64,cell_km:3,relief:"12340".repeat(1024),tiles:[],towns:[]};
const start=performance.now();
const render=terrainPixels(large);
console.log("Map terrain tests passed; full-size raster "+render.width+" × "+render.height+" in "+Math.round(performance.now()-start)+" ms");
const {safeRasterReuse}=await import("../src/medieval_world_sim/web/static/map-terrain.mjs");
assert.equal(safeRasterReuse({...map,tiles:[]},map),true);
assert.equal(safeRasterReuse(map,{...map,tiles:[]}),false);
assert.equal(safeRasterReuse(map,{...map,tiles:map.tiles.map(t=>({...t,elevation_m:999}))}),false);
// Verify the browser-side cache/worker protocol with lightweight DOM stubs:
// expansion never performs a synchronous terrain render, and stale worker
// replies cannot replace a smaller or unrelated account's charted terrain.
const {terrainImage}=await import("../src/medieval_world_sim/web/static/map-terrain.mjs");
let canvases=0, worker, lastHref=null, requestedId=null;
globalThis.document={
  createElement(){const id=++canvases;return {getContext:()=>({putImageData(){}}),toDataURL:()=>"raster-"+id};},
  querySelector(selector){return selector.includes('"'+requestedId+'"')?{setAttribute(_,url){lastHref=url;}}:null;}
};
globalThis.ImageData=class {constructor(rgba,width,height) {Object.assign(this,{rgba,width,height});}};
globalThis.Worker=class {constructor(){worker=this;}postMessage(data){this.sent=data;}terminate(){}};
const first=terrainImage({...map,tiles:[]});
assert.equal(canvases,1);
const expanded=terrainImage(map);
requestedId=expanded.id;
assert.equal(expanded.url,first.url);
assert.equal(canvases,1);
assert.equal(worker.sent.id,expanded.id);
worker.onmessage({data:{id:expanded.id,...terrainPixels(map)}});
assert.equal(canvases,2);
assert.equal(lastHref,"raster-2");
const newer={...map,tiles:[...map.tiles,{i:3,biome:"forest",elevation_m:100}]};
const waiting=terrainImage(newer);
const stale=worker.sent;
assert.equal(waiting.url,"raster-2");
worker.onmessage({data:{id:waiting.id,url:"data:image/png;base64,example"}});
assert.equal(canvases,2,"encoded worker output avoids main-thread PNG encoding");
assert.equal(lastHref,"raster-2"); // different generation is not displayed until mounted
const switched=terrainImage({...map,tiles:[]});
requestedId=switched.id;lastHref=null;
assert.equal(canvases,3);
worker.onmessage({data:{id:stale.id,...terrainPixels(newer)}});
assert.equal(canvases,3);
assert.equal(lastHref,null);
delete globalThis.document;delete globalThis.ImageData;delete globalThis.Worker;

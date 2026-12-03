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

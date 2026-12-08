import assert from "node:assert/strict";
import {CITY_BUILDINGS, isAtCity, pendingCityArrival, renderCityOverview} from "../src/medieval_world_sim/web/static/city-map.mjs";

const arrival = {id:8,kind:"hex_arrived",minute:40,arrival_city:"crownreach",arrival_city_name:"Crownreach"};
const state = {started:true, player:{city:"crownreach",destination:null}, wilderness:null, events:[arrival], cities:[{id:"crownreach",name:"Crownreach"}]};
assert.equal(isAtCity(state), true);
assert.deepEqual(pendingCityArrival(state), {key:"8:crownreach:40",city:"crownreach",name:"Crownreach"});
assert.equal(pendingCityArrival(state,"8:crownreach:40"),null);
assert.equal(pendingCityArrival({...state,player:{...state.player,destination:"other"}}),null);
assert.equal(pendingCityArrival({...state,wilderness:{location_name:"Crypt"}}),null);
assert.equal(pendingCityArrival({...state,events:[{...arrival,arrival_city:"other"}]}),null);
assert.equal(pendingCityArrival({...state,events:[]}),null);
assert.equal(pendingCityArrival({...state,events:[{id:9,kind:"hex_arrived"},arrival]}),null);
assert.equal(pendingCityArrival({...state,events:[{...arrival,id:10,kind:"arrived"}]},"8:crownreach:40").key,"10:crownreach:40");
const esc = String;
const services = Object.keys(CITY_BUILDINGS).map(id=>({id,title:id}));
const personal = [{id:"character",title:"Home"},{id:"equipment",title:"Equipment"}];
const render = (cityServices,locked=false)=>renderCityOverview({state,cityServices,personalServices:personal,esc,
  heading:(_,name)=>"<h2>"+name+"</h2>",panel:(name,_,body)=>"<section>"+name+body+"</section>",
  navGlyph:()=>"",locked});
const all = render(services);
assert.match(all,/High Gate/);
assert.match(all,/WESTERN SEA/);
assert.match(all,/city-oblique/);
for(const entry of services) {
  assert.ok(all.includes('data-city-service="'+entry.id+'"'),entry.id+" should have a clickable map building");
  assert.ok(all.includes('class="city-service-link" data-tab="'+entry.id+'"'));
}
assert.match(all,/data-tab="character"/);
const small = render(services.filter(s=>!["harbor","armory","companies"].includes(s.id)));
assert.doesNotMatch(small,/data-tab="(harbor|armory|companies)"/);
assert.match(small,/data-city-service="bounties"/);
assert.doesNotMatch(render(services,true),/data-city-service=/);

const village={started:true,player:{city:"crownreach",destination:null,combat_training_location:"Alderwick"},
  wilderness:{village:{id:"site-035",name:"Alderwick"},location_name:"Alderwick"},events:[]};
const villageOverview=renderCityOverview({state:village,cityServices:[
  {id:"training-yard",title:"Training Yard"},{id:"gathering",title:"Gather resources"}],
  personalServices:personal,esc,heading:(_,name)=>name,panel:(name,_,body)=>name+body,navGlyph:()=>"",locked:false});
assert.equal(isAtCity(village),false);
assert.match(villageOverview,/Alderwick/);
assert.match(villageOverview,/Location Services/);
for(const id of ["training-yard","gathering"])assert.match(villageOverview,new RegExp('data-city-service="'+id+'"'));
assert.doesNotMatch(villageOverview,/data-city-service="(market|harbor|bounties)"/);
assert.equal(pendingCityArrival(village),null);

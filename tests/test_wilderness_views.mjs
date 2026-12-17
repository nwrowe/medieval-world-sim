import assert from "node:assert/strict";
import { createWildernessViews, wildernessLocationName, wildernessServiceLinks, gatherFeedback } from "../src/medieval_world_sim/web/static/wilderness-views.mjs";

const world = {
  started:true,
  player:{destination:null,stamina:17},
  wilderness:{
    x:4,y:5,biome:"forest",geology:"metamorphic",
    elevation_m:410,river:false,stamina:17,
    gather_cost:{"1":5},cargo:10,cargo_limit:12,
    resources:[{item:"timber",potential:90,available:5},
      {item:"herbs",potential:75,available:0}],
    sites:[{id:"site-007",name:"Forgotten Shrine",kind:"forest_shrine",
      danger:3,clue:"old growth trees",investigation_cooldown:0,
      choices:[{id:"survey",label:"Survey from safety",stamina:2,chance:80,available:true},
        {id:"scavenge",label:"Search for supplies",stamina:4,chance:65,available:true},
        {id:"delve",label:"Explore the depths",stamina:7,chance:55,available:true}]}],
  },
};
const fired=[];
let feedback;
let renders=0;
const ctx={
  getState:()=>world,
  action:(name,params,success)=>{fired.push({name,params}); feedback = success;},
  render:()=>{renders++;},
  isBusy:()=>false,
  pretty:x=>String(x).replaceAll("_"," "),
  esc:x=>String(x??"").replaceAll("&","&amp;").replaceAll("<","&lt;")
    .replaceAll('"',"&quot;"),
  disabled:x=>x?" disabled":"",
  button:(title,attrs)=>'<button '+attrs+'>'+title+'</button>',
  panel:(name,desc,content)=>'<section><h2>'+name+'</h2><p>'+desc+
    '</p>'+content+'</section>',
};
const views=createWildernessViews(ctx);
assert.equal(wildernessLocationName(world.wilderness),"Forgotten Shrine");
assert.deepEqual(wildernessServiceLinks(world).map(e=>e.id),["investigation","gathering"]);
assert.match(views.renderGathering(),/forest/i);
assert.match(views.renderGathering(),/Local potential: 90/);
assert.match(views.renderGathering(),/Gather · 5 stamina/);
const naturalTimber = world.wilderness.resources[0];
world.wilderness.resources[0] = {item:"timber",potential:0,available:4,quest_supply:true};
assert.match(views.renderGathering(),/Available: 4 · Quest supply/);
assert.doesNotMatch(views.renderGathering(),/Local potential: 0/);
assert.doesNotMatch(views.renderGathering(),/data-item="timber"[^>]*disabled/);
world.wilderness.resources[0] = naturalTimber;
assert.doesNotMatch(views.renderGathering(),/data-wilderness="investigate"/);
assert.match(views.renderInvestigation(),/Forgotten Shrine/);
assert.doesNotMatch(views.renderInvestigation(),/data-wilderness="gather"|Go around|One investigation per character/);
world.wilderness.cargo = 12;
assert.match(views.renderGathering(),/data-wilderness="gather"[^>]*disabled/);
world.wilderness.cargo = 10;
assert.match(views.renderInvestigation(),/Survey from safety/);
assert.match(views.renderInvestigation(),/data-wilderness="investigate"/);
views.handleWildernessClick({dataset:{wilderness:"gather",item:"timber",quantity:"1"}});
assert.deepEqual(fired.pop(),{name:"wilderness_gather",params:{item:"timber",quantity:1}});
assert.equal(feedback({item:"timber",quantity:1,stamina_spent:5}),"You spent 5 stamina and collected 1 timber.");
assert.equal(gatherFeedback({item:"timber",quantity:3,stamina_spent:15}),"You spent 15 stamina and collected 3 timber.");
assert.equal(gatherFeedback({item:"iron_ore",quantity:2}),"You collected 2 iron ore.");
views.handleWildernessClick({dataset:{wilderness:"investigate",siteId:"site-007",approach:"delve"}});
assert.deepEqual(fired.pop(),{name:"investigate_site",params:{site_id:"site-007",approach:"delve"}});
world.wilderness.sites[0].encounter={enemy:"Sentry",tier:1,available:true};
assert.match(views.renderInvestigation(),/>Fight<\/button>/);
views.handleWildernessClick({dataset:{wilderness:"encounter",siteId:"site-007"}});
assert.deepEqual(fired.pop(),{name:"start_encounter",params:{site_id:"site-007"}});
world.wilderness.investigation_cooldown=30;
assert.match(views.renderInvestigation(),/investigate again in 30 min/);
assert.match(views.renderInvestigation(),/data-wilderness="investigate"[^>]*disabled/);
assert.doesNotMatch(views.renderInvestigation(),/Already investigated/);
views.handleWildernessClick({dataset:{wilderness:"investigate",siteId:"site-007",approach:"delve"}});
assert.equal(fired.length,0);
world.wilderness.sites[0].dungeon = {
  site_id:"site-007",name:"Forgotten Shrine",status:"available",cleared:0,total:3,
  rooms:["Entrance","Burial chamber","Inner sanctum"],next_enemy:"Sentry",can_fight:true,can_claim:false
};
assert.match(views.renderInvestigation(),/Enter dungeon/);
assert.match(views.renderInvestigation(),/0\/3 chambers cleared/);
views.handleWildernessClick({dataset:{wilderness:"dungeon-fight",siteId:"site-007"}});
assert.deepEqual(fired.pop(),{name:"fight_dungeon",params:{site_id:"site-007"}});
Object.assign(world.wilderness.sites[0].dungeon,{status:"active",cleared:1,next_enemy:"Revenant"});
assert.match(views.renderInvestigation(),/Continue dungeon/);
Object.assign(world.wilderness.sites[0].dungeon,{status:"ready",cleared:3,can_fight:false,can_claim:false,cargo_full:true,
  loot:{item:"bronze_ward_ring",name:"Bronze Ward Ring",quantity:1,quality:65}});
assert.match(views.renderInvestigation(),/Bronze Ward Ring/);
assert.match(views.renderInvestigation(),/Make room in your inventory/);
views.handleWildernessClick({dataset:{wilderness:"dungeon-claim",siteId:"site-007"}});
assert.equal(fired.length,0);
world.wilderness.sites[0].dungeon.can_claim=true;
views.handleWildernessClick({dataset:{wilderness:"dungeon-claim",siteId:"site-007"}});
assert.deepEqual(fired.pop(),{name:"claim_dungeon_loot",params:{site_id:"site-007"}});
world.wilderness.sites=[];
assert.deepEqual(wildernessServiceLinks(world).map(e=>e.id),["gathering"]);
assert.equal(wildernessLocationName(world.wilderness),"Wilderness");
world.player.destination="crownreach";
assert.deepEqual(wildernessServiceLinks(world),[]);
assert.equal(views.renderGathering(),"");
assert.equal(views.renderInvestigation(),"");
console.log("Wilderness location services and action routing passed");

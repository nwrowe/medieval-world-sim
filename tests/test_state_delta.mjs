import assert from "node:assert/strict";
import { applyProjectionPatch, mergeActionProjection, ActionBaselines } from "../src/medieval_world_sim/web/static/state-delta.mjs";

const old = {actor_id:"a", projection_base:"base", activity_revision:3,
             player:{mana:10, gold:5}, events:[{id:2,text:"two"},{id:1,text:"one"}]};
const reply = {actor_id:"a", base_revision:"base", projection_base:"next", activity_revision:4,
  next_world_tick_seconds:null, map_clock:null, patch:{fields:{
    player:{fields:{mana:{value:8}},remove:[]},
    events:{key:"id",upsert:[{id:3,text:"three"}],order:[3,2]}},remove:[]}};
const result = mergeActionProjection(old, reply);
assert.equal(result.player.mana, 8);
assert.equal(result.player.gold, 5);
assert.deepEqual(result.events,[{id:3,text:"three"},{id:2,text:"two"}]);
assert.equal(result.projection_base,"next");
assert.deepEqual(applyProjectionPatch(result.events,reply.patch.fields.events),result.events);
assert.deepEqual(mergeActionProjection({...old,events:result.events,activity_revision:4},reply),result);
assert.throws(()=>mergeActionProjection({...old,activity_revision:5},reply));
assert.throws(()=>mergeActionProjection({...old,actor_id:"b"},reply));
assert.equal(old.player.mana,10);
console.log("Revision-bound action projection and idempotent Chronicle patches passed");

// The live view can contain intermediate SSE values that later return to
// their HTTP-base values. Applying the complete comparison to that mutable
// live view would leave the intermediate values stuck.
const baseline = new ActionBaselines(2);
const live = {...old, player:{...old.player}, world_map:{escort:null},
              economy:{job_offers:[]}, training_hall:{active:null}};
baseline.remember(live);
live.player.gold = 12;
live.world_map.escort = {id:"wagon"};
live.economy.job_offers = [{id:"job"}];
live.training_hall.active = {id:"course"};
live.activity_revision = 4;
const caught = baseline.merge(live, reply);
assert.equal(caught.player.gold,5);
assert.equal(caught.world_map.escort,null);
assert.deepEqual(caught.economy.job_offers,[]);
assert.equal(caught.training_hall.active,null);
assert.equal(caught.player.mana,8);
assert.throws(()=>baseline.merge({...live,activity_revision:5}, reply));
baseline.remember({...caught,projection_base:"third"});
assert.equal(baseline.has("base"),false);
baseline.clear();
assert.equal(baseline.has("third"),false);

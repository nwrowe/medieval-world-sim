import assert from "node:assert/strict";
import { applyProjectionPatch, mergeActionProjection } from "../src/medieval_world_sim/web/static/state-delta.mjs";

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

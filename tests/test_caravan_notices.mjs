import assert from "node:assert/strict";
import { caravanNoticeKey, caravanNoticeTitle, caravanChronicleEvents, unreadCaravanNotices }
  from "../src/medieval_world_sim/web/static/caravan-notices.mjs";
const battle = {id: 11, kind: "caravan_raid", actions: [{text: "Round 1 · hit"}]};
const delivery = {id: 13, kind: "caravan_escort_completed", text: "earned 14g"};
const notices = [delivery, battle];
assert.deepEqual(unreadCaravanNotices(notices), [battle, delivery]);
assert.deepEqual(unreadCaravanNotices(notices, 11), [delivery]);
assert.deepEqual(unreadCaravanNotices(notices, 13), []);
assert.equal(caravanNoticeTitle(delivery), "Caravan delivered");
assert.equal(caravanNoticeTitle(battle), "Caravan ambushed");
assert.equal(caravanNoticeTitle({kind:"caravan_player_battle",side:"raid"}), "Caravan raid failed");
assert.equal(caravanNoticeTitle({kind:"caravan_player_battle",side:"raid",raid_succeeded:true}), "Caravan raid succeeded");
assert.notEqual(caravanNoticeKey({actor_id:"a"}), caravanNoticeKey({actor_id:"b"}));
assert.notEqual(caravanNoticeKey({notice_scope:"old"}), caravanNoticeKey({notice_scope:"new"}));
assert.deepEqual(caravanChronicleEvents([{id: 20}, delivery], notices), [{id:20}, delivery, battle]);
assert.deepEqual(notices, [delivery, battle], "sorting does not mutate the supplied projection");
console.log("caravan notices: OK");

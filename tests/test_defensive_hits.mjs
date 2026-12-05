import assert from "node:assert/strict";
import {createDefensiveHitPlayback} from "../src/medieval_world_sim/web/static/defensive-hits.mjs";
import {caravanChronicleEvents} from "../src/medieval_world_sim/web/static/caravan-notices.mjs";
const shown = [];
const timers = new Map();
let n = 0;
const p = createDefensiveHitPlayback({
  onChange: hit => shown.push(hit),
  schedule: (fn, delay) => {
    assert.equal(delay, 1000);
    timers.set(++n, fn);
    return n;
  },
  cancel: id => timers.delete(id),
});
const tick = () => {
  const [id, fn] = timers.entries().next().value;
  timers.delete(id);
  fn();
};
const hit = (damage, remaining_hp) => ({damage, remaining_hp,max_hp:25});
const report = (id, ...hits) => ({id, defensive_hits:hits});
const old = report(1, hit(2,23));
p.observe("hero", [old]);
assert.equal(p.current, null, "do not animate old battles on login");
const battle = report(2, hit(5,18), hit(0,18), hit(8,10), hit(6,4));
p.observe("hero", caravanChronicleEvents([battle,old],[battle]));
assert.deepEqual(p.current, hit(5,18));
p.observe("hero", [battle,old]); // duplicate SSE or snapshot
assert.equal(shown.length, 1);
tick();
assert.deepEqual(p.current, hit(8,10));
const duel = report(3, hit(3,1));
p.observe("hero", [duel,battle]);
tick();
assert.deepEqual(p.current, hit(6,4));
tick();
assert.deepEqual(p.current, hit(3,1));
tick();
assert.equal(p.current, null);
assert.deepEqual(shown, [hit(5,18),hit(8,10),hit(6,4),hit(3,1),null]);
p.observe("hero", [report(4,hit(1,0)),duel], false);
p.observe("hero", [report(4,hit(1,0)),duel]);
assert.equal(p.current,null,"no delayed offline animation");
p.observe("hero", [report(5,hit(3,7))]);
assert.deepEqual(p.current,hit(3,7));
p.observe("other",[report(7,hit(1,0))]);
assert.equal(p.current,null);
assert.equal(timers.size,0);
p.observe("other",[report(8,hit(5,20))]);
assert.deepEqual(p.current,hit(5,20));
p.reset();
assert.equal(timers.size,0);
console.log("Defensive hit playback: ordered exact HP, one flash per damaging hit, deduplication, offline and account isolation OK");

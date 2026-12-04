import assert from "node:assert/strict";
import { installMapDrag } from "../src/medieval_world_sim/web/static/map-interactions.mjs";

// Exercise the actual installed pointer handlers with small DOM test doubles.
class EventTargetStub {
  listeners = new Map();
  addEventListener(type, listener) {
    const list = this.listeners.get(type) || [];
    list.push(listener);
    this.listeners.set(type, list);
  }
  fire(type, props = {}) {
    const event = {
      isPrimary:true, button:0, buttons:1, pointerType:"mouse", pointerId:1,
      clientX:100, clientY:100, cancelable:true, detail:1,
      preventDefault() { this.prevented = true; },
      stopImmediatePropagation() { this.stopped = true; },
      ...props
    };
    for (const listener of this.listeners.get(type) || []) listener(event);
    return event;
  }
}
const root = new EventTargetStub(), host = new EventTargetStub();
const classes = new Set();
const map = {
  isConnected:true, scrollLeft:500, scrollTop:400, captured:null,
  classList:{add: name => classes.add(name), remove: name => classes.delete(name)},
  setPointerCapture(id) { this.captured = id; },
  hasPointerCapture(id) { return this.captured === id; },
  releasePointerCapture() { this.captured = null; }
};
const svg = {closest: selector => selector === ".terrain-map-scroll" ? map : null};
const tile = {closest: selector =>
  selector === ".terrain-atlas-svg" ? svg :
  selector === ".terrain-map-scroll" ? map : null};
const scrollbar = {closest: selector => selector === ".terrain-map-scroll" ? map : null};
let pans = 0;
const drag = installMapDrag(root, host, () => pans++);

// A normal click, including a tiny hand movement, selects the hex.
root.fire("pointerdown",{target:tile});
assert.equal(drag.isEngaged(),true);
host.fire("pointermove",{clientX:102,clientY:101});
assert.equal(map.scrollLeft,500);
host.fire("pointerup",{buttons:0});
assert.equal(drag.isEngaged(),false);
assert.equal(root.fire("click",{target:tile}).stopped,undefined);
assert.equal(pans,0);

// Panning works in both axes with a drag beginning on a destination.
root.fire("pointerdown",{target:tile});
assert.equal(host.fire("pointermove",{clientX:140,clientY:70}).prevented,true);
assert.equal(map.scrollLeft,460);
assert.equal(map.scrollTop,430);
assert.equal(map.captured,1);
assert.ok(classes.has("is-panning"));
assert.equal(pans,1);
host.fire("pointermove",{clientX:80,clientY:125});
assert.equal(map.scrollLeft,520);
assert.equal(map.scrollTop,375);
host.fire("pointerup",{buttons:0});
assert.equal(map.captured,null);
assert.ok(!classes.has("is-panning"));
assert.equal(root.fire("click",{target:tile,detail:0}).stopped,undefined);
const releaseClick = root.fire("click",{target:tile});
assert.equal(releaseClick.stopped,true);
assert.equal(releaseClick.prevented,true);

// The next physical click and keyboard click both remain usable.
root.fire("pointerdown",{target:tile});
host.fire("pointerup",{buttons:0});
assert.equal(root.fire("click",{target:tile}).stopped,undefined);

// Native scrollbars, right clicks and touchscreen gestures are untouched.
for (const props of [{target:scrollbar}, {target:tile,button:2},
  {target:tile,pointerType:"touch"}, {target:tile,isPrimary:false}]) {
  root.fire("pointerdown",props);
  assert.equal(drag.isEngaged(),false);
}
root.fire("pointerdown",{target:tile});
host.fire("pointermove",{clientX:150});
host.fire("pointercancel");
assert.equal(drag.isEngaged(),false);
assert.ok(!classes.has("is-panning"));
assert.equal(map.captured,null);
root.fire("pointerdown",{target:tile});
host.fire("blur");
assert.equal(drag.isEngaged(),false);
console.log("Map drag pans both axes, preserves clicks and native touch, and suppresses travel on release.");

// Both moving entities share one clock-driven, constant-speed marker projection.
const {mapMarkerPosition, journeyProgressAt} = await import("../src/medieval_world_sim/web/static/world-views.mjs");
const contact = {marker_position:[0,0], marker_motion:{minute:10,end_minute:14,target:[1,0]}};
for (const tick_ms of [1000,60000]) {
  const clock = {minute:10,tick_ms,elapsed_ms:0,receivedAt:100};
  assert.deepEqual(mapMarkerPosition(contact,clock,100),[0,0]);
  assert.deepEqual(mapMarkerPosition(contact,clock,100+tick_ms*.5),[.125,0]);
  assert.deepEqual(mapMarkerPosition(contact,clock,100+tick_ms),[.25,0]);
  // A delayed packet does not make the marker pause at every minute boundary,
  // yet it cannot go on indefinitely without a server update.
  assert.deepEqual(mapMarkerPosition(contact,clock,100+tick_ms*1.5),[.375,0]);
  assert.deepEqual(mapMarkerPosition(contact,clock,100+tick_ms*10),[.5,0]);
  const next = {marker_position:[.25,0],marker_motion:{...contact.marker_motion,minute:11}};
  assert.deepEqual(mapMarkerPosition(next,{...clock,minute:11,receivedAt:100+tick_ms},
    100+tick_ms*1.5),[.375,0]);
  const phase = {...clock,elapsed_ms:tick_ms/2};
  assert.deepEqual(mapMarkerPosition(contact,phase,100),[.125,0]);
  const ending = {marker_position:[.75,0],marker_motion:{...contact.marker_motion,minute:13}};
  assert.deepEqual(mapMarkerPosition(ending,{...clock,minute:13},100+tick_ms*2),[1,0]);
}
assert.deepEqual(mapMarkerPosition(contact,null,1000),[0,0]);
assert.deepEqual(mapMarkerPosition({...contact,marker_motion:null},
  {minute:10,tick_ms:1000,elapsed_ms:0,receivedAt:0},500),[0,0]);
console.log("Map markers interpolate continuously in accelerated and real-time clocks and stop at server bounds.");
// A known next leg bridges a delayed server update without pausing at corners.
const turning={marker_position:[0,0],marker_motion:{minute:10,end_minute:11,
  target:[1,0],next:{end_minute:13,target:[1,1]}}};
const turnClock={minute:10,tick_ms:1000,elapsed_ms:0,receivedAt:0};
assert.deepEqual(mapMarkerPosition(turning,turnClock,1000),[1,0]);
assert.deepEqual(mapMarkerPosition(turning,turnClock,1500),[1,.25]);
assert.deepEqual(mapMarkerPosition(turning,turnClock,3000),[1,.5]);
assert.deepEqual(mapMarkerPosition({...turning,marker_motion:{...turning.marker_motion,next:null}},
  turnClock,1500),[1,0]);

// The progress meter uses the very same sub-minute clock as marker motion,
// rather than updating only on the server's minute boundaries.
for (const tick_ms of [1000,60000]) {
  const clock={minute:10,tick_ms,elapsed_ms:0,receivedAt:100};
  const progress=now=>journeyProgressAt(10,14,4,clock,now);
  assert.deepEqual(progress(100),{remaining:4,value:0});
  assert.deepEqual(progress(100+tick_ms*.25),{remaining:3.75,value:.25});
  assert.deepEqual(progress(100+tick_ms*.5),{remaining:3.5,value:.5});
  assert.deepEqual(progress(100+tick_ms*1.5),{remaining:2.5,value:1.5});
  assert.deepEqual(progress(100+tick_ms*10),{remaining:2,value:2});
  assert.deepEqual(journeyProgressAt(11,14,4,{...clock,minute:11,
    receivedAt:100+tick_ms},100+tick_ms*1.5),{remaining:2.5,value:1.5});
  assert.deepEqual(journeyProgressAt(13,14,4,{...clock,minute:13},
    100+tick_ms*2),{remaining:0,value:4});
  assert.deepEqual(journeyProgressAt(10,14,4,null,100+tick_ms),{remaining:4,value:0});
}
console.log("Journey progress interpolates in both clock modes, respects manual time and clamps at arrival.");

// Network arrival jitter must not re-anchor either animation backwards.
// Both read the same smoothed timeline even across a right-angle hex turn.
const {mapClockMinute,reconcileMapClock}=await import("../src/medieval_world_sim/web/static/world-views.mjs");
for (const tick_ms of [1000,60000]) {
  const at = t => t * tick_ms;
  const sample = (minute,phase=0) => ({minute,tick_ms,elapsed_ms:phase*tick_ms});
  let live = reconcileMapClock(null,sample(10,.1),at(0));
  const received = at(1.16); // network delivery is slightly late
  const before = mapClockMinute(live,received);
  const progressBefore = journeyProgressAt(10,14,4,live,received).value;
  const markerBefore = mapMarkerPosition(turning,live,received);
  live = reconcileMapClock(live,sample(11,.03),received);
  assert.ok(Math.abs(mapClockMinute(live,received)-before)<1e-9);
  assert.ok(Math.abs(journeyProgressAt(11,14,4,live,received).value-progressBefore)<1e-9);
  const afterTurn = {marker_position:[1,0],marker_motion:{minute:11,end_minute:13,target:[1,1]}};
  assert.ok(Math.abs(mapMarkerPosition(afterTurn,live,received)[1]-markerBefore[1])<1e-9);
  const later = mapClockMinute(live,received+at(.2));
  assert.ok(later>before,"continue moving immediately across the boundary");
  // An older HTTP snapshot cannot undo a newer stream anchor.
  assert.equal(reconcileMapClock(live,sample(10,.9),received+at(.3)),live);
  // A long packet delay is still bounded; never rewind just because a packet
  // arrived late, and stop extrapolation if the server is disconnected.
  const stalled = received+at(10);
  const held = mapClockMinute(live,stalled);
  live = reconcileMapClock(live,sample(12,.05),stalled);
  assert.equal(mapClockMinute(live,stalled),held);
  assert.ok(mapClockMinute(live,stalled+at(.2))>held);
  assert.equal(reconcileMapClock(live,null,stalled),null);
  assert.equal(mapClockMinute(reconcileMapClock(live,sample(25),stalled),stalled),25);
}
console.log("Shared map clock reconciles jitter and stale packets without resetting marker/meter phase.");

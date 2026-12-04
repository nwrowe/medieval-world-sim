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

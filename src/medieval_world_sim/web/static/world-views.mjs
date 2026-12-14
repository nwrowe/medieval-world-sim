export function learnedSpellMessage(ids, nodes) {
  const names = [...new Set(ids || [])].map(id => nodes.find(n => n.node_id === id)?.title)
    .filter(Boolean);
  return names.length ? "You have learned " + names.join(" and ") + "!" : "";
}

import { terrainImage, terrainDecoration, roadPaths, riverPaths } from "./map-terrain.mjs";
/* World, market, magic and property pages.
 * Pure markup generation over a read-only, on-demand UI context. No fetch,
 * event listeners or domain mutations live in this module.
 */
// Precision touchpads emit ctrl+wheel on Chromium/Firefox. Normalize the
// input before scaling so conventional Ctrl+wheel also behaves predictably.
export function pinchMapZoom(current, deltaY, deltaMode = 0, pageHeight = 600) {
  const pixels = deltaY * (deltaMode === 1 ? 16 : deltaMode === 2 ? pageHeight : 1);
  return Math.min(4, Math.max(1, current * Math.exp(-pixels * .008)));
}

export function zoomAnchorScroll(scroll, pointer, before, after) {
  return before > 0 ? scroll + pointer * (after / before - 1) : scroll;
}

// Shared presentation clock: interpolate between authoritative ticks, with
// one extra tick of jitter tolerance, but never predict indefinitely.
export function mapClockMinute(clock, now) {
  if (!clock || !(clock.tick_ms > 0) ||
      ![clock.minute, clock.elapsed_ms, clock.receivedAt, now].every(Number.isFinite))
    return null;
  const since = Math.max(0, (now - clock.receivedAt) / clock.tick_ms);
  // Fade the phase correction over two ticks. Small network jitter changes
  // speed slightly instead of moving the marker backwards or pausing it.
  const correction = (clock.phaseCorrection || 0) * Math.max(0, 1 - since / 2);
  return clock.minute + Math.min(2, Math.max(0,
    clock.elapsed_ms / clock.tick_ms + since + correction));
}

export function reconcileMapClock(previous, sample, receivedAt) {
  if (!sample) return null; // manual or stopped clock: do not extrapolate
  const next = {...sample, receivedAt, phaseCorrection: 0};
  if (!previous || previous.tick_ms !== sample.tick_ms) return next;
  const raw = sample.minute + sample.elapsed_ms / sample.tick_ms;
  const priorRaw = previous.minute + previous.elapsed_ms / previous.tick_ms;
  // Full HTTP responses can finish after a newer stream sample. Never
  // replace a later anchor with an older one from the same realm.
  if (raw < priorRaw && priorRaw - raw < 2) return previous;
  const prior = mapClockMinute(previous, receivedAt);
  if (prior === null || raw - prior > 0.75) return next;
  // A new authoritative tick is a lower bound, not a reason to rewind.
  next.phaseCorrection = Math.min(1.999, Math.max(sample.minute, prior) - raw);
  return next;
}

export function journeyProgressAt(minute, arrival, duration, clock, now) {
  const time = Math.max(minute, mapClockMinute(clock, now) ?? minute);
  const remaining = Math.max(0, arrival - time);
  return {remaining, value: Math.max(0, Math.min(duration, duration - remaining))};
}

// A bounded, visual-only prediction based on the server's known current leg.
export function mapMarkerPosition(atlas, clock, now) {
  const start = atlas.marker_position || [
    atlas.position[0] + (atlas.position[1] % 2) * .5, atlas.position[1]];
  const motion = atlas.marker_motion;
  const time = mapClockMinute(clock, now);
  if (!motion || time === null ||
      clock.minute < motion.minute || motion.end_minute <= motion.minute) return start;
  if (time > motion.end_minute && motion.next && motion.next.end_minute > motion.end_minute) {
    const f = Math.min(1, (time - motion.end_minute) / (motion.next.end_minute - motion.end_minute));
    return motion.target.map((v,i) => v + (motion.next.target[i] - v) * f);
  }
  const fraction = Math.max(0, Math.min(1,
    (time - motion.minute) / (motion.end_minute - motion.minute)));
  return start.map((value, i) => value + (motion.target[i] - value) * fraction);
}

// Patch only additive, account-authorized survey geometry. Never disturb the
// permanent public grid, moving marker, viewport, or journey progress node.
const surveyMarkup = new WeakMap();
export function applyMapSurvey(map, survey, priorAtlas) {
  if (!survey?.layers) return false;
  const image = map.querySelector(".survey-terrain");
  const hexes = map.querySelector(".survey-hexes")?.children;
  const remembered = map.querySelector(".survey-remembered");
  const sight = map.querySelector(".survey-sight-window path");
  const layers = Object.entries(survey.layers).map(([selector, markup]) =>
    [map.querySelector(selector), markup]);
  const oldTiles = new Set(priorAtlas.tiles.map(t => t.i));
  const newTiles = new Set(survey.tiles.map(t => t.i));
  if (Boolean(image) !== Boolean(survey.surface) || !hexes || !remembered ||
      !sight || layers.some(([node]) => !node) ||
      [...oldTiles].some(i => !newTiles.has(i))) return false;
  const additions = survey.tiles.filter(tile => !oldTiles.has(tile.i));
  if (additions.some(tile => !hexes[tile.i])) return false;
  if (image) {
    image.dataset.rasterId = String(survey.raster.id);
    if (image.getAttribute("href") !== survey.surface)
      image.setAttribute("href", survey.surface);
  }
  for (const [layer, markup] of layers) {
    // SVG serialization differs from the input string. Remember the markup
    // after a patch so unchanged roads/sites/decor are not reparsed.
    if ((surveyMarkup.get(layer) ?? layer.innerHTML) !== markup) {
      layer.innerHTML = markup;
      surveyMarkup.set(layer, markup);
    }
  }
  for (const tile of additions) {
    const polygon = hexes[tile.i];
    polygon.setAttribute("fill", tile.fill);
    const title = polygon.querySelector("title");
    if (title) title.textContent = tile.title;
  }
  if (additions.length) remembered.insertAdjacentHTML("beforeend",
    additions.map(tile => '<polygon points="' + tile.points + '"/>').join(""));
  if (sight.getAttribute("d") !== survey.sightPath)
    sight.setAttribute("d", survey.sightPath);
  return true;
}

export function mapMarkerTransform(atlas, clock = null, now = 0) {
  const [x, y] = mapMarkerPosition(atlas, clock, now);
  return 'translate(' + (Math.sqrt(3) * 8 * (x + .5)).toFixed(4) +
    ' ' + (8 * (1 + y * 1.5)).toFixed(4) + ')';
}

// Build the seamless perimeter of the exact six-way sight neighborhood,
// in marker-local coordinates. Integer lattice edges cancel before SVG
// conversion, so adjacent sight cells never leave internal seams.
export function mapSightFootprint(sightRadius) {
  const range = Math.max(0, Math.floor(sightRadius || 0));
  const corners = [[0,-2],[1,-1],[1,1],[0,2],[-1,1],[-1,-1]];
  const edges = new Map();
  for (let r = -range; r <= range; r++) {
    for (let q = -range; q <= range; q++) {
      if (Math.abs(q + r) > range) continue;
      const vertices = corners.map(([x,y]) => [2*q+r+x, 3*r+y]);
      for (let i = 0; i < 6; i++) {
        const a = vertices[i].join(","), b = vertices[(i+1)%6].join(",");
        if (!edges.delete(b+"|"+a)) edges.set(a+"|"+b,[a,b]);
      }
    }
  }
  const perimeter = new Map(edges.values());
  const start = perimeter.keys().next().value;
  const svgPoint = key => {
    const [x,y] = key.split(",").map(Number);
    return (x*Math.sqrt(3)*4).toFixed(4)+" "+(y*4);
  };
  let path = "M"+svgPoint(start), next = perimeter.get(start);
  while (next && next !== start) {
    path += "L"+svgPoint(next);
    next = perimeter.get(next);
  }
  return path+"Z";
}

// Shared map and legend artwork: the legend uses the exact SVG symbols and
// layered road strokes that appear on the terrain, rather than text glyphs.
function roadInk(paths, paved, scale=1) {
  const [edge,body,grain,width,inner,detail,dash] = paved ?
    ["#55544e","#ece1c8","#898375",3.4,2.25,.85,".8 2.1"] :
    ["#6e503a","#d5b079","#f0d4a0",2.8,1.9,.6,"1.4 3.5"];
  const layer=(color,w,extra="")=>'<g stroke="'+color+'" stroke-width="'+(w*scale)+'"'+extra+'>'+paths+'</g>';
  return '<g class="map-road-'+(paved?"paved":"dirt")+'" fill="none" stroke-linejoin="round" stroke-linecap="round" pointer-events="none">'+
    layer(edge,width)+layer(body,inner)+layer(grain,detail,' stroke-dasharray="'+dash.split(" ").map(n=>Number(n)*scale).join(" ")+'"')+'</g>';
}
const landmarkColors={mountain_pass:"#674f7d",harbor:"#345977",lake_landing:"#43807d"};
function mapSymbol(kind, angle=0) {
  if(kind==="bridge") return '<g class="map-bridge" transform="rotate('+angle.toFixed(1)+')"><path d="M-3.6 -2.6H3.6 M-3.6 2.6H3.6" fill="none" stroke="#302d29" stroke-width="1.2" stroke-linecap="round"/></g>';
  if(kind==="ford") return '<circle class="map-ford" r="2.6" fill="#ead8b0" stroke="#47606a" stroke-width="1.1"/>';
  if(kind==="village") return '<circle r="5" fill="#d6b26c" stroke="#483a2d" stroke-width="1.3"/>';
  if(kind==="city") return '<circle r="8.5" fill="#d6b26c" stroke="#483a2d" stroke-width="1.5"/>';
  if(kind==="caravan") return '<g class="map-caravan-symbol" transform="translate(0 9)"><path d="M0 -9V-5" stroke="#f4dfb2" stroke-width="1.3"/><rect class="map-caravan-outline" x="-9" y="-6" width="18" height="13" rx="3" fill="#304d43" stroke="#f1d195" stroke-width="1.6"/><path d="M-6 1V-2Q-6 -5 0 -5Q6 -5 6 -2V1Z" fill="#eee0b9" stroke="#604e30" stroke-width=".65"/><path d="M-7 1H7V3H-7Z" fill="#c5a36b" stroke="#614f31" stroke-width=".65"/><circle cx="-4" cy="4" r="1.9" fill="#443c2c" stroke="#e5c58a" stroke-width=".8"/><circle cx="4" cy="4" r="1.9" fill="#443c2c" stroke="#e5c58a" stroke-width=".8"/></g>';
  if(kind==="player") return '<path class="map-player-pin" d="M0 0 C-2.3-3.1-5.5-5.6-5.5-9 A5.5 5.5 0 0 1 5.5-9 C5.5-5.6 2.3-3.1 0 0Z" fill="#f6d77e" stroke="#263b34" stroke-width="1.25" stroke-linejoin="round"/><circle cy="-9" r="2.25" fill="#304b40" stroke="#fff1c4" stroke-width=".7"/>';
  if(kind in landmarkColors) return '<circle class="map-landmark-'+kind+'" r="3.6" fill="'+landmarkColors[kind]+'" stroke="#fff1d7" stroke-width="1.2"/>';
  return '<path class="map-ruin" d="M0 -4.5L4.5 0 0 4.5 -4.5 0Z" fill="#633c55" stroke="#f5e6cf" stroke-width="1.1"/>';
}
function cartographicLegend(atlas) {
  const key=(label,content,klass="")=>'<span class="map-key-entry '+klass+'"><svg viewBox="-15 -10 30 20" aria-hidden="true" focusable="false">'+content+'</svg>'+label+'</span>';
  const swatch=(color)=>'<circle r="5" fill="'+color+'" stroke="#544d43" stroke-width=".6"/>';
  const line='<path d="M-11 0H11"/>';
  return '<div class="terrain-atlas-legend" aria-label="Map key"><div class="map-key-symbols">'+
    key("High relief",swatch("#8e8b80"))+key("Snow &amp; ice",swatch("#f3f0e6"))+
    key("Rivers",'<path d="M-12 0Q-6 -5 0 0T12 0" fill="none" stroke="#347d94" stroke-width="2.5"/>')+
    key("Paved road",roadInk(line,true,1.35))+key("Dirt road",roadInk(line,false,1.35))+
    key("Settlement",'<g transform="scale(.65)">'+mapSymbol("city")+'</g>',"map-key-city")+
    key("Ruins / dungeons",mapSymbol("ruin"),"map-key-poi")+
    key("Lake landing",mapSymbol("lake_landing"))+key("Harbor",mapSymbol("harbor"))+
    key("Mountain pass",mapSymbol("mountain_pass"))+
    key("Bridge",'<rect x="-11" y="-5" width="22" height="10" rx="2" fill="#9ecbd5"/>'+mapSymbol("bridge"))+
    key("Ford",mapSymbol("ford"))+[1,2,3,4].map(t=>key("Tier "+t+ " caravan",'<g class="survey-caravan" data-tier="'+t+'" transform="translate(0 -7)">'+mapSymbol("caravan")+'</g>',"map-key-caravan")).join("")+key("Your location",'<g transform="translate(0 2)">'+mapSymbol("player")+'</g>')+
    '</div><div class="map-key-exploration">'+
    key("In sight",swatch("#9ebd78"))+key("Explored · out of sight",swatch("#4d6158"))+key("Uncharted",swatch("#959c96"))+
    '<span class="map-explored"><strong>Explored: '+Number(atlas.explored_percent).toFixed(1)+'%</strong></span>'+
    '<span data-caravan-count>Caravans in sight: '+(atlas.caravans || []).length+'</span>'+
    '<span data-map-vision>Vision radius: '+atlas.sight_radius+' hexes</span><span data-map-location>'+(atlas.in_wilderness?'Exploring wilderness':'In a settlement')+'</span></div></div>';
}
function compassRose() {
  return '<svg class="map-compass" viewBox="0 0 80 80" role="img" aria-label="Compass: north is up">'+
    '<circle cx="40" cy="40" r="37" fill="#eee2c6" fill-opacity=".94" stroke="#6d5c40" stroke-width="1.2"/>'+
    '<circle cx="40" cy="40" r="27" fill="none" stroke="#aa9671" stroke-width=".65"/>'+
    '<g fill="#5d665c" stroke="#61563f" stroke-width=".6"><path d="M40 40L21 21 37 35Z M40 40L59 21 45 37Z M40 40L59 59 43 45Z M40 40L21 59 35 43Z" opacity=".65"/>'+
    '<path d="M40 14L45 35 66 40 45 45 40 66 35 45 14 40 35 35Z" fill="#d4b77f"/>'+
    '<path d="M40 14L40 40 35 35Z M66 40L40 40 45 35Z M40 66L40 40 45 45Z M14 40L40 40 35 45Z" fill="#354a40"/>'+
    '<path d="M40 14L45 35 40 40Z" fill="#a95139"/></g>'+
    '<circle cx="40" cy="40" r="2.2" fill="#6d5c40"/><g font-family="Georgia,serif" font-size="10" font-weight="bold" text-anchor="middle" fill="#493b2c">'+
    '<text x="40" y="12">N</text><text x="72" y="43.5">E</text><text x="40" y="76">S</text><text x="8" y="43.5">W</text></g></svg>';
}

export function createWorldViews(ctx) {
  const { esc, pretty, dur, disabled, button, panel, heading,
    isBusy, isPersonalBusy = isBusy, progress, money } = ctx;


  const sqrt3 = Math.sqrt(3);
  const radius = 8;
  const travelTime = minutes => ctx.getState().dev_travel_seconds ?
    Math.max(0, minutes) + "s" : dur(minutes);
  const biomeColors = {
    ocean: "#799eae", lake: "#83b1bd", grassland: "#b4c889",
    forest: "#628d68", rainforest: "#426b56", taiga: "#749282",
    hills: "#a9a183", mountain: "#938b7d", alpine: "#ded6c4",
    tundra: "#b4c0b5", desert: "#d1bd89", steppe: "#c0bd8f",
    wetland: "#7d9e8a"
  };
  const reliefColors = ["#87999e", "#959c96", "#8a918d", "#858783", "#96948e"];
  function hexCenter(x, y) {
    return [sqrt3 * radius * (x + (y % 2) * .5 + .5),
      radius * (1 + y * 1.5)];
  }
  function points(x, y) {
    const [cx,cy] = hexCenter(x,y);
    return Array.from({length:6},(_,i) => {
      const angle = -Math.PI / 2 + i * Math.PI / 3;
      return (cx + radius * Math.cos(angle)).toFixed(1) + "," +
        (cy + radius * Math.sin(angle)).toFixed(1);
    }).join(" ");
  }
  function renderCaravanMarkers() {
    const caravans = ctx.getState()?.world_map?.caravans || [];
    const selected = ctx.getCaravanSelection?.();
    return caravans.map(caravan => {
      const label = caravan.name + " · Tier " + caravan.tier + " · " + caravan.guards + " guards";
      return '<g class="survey-caravan" data-ui="caravan-inspect" data-caravan-id="' +
        esc(caravan.id) + '" data-tier="' + esc(caravan.tier) + '" transform="' + mapMarkerTransform(caravan) +
        '" role="button" tabindex="0" aria-label="' + esc(label) + '" aria-pressed="' +
        (selected === caravan.id) + '"><rect x="-12" y="-5" width="24" height="24" fill="transparent" pointer-events="all"/>' + mapSymbol("caravan") +
        '<title>' + esc(label) + '</title></g>';
    }).join("");
  }
  function renderCaravanInspector() {
    const selected = ctx.getCaravanSelection?.();
    const caravan = (ctx.getState()?.world_map?.caravans || []).find(c => c.id === selected);
    if (!caravan) return "";
    const plan = caravan.escort;
    const assignment = ctx.getState().world_map?.escort;
    const raidOrder = ctx.getState().world_map?.raid;
    const raid = caravan.raid;
    const canAccept = plan && !assignment && !raidOrder && !isPersonalBusy();
    const controls = assignment?.id === caravan.id && assignment.phase === "fighting" ? "" : assignment?.id === caravan.id ?
      '<div class="caravan-escort-options"><p class="small">Your current escort assignment</p>' +
      button("Abandon escort", 'data-ui="caravan-abandon"'+disabled(ctx.getPending()), "secondary")+'</div>' :
      caravan.slots == null ? "" :
      '<div class="caravan-escort-options"><p class="small">' + esc(caravan.slots) +
      ' escort slots available</p>' + (canAccept ?
        '<p><strong>' + esc(plan.reward) + 'g</strong> on delivery' +
        (plan.meet_minutes ? ' · Rendezvous in ' + esc(travelTime(plan.meet_minutes)) : '') +
        '</p>' + button(plan.meet_minutes ? "Escort" : "Join escort",
          'data-ui="caravan-escort" data-caravan-id="'+esc(caravan.id)+'"', "gold") :
        '<p class="small">' + (isPersonalBusy() || assignment || raidOrder ? 'Finish your current activity first.' :
          !caravan.slots ? 'All escort slots are filled.' : 'No reachable, funded rendezvous in sight.') +
        '</p>') + '</div>';
    const raidControls = raidOrder?.id === caravan.id ?
      '<div class="caravan-escort-options"><p>Raid party · '+esc(raidOrder.members)+' committed</p>'+
      button("Abandon raid",'data-ui="caravan-raid-abandon"'+disabled(ctx.getPending()),"secondary")+'</div>' :
      raid && !assignment && !raidOrder && !isPersonalBusy() ?
      '<div class="caravan-escort-options"><p><strong>Raid party '+esc(raid.members)+'/'+esc(raid.capacity)+'</strong> · in '+esc(travelTime(raid.meet_minutes))+'</p>'+
      button(raid.members?"Join raid":"Raid",'data-ui="caravan-raid" data-caravan-id="'+esc(caravan.id)+'"',"secondary")+
      '</div>' : caravan.player_raid_resolved ? '<p class="small">Player raid already resolved</p>' : "";
    const cargo = Object.entries(caravan.cargo || {}).map(([good, count]) =>
      '<span>' + esc(pretty(good)) + ' <strong>' + esc(count) + '</strong></span>').join("");
    return '<aside class="caravan-inspector" aria-label="Spotted caravan">' +
      '<div class="caravan-inspector-heading"><span>Tier ' + esc(caravan.tier) +
      ' · ' + (caravan.in_battle ? 'In battle' : 'In transit') + '</span>' + button("×", 'data-ui="caravan-close" aria-label="Close caravan details"', "secondary") +
      '</div><h3>' + esc(caravan.name) + '</h3><p>' +
      esc(caravan.origin) + ' → ' + esc(caravan.destination) + '</p>' +
      '<div class="caravan-inspector-stats"><span><strong>' + esc(caravan.guards) +
      '</strong> guards</span><span><strong>' + esc(travelTime(caravan.remaining_minutes)) +
      '</strong> to arrival</span></div>' +
      '<div class="caravan-cargo">' + cargo + '</div>' + controls + raidControls + '</aside>';
  }
  function worldMap(journey, surveyOnly = false) {
    const state = ctx.getState();
    const atlas = state.world_map;
    if (!atlas) return journey + '<p class="small">The map has not been surveyed.</p>';
    const width = Math.ceil(sqrt3 * radius * (atlas.width + .5));
    const height = Math.ceil(radius * (1.5 * (atlas.height - 1) + 2));
    const tiles = new Map(atlas.tiles.map(t => [t.i,t]));
    const nearbySteps = new Map((atlas.steps || []).map(step =>
      [step.y * atlas.width + step.x, step]));
    const canStep = !state.player.destination && state.player.hp > 0 &&
      state.player.defeated_until == null && !isBusy();
    const raster = terrainImage(atlas);
    const surface = raster?.url;
    const hexes = surveyOnly ? "" : Array.from(atlas.relief, (tier,index) => {
      const x = index % atlas.width, y = Math.floor(index / atlas.width);
      const tile = tiles.get(index);
      const fill = tile ? (biomeColors[tile.biome] || "#abb08f") :
        (reliefColors[Number(tier)] || reliefColors[1]);
      const caption = tile ? "Hex " + x + "," + y + " — " +
        tile.biome + ", " + tile.elevation_m + " m" :
        "Unexplored terrain";
      const step = canStep && nearbySteps.has(index);
      const attrs = step ? ' data-ui="explore-hex" data-x="' + x +
        '" data-y="' + y + '" tabindex="0" role="button" ' +
        'aria-label="Travel to (' + x + ', ' + y + ')"' : '';
      return '<polygon class="' + (step ? 'hex-step-target' : '') +
        '" points="' + points(x,y) + '" fill="' + (surface ?
          'transparent' : fill) + '"' + attrs +
        '><title>' + esc(caption) + '</title></polygon>';
    }).join("");
    // Shade only server-authorized explored cells. A moving sight mask cuts
    // the bright area out of that layer; it never grants access to unknown
    // terrain or changes the server's actual visibility/hit targets.
    const remembered = surveyOnly ? "" : atlas.tiles.map(t=>
      '<polygon points="'+points(t.i%atlas.width,Math.floor(t.i/atlas.width))+'"/>').join("");
    const point = i => hexCenter(i % atlas.width, Math.floor(i / atlas.width));
    const paved = new Set((atlas.paved_edges || []).map(e=>e.join(",")));
    const roadlines = roadPaths(atlas.roads.filter(e=>!paved.has(e.join(","))),point);
    const pavedlines = roadPaths(atlas.paved_edges || [],point);
    const rivers = riverPaths(atlas.rivers || [],point);
    const decor = terrainDecoration(atlas,hexCenter);
    const approaches = new Map();
    for(const [a,b,kind] of atlas.crossings || []) {
      if(kind !== "bridge") continue;
      const [x,y]=point(a),[u,v]=point(b);
      const angles=approaches.get(b)||[];
      angles.push(Math.atan2(v-y,u-x)*180/Math.PI);
      approaches.set(b,angles);
    }
    const sites = atlas.tiles.filter(t=>t.sites && t.sites.length).map(tile => {
      const x = tile.i % atlas.width, y = Math.floor(tile.i / atlas.width);
      const [cx,cy] = hexCenter(x, y);
      const active = canStep && nearbySteps.has(tile.i);
      const attrs = active ? ' data-ui="explore-hex" data-x="' + x +
        '" data-y="' + y + '" role="button" tabindex="0" aria-label="Travel to ' +
        esc(tile.sites[0].name) + '"' : ' pointer-events="none"';
      const kinds=[...new Set(tile.sites.map(s=>s.kind))];
      const isLandmark=k=>k==="bridge"||k==="ford"||k==="village"||k in landmarkColors;
      const symbols=kinds.filter(isLandmark).flatMap(k=>k==="bridge"?
        (approaches.get(tile.i)||[0]).map(angle=>mapSymbol(k,angle)):[mapSymbol(k)]);
      if(kinds.some(k=>!isLandmark(k))) symbols.push(mapSymbol("ruin"));
      const tier = tile.sites.find(s=>s.tier)?.tier;
      const ring = tier ? '<circle r="8" fill="none" stroke="' + (["","#43a047","#3478c8","#e6a23c","#c73d44"][tier]) + '" stroke-width="2"/>' : "";
      const bounty = ctx.getState()?.bounties?.active;
      const target = bounty && bounty.x === x && bounty.y === y ? '<circle r="12" fill="none" stroke="#d8ac4d" stroke-width="2" stroke-dasharray="3 2"/>' : "";
      const symbol='<g transform="translate('+cx.toFixed(1)+' '+cy.toFixed(1)+')">'+target+ring+symbols.join("")+'</g>';
      return '<g class="survey-site-marker'  + (active ? ' map-destination' : '') +
        '"' + attrs + '><circle cx="' + cx.toFixed(1) + '" cy="' +
        cy.toFixed(1) + '" r="10" fill="transparent" pointer-events="' +
        (active ? 'all' : 'none') + '"/>' +
        symbol + tile.sites.filter(site=>site.kind==="village").map(site=>
          '<text x="'+(cx+(site.name==="Alderwick"?-7:7)).toFixed(1)+'" y="'+(cy+(site.name==="Alderwick"?10:0)).toFixed(1)+'" text-anchor="'+(site.name==="Alderwick"?"end":"start")+'" dominant-baseline="middle" fill="#2d382d" stroke="#e7debb" stroke-width="2" paint-order="stroke" font-family="Georgia,serif" font-size="10">'+esc(site.name)+'</text>').join("") + '<title>' +
        esc(tile.sites.map(site=>site.name+(site.tier ? " · Tier "+site.tier : "")).join(", ")) + '</title></g>';
    }).join("");
    const towns = atlas.towns.map(city=>{
      const [x,y] = hexCenter(city.x, city.y);
      const active = canStep && nearbySteps.has(city.y * atlas.width + city.x);
      const attrs = active ? ' data-ui="explore-hex" data-x="' + city.x +
        '" data-y="' + city.y + '" role="button" tabindex="0" aria-label="Travel to ' +
        esc(city.name) + '"' : ' pointer-events="none"';
      return '<g class="survey-city-marker' + (active ? ' map-destination' : '') +
        '"'+attrs+'><g transform="translate('+x.toFixed(1)+' '+y.toFixed(1)+')" pointer-events="'+
        (active?'all':'none')+'">'+mapSymbol("city")+'</g>'+
        '<text x="' + (x+(city.id === "crownreach" ? 10 : 7)).toFixed(1) +
        '" y="' + (y+(city.id === "crownreach" ? 0 : -6)).toFixed(1) +
        (city.id === "crownreach" ? '" dominant-baseline="middle' : '') +
        '" fill="#2d382d" stroke="#e7debb" stroke-width="2" paint-order="stroke"' +
        ' font-family="Georgia,serif" font-size="11">' +
        esc(city.name) + '</text><title>' + esc(city.name) + '</title></g>';
    }).join("");
    const selectedHex = ctx.getHexIntent?.();
    const selectedTown = !selectedHex && atlas.towns.find(t=>t.id===ctx.getTravelIntent?.());
    const activeTarget = !state.player.destination ? (selectedHex || selectedTown) :
      atlas.raid ? {x:atlas.raid.rendezvous[0],y:atlas.raid.rendezvous[1]} :
      atlas.escort && !["escorting", "reserved"].includes(atlas.escort.phase) ?
        {x:atlas.escort.rendezvous[0],y:atlas.escort.rendezvous[1]} : null;
    const outline = activeTarget && (state.player.destination ||
      nearbySteps.has(activeTarget.y * atlas.width + activeTarget.x)) ?
        '<polygon class="survey-active-hex" points="'+points(activeTarget.x,activeTarget.y)+
        '" fill="none" pointer-events="none"/>' : "";
    // During travel the public hex grid, player pin, sight mask and toolbar
    // are permanent. Only the newly surveyed, authorized layers need markup.
    if (surveyOnly) return {
      raster, surface, layers: {
        ".survey-details": decor, ".survey-rivers": rivers,
        ".survey-roads": roadInk(roadlines,false) + roadInk(pavedlines,true),
        ".survey-sites": sites, ".survey-towns": towns,
      },
      tiles: atlas.tiles.map(t => ({
        i: t.i, title: "Hex " + (t.i % atlas.width) + "," + Math.floor(t.i / atlas.width) +
          " — " + t.biome + ", " + t.elevation_m + " m",
        fill: surface ? "transparent" : (biomeColors[t.biome] || "#abb08f"),
        points: points(t.i % atlas.width, Math.floor(t.i / atlas.width)),
      })),
      sightPath: mapSightFootprint(atlas.sight_radius),
      explored: "Explored: " + Number(atlas.explored_percent).toFixed(1) + "%",
      vision: "Vision radius: " + atlas.sight_radius + " hexes",
      location: atlas.in_wilderness ? "Exploring wilderness" : "In a settlement",
    };
    const zoom = ctx.getMapZoom();
    const svg = '<svg class="terrain-atlas-svg" viewBox="0 0 ' + width + ' ' + height +
      '" width="' + Math.round(width * zoom) + '" height="' +
      Math.round(height * zoom) +
      '" aria-label="Exploration map. In-sight terrain is bright, remembered terrain is shaded, and uncharted terrain is gray.">' +
      '<defs><filter id="map-remembered-soft-edge" x="-10%" y="-10%" width="120%" height="120%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="1.7"/></filter>'+
      '<mask id="map-continuous-sight" maskUnits="userSpaceOnUse" x="0" y="0" width="'+width+'" height="'+height+'">'+
      '<rect width="'+width+'" height="'+height+'" fill="white"/>'+
      '<g class="survey-sight-window" transform="'+mapMarkerTransform(atlas)+'">'+
      '<path d="'+mapSightFootprint(atlas.sight_radius)+'" fill="black" filter="url(#map-remembered-soft-edge)"/></g></mask></defs>' +
      (surface ? '<image class="survey-terrain" data-raster-id="'+raster.id+'" href="' + surface + '" width="' + width + '" height="' + height + '" preserveAspectRatio="none" pointer-events="none"/>' : '') +
      '<g class="survey-details" pointer-events="none">' + decor + '</g>' +
      '<g class="survey-hexes">' + hexes + '</g>' +
      '<g class="survey-rivers" fill="none" stroke="#347d94" stroke-linecap="round" pointer-events="none">' + rivers + '</g>' +
      '<g class="survey-roads">' + roadInk(roadlines,false) + roadInk(pavedlines,true) + '</g>' +
      '<g class="survey-sites">' + sites + '</g>' +
      '<g class="survey-towns">' + towns + '</g>' +
      // Shade roads, buildings and vegetation together, but keep the player pin
      // and hit testing clear. The group opacity is composited only once.
      '<g class="survey-remembered" fill="#263840" opacity=".64" filter="url(#map-remembered-soft-edge)" mask="url(#map-continuous-sight)" pointer-events="none">'+remembered+'</g>' +
      outline + '<g class="survey-caravans">' + renderCaravanMarkers() + '</g>' +
      '<g class="survey-player' + (ctx.getState().player.hp <= 0 || ctx.getState().player.defeated_until > ctx.getState().minute ? ' incapacitated' : '') +
      '" transform="'+mapMarkerTransform(atlas)+'">'+
      mapSymbol("player")+'<title>' + (ctx.getState().player.hp <= 0 || ctx.getState().player.defeated_until > ctx.getState().minute ? 'Incapacitated' : 'Your current position') + '</title></g></svg>';
    return '<section class="terrain-atlas" aria-label="Oathmere exploration map">' +
      '<div class="terrain-map-toolbar">' +
      '<div class="map-journey-slot" aria-label="Journey controls" data-incapacitated="'+(ctx.getState().player.hp <= 0 || ctx.getState().player.defeated_until != null)+'" data-escort-phase="'+
      esc(atlas.raid ? atlas.raid.id+":"+atlas.raid.phase+":"+atlas.raid.members :
      atlas.escort ? atlas.escort.id+":"+atlas.escort.phase+":"+atlas.escort.destination : "")+'">'+journey+'</div>' +
      '<div class="map-zoom-controls">' +
      '<span>Map zoom</span>' +
      button("−", 'data-ui="map-zoom-out" aria-label="Zoom out"'
        + disabled(zoom <= 1), "secondary") +
      '<strong data-map-zoom>' + Math.round(zoom * 100) + '%</strong>' +
      button("+", 'data-ui="map-zoom-in" aria-label="Zoom in"'
        + disabled(zoom >= 4), "secondary") +
      button("Center", 'data-ui="map-center"', "secondary") +
      '</div></div><div class="terrain-map-viewport"><div class="terrain-map-scroll">' + svg +
      '</div>'+compassRose()+'<div class="caravan-inspector-slot">'+renderCaravanInspector()+'</div></div>'+cartographicLegend(atlas)+
      '</section>';
  }
  function renderHexConfirmation() {
    const state = ctx.getState();
    const target = ctx.getHexIntent?.();
    if (!state || !target || !state.world_map || state.player.destination) return "";
    const step = (state.world_map.steps || []).find(t =>
      t.x === target.x && t.y === target.y);
    if (!step) return "";
    const label = /^Hex \(\d+,\s*\d+\)$/.test(step.label) ?
      '(' + step.x + ', ' + step.y + ')' : step.label;
    return '<section class="journey travel-route-preview" aria-labelledby="hex-travel-title" aria-describedby="hex-travel-description">' +
      '<div class="journey-summary">' +
      '<h2 id="hex-travel-title">Travel to ' + esc(label) + '?</h2>' +
      '<p id="hex-travel-description">Travel time: <strong>' +
      esc(travelTime(step.minutes)) + '</strong></p></div>' +
      '<div class="travel-confirm-actions">' +
      button("Cancel", 'data-ui="hex-travel-cancel"', "secondary") +
      button("Travel", 'data-ui="hex-travel-confirm"' + disabled(isBusy() || state.player.cargo > state.player.cargo_limit), "gold") +
      '</div></section>';
  }
  function renderTravelConfirmation() {
    const state = ctx.getState();
    const target = ctx.getTravelIntent?.();
    if (!state || !target) return "";
    const city = state.cities.find(place => place.id === target);
    const p = state.player;
    if (!city || city.is_current || !city.reachable || p.destination) return "";
    const blocked = isBusy() || p.cargo > p.cargo_limit;
    const title = city.discovered ? city.name : "Uncharted settlement";
    return '<section class="journey travel-route-preview" aria-labelledby="travel-confirm-title" aria-describedby="travel-confirm-description">' +
      '<div class="journey-summary">' +
      '<h2 id="travel-confirm-title">Travel to ' + esc(title) + '?</h2>' +
      '<p id="travel-confirm-description">Estimated journey: <strong>' +
      esc(travelTime(city.minutes)) + '</strong></p></div>' +
      '<div class="travel-confirm-actions">' +
      button("Cancel", 'data-ui="travel-cancel"', "secondary") +
      button("Travel", 'data-ui="travel-confirm" data-target="' +
        esc(city.id) + '"' + disabled(blocked), "gold") +
      '</div></section>';
  }

  function discoveredCityHotlist() {
    const state = ctx.getState();
    const atlas = state.world_map;
    if (!atlas) return "";
    // Reuse the authoritative route quotes already present in this snapshot:
    // the Hotlist never initiates an additional server request or route search.
    const byPosition = new Map((atlas.steps || []).map(step =>
      [step.x + "," + step.y, step]));
    const destinations = (atlas.towns || []).map(city => ({
      city, quote: byPosition.get(city.x + "," + city.y)
    })).filter(entry => entry.quote && Number.isFinite(entry.quote.minutes))
      .sort((a, b) => a.quote.minutes - b.quote.minutes ||
        a.city.name.localeCompare(b.city.name));
    if (!destinations.length) return "";
    const busy = isBusy();
    const choices = destinations.map(({city, quote}) =>
      '<div class="map-hotlist-row"><span><strong>' + esc(city.name) +
      '</strong><small>Est. ' + esc(travelTime(quote.minutes)) +
      '</small></span>' +
      button("Travel", 'data-ui="travel" data-target="' + esc(city.id) + '"' + disabled(busy || state.player.cargo > state.player.cargo_limit), "secondary") +
      '</div>').join("");
    return '<details class="map-hotlist"><summary>Hotlist · ' +
      destinations.length + ' discovered destinations</summary>' +
      '<p class="small">Estimated from your current hex; refreshed with map travel data.</p>' +
      '<div class="map-hotlist-rows">' + choices + '</div></details>';
  }

  function renderCaravanDepartures() {
    const state=ctx.getState();
    const departures=state.world_map?.departures || [];
    if (!departures.length || state.player.destination) return "";
    return departures.map(c=>'<div class="map-hotlist-row caravan-departure-row"><span><strong>'+
      esc(c.name)+' · Tier '+esc(c.tier)+'</strong><small>'+
      esc(c.destination)+' · Departs in '+esc(travelTime(c.departure_in))+
      ' · '+esc(c.slots)+' slots'+(c.escort?' · '+esc(c.escort.reward)+'g on delivery':'')+
      '</small></span>'+button("Accept",
      'data-ui="caravan-escort" data-caravan-id="'+esc(c.id)+'"'+
        disabled(!c.escort || isBusy()),"secondary")+'</div>').join("");
  }

  function renderJourneyControls() {
    const state=ctx.getState();
    const pending=ctx.getPending(), escort=state.world_map?.escort;
    const raid = state.world_map?.raid;
    if (raid) {
      const remaining = Math.max(0,raid.join_minute-state.minute);
      const duration = Math.max(1,state.world_map.journey?.duration || remaining);
      return '<section class="journey"><div class="journey-summary">'+
        '<div class="journey-status"><span>'+(raid.phase==="waiting"?"Ambush ready":"Intercepting")+'</span><h3>'+esc(raid.name)+'</h3></div>'+
        '<progress class="meter journey-progress" aria-label="Raid rendezvous progress" value="'+Math.max(0,duration-remaining)+'" max="'+duration+'"></progress>'+
        '<p><span data-journey-remaining>'+esc(travelTime(remaining))+'</span> to attack · '+esc(raid.members)+' raiders</p></div>'+
        '<div class="travel-confirm-actions">'+button("Abandon raid",'data-ui="caravan-raid-abandon"'+disabled(pending),"secondary")+
        (!ctx.getSecureWorldClock()?button("Advance time",'data-ui="advance" data-minutes="'+Math.max(1,remaining)+'"'+disabled(pending),"secondary"):"")+
        '</div></section>';
    }
    if (escort?.phase === "fighting") {
      return '<section class="journey"><div class="journey-summary"><div class="journey-status"><span>'+(state.player.hp <= 0 || state.player.defeated_until != null ? "Incapacitated" : "Defending")+'</span><h3>' +
        esc(escort.name) + '</h3></div></div></section>';
    }
    if (escort && escort.phase !== "reserved") {
      const traveling = escort.phase === "escorting";
      const milestone=traveling?escort.arrival_minute:escort.join_minute;
      const remaining=Math.max(0,milestone-state.minute);
      const duration=traveling?escort.arrival_minute-escort.join_minute:
        Math.max(1,state.world_map.journey?.duration || remaining);
      const incapacitated=state.player.hp <= 0 || state.player.defeated_until != null;
      const label=traveling?(incapacitated?"Escorting · Incapacitated":"Escorting"):escort.phase==="waiting"?"Waiting for":"Intercepting";
      return '<section class="journey"><div class="journey-summary">'+
        '<div class="journey-status"><span>'+label+'</span><h3>'+esc(escort.name)+'</h3></div>'+
        '<progress class="meter journey-progress" aria-label="Escort progress" value="'+
        Math.max(0,duration-remaining)+'" max="'+Math.max(1,duration)+'"></progress>'+
        '<p><span data-journey-remaining>'+esc(travelTime(remaining))+'</span> '+
        (traveling?'to delivery':'to rendezvous')+' · '+esc(escort.reward)+'g on delivery'+
        (traveling?' · '+esc(escort.destination):'')+'</p></div><div class="travel-confirm-actions">'+
        button("Abandon escort",'data-ui="caravan-abandon"'+disabled(pending),"secondary")+
        (!ctx.getSecureWorldClock()?button("Advance time",'data-ui="advance" data-minutes="'+
          Math.max(1,remaining)+'"'+disabled(pending),"secondary"):"")+
        '</div></section>';
    }
    const p = state.player;
    const traveling = Boolean(p.destination);
    const defeated = p.hp <= 0 || p.defeated_until != null;
    const remaining = traveling ? Math.max(1, p.arrival_minute - state.minute) : 0;
    const route = state.world_map?.journey;
    const journey = traveling ?
      '<section class="journey"><div class="journey-summary">' +
      '<div class="journey-status"><span>Traveling to</span> ' +
      '<h3>' + esc(route?.label || "Destination") + '</h3></div>' +
      '<progress class="meter journey-progress" aria-label="Journey progress" value="' + (route?.elapsed || 0) +
      '" max="' + (route?.duration || 1) + '"></progress>' +
      '<p><span data-journey-remaining>' + esc(travelTime(remaining)) + '</span> until arrival.</p></div>' +
      '<div class="travel-confirm-actions">' +
      button("Stop travel", 'data-ui="travel-stop"' + disabled(pending), "secondary") +
      // The deliberately manual-only development / solo journal mode still
      // needs a way to advance time. Live realm and accelerated trips do not.
      ((!ctx.getSecureWorldClock() || ctx.getStoryPreview?.()) ? button("Advance time", 'data-ui="advance" data-minutes="' +
        Math.min(1440, remaining) + '"' + disabled(pending), "secondary") : "") + '</div></section>' :
      defeated ? '<section class="journey"><div class="journey-summary"><h3>Incapacitated</h3></div></section>' :
      route?.paused ? '<section class="journey"><div class="journey-summary">' +
        '<div class="journey-status"><span>Journey paused</span> <h3>' + esc(route.label) + '</h3></div>' +
        '<p>Stopped at your last completed location.</p></div><div class="travel-confirm-actions">' +
        button("Cancel journey", 'data-ui="travel-abandon"' + disabled(pending), "secondary") +
        button("Resume journey", 'data-ui="travel-resume"' +
          disabled(isBusy() || !route.reachable || p.cargo > p.cargo_limit), "gold") +
        '</div></section>' :
      '<section class="journey"><div class="journey-summary"><h3>Ready to travel</h3>' +
        '</div></section>';
    // The controls occupy one permanent toolbar slot in every travel state.
    return traveling || defeated ? journey :
      renderHexConfirmation() || renderTravelConfirmation() || journey;
  }
  function renderWorld() {
    const state=ctx.getState(), p=state.player;
    const departures=renderCaravanDepartures();
    return heading("", "Map", "") + worldMap(renderJourneyControls()) +
      '<details class="map-hotlist caravan-departures"'+(departures?'':' hidden')+'><summary>Caravan contracts</summary>'+
      '<div class="map-hotlist-rows" data-caravan-departures>'+departures+'</div></details>'+

      discoveredCityHotlist() +
      (p.cargo > p.cargo_limit ?
        '<div class="callout"><strong>Travel cargo exceeded</strong>Carrying ' +
        p.cargo + ' of ' + p.cargo_limit +
        ' units; store items in a city before beginning a journey.</div>' : '') +
      '';
  }

  function sellOnlyGoods() {
    const state = ctx.getState();
    const p = state.player;
    const stock = state.quotes.filter(quote =>
      !quote.locally_produced && quote.stock === 0 &&
      (p.inventory[quote.item] || 0) > 0);
    if (!stock.length) return "";
    const rows = stock.map(q => {
      const owned = p.inventory[q.item] || 0;
      const amount = Math.min(owned, q.buy_capacity,
        Math.floor(q.city_gold / q.player_sell_price));
      return '<div class="inventory-row"><span>' + esc(pretty(q.item)) +
        ' · owned ' + owned + ' · ' + q.player_sell_price + 'g each</span>' +
        '<label class="sr" for="qty-' + esc(q.item) + '">Quantity</label>' +
        '<input class="qty" id="qty-' + esc(q.item) +
        '" type="number" min="1" max="20" value="1">' +
        button("Sell", 'data-ui="sell" data-item="' + esc(q.item) + '"' +
        disabled(!amount || isBusy()), "s secondary") + '</div>';
    }).join("");
    return panel("Sell carried imports", "Goods this city does not normally produce", rows);
  }

  function renderMarket() {
    const state = ctx.getState();
    const p = state.player;
    const unavailable = isBusy();
    const localQuotes = state.quotes.filter(quote => quote.locally_produced || quote.stock > 0);
    const cards = localQuotes.map(quote => {
      const owned = p.inventory[quote.item] || 0;
      const maxBuy = Math.min(quote.sell_capacity, Math.floor(p.gold / quote.player_buy_price));
      const maxSell = Math.min(quote.buy_capacity, owned,
        Math.floor(quote.city_gold / quote.player_sell_price));
      return '<div class="market-card"><div class="mini-card-top">' +
        '<h3>' + esc(pretty(quote.item)) + '</h3>' +
        '<span class="inventory-pill">Owned: ' + owned + '</span></div>' +
        '<p class="small m-0">Stock: ' + quote.stock + '</p>' +
        '<div class="prices"><div><small>Buy for</small><strong>' + quote.player_buy_price +
        'g</strong></div><div class="sell"><small>Sell for</small><strong>' +
        quote.player_sell_price + 'g</strong></div></div>' +
        '<div class="trade-actions">' +
        '<label class="sr" for="qty-' + esc(quote.item) + '">Quantity</label>' +
        '<input class="qty" id="qty-' + esc(quote.item) +
        '" type="number" min="1" max="20" value="1" inputmode="numeric">' +
        button("Buy", 'data-ui="buy" data-item="' + esc(quote.item) + '"' +
          disabled(unavailable || !maxBuy), "secondary") +
        button("Sell", 'data-ui="sell" data-item="' + esc(quote.item) + '"' +
          disabled(unavailable || !maxSell), "") +
        '</div><p class="small m-0">Available: ' +
        quote.sell_capacity + '</p></div>';
    }).join("");
    return heading("", "Market", "") +
      '<div class="market-grid">' +
      (cards || '<p class="empty">No goods are stocked here yet. Sell locally acquired ' +
      'materials to the merchants to seed the marketplace.</p>') + '</div>' +
      '<div class="mt-13">' + sellOnlyGoods() + '</div>';
  }

  // Visual 100/100 means the SERVER's practice ceiling for that tier,
  // not the earlier eligibility threshold for the next unlock.
  const tierThresholds = [0, 80, 180, 420, 1000];
  function masteryTrack(xp) {
    const idx = tierThresholds.findIndex((limit, i) =>
      i < tierThresholds.length - 1 && xp < tierThresholds[i + 1]);
    const tier = idx < 0 ? 4 : idx + 1;
    const floor = tierThresholds[tier - 1];
    const ceiling = tierThresholds[tier];
    const rank = Math.min(100, Math.floor((xp - floor) / (ceiling - floor) * 100));
    return { tier, rank, floor, ceiling };
  }
  const practiceScenes = {
    restoration: {
      setting: "In the church infirmary, you place your hands above a patient's bandaged arm and guide a thread of warmth into the wounded flesh.",
      success: "The ache softens under your touch. An attending healer nods and quietly asks you to return for further study.",
      failure: "The warmth disperses before it settles. The healer shows you where your focus faltered.",
    },
    divination: {
      setting: "You lay a handful of old coins beneath a candle and search their shifting shadows for a pattern.",
      success: "For one clear instant, the pattern holds. You record what you saw before it fades.",
      failure: "The shadows scatter into unrelated shapes. You mark the mistake and try to understand it.",
    },
    enchantment: {
      setting: "At a workbench, you carefully trace a rune into a fragment of iron, testing whether the line will hold a spell.",
      success: "The rune catches a steady light. Your tutor examines the finished mark with approval.",
      failure: "The mark flickers and fades. You reshape the line and note how the metal resisted.",
    },
    warding: {
      setting: "You stand inside a chalk circle and attempt to weave a thin protective veil across its boundary.",
      success: "The air grows firm as glass. For a moment, the ward withstands your tutor's test.",
      failure: "The veil parts under the slightest touch. You study the weak point before resetting the circle.",
    },
    elemental: {
      setting: "Beside a forge, you draw a measured breath and coax a spark to dance across your palms without burning your skin.",
      success: "The spark rises into a controlled flame. The smith watches its shape before returning to his work.",
      failure: "The spark flares too quickly and dies. You learn again the difference between power and control.",
    },
    alchemy: {
      setting: "Over a narrow brass burner, you measure crushed herbs into a clear flask and wait for the mixture to change.",
      success: "The liquid settles into the expected hue. You carefully label the preparation for your records.",
      failure: "An unexpected precipitate forms. You empty the flask and write down the failed proportion.",
    },
  };
  function practiceStory(outcome) {
    const state = ctx.getState();
    const node = state.magic_nodes.find(x => x.node_id === outcome.nodeId);
    const schoolName = node ? node.school : outcome.nodeId.split(".")[0];
    const scene = practiceScenes[schoolName] || practiceScenes.divination;
    return '<section class="practice-report" role="status" aria-live="polite">' +
      '<div class="section-kicker">Latest practice · ' + esc(pretty(schoolName)) + '</div>' +
      '<h3>' + esc(node ? node.title : pretty(outcome.nodeId.split(".").pop())) +
      (outcome.success ? ' · Success' : ' · Unsuccessful attempt') + '</h3>' +
      '<p>' + esc(scene.setting + ' ' + (outcome.success ? scene.success : scene.failure)) +
      '</p></section>';
  }

  const schoolIcons = {
    restoration: "✚", divination: "☽", enchantment: "ᚱ",
    warding: "⛨", elemental: "✹", alchemy: "⚗",
  };
  const schoolDescriptions = {
    restoration: "Restoration channels life-giving energy to mend wounds and ease suffering. Skilled healers can return battered adventurers to the road.",
    divination: "Divination studies hidden patterns and possible futures. Its practitioners uncover useful knowledge and eventually improve their journeys.",
    enchantment: "Enchantment binds magical runes to everyday objects. As your skill deepens, you can repair and strengthen the equipment you carry.",
    warding: "Warding shapes protective barriers against danger. Master the art to prepare defenses before a difficult encounter.",
    elemental: "Elemental magic harnesses the forces of fire and matter. Learn to shape energy and turn raw materials into useful resources.",
    alchemy: "Alchemy blends herbs, reagents, and magical techniques into useful preparations. Experienced alchemists can brew remedies from gathered ingredients.",
  };
  function spellRow(node, p) {
    const state = ctx.getState();
    const mastered = Boolean(node.mastered);
    const trainingBlocked = isBusy() || Boolean(state.world_map?.in_wilderness);
    // Training is limited by the character's stamina and the server's mastery
    // rules, never by a separate waiting timer.
    const status = node.unlocked ? (
      mastered ? (node.active ? "Learned · Castable" : "Learned · Attunement required") :
      !node.active ? "Attunement required" : "Studying · Learn at 100/100") :
      node.eligible ? "Ready to study" : "Requires earlier spell";
    let control;
    if (node.castable && mastered && (p.destination || state.world_map?.in_wilderness)) {
      control = button("Cast · " + node.mana_cost + " mana",
        'data-ui="field-cast" data-node="' + esc(node.node_id) + '"' +
        disabled(isPersonalBusy() || p.mana < node.mana_cost), "secondary");
    } else if (node.unlocked) {
      control = button(mastered ? "Mastered" : "Practice · " + node.practice_stamina_cost + " stamina",
        'data-ui="practice" data-node="' + esc(node.node_id) + '"' +
        disabled(!node.can_practice || trainingBlocked || p.stamina < node.practice_stamina_cost),
        mastered ? "ghost" : "secondary");
    } else {
      control = button(node.eligible ?
        "Begin study" : "Locked",
        'data-ui="unlock" data-node="' + esc(node.node_id) + '"' +
        disabled(!node.eligible || trainingBlocked), node.eligible ? "gold" : "ghost");
    }
    return '<div class="spell-row ' + (mastered ? 'is-learned' : node.unlocked ? 'is-studying' : 'is-locked') +
      '"><span class="spell-symbol" aria-hidden="true">' +
      (node.unlocked ? "✧" : "◇") + '</span><div class="spell-description">' +
      '<h4>' + esc(node.title) + '</h4>' +
      '<p class="spell-summary">' + esc(node.description || '') + '</p>' +
      '<div class="spell-meta"><span class="' +
      (mastered ? "spell-status learned" : "spell-status") + '">' +
      esc(status) + '</span></div>' +
      '</div><div class="spell-action">' + control + '</div></div>';
  }
  function renderMagic() {
    const state = ctx.getState();
    const selectedAttunements = ctx.getSelectedAttunements();
    const latestPractice = ctx.getLatestPractice();
    let school = ctx.getSchool();
    const p = state.player;
    if (!state.magic_schools.includes(school)) {
      school = state.magic_schools[0];
      ctx.setSchool(school);
    }
    const all = state.magic_nodes;
    const nodes = all.filter(n => n.school === school);
    const schoolXp = p.school_xp[school] || 0;
    const mastery = masteryTrack(schoolXp);
    const schools = state.magic_schools.map(name => {
      const xp = p.school_xp[name] || 0;
      const track = masteryTrack(xp);
      const learned = all.filter(n => n.school === name && n.unlocked && n.mastered).length;
      return '<button type="button" data-school="' + esc(name) +
        '" class="school-tile ' + (name === school ? 'selected' : '') +
        '" aria-pressed="' + (name === school) + '">' +
        '<div class="school-tile-heading"><span class="school-glyph" aria-hidden="true">' +
        (schoolIcons[name] || '✧') + '</span><strong>' + esc(pretty(name)) +
        '</strong></div><div class="school-tile-metrics"><span>Tier ' +
        track.tier + ' · ' + learned + '/6 spells</span><strong>' +
        track.rank + '/100</strong></div>' +
        progress(track.rank, 100) + '</button>';
    }).join('');
    const specialist = all.filter(n => n.tier === 3 && n.unlocked && (p.school_xp[n.school] || 0) >= tierThresholds[2]);
    const attune = specialist.length ? specialist.map(n =>
      '<label class="attune-option"><input type="checkbox" data-attune="' +
      esc(n.node_id) + '"' + (selectedAttunements.has(n.node_id) ? " checked" : "") +
      '><span>' + esc(n.title) + ' <small>' + esc(pretty(n.school)) +
      '</small></span></label>').join('') :
      '<p class="small">Tier III branches appear here once you begin studying them.</p>';
    const specializations = '<div class="magic-specialization">' +
      panel("Specializations", "",
        '<div class="mini-card-top"><span>Active paths</span><strong>' +
        p.attuned_paths.length + ' / 2</strong></div>' +
        attune + button("Apply", 'data-ui="apply-attune"' +
          disabled(isBusy() || state.world_map?.in_wilderness || !specialist.length), "full secondary") +
        '<p class="small mt-13">Changing paths has a 6-hour in-game cooldown.</p>') + '</div>';
    const tiers = [1,2,3,4].filter(tier => tier === 1 || schoolXp >= tierThresholds[tier-1]).map(tier => {
      const floor = tierThresholds[tier - 1], ceiling = tierThresholds[tier];
      const rank = Math.min(100, Math.max(0,
        Math.floor((schoolXp - floor) / (ceiling - floor) * 100)));
      const tierNodes = nodes.filter(n => n.tier === tier &&
        (tier === 1 || n.prerequisites.every(id => all.some(pre =>
          pre.node_id === id && pre.unlocked && pre.mastered))));
      if (!tierNodes.length) return "";
      return '<section class="spell-tier-block"><div class="spell-tier-heading">' +
        '<span class="tier-index">Tier ' + tier + '</span>' +
        '<span>' + (tier === 1 ? 'Foundations' : tier === 2 ?
          'Discipline' : tier === 3 ? 'Specialization' : 'Mastery') + '</span>' +
        '<div class="tier-inline-meter">' + progress(rank, 100) +
        '</div><strong>' + (schoolXp >= ceiling ? 100 : rank) +
        '/100</strong></div><div class="spell-rows">' +
        tierNodes.map(n => spellRow(n, p)).join('') +
        '</div>' + (tier === 3 ? specializations : '') + '</section>';
    }).join('');
    return heading("", "Magic", "") +
      '<div class="school-overview" aria-label="Magic schools">' + schools + '</div>' +
      '<div class="magic-context"><strong>' + esc(pretty(school)) + '</strong></div>' +
      '<p class="magic-school-description">' +
      esc(schoolDescriptions[school] || "") + '</p>' +
      '<div class="magic-layout"><section class="magic-progression" ' +
      'aria-label="Spell progression">' + tiers + '</section>' +
      '<aside class="magic-practice">' +
      (latestPractice ? practiceStory(latestPractice) :
        '<section class="practice-report"><div class="section-kicker">Latest practice</div>' +
        '<p>Practice a spell to see the result here.</p></section>') +
      '</aside></div>';
  }

  function renderHome() {
    const state = ctx.getState();
    const p = state.player, h = state.housing, rest = p.rested || {};
    const inCity = !isBusy() && !state.world_map?.in_wilderness;
    const atHome = h.city && h.city === p.city && inCity;
    const ownedIdx = h.tier ? state.homes.findIndex(x => x.id === h.tier) : -1;
    const current = state.homes[ownedIdx];
    const slots = h.facility_slots || 0, used = h.facilities.length;
    const homes = state.homes.map((home, i) => {
      const cost = ownedIdx < 0 ? home.price : home.price - h.trade_in;
      const same = ownedIdx === i && h.city === p.city;
      const can = inCity && !same && i >= ownedIdx && p.gold >= cost;
      return '<div class="mini-card ' + (ownedIdx === i ? "active" : "") + '">' +
        '<div class="mini-card-top"><div class="mini-card-title">' + esc(home.name) +
        '</div><span class="amount">' + home.facility_slots + ' slot' + (home.facility_slots === 1 ? '' : 's') + '</span></div>' +
        '<div class="small">' + money(home.price) + ' · Rested +' + home.rested_bonus_pct + '% · ' + home.rested_effort + ' efforts</div>' +
        button(same ? "Owned" : ownedIdx > i ? "Lower tier" :
          (ownedIdx === -1 ? "Buy · " : "Replace · ") + money(cost),
          'data-ui="' + (ownedIdx === -1 ? "buy-home" : "upgrade-home") +
          '" data-tier="' + esc(home.id) + '"' + disabled(!can),
          "full " + (same ? "secondary" : "")) + '</div>';
    }).join("");
    const facilities = state.facilities.filter(f => f.min_home_tier <= ownedIdx + 1).map(f => {
      const built = h.facilities.includes(f.id);
      const materials = Object.entries(f.materials || {});
      const enough = materials.every(([item,n]) => (p.inventory[item] || 0) >= n);
      return '<div class="mini-card"><div class="mini-card-top"><div class="mini-card-title">' +
        esc(f.name) + '</div><span class="price">' + (built ? "Built" : money(f.price)) + '</span></div>' +
        '<p class="small">' + esc(f.description) + '</p>' +
        (built ? '' : '<div class="small">' + materials.map(([item,n]) =>
          '<span class="' + ((p.inventory[item] || 0) >= n ? '' : 'muted') + '">' + esc(pretty(item)) + ' ' + (p.inventory[item] || 0) + '/' + n + '</span>').join(' · ') + '</div>') +
        button(built ? "Built" : used >= slots ? "No free slots" : "Build facility",
          'data-ui="build-facility" data-facility="' + esc(f.id) + '"' +
          disabled(built || !atHome || used >= slots || !enough || p.gold < f.price), "full secondary") + '</div>';
    }).join("");
    const vehicles = state.vehicles.filter(v => h.vehicles.includes(v.id) || h.facilities.includes(v.facility)).map(v => {
      const owns = h.vehicles.includes(v.id), active = h.active_vehicle === v.id;
      const supported = h.facilities.includes(v.facility);
      return '<div class="mini-card"><div class="mini-card-top"><div class="mini-card-title">' +
        esc(v.name) + '</div><span class="price">' + (owns ? 'Owned' : money(v.price)) + '</span></div>' +
        '<p class="small m-0">Roads: ' + v.road_time_percent +
        '% of walking time · ' + v.travel_cargo_limit +
        ' cargo units · Requires ' + esc(pretty(v.facility)) + '</p>' +
        (owns ? button(active ? "Park vehicle" : supported ? "Use vehicle" : "Facility needed",
          'data-ui="select-vehicle" data-vehicle="' +
          (active ? "" : esc(v.id)) + '"' + disabled(!atHome || !supported),
          "full " + (active ? "secondary" : "")) :
          button("Buy " + v.name, 'data-ui="buy-vehicle" data-vehicle="' +
            esc(v.id) + '"' + disabled(!atHome || !supported || p.gold < v.price), "full secondary")) + '</div>';
    }).join("");
    const restText = rest.bonus_pct ? esc(rest.status) + ' · +' + rest.bonus_pct + '% training · ' +
      rest.effort_remaining + ' efforts remaining · ' + esc(dur(rest.remaining_minutes)) + ' until expiration' : 'Unrested';
    return heading("", "Property", "") +
      (current ? '<div class="home-banner mb-20">' +
        '<small>' + esc(current.name) + ' · ' + esc(pretty(h.city)) + '</small>' +
        '<h3>' + esc(h.name || current.name) + '</h3>' +
        '<p>' + used + ' of ' + slots + ' facility slots used · Trade-in ' + money(h.trade_in) + '</p>' +
        '<div class="small" data-property-rest-banner>' + restText + '</div>' +
        (atHome ? '<div class="mt-13"><input id="property-name" maxlength="40" value="' + esc(h.name || '') + '" placeholder="Name your property">' +
          button("Save name", 'data-ui="home-rename"', 'secondary') + '</div>' : '') +
        '</div>' : '') +
      '<div class="stack">' +
      panel("Rest", "", '<div data-property-rest><p>' + restText + '</p>' +
        '<p class="small">Rest at home for free, or rent a room at the tavern. Rested efforts increase attribute training, spell practice and career XP for up to 24 game hours. One effort per 5 stamina of training, spell practice or career award. No penalty when unrested.</p>' +
        (rest.cooldown_remaining ? '<p class="small">Rest available in ' + esc(dur(rest.cooldown_remaining)) + '.</p>' : '') +
        (rest.recovery_remaining ? '<p class="small">Double recovery: ' + esc(dur(rest.recovery_remaining)) + ' remaining.</p>' : '') +
        (rest.health_recovery_remaining > rest.recovery_remaining ? '<p class="small">Double health recovery: ' + esc(dur(rest.health_recovery_remaining)) + ' remaining.</p>' : '') +
        (rest.mana_recovery_remaining > rest.recovery_remaining ? '<p class="small">Double mana recovery: ' + esc(dur(rest.mana_recovery_remaining)) + ' remaining.</p>' : '') +
        (current ? button("Rest at home", 'data-ui="home-rest"' + disabled(!atHome || !!rest.cooldown_remaining), "secondary") : '<p class="small">Rent a tavern room to become Rested.</p>') + '</div>') +
      (current ? panel("Facilities", "Permanent improvements. One slot each; construction uses carried supplies.",
        '<div class="card-grid">' + facilities + '</div>') : '') +
      (vehicles ? panel("Vehicles", "Vehicles remain yours when you move, but require their facility to use.",
        '<div class="card-grid">' + vehicles + '</div>') : '') +
      panel("Property market", "Replacing a home returns half its purchase value. All built facilities are lost.",
        '<div class="house-tiers">' + homes + '</div>') +
      '</div>';
  }


  return { renderMapSurvey: () => worldMap(null, true), renderWorld, renderTravelConfirmation, renderHexConfirmation, renderCaravanMarkers, renderCaravanInspector, renderCaravanDepartures, renderJourneyControls,
    renderMarket, renderMagic, renderHome };
}

import {CITY_LAYOUTS} from "./city-layouts.mjs";
import {renderCitySvg} from "./city-renderer.mjs";
/* Editable vector city plan. Coordinates and building types are independent
 * of the drawing primitives. Existing service IDs remain the navigation API. */
export const CITY_BUILDINGS = {
  church:               {x:156,y:145,kind:"church"},
  training:             {x:356,y:145,kind:"academy"},
  cityhall:             {x:564,y:145,kind:"hall"},
  companies:            {x:782,y:145,kind:"workshop"},
  tavern:               {x:156,y:280,kind:"house"},
  market:               {x:356,y:280,kind:"market"},
  bounties:             {x:564,y:280,kind:"board"},
  job:                  {x:782,y:280,kind:"workshop"},
  armory:               {x:156,y:408,kind:"forge"},
  mercenary:            {x:356,y:408,kind:"barracks"},
  "training-yard":      {x:564,y:408,kind:"yard"},
  track:                {x:782,y:408,kind:"track"},
  "caravan-contracts":  {x:356,y:530,kind:"stable"},
  harbor:               {x:782,y:530,kind:"dock"},
};
const WALL = "M70 530 L55 180 Q55 95 125 75 L250 50 675 50 795 77 Q858 84 880 150 L896 515 820 582 538 604 410 604 144 582 Z";
const TOWERS = [[70,530],[55,180],[125,75],[250,50],[675,50],[795,77],[880,150],[896,515],[820,582],[538,604],[410,604],[144,582]];
const ROADS = [
  "M476 605 L476 78","M76 215 L875 215","M78 344 L880 344",
  "M95 478 L875 478","M252 68 L252 573","M674 65 L674 575",
];

export function isAtCity(state) {
  if (!state?.started || state.player?.destination || !state.player?.city) return false;
  return state.wilderness !== undefined ? !state.wilderness : !state.world_map?.in_wilderness;
}

export function mappedLocation(state) {
  if (isAtCity(state)) return CITY_LAYOUTS[state.player.city] || null;
  if (!state?.started || state.player?.destination) return null;
  const village=state.wilderness?.village;
  const layout=village && CITY_LAYOUTS[village.id];
  return layout?.kind==="village" ? layout : null;
}

// Arrival events are server-tagged and scoped to the current adventurer. A
// wilderness arrival or departure cannot reuse an unrelated previous gate.
export function pendingCityArrival(state, acknowledged) {
  if (!isAtCity(state)) return null;
  const event = (state.events || []).find(e => ["arrived","hex_arrived","travel_stopped","travel_started"].includes(e.kind));
  if (!event || event.arrival_city !== state.player.city) return null;
  const key = event.id + ":" + event.arrival_city + ":" + event.minute;
  return acknowledged === key ? null : {key,city:event.arrival_city,name:event.arrival_city_name ||
    (state.cities || []).find(c=>c.id===event.arrival_city)?.name || event.arrival_city};
}

const roof = (x,y,w,h,fill="#9a4832") =>
  '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="2" fill="'+fill+'" stroke="#5d4533" stroke-width="1.7"/>'+
  '<path d="M'+(x+4)+' '+(y+h/2)+'H'+(x+w-4)+'" stroke="#512f27" stroke-width="1.1" opacity=".66"/>'+
  '<path d="M'+(x+3)+' '+(y+3)+'L'+(x+w-3)+' '+(y+3)+'" stroke="#f5c18d" stroke-width="1.3" opacity=".38"/>';
const stone = (x,y,w,h) =>
  '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="2" fill="#d0b58a" stroke="#6b563b" stroke-width="1.5"/>';
const tree = (x,y,r=8) => '<g transform="translate('+x+' '+y+')"><circle r="'+(r+2)+'" fill="#3e543a" opacity=".3"/><circle cx="-2" cy="-2" r="'+r+'" fill="#6c8051" stroke="#46583b"/><circle cx="-4" cy="-4" r="'+r*.45+'" fill="#a1a56c" opacity=".7"/></g>';
const yard = (x,y,w,h) => '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="4" fill="#c9a871" stroke="#97774c" stroke-width="2"/>';

function building(kind) {
  switch(kind) {
    case "church":
      return stone(-29,-25,58,49)+roof(-20,-27,40,52,"#71818a")+
        stone(-13,-36,26,22)+'<path d="M-15 -36L0 -49 15 -36Z" fill="#5d6d78" stroke="#3d4b56"/><path d="M0 -46V-36M-5 -41H5" stroke="#ead6a5" stroke-width="2"/>';
    case "academy":
      return yard(-51,-29,102,58)+roof(-48,-30,96,19,"#8b6251")+
        roof(-49,-9,20,37,"#8b6251")+roof(29,-9,20,37,"#8b6251")+
        '<rect x="-23" y="-7" width="46" height="28" fill="#81905a" stroke="#7c7951"/>';
    case "hall":
      return stone(-48,-25,96,49)+roof(-47,-27,94,27,"#897159")+
        '<rect x="-24" y="-2" width="48" height="25" fill="#e0c69a" stroke="#7f6947"/><path d="M-25 -2L0 -20 25 -2Z" fill="#937148" stroke="#674d31"/><path d="M-16 3V21M0 3V21M16 3V21" stroke="#8c7148" stroke-width="4"/>';
    case "market":
      return yard(-53,-30,106,60)+[-35,0,35].map((x,i)=>'<g transform="translate('+x+' -8)"><rect x="-13" y="-13" width="26" height="28" rx="2" fill="'+["#963e30","#56758a","#a58039"][i]+'" stroke="#705333"/><path d="M-5 -13V15M5 -13V15" stroke="#f7e0af" stroke-width="5" opacity=".8"/></g>').join("")+
        '<circle cy="20" r="6" fill="#789397" stroke="#687057"/>';
    case "board":
      return roof(-51,-24,39,47,"#8c4f37")+yard(-4,-25,55,50)+
        '<path d="M5 -22V24M42 -22V24" stroke="#5d3d28" stroke-width="5"/><rect x="1" y="-22" width="46" height="31" rx="2" fill="#775033" stroke="#4e3729"/><path d="M8 -17H39V4H8Z" fill="#e9d19a"/><path d="M12 -11H34M13 -5H29" stroke="#8e7651"/><circle cx="23" cy="-16" r="2" fill="#5b4232"/>';
    case "forge":
      return roof(-46,-25,58,49,"#6f6a62")+stone(16,-21,29,42)+
        '<rect x="23" y="-29" width="13" height="14" fill="#664b3e" stroke="#4c4336"/><path d="M29 -33Q35 -43 28 -47" fill="none" stroke="#887e68" stroke-width="5" opacity=".55"/>';
    case "yard":
      return yard(-51,-30,102,60)+[[-32,-13],[0,-13],[32,-13]].map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="8" fill="#e5cd91" stroke="#8e5536" stroke-width="2"/><circle cx="'+x+'" cy="'+y+'" r="3" fill="#8e5536"/>').join("")+
        '<path d="M-43 20H43M-43 20V9M43 20V9" stroke="#79603d" stroke-width="2"/>';
    case "track":
      return '<ellipse rx="58" ry="32" fill="#b88f5b" stroke="#815c38" stroke-width="2"/><ellipse rx="43" ry="20" fill="#8b9863" stroke="#e1c496" stroke-width="2"/><path d="M-54 0H-43M43 0H54" stroke="#f1d9b0" stroke-width="3"/>';
    case "barracks":
      return roof(-50,-27,100,23,"#875343")+roof(-50,6,100,23,"#875343")+
        '<path d="M-6 -5H6L4 6H-4Z" fill="#bc9d57" stroke="#65503b"/>';
    case "stable":
      return roof(-51,-25,51,48,"#946748")+yard(4,-25,47,48)+
        '<path d="M8 -16H46M8 0H46M8 16H46" stroke="#8e704a" stroke-width="2"/>';
    case "dock":
      return '<rect x="-53" y="-30" width="106" height="60" rx="6" fill="#789a9a" stroke="#547876"/><path d="M-48 -16H30V-5H-48ZM-48 10H38V21H-48Z" fill="#a68556" stroke="#6c573b"/><path d="M9 -26L19 -14 9 -6 -1 -14ZM28 0L38 10 28 19 18 10Z" fill="#e5c896" stroke="#6e5038"/>';
    case "workshop":
      return roof(-49,-23,63,47,"#a56644")+roof(19,-18,30,40,"#7f7663")+
        '<rect x="22" y="10" width="22" height="10" fill="#d3ba85" stroke="#7a6345"/>';
    default:
      return roof(-38,-26,76,52,"#a05b3b")+roof(39,-10,16,36,"#826748")+
        '<rect x="-9" y="18" width="18" height="10" rx="1" fill="#694a31"/>';
  }
}

function cityMap(services, esc, locked, cityName) {
  const available = new Map(services.map(s=>[s.id,s]));
  const lots = Object.entries(CITY_BUILDINGS).map(([id,lot]) => {
    const service = available.get(id);
    if (!service) return '<g transform="translate('+lot.x+' '+lot.y+')" opacity=".72">'+roof(-26,-18,52,35,"#9a7856")+'</g>';
    const attrs = locked ? ' aria-disabled="true"' : ' role="button" tabindex="0" data-tab="'+esc(id)+'" data-city-service="'+esc(id)+'"';
    return '<g class="city-map-service" transform="translate('+lot.x+' '+lot.y+')"'+attrs+
      ' aria-label="'+esc(service.title)+'"><title>'+esc(service.title)+'</title>'+
      '<rect class="city-service-hit" x="-77" y="-48" width="154" height="100" rx="9" fill="transparent"/>'+
      '<g pointer-events="none">'+building(lot.kind)+'</g>'+
      '<rect class="city-map-label" x="-74" y="35" width="148" height="24" rx="4"/>'+
      '<text x="0" y="51" text-anchor="middle" pointer-events="none">'+esc(service.title)+'</text></g>';
  }).join("");
  const homes = [[102,101],[216,96],[299,94],[426,89],[521,89],[614,91],[725,100],[842,102],
    [100,232],[211,232],[298,233],[416,233],[523,233],[619,233],[727,233],[842,233],
    [99,363],[208,363],[298,363],[416,363],[523,363],[619,363],[727,363],[842,363],
    [150,530],[220,533],[550,531],[610,526],[840,556]].map(([x,y],i)=>
      '<g transform="translate('+x+' '+y+')" opacity=".82">'+roof(-10,-9,20,18,["#a27756","#996449","#8c765c"][i%3])+'</g>').join("");
  const gardens = [[95,155],[212,153],[299,154],[419,154],[514,152],[621,151],[727,155],[844,155],
    [96,290],[218,289],[299,290],[417,290],[522,289],[621,290],[727,290],[848,290],
    [98,421],[215,421],[299,421],[418,421],[522,421],[621,421],[725,421],[846,421],
    [116,551],[179,551],[535,540],[609,552],[715,542],[849,543]].map(([x,y])=>tree(x,y,6)).join("");
  const roads = ROADS.map(d=>'<path d="'+d+'" fill="none" stroke="#987e53" stroke-width="27" opacity=".58"/><path d="'+d+'" fill="none" stroke="#e4cda0" stroke-width="21" stroke-linecap="round"/>').join("");
  return '<div class="city-map-scroll"><svg class="city-plan" viewBox="0 0 952 654" role="group" aria-label="Interactive map of '+esc(cityName)+'" xmlns="http://www.w3.org/2000/svg">'+
    '<defs><pattern id="city-ground" width="21" height="21" patternUnits="userSpaceOnUse"><rect width="21" height="21" fill="#a6ad78"/><path d="M3 8l2-3m12 9l-3 2" stroke="#7f8d5d" stroke-width=".8" opacity=".48"/></pattern>'+
    '<pattern id="city-cobbles" width="12" height="9" patternUnits="userSpaceOnUse"><rect width="12" height="9" fill="#d8c395"/><path d="M0 4.5h12M6 0v4.5M2 4.5V9" stroke="#bca77c" stroke-width=".6"/></pattern></defs>'+
    '<rect x="0" y="0" width="952" height="654" fill="url(#city-ground)"/>'+
    '<path d="M476 654V609" stroke="#8e7954" stroke-width="37"/><path d="M476 654V609" stroke="#e2cda4" stroke-width="28"/>'+
    '<path d="'+WALL+'" fill="#c9bc88" stroke="#6b654a" stroke-width="24" stroke-linejoin="round"/>'+
    '<path d="'+WALL+'" fill="none" stroke="#b9ad88" stroke-width="15" stroke-linejoin="round"/>'+
    '<path d="'+WALL+'" fill="none" stroke="#776b51" stroke-width="2" stroke-dasharray="9 6"/>'+
    '<g class="city-plan-roads">'+roads+'</g>'+
    '<g aria-hidden="true">'+homes+gardens+'</g>'+
    '<g class="city-plan-walls">'+TOWERS.map(([x,y])=>'<g transform="translate('+x+' '+y+')"><circle r="16" fill="#8c8064" stroke="#504a39" stroke-width="2"/><circle r="10" fill="#d2c4a0" stroke="#96876c"/><path d="M-11 0H11M0 -11V11" stroke="#9b8c6d"/></g>').join("")+
    '<rect x="443" y="591" width="66" height="26" fill="#d9bf91"/><path d="M443 591V617M509 591V617" stroke="#6c5b43" stroke-width="5"/>'+
    '<rect x="437" y="587" width="15" height="34" fill="#a99a77" stroke="#5d533d"/><rect x="500" y="587" width="15" height="34" fill="#a99a77" stroke="#5d533d"/>'+
    '<text x="476" y="642" text-anchor="middle" class="city-map-gate">CITY GATES</text></g>'+
    lots+'<g transform="translate(916 39)" aria-hidden="true"><path d="M0 -18L7 7 0 3 -7 7Z" fill="#796141" stroke="#4d432e"/><text y="-22" text-anchor="middle" class="city-map-gate">N</text></g></svg></div>';
}

// Authored cities use the oblique renderer; the original plan remains a
// placeholder for cities awaiting their own geography and layout.
const authoredMaps = new Map();
function authoredCityMap(layout, services, locked) {
  const key=JSON.stringify([layout.id,locked,services.map(s=>[s.id,s.title])]);
  if(!authoredMaps.has(key)){
    if(authoredMaps.size>=16)authoredMaps.delete(authoredMaps.keys().next().value);
    authoredMaps.set(key,renderCitySvg(layout,{services,locked}));
  }
  return '<div class="city-map-scroll">'+authoredMaps.get(key)+'</div>';
}

export function renderCityOverview({state, cityServices, personalServices, esc, heading, panel, navGlyph, locked}) {
  const layout=mappedLocation(state);
  const cityHere=isAtCity(state);
  if (!cityHere && !layout) return heading("", "Location overview", "") + panel("Outside the city","","");
  const city = (state.cities || []).find(c=>c.id===state.player.city);
  const name = layout?.name || city?.name || state.player.city;
  const list = links => '<div class="city-service-grid">'+links.map(entry=>
    '<button type="button" class="city-service-link" data-tab="'+esc(entry.id)+'"'+(locked?' disabled':'')+'>'+
    '<span class="city-service-icon" aria-hidden="true">'+navGlyph(entry)+'</span><span>'+esc(entry.title)+'</span></button>').join("")+'</div>';
  const illustration=layout?authoredCityMap(layout,cityServices,locked):cityMap(cityServices,esc,locked,name);
  return heading("",name,"")+
    '<section class="panel city-plan-panel">'+illustration+'</section>'+
    panel(cityHere?"City Services":"Location Services","",list(cityServices))+
    panel("Adventurer Services","",list(personalServices));
}

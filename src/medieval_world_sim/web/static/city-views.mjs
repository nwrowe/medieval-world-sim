/* City services: contracts, guilds, merits, schooling, and social venues.
 * Renders read-only server projections; commands remain with app.js handlers.
 */
export function trainingFeedback(result) {
  return "You trained " + result.stamina.toLocaleString() + " stamina and gained " +
    result.gain.toLocaleString() + " " + result.attribute + ".";
}

export function meadFeedback(result) {
  return "You downed a glass of mead. +" + result.stamina_gained +
    " Stamina · −" + result.health_lost + " Life.";
}

export const RACE_COLORS = ["#f3c35c","#9ec8de","#b8a4db","#cf8b77","#a2bd83","#ddd4bf"];
export const raceField = race => [...(race?.standings || [])].sort((a,b) => a.id === "player" ? -1 : b.id === "player" ? 1 : a.id.localeCompare(b.id));

// All lanes travel the same physical distance, but visible positions must
// be projected onto a common unwrapped inner-rail station (including laps).
export function raceGeometry(race) {
  if(!race?.furlongs || !race.oval_furlongs || !race.straight_fraction) return null;
  const circumference=race.oval_furlongs*201.168, distance=race.furlongs*201.168;
  const straight=circumference*race.straight_fraction/2, radius=(circumference-2*straight)/(2*Math.PI);
  const laneWidth=3, outer=radius+laneWidth*6.5, scale=540/(straight+2*outer);
  const width=600,height=2*outer*scale+48,cx=width/2,cy=height/2;
  const left=cx-straight*scale/2,right=cx+straight*scale/2;
  const finish=Math.min(straight,race.stretch_m||straight*.75);
  const laneRadius=lane=>radius+lane*laneWidth;
  const laneLength=r=>2*straight+2*Math.PI*r;
  function point(d,r) {
    const turn=Math.PI*r,len=laneLength(r);
    d=((d%len)+len)%len;
    if(d<straight) return [right-d*scale,cy+r*scale];
    d-=straight;
    if(d<turn) {const t=d/r;return [left-r*scale*Math.sin(t),cy+r*scale*Math.cos(t)];}
    d-=turn;
    if(d<straight) return [left+d*scale,cy-r*scale];
    const t=(d-straight)/r;return [right+r*scale*Math.sin(t),cy-r*scale*Math.cos(t)];
  }
  function station(lane,progress) {
    const r=laneRadius(lane), len=laneLength(r), turn=Math.PI*r;
    const raw=finish-distance+distance*progress;
    const lap=Math.floor(raw/len);
    let d=raw-lap*len, base=lap*circumference;
    if(d<straight) return base+d;
    d-=straight; base+=straight;
    if(d<turn) return base+d*radius/r;
    d-=turn; base+=Math.PI*radius;
    if(d<straight) return base+d;
    d-=straight; base+=straight;
    return base+d*radius/r;
  }
  const position=(lane,progress)=>point(finish-distance+distance*progress,laneRadius(lane));
  return {circumference,distance,straight,radius,laneWidth,outer,scale,width,height,cx,cy,left,right,finish,laneRadius,laneLength,point,position,station};
}
const racePinScale = id => id==="player" ? 1.12 : .8;

export function raceFrame(race, elapsed) {
  const geometry=raceGeometry(race);
  return raceField(race).map((entry, lane) => {
    let remaining = Math.max(0, elapsed), completed = 0;
    for (const split of entry.splits_ms) {
      if (remaining >= split) { completed++; remaining -= split; }
      else { completed += remaining / split; break; }
    }
    const progress = Math.min(1, completed / entry.splits_ms.length);
    return {...entry, lane, progress, station:geometry?geometry.station(lane,progress):progress, finished: elapsed >= entry.time_ms};
  }).sort((a,b) => {
    if(a.finished && b.finished) return a.time_ms-b.time_ms || a.lane-b.lane;
    if(a.finished !== b.finished) return a.finished ? -1 : 1;
    return b.station-a.station || a.lane-b.lane;
  });
}
export function raceCompletionMessage(race) {
  const place=race.placing;
  const suffix=place%100>=11&&place%100<=13?"th":({1:"st",2:"nd",3:"rd"}[place%10]||"th");
  return "You completed the "+race.name+" race and finished "+place+suffix+" of "+race.standings.length+".";
}
const raceTimeText = entry => entry.finished ? (entry.time_ms/1000).toFixed(2)+"s" : Math.min(99.9,entry.progress*100).toFixed(1)+"%";
const racePin = color => '<path d="M0 0 C-2.3-3.1-5.5-5.6-5.5-9 A5.5 5.5 0 0 1 5.5-9 C5.5-5.6 2.3-3.1 0 0Z" fill="'+color+'" stroke="#263b34" stroke-width="1.1" stroke-linejoin="round"/><circle cy="-9" r="2.1" fill="#304b40" stroke="#fff1c4" stroke-width=".6"/>';
const courseQualities = {
  meadowring:"speed and acceleration", crownfield:"a balance of speed, acceleration and endurance",
  flintcourse:"speed and agility", longreach:"endurance and the ability to sustain pace over a long distance"
};
const conditionImpact = {
  Fast:"Horses can sustain their best pace", Good:"The slightly softer footing will modestly reduce pace",
  Sloppy:"Wet footing will slow the field, favoring agile, composed horses",
  Muddy:"Heavy footing will substantially reduce pace and reward agility and temperament"
};

// Race timestamps are real milliseconds, independent of the simulation clock.
export function raceActivity(race, now = Date.now()) {
  if (!race || !Number.isFinite(race.start_at) || !Number.isFinite(race.finish_at)) return null;
  if (now < race.start_at) return {label:"Race starts in", seconds:Math.ceil((race.start_at-now)/1000)};
  if (now < race.finish_at) return {label:"Racing", seconds:Math.ceil((race.finish_at-now)/1000)};
  return {label:"Race finishing", seconds:0};
}

export function paintRaceFrame(container, race, elapsed) {
  if(!container || !race) return;
  const rows = new Map([...container.querySelectorAll("[data-race-row]")].map(el => [el.dataset.raceRow,el]));
  const markers = new Map([...container.querySelectorAll("[data-race-marker]")].map(el => [el.dataset.raceMarker,el]));
  const paths = new Map([...container.querySelectorAll("[data-race-path]")].map(el => [el.dataset.racePath,el]));
  const frame = raceFrame(race,elapsed), geometry=raceGeometry(race);
  const status = container.querySelector("[data-race-status]");
  if(status) {
    const text = elapsed < 0 ? "Race starts in "+Math.ceil(-elapsed/1000)+"s" : frame.every(e=>e.finished) ? "Race complete" : "Race in progress";
    if(status.textContent!==text) status.textContent=text;
  }
  const list=container.querySelector("[data-race-standings]");
  frame.forEach((entry,index)=>{
    const marker=markers.get(entry.id), path=paths.get(entry.id), row=rows.get(entry.id);
    if(marker&&path) {
      const point=geometry?geometry.position(entry.lane,entry.progress):null;
      const p=point?{x:point[0],y:point[1]}:path.getPointAtLength(path.getTotalLength()*entry.progress);
      marker.setAttribute("transform","translate("+p.x+" "+p.y+") scale("+racePinScale(entry.id)+")");
    }
    if(row) {
      const rank=row.querySelector("[data-race-rank]"), value=row.querySelector("[data-race-value]");
      const rankText=elapsed<0?"—":(index+1)+".", valueText=raceTimeText(entry);
      if(rank.textContent!==rankText) rank.textContent=rankText;
      if(value.textContent!==valueText) value.textContent=valueText;
      if(list.children[index]!==row) list.insertBefore(row,list.children[index]||null);
    }
  });
}

export function createCityViews(ctx) {
  const { esc, pretty, money, dur, button, disabled, isBusy,
    heading, panel, characterRow, chip } = ctx;

  function futurePage(kicker, title, narrative, next, label, nested = false) {
    return (nested ? "" : heading("", title, "")) +
      '<section class="story-panel"><div class="section-kicker">Coming chapter</div>' +
      '<h3>' + esc(title) + '</h3><p>' + esc(narrative) + '</p>' +
      '<p class="small">This location is planned. It cannot yet award gold, XP, ' +
      'contracts, or equipment.</p>' + button(label, 'data-tab="' + esc(next) + '"',
        "secondary") + '</section>';
  }
  function renderChurch() {
    const state = ctx.getState();
    const service = state.church || {};
    return heading("", "Church of the Hearth", "") +
      '<section class="story-panel"><h3>The candlelit nave</h3>' +
      '<p>The sisters keep a lamp lit for travelers returning injured from the roads. ' +
      '"We turn away no prayer," says the matron, "but herbs and bandages cost coin."</p>' +
      (service.used_today ? '<p class="small">You have received your treatment today.</p>' : '') +
      button("Receive healing · " + money(service.price || 20),
        'data-ui="church-heal"' + disabled(!service.available ||
        state.player.gold < service.price || isBusy()), "gold") +
      '</section>';
  }
  // The server supplies equal-distance splits and immutable standings.
  // The oval is drawn to scale, with the same finish for every lane.
  // An outer lane starts further ahead; the distance travelled is identical.
  function raceReplay(last, state, elapsed) {
    if (!last?.standings?.length || !last.furlongs) return "";
    const colors = RACE_COLORS;
    const field = raceField(last);
    const frame = raceFrame(last,elapsed);
    const label = e => e.id === "player" ? (state.name || "You")+" ("+e.name+")" : e.name;
    const geometry=raceGeometry(last);
    const {distance,straight,radius,laneWidth,outer,scale,width,height,cx,cy,left,right,finish,point}=geometry;
    function loopPath(r) {
      const y=r*scale;
      return "M"+right+" "+(cy+y)+" H"+left+" A"+y+" "+y+" 0 0 1 "+left+" "+(cy-y)+
        " H"+right+" A"+y+" "+y+" 0 0 1 "+right+" "+(cy+y)+" Z";
    }
    const marks=field.map((e,i)=>{
      const r=radius+i*laneWidth,start=finish-distance;
      const startPoint=point(start,r);
      const length=geometry.laneLength(r), turn=Math.PI*r;
      const boundaries=[straight,straight+turn,2*straight+turn,length];
      // Exact line/arc segments, with the physical race distance measured
      // along this lane (rather than a shared angular progress percentage).
      let d=((start%length)+length)%length, remaining=distance;
      let path="M"+startPoint.join(" ");
      while(remaining>1e-7) {
        const section=boundaries.findIndex(v=>v>d+1e-7);
        if(section<0){d=0;continue;}
        const step=Math.min(remaining,boundaries[section]-d);
        d+=step;remaining-=step;
        const end=point(d,r);
        path+=(section%2 ? " A"+r*scale+" "+r*scale+" 0 0 1 " : " L")+end.join(" ");
        if(d>=length-1e-7)d=0;
      }
      const position=geometry.position(i,frame.find(row=>row.id===e.id).progress);
      return {path:'<path data-race-path="'+esc(e.id)+'" d="'+path+'" fill="none" stroke="none"/>',
        marker:'<g data-race-marker="'+esc(e.id)+'" transform="translate('+position.join(" ")+') scale('+racePinScale(e.id)+')"><title>'+esc(label(e))+'</title>'+racePin(colors[i])+'</g>'};
    });
    const layers=marks.map(m=>m.path).join("")+marks.slice(1).map(m=>m.marker).join("")+marks[0].marker;
    const finishX=right-finish*scale;
    return '<div data-race-presentation><p>'+esc(last.name+" is a "+last.furlongs+" furlong dirt track race requiring "+(courseQualities[last.course]||"balanced horse attributes")+" to excel. Race conditions are expected to be "+last.condition+". "+(conditionImpact[last.condition]||"Horses will adapt to the surface")+".")+'</p><p class="race-status" data-race-status>'+(elapsed<0?"Race starts in "+Math.ceil(-elapsed/1000)+"s":frame.every(e=>e.finished)?"Race complete":"Race in progress")+'</p><svg class="arena-race-svg" viewBox="0 0 '+width+' '+height+'" aria-label="Race replay">'+
      '<path d="'+loopPath(outer)+'" fill="#92744d" stroke="#c5ae79" stroke-width="1.5"/>'+
      '<path d="'+loopPath(radius-laneWidth*.6)+'" fill="#35452c" stroke="#c5ae79" stroke-width="1.5"/>'+
      Array.from({length:5},(_,i)=>'<path d="'+loopPath(radius+(i+.5)*laneWidth)+'" fill="none" stroke="#d2bd93" stroke-width=".45" stroke-dasharray="3 5"/>').join("")+
      '<path d="M'+finishX+' '+(cy+(radius-laneWidth*.6)*scale)+' V'+(cy+outer*scale)+'" stroke="#f5e7c7" stroke-width="2" stroke-dasharray="3 2"/>'+
      '<text x="'+cx+'" y="'+cy+'" fill="#e9dcc0" text-anchor="middle" font-size="16">'+esc(last.name)+' · '+last.furlongs+'f</text>'+layers+'</svg>'+
      '<div class="arena-stages" data-race-standings>'+frame.map((e,i)=>'<div data-race-row="'+esc(e.id)+'" class="arena-stage'+(e.id==="player"?" arena-cleared":"")+'"><span class="race-racer"><span data-race-rank>'+(elapsed<0?'—':(i+1)+'.')+'</span><svg viewBox="-7 -16 14 17" width="'+(e.id==="player"?20:16)+'" height="'+(e.id==="player"?23:19)+'" aria-hidden="true">'+racePin(colors[e.lane])+'</svg>'+esc(label(e))+'</span><strong data-race-value>'+raceTimeText(e)+'</strong></div>').join("")+'</div></div>';
  }
  function horseStats(arena,h) {
    return arena.attributes.map(a=>'<div class="arena-stat"><span>'+esc(pretty(a))+'</span><meter min="0" max="100" value="'+h.attributes[a]+'"></meter><b>'+h.attributes[a]+'</b></div>').join("");
  }
  function renderStables() {
    const state=ctx.getState(), arena=state.arena, p=state.player;
    if(!arena) return heading("", "Stables", "");
    const locked=isBusy()||Boolean(arena.gauntlet.active)||Boolean(arena.pending_race);
    const card=h=>'<div class="mini-card arena-horse"><div class="mini-card-title">♞ '+esc(h.name)+'</div>'+
      '<div class="mini-card-sub">'+(h.owned?h.xp+' horse XP':money(h.price))+'</div>'+horseStats(arena,h)+
      (h.owned?button("Sell · "+money(h.sale_price),'data-ui="horse-sell" data-breed="'+esc(h.id)+'"'+disabled(locked),"secondary"):
        button("Buy · "+money(h.price),'data-ui="horse-buy" data-breed="'+esc(h.id)+'"'+disabled(locked||p.gold<h.price),"secondary"))+'</div>';
    const owned=arena.horses.filter(h=>h.owned).map(card).join("");
    const available=arena.horses.filter(h=>!h.owned).map(card).join("");
    const training = state.economy?.stable_training || {};
    const booking = training.booking;
    const providers = (training.providers || []).map(provider =>
      '<div class="economy-job" data-stable-provider><strong>' + esc(provider.name) +
      '</strong><p class="small">Facility level ' + provider.facility + ' · ' + provider.shifts +
      ' completed shifts · ' + esc(money(provider.price)) + ' per session</p>' +
      '<label>Horse <select class="field">' + arena.horses.filter(h=>h.owned).map(h=>'<option value="'+esc(h.id)+'">'+esc(h.name)+'</option>').join("") +
      '</select></label>' + button("Book training",'data-ui="stable-book" data-company="'+esc(provider.id)+'" data-price="'+provider.price+'"'+disabled(locked||!provider.can_book),"secondary") + '</div>').join("");
    const trainingPanel = (booking ? '<p>Training booked for '+esc(pretty(booking.breed))+' at '+esc(booking.company_name)+
      ' · '+esc(money(booking.price))+' payable on completion. Stay in '+esc(pretty(booking.city))+' for training. Expires in '+Math.ceil(booking.expires_in_minutes/60)+' game hours.</p>'+
      button("Cancel booking",'data-ui="stable-cancel"'+disabled(locked),"secondary") : '') +
      (training.remaining_minutes ? '<p class="small">Next training available in '+Math.ceil(training.remaining_minutes/60)+' game hours.</p>' : '') +
      (providers || '<p class="small">No player-owned horse trainers in this city.</p>');
    return heading("","Stables","")+panel("Your current horses","",owned?'<div class="card-grid">'+owned+'</div>':'<p>No horses owned.</p>')+
      panel("Horses for sale at this location","",available?'<div class="card-grid">'+available+'</div>':'<p>No more horses available.</p>')+
      panel("Horse trainers","Training adds horse experience, not rider experience. Payment is due only after a trainer completes your booking. Bookings expire after 24 game hours.",trainingPanel);
  }
  function gauntletRecord(label, record) {
    if(!record) return panel(label,"",'<p>No results yet.</p>');
    const ms=record.elapsed_ms;
    const time=Number.isFinite(ms)?Math.floor(ms/60000)+":"+String(Math.floor(ms/1000)%60).padStart(2,"0")+"."+String(Math.floor(ms%1000/100)):"Not recorded";
    const date=record.date?new Date(record.date).toLocaleDateString():record.completed_minute!=null?"Day "+(Math.floor(record.completed_minute/1440)+1):"Not recorded";
    return panel(label,"",'<p>'+record.cleared+'/10 defeated · '+esc(pretty(record.status))+' · '+money(record.gold)+'</p><p>Time: '+esc(time)+' · '+esc(date)+'</p>');
  }

  function renderTrack() {
    const state = ctx.getState(), arena = state.arena, p = state.player;
    if (!arena) return heading("", "Arena", "");
    const g = arena.gauntlet, run = g.active, section = ctx.getArenaSection?.() || "racing";
    const busy = isBusy() || Boolean(run);
    const tabs = '<div class="combat-actions">'+button("Horse racing",'data-ui="arena-section" data-section="racing"',section==="racing"?"gold":"secondary")+
      button("The Gauntlet",'data-ui="arena-section" data-section="gauntlet"',section==="gauntlet"?"gold":"secondary")+
      button("Archery",'data-ui="arena-section" data-section="archery"',section==="archery"?"gold":"secondary")+'</div>';
    if(section==="archery") {
      const archery=arena.archery||{}, multi=arena.archery_multiplayer||{}, mode=ctx.getArcherySection?.()||"solo";
      const match=multi.match, locked=busy||Boolean(arena.pending_race);
      const subnav='<div class="combat-actions">'+button("Solo archery",'data-ui="archery-section" data-section="solo"',mode==="solo"?"gold":"secondary")+
        button("2-player archery",'data-ui="archery-section" data-section="multiplayer"',mode==="multiplayer"?"gold":"secondary")+'</div>';
      const prefix=heading("","Arena","")+tabs+subnav;
      const target=shots=>{
        const rings=["#e4dbba","#242d34","#417eaa","#b84e42","#e8bc53"], shot=shots.at(-1);
        return '<svg viewBox="-120 -120 240 240" class="arena-archery-target" role="img" aria-label="Archery target with last shot">'+
          rings.map((color,i)=>'<circle r="'+(65-i*13)+'" fill="'+color+'" stroke="#45392d" stroke-width=".7"/>').join("")+
          (shot?'<g transform="translate('+shot.x*65+' '+shot.y*65+')"><circle r="3.8" fill="#fff" stroke="#161b1a" stroke-width="1.6"/><path d="M-5 -5 L5 5 M-5 5 L5 -5" stroke="#161b1a" stroke-width=".8"/></g>':"")+'</svg>';
      };
      const shotRows=shots=>shots.map((shot,i)=>'<div class="arena-stage"><span>Arrow '+(i+1)+' · '+shot.distance+' yards</span><strong>'+shot.points+' points</strong></div>').join("");
      const distanceButtons=(attrs,off)=>'<div class="combat-actions">'+[20,40,60].map(d=>button(d+" yd · "+(d/20*5)+" max points",attrs+' data-distance="'+d+'"'+disabled(off),"secondary")).join("")+'</div>';
      const description='<p>Take five shots. Longer distances earn more points but are harder to hit. Precision and Focus steady your aim.</p>';
      if(mode==="multiplayer") {
        if(!state.multiplayer) return prefix+panel("2-player archery","",'<p>Two-player matches require connected multiplayer accounts.</p>');
        const renderMatch=(r,ended)=>{
          const own=state.actor_id, other=r.players.find(id=>id!==own), names=r.names||{}, scores=r.scores||{}, shots=r.shots||{};
          const name=id=>esc(names[id]||(id===own?state.name:"Opponent"));
          const yourTurn=!ended&&r.players[r.turn_number%2]===own;
          const status=ended?(r.winner===null?"Draw":r.winner===own?"You won!":"You lost")+(r.reason==="forfeit"?" · Forfeit":""):(yourTurn?"Your turn":"Waiting for "+name(other));
          const latest=r.players[(r.turn_number+1)%2];
          const lastShots=r.turn_number?(shots[latest]||[]):[];
          const scoreCards='<div class="archery-match-scores">'+r.players.map(id=>'<div class="mini-card"><strong>'+name(id)+'</strong><p>'+scores[id]+' points · '+(shots[id]||[]).length+'/5 arrows</p></div>').join("")+'</div>';
          const controls=ended?"":distanceButtons('data-ui="archery-match-shoot" data-match="'+r.id+'" data-turn="'+r.turn_number+'"',locked||!yourTurn)+
            button("Forfeit match",'data-ui="archery-match-leave" data-match="'+r.id+'"'+disabled(busy),"secondary");
          return scoreCards+'<p class="race-status" data-archery-turn>'+status+'</p>'+target(lastShots)+controls+
            '<div class="archery-match-scores">'+r.players.map(id=>'<div><h3>'+name(id)+'</h3><div class="arena-stages">'+shotRows(shots[id]||[])+'</div></div>').join("")+'</div>';
        };
        if(match) {
          if(match.players.length===1) return prefix+panel("Waiting for an opponent","",'<p>Your match is open to other players in this city.</p>'+
            button("Cancel match",'data-ui="archery-match-leave" data-match="'+match.id+'"'+disabled(busy),"secondary"));
          return prefix+panel("Head-to-head archery","",description+renderMatch(match,false));
        }
        const blocked=locked||Boolean(archery.active);
        const lobbies=(multi.waiting||[]).map(l=>'<div class="equipment-item"><strong>'+esc(l.host)+'</strong>'+
          button("Join match",'data-ui="archery-match-join" data-match="'+l.id+'"'+disabled(blocked),"gold")+'</div>').join("");
        const landing=panel("Two-player matchmaking","",'<p>Create a match or join an open game in this city. Alternate five arrows each; the highest score wins. Ties are draws.</p>'+
          (archery.active?'<p>Finish your solo contest before joining a match.</p>':"")+
          button("Create match",'data-ui="archery-match-create"'+disabled(blocked),"gold"))+
          panel("Open games","",lobbies||'<p>No open matches yet.</p>');
        return prefix+landing+(multi.last?panel("Last match","",renderMatch(multi.last,true)):"");
      }
      const current=archery.active,last=archery.last,run=current||last,shots=run?.shots||[];
      const controls=current?'<p>Arrows remaining: '+(5-shots.length)+'</p>'+distanceButtons('data-ui="archery-shoot"',locked||Boolean(match)):
        button("Enter archery contest",'data-ui="archery-start"'+disabled(locked||Boolean(match)),"gold");
      return prefix+panel("Target archery","",description+
        (match?'<p>Finish or leave your two-player match first.</p>':"")+
        '<p><strong>Score: '+(run?.score||0)+'</strong> · Personal best: '+(archery.best?.score??"—")+'</p>'+target(shots)+controls+'<div class="arena-stages">'+shotRows(shots)+'</div>');
    }
    if (section === "gauntlet") {
      const last = g.last_result;
      const rows = g.opponents.map(o => '<div class="arena-stage'+(run && o.stage<=run.cleared?' arena-cleared':'')+'"><span>'+o.stage+'. '+esc(o.name)+'</span><strong>'+money(o.purse)+'</strong></div>').join("");
      const controls = run ? ('<p data-gauntlet-active><strong>'+run.cleared+'/10 defeated</strong> · Purse: '+money(run.purse)+'</p>'+
        (run.fighting ? button("Return to combat",'data-tab="duel"',"gold") : "")) :
        '<p data-gauntlet-reset'+(g.cooldown_remaining?'':' hidden')+'>'+(g.cooldown_remaining?'Next Gauntlet in '+dur(g.cooldown_remaining)+' (midnight)':'')+'</p>'+
        button("Enter Gauntlet",'data-ui="gauntlet-start" data-gauntlet-entry'+disabled(isBusy()||!g.available||g.cooldown_remaining>0),"gold");
      return heading("", "Arena", "")+tabs+panel("The Gauntlet","",
        controls+'<div class="arena-stages">'+rows+'</div>')+
        gauntletRecord("Your best result:",g.best_result)+gauntletRecord("Your last result:",last);
    }
    const raceTab=ctx.getRaceSection?.()||"race";
    const subnav='<div class="combat-actions">'+[["race","Racing"],["horses","My horses"],["custom","Custom races"]].map(([id,name])=>
      button(name,'data-ui="race-section" data-section="'+id+'"',raceTab===id?"gold":"secondary")).join("")+'</div>';
    const prefix=heading("","Arena","")+tabs+subnav;
    if(raceTab==="custom") return prefix+panel("Custom races","",'<p>Multiplayer race lobbies are planned for a future update.</p>');
    const owned=arena.horses.filter(h=>h.owned);
    const active=arena.active_horse || owned[0]?.id;
    if(raceTab==="horses") {
      const horses=owned.map(h=>'<div class="mini-card arena-horse"><div class="mini-card-title">♞ '+esc(h.name)+'</div><div class="mini-card-sub">Horse XP '+h.xp+'</div>'+
        horseStats(arena,h)+button(h.id===active?"Active horse":"Make active",'data-ui="horse-select" data-breed="'+esc(h.id)+'"'+disabled(busy||Boolean(arena.pending_race)||h.id===active),h.id===active?"gold":"secondary")+'</div>').join("");
      return prefix+panel("My horses","",horses?'<div class="card-grid">'+horses+'</div>':button("Visit Stables",'data-tab="stables"',"secondary"));
    }
    const replay=ctx.getRaceReplay?.();
    const displayedFinish=ctx.getFinishedRace?.();
    const race=replay?.race || arena.pending_race || displayedFinish;
    const elapsed=replay?Date.now()-replay.start:arena.pending_race?Date.now()-arena.pending_race.start_at:Infinity;
    const mount=owned.find(h=>h.id===active);
    const controls='<p>Riding level '+arena.riding_level+' · '+arena.riding_xp+' XP</p>'+
      (mount?'<p>Active horse: <strong>'+esc(mount.name)+'</strong></p>'+
        button("Race",'data-ui="horse-race"'+disabled(busy||Boolean(arena.pending_race)||Boolean(arena.archery_multiplayer?.match)),"gold"):button("Visit Stables",'data-tab="stables"',"secondary"));
    return prefix+panel("Horse racing","",controls)+(race?.standings?panel(replay?"Race replay":arena.pending_race?"Current race":"Race complete","",raceReplay(race,state,elapsed)):"");
  }
  function renderGuilds() {
    const state = ctx.getState();
    const info = state.guilds || {}, own = info.my_guild;
    const war = info.war, rules = info.rules || {};
    const busy = isBusy();
    const players = state.users || [];
    const display = id => {
      const found = players.find(p => p.id === id);
      return own?.member_names?.[id] || found?.name ||
        (id === state.actor_id || id === "hero" ? state.name : "Unknown adventurer");
    };
    const rights = own?.my_rights || [];
    const can = right => rights.includes(right);
    const directory = (info.directory || []).map(g =>
      '<div class="equipment-item"><div><strong>' + esc(g.name) +
      '</strong><p class="small">' + g.members + ' members</p></div></div>').join('');
    const invites = (info.invitations || []).map(inv =>
      '<div class="equipment-item"><span>Invitation: ' + esc(inv.name) + '</span>' +
      button('Accept', 'data-ui="guild-join" data-guild="' + esc(inv.id) + '"' +
        disabled(busy), 'gold') + '</div>').join('');
    if (!own) {
      return heading('', 'Guilds', '') + '<div class="stack">' +
        (invites ? panel('Guild invitations', '', invites) : '') +
        panel('Found a guild', 'Choose a name and pay a one-time 100 gold charter fee.',
          '<div class="button-group"><input class="field" id="guild-name" ' +
          'minlength="3" maxlength="40" placeholder="Guild name (3–40 characters)" ' +
          'aria-label="Guild name">' +
          button('Found Guild · ' + money(info.founding_cost || 100),
            'data-ui="guild-found"' +
            disabled(busy || state.player.gold < (info.founding_cost || 100)), 'gold') +
          '</div><p class="small">Guild names must contain between 3 and 40 characters.</p>') +
        panel('Guild Hall', 'Established banners', directory ||
          '<p class="small">No guilds founded yet.</p>') + '</div>';
    }

    const roster = Object.entries(own.members).map(([id, role]) => {
      const granted = own.rights?.[id] || [];
      const manage = own.role === 'leader' && id !== state.actor_id && id !== 'hero';
      const controls = manage ?
        '<details class="war-member-permissions"><summary>Manage member rights</summary>' +
        '<div class="war-rights">' +
        ['invite', 'enlist', 'milestones', 'spoils'].map(right =>
          button((granted.includes(right) ? '✓ ' : '+ ') + right,
            'data-ui="guild-right" data-member="' + esc(id) +
            '" data-right="' + right + '" data-enabled="' +
            (!granted.includes(right)) + '"' + disabled(busy),
            granted.includes(right) ? 'secondary' : 'ghost')).join('') +
        button(role === 'officer' ? 'Remove officer' : 'Make officer',
          'data-ui="guild-role" data-member="' + esc(id) + '" data-role="' +
          (role === 'officer' ? 'member' : 'officer') + '"' + disabled(busy), 'ghost') +
        '</div></details>' : (granted.length ? '<span class="small">' +
          esc(granted.join(', ')) + '</span>' : '');
      return '<div class="war-roster-entry"><div><strong>' + esc(display(id)) +
        '</strong> ' + chip(role) + '</div>' + controls + '</div>';
    }).join('');

    const eligibleTargets = players.filter(p => p.kind === 'human' &&
      !own.members[p.id] && p.id !== state.actor_id);
    const recruitment = can('invite') ?
      '<div class="button-group"><select class="field" id="guild-invite-target" ' +
      'aria-label="Player to invite"><option value="">Choose player</option>' +
      eligibleTargets.map(p => '<option value="' + esc(p.id) + '">' +
        esc(p.name) + '</option>').join('') + '</select>' +
      button('Invite', 'data-ui="guild-invite"' + disabled(busy), 'secondary') +
      '</div>' : '';
    const guildPanel = panel(own.name, 'Guild Hall',
      '<div class="resource-list">' + chip('Rating ' + own.rating) +
      chip('Wins ' + own.wins) + chip('Losses ' + own.losses) +
      chip(Object.keys(own.members).length + '/20 members') + '</div>' +
      '<h4>Members & rights</h4>' + roster + recruitment +
      '<p class="small">Only the leader can grant individual management rights. ' +
      'The milestones right allows that member to activate a war ability.</p>' +
      button('Leave guild', 'data-ui="guild-leave"' +
        disabled(busy || (own.role === 'leader' &&
          Object.keys(own.members).length > 1)), 'ghost'));

    const enlist = can('enlist') ?
      button(own.enlisted ? 'Withdraw war registration' : 'Sign up for weekly war',
        'data-ui="guild-enlist" data-enabled="' + (!own.enlisted) + '"' +
        disabled(busy || (!own.enlisted && Object.keys(own.members).length < 10)
          || war && ['notice','live'].includes(war.status)), 'gold') : '';
    const availability = '<p class="small">Weekly matching · 10–20 guild members required. ' +
      'Next matching in ' + esc(dur(Math.max(0, (info.next_match_minute || 0) -
      state.minute))) + '. Matched guilds get 24 hours notice and fight at the capital.</p>';
    const capital = (state.cities || []).find(c => c.id === 'crownreach' && c.discovered !== false)?.name || 'the capital';
    const atWarfront = state.player.city === 'crownreach' && !state.player.destination &&
      !state.world_map?.in_wilderness;
    const activeWar = war && ['notice','live'].includes(war.status);
    const practice = own.role === 'leader' ?
      button('Start solo practice vs Ashen Company', 'data-ui="war-practice"' +
        disabled(busy || activeWar || !atWarfront), 'secondary') +
      (!atWarfront ? '<p class="small">Travel to ' + esc(capital) +
        ' to start solo practice.</p>' + button('Open world map', 'data-tab="world"', 'ghost') :
        activeWar ? '<p class="small">Finish the current clash before starting another.</p>' :
        '<p class="small">Solo practice is available now. No other players are required.</p>') :
      '<p class="small">Your guild leader can start a solo practice match.</p>';

    let warContent = '';
    if (war) {
      const mine = war.mine, other = mine === war.guild_a ? war.guild_b : war.guild_a;
      const ownRoster = mine === war.guild_a ? war.roster_a : war.roster_b;
      const enemyRoster = mine === war.guild_a ? war.roster_b : war.roster_a;
      const myScore = mine === war.guild_a ? war.progress_a : war.progress_b;
      const enemyScore = mine === war.guild_a ? war.progress_b : war.progress_a;
      const myPressure = mine === war.guild_a ? war.pressure_a : war.pressure_b;
      const enemyPressure = mine === war.guild_a ? war.pressure_b : war.pressure_a;
      const myName = mine === war.guild_a ? war.name_a : war.name_b;
      const enemyName = mine === war.guild_a ? war.name_b : war.name_a;
      const pressureGoal = war.advantage === null ? rules.gain_hits : rules.break_hits;
      const pressureCopy = war.advantage === null ?
        'First to ' + rules.gain_hits + ' hits takes advantage' :
        war.advantage === mine ? 'Defend: opponent needs ' + rules.break_hits +
          ' hits to break your advantage' :
          'Counterattack: ' + rules.break_hits + ' hits to break their advantage';
      const powerNames = {
        field_hospital: 'Field Hospital', war_horn: 'War Horn', final_rally: 'Final Rally'
      };
      const powerDescriptions = {
        field_hospital: 'Reduce all routed teammates by 5 minutes',
        war_horn: '+50% progress speed for 10 minutes while advantage holds',
        final_rally: 'Restore every routed teammate'
      };
      const milestones = ['field_hospital', 'war_horn', 'final_rally'].map((power, index) => {
        const unlocked = (war.unlocks?.[mine] || []).includes(power);
        const used = (war.used?.[mine] || []).includes(power);
        const ready = unlocked && !used && can('milestones') &&
          war.status === 'live' &&
          (power !== 'war_horn' || war.advantage === mine);
        return '<div class="war-milestone"><div><strong>' + [25,50,75][index] +
          '% · ' + powerNames[power] + '</strong><p class="small">' +
          powerDescriptions[power] + '</p></div>' +
          button(used ? 'Used' : !unlocked ? 'Locked' :
                 !can('milestones') ? 'Leader right required' : 'Activate',
            'data-ui="war-milestone" data-power="' + power + '"' +
            disabled(busy || !ready), ready ? 'gold' : 'ghost') + '</div>';
      }).join('');
      const fighterRow = (f, enemy) => {
        const routed = f.routed_remaining > 0;
        const name = f.name === f.id ? display(f.id) : f.name;
        const condition = routed ? 'Routed ' + dur(f.routed_remaining) :
          !f.present ? 'Away' : 'Ready';
        const attackable = enemy && war.status === 'live' && war.present &&
          !war.my_routed && f.present && !routed;
        const restore = !enemy && routed && war.present && !war.my_routed &&
          war.status === 'live' && state.player.mana >= 5 &&
          !war.restore_cooldown;
        return '<div class="war-fighter"><div><strong>' + esc(name) + '</strong>' +
          '<span class="small"> · ' + esc(condition) + ' · Honor ' + f.honor +
          '</span></div>' + (attackable ?
            button('Attack', 'data-ui="war-attack" data-target="' + esc(f.id) +
              '"' + disabled(busy), 'secondary') : restore ?
            button('Restore', 'data-ui="war-restore" data-target="' + esc(f.id) +
              '"' + disabled(busy), 'ghost') : '') + '</div>';
      };
      const stage = war.status === 'live' ?
        '<div class="war-summary">' +
        '<div class="war-score"><strong>' + esc(myName) + '</strong>' +
        '<div class="war-progress"><span style="width:' + myScore +
        '%"></span></div><b>' + myScore + '%</b></div>' +
        '<div class="war-score"><strong>' + esc(enemyName) + '</strong>' +
        '<div class="war-progress enemy"><span style="width:' + enemyScore +
        '%"></span></div><b>' + enemyScore + '%</b></div>' +
        '<p><strong>' + (war.advantage === mine ? 'Your guild holds advantage' :
          war.advantage === other ? esc(enemyName) + ' holds advantage' :
          'Advantage contested') + '</strong> · ' +
        esc(dur(war.remaining_minutes)) + ' remaining</p>' +
        '<p class="small">' + pressureCopy + ' · Your hits ' + myPressure +
        '/' + pressureGoal + ' · Their hits ' + enemyPressure + '/' + pressureGoal +
        '</p></div>' : war.status === 'notice' ?
        '<p>Battle starts in ' + esc(dur(Math.max(0, war.start_minute - state.minute))) +
        '. Travel to Crownreach to prepare.</p>' :
        '<p>War complete. Winner: ' +
        esc(war.winner_id === mine ? myName : war.winner_id === other ?
          enemyName : 'Draw') + '. Honor totals are final.</p>';
      const joinLeave = war.status === 'live' ?
        war.present ?
          button('Leave battlefield', 'data-ui="war-leave"' +
            disabled(busy), 'ghost') :
          button('Enter warfront', 'data-ui="war-join"' +
            disabled(busy || war.my_routed ||
              state.player.city !== 'crownreach' ||
              state.player.destination), 'gold') : '';
      const treatment = war.status === 'live' && war.my_routed ?
        '<p>Routed: ' + dur(war.my_routed) + ' remaining</p>' +
        button('Use Field Dressing · ' + war.my_dressings + ' left',
          'data-ui="war-dressing"' +
          disabled(busy || !war.my_dressings || war.dressing_cooldown),
          'secondary') : '';
      const assist = war.status === 'live' && war.present ?
        (war.assistable || []).map(id => button('Assist ' + display(id),
          'data-ui="war-assist" data-attacker="' + esc(id) + '"' +
          disabled(busy || war.my_routed || state.player.stamina < 20), 'secondary')).join('') : '';
      const chronicleNames = [
        ...ownRoster, ...enemyRoster
      ].map(f => [f.id, f.name === f.id ? display(f.id) : f.name]);
      chronicleNames.push([war.guild_a, war.name_a], [war.guild_b, war.name_b]);
      chronicleNames.sort((a,b) => b[0].length - a[0].length);
      const chronicle = (war.recent || []).map(line => {
        const readable = chronicleNames.reduce(
          (message, pair) => message.split(pair[0]).join(pair[1]), line);
        return '<div class="war-event">' + esc(readable) + '</div>';
      }).join('');
      const honor = [...ownRoster, ...enemyRoster].sort(
        (a,b) => b.honor - a.honor).slice(0,20).map(f =>
        '<div class="war-fighter"><span>' + esc(f.name === f.id ?
          display(f.id) : f.name) + '</span><strong>' + f.honor +
          ' Honor</strong></div>').join('');
      warContent = panel('Banner Clash · ' +
          (war.practice ? 'Practice match' : 'Ranked match'),
          war.status === 'live' ? 'Battlefront · ' + capital :
          war.status === 'notice' ? 'Preparing for battle' : 'Battle results',
          stage + '<div class="button-group">' + joinLeave + treatment + assist +
          '</div>' +
          (war.status === 'live' ?
            '<div class="war-columns"><div><h4>Opposing fighters</h4>' +
            enemyRoster.map(f => fighterRow(f, true)).join('') +
            '</div><div><h4>Your fighters</h4>' +
            ownRoster.map(f => fighterRow(f, false)).join('') +
            '</div></div>' +
            '<h4>One-use milestone abilities</h4>' + milestones : '') +
          '<div class="war-columns"><div><h4>Honor ledger</h4>' +
          honor + '</div><div><h4>War Chronicle</h4>' +
          chronicle + '</div></div>' +
          '<p class="small">Honor measures the difficulty of successful hits. ' +
          'It guides later spoils decisions; practice matches award no ranked prizes.</p>');
    }
    const history = (info.history || []).filter(entry =>
      !war || entry.id !== war.id).map(entry =>
      '<details class="war-rules"><summary>' + esc(entry.id) +
      ' · ' + esc(entry.result) + ' · ' + entry.progress +
      '% progress' + (entry.practice ? ' · Practice' : '') +
      '</summary>' + [...entry.honor].sort((a,b) => b.score - a.score)
        .map(line => '<div class="war-fighter"><span>' +
          esc(display(line.id)) + '</span><strong>' + line.score +
          ' Honor</strong></div>').join('') + '</details>').join('');
    return heading('', 'Guilds', '') +
      '<div class="stack">' + warContent +
      panel('Guild warfare', own.enlisted ? 'Registered for weekly matching' :
        'Weekly matchmaking',
        availability + '<div class="button-group">' + enlist + practice +
        '</div><details class="war-rules"><summary>Banner Clash rules</summary>' +
        '<p>10 hits gain advantage; 7 opposing hits break it. ' +
        'Control progress is permanent: 60 cumulative minutes wins. ' +
        'Routed fighters recover in 10–15 minutes. ' +
        'Milestones unlock at 25%, 50%, and 75%. ' +
        'Wars end after 12 hours if neither guild reaches 100%.</p>' +
        '<p>Leaving a contested battlefield concedes a hit. ' +
        'Group attacks require another fighter to join an active duel. ' +
        'No automatic spoils distribution is enabled.</p></details>') + guildPanel +
      (history ? panel('Completed wars', 'Past Honor ledgers for contribution review',
        history) : '') +
      panel('Guild directory', 'Other banners', directory ||
        '<p class="small">No other guilds yet.</p>') + '</div>';
  }
  function renderMerits() {
    const state = ctx.getState();
    const info = state.merits || {};
    const feats = (info.achievements || []).map(f =>
      '<div class="equipment-item"><div><h3>' + esc(f.name) +
      '</h3><p>' + esc(f.description) + '</p></div>' +
      (f.claimed ? '<span class="button ghost merit-claimed">Claimed</span>' :
        f.eligible ? button('Claim',
          'data-ui="merit-claim" data-achievement="' + esc(f.id) + '"' +
          disabled(isBusy()), 'gold') : '') +
      '</div>').join('');
    const upgrades = (info.upgrades || []).map(perk => {
      const level = perk.level || 0, max = perk.max_level || 5;
      const complete = level >= max;
      const pips = Array.from({length: max}, (_, i) =>
        '<span class="renown-pip' + (i < level ? ' filled' : '') +
        (i === level ? ' next' : '') + '" aria-hidden="true">' + (i + 1) + '</span>').join('');
      return '<div class="renown-track"><div class="renown-track-heading"><h3>' +
        esc(perk.name) + '</h3><strong>' + level + ' / ' + max + '</strong></div>' +
        '<div class="renown-pips" role="img" aria-label="' + level + ' of ' + max + ' levels">' + pips + '</div>' +
        '<p>' + esc(level ? perk.description : 'Not yet invested') + '</p>' +
        (complete ? chip('Max level') : '<div class="renown-next"><span>' +
          esc(perk.next_description) + '</span>' +
          button('Buy · ' + perk.cost + ' Renown',
            'data-ui="merit-buy" data-perk="' + esc(perk.next_id) + '"' +
            disabled(info.balance < perk.cost || isBusy()), 'gold') + '</div>') +
        '</div>';
    }).join('');
    return '<div class="merits-layout">' +
      panel('Your Renown ledger', '',
        '<div class="resource-list">' + chip('Available to spend: ' + (info.balance || 0)) +
        chip('Lifetime earned: ' + (info.total_earned || 0)) + '</div>') +
      '<div class="merits-columns">' +
      panel('Achievements', 'Complete goals throughout Oathmere.', feats) +
      panel('Permanent improvements', '', upgrades) +
      '</div></div>';
  }
  function renderHarbor() {
    const state = ctx.getState();
    const inCrownreach = state.player.city === "crownreach" &&
      !state.player.destination && !state.world_map?.in_wilderness;
    if (!inCrownreach) return heading("", "Harbor", "") +
      panel("Crownreach Harbor", "",
        '<p class="small">Visit Crownreach to explore its harbor.</p>');
    return heading("", "Harbor", "") +
      '<section class="story-panel harbor-scene">' +
      '<div class="section-kicker">Crownreach waterfront</div>' +
      '<h3>Beyond the city walls, the harbor awaits</h3>' +
      '<p>Weathered piers stretch toward the open water. Boats and fishing ' +
      'will have a home here in a future chapter of Oathmere.</p>' +
      '<p class="small">The harbor is a placeholder for now. ' +
      'There are no voyages, fishing actions, or trades available yet.</p>' +
      '</section>';
  }
  // A journal entry is an arc, not a flat list of every quest the player
  // has ever completed. Group parallel quests by their authoritative chapter.
  function renderStoryJournal(story, hideTitle = false) {
    if (!story || (story.status !== "complete" && !(story.journal || []).length)) return "";
    const archived = story.status === "complete";
    const title = hideTitle && !archived ? "Current story" : (story.title || "The Fallen Star");
    const scope = JSON.stringify([ctx.getState().actor_id || "local", story.version || "legacy",
      archived ? "complete" : "active"]);
    const disclosure = (key, kind, label, body) =>
      '<details class="story-journal-' + kind + '" data-story-journal-key="' + esc(scope + ":" + key) +
      '"><summary>' + label + '</summary><div class="story-journal-content">' + body + '</div></details>';
    const chapters = new Map();
    (story.journal || []).forEach((quest, index) => {
      const chapter = quest.chapter || index + 1;
      if (!chapters.has(chapter)) chapters.set(chapter, []);
      chapters.get(chapter).push(quest);
    });
    const chapterRows = [...chapters].sort(([a], [b]) => a - b).map(([number, quests]) => {
      const label = "Chapter " + number + " · " + (quests.length === 1 ? quests[0].title : quests.length + " quests");
      const body = quests.map(quest =>
        '<div class="story-journal-quest">' + (quests.length > 1 ? '<strong>' + esc(quest.title) + '</strong>' : "") +
        '<p>' + esc(quest.conclusion) + '</p>' +
        (quest.lore_title ? '<div class="small"><strong>Lore discovered · ' + esc(quest.lore_title) +
          '</strong><p>' + esc(quest.lore) + '</p></div>' : "") + '</div>').join("");
      return disclosure("chapter:" + number, "chapter", esc(label), body);
    }).join("");
    const ending = archived && (story.ending || {
      title:"An Oath of Your Own", text:"Your journey is yours to choose. Every legacy begins with an oath."
    });
    const endingContent = ending ? '<div class="story-journal-ending">' +
      (!(story.journal || []).some(q => q.title === ending.title) ? '<strong>' + esc(ending.title) + '</strong>' : "") +
      '<p>' + esc(ending.text) + '</p></div>' : "";
    const summary = '<span class="story-journal-title">' + esc(title) + '</span><small>' +
      (archived ? "Story complete · " + story.total + (story.total === 1 ? " chapter" : " chapters") : "In progress") + '</small>';
    return panel("Story journal", "", disclosure("arc", "arc", summary, chapterRows + endingContent));
  }
  function renderStoryQuests(story) {
    if (story?.status !== "complete") return "";
    return panel("Story quests", "", '<p>No new story quests available yet.</p>');
  }
  function renderDailyMissions() {
    const state = ctx.getState(), m = state.player.daily_missions;
    if (!m || m.status === "locked") return "";
    const missions = m.missions || [];
    const capacity = m.capacity || 3;
    const cards = missions.map(mission => {
      const available = mission.status === "available", ready = mission.status === "ready";
      const action = available ?
        button("Accept mission", 'data-ui="daily-mission-accept" data-mission="' + esc(mission.id) +
          '" data-day="' + mission.day + '"' + disabled(isBusy() || !mission.available), "gold") :
        ready ? button("Claim reward", 'data-ui="daily-mission-claim" data-day="' + mission.day + '"' +
          disabled(isBusy()), "gold") : mission.id === "arena" ?
          button("Arena", 'data-tab="track"', "secondary") : mission.id === "supplies" ?
          button("World Map", 'data-tab="world"', "secondary") :
          state.bounties?.active || state.world_map?.in_wilderness || state.player.destination ?
          button("World Map", 'data-tab="world"', "secondary") :
          button("Bounty Board", 'data-tab="bounties"', "secondary");
      return '<div class="mini-card"><strong>' + esc(mission.title) + '</strong><p>' +
        esc(mission.description) + '</p>' +
        (!available ? '<div class="quest-objectives"><div class="quest-objective"><div><strong>' +
          (ready ? "✓ Objective completed" : "Progress") + '</strong><small>' + mission.progress +
          '/' + mission.target + '</small></div></div></div>' : '') +
        '<p class="small">Reward: ' + money(mission.gold) + '</p>' +
        (available && !mission.available ? '<p class="small">' + esc(mission.unavailable_reason) + '</p>' : '') +
        action + '</div>';
    }).join("");
    const note = missions.length === capacity ?
      "Your mission queue is full. Claim a reward to make room for a future assignment." :
      "One new mission at midnight (Oathmere time). Missions do not expire.";
    return panel("Daily missions (" + missions.length + "/" + capacity + ")", "",
      (cards ? '<div class="card-grid">' + cards + '</div>' : '<p>No outstanding missions.</p>') +
      '<p class="small">' + note + '</p>');
  }
  function renderCityHall() {
    const state = ctx.getState();
    const story = state.player.story;
    const routes = {"training-yard":"Training Yard",equipment:"Equipment",magic:"Magic",world:"World Map"};
    const navigate = (page,label) => button(label, 'data-tab="' + esc(page) + '"', "secondary");
    let content = '';
    if (["fallen_star_v3", "fallen_star_v4", "fallen_star_v5", "fallen_star_v6", "fallen_star_v7"].includes(story?.version)) {
      const cards = (story.quests || []).map(q => {
        const accepted = q.status === "accepted";
        return '<section class="story-panel quest-card"><div class="section-kicker">' +
          (q.continue_only ? "Story" : accepted ? (q.ready ? "Ready to complete" : "In progress") : "Available quest") +
          '</div><h3>' + esc(q.title) + '</h3><p>' + esc(q.text) + '</p>' +
          (q.objectives.length ? '<div class="quest-objectives">' + q.objectives.map(o =>
            '<div class="quest-objective"><div><strong>' + (accepted && o.progress >= o.target ? "✓ " : "") +
            esc(o.label) + '</strong>' + (accepted ? '<small>' + o.progress + '/' + o.target + '</small>' : '') +
            '</div></div>').join('') + '</div>' : '') +
          (q.gold ? '<p class="small">Reward: ' + q.gold + ' gold</p>' : '') +
          (q.continue_only ? button("Continue", 'data-ui="quest-complete" data-quest="' + esc(q.id) + '"' +
            disabled(!q.can_accept || isBusy()), "gold") :
          !accepted ? button("Accept quest", 'data-ui="quest-accept" data-quest="' + esc(q.id) + '"' +
            disabled(!q.can_accept || isBusy()), "gold") :
            (q.can_fight ? '<div class="quest-dialogue-options">' + button(q.encounter?.button || "Confront Elin’s Cutpurse", 'data-ui="quest-fight"' + disabled(isBusy()), "gold") + '</div>' : '') +
            (q.ready && !(["fallen_star_v4", "fallen_star_v5", "fallen_star_v6", "fallen_star_v7"].includes(story.version) && q.id === "shelter") ? '<p>' + esc(q.interaction?.response || q.conclusion) + '</p>' : '') +
            '<div class="quest-dialogue-options">' + button("Complete quest", 'data-ui="quest-complete" data-quest="' + esc(q.id) + '"' +
              disabled(!q.ready || isBusy()), "gold") + '</div>') + '</section>';
      }).join('');
      const hideTitle = ["fallen_star_v4", "fallen_star_v5", "fallen_star_v6", "fallen_star_v7"].includes(story.version) && story.chapter < 4;
      return heading("", "Quests", "") + '<div class="stack" data-story-journal>' +
        (story.status === "complete" ? "" :
          '<div class="section-kicker">' + (hideTitle ? "" : esc(story.title || "The Fallen Star") + " · ") +
          "Chapter " + story.chapter + " of " + story.total + '</div>' + cards) +
        renderStoryQuests(story) + renderDailyMissions() + renderStoryJournal(story, hideTitle) + '</div>';
    }
    if (!story || story.status === "available") {
      content = '<section class="story-panel"><div class="section-kicker">The Fallen Star</div><h3>Every legacy begins with an oath</h3>' +
        '<p>Discover how the fallen star shaped Oathmere. This optional introductory story follows your own actions.</p>' +
        button("Begin story", 'data-ui="story-begin"' + disabled(isBusy()), "gold") + '</section>';
    } else if (story.status !== "complete") {
      const ch = story.current;
      content = '<section class="story-panel"><div class="section-kicker">The Fallen Star · Chapter ' + (story.completed + 1) + ' of ' + story.total + '</div>' +
        '<h3>' + esc(ch.title) + '</h3><p>' + esc(ch.text) + '</p>' +
        (ch.objectives.length ? '<div class="quest-objectives">' + ch.objectives.map(o => {
          const done = o.progress >= o.target;
          return '<div class="quest-objective"><div><strong>' + (done ? '✓ ' : '') + esc(o.label) + '</strong><small>' +
            o.progress + '/' + o.target + '</small></div>' +
            (!done ? navigate(o.page, routes[o.page] || "Open") + (o.page === "equipment" ? navigate("armory","Armory") : '') : '') +
            '</div>';
        }).join('') + '</div>' : '') +
        (ch.ready && ch.objectives.length ? '<p>' + esc(ch.conclusion) + '</p>' : '') +
        button(ch.ready ? ch.button : "Complete objectives to continue", 'data-ui="story-advance" data-chapter="' +
          esc(ch.id) + '"' + disabled(!ch.ready || isBusy()), "gold") + '</section>';
    }
    return heading("", "Quests", "") + '<div class="stack" data-story-journal>' + content +
      renderStoryQuests(story) + renderDailyMissions() + renderStoryJournal(story) + '</div>';
  }
  function renderJob() {
    const state = ctx.getState();
    const w = state.player.work;
    return heading("", "Occupation", "") +
      panel("Work Stats", "",
        characterRow("Manual", w.manual) +
        characterRow("Intelligence", w.intelligence) +
        characterRow("Endurance", w.endurance) +
        characterRow("Shifts completed", w.shifts));
  }
  function renderTraining() {
    const state = ctx.getState();
    const pending = ctx.getPending();
    const expandedUniversitySchool = ctx.getExpandedUniversitySchool();
    const hall = state.training_hall || { schools: [], active: null };
    const studies = hall.active;
    const studying = studies ? (() => {
      const school = hall.schools.find(item => item.id === studies.school);
      const course = school && school.courses[studies.index];
      const total = studies.duration_minutes || (course ? course.days : 1) * 1440;
      const remaining = Math.max(0, Number(studies.remaining_minutes) || 0);
      const elapsed = Math.min(total, Math.max(0, total - remaining));
      const name = course ? course.name : pretty(studies.school);
      return '<section class="university-progress" aria-label="Current university course">' +
        '<strong>Studying ' + esc(name) + '</strong>' +
        '<time class="university-countdown" role="timer" aria-live="off" ' +
        'data-university-countdown="true" ' + ctx.timerAttrs('', remaining * 60) +
        '>' + esc(ctx.timerText(remaining * 60)) + ' remaining</time>' +
        '<progress class="university-progress-meter" value="' + elapsed +
        '" max="' + total + '" data-total-minutes="' + total +
        '" aria-label="' + esc(name) + ' course progress"></progress>' +
        '<small class="university-progress-percent">' +
        Math.floor(elapsed * 100 / total) + '% complete</small>' +
        '</section>';
    })() : '';
    const tiles = hall.schools.map(school => {
      const schoolActive = Boolean(studies && studies.school === school.id);
      const courses = school.courses.map((course, index) => {
        const activeCourse = schoolActive && studies.index === index;
        const fee = Number(course.tuition);
        const blocked = pending || isBusy() || state.player.gold < fee || !course.available;
        const action = course.completed ? chip("Completed") :
          activeCourse ? chip("In progress") :
          button("Enroll · " + money(fee),
            'data-ui="course-enroll" data-school="' + esc(school.id) +
            '" data-index="' + index + '"' + disabled(blocked), "secondary");
        return '<div class="university-course' +
          (activeCourse ? ' is-active' : '') + '"><div><strong>' +
          esc(course.name) + '</strong><small>' +
          (activeCourse ? 'In progress' : (course.effective_days ?? course.days) + ' days') +
          ' · +' + course.stat_bonus + ' ' + esc(pretty(school.stat)) +
          '</small></div>' + action + '</div>';
      }).join('');
      return '<details class="university-school' +
        (schoolActive ? ' is-active' : '') + '" data-university="' +
        esc(school.id) + '"' +
        (expandedUniversitySchool === school.id ? ' open' : '') +
        '><summary><span><strong>' +
        esc(school.name) + '</strong><small>' +
        school.completed + ' of ' + school.total + ' courses completed</small></span>' +
        '<span class="university-expand" aria-hidden="true">⌄</span></summary>' +
        '<div class="university-school-body">' +
        ((school.capstone_perk || school.martial_perk) ?
          '<p class="small">Graduation bonus' +
          (school.capstone_perk ? ': +' + school.capstone_perk.bonus +
            ' ' + esc(pretty(school.capstone_perk.stat)) : '') +
          (school.martial_perk ? (school.capstone_perk ? ' · +' : ': +') +
            school.martial_perk.bonus + ' ' +
            esc(pretty(school.martial_perk.stat)) : '') + '</p>' : '') +
        courses + '</div></details>';
    }).join('');
    return heading("", "University", "") + studying +
      '<div class="university-grid">' + tiles + '</div>';
  }
  function renderTavern() {
    const state = ctx.getState();
    // The entrance scene is deliberately separate from the services inside.
    if (state.player.story?.dialogue?.node === "unopened") return "";
    const t = state.tavern || {};
    const remaining = t.room_cooldown_remaining || 0;
    const status = '<p class="small" data-tavern-status="room"' +
      (remaining ? '>' + 'Another room in ' + esc(dur(remaining)) + '.' : ' hidden>') + '</p>';
    const cutoff = t.mead_remaining <= 0;
    return heading("", state.wilderness?.village ? "Elin’s Tavern" : "Wayfarer's Tavern", "") +
      '<div class="stack">' +
      panel("Rent a room", "",
        '<p>Temporarily enhance stat recovery</p>' +
        '<p class="small" data-tavern-status="rested"' + (state.player.rested?.bonus_pct ? '>' + esc(state.player.rested.status) + ' · ' + state.player.rested.effort_remaining + ' efforts remaining' : ' hidden>') + '</p>' +
        '<p class="small" data-tavern-status="rest-cooldown"' + (state.player.rested?.cooldown_remaining ? '>Rested condition can be refreshed in ' + esc(dur(state.player.rested.cooldown_remaining)) + '.' : ' hidden>') + '</p>' +
        status +
        button("Rent room · " + money(t.room_price || 12),
          'data-ui="tavern-room"' +
          disabled(!t.room_available || isBusy()), "secondary")) +
      panel("Mug of mead", "",
        '<p>Enjoy a mug of mead.</p>' +
        '<p class="small" data-tavern-status="mead">' +
        (cutoff ? 'You are cut off.' :
          t.mead_remaining + ' of ' + t.mead_limit + ' drinks remaining.') + '</p>' +
        button(cutoff ? "Cut off" : "Buy mead · " + money(t.mead_price || 3),
          'data-ui="tavern-mead"' + disabled(!t.mead_available || isBusy()),
          "secondary")) +
      '</div>';
  }

  // Update the tavern in place as the recovery bonus, rental cooldown and
  // daily drink allowance change. Keep button nodes stable while hovered.
  function refreshTavern(root) {
    const frame = document.createElement("div");
    frame.innerHTML = renderTavern();
    for (const selector of [
      '[data-tavern-status="room"]', '[data-tavern-status="mead"]',
      '[data-tavern-status="rested"]', '[data-tavern-status="rest-cooldown"]',
      '[data-ui="tavern-room"]', '[data-ui="tavern-mead"]',
    ]) {
      const old = root.querySelector(selector), fresh = frame.querySelector(selector);
      if (!old || !fresh) continue;
      if (old.textContent !== fresh.textContent) old.textContent = fresh.textContent;
      if (old.hidden !== fresh.hidden) old.hidden = fresh.hidden;
      if (old.disabled !== fresh.disabled) old.disabled = fresh.disabled;
    }
  }

  return { renderStables, renderChurch, renderTrack, renderHarbor,
    renderGuilds, renderMerits, renderCityHall, renderJob, renderTraining, renderTavern, refreshTavern };
}

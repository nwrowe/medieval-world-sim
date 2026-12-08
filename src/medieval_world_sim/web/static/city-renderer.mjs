/* A deterministic 2.5D SVG renderer. All art is constructed in city coordinates;
 * no external images, canvas, WebGL or runtime game APIs are needed. */
import {MAP_SERVICE_NAMES} from "./city-layouts.mjs";
export const escapeXml = value => String(value ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&apos;"}[c]));
const f = n => Number(n.toFixed(2));
const rad = d => d*Math.PI/180;
const dist = (a,b) => Math.hypot(a[0]-b[0],a[1]-b[1]);
const lerp=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
const safeColor = (s,fallback="#9a7960") => /^#[\da-f]{6}$/i.test(s||"") ? s : fallback;
function shade(color,amount) {
  const n=parseInt(safeColor(color).slice(1),16);
  return "#"+[n>>16,(n>>8)&255,n&255].map(v=>Math.max(0,Math.min(255,Math.round(v*amount))).toString(16).padStart(2,"0")).join("");
}
export function random(seed) {
  let n=seed>>>0;
  return ()=>{n=(Math.imul(n,1664525)+1013904223)>>>0;return n/4294967296;};
}
export function projection(camera) {
  const a=rad(camera.angle), e=rad(camera.elevation), s=camera.scale, [ox,oy]=camera.origin;
  return {
    project: ([x,y,z=0])=>[f(ox+s*(x*Math.cos(a)-y*Math.sin(a))),f(oy+s*((x*Math.sin(a)+y*Math.cos(a))*Math.sin(e)-z*Math.cos(e)))],
    unproject: ([x,y],z=0)=>{
      const u=(x-ox)/s, v=((y-oy)/s+z*Math.cos(e))/Math.sin(e);
      return [f(u*Math.cos(a)+v*Math.sin(a)),f(-u*Math.sin(a)+v*Math.cos(a))];
    }
  };
}
export function elevationAt(layout,x,y) {
  return Math.max(0,...layout.hills.map(h=>h.height*Math.max(0,1-(Math.hypot(x-h.x,y-h.y)/h.r)**2)**2));
}
export function inPolygon(point, polygon) {
  let inside=false;
  for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){
    const a=polygon[i], b=polygon[j];
    if((a[1]>point[1])!==(b[1]>point[1]) && point[0]<(b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0])inside=!inside;
  }
  return inside;
}
function segments(lines){
  return lines.flatMap(l=>l.points.slice(1).map((b,i)=>{
    const a=l.points[i],dx=b[0]-a[0],dy=b[1]-a[1];
    return {x:a[0],y:a[1],dx,dy,len:dx*dx+dy*dy,width:l.width||0,angle:Math.atan2(dy,dx)*180/Math.PI};
  }));
}
function segmentDistanceSquared(p,s){
  const x=p[0]-s.x,y=p[1]-s.y,t=s.len?Math.max(0,Math.min(1,(x*s.dx+y*s.dy)/s.len)):0;
  return (x-s.dx*t)**2+(y-s.dy*t)**2;
}
function nearestSegment(lines,p){
  let best=null,distance=Infinity;
  for(const s of lines){const d=segmentDistanceSquared(p,s);if(d<distance){distance=d;best=s;}}
  return {distance:Math.sqrt(distance),angle:best?.angle||0,width:best?.width||0};
}
export function nearestRoad(layout,p){return nearestSegment(segments(layout.roads),p);}
// River width is measured in local world units, so wet terrain stays clear
// of houses, trees and field plots regardless of the viewing angle.
export function riverClearance(layout,p){
  return Math.min(Infinity,...segments(layout.rivers||[]).map(s=>Math.sqrt(segmentDistanceSquared(p,s))-s.width/2));
}
const footprintRadius = b => Math.hypot(b.w,b.d)/2;
const hash = value => [...String(value)].reduce((n,c)=>Math.imul(n^c.charCodeAt(0),16777619)>>>0,2166136261);
const STONE_KINDS=new Set(["castle","cathedral","academy","hall","forge","barracks","tower"]);
function buildingMaterial(b){return (["plaster","timber","stone"].includes(b.material)?b.material:null)||(b.timber||["tavern","workshop","stable"].includes(b.kind)?"timber":STONE_KINDS.has(b.kind)?"stone":"plaster");}
function roofing(b){return (["thatch","clay","slate"].includes(b.roofMaterial)?b.roofMaterial:null)||(b.kind==="tower"||b.kind==="castle"||b.kind==="cathedral"||b.kind==="academy"?"slate":b.roof?"clay":"thatch");}
const THATCH=["#b49159","#a58a55","#b39a65","#9c8555","#c0a16b"];
const CLAY=["#a0644c","#a97152","#935d47","#b17d5c"];
const SLATE=["#697572","#6e7777","#77796c","#5e686b"];
export function generateDistricts(layout) {
  const rng=random(layout.seed), occupied=[...layout.landmarks,...layout.extras].filter(b=>!["ship","pier"].includes(b.kind));
  const result=[], roads=segments(layout.roads),walls=segments(layout.walls),radii=occupied.map(footprintRadius),gardens=layout.scenery.filter(s=>s.kind==="garden"),gardenEdges=segments(gardens.map(g=>({points:[...g.polygon,g.polygon[0]]})));
  for(const district of layout.districts){
    const xs=district.polygon.map(p=>p[0]),ys=district.polygon.map(p=>p[1]);
    const [lx,hx,ly,hy]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
    for(let attempt=0,placed=0;attempt<district.count*140&&placed<district.count;attempt++){
      const x=lx+rng()*(hx-lx),y=ly+rng()*(hy-ly), p=[x,y];
      const w=district.min+rng()*(district.max-district.min),d=w*(.60+rng()*.35);
      const radius=Math.hypot(w,d)/2;
      if(!inPolygon(p,district.polygon)||!inPolygon(p,layout.land)||riverClearance(layout,p)<radius+4||gardens.some(g=>inPolygon(p,g.polygon))||gardenEdges.some(s=>segmentDistanceSquared(p,s)<(radius+1)**2))continue;
      const road=nearestSegment(roads,p);
      if(roads.some(s=>segmentDistanceSquared(p,s)<(s.width/2+radius+2)**2)||walls.some(s=>segmentDistanceSquared(p,s)<(radius+10)**2)||
         occupied.some((o,i)=>(x-o.x)**2+(y-o.y)**2<(radius+radii[i]+1.3)**2))continue;
      const house={id:district.id+"-"+placed,kind:"house",x:f(x),y:f(y),w:f(w),d:f(d),
        h:f(w*(.68+rng()*.38)),angle:f(road.angle+(rng()-.5)*14),
        roof:layout.palette.roof[Math.floor(rng()*layout.palette.roof.length)],
        timber:rng()>.63,chimney:rng()>.6};
      // Independent decoration stream keeps lot positions and sizes fixed.
      const decoration=random(hash(house.id)+layout.seed),v=decoration();
      house.roofMaterial=v<.61?"thatch":v<.86?"clay":"slate";
      const colors=layout.palette[house.roofMaterial]||(house.roofMaterial==="thatch"?THATCH:house.roofMaterial==="clay"?CLAY:SLATE);
      house.roof=colors[Math.floor(decoration()*colors.length)];
      house.material=decoration()<.12?"stone":house.timber?"timber":"plaster";
      if(house.material==="stone")house.wall="#b2a68c";
      if(layout.geography?.biome==="desert"){
        house.flat=decoration()<.73;house.material="plaster";house.wall=decoration()<.5?"#d0ae81":"#c2a37a";
        house.roofMaterial="clay";house.roof="#a87951";
      }
      occupied.push(house);radii.push(footprintRadius(house));result.push(house);placed++;
    }
  }
  return result;
}
const ICONS={
  cityhall:"M-7 6V-2L0-7 7-2V6M-4 6V1H4V6M-7-2H7M0-7V-10",
  church:"M0-8V8M-6-2H6",training:"M0-5Q-4-8-8-6V5Q-3 3 0 6Q3 3 8 5V-6Q4-8 0-5V6",
  market:"M0-8V8M-7-5H7M-7-5l-4 8h8ZM7-5l-4 8h8ZM-5 8H5",
  bounties:"M-6-8H6V8L0 5-6 8ZM-3-3H3M-3 1H3M0-6V-5",
  companies:"M-8-4H8V7H-8ZM-3-4V-8H3V-4M-8 1H8M-2 1V4H2V1",
  tavern:"M-6-7H4V5Q4 8 0 8H-2Q-6 8-6 5ZM4-5H8V2H4M-3-4V5M0-4V5",
  job:"M-6-8H6V8H-6ZM-3-3H3M-3 0H3M-3 3H3",
  armory:"M0-9L8-5V1Q6 7 0 9Q-6 7-8 1V-5Z",
  mercenary:"M-8-8L5 5M-8-8V-2M-8-8H-2M2 8L8 2M8-8L-5 5M8-8H2M8-8V-2M-8 2L-2 8",
  "training-yard":"M-8 7L7-8M3-8H7V-4M-7-1L1 7M-8 7L-4 3M-4 7L0 3",
  "caravan-contracts":"M-9 3V-5H6L9 3ZM-6 3a3 3 0 1 0 0 6a3 3 0 1 0 0-6M5 3a3 3 0 1 0 0 6a3 3 0 1 0 0-6",
  track:"M-7 8H7M-6 5L-2-1-5-3-1-8 6-4 4 2 7 5Z",
  gathering:"M0 8V-6M0 2Q-9 1-8-6Q-1-6 0 2M0 0Q9-1 8-8Q2-7 0 0",
  investigation:"M-7 0a7 7 0 1 0 14 0a7 7 0 1 0-14 0M-3 0H3M0-3V3",
  harbor:"M0-6V8M-4-1H4M-8 2V5Q0 12 8 5V2M0-6a2 2 0 1 0 0-4a2 2 0 1 0 0 4"
};

export function renderCitySvg(layout,{services=null,locked=false,markers=true,editor=false}={}) {
  const p=layout.palette, ink=safeColor(p.ink), {project}=projection(layout.camera), ground=(x,y)=>elevationAt(layout,x,y);
  const point=(x,y,z=0)=>project([x,y,z]);
  const points=arr=>arr.map(v=>point(...v).join(",")).join(" ");
  const poly=(arr,fill,stroke=ink,sw=.85,extra="")=>'<polygon points="'+points(arr)+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width="'+sw+'" '+extra+'/>';
  const line=(arr,color,width=1,extra="")=>'<polyline points="'+points(arr)+'" fill="none" stroke="'+color+'" stroke-width="'+width+'" stroke-linejoin="round" stroke-linecap="round" '+extra+'/>';
  const circle=(x,y,r,fill,stroke="none",extra="")=>'<circle cx="'+f(x)+'" cy="'+f(y)+'" r="'+f(r)+'" fill="'+fill+'" stroke="'+stroke+'" '+extra+'/>';
  const plane=(arr)=>arr.map(([x,y,z])=>[x,y,z??ground(x,y)]);
  const gpoly=(arr,color,stroke="none",sw=0,extra="")=>poly(plane(arr),color,stroke,sw,extra);
  const gline=(arr,color,width,extra="")=>line(plane(arr),color,width,extra);
  const rng=random(layout.seed+113), art=[], shadows=[];
  const add=(id,x,y,markup,bias=0)=>art.push({id,depth:point(x,y,0)[1]+bias,markup});
  const local=(b,z0=b.zBase??ground(b.x,b.y))=>(x,y,z=0)=>{
    const a=rad(b.angle||0);
    return [b.x+x*Math.cos(a)-y*Math.sin(a),b.y+x*Math.sin(a)+y*Math.cos(a),z0+z];
  };
  const rect=(b,w=b.w,d=b.d,z=0)=>[[-w/2,-d/2,z],[w/2,-d/2,z],[w/2,d/2,z],[-w/2,d/2,z]];
  function shadow(b){
    const t=local(b,ground(b.x,b.y));
    shadows.push(poly(rect(b,b.w+8,b.d+7).map(([x,y,z])=>{const v=t(x+5,y+6,z);return [v[0],v[1],ground(v[0],v[1])];}), "#5b5847","none",0,'opacity=".18"'));
  }
  // Batch surface engravings into a few paths: fine detail without thousands
  // of individual SVG nodes. All marks are projected from the physical plane.
  const strokes=(lines,color,width,opacity=1)=>{
    const d=lines.filter(l=>l.length>1).map(l=>l.map((v,i)=>(i?"L":"M")+project(v).join(" ")).join("")).join("");
    return d?'<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" stroke-linejoin="round" opacity="'+opacity+'"/>':"";
  };
  function masonry(a,c,A,C,color,{rowHeight=5,block=10,offset=0}={}){
    const w=dist(a,c),h=(Math.abs(A[2]-a[2])+Math.abs(C[2]-c[2]))/2;
    if(w<.2||h<.2)return "";
    const surface=(u,v)=>lerp(lerp(a,c,u),lerp(A,C,u),v);
    const rows=Math.max(1,Math.ceil(h/rowHeight)),cols=Math.max(1,Math.ceil(w/block)),joints=[],highlights=[],patches=[[],[]];
    const rnd=random(hash(a.map(f).join(",")+":"+c.map(f).join(","))+offset);
    for(let r=0;r<rows;r++){
      const v=r/rows,v2=(r+1)/rows;
      if(r){joints.push([surface(0,v),surface(1,v)]);highlights.push([surface(0,v+.11/rows),surface(1,v+.11/rows)]);}
      const cuts=[0];
      for(let k=0;k<=cols;k++){
        const u=(k+(r%2?.5:0)+(rnd()-.5)*.19)/cols;
        if(u>.035&&u<.965)cuts.push(u);
      }
      cuts.push(1);
      for(let k=1;k<cuts.length-1;k++)joints.push([surface(cuts[k],v),surface(cuts[k]+(rnd()-.5)*.07/cols,v2)]);
      for(let k=1;k<cuts.length;k++){
        const chance=rnd(),u=cuts[k-1],u2=cuts[k];
        if(chance<.28&&u2-u>.08)patches[chance<.13?0:1].push([surface(u+.008,v+.04/rows),surface(u2-.008,v+.04/rows),surface(u2-.008,v2-.04/rows),surface(u+.008,v2-.04/rows)]);
      }
    }
    const mottled=patches.map((group,i)=>group.length?'<path d="'+group.map(g=>g.map((v,j)=>(j?"L":"M")+project(v).join(" ")).join("")+"Z").join("")+'" fill="'+shade(color,i?1.08:.90)+'" opacity=".68"/>':"").join("");
    return mottled+strokes(joints,shade(color,.58),.42,.74)+strokes(highlights,shade(color,1.26),.32,.65);
  }
  // The same recessed-opening primitive works on both timber cottages and
  // ashlar façades. Stone arches use individual voussoir joints.
  function opening(surface,u,du,bottom,top,color,{arched=false,door=false,shutters=false,glass=false}={}){
    const arch=arched?Math.min((top-bottom)*.36,2.5):0;
    const shape=(x,width,y,z)=>[[x-width,y],[x+width,y],[x+width,z-arch],...(arched?Array.from({length:7},(_,k)=>[x+width*Math.cos(k*Math.PI/6),z-arch+arch*Math.sin(k*Math.PI/6)]):[[x+width,z],[x-width,z]]),[x-width,z-arch]].map(v=>surface(...v));
    let out=poly(shape(u,du*1.26,bottom-.45,top+.62),shade(color,1.22),shade(color,.62),.42)
      +poly(shape(u,du,bottom,top),door?"#5f4937":glass?"#596866":"#49443a",ink,.42);
    if(door){
      out+=strokes([-0.55,0,.55].map(t=>[surface(u+t*du,bottom),surface(u+t*du,top-arch*.8)]),"#9a7f58",.35,.82);
      out+=line([surface(u-du,bottom+(top-bottom)*.36),surface(u+du,bottom+(top-bottom)*.36)],"#473b31",.6);
    }else{
      if(shutters)for(const sign of [-1,1]){
        const a=u+sign*du*1.08,b=u+sign*du*1.7;
        out+=poly([surface(a,bottom),surface(b,bottom+.18),surface(b,top-.3),surface(a,top)],"#7c8066",ink,.32)
          +line([surface((a+b)/2,bottom+.3),surface((a+b)/2,top-.5)],"#b6ae84",.33);
      }
      out+=line([surface(u,bottom),surface(u,top-arch*.15)],shade(color,1.19),.52);
      out+=line([surface(u-du,bottom+(top-bottom)*.48),surface(u+du,bottom+(top-bottom)*.48)],shade(color,1.13),.47);
      if(glass)out+=line([surface(u-du*.78,bottom+.4),surface(u-du*.78,top-arch-.2)],"#a9b3a0",.33);
      out+=line([surface(u-du*1.38,bottom-.55),surface(u+du*1.38,bottom-.55)],shade(color,.67),.7);
    }
    return out;
  }
  function roofTexture(eaveA,eaveB,ridgeA,ridgeB,color,material,seed){
    const w=dist(eaveA,eaveB),d=Math.hypot(eaveA[0]-ridgeA[0],eaveA[1]-ridgeA[1],eaveA[2]-ridgeA[2]);
    const at=(u,v)=>lerp(lerp(eaveA,eaveB,u),lerp(ridgeA,ridgeB,u),v);
    const dark=[],light=[],rnd=random(seed);
    if(material==="thatch"){
      // Brushed straw follows the fall of the roof, with layered eave ends.
      const n=Math.max(9,Math.ceil(w/1.3));
      for(let k=0;k<n;k++){
        const u=(k+.25+rnd()*.5)/n,v=.44+rnd()*.48,drift=(rnd()-.5)*.65/n;
        dark.push([at(u,.015),at(u+drift,v*.53),at(u,v)]);
        light.push([at(Math.min(.99,u+.38/n),.05+rnd()*.3),at(Math.min(.99,u+.38/n),.8+rnd()*.17)]);
      }
      for(let j=0;j<3;j++){
        const v=.05+j*.105;
        dark.push(Array.from({length:n+1},(_,k)=>at(k/n,v+(rnd()-.5)*.05)));
      }
      return strokes(dark,shade(color,.66),.37,.67)+strokes(light,shade(color,1.28),.36,.85);
    }
    const courses=Math.max(3,Math.ceil(d/(material==="slate"?2.5:3.3))),tiles=Math.max(3,Math.ceil(w/(material==="slate"?3.6:4.1)));
    for(let r=0;r<courses;r++){
      const v=r/courses,v2=(r+1)/courses;
      if(r){dark.push([at(0,v),at(1,v)]);light.push([at(0,v+.12/courses),at(1,v+.12/courses)]);}
      for(let k=0;k<=tiles;k++){
        const u=(k+(r%2?.5:0))/tiles;
        if(u>0&&u<1){
          dark.push([at(u,v),at(u,v2)]);
          if(material==="clay"&&u+.34/tiles<1)light.push([at(u+.34/tiles,v),at(u+.34/tiles,v2)]);
        }
      }
    }
    return strokes(dark,shade(color,.58),.4,.68)+strokes(light,shade(color,1.3),.32,.71);
  }
  function house(b,{flat=false,wallColor=null,roofColor=null,detail=true}={}){
    const t=local(b), w=b.w,d=b.d,h=b.h,material=buildingMaterial(b),roofMaterial=roofing(b);
    const wall=safeColor(wallColor||b.wall||(material==="stone"?p.stone:material==="timber"?"#cbb68e":"#cfbd99"));
    const roof=safeColor(roofColor||b.roof||(roofMaterial==="thatch"?THATCH[hash(b.id)%THATCH.length]:roofMaterial==="slate"?SLATE[0]:p.roof[0]));
    const base=rect(b).map(v=>t(...v)), top=rect(b,w,d,h).map(v=>t(...v));
    let out="";
    const visible=[];
    for(let i=0;i<4;i++){
      const j=(i+1)%4,a=project(base[i]),c=project(base[j]);
      if(c[0]<a[0]-.01)visible.push(i);
    }
    for(const i of visible){
      const j=(i+1)%4, a=base[i], c=base[j], l=dist(a,c);
      const color=shade(wall,i===1||i===3?.82:1.04);
      if(!b.raisedStructure){
        const foot=v=>[v[0],v[1],Math.min(v[2],ground(v[0],v[1]))];
        const fa=foot(a),fc=foot(c);
        if(a[2]-fa[2]>.45||c[2]-fc[2]>.45){
          const foundation=shade(p.stone,.8);
          out+=poly([fa,fc,c,a],foundation,ink,.6)+masonry(fa,fc,a,c,foundation,{rowHeight:3.2,block:7});
        }
      }
      out+=poly([a,c,top[j],top[i]],color,ink,.72,'data-wall-material="'+material+'"');
      if(!detail)continue;
      function facade(u,z){const v=lerp(a,c,u);v[2]+=z;return v;}
      if(material==="stone")out+=masonry(a,c,top[i],top[j],color,{rowHeight:3.6,block:6.6});
      else{
        // Stone plinth and corner quoins underneath limewashed or framed walls.
        const plinth=Math.min(2.7,h*.19),pa=facade(0,plinth),pc=facade(1,plinth);
        out+=poly([a,c,pc,pa],shade(color,.77),ink,.32)+masonry(a,c,pa,pc,shade(color,.77),{rowHeight:2,block:4});
        if(material==="timber"){
          const count=Math.max(1,Math.round(l/8));
          const beams=[[facade(0,plinth),facade(1,plinth)],[facade(0,h*.51),facade(1,h*.51)],[facade(0,h-.45),facade(1,h-.45)]];
          for(let k=0;k<=count;k++)beams.push([facade(k/count,plinth),facade(k/count,h)]);
          for(let k=0;k<count;k++)beams.push([facade(k/count,h*.51),facade((k+1)/count,h-.5)]);
          out+=strokes(beams,"#72543d",.85,.9);
        }else for(let z=plinth+3;z<h-1;z+=4){
          const u=Math.min(.2,3/l);
          out+=line([facade(0,z),facade(u,z)],shade(color,.78),.42);
          out+=line([facade(1-u,z),facade(1,z)],shade(color,.78),.42);
        }
      }
      const cathedral=b.architecture==="church",bell=b.architecture==="bell-tower";
      const rows=bell?[h*.76]:cathedral?[h*.56]:h>25?[h*.32,h*.72]:[h*.64],count=Math.max(1,Math.floor(l/(cathedral?13:material==="stone"?9:10)));
      const hasDoor=b.doorFace!=null?i===b.doorFace:i===2||visible.length===1;
      for(const row of rows)for(let k=0;k<count;k++){
        const u=(k+.5)/count,du=Math.min(bell?.23:.115,(cathedral||bell?2.6:1.9)/l),hh=bell?Math.min(6,h*.15):cathedral?Math.min(9,h*.31):Math.min(4.1,h*.155);
        if(hasDoor&&row<h*.4&&Math.abs(u-.5)<.2)continue;
        out+=opening(facade,u,du,row-hh,row+hh,color,{arched:material==="stone",glass:material==="stone",shutters:material!=="stone"&&l>=12});
      }
      if(hasDoor)out+=opening(facade,.5,Math.min(bell?.28:.13,(bell?4.7:3.1)/l),.05,Math.min(h*.43,bell?15:10),color,{arched:material==="stone",door:true});
      if(cathedral&&l>30){
        // Projecting stone buttresses frame the nave windows.
        for(let k=1;k<count;k++){
          const u=k/count,du=Math.min(.045,1.5/l);
          const dx=(c[1]-a[1])/l*2.8,dy=(a[0]-c[0])/l*2.8;
          const extend=v=>[v[0]+dx,v[1]+dy,v[2]];
          out+=poly([facade(u-du,0),extend(facade(u-du,0)),extend(facade(u-du,h*.65)),facade(u-du,h*.8)],shade(color,.78),ink,.4);
          out+=poly([extend(facade(u-du,0)),extend(facade(u+du,0)),extend(facade(u+du,h*.65)),extend(facade(u-du,h*.65))],shade(color,.94),ink,.45);
          out+=poly([extend(facade(u-du,h*.65)),extend(facade(u+du,h*.65)),facade(u+du,h*.8),facade(u-du,h*.8)],shade(color,1.17),ink,.4);
        }
      }
    }
    if(flat){
      out+=poly(top,shade(wall,1.06),ink,.85);
      if(b.battlement){
        const tRect=rect(b,w-4.6,d-4.6,h).map(v=>t(...v));
        const paving=[];
        for(let i=1;i<Math.ceil(w/10);i++){const u=i/Math.ceil(w/10);paving.push([lerp(tRect[0],tRect[1],u),lerp(tRect[3],tRect[2],u)]);}
        out+=strokes(paving,shade(wall,.8),.5,.64);
        for(const i of [0,1,2,3].sort((a,b)=>Number(visible.includes(a))-Number(visible.includes(b)))){
          const j=(i+1)%4,n=Math.max(1,Math.round(dist(top[i],top[j])/7.5));
          for(let k=0;k<n;k++){
            const u=k/n,m=(k+.64)/n,v=(k+1)/n,strip=(a,b)=>[lerp(top[i],top[j],a),lerp(top[i],top[j],b),lerp(tRect[i],tRect[j],b),lerp(tRect[i],tRect[j],a)];
            out+=parapet(strip(u,m),wall,2.8,3.4)+parapet(strip(m,v),wall,2.8);
          }
        }
      }
      return out;
    }
    const over=roofMaterial==="thatch"?1.8:1.15,rise=b.roofRise??Math.max(4,Math.min(d*(roofMaterial==="thatch"?.55:.43),h*.82));
    const ridge=[t(-w/2-over,0,h+rise),t(w/2+over,0,h+rise)];
    const eaves=rect(b,w+over*2,d+over*2,h).map(v=>t(...v));
    out+=poly([eaves[0],eaves[3],ridge[0]],shade(wall,.88),ink,.65)+poly([eaves[1],eaves[2],ridge[1]],shade(wall,.95),ink,.65);
    const panels=[{a:eaves[0],b:eaves[1],i:0},{a:eaves[3],b:eaves[2],i:1}].sort((a,b)=>project(a.a)[1]+project(a.b)[1]-project(b.a)[1]-project(b.b)[1]);
    for(const {a,b:edge,i} of panels){
      const color=shade(roof,i?.79:1.10),bottom=[a,edge].map(v=>[v[0],v[1],v[2]-(roofMaterial==="thatch"?1.75:.9)]);
      out+=poly([a,edge,bottom[1],bottom[0]],shade(roof,.61),ink,.42);
      out+=poly([a,edge,ridge[1],ridge[0]],color,ink,.74,'data-roof-material="'+roofMaterial+'"');
      out+=roofTexture(a,edge,ridge[0],ridge[1],color,roofMaterial,hash(b.id)+i);
      if(roofMaterial==="thatch"){
        // Uneven cut straw ends make the thick edge visibly different from a tiled eave.
        const n=Math.max(8,Math.round(dist(a,edge)/1.1)),rnd=random(hash(b.id)+i+172),ends=[];
        for(let k=0;k<n;k++){
          const u=(k+.5)/n,v=lerp(a,edge,u);
          ends.push([raised(v,.2),raised(v,-1.1-rnd()*.9)]);
        }
        out+=strokes(ends,shade(roof,.71),.4,.91);
      }
      out+=line([a,edge],shade(roof,.68),roofMaterial==="thatch"?1.15:.76);
    }
    out+=line(ridge,shade(roof,.60),roofMaterial==="thatch"?1.8:1.2)+line(ridge.map(v=>[v[0],v[1],v[2]+.55]),shade(roof,1.23),.7);
    if(b.chimney){
      const q={...b,x:t(w*.27,d*.15)[0],y:t(w*.27,d*.15)[1],w:4,d:4,h:6};
      const tt=local(q,t(0,0,h+rise*.6)[2]);
      const lower=rect(q).map(v=>tt(...v)),upper=rect(q,4,4,6).map(v=>tt(...v));
      for(const i of [1,2]){const j=(i+1)%4,c=i===1?"#8e7160":"#a38a71";out+=poly([lower[i],lower[j],upper[j],upper[i]],c,ink,.5)+masonry(lower[i],lower[j],upper[i],upper[j],c,{rowHeight:2,block:3});}
      out+=poly(rect(q,5,5,6).map(v=>tt(...v)),"#9f8a6b",ink,.5)+poly(rect(q,2.7,2.7,6.1).map(v=>tt(...v)),"#544737",ink,.35);
    }
    return out;
  }
  function tower(b,roofed=true){
    const t=local(b),r=b.w/2,h=b.h,roof=safeColor(b.roof||"#697775"),sides=16,turn=2*Math.PI/sides;
    const ring=(z,scale=1)=>Array.from({length:sides},(_,i)=>t(Math.cos((i+.5)*turn)*r*scale,Math.sin((i+.5)*turn)*r*scale,z));
    const low=ring(0),high=ring(h),wall=safeColor(b.wall||p.stone);
    let out="",entrances=new Map();
    for(const entry of b.entries||[]){
      const theta=rad(entry.angle-(b.angle||0)),face=((Math.round(theta/turn)-1)%sides+sides)%sides;
      entrances.set(face,entry.z);
    }
    for(let i=0;i<sides;i++){
      const j=(i+1)%sides;
      if(project(low[j])[0]>=project(low[i])[0])continue;
      const c=shade(wall,.80+.22*(.5+.5*Math.cos((i+.5)*turn+rad(b.angle||0))));
      out+=poly([low[i],low[j],high[j],high[i]],c,shade(c,.73),.38)+masonry(low[i],low[j],high[i],high[j],c,{rowHeight:4.2,block:5.8,offset:i});
      const cut=(u,z)=>{const q=lerp(low[i],low[j],u);q[2]+=z;return q;};
      if(entrances.has(i)){
        const z=entrances.get(i);out+=opening(cut,.5,.39,z,Math.min(h-.8,z+10),c,{arched:true,door:true});
      }else if(i%2===0&&h>14){
        out+=opening(cut,.5,.16,h*.52,h*.73,c,{arched:true,glass:false});
      }
    }
    if(roofed){
      const rim=ring(h,1.11),peak=t(0,0,h+r*1.14);
      const faces=rim.map((v,i)=>[v,rim[(i+1)%sides],peak]).sort((a,b)=>a.reduce((s,v)=>s+project(v)[1],0)-b.reduce((s,v)=>s+project(v)[1],0));
      faces.forEach((v,i)=>{
        const c=shade(roof,.83+(i%5)*.06);
        out+=poly(v,c,shade(roof,.62),.55)+roofTexture(v[0],v[1],peak,peak,c,"slate",hash(b.id||"tower")+i);
      });
      out+=line([peak,t(0,0,h+r*1.14+(b.flag?16:6))],ink,.95);
      if(b.flag){
        const z=h+r*1.14+16,flag=[t(0,0,z),t(6,1,z-1),t(13,0,z-2),t(19,1,z-1),t(15,1,z-6),t(19,1,z-10),t(12,0,z-10),t(6,1,z-9),t(0,0,z-9)];
        out+=poly(flag,"#9c5140",ink,.55,'data-fortification="gate-flag"')
          +line([t(1,0,z-4),t(6,1,z-5),t(12,0,z-5)],"#d9b77b",.8)
          +line([t(5,1,z-1),t(5,1,z-9)],"#d9b77b",.8);
      }
    }else{
      out+=poly(high,shade(wall,1.03),ink,.7);
      const inner=ring(h,.73);
      for(let i=0;i<sides;i++){
        const j=(i+1)%sides,face=[high[i],high[j],inner[j],inner[i]],visible=project(high[j])[0]<project(high[i])[0];
        if(!visible)out+=parapet(face,wall,3.4,i%2===0?2.9:0);
      }
      for(let i=0;i<sides;i++){
        const j=(i+1)%sides;
        if(project(high[j])[0]<project(high[i])[0])out+=parapet([high[i],high[j],inner[j],inner[i]],wall,3.4,i%2===0?2.9:0);
      }
    }return out;
  }
  const component=(b,dx,dy,w,d,h,kind="house",more={})=>{
    const t=local(b),[x,y]=t(dx,dy);
    return {...b,x,y,w,d,h,kind,material:buildingMaterial(b),roofMaterial:roofing(b),...more};
  };
  const ordered=parts=>parts.sort((a,b)=>point(a.x,a.y)[1]-point(b.x,b.y)[1]).map(c=>c.kind==="tower"?tower(c,c.roofed!==false):house(c,{flat:c.flat,wallColor:c.wall,detail:c.detail!==false})).join("");
  function court(b,color="#c4ac7d"){
    const t=local(b),vs=rect(b).map(v=>t(...v));
    return gpoly(vs.map(v=>v.slice(0,2)),color,shade(color,.7),.65);
  }
  function timberBox(q,x,y,z,w,d,h,color="#a1875d"){
    const a=[q(x-w/2,y-d/2,z),q(x+w/2,y-d/2,z),q(x+w/2,y+d/2,z),q(x-w/2,y+d/2,z)],
      top=a.map(v=>raised(v,h));
    let out="";
    for(let i=0;i<4;i++){
      const j=(i+1)%4;if(project(a[j])[0]>=project(a[i])[0])continue;
      const c=shade(color,i%2?.79:.91);
      out+=poly([a[i],a[j],top[j],top[i]],c,ink,.5);
      const grain=[];
      for(let k=1;k<3;k++)grain.push([lerp(a[i],top[i],k/3),lerp(a[j],top[j],k/3)]);
      out+=strokes(grain,shade(c,.62),.36,.75);
    }
    return out+poly(top,shade(color,1.13),ink,.55)+line([lerp(top[0],top[1],.5),lerp(top[3],top[2],.5)],shade(color,.68),.4);
  }
  function timberPole(q,x,y,z0,z1,r,color="#88704b",cap=true){
    if(z1<=z0)return "";
    const ring=z=>Array.from({length:8},(_,i)=>q(x+r*Math.cos(i*Math.PI/4),y+r*Math.sin(i*Math.PI/4),z));
    const a=ring(z0),top=ring(z1);let out="";
    for(let i=0;i<8;i++){
      const j=(i+1)%8;if(project(a[j])[0]>=project(a[i])[0])continue;
      out+=poly([a[i],a[j],top[j],top[i]],shade(color,.84+(i%4)*.065),ink,.38)+line([lerp(a[i],a[j],.5),lerp(top[i],top[j],.5)],shade(color,1.3),.34);
    }
    if(cap)out+=poly(top,shade(color,1.26),ink,.45)+poly(top.map(v=>lerp(v,q(x,y,z1),.43)),"none",shade(color,.72),.34);
    return out;
  }
  function barrel(q,x,y,z,r=2.6,h=4.5){
    const ring=(k,zz)=>Array.from({length:10},(_,i)=>q(x+r*k*Math.cos(i*Math.PI/5),y+r*k*Math.sin(i*Math.PI/5),z+zz));
    const foot=ring(.76,0),belly=ring(1,h*.5),top=ring(.79,h);
    let out="";
    for(let i=0;i<10;i++){
      const j=(i+1)%10;if(project(foot[j])[0]>=project(foot[i])[0])continue;
      const k=shade("#a98859",.83+(i%4)*.08);
      out+=poly([foot[i],foot[j],belly[j],belly[i]],k,ink,.35)+poly([belly[i],belly[j],top[j],top[i]],k,ink,.35);
      for(const level of [.27,.73]){
        const u=level<.5?lerp(foot[i],belly[i],level*2):lerp(belly[i],top[i],(level-.5)*2),
              v=level<.5?lerp(foot[j],belly[j],level*2):lerp(belly[j],top[j],(level-.5)*2);
        out+=line([u,v],"#615744",.75);
      }
    }
    return out+poly(top,"#bd9f68",ink,.5)+line([q(x-r*.65,y,z+h),q(x+r*.65,y,z+h)],"#795f42",.4);
  }
  function amphitheater(b){
    const t=local(b),w=b.w,d=b.d,h=b.h,stone=safeColor(b.wall||p.stone),rx=w/2,ry=d/2;
    const ring=(s,z)=>Array.from({length:72},(_,i)=>t(rx*s*Math.cos(i*Math.PI/36),ry*s*Math.sin(i*Math.PI/36),z));
    const at=(s,a,z)=>t(rx*s*Math.cos(a),ry*s*Math.sin(a),z);
    // Flat sand arena for races, contests or public events. Two curved
    // banks rise around it, with broad entrances along the long axis.
    let out=poly(ring(1.035,.05),"#a39b73","none",0,'opacity=".56"')
      +poly(ring(.98,.14),"#b39c74",ink,.8)
      +poly(ring(.59,.24),"#c4aa7c","#9b805b",.8);
    const rnd=random(hash(b.id)+23),grit=[];
    for(let i=0;i<125;i++){
      const x=(rnd()-.5)*w*.57,y=(rnd()-.5)*d*.57;
      if((x/(rx*.56))**2+(y/(ry*.56))**2<1)grit.push([t(x,y,.27),t(x+.9+rnd(),y+.15,.27)]);
    }
    out+=strokes(grit,"#9b835d",.37,.45);
    const faces=[],count=5,rows=22,lo=.59,hi=1.0;
    const elevation=rad(layout.camera.elevation),angle=rad(layout.camera.angle);
    const depth=vs=>vs.reduce((n,[x,y,z])=>n+(x*Math.sin(angle)+y*Math.cos(angle))*Math.cos(elevation)+z*Math.sin(elevation),0)/vs.length;
    const addFace=(vs,markup)=>faces.push({depth:depth(vs),markup});
    const front=(a,c)=>project(c)[0]<project(a)[0];
    for(const start of [.44,Math.PI+.44]){
      const finish=start+Math.PI-.88;
      for(let k=0;k<rows;k++){
        const a=start+(finish-start)*k/rows,c=start+(finish-start)*(k+1)/rows,aisle=k===6||k===15;
        for(let r=0;r<count;r++){
          const inner=lo+(hi-lo)*r/count,outer=lo+(hi-lo)*(r+1)/count,z=h*(r+1)/count,prev=h*r/count;
          const A=at(inner,a,z),B=at(inner,c,z),C=at(outer,c,z),D=at(outer,a,z),floor=shade(stone,aisle?1.22:1.08+(k%3)*.021);
          // Inner vertical risers face the arena. Their horizontal stone
          // joints and the radial seams on treads read as cut seating blocks.
          const baseA=at(inner,a,prev),baseB=at(inner,c,prev);
          if(front(baseB,baseA)){
            const col=shade(stone,.78);
            addFace([baseA,baseB,B,A],poly([baseA,baseB,B,A],col,ink,.45)+masonry(baseA,baseB,A,B,col,{rowHeight:2.5,block:5}));
          }
          let detail=poly([A,B,C,D],floor,shade(stone,.65),.48,'data-arena-tier="'+(r+1)+'"');
          if(aisle)detail+=line([lerp(A,D,.49),lerp(B,C,.49)],shade(stone,.69),.5);
          else{
            detail+=line([lerp(A,D,.18),lerp(B,C,.18)],shade(stone,1.35),.52)
              +line([lerp(A,B,.5),lerp(D,C,.5)],shade(stone,.75),.32);
          }
          addFace([A,B,C,D],detail);
          if(k===0||k===rows-1){
            const v=k===0?a:c,F=at(inner,v,0),G=at(outer,v,0),P=at(inner,v,z),Q=at(outer,v,z),col=shade(stone,.86);
            addFace([F,G,Q,P],poly([F,G,Q,P],col,ink,.5)+masonry(F,G,P,Q,col,{rowHeight:3.5,block:6}));
          }
        }
        // Retaining wall on the outside of the bank, supporting the highest
        // seats, with masonry courses and a raised stone coping.
        const A=at(hi,a,0),B=at(hi,c,0),C=at(hi,c,h),D=at(hi,a,h);
        if(front(A,B)){
          const col=shade(stone,.82);
          addFace([A,B,C,D],poly([A,B,C,D],col,ink,.55)+masonry(A,B,D,C,col,{rowHeight:3.6,block:7}));
        }
        const topA=at(hi,a,h+2.4),topB=at(hi,c,h+2.4),insideA=at(.97,a,h+2.4),insideB=at(.97,c,h+2.4);
        addFace([D,C,topB,topA],poly([D,C,topB,topA],shade(stone,.93),ink,.45)+poly([topA,topB,insideB,insideA],shade(stone,1.2),ink,.45));
      }
    }
    out+=faces.sort((a,b)=>a.depth-b.depth).map(v=>v.markup).join("");
    // Two entrances remain open, with broad stone thresholds and capped
    // piers; neither seating bank interrupts the arena floor.
    for(const sign of [-1,1]){
      const x=sign*rx*.82;
      out+=poly([t(x-4,-ry*.23,.2),t(x+4,-ry*.23,.2),t(x+4,ry*.23,.2),t(x-4,ry*.23,.2)],"#c6b699",ink,.55);
      for(const y of [-ry*.34,ry*.34]){
        const a=[t(x-2.2,y-2.2),t(x+2.2,y-2.2),t(x+2.2,y+2.2),t(x-2.2,y+2.2)],top=a.map(v=>raised(v,4.8));
        for(let i=0;i<4;i++){
          const j=(i+1)%4;if(!front(a[i],a[j]))continue;
          const color=shade(stone,i%2?.84:.96);
          out+=poly([a[i],a[j],top[j],top[i]],color,ink,.5)+masonry(a[i],a[j],top[i],top[j],color,{rowHeight:2.2,block:4});
        }
        out+=poly([t(x-2.65,y-2.65,5),t(x+2.65,y-2.65,5),t(x+2.65,y+2.65,5),t(x-2.65,y+2.65,5)],shade(stone,1.18),ink,.6);
      }
    }
    return '<g data-landmark-detail="stone-amphitheater">'+out+'</g>';
  }
  function pier(b){
    const q=local(b,0),w=b.w,d=b.d,h=b.h,wood="#9d8258",rnd=random(hash(b.id)+layout.seed);
    let out="",piles=[];
    const n=Math.max(2,Math.round(w/17));
    for(let i=0;i<=n;i++)for(const y of [-d/2+1,d/2-1]){
      const x=-w/2+2+(w-4)*i/n,world=q(x,y,0),wet=!inPolygon(world.slice(0,2),layout.land);
      piles.push({x,y,wet});
      if(wet){
        const ring=Array.from({length:17},(_,k)=>q(x+3*Math.cos(k*Math.PI/8),y+2.2*Math.sin(k*Math.PI/8),.06));
        out+=line(ring,"#c6c8ab",.65,'opacity=".56"');
      }
    }
    // Braces and supporting beams sit below the top decking.
    for(const sign of [-1,1]){
      const y=sign*(d/2-1.1);
      for(let i=0;i<n;i++){
        const x=-w/2+2+(w-4)*i/n,x2=x+(w-4)/n;
        out+=line([q(x,y,.7),q(x2,y,h-1.6)],"#72573b",1.65)+line([q(x,y,h-1.6),q(x2,y,h-1.6)],"#624b34",2.5);
      }
    }
    for(const {x,y} of piles)out+=timberPole(q,x,y,0,h+2.4,1.7,wood);
    out+=timberBox(q,0,0,h-1.7,w,d,1.7,"#a99065");
    // Individual transverse boards with staggered seams, grain, pegged
    // ends and occasional splits/knots. No repeated line-only decking.
    const boards=Math.max(5,Math.round(w/3.6)),grain=[],splits=[];
    for(let i=0;i<boards;i++){
      const a=-w/2+i*w/boards,c=-w/2+(i+1)*w/boards,color=shade("#b6a074",.91+rnd()*.2);
      out+=poly([q(a,-d/2,h+.04),q(c,-d/2,h+.04),q(c,d/2,h+.04),q(a,d/2,h+.04)],color,"#786247",.43);
      for(let j=0;j<2;j++){
        const x=a+(c-a)*(.22+j*.46),y=-d/2+1+rnd()*2;
        grain.push([q(x,y,h+.07),q(x+.22,y+d*.25,h+.07),q(x-.1,d/2-1-rnd()*3,h+.07)]);
      }
      if(i%5===0)splits.push([q(a+.4,-d*.28,h+.08),q(a+.7,0,h+.08),q(a+.3,d*.23,h+.08)]);
      for(const y of [-d/2+1.6,d/2-1.6]){
        const [sx,sy]=project(q((a+c)/2,y,h+.1));out+=circle(sx,sy,.46,"#69583d");
      }
    }
    out+=strokes(grain,"#8b704f",.38,.72)+strokes(splits,"#75583b",.48,.65);
    for(const {x,y} of piles){
      out+=timberPole(q,x,y,h+.05,h+3.5,1.65,wood);
      if(Math.abs(x)<w*.42)out+=line([q(x-1.65,y,h+2.35),q(x+1.65,y,h+2.35)],"#d0b581",.75);
    }
    // Dockside shipping supplies stacked on the shoreward side.
    out+=timberBox(q,w*.29,0,h,5.5,4.8,4.2)+barrel(q,w*.36,-d*.17,h,2.1,4.3);
    return '<g data-harbor-detail="planked-pier">'+out+'</g>';
  }
  function ship(b){
    const q=local(b,0),w=b.w,d=b.d,h=b.h,rig=b.rig==="lateen"?"lateen":"square";
    const hullColor="#836044",profile=[[-.50,0,1.8],[-.42,-.28,.8],[-.26,-.46,0],[-.02,-.50,0],[.25,-.43,.15],[.42,-.23,1.0],[.50,0,2.9],[.42,.23,1.0],[.25,.43,.15],[-.02,.50,0],[-.26,.46,0],[-.42,.28,.8]];
    const ring=(s,z,raisedEnds=1)=>profile.map(([x,y,extra])=>q(x*w*s,y*d*s,z+extra*raisedEnds));
    const bottom=ring(.82,.8,.55),rail=ring(1,7.4,1),deck=ring(.88,6.8,.35);
    let out="";
    // Wake and lapping water remain separate from the actual vessel.
    for(const sign of [-1,1]){
      out+=line([q(-w*.45,sign*d*.48,.03),q(-w*.51,sign*d*.62,.03),q(-w*.57,sign*d*.69,.03),q(-w*.64,sign*d*.72,.03)],"#c9d0b7",.65,'opacity=".46"');
      out+=line([q(w*.37,sign*d*.49,.02),q(w*.44,sign*d*.36,.02),q(w*.51,sign*d*.21,.02),q(w*.55,sign*d*.11,.02)],"#d9d9bc",.65,'opacity=".55"');
    }
    // Clinker/lapstrake hull: multiple curved plank courses, tapered and
    // raised at the stem and stern. The deck is inset behind the gunwale.
    for(let i=0;i<rail.length;i++){
      const j=(i+1)%rail.length;if(project(rail[j])[0]>=project(rail[i])[0])continue;
      for(let k=0;k<4;k++){
        const a=lerp(bottom[i],rail[i],k/4),c=lerp(bottom[j],rail[j],k/4),A=lerp(bottom[i],rail[i],(k+1)/4),C=lerp(bottom[j],rail[j],(k+1)/4),
          color=shade(hullColor,.77+k*.095+(i%3)*.035);
        out+=poly([a,c,C,A],color,ink,.43)+line([lerp(a,A,.79),lerp(c,C,.79)],shade(color,1.27),.4);
      }
    }
    out+=poly(rail,"#604931",ink,.78)+poly(deck,"#b3986a","#70583e",.55);
    const plank=[];
    for(let y=-d*.38;y<=d*.38;y+=2.05){
      const scale=1-Math.abs(y)/(d*.60),a=-w*.42*scale,c=w*.44*scale;
      plank.push([q(a,y,7),q(c,y,7)]);
      if(Math.abs(y)<d*.3)plank.push([q(-w*.14,y-.8,7),q(-w*.14,y+.8,7)]);
    }
    out+=strokes(plank,"#826544",.43,.85)+line([...rail,rail[0]],"#c2a16e",.85);
    // Fore and aft platforms, hatch and rudder. These are small coastal
    // trading vessels, not large later-period multi-masted warships.
    out+=timberBox(q,-w*.26,0,7,w*.20,d*.55,1.9,"#ab9161")+timberBox(q,w*.29,0,7,w*.15,d*.48,1.8,"#b49a69")
      +timberBox(q,-w*.11,0,7,w*.12,d*.42,1.35,"#8c754e");
    out+=line([q(-w*.49,0,8.3),q(-w*.55,0,2)],"#503d2d",1.5)+line([q(-w*.5,0,8),q(-w*.30,0,8.9)],"#745438",.75);
    const mastX=w*.035,mastTop=q(mastX,0,h),mastBase=q(mastX,0,6.8);
    out+=line([q(-w*.43,0,8),mastTop], "#6f6250",.62)+line([q(w*.46,0,9),mastTop],"#6f6250",.62)
      +line([mastBase,mastTop],"#58422f",1.8)+line([q(mastX+.42,0,7),q(mastX+.42,0,h)],"#b39969",.55);
    if(rig==="square"){
      const half=d*.82,top=h*.89,low=h*.40,cloth=(u,v)=>{
        const bow=Math.sin(Math.PI*u)*Math.sin(Math.PI*v)*d*.29,
          x=mastX+1.2+bow+v*1.4,y=(u-.5)*2*half*(1-.13*v),z=top-(top-low)*v-1.9*Math.sin(Math.PI*u)*(1-v)+1.7*Math.sin(Math.PI*u)*v;
        return q(x,y,z);
      };
      // The yard is athwartships. Billowing sewn canvas panels are painted
      // as a curved surface, with luff/leech and individual seams.
      out+=line([q(mastX,-half-2,top),q(mastX,half+2,top)],"#665039",1.3);
      for(let i=0;i<7;i++){
        const u=i/7,v=(i+1)/7,vs=[cloth(u,0),cloth(v,0),cloth(v,.34),cloth(v,.70),cloth(v,1),cloth(u,1),cloth(u,.70),cloth(u,.34)];
        out+=poly(vs,shade("#e1d1ac",.93+.12*Math.sin(Math.PI*(i+.5)/7)), "#a28c69",.32);
        if(i)out+=line([cloth(u,0),cloth(u,.34),cloth(u,.7),cloth(u,1)],"#b09b7a",.48);
      }
      const edge=[...Array.from({length:8},(_,i)=>cloth(i/7,0)),cloth(1,.34),cloth(1,.7),cloth(1,1),...Array.from({length:7},(_,i)=>cloth((6-i)/7,1)),cloth(0,.7),cloth(0,.34),cloth(0,0)];
      out+=line(edge,"#75644a",.63)+line([cloth(0,1),q(w*.25,-d*.41,7.9)],"#786749",.65)+line([cloth(1,1),q(w*.25,d*.41,7.9)],"#786749",.65);
    }else{
      const a=q(-w*.29,-d*.13,h*.53),b=q(w*.30,d*.10,h*.92),c=q(w*.20,d*.39,h*.31),middle=q(w*.01,d*.39,h*.50);
      out+=line([a,b],"#6f5438",1.3)+poly([a,b,c,middle],"#e0d0a8",ink,.7);
      for(let i=1;i<5;i++){
        const v=i/5;out+=line([lerp(a,b,v),lerp(middle,c,v)],"#b29b74",.42);
      }
      out+=line([c,q(w*.33,d*.39,8)],"#786749",.6);
    }
    out+=line([mastTop,q(mastX,0,h+4)],"#675039",.75)+poly([q(mastX,0,h+4),q(mastX-w*.13,0,h+2.6),q(mastX,0,h+.2)],"#a05c42",ink,.36);
    return '<g data-harbor-detail="sailing-ship" data-ship-rig="'+rig+'">'+out+'</g>';
  }
  function landmark(b){
    const t=local(b),w=b.w,d=b.d,h=b.h;
    switch(b.kind){
      case "bridge": {
        // Multi-arched masonry viaduct with visible voussoirs, stone deck,
        // parapets and tapered ramps meeting the approach roads at ground.
        const z=b.h, half=w/2, arches=3, step=w/arches, span=step*.76;
        const q=local(b,0), stone=p.stone;
        let out="";
        for(const y of [-d/2,d/2]){
          const c=shade(stone,y<0?.93:.80);
          for(let i=0;i<arches;i++){
            const cx=-half+step*(i+.5),r=span/2, rise=z*.70;
            for(let k=0;k<14;k++){
              const a=k*Math.PI/14,A=(k+1)*Math.PI/14;
              const x1=cx-r*Math.cos(a),x2=cx-r*Math.cos(A),h1=rise*Math.sin(a),h2=rise*Math.sin(A);
              out+=poly([q(x1,y,h1),q(x2,y,h2),q(x2,y,z),q(x1,y,z)],c,shade(c,.87),.32);
              out+=poly([q(x1,y,h1),q(x2,y,h2),q(cx-(r+1.8)*Math.cos(A),y,(rise+1.8)*Math.sin(A)),q(cx-(r+1.8)*Math.cos(a),y,(rise+1.8)*Math.sin(a))],shade(c,1.14),shade(c,.65),.35);
            }
            for(const [a,A] of [[cx-step/2,cx-r],[cx+r,cx+step/2]]){
              const v=q(a,y,0),u=q(A,y,0),V=q(a,y,z),U=q(A,y,z);
              out+=poly([v,u,U,V],c,ink,.4)+masonry(v,u,V,U,c,{rowHeight:4,block:6});
            }
          }
        }
        out+=poly(rect(b,w,d,z).map(v=>q(...v)),"#c0b39a",ink,.6);
        for(const sign of [-1,1]){
          const end=half*sign,outer=end+sign*18;
          out+=poly([q(end,-d/2,z),q(outer,-d/2,0),q(outer,d/2,0),q(end,d/2,z)],"#c0b39a",ink,.6);
        }
        for(let x=-half+3;x<half;x+=6)out+=line([q(x,-d/2,z),q(x,d/2,z)],"#938169",.45);
        for(const sign of [-1,1]){
          const a=q(-half,sign*d/2,z),A=q(half,sign*d/2,z),B=q(half,sign*(d/2-2.5),z),b0=q(-half,sign*(d/2-2.5),z);
          out+=parapet([a,A,B,b0],stone,3);
        }
        return '<g data-landmark-detail="stone-bridge">'+out+'</g>';
      }
      case "mountain":{
        // Rugged heightfield rather than single triangular peaks. Adjacent
        // ridges shade into their foothills and contain fine rock strata.
        const q=local(b,0),rng=random(hash(b.id)),n=15,seed=rng()*30;
        const elevations=(x,y)=>{
          const edge=Math.max(0,1-Math.hypot(x,y));
          const ridge=Math.max(0,1-Math.abs(x+.12*Math.sin(y*9+seed))*1.85);
          const broken=.65+.17*Math.cos(y*11+seed)+.10*Math.sin(x*16+y*20+seed);
          return h*Math.pow(edge,.75)*(.48+.52*ridge)*broken;
        };
        const vertices=Array.from({length:n+1},(_,j)=>Array.from({length:n+1},(_,i)=>{
          const x=2*i/n-1,y=2*j/n-1;
          return q(x*w/2,y*d/2,elevations(x,y));
        }));
        const faces=[];
        for(let j=0;j<n;j++)for(let i=0;i<n;i++){
          const x=(2*i+1)/n-1,y=(2*j+1)/n-1;
          if(Math.hypot(x,y)>.99)continue;
          for(const tri of [[vertices[j][i],vertices[j][i+1],vertices[j+1][i]],[vertices[j][i+1],vertices[j+1][i+1],vertices[j+1][i]]]){
            const dx=tri[1].map((v,k)=>v-tri[0][k]),dy=tri[2].map((v,k)=>v-tri[0][k]);
            const normal=[dx[1]*dy[2]-dx[2]*dy[1],dx[2]*dy[0]-dx[0]*dy[2],dx[0]*dy[1]-dx[1]*dy[0]];
            const light=(normal[0]*-.42+normal[1]*-.48+normal[2]*.77)/(Math.hypot(...normal)||1);
            const z=tri.reduce((a,b)=>a+b[2],0)/3,rock=shade("#8d8878",.77+light*.32+rng()*.10);
            const mix=(a,b,t)=>{
              const an=parseInt(a.slice(1),16),bn=parseInt(b.slice(1),16);
              return "#"+[16,8,0].map(s=>Math.round(((an>>s)&255)*(1-t)+((bn>>s)&255)*t).toString(16).padStart(2,"0")).join("");
            };
            const t=Math.max(0,Math.min(1,z/(h*.23))),color=mix(p.land,rock,t*t*(3-2*t));
            faces.push({depth:tri.reduce((a,v)=>a+project(v)[1],0)/3,markup:poly(tri,color,t>.70?shade(color,.96):color,.35)});
          }
        }
        faces.sort((a,b)=>a.depth-b.depth);
        return '<g data-landscape="mountain">'+faces.map(f=>f.markup).join("")+'</g>';
      }
      case "herb-garden":{
        const q=local(b),out=[];
        out.push(poly(rect(b).map(v=>q(...v)),"#b1aa77","#726b4e",.9));
        for(let i=-2;i<=2;i++){
          const x=i*w*.17;
          out.push(poly([q(x-3,-d*.36),q(x+3,-d*.36),q(x+3,d*.35),q(x-3,d*.35)],"#8b7952","#736442",.6));
          for(let y=-d*.3;y<d*.34;y+=4.5){
            const [a,c]=project(q(x,y,1.3));
            out.push(circle(a,c,1.7,["#788d53","#9da26b","#687c4b"][Math.abs(i)%3],"#566b42",'stroke-width=".25"'));
          }
        }
        out.push(house(component(b,-w*.39,-d*.35,11,10,8,"house",{material:"timber",roofMaterial:"thatch"})));
        return '<g data-landmark-detail="herb-garden">'+out.join("")+'</g>';
      }
      case "castle":{
        const keep=component(b,0,0,w*.69,d*.67,h,"house",{roof:"#677270",flat:true,battlement:true});
        const towers=[[-.38,-.38],[.38,-.38],[-.38,.38],[.38,.38]].map(([x,y])=>component(b,w*x,d*y,20,20,h*.76,"tower",{roofed:false}));
        let out=court(b,"#b7a789")+ordered([...towers.slice(0,2),keep]);
        // A separate watchtower rises above the roof, not from the ground.
        const roofTower=component(b,-w*.09,-d*.04,w*.24,d*.24,27,"tower",
          {zBase:ground(b.x,b.y)+h,roof:"#617675",raisedStructure:true});
        out+=tower(roofTower,true)+ordered(towers.slice(2));
        const [x,y,z]=t(-w*.09,-d*.04,h+27+w*.24*.675);
        out+=line([[x,y,z],[x,y,z+15]],ink,1.3)+poly([[x,y,z+15],[x+16,y,z+11],[x,y,z+7]],"#9a593d",ink,.6);
        return out;
      }
      case "cathedral":{
        // A single elongated nave and a square entrance/bell tower share a
        // straight axis. No transept is painted over the entrance.
        const stone="#ccb994",towerW=w*.26,naveW=w-towerW,baseZ=ground(b.x,b.y);
        const nave=component(b,-towerW/2,0,naveW,d*.70,h*.75,"house",
          {wall:stone,architecture:"church",doorFace:-1,roofRise:d*.48,zBase:baseZ});
        const bell=component(b,naveW/2,0,towerW,d*.68,h,"house",
          {wall:stone,architecture:"bell-tower",doorFace:1,zBase:baseZ,flat:true});
        const q=local(bell),bw=bell.w/2,bd=bell.d/2,z=bell.h,spireH=h*.99;
        let out=court(b,"#c9b38b");
        const towerArt=()=>{
          let result=house(bell,{flat:true});
          result+=poly([q(bw,-5,.5),q(bw+3,-5,.5),q(bw+3,5,.5),q(bw,5,.5)],"#c2ae8d",ink,.5);
          const rim=[q(-bw-1,-bd-1,z),q(bw+1,-bd-1,z),q(bw+1,bd+1,z),q(-bw-1,bd+1,z)],peak=q(0,0,z+spireH);
          const faces=rim.map((a,i)=>[a,rim[(i+1)%4],peak]).sort((a,c)=>a.reduce((k,v)=>k+project(v)[1],0)-c.reduce((k,v)=>k+project(v)[1],0));
          for(const [i,face] of faces.entries()){
            const color=shade(b.roof||"#677c79",.78+i*.09);
            result+=poly(face,color,ink,.8)+roofTexture(face[0],face[1],peak,peak,color,"slate",hash(b.id)+i);
          }
          result+=line([peak,q(0,0,z+spireH+8)],"#6b5036",1.2)+line([q(-3,0,z+spireH+5.7),q(3,0,z+spireH+5.7)],"#6b5036",1.1);
          return result;
        };
        const parts=[{x:nave.x,y:nave.y,render:()=>house(nave)},{x:bell.x,y:bell.y,render:towerArt}];
        return out+'<g data-landmark-detail="church-nave-and-steeple">'+parts.sort((a,c)=>point(a.x,a.y)[1]-point(c.x,c.y)[1]).map(p=>p.render()).join("")+'</g>';
      }
      case "academy":{
        // Three buildings enclose a real, open quadrangle. The wings meet
        // the rear lecture hall at its sides, sharing a common floor level.
        const baseZ=ground(b.x,b.y),wall="#c7b695",wing=w*.22,hallDepth=d*.35;
        let out=court(b,"#b5ad80");
        const paving=(x,y,a,bb,color)=>gpoly([t(x-a,y-bb),t(x+a,y-bb),t(x+a,y+bb),t(x-a,y+bb)].map(v=>v.slice(0,2)),color,"#948569",.45);
        // Planted court, paths, and a small raised stone well (not a floating square).
        out+=paving(0,d*.13,w*.23,d*.27,"#9da271")+paving(0,d*.17,2.7,d*.33,"#cfb88c")+paving(0,d*.13,w*.23,2.5,"#cfb88c");
        const wellBase=t(0,d*.13),well=(r,z)=>Array.from({length:12},(_,i)=>[wellBase[0]+Math.cos(i*Math.PI/6)*r,wellBase[1]+Math.sin(i*Math.PI/6)*r,ground(wellBase[0],wellBase[1])+z]);
        out+=poly(well(4.7,1),"#a89b7e",ink,.55)+poly(well(4.7,3),"#c7b696",ink,.55)+poly(well(3.2,3.1),"#718b85",ink,.4);
        const parts=[
          component(b,0,-d/2+hallDepth/2,w,hallDepth,h*.94,"house",{wall,zBase:baseZ,doorFace:2}),
          ...[-1,1].map(sign=>component(b,sign*(w/2-wing/2),hallDepth/2, d-hallDepth,wing,h*.68,"house",{angle:b.angle+90,wall,zBase:baseZ,doorFace:sign===-1?0:2}))
        ];
        return out+'<g data-landmark-detail="university-quadrangle">'+ordered(parts)+'</g>';
      }
      case "market":{
        let out=court(b,"#c7b18b");
        const colors=["#a56148","#778b85","#a58d4f","#aa8362","#946756","#71806d"];
        const at=(x,y,z=0)=>t(x,y,z),rnd=random(hash(b.id)+layout.seed),paving=[];
        for(let y=-d/2+3;y<d/2-2;y+=4)for(let x=-w/2+3;x<w/2-3;x+=5.8){
          const xx=x+((Math.round(y/4)%2)*1.9);
          if(xx>w/2-2)continue;
          paving.push([at(xx-1.9,y-1.4,.06),at(xx+1.8,y-1.5,.06),at(xx+1.9,y+1.3,.06),at(xx-1.7,y+1.5,.06),at(xx-1.9,y-1.4,.06)]);
        }
        out+=strokes(paving,"#9e8b6f",.36,.55);
        const stalls=[];
        for(let i=0;i<8;i++){
          const x=(i%4-1.5)*w*.235,y=(i<4?-1:1)*d*.30;
          stalls.push({x,y,i});
        }
        stalls.sort((a,c)=>project(t(a.x,a.y))[1]-project(t(c.x,c.y))[1]);
        function crate(x,y,s,z=0){
          const c=t(x+s/2,y+s/2,z),top=z+s*.7;
          return poly([t(x-s/2,y+s/2,z),c,t(x+s/2,y+s/2,top),t(x-s/2,y+s/2,top)],"#876344",ink,.45)
            +poly([t(x+s/2,y-s/2,z),c,t(x+s/2,y+s/2,top),t(x+s/2,y-s/2,top)],"#987750",ink,.45)
            +poly([t(x-s/2,y-s/2,top),t(x+s/2,y-s/2,top),t(x+s/2,y+s/2,top),t(x-s/2,y+s/2,top)],"#b29562",ink,.4)
            +line([t(x-s/2,y,top),t(x+s/2,y,top)],"#876344",.45);
        }
        for(const {x,y,i} of stalls){
          const a=w*.096,bb=d*.11,hh=h*.84+(rnd()-.5)*1.5,c=colors[i%colors.length],front=y<0?1:-1;
          // Goods on a timber counter, crates and canvas roofs suspended on poles.
          for(const dx of [-a,a])for(const dy of [-bb,bb])out+=line([t(x+dx,y+dy,0),t(x+dx,y+dy,hh)],"#695039",1.05);
          out+=poly([t(x-a,y-bb*.64,4),t(x+a,y-bb*.64,4),t(x+a,y+bb*.64,4),t(x-a,y+bb*.64,4)],"#b49767",ink,.55);
          for(let j=0;j<4;j++)for(let k=0;k<2;k++){
            const [gx,gy]=project(t(x-a+2+(2*a-4)*j/3,y+(k-.5)*3.5,5));
            out+=circle(gx,gy,1.1+(rnd()*.4),["#a15d42","#a39b55","#c6a16c","#78815a"][i%4],"#6b5b42",'stroke-width=".35"');
          }
          for(let j=0;j<5;j++){
            const l=x-a+2*a*j/5,r=x-a+2*a*(j+1)/5,cream=j%2?"#e0cba0":c;
            for(const sign of [-1,1])out+=poly([t(l,y+sign*bb,hh-1.6),t(r,y+sign*bb,hh-1.6),t(r,y,hh+2),t(l,y,hh+2)],shade(cream,sign===-1?1.04:.89),ink,.38);
            const v=y+front*bb;
            out+=poly([t(l,v,hh-1.6),t(r,v,hh-1.6),t(r,v,hh-3.4),t((l+r)/2,v,hh-4),t(l,v,hh-3.4)],cream,ink,.35);
          }
          out+=crate(x-a*.65,y-front*(bb+2),3.5);
        }
        // Open central aisle, raised fountain and a couple of goods baskets.
        const ring=(r,z)=>Array.from({length:14},(_,i)=>t(Math.cos(i*Math.PI/7)*r,Math.sin(i*Math.PI/7)*r,z));
        out+=poly(ring(6.5,0),"#9d8c70",ink,.65)+poly(ring(6.5,3.0),"#d0bfa1",ink,.7)+poly(ring(4.9,3.1),"#8ca19a",ink,.55)
          +poly(ring(1.5,6),"#c9baa1",ink,.5)+line([t(0,0,3),t(0,0,7)],"#6a8882",.8);
        out+=crate(-w*.39,0,4)+crate(w*.39,0,4.7);
        return '<g data-landmark-detail="market-stalls">'+out+'</g>';
      }
      case "board": return court(b)+line([t(-8,0),t(-8,0,14)],ink,2)+line([t(8,0),t(8,0,14)],ink,2)+poly([t(-11,0,7),t(11,0,7),t(11,0,19),t(-11,0,19)],"#79543b",ink)+poly([t(-8,.1,9),t(8,.1,9),t(8,.1,17),t(-8,.1,17)],"#eccf9a",ink,.5);
      case "yard":{
        let out=court(b,"#bc9967");
        for(let k=-1;k<=1;k++){
          const [x,y]=project(t(k*w*.27,-d*.25,6));
          out+=line([t(k*w*.27,-d*.25),t(k*w*.27,-d*.25,6)],ink,1.5)+circle(x,y,4.5,"#e4ca8b",ink)+circle(x,y,1.5,"#a4533c");
        }
        return out+ordered([component(b,0,d*.34,w*.65,12,12)]);
      }
      case "track":{
        // A modest rural arena: packed earth, inner grass and timber rails,
        // distinct from the capital's monumental masonry amphitheater.
        const q=local(b),oval=(rx,ry,z=0)=>Array.from({length:48},(_,i)=>q(Math.cos(i*Math.PI/24)*rx,Math.sin(i*Math.PI/24)*ry,z));
        let out=poly(oval(w*.51,d*.51),"#a48e67",ink,.8)+poly(oval(w*.48,d*.46),"#c7a77a","#9c805e",.7)+poly(oval(w*.32,d*.28),p.grass,"#877c56",.7);
        out+=line([...oval(w*.40,d*.37,.15),q(w*.40,0,.15)],"#e2c69a",.7,'opacity=".85"');
        for(let i=0;i<20;i++){
          const a=i*Math.PI/10,x=Math.cos(a)*w*.49,y=Math.sin(a)*d*.49;
          out+=line([q(x,y,0),q(x,y,6)],"#765d40",1.3);
        }
        const rail=oval(w*.49,d*.49,4);out+=line([...rail,rail[0]],"#876d49",1.35);
        out+=ordered([component(b,0,-d*.43,w*.32,10,9,"house",{material:"timber",roofMaterial:"thatch"})]);
        return '<g data-landmark-detail="rural-arena">'+out+'</g>';
      }
      case "amphitheater":return amphitheater(b);
      case "harbor":return ordered([component(b,0,d*.25,w*.64,d*.32,h),component(b,0,-d*.25,w*.64,d*.32,h*.9)]);
      case "barracks":return court(b)+ordered([component(b,0,-d*.30,w*.85,d*.34,h*.82),component(b,0,d*.3,w*.85,d*.25,h*.82)]);
      case "stable":return court(b)+ordered([component(b,-w*.26,0,w*.44,d*.76,h),component(b,w*.25,-d*.28,w*.45,d*.28,h*.68)]);
      case "forge":return ordered([component(b,-w*.15,0,w*.7,d,h,"house",{chimney:true}),component(b,w*.28,0,12,d*.72,h*.72,"house",{flat:true,wall:"#aa9280"})]);
      case "workshop":return ordered([component(b,-w*.23,0,w*.46,d,h,"house",{timber:true}),component(b,w*.24,0,w*.42,d*.85,h*.82)]);
      case "tavern":return house({...b,timber:true,chimney:true});
      case "hall":return house({...b,chimney:true});
      case "pier":return pier(b);
      case "ship":return ship(b);
      case "tower":return tower(b);
      default:return house(b,{flat:!!b.flat});
    }
  }
  // Geography. Water is the background, then the shoreline, elevated
  // contour surfaces, roads and district ground treatments.
  const [vx,vy,vw,vh]=layout.camera.view;
  let terrain='<rect x="'+vx+'" y="'+vy+'" width="'+vw+'" height="'+vh+'" fill="'+p.sea+'"/>';
  for(let i=0;i<410;i++){
    const x=vx+rng()*vw,y=vy+rng()*vh;
    terrain+='<path d="M'+f(x)+' '+f(y)+'q7 -2 15 0t19 0" fill="none" stroke="#d0d4b9" stroke-width=".7" opacity=".26"/>';
  }
  terrain+=poly(layout.land.map(v=>[...v,0]),p.shallow,"#899e96",34)+poly(layout.land.map(v=>[...v,0]),p.shallow,"#c6c9ad",15)+poly(layout.land.map(v=>[...v,0]),p.land,"#665f4a",1.25);
  // Small broken contour strokes around the shoreline suggest a tidal edge.
  for(let i=1;i<layout.land.length;i++){
    const a=layout.land[i-1],b=layout.land[i],l=dist(a,b);
    if(l>190)continue;
    const dx=b[0]-a[0],dy=b[1]-a[1],nx=-dy/l*5,ny=dx/l*5;
    for(let k=.12;k<.9;k+=.28){
      const v=lerp(a,b,k),w=lerp(a,b,Math.min(1,k+.14));
      terrain+=line([[v[0]+nx,v[1]+ny,0],[w[0]+nx,w[1]+ny,0]],"#ded6b3",1.3,'opacity=".7"');
    }
  }
  // Heightfield relief, with light from the northwest. Small overlapping
  // projected mesh faces prevent contour rings and show physical slope.
  const reliefId="city-relief-"+layout.id;
  if(layout.hills.length)terrain+='<defs><filter id="'+escapeXml(reliefId)+'" x="-12%" y="-12%" width="124%" height="124%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="4.5"/></filter></defs>';
  for(const hill of layout.hills){
    const n=Math.min(48,Math.max(16,Math.ceil(hill.r/7))),step=2*hill.r/n,faces=[];
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){
      const x=hill.x-hill.r+i*step,y=hill.y-hill.r+j*step,cx=x+step/2,cy=y+step/2;
      if(!inPolygon([cx,cy],layout.land)||Math.hypot(cx-hill.x,cy-hill.y)>hill.r)continue;
      const z=ground(cx,cy),dx=(ground(cx+2,cy)-ground(cx-2,cy))/4,dy=(ground(cx,cy+2)-ground(cx,cy-2))/4;
      const lighting=Math.max(.82,Math.min(1.16,1+(dx+dy)*.38+z*.00036));
      const q=[[x,y],[x+step,y],[x+step,y+step],[x,y+step]],color=shade(p.land,lighting);
      faces.push({depth:point(cx,cy)[1],markup:gpoly(q,color,color,.45,'data-terrain-relief="face"')});
    }
    faces.sort((a,b)=>a.depth-b.depth);
    terrain+='<g filter="url(#'+escapeXml(reliefId)+')" data-terrain-relief="shaded-heightfield">'+faces.map(f=>f.markup).join("")+'</g>';
  }
  // Fine seeded stipple follows land and adds an engraved-map texture.
  for(let i=0;i<1750;i++){
    const x=-50+rng()*1450,y=-100+rng()*1350;
    if(!inPolygon([x,y],layout.land))continue;
    const [px,py]=point(x,y,ground(x,y));
    terrain+='<path d="M'+px+' '+py+'l'+f(1+rng()*3)+' -1" stroke="#777658" opacity=".28" stroke-width=".65"/>';
  }
  for(const feature of layout.extras.filter(b=>b.kind==="mountain"))terrain+=landmark(feature);
  // All road strips are joined in two compound paths: the edge underlay and
  // the road surface. Nonzero winding makes intersections share a clean
  // surface instead of outlining each overlapping road independently.
  const roadSegments=segments(layout.roads),cityBoundary=layout.walls.flatMap(w=>w.points);
  const isCity=v=>layout.urban ? layout.urban.some(poly=>inPolygon(v,poly)) : cityBoundary.length>2&&inPolygon(v,cityBoundary);
  const pathFor=arr=>projectedPath(plane(arr));
  function projectedPath(arr){return arr.map((v,i)=>(i?"L":"M")+project(v).join(" ")).join("")+"Z";}
  function roadSurface(extra,cityOnly=false){
    let d="";
    for(const road of layout.roads){
      const r=road.width/2+extra;
      for(let i=1;i<road.points.length;i++){
        const a=road.points[i-1],b=road.points[i],len=dist(a,b);if(len<.01)continue;
        const n=Math.ceil(len/8),nx=-(b[1]-a[1])/len*r,ny=(b[0]-a[0])/len*r;
        for(let j=0;j<n;j++){
          const u=lerp(a,b,j/n),v=lerp(a,b,(j+1)/n);
          if(cityOnly&&!isCity(lerp(u,v,.5)))continue;
          d+=pathFor([[u[0]-nx,u[1]-ny],[v[0]-nx,v[1]-ny],[v[0]+nx,v[1]+ny],[u[0]+nx,u[1]+ny]]);
        }
      }
      for(const v of road.points){
        if(cityOnly&&!isCity(v))continue;
        d+=pathFor(Array.from({length:20},(_,k)=>[v[0]+Math.cos(k*Math.PI/10)*r,v[1]+Math.sin(k*Math.PI/10)*r]));
      }
    }
    return d;
  }
  let roads='<path data-road-surface="border" d="'+roadSurface(1.15)+'" fill="#a39370"/><path data-road-surface="earth" d="'+roadSurface(0)+'" fill="'+p.road+'"/><path data-road-surface="cobble" d="'+roadSurface(0,true)+'" fill="#bdb39a"/>';
  // Texture is distributed on a common world-space grid, not independently
  // on each strip; stones cannot double up at intersections.
  const roadRng=random(layout.seed+761),stones=[[],[],[],[]],gravel=[];
  const bucketSize=48,roadBuckets=new Map(),bucketKey=(x,y)=>x+","+y;
  for(const s of roadSegments){
    const r=s.width/2,loX=Math.floor((Math.min(s.x,s.x+s.dx)-r)/bucketSize),hiX=Math.floor((Math.max(s.x,s.x+s.dx)+r)/bucketSize),
      loY=Math.floor((Math.min(s.y,s.y+s.dy)-r)/bucketSize),hiY=Math.floor((Math.max(s.y,s.y+s.dy)+r)/bucketSize);
    for(let i=loX;i<=hiX;i++)for(let j=loY;j<=hiY;j++){const key=bucketKey(i,j);if(!roadBuckets.has(key))roadBuckets.set(key,[]);roadBuckets.get(key).push(s);}
  }
  const onRoad=(x,y,margin)=>(roadBuckets.get(bucketKey(Math.floor(x/bucketSize),Math.floor(y/bucketSize)))||[]).some(s=>s.width/2>margin&&segmentDistanceSquared([x,y],s)<(s.width/2-margin)**2);
  const allRoadPoints=layout.roads.flatMap(r=>r.points),xMin=Math.min(...allRoadPoints.map(p=>p[0]))-50,xMax=Math.max(...allRoadPoints.map(p=>p[0]))+50,
    yMin=Math.min(...allRoadPoints.map(p=>p[1]))-50,yMax=Math.max(...allRoadPoints.map(p=>p[1]))+50;
  const stride=Math.max(4.8,Math.sqrt((xMax-xMin)*(yMax-yMin)/130000));
  for(let y=yMin,row=0;y<yMax;y+=stride*.72,row++)for(let x=xMin;x<xMax;x+=stride){
    const xx=x+(row%2)*stride*.5+(roadRng()-.5)*.65,yy=y+(roadRng()-.5)*.65;
    if(!onRoad(xx,yy,1.8))continue;
    if(isCity([xx,yy])){
      const a=stride*.43,b=stride*.28,j=roadRng()*.5;
      const q=[[xx-a+j,yy-b],[xx+a-.3,yy-b+j],[xx+a,yy+b-.3],[xx-a+.3,yy+b],[xx-a,yy]];
      if(q.every(v=>onRoad(v[0],v[1],.15)))stones[Math.floor(roadRng()*stones.length)].push(pathFor(q));
    }else if(roadRng()<.28){
      gravel.push([[xx-.8,yy,ground(xx-.8,yy)],[xx+.7,yy+.45,ground(xx+.7,yy+.45)]]);
    }
  }
  roads+=stones.map((tiles,i)=>'<path d="'+tiles.join("")+'" fill="'+["#c8bda3","#b0a58c","#c3b79e","#a89e87"][i]+'" stroke="#8f826b" stroke-width=".28" opacity=".88"/>').join("")+strokes(gravel,"#a99470",.52,.50);
  // Render actual river channels above the ground/roads and beneath the
  // bridges. Widened, rounded compound paths are built in world space.
  let waterways="";
  for(const river of layout.rivers||[]){
    const strip=(extra)=>{
      let path="";
      for(const s of segments([river])){
        const len=Math.sqrt(s.len),r=river.width/2+extra,nx=-s.dy/len*r,ny=s.dx/len*r;
        path+=projectedPath([[s.x+nx,s.y+ny,0],[s.x+s.dx+nx,s.y+s.dy+ny,0],[s.x+s.dx-nx,s.y+s.dy-ny,0],[s.x-nx,s.y-ny,0]]);
      }
      for(const v of river.points)path+=projectedPath(Array.from({length:24},(_,i)=>[v[0]+Math.cos(-i*Math.PI/12)*(river.width/2+extra),v[1]+Math.sin(-i*Math.PI/12)*(river.width/2+extra),0]));
      return path;
    };
    waterways+='<g data-waterway="'+escapeXml(river.id)+'"><path d="'+strip(6)+'" fill="#ad9f7e"/><path d="'+strip(2)+'" fill="'+p.shallow+'"/><path d="'+strip(-1)+'" fill="'+p.sea+'"/>';
    const rnd=random(hash(river.id)+layout.seed);
    for(const s of segments([river])){
      const len=Math.sqrt(s.len);
      for(let i=0;i<len/13;i++){
        const t=rnd(),offset=(rnd()-.5)*river.width*.76,x=s.x+s.dx*t-s.dy/len*offset,y=s.y+s.dy*t+s.dx/len*offset;
        waterways+=line([[x-3,y,0],[x+7,y,0]],"#d3d9c3",.72,'opacity=".45"');
      }
    }
    waterways+="</g>";
  }
  // Outer farmland, scattered trees, and the individual residential lots.
  const trees=[], wallSegments=segments(layout.walls), residences=generateDistricts(layout), solidLots=[...residences,...layout.landmarks,...layout.extras];
  for(const feature of layout.scenery){
    const xs=feature.polygon.map(v=>v[0]),ys=feature.polygon.map(v=>v[1]);
    const [lx,hx,ly,hy]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
    if(feature.kind==="fields"){
      for(let k=0;k<feature.count;k++){
        const x=lx+24+rng()*(hx-lx-48),y=ly+20+rng()*(hy-ly-40);
        if(!inPolygon([x,y],feature.polygon)||riverClearance(layout,[x,y])<35)continue;
        const b={x,y,w:46+rng()*23,d:29+rng()*15,angle:18};
        const t=local(b); terrain+=poly(rect(b).map(v=>t(...v)),k%2?"#c3b47e":"#a3a06f","#8b825d",.7);
        for(let j=-b.w/2+3;j<b.w/2;j+=5)terrain+=line([t(j,-b.d/2),t(j,b.d/2)],"#89825c",.55);
      }
      continue;
    }
    for(let attempt=0,placed=0;attempt<feature.count*15&&placed<feature.count;attempt++){
      const urban=feature.kind==="garden",x=lx+rng()*(hx-lx),y=ly+rng()*(hy-ly),r=urban?5+rng()*4:5+rng()*8;
      if(!inPolygon([x,y],feature.polygon)||!inPolygon([x,y],layout.land)||riverClearance(layout,[x,y])<r+4||(urban?roadSegments.some(s=>segmentDistanceSquared([x,y],s)<(s.width/2+r+2)**2):nearestRoad(layout,[x,y]).distance<18+r)||
        wallSegments.some(s=>segmentDistanceSquared([x,y],s)<(r+10)**2)||
        trees.some(t=>dist([x,y],t)<r+5)||solidLots.some(b=>dist([x,y],[b.x,b.y])<footprintRadius(b)+r+2))continue;
      trees.push([x,y]);placed++;
      if(urban){
        const green=Array.from({length:14},(_,i)=>[x+Math.cos(i*Math.PI/7)*(r+3),y+Math.sin(i*Math.PI/7)*(r+2)]);
        terrain+=gpoly(green,"#8e926a","none",0,'opacity=".55"');
      }
      const z=ground(x,y),[px,py]=point(x,y,z+9+r),[sx,sy]=point(x+3,y+4,z);
      shadows.push('<ellipse cx="'+sx+'" cy="'+sy+'" rx="'+f(r*1.2)+'" ry="'+f(r*.58)+'" fill="#5a6045" opacity=".22"/>');
      let tree=line([[x,y,z],[x,y,z+12]],"#6a553d",1.9);
      tree+=circle(px,py,r,shade("#758058",.82),ink,'stroke-width=".55"')+circle(px-r*.37,py-r*.17,r*.73,"#879363",ink,'stroke-width=".45"')+circle(px+r*.38,py+r*.08,r*.68,"#7b875a",ink,'stroke-width=".45"')+circle(px-r*.20,py-r*.47,r*.45,"#9a9e6e","#65724b",'stroke-width=".35"');
      add(feature.id+"-"+placed,x,y,tree);
    }
  }
  for(const b of [...residences,...layout.extras,...layout.landmarks]){
    if(b.kind==="mountain")continue;
    if(!["pier","ship","track","amphitheater","market","yard","harbor","bridge","mountain","herb-garden"].includes(b.kind))shadow(b);
    add(b.id,b.x,b.y,landmark(b),b.d*.22);
  }
  // Fortifications use a continuous wall walk, outer crenellated parapet,
  // lower inner guard wall and actual tower entrances at the walkway level.
  function raised(v,z){return [v[0],v[1],v[2]+z];}
  function parapet(q,stone,low,merlon=0){
    const box=(base,height)=>{
      const top=base.map(v=>raised(v,height));let out="";
      // q can be either winding (outer/inner strip); normalize.
      const area=base.reduce((a,v,i)=>{const j=base[(i+1)%4];return a+v[0]*j[1]-j[0]*v[1];},0);
      const indices=area>=0?[0,1,2,3]:[3,2,1,0];
      for(let k=0;k<4;k++){
        const i=indices[k],j=indices[(k+1)%4];
        if(project(base[j])[0]>=project(base[i])[0])continue;
        const c=shade(stone,k%2?.83:.92);
        out+=poly([base[i],base[j],top[j],top[i]],c,ink,.43);
        if(dist(base[i],base[j])>4)out+=masonry(base[i],base[j],top[i],top[j],c,{rowHeight:2.4,block:5.5});
      }
      return out+poly(top,shade(stone,1.17),ink,.43);
    };
    let out=box(q,low);
    if(merlon>0){
      const v=q.map(p=>raised(p,low)),a=lerp(v[0],v[1],.05),b=lerp(v[0],v[1],.95),c=lerp(v[3],v[2],.95),d=lerp(v[3],v[2],.05);
      out+=box([a,b,c,d],merlon);
    }
    return out;
  }
  function wallWalk(a,b,stone,width=13){
    const len=dist(a,b),dx=(b[0]-a[0])/len,dy=(b[1]-a[1])/len,nx=-dy,ny=dx;
    // a/b carry absolute deck elevations; interpolate for a gentle ramp
    // when walls cross uneven terrain. The two edges are level in section.
    const topAt=(u,v)=>[a[0]+(b[0]-a[0])*u+nx*v,a[1]+(b[1]-a[1])*u+ny*v,a[2]+(b[2]-a[2])*u];
    const side=width/2,lip=2.25,strip=(u,v,lo,hi)=>[topAt(u,lo),topAt(v,lo),topAt(v,hi),topAt(u,hi)];
    const deck=strip(0,1,-side,side);
    const outer=strip(0,1,-side,-side+lip),inner=strip(0,1,side-lip,side);
    const outerNear=project(outer[1])[0]<project(outer[0])[0];
    const crenellations=()=>{
      let out="";const n=Math.max(1,Math.round(len/7.9));
      for(let k=0;k<n;k++){
        const u=k/n,v=(k+1)/n,m=u+(v-u)*.61;
        out+=parapet(strip(u,m,-side,-side+lip),stone,3,3.6);
        out+=parapet(strip(m,v,-side,-side+lip),stone,3);
      }
      return out;
    };
    let out=poly(deck,shade(stone,1.12),ink,.48,'data-fortification="walkway"');
    const paving=[];
    for(let k=1;k<Math.ceil(len/7);k++){
      const u=k/Math.ceil(len/7);paving.push([topAt(u,-side+lip),topAt(u,side-lip)]);
    }
    out+=strokes(paving,shade(stone,.73),.43,.74);
    out+=line([topAt(0,0),topAt(1,0)],shade(stone,.8),.43,'opacity=".67"');
    // Draw far parapet first, then near one, leaving a central clear lane.
    if(outerNear)out+=parapet(inner,stone,2.2)+crenellations();
    else out+=crenellations()+parapet(inner,stone,2.2);
    return out;
  }
  function wallSegment(a,b,za,zb,width){
    const len=dist(a,b);if(len<.1)return "";
    const dx=(b[0]-a[0])/len,dy=(b[1]-a[1])/len,nx=-dy*width/2,ny=dx*width/2;
    const base=[[a[0]-nx,a[1]-ny],[b[0]-nx,b[1]-ny],[b[0]+nx,b[1]+ny],[a[0]+nx,a[1]+ny]].map(v=>[...v,ground(...v)]);
    const top=base.map((v,i)=>[v[0],v[1],i===0||i===3?za:zb]),stone=safeColor(p.stone);let out="";
    for(const i of [0,2]){
      const j=(i+1)%4;if(project(base[j])[0]>=project(base[i])[0])continue;
      const c=shade(stone,i===0?.91:.83);
      out+=poly([base[i],base[j],top[j],top[i]],c,"none",0)+line([base[i],base[j]],ink,.55)+masonry(base[i],base[j],top[i],top[j],c,{rowHeight:4.4,block:9});
      const band=(z)=>[raised(top[i],z),raised(top[j],z)];
      out+=line(band(-2.1),shade(c,.68),.63)+line(band(-1.3),shade(c,1.24),.72);
    }
    return out+wallWalk([...a,za],[...b,zb],stone,width);
  }
  const ends=layout.walls.flatMap(wall=>[0,wall.points.length-1].map(i=>({wall,i,p:wall.points[i],key:wall.id+":"+i})));
  const gateLinks=new Map(),joined=new Set();
  // Pair gate towers with the ends of their adjacent curtain walls instead
  // of drawing a second, overlapping tower at each gate.
  for(const gate of layout.gates){
    const near=ends.filter(e=>!joined.has(e.key)&&dist(e.p,[gate.x,gate.y])<32).sort((a,b)=>dist(a.p,[gate.x,gate.y])-dist(b.p,[gate.x,gate.y]));
    if(near.length>=2&&dist(near[0].p,near[1].p)>20&&dist(near[0].p,near[1].p)<64){
      const pair=near.slice(0,2).sort((a,b)=>Number(a.i===0)-Number(b.i===0));for(const e of pair)joined.add(e.key);gateLinks.set(gate.id,pair);
    }
  }
  const towerRadius=13;
  const direct=(a,b)=>Math.atan2(b[1]-a[1],b[0]-a[0])*180/Math.PI;
  const deckZ=(p,h)=>ground(...p)+h;
  for(const wall of layout.walls){
    const width=wall.width??13;
    for(let i=1;i<wall.points.length;i++){
      const a=wall.points[i-1],b=wall.points[i],len=dist(a,b);
      if(len<1)continue;
      // Stop at the tower's side, overlapping the masonry by only a small
      // amount. The walk ends at the doorway in the round tower.
      const trim=Math.min(.45,towerRadius*.86/len),lo=trim,hi=1-trim,n=Math.max(1,Math.ceil((hi-lo)*len/33));
      const za=deckZ(a,wall.height),zb=deckZ(b,wall.height);
      for(let k=0;k<n;k++){
        const u=lo+(hi-lo)*k/n,v=lo+(hi-lo)*(k+1)/n,m=lerp(a,b,(u+v)/2);
        add(wall.id+"-segment-"+i+"-"+k,...m,wallSegment(lerp(a,b,u),lerp(a,b,v),za+(zb-za)*u,za+(zb-za)*v,width));
      }
    }
    for(const [i,[x,y]] of wall.points.entries()){
      if(joined.has(wall.id+":"+i))continue;
      const entries=[wall.points[i-1],wall.points[i+1]].filter(Boolean).map(p=>({angle:direct([x,y],p),z:wall.height}));
      const b={id:wall.id+"-tower-"+i,x,y,w:2*towerRadius,d:2*towerRadius,h:wall.height+12,roof:"#72817a",entries};
      shadow(b);add(b.id,x,y,tower(b),3);
    }
  }
  for(const gate of layout.gates){
    const links=gateLinks.get(gate.id),angle=rad(gate.angle);
    const pair=links??[-1,1].map(sign=>({p:[gate.x+sign*20*Math.cos(angle),gate.y+sign*20*Math.sin(angle)],wall:{height:26}}));
    const [a,c]=pair,span=dist(a.p,c.p);if(span<1)continue;
    const theta=direct(a.p,c.p),ux=(c.p[0]-a.p[0])/span,uy=(c.p[1]-a.p[1])/span;
    const x=(a.p[0]+c.p[0])/2,y=(a.p[1]+c.p[1])/2,stone=safeColor(p.stone);
    const za=deckZ(a.p,a.wall.height),zc=deckZ(c.p,c.wall.height),top=(za+zc)/2,base=ground(x,y),h=top-base;
    const t=local({x,y,angle:theta},base),clear=span/2-towerRadius*.80,depth=7;
    const archR=Math.max(3,Math.min(clear-1.3,9)),spring=h-archR-4.8;
    let out="";
    // A vaulted gateway: outline follows the arch and is open to the road.
    for(const v of [-depth,depth]){
      const c=shade(stone,v<0?.91:.82),surface=(u,z)=>t(u,v,z);
      for(let k=0;k<10;k++){
        const fa=k*Math.PI/10,fb=(k+1)*Math.PI/10;
        const xa=-archR*Math.cos(fa),xb=-archR*Math.cos(fb),z1=spring+archR*Math.sin(fa),z2=spring+archR*Math.sin(fb);
        out+=poly([surface(xa,z1),surface(xb,z2),surface(xb,h),surface(xa,h)],c,shade(c,.74),.38);
        const r=archR+1.8;
        out+=poly([surface(xa,z1),surface(xb,z2),surface(-r*Math.cos(fb),spring+r*Math.sin(fb)),surface(-r*Math.cos(fa),spring+r*Math.sin(fa))],shade(c,1.15+(k%2)*.06),shade(c,.59),.4);
      }
      for(const sign of [-1,1]){
        const a=surface(sign*archR,0),b=surface(sign*clear,0),A=surface(sign*archR,h),B=surface(sign*clear,h);
        out+=poly([a,b,B,A],c,ink,.48)+masonry(a,b,A,B,c,{rowHeight:4,block:6});
      }
    }
    // Deck joins the same level on both flanking towers.
    const start=[a.p[0]+ux*towerRadius*.86,a.p[1]+uy*towerRadius*.86,za],end=[c.p[0]-ux*towerRadius*.86,c.p[1]-uy*towerRadius*.86,zc];
    if(dist(start,end)>1)out+=wallWalk(start,end,stone,Math.min(a.wall.width??13,c.wall.width??13));
    add(gate.id,x,y,out,0);
    for(const [i,e] of pair.entries()){
      const other=pair[1-i],neighbors=e.wall.points?[e.wall.points[e.i===0?1:e.i-1]]:[];
      const entries=[other.p,...neighbors].map(p=>({angle:direct(e.p,p),z:e.wall.height}));
      const b={id:gate.id+"-tower-"+i,x:e.p[0],y:e.p[1],w:2*towerRadius,d:2*towerRadius,h:e.wall.height+14,roof:"#77807a",entries,flag:true};
      shadow(b);add(b.id,b.x,b.y,tower(b),3);
    }
  }
  art.sort((a,b)=>a.depth-b.depth||a.id.localeCompare(b.id));
  const objects=art.map(a=>'<g data-city-object="'+escapeXml(a.id)+'">'+a.markup+'</g>').join("");
  const title=escapeXml(layout.name);
  let labels="";
  for(const l of layout.labels){
    const [x,y]=point(l.x,l.y,ground(l.x,l.y));
    labels+='<text x="'+x+'" y="'+y+'" text-anchor="middle" font-family="Georgia,serif" font-size="'+(l.kind==="water"?15:9)+'" font-style="italic" letter-spacing="2" fill="'+(l.kind==="water"?"#dadcc4":"#6e6249")+'" paint-order="stroke" stroke="'+(l.kind==="water"?p.sea:p.land)+'" stroke-width="3">'+escapeXml(l.text)+'</text>';
  }
  for(const gate of layout.gates){
    const [x,y]=point(gate.x,gate.y,ground(gate.x,gate.y)+39);
    labels+='<text x="'+x+'" y="'+f(y-7)+'" text-anchor="middle" font-family="Georgia,serif" font-size="10" font-weight="600" fill="#5b4730" paint-order="stroke" stroke="#e1d1a8" stroke-width="3">'+escapeXml(gate.name||"Gate")+'</text>';
  }
  let pins="";
  const available=new Map((services??Object.entries(MAP_SERVICE_NAMES).map(([id,title])=>({id,title}))).map(s=>[s.id,s]));
  const used=[];
  if(markers)for(const b of layout.landmarks){
    const service=available.get(b.service);if(!service)continue;
    const z=ground(b.x,b.y)+ (["market","yard","track","amphitheater","harbor"].includes(b.kind)?10:b.h*.77);
    const [ax,ay]=point(b.x,b.y,z),[dx,dy]=b.pin||[0,0];
    let x=ax+dx,y=ay+dy-11;
    for(let i=0;i<20&&used.some(v=>dist(v,[x,y])<31);i++){x+=i%2? -13:20;y-=13;}
    used.push([x,y]);
    const attrs=locked||editor?' aria-disabled="true"':' role="button" tabindex="0" data-tab="'+escapeXml(b.service)+'" data-city-service="'+escapeXml(b.service)+'"';
    pins+='<g class="city-map-service city-marker" transform="translate('+f(x)+' '+f(y)+')"'+attrs+' aria-label="'+escapeXml(service.title)+'"><title>'+escapeXml(service.title)+'</title>'+
      '<path d="M0 8L'+f(ax-x)+' '+f(ay-y+6)+'" stroke="#5a4731" stroke-width="2.4" opacity=".8"/>'+
      '<circle class="city-service-hit" r="16" fill="#e5d4aa" stroke="#604a31" stroke-width="2"/><circle r="12.5" fill="#f4e5be" stroke="#a58757" stroke-width=".7"/>'+
      '<path d="'+(ICONS[b.service]||ICONS.job)+'" fill="none" stroke="#715131" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round" pointer-events="none"/>'+
      '<g class="city-marker-tip" pointer-events="none"><rect x="'+(-Math.max(52,service.title.length*3.7))+'" y="-37" width="'+(Math.max(104,service.title.length*7.4))+'" height="19" rx="3" fill="#f3dfb7" stroke="#715131"/><text y="-23" text-anchor="middle" font-family="Georgia,serif" font-size="12" fill="#423322">'+escapeXml(service.title)+'</text></g></g>';
  }
  // Cartouche is fixed to the picture; the compass north follows projection.
  const [nx,ny]=project([0,-50]),[ox,oy]=project([0,0]);const northAngle=Math.atan2(nx-ox,-(ny-oy))*180/Math.PI;
  const hasSubtitle=Boolean(layout.subtitle),bannerHeight=hasSubtitle?79:54;
  const cartouche='<g transform="translate('+(vx+30)+' '+(vy+24)+')"><path d="M0 5Q4 0 12 0H278L290 9 278 '+bannerHeight+'H12Q4 '+bannerHeight+' 0 '+(bannerHeight-6)+'Z" fill="#ded0a7" stroke="#6e5c40" stroke-width="1.5"/><path d="M6 7H273M6 '+(bannerHeight-7)+'H273" stroke="#9e885d" stroke-width=".8"/><text x="145" y="'+(hasSubtitle?34:36)+'" text-anchor="middle" font-family="Georgia,serif" font-weight="bold" font-size="29" letter-spacing="2" fill="#635039">'+escapeXml(layout.name.toUpperCase())+'</text>'+(hasSubtitle?'<text x="145" y="55" text-anchor="middle" font-family="Georgia,serif" font-style="italic" font-size="12" fill="#766147">'+escapeXml(layout.subtitle)+'</text>':'')+'</g>'+
    '<g transform="translate('+(vx+vw-44)+' '+(vy+48)+')"><circle r="27" fill="#d8c69b" stroke="#7a6849" opacity=".87"/><g transform="rotate('+f(northAngle)+')"><path d="M0-24 6 0 0 20-6 0Z" fill="#7c6342" stroke="#534631"/><path d="M0-24V20L-6 0Z" fill="#c3ab77"/><text y="-31" text-anchor="middle" font-size="12" font-family="Georgia,serif" fill="#51432d">N</text></g></g>';
  return '<svg xmlns="http://www.w3.org/2000/svg" class="city-plan city-oblique" viewBox="'+layout.camera.view.join(" ")+'" role="group" aria-label="Interactive map of '+title+'"><title>'+title+'</title>'+
    '<style>.city-marker-tip{opacity:0}.city-marker:hover .city-marker-tip,.city-marker:focus-visible .city-marker-tip{opacity:1}.city-marker[role=button]{cursor:pointer;outline:none}.city-marker[role=button]:is(:hover,:focus-visible) .city-service-hit{fill:#ffe5a2;stroke:#9b641e;stroke-width:3}</style>'+
    '<g data-layer="terrain">'+terrain+'</g><g data-layer="roads">'+roads+'</g>'+(waterways?'<g data-layer="waterways">'+waterways+'</g>':'')+'<g data-layer="shadows">'+shadows.join("")+'</g><g data-layer="structures">'+objects+'</g><g data-layer="labels">'+labels+'</g>'+cartouche+'<g data-layer="services">'+pins+'</g></svg>';
}

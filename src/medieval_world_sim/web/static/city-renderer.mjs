/* A deterministic 2.5D SVG renderer. All art is constructed in city coordinates;
 * no external images, canvas, WebGL or runtime game APIs are needed. */
import {CITY_SERVICE_NAMES} from "./city-layouts.mjs";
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
const footprintRadius = b => Math.hypot(b.w,b.d)/2;
export function generateDistricts(layout) {
  const rng=random(layout.seed), occupied=[...layout.landmarks,...layout.extras].filter(b=>!["ship","pier"].includes(b.kind));
  const result=[], roads=segments(layout.roads),walls=segments(layout.walls),radii=occupied.map(footprintRadius);
  for(const district of layout.districts){
    const xs=district.polygon.map(p=>p[0]),ys=district.polygon.map(p=>p[1]);
    const [lx,hx,ly,hy]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
    for(let attempt=0,placed=0;attempt<district.count*140&&placed<district.count;attempt++){
      const x=lx+rng()*(hx-lx),y=ly+rng()*(hy-ly), p=[x,y];
      const w=district.min+rng()*(district.max-district.min),d=w*(.60+rng()*.35);
      const radius=Math.hypot(w,d)/2;
      if(!inPolygon(p,district.polygon)||!inPolygon(p,layout.land))continue;
      const road=nearestSegment(roads,p);
      if(road.distance<road.width/2+radius+2||walls.some(s=>segmentDistanceSquared(p,s)<(radius+10)**2)||
         occupied.some((o,i)=>(x-o.x)**2+(y-o.y)**2<(radius+radii[i]+1.3)**2))continue;
      const house={id:district.id+"-"+placed,kind:"house",x:f(x),y:f(y),w:f(w),d:f(d),
        h:f(w*(.68+rng()*.38)),angle:f(road.angle+(rng()-.5)*14),
        roof:layout.palette.roof[Math.floor(rng()*layout.palette.roof.length)],
        timber:rng()>.63,chimney:rng()>.6};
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
    shadows.push(poly(rect(b,b.w+8,b.d+7).map(([x,y,z])=>t(x+5,y+6,z)), "#5b5847","none",0,'opacity=".18"'));
  }
  function house(b,{flat=false,wallColor=null,roofColor=null,detail=true}={}){
    const t=local(b), w=b.w,d=b.d,h=b.h;
    const wall=safeColor(wallColor||b.wall||p.stone), roof=safeColor(roofColor||b.roof||p.roof[0]);
    const base=rect(b).map(v=>t(...v)), top=rect(b,w,d,h).map(v=>t(...v));
    let out="";
    const visible=[];
    for(let i=0;i<4;i++){
      const j=(i+1)%4,a=project(base[i]),c=project(base[j]);
      if(c[0]<a[0]-.01)visible.push(i);
    }
    for(const i of visible){
      const j=(i+1)%4, a=base[i], c=base[j], l=dist(a,c);
      const color=shade(wall,i===1||i===3?.84:1.04);
      out+=poly([a,c,top[j],top[i]],color,ink,.8);
      if(!detail)continue;
      function facade(u,z){const v=lerp(a,c,u);v[2]+=z;return v;}
      const rows=h>27?[h*.32,h*.69]:[h*.61], count=Math.max(1,Math.floor(l/11));
      for(const row of rows)for(let k=0;k<count;k++){
        const u=(k+.5)/count,du=Math.min(.12,2/l),hh=Math.min(4.3,h*.17);
        out+=poly([facade(u-du,row-hh),facade(u+du,row-hh),facade(u+du,row+hh),facade(u-du,row+hh)],"#574d3e",ink,.38);
        out+=line([facade(u,row-hh),facade(u,row+hh)],shade(wall,1.2),.38);
      }
      if(i===2||visible.length===1){
        const u=.5,du=Math.min(.12,3.5/l);
        out+=poly([facade(u-du,0),facade(u+du,0),facade(u+du,Math.min(h*.43,11)),facade(u-du,Math.min(h*.43,11))],"#69503b",ink,.5);
      }
      if(b.timber){
        for(let j=0;j<=count;j++)out+=line([facade(j/count,0),facade(j/count,h)],"#70523e",.9);
        out+=line([facade(0,h*.49),facade(1,h*.49)],"#70523e",1.2);
      }else {
        for(let z=6;z<h-2;z+=7)out+=line([facade(0,z),facade(Math.min(.24,5/l),z)],shade(wall,.78),.5);
      }
    }
    if(flat)return out+poly(top,shade(wall,1.06),ink,.85);
    const over=1.4,rise=Math.max(4,Math.min(d*.43,h*.68));
    const ridge=[t(-w/2-over,0,h+rise),t(w/2+over,0,h+rise)];
    const eaves=rect(b,w+over*2,d+over*2,h).map(v=>t(...v));
    // End gables close the roof volume; the two sloping faces share a ridge.
    out+=poly([eaves[0],eaves[3],ridge[0]],shade(wall,.88),ink,.65)+poly([eaves[1],eaves[2],ridge[1]],shade(wall,.95),ink,.65);
    const panels=[[eaves[0],eaves[1],ridge[1],ridge[0]],[ridge[0],ridge[1],eaves[2],eaves[3]]];
    const sorted=panels.map((v,i)=>({v,i,depth:v.reduce((s,k)=>s+project(k)[1],0)})).sort((a,b)=>a.depth-b.depth);
    for(const {v,i} of sorted){
      out+=poly(v,shade(roof,i?.81:1.09),ink,.9);
      // Tile courses and offset seams, increasingly subtle on small houses.
      for(let j=1;j<4;j++){
        const a=lerp(v[0],v[3],j/4),c=lerp(v[1],v[2],j/4);
        out+=line([a,c],shade(roof,.72),.42,'opacity=".63"');
        for(let k=1;k<Math.floor(w/7);k++){
          const u=(k+(j%2)*.38)/Math.floor(w/7);
          if(u<1)out+=line([lerp(a,c,u),lerp(lerp(v[0],v[3],(j-1)/4),lerp(v[1],v[2],(j-1)/4),u)],shade(roof,.8),.36,'opacity=".42"');
        }
      }
    }
    out+=line(ridge,shade(roof,.63),1.1);
    if(b.chimney){
      const q={...b,x:t(w*.27,d*.15)[0],y:t(w*.27,d*.15)[1],w:4,d:4,h:6};
      const tt=local(q,t(0,0,h+rise*.6)[2]);
      const lower=rect(q).map(v=>tt(...v)),upper=rect(q,4,4,6).map(v=>tt(...v));
      out+=poly([lower[1],lower[2],upper[2],upper[1]],"#8e7160",ink,.5)+poly([lower[2],lower[3],upper[3],upper[2]],"#a38a71",ink,.5)+poly(upper,"#6f5748",ink,.5);
    }
    return out;
  }
  function tower(b,roofed=true){
    const t=local(b),r=b.w/2,h=b.h,roof=safeColor(b.roof||"#697775");
    const ring=(z,scale=1)=>Array.from({length:10},(_,i)=>t(Math.cos(i*2*Math.PI/10)*r*scale,Math.sin(i*2*Math.PI/10)*r*scale,z));
    const low=ring(0),high=ring(h),wall=safeColor(b.wall||p.stone);
    let out="";
    for(let i=0;i<10;i++){
      const j=(i+1)%10;
      if(project(low[j])[0]>=project(low[i])[0])continue;
      out+=poly([low[i],low[j],high[j],high[i]],shade(wall,.8+(i%4)*.085),ink,.7);
      const mid=lerp(low[i],low[j],.5),cut=(u,z)=>{const q=lerp(low[i],low[j],u);q[2]+=z;return q;};
      out+=poly([cut(.43,h*.45),cut(.57,h*.45),cut(.57,h*.65),cut(.43,h*.65)],"#51483c",ink,.4);
      if(h>23)out+=line([cut(0,h*.2),cut(1,h*.2)],shade(wall,.76),.6);
    }
    if(roofed){
      const rim=ring(h,1.1),peak=t(0,0,h+r*1.35);
      const faces=rim.map((v,i)=>[v,rim[(i+1)%10],peak]).sort((a,b)=>a.reduce((s,v)=>s+project(v)[1],0)-b.reduce((s,v)=>s+project(v)[1],0));
      faces.forEach((v,i)=>out+=poly(v,shade(roof,.78+(i%5)*.07),ink,.65));
      out+=line([peak,t(0,0,h+r*1.35+6)],ink,1);
    }else{
      out+=poly(high,shade(wall,.94),ink,.7);
      for(let i=0;i<10;i+=2){
        const j=(i+1)%10,up=v=>[v[0],v[1],v[2]+4];
        out+=poly([high[i],high[j],up(high[j]),up(high[i])],shade(wall,.95),ink,.6);
      }
    }return out;
  }
  const component=(b,dx,dy,w,d,h,kind="house",more={})=>{
    const t=local(b),[x,y]=t(dx,dy);
    return {...b,x,y,w,d,h,kind,...more};
  };
  const ordered=parts=>parts.sort((a,b)=>point(a.x,a.y)[1]-point(b.x,b.y)[1]).map(c=>c.kind==="tower"?tower(c,c.roofed!==false):house(c,{flat:c.flat,wallColor:c.wall,detail:c.detail!==false})).join("");
  function court(b,color="#c4ac7d"){
    return poly(rect(b).map(v=>local(b)(...v)),color,shade(color,.7),1);
  }
  function landmark(b){
    const t=local(b),w=b.w,d=b.d,h=b.h;
    switch(b.kind){
      case "castle":{
        const keep=component(b,0,0,w*.69,d*.67,h,"house",{roof:"#677270",flat:true});
        const towers=[[-.38,-.38],[.38,-.38],[-.38,.38],[.38,.38]].map(([x,y])=>component(b,w*x,d*y,20,20,h*.76,"tower",{roofed:false}));
        let out=court(b,"#b7a789")+ordered([...towers.slice(0,2),keep]);
        // A separate watchtower rises above the roof, not from the ground.
        const roofTower=component(b,-w*.09,-d*.04,w*.24,d*.24,27,"tower",
          {zBase:ground(b.x,b.y)+h,roof:"#617675"});
        out+=tower(roofTower,true)+ordered(towers.slice(2));
        const [x,y,z]=t(-w*.09,-d*.04,h+27+w*.24*.675);
        out+=line([[x,y,z],[x,y,z+15]],ink,1.3)+poly([[x,y,z+15],[x+16,y,z+11],[x,y,z+7]],"#9a593d",ink,.6);
        return out;
      }
      case "cathedral":{
        const stone="#ccb994";
        return court(b,"#c9b38b")+ordered([
          component(b,0,0,w*.72,d*.55,h*.66,"house",{wall:stone}),
          component(b,5,0,w*.26,d*.91,h*.58,"house",{angle:b.angle+90,wall:stone}),
          component(b,-w*.39,0,22,22,h,"tower",{roof:"#687e7a",wall:stone}),
          component(b,w*.26,d*.20,14,14,h*.8,"tower",{wall:stone,roof:"#687e7a"})]);
      }
      case "academy":
        return court(b,"#a4a477")+ordered([
          component(b,0,-d*.34,w*.87,d*.28,h*.83),
          component(b,-w*.36,0,w*.22,d*.73,h*.9,"house",{angle:b.angle+90}),
          component(b,w*.36,0,w*.22,d*.73,h*.9,"house",{angle:b.angle+90}),
          component(b,0,d*.34,w*.42,d*.26,h*.63),
          component(b,-w*.34,-d*.33,13,13,h,"tower")])+poly([t(-9,-9),t(9,-9),t(9,9),t(-9,9)],"#87a29d",ink,.6);
      case "market":{
        let out=court(b,"#d7c198");
        const colors=["#a56148","#778b85","#a58d4f","#aa8362"];
        for(let i=0;i<6;i++){
          const x=(i%3-1)*w*.29,y=(i<3?-1:1)*d*.31,c=colors[i%4],a=11,bb=7;
          out+=poly([t(x-a,y-bb,0),t(x+a,y-bb,0),t(x+a,y+bb,0),t(x-a,y+bb,0)],"#a48a64",ink,.6);
          for(let k=0;k<4;k++)out+=line([t(x+(k%2?1:-1)*a,y+(k<2?1:-1)*bb,0),t(x+(k%2?1:-1)*a,y+(k<2?1:-1)*bb,h)],"#6b543c",.8);
          for(let k=0;k<5;k++){const v=-a+2*a*k/5,v2=-a+2*a*(k+1)/5;
            out+=poly([t(x+v,y-bb,h),t(x+v2,y-bb,h),t(x+v2,y+bb,h),t(x+v,y+bb,h)],k%2?"#e0cba0":c,ink,.42);}
        }
        return out+poly(Array.from({length:12},(_,i)=>t(Math.cos(i*Math.PI/6)*8,Math.sin(i*Math.PI/6)*8)),"#8fa39a",ink,1.4);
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
        const ring=(s)=>Array.from({length:56},(_,i)=>t(Math.cos(i*Math.PI/28)*w/2*s,Math.sin(i*Math.PI/28)*d/2*s));
        return poly(ring(1.08),"#8f9465",ink,1)+poly(ring(1),"#b88d60",ink,1.2)+poly(ring(.69),"#a6a573",ink,.9)+line([t(-w/2,0),t(-w*.35,0)],"#f1dfb4",2)+ordered([component(b,0,-d*.48,w*.48,14,14)]);
      }
      case "harbor":return ordered([component(b,w*.35,d*.27,w*.40,d*.34,h),component(b,w*.3,-d*.3,w*.35,d*.32,h*.9)]);
      case "barracks":return court(b)+ordered([component(b,0,-d*.30,w*.85,d*.34,h*.82),component(b,0,d*.3,w*.85,d*.25,h*.82)]);
      case "stable":return court(b)+ordered([component(b,-w*.26,0,w*.44,d*.76,h),component(b,w*.25,-d*.28,w*.45,d*.28,h*.68)]);
      case "forge":return ordered([component(b,-w*.15,0,w*.7,d,h,"house",{chimney:true}),component(b,w*.28,0,12,d*.72,h*.72,"house",{flat:true,wall:"#aa9280"})]);
      case "workshop":return ordered([component(b,-w*.23,0,w*.46,d,h,"house",{timber:true}),component(b,w*.24,0,w*.42,d*.85,h*.82)]);
      case "tavern":return house({...b,timber:true,chimney:true});
      case "hall":return house({...b,chimney:true});
      case "pier":{
        const q=local(b,0);let out=poly(rect(b,w,d,h).map(v=>q(...v)),"#b19a72",ink,1);
        for(let x=-w/2;x<=w/2;x+=6)out+=line([q(x,-d/2,h),q(x,d/2,h)],"#7d6849",.55);
        for(let x=-w/2;x<=w/2;x+=20)for(const y of [-d/2,d/2])out+=line([q(x,y,0),q(x,y,h+3)],ink,1.6);
        return out;
      }
      case "ship":{
        const q=local(b,0),hull=[q(-w/2,0,4),q(-w*.32,-d/2,6),q(w*.27,-d/2,6),q(w/2,0,5),q(w*.27,d/2,6),q(-w*.32,d/2,6)];
        let out=poly([q(-w/2,0,2),q(-w*.32,d/2,1),q(w*.27,d/2,1),q(w/2,0,3),...hull.slice(3).reverse()],"#6e513b",ink,.9)+poly(hull,"#aa8a61",ink,1);
        out+=line([q(0,0,5),q(0,0,h)],"#5d4b37",1.8)+poly([q(-w*.22,0,h*.76),q(w*.22,0,h*.76),q(w*.16,d*.25,h*.18),q(-w*.15,d*.4,h*.18)],"#e2d0a8",ink,.7);
        out+=line([q(-w/2,0,4),q(0,0,h),q(w/2,0,5)],"#78674d",.6);
        return out;
      }
      case "tower":return tower(b);
      default:return house(b);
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
  // Fine seeded stipple follows land and adds an engraved-map texture.
  for(let i=0;i<1750;i++){
    const x=-50+rng()*1450,y=-100+rng()*1350;
    if(!inPolygon([x,y],layout.land))continue;
    const [px,py]=point(x,y,ground(x,y));
    terrain+='<path d="M'+px+' '+py+'l'+f(1+rng()*3)+' -1" stroke="#777658" opacity=".28" stroke-width=".65"/>';
  }
  for(const hill of layout.hills){
    for(let j=0;j<6;j++){
      const r=hill.r*(1-j*.11);
      const contour=Array.from({length:48},(_,i)=>[hill.x+r*Math.cos(i*Math.PI/24),hill.y+r*Math.sin(i*Math.PI/24)]);
      terrain+=gpoly(contour,shade(p.land,.97+j*.014),"#8f9067",.7,'opacity=".72"');
    }
  }
  let roads="";
  for(const road of layout.roads){
    roads+=gline(road.points,"#958263",road.width+3)+gline(road.points,p.road,road.width);
    if(road.width>20)roads+=gline(road.points,"#bea47d",.8,'stroke-dasharray="2 5" opacity=".57"');
  }
  // Outer farmland, scattered trees, and the individual residential lots.
  const trees=[], residences=generateDistricts(layout), solidLots=[...residences,...layout.landmarks,...layout.extras];
  for(const feature of layout.scenery){
    const xs=feature.polygon.map(v=>v[0]),ys=feature.polygon.map(v=>v[1]);
    const [lx,hx,ly,hy]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
    if(feature.kind==="fields"){
      for(let k=0;k<feature.count;k++){
        const x=lx+24+rng()*(hx-lx-48),y=ly+20+rng()*(hy-ly-40);
        if(!inPolygon([x,y],feature.polygon))continue;
        const b={x,y,w:46+rng()*23,d:29+rng()*15,angle:18};
        const t=local(b); terrain+=poly(rect(b).map(v=>t(...v)),k%2?"#c3b47e":"#a3a06f","#8b825d",.7);
        for(let j=-b.w/2+3;j<b.w/2;j+=5)terrain+=line([t(j,-b.d/2),t(j,b.d/2)],"#89825c",.55);
      }
      continue;
    }
    for(let attempt=0,placed=0;attempt<feature.count*15&&placed<feature.count;attempt++){
      const x=lx+rng()*(hx-lx),y=ly+rng()*(hy-ly),r=5+rng()*8;
      if(!inPolygon([x,y],feature.polygon)||!inPolygon([x,y],layout.land)||nearestRoad(layout,[x,y]).distance<18+r||
        trees.some(t=>dist([x,y],t)<r+5)||solidLots.some(b=>dist([x,y],[b.x,b.y])<footprintRadius(b)+r+2))continue;
      trees.push([x,y]);placed++;
      const z=ground(x,y),[px,py]=point(x,y,z+9+r),[sx,sy]=point(x+3,y+4,z);
      shadows.push('<ellipse cx="'+sx+'" cy="'+sy+'" rx="'+f(r*1.2)+'" ry="'+f(r*.58)+'" fill="#5a6045" opacity=".22"/>');
      let tree=line([[x,y,z],[x,y,z+12]],"#6a553d",1.9);
      tree+=circle(px,py,r,shade("#758058",.82),ink,'stroke-width=".55"')+circle(px-r*.37,py-r*.17,r*.73,"#879363",ink,'stroke-width=".45"')+circle(px+r*.38,py+r*.08,r*.68,"#7b875a",ink,'stroke-width=".45"')+circle(px-r*.20,py-r*.47,r*.45,"#9a9e6e","#65724b",'stroke-width=".35"');
      add(feature.id+"-"+placed,x,y,tree);
    }
  }
  for(const b of [...residences,...layout.extras,...layout.landmarks]){
    if(!["pier","ship","track","market","yard","harbor"].includes(b.kind))shadow(b);
    add(b.id,b.x,b.y,landmark(b),b.d*.22);
  }
  function wallSegment(a,b,h){
    const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy),nx=-dy/l*4,ny=dx/l*4;
    if(l<.1)return "";
    const base=[[a[0]+nx,a[1]+ny],[b[0]+nx,b[1]+ny],[b[0]-nx,b[1]-ny],[a[0]-nx,a[1]-ny]].map(v=>[...v,ground(...v)]);
    const top=base.map(v=>[v[0],v[1],v[2]+h]),stone=safeColor(p.stone);let out="";
    for(let i=0;i<4;i++){const j=(i+1)%4;if(project(base[j])[0]>=project(base[i])[0])continue;
      out+=poly([base[i],base[j],top[j],top[i]],shade(stone,i===0||i===2?.83:.94),ink,.8);
      for(let z=5;z<h;z+=6)out+=line([lerp(base[i],top[i],z/h),lerp(base[j],top[j],z/h)],shade(stone,.73),.45);
    }
    out+=poly(top,shade(stone,1.13),ink,.6);
    const n=Math.max(1,Math.round(l/8));
    for(let k=0;k<n;k+=2){
      const u=k/n,v=Math.min(1,(k+.78)/n),q=[lerp(top[0],top[1],u),lerp(top[0],top[1],v),lerp(top[3],top[2],v),lerp(top[3],top[2],u)],up=q.map(v=>[v[0],v[1],v[2]+4]);
      out+=poly([q[2],q[3],up[3],up[2]],shade(stone,.88),ink,.5)+poly(up,shade(stone,1.12),ink,.5);
    }return out;
  }
  for(const wall of layout.walls){
    for(let i=1;i<wall.points.length;i++){
      const a=wall.points[i-1],b=wall.points[i],len=dist(a,b),n=Math.ceil(len/30);
      for(let k=0;k<n;k++){
        const u=lerp(a,b,k/n),v=lerp(a,b,(k+1)/n),m=lerp(u,v,.5);
        add(wall.id+"-segment-"+i+"-"+k,...m,wallSegment(u,v,wall.height));
      }
    }
    for(const [i,[x,y]] of wall.points.entries()){
      const b={x,y,w:20,d:20,h:wall.height+9,roof:"#72817a"};
      shadow(b);add(wall.id+"-tower-"+i,x,y,tower(b),4);
    }
  }
  for(const gate of layout.gates){
    const b={...gate,w:42,d:13,h:30,roof:"#77807a"},t=local(b);
    const a=component(b,-17,0,20,20,36,"tower"),c=component(b,17,0,20,20,36,"tower");
    const arch=poly([t(-13,-6,18),t(13,-6,18),t(13,-6,29),t(-13,-6,29)],p.stone,ink,.8)+
      poly([t(-13,-6,29),t(13,-6,29),t(13,6,29),t(-13,6,29)],shade(p.stone,1.14),ink,.8)+
      poly([t(-13,6,18),t(13,6,18),t(13,6,29),t(-13,6,29)],shade(p.stone,.82),ink,.8);
    add(gate.id,b.x,b.y,arch+ordered([a,c]),5);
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
  const available=new Map((services??Object.entries(CITY_SERVICE_NAMES).map(([id,title])=>({id,title}))).map(s=>[s.id,s]));
  const used=[];
  if(markers)for(const b of layout.landmarks){
    const service=available.get(b.service);if(!service)continue;
    const z=ground(b.x,b.y)+ (["market","yard","track","harbor"].includes(b.kind)?10:b.h*.77);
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
  const cartouche='<g transform="translate('+(vx+30)+' '+(vy+24)+')"><path d="M0 5Q4 0 12 0H278L290 9 278 79H12Q4 79 0 73Z" fill="#ded0a7" stroke="#6e5c40" stroke-width="1.5"/><path d="M6 7H273M6 72H273" stroke="#9e885d" stroke-width=".8"/><text x="145" y="34" text-anchor="middle" font-family="Georgia,serif" font-weight="bold" font-size="29" letter-spacing="2" fill="#635039">'+escapeXml(layout.name.toUpperCase())+'</text><text x="145" y="55" text-anchor="middle" font-family="Georgia,serif" font-style="italic" font-size="12" fill="#766147">'+escapeXml(layout.subtitle||"")+'</text></g>'+
    '<g transform="translate('+(vx+vw-44)+' '+(vy+48)+')"><circle r="27" fill="#d8c69b" stroke="#7a6849" opacity=".87"/><g transform="rotate('+f(northAngle)+')"><path d="M0-24 6 0 0 20-6 0Z" fill="#7c6342" stroke="#534631"/><path d="M0-24V20L-6 0Z" fill="#c3ab77"/><text y="-31" text-anchor="middle" font-size="12" font-family="Georgia,serif" fill="#51432d">N</text></g></g>';
  return '<svg xmlns="http://www.w3.org/2000/svg" class="city-plan city-oblique" viewBox="'+layout.camera.view.join(" ")+'" role="group" aria-label="Interactive map of '+title+'"><title>'+title+'</title>'+
    '<style>.city-marker-tip{opacity:0}.city-marker:hover .city-marker-tip,.city-marker:focus-visible .city-marker-tip{opacity:1}.city-marker[role=button]{cursor:pointer;outline:none}.city-marker[role=button]:is(:hover,:focus-visible) .city-service-hit{fill:#ffe5a2;stroke:#9b641e;stroke-width:3}</style>'+
    '<g data-layer="terrain">'+terrain+'</g><g data-layer="roads">'+roads+'</g><g data-layer="shadows">'+shadows.join("")+'</g><g data-layer="structures">'+objects+'</g><g data-layer="labels">'+labels+'</g>'+cartouche+'<g data-layer="services">'+pins+'</g></svg>';
}

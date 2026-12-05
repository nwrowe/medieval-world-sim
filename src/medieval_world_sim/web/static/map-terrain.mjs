// Continuous relief illustration. Input is exclusively the server's public
// relief and discovered cells; never request the unfiltered designer atlas.
const SQRT3 = Math.sqrt(3);
const palette = {
  grassland:[151,177,109], forest:[83,130,85], rainforest:[60,109,76],
  taiga:[85,121,96], wetland:[111,151,122], hills:[156,159,117],
  mountain:[147,143,128], alpine:[147,143,128], tundra:[174,184,157],
  desert:[205,176,123], steppe:[182,177,112], ocean:[61,119,143], lake:[80,139,151]
};
const gray = [[111,132,141],[153,158,150],[143,148,142],[135,136,131],[153,151,145]];
const tiers = [0,125,450,1100,1800];
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
const smooth=t=>t*t*(3-2*t);
const mix=(a,b,t)=>a+(b-a)*t;
function hash(x,y,seed=0) {
  let n=Math.imul(x+1,374761393)^Math.imul(y+1,668265263)^Math.imul(seed+5,1274126177);
  n=Math.imul(n^(n>>>13),1274126177);
  return ((n^(n>>>16))>>>0)/4294967295;
}
function cubic(p,n) {
  const i=Math.floor(p),t=p-i,t2=t*t,t3=t2*t;
  return [[-1,0,1,2].map(k=>clamp(i+k,0,n-1)),
    [-.5*t+t2-.5*t3,1-2.5*t2+1.5*t3,.5*t+2*t2-1.5*t3,-.5*t2+.5*t3]];
}
function noiseField(w,h,cell,seed) {
  const rows=Math.floor(h/cell)+2, nx=Math.floor(w/cell)+2;
  const result=new Float32Array(rows*w);
  for(let y=0;y<rows;y++) {
    const knots=Array.from({length:nx},(_,x)=>2*hash(x,y,seed)-1);
    for(let x=0;x<w;x++) {
      const i=Math.floor(x/cell);
      result[y*w+x]=mix(knots[i],knots[i+1],smooth((x%cell)/cell));
    }
  }
  return {rows:result,cell};
}
export function terrainPixels(atlas,r=14) {
  const W=atlas.width,H=atlas.height,spacing=SQRT3*r;
  const width=Math.ceil(spacing*(W+.5)),height=Math.ceil(r*(1.5*(H-1)+2));
  const known=new Map(atlas.tiles.map(t=>[t.i,t]));
  const elevations=Array.from(atlas.relief,(tier,i)=>known.get(i)?.elevation_m??tiers[+tier]);
  // Cubic height interpolation across staggered hex rows, then local relief
  // normals. Palette is intentionally unlit until the final pixel pass.
  const rowHeight=new Float32Array(width*H);
  const weights=[0,.5].map(off=>Array.from({length:width},(_,x)=>cubic((x+.5)/spacing-.5-off,W)));
  for(let y=0;y<H;y++) for(let x=0;x<width;x++) {
    const [ids,ws]=weights[y&1][x];
    rowHeight[y*width+x]=ids.reduce((v,i,k)=>v+elevations[y*W+i]*ws[k],0);
  }
  const macro=new Float32Array(width*height),detail=new Float32Array(width*height);
  const noises=[1.25,.65,.30].map((v,i)=>noiseField(width,height,Math.max(3,Math.round(r*v)),i+71));
  for(let y=0;y<height;y++) {
    const [ids,ws]=cubic((y+.5-r)/(r*1.5),H);
    const offsets=ids.map(i=>i*width);
    const ns=noises.map(f=>[f.rows,Math.floor(y/f.cell)*width,smooth((y%f.cell)/f.cell)]);
    for(let x=0;x<width;x++) {
      const j=y*width+x;
      const h=macro[j]=Math.max(0,rowHeight[offsets[0]+x]*ws[0]+rowHeight[offsets[1]+x]*ws[1]+rowHeight[offsets[2]+x]*ws[2]+rowHeight[offsets[3]+x]*ws[3]);
      const a=mix(ns[0][0][ns[0][1]+x],ns[0][0][ns[0][1]+width+x],ns[0][2]);
      const b=mix(ns[1][0][ns[1][1]+x],ns[1][0][ns[1][1]+width+x],ns[1][2]);
      const c=mix(ns[2][0][ns[2][1]+x],ns[2][0][ns[2][1]+width+x],ns[2][2]);
      detail[j]=h+(15+45*smooth(clamp((h-450)/900)))*((.5-Math.abs(a))*1.25+.48*b+.20*c);
    }
  }
  // Interpolate only discovered colors and public gray relief. A continuous
  // discovery weight feathers the charted edge without introducing hidden data.
  const rowColors=new Float32Array(H*width*12);
  const nodes=Array.from(atlas.relief,(tier,i)=>{
    const t=known.get(i), color=t?(palette[t.biome]||palette.grassland):[0,0,0];
    const land=+tier!==0;
    return [t&&land?1:0,...(land?color:[0,0,0]),t&&!land?1:0,
      ...(!land?color:[0,0,0]),...gray[+tier],land?1:0];
  });
  for(let y=0;y<H;y++) for(let x=0;x<width;x++) {
    const p=(x+.5)/spacing-.5-(y&1)*.5;
    const a=clamp(Math.floor(p),0,W-1),b=Math.min(W-1,a+1),f=smooth(clamp(p-a));
    const u=nodes[y*W+a],v=nodes[y*W+b],j=(y*width+x)*12;
    for(let k=0;k<12;k++) rowColors[j+k]=mix(u[k],v[k],f);
  }
  const rgba=new Uint8ClampedArray(width*height*4),ground=(atlas.cell_km||3)*1000/spacing;
  for(let y=0;y<height;y++) {
    const p=(y+.5-r)/(r*1.5),a=clamp(Math.floor(p),0,H-1),b=Math.min(H-1,a+1),f=smooth(clamp(p-a));
    for(let x=0;x<width;x++) {
      const j=y*width+x, k=j*4, u=(a*width+x)*12,v=(b*width+x)*12;
      const c0=mix(rowColors[u],rowColors[v],f);
      const waterWeight=mix(rowColors[u+4],rowColors[v+4],f);
      const land=mix(rowColors[u+11],rowColors[v+11],f);
      // A soft transition across the charted fringe rounds and feathers the
      // former nearest-hex boundary. Colors come only from known nodes.
      const coverage=smooth(clamp((c0+waterWeight-.18)/.64));
      const h=macro[j],high=smooth(clamp((h-500)/750));
      const nx=-(detail[y*width+Math.min(width-1,x+1)]-detail[y*width+Math.max(0,x-1)])*4.75/ground;
      const ny=-(detail[Math.min(height-1,y+1)*width+x]-detail[Math.max(0,y-1)*width+x])*4.75/ground;
      const illum=(-.52*nx-.49*ny+.70)/Math.sqrt(1+nx*nx+ny*ny);
      const shade=clamp(.97-.11*high+(.32+.24*high)*(illum-.54),.51,1.23);
      const snow=smooth(clamp((detail[j]-1880)/145));
      const shift=.035*Math.sin(x*.045)*Math.sin(y*.074)+.018*Math.sin(x*.14)*Math.sin(y*.17);
      const cut=.5+shift, alpha=smooth(clamp((land-cut+.035)/.07));
      const shallows=smooth(clamp((land-cut+.27)/.27))*.64;
      const green=c0>.001?mix(rowColors[u+2],rowColors[v+2],f)/c0:153;
      const dark=smooth(clamp((170-green)/40))*(1-high);
      const localShade=1+(shade-1)*(1+1.05*dark);
      const variation=(detail[j]-h)*(.30-.24*high)*(1+dark);
      for(let c=0;c<3;c++) {
        const grayColor=mix(rowColors[u+8+c],rowColors[v+8+c],f);
        const grayDry=grayColor*shade+(detail[j]-h)*(.30-.24*high);
        let dry=grayDry, wet=grayColor;
        if(coverage>0 && c0>.001) {
          const knownDry=mix(mix(rowColors[u+1+c],rowColors[v+1+c],f)/c0,[227,228,216][c],snow)*localShade+variation;
          dry=mix(grayDry,knownDry,coverage);
        }
        if(coverage>0 && waterWeight>.001) {
          const knownWet=mix(mix(rowColors[u+5+c],rowColors[v+5+c],f)/waterWeight,[120,181,170][c],shallows);
          wet=mix(grayColor,knownWet,coverage);
        }
        rgba[k+c]=mix(wet,dry,alpha);
      }
      rgba[k+3]=255;
    }
  }
  return {width,height,rgba};
}
let cachedKey="",cachedURL="",cachedAtlas=null, generation=0;
let worker=null, inFlight=null, queued=null, workerFailed=false;
function rasterKey(atlas) {
  return atlas.width+":"+atlas.height+":"+atlas.cell_km+":"+atlas.relief+"|"+
    atlas.tiles.map(t=>[t.i,t.biome,t.elevation_m].join(":")).join(",");
}
function imageURL({width,height,rgba}) {
  const c=document.createElement("canvas"),ctx=c.getContext("2d");
  if(!ctx) return "";
  c.width=width;c.height=height;
  ctx.putImageData(new ImageData(rgba,width,height),0,0);
  return c.toDataURL("image/png");
}
// An earlier raster may only be reused when every cell it shows is still
// authorized. Never retain another account's discovered terrain after login.
export function safeRasterReuse(previous, next) {
  if (!previous || previous.width !== next.width || previous.height !== next.height ||
      previous.cell_km !== next.cell_km || previous.relief !== next.relief) return false;
  const known = new Map(next.tiles.map(t=>[t.i,t]));
  return previous.tiles.every(t=>{
    const n=known.get(t.i);
    return n && n.biome===t.biome && n.elevation_m===t.elevation_m;
  });
}
function runQueued() {
  if(inFlight || !queued || !worker) return;
  inFlight=queued;queued=null;
  worker.postMessage({id:inFlight.id,atlas:inFlight.atlas});
}
// Fade only additive, authorized raster updates; the old image is a safe
// subset of the new one. Never retain a raster across an unsafe map change.
function revealRaster(image, url) {
  if (!image.cloneNode || !image.animate ||
      globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ||
      !image.getAttribute("href") || image.getAttribute("href") === url) {
    image.setAttribute("href",url);
    return;
  }
  const parent = image.parentNode;
  parent.querySelector(".survey-terrain-fading")?.remove();
  const previous = image.cloneNode(false);
  previous.removeAttribute("data-raster-id");
  previous.setAttribute("class","survey-terrain-fading");
  parent.insertBefore(previous,image.nextSibling);
  // Wait until the new image is decoded before fading the old one away.
  const listeners = new AbortController();
  const cleanup = () => { listeners.abort(); previous.remove(); };
  const timeout = setTimeout(cleanup,1000);
  const settle = () => { clearTimeout(timeout); listeners.abort(); };
  image.addEventListener("load",() => {
    settle();
    if (!previous.isConnected || image.getAttribute("href") !== url) {
      previous.remove();
      return;
    }
    previous.animate([{opacity:1},{opacity:0}],{duration:240,fill:"forwards"}).onfinish =
      () => previous.remove();
  },{signal:listeners.signal});
  image.addEventListener("error",() => {settle();previous.remove();},{signal:listeners.signal});
  image.setAttribute("href",url);
}
function installWorker() {
  if(worker) return true;
  if(workerFailed || typeof Worker==="undefined") return false;
  try {
    worker=new Worker("/map-terrain-worker.mjs",{type:"module"});
    worker.onmessage=({data})=>{
      const task=inFlight;inFlight=null;
      // An intermediate render can still be displayed if it is a safe
      // subset of the newest requested survey, even during sustained travel.
      // An account change or older non-subset request invalidates it.
      const authorized=task && data.id===task.id &&
        (task.id===generation || (queued?.id===generation &&
          safeRasterReuse(task.atlas,queued.atlas)));
      if(authorized) {
        cachedURL=data.url || imageURL(data);cachedKey=task.key;cachedAtlas=task.atlas;
        const image=document.querySelector('.survey-terrain[data-raster-id="'+generation+'"]');
        if(image) revealRaster(image,cachedURL);
      }
      runQueued();
    };
    worker.onerror=()=>{
      worker?.terminate();worker=null;inFlight=queued=null;workerFailed=true;
      // A future render can use the synchronous fallback.
      generation++;
    };
    return true;
  } catch { worker=null;workerFailed=true;return false; }
}
export function terrainImage(atlas) {
  if(typeof document==="undefined") return null;
  // The worker/cache only requires non-sensitive, already-surveyed terrain.
  atlas={width:atlas.width,height:atlas.height,cell_km:atlas.cell_km,relief:atlas.relief,
    tiles:atlas.tiles.map(({i,biome,elevation_m})=>({i,biome,elevation_m}))};
  const key=rasterKey(atlas);
  if(key===cachedKey) {
    // Going back to a previously cached view invalidates pending newer work.
    if(queued || (inFlight && inFlight.id===generation)) { generation++;queued=null; }
    return {url:cachedURL,id:generation};
  }
  if(!safeRasterReuse(cachedAtlas,atlas) || !installWorker()) {
    generation++;queued=null;
    cachedURL=imageURL(terrainPixels(atlas));cachedKey=key;cachedAtlas=atlas;
    return {url:cachedURL,id:generation};
  }
  if(queued?.key===key) return {url:cachedURL,id:queued.id};
  if(inFlight?.key===key && inFlight.id===generation) return {url:cachedURL,id:inFlight.id};
  // Keep the last safe raster on screen while a single worker computes the
  // newly discovered terrain; coalesce intermediate updates during fast travel.
  queued={id:++generation,key,atlas};
  runQueued();
  return {url:cachedURL,id:generation};
}
export function terrainDecoration(atlas,center) {
  const skip=new Set(atlas.towns.map(t=>t.y*atlas.width+t.x));
  for(const [a,b] of atlas.rivers||[]) {skip.add(a);skip.add(b);}
  const out=[];
  for(const t of atlas.tiles) {
    if(t.road||t.sites?.length||skip.has(t.i)) continue;
    const x=t.i%atlas.width,y=Math.floor(t.i/atlas.width),[cx,cy]=center(x,y);
    const r=hash(x,y),field=.5+.24*Math.sin(x*.65+y*.31)+.20*Math.sin(x*.28-y*.91+7);
    const tree=["forest","rainforest"].includes(t.biome);
    const sparse=["taiga","wetland"].includes(t.biome);
    const grassy=["grassland","hills","steppe"].includes(t.biome);
    const dune=t.biome==="desert";
    if(!(tree||sparse||grassy||dune)||r>(tree?.42+.45*field:sparse?.22:dune?.16:.48+.20*field)) continue;
    const n=tree?1+Math.floor(field*4):sparse||dune?1:1+Math.floor(field*3);
    for(let k=0;k<n;k++) {
      const xx=cx+(hash(x,y,k+21)-.5)*7,yy=cy+(hash(x,y,k+41)-.5)*5.5;
      const mark=tree?'<ellipse cy="1.4" rx="2.4" ry=".8" fill="#294735" opacity=".4"/><path d="M0 -4L-2.2 .2H-1.2L-2.4 1.7H2.4L1.2 .2H2.2Z" fill="#315e3e" stroke="#224b31" stroke-width=".3"/><path d="M0 -3.4L-1.6 .1H-.7L-1.6 1.3H0Z" fill="#85a469"/>':dune?'<path d="M-3 1Q0 -2 3 0" fill="none" stroke="#92764a" stroke-width=".5"/>':'<path d="M-2 1Q-2 -1 -1 .2L0 1Q0 -2 1 -.8L2 1M0 1L2 -1" fill="none" stroke="#4e6946" stroke-width=".55"/>';
      out.push('<g transform="translate('+xx.toFixed(1)+' '+yy.toFixed(1)+')" opacity="'+(tree?.84:.5)+'">'+mark+'</g>');
    }
  }
  return out.join("");
}
// Trace each graph run once; shared junctions remain at real tile centres.
export function roadPaths(edges,point) {
  const adj=new Map(),used=new Set(),out=[];
  const key=(a,b)=>a<b?a+":"+b:b+":"+a;
  for(const [a,b] of edges) {
    if(!adj.has(a))adj.set(a,[]);if(!adj.has(b))adj.set(b,[]);
    adj.get(a).push(b);adj.get(b).push(a);
  }
  function trace(start,next) {
    const run=[start,next];used.add(key(start,next));
    while(adj.get(next).length===2) {
      const n=adj.get(next).find(v=>!used.has(key(next,v)));
      if(n===undefined)break;
      used.add(key(next,n));run.push(n);next=n;
    }
    const p=run.map(point),fmt=p=>p.map(v=>v.toFixed(1)).join(",");
    let d="M"+fmt(p[0]);
    for(let i=1;i<p.length-1;i++) {
      const a=p[i-1],b=p[i],c=p[i+1],u=b.map((v,j)=>mix(v,a[j],.23)),v=b.map((v,j)=>mix(v,c[j],.23));
      d+="L"+fmt(u)+"Q"+fmt(b)+" "+fmt(v);
    }
    out.push('<path d="'+d+'L'+fmt(p.at(-1))+'"/>');
  }
  for(const [a,ns] of adj) if(ns.length!==2) for(const b of ns) if(!used.has(key(a,b))) trace(a,b);
  for(const [a,b] of edges) if(!used.has(key(a,b))) trace(a,b);
  return out.join("");
}
export function riverPaths(rivers,point) {
  return rivers.map(([a,b,flow])=>{
    const [x,y]=point(a),[u,v]=point(b),dx=u-x,dy=v-y;
    const offset=(hash(a,b,44)-.5)*.55;
    return '<path d="M'+x.toFixed(1)+','+y.toFixed(1)+' C'+(x+dx*.33-dy*offset).toFixed(1)+','+(y+dy*.33+dx*offset).toFixed(1)+' '+(x+dx*.66+dy*offset).toFixed(1)+','+(y+dy*.66-dx*offset).toFixed(1)+' '+u.toFixed(1)+','+v.toFixed(1)+'" stroke-width="'+clamp(.75+Math.log1p(flow)*.16,.8,2.1).toFixed(2)+'"/>';
  }).join("");
}

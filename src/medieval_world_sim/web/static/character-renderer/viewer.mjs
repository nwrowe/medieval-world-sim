import * as THREE from "../character-art/phase8c-v1/vendor/three/build/three.module.js";
import {GLTFLoader} from "../character-art/phase8c-v1/vendor/three/examples/jsm/loaders/GLTFLoader.js";
import {RoomEnvironment} from "../character-art/phase8c-v1/vendor/three/examples/jsm/environments/RoomEnvironment.js";
import {MeshoptDecoder} from "../character-art/phase8c-v1/vendor/meshopt/meshopt_decoder.mjs";
import {visibleFor,initialCloth} from "./equipment.mjs";
import {installMakeHumanSkin} from "./makehuman-skin.mjs";
import {ART_VERSION,ARMOR_SLOTS,visualGear,normalizeVisual} from "./adapter.mjs";
const assetBase=new URL("/character-art/"+ART_VERSION+"/",location.origin);
const PROFILES={human:[.84,1.85],elf:[.93,2.03],dwarf:[.66,1.52],orc:[.99,2.15]};
const HAIR={brown:0x523522,black:0x211d19,auburn:0x9d5535,blond:0xd0b078,silver:0xbeb9b2};
const url=f=>new URL(f,assetBase).href;
let manifestRequest;
function getManifest(){
 return manifestRequest??=fetch(url("manifest.json")).then(r=>{if(!r.ok)throw Error("Missing approved art");return r.json()}).catch(e=>{manifestRequest=null;throw e});
}
export async function createViewer(stage,{front=false,onResize=()=>{}}={}){
 const manifest=await getManifest();
 if(manifest.version!==ART_VERSION)throw Error("Unexpected art version");
 const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,powerPreference:"high-performance"});
 renderer.setPixelRatio(front?1:Math.min(devicePixelRatio||1,2));renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.AgXToneMapping;renderer.toneMappingExposure=1;renderer.setClearColor(0,0);
 const canvas=renderer.domElement;stage.append(canvas);
 const scene=new THREE.Scene(),root=new THREE.Group();scene.add(root);
 const camera=new THREE.OrthographicCamera(-1,1,1,-1,.1,30);
 if(!front){const pmrem=new THREE.PMREMGenerator(renderer),room=new RoomEnvironment();scene.environment=pmrem.fromScene(room,.04).texture;room.dispose();pmrem.dispose();scene.environmentIntensity=0;}
 for(const [pos,color,intensity] of [[[-3,5,4],0xfff0dd,2.25],[[3,2,3],0xe4ecff,.7],[[1,4,-4],0xffe9ce,1.6]]){const l=new THREE.DirectionalLight(color,intensity);l.position.set(...pos);scene.add(l)}
 scene.add(new THREE.HemisphereLight(0xffffff,0x8b7966,.15));
 const loader=new GLTFLoader().setMeshoptDecoder(MeshoptDecoder),textureLoader=new THREE.TextureLoader();
 let disposed=false,revision=0,lineage="human",yaw=22,pending=false,base=null,skin=null,active=new Map(),cosmetics=null,mounts=null;
 const loads=new Map(),eyeTextures=new Map(),resources=new Set(),skinResources=new Set(),skins=new Map();
 function draw(){if(disposed||pending)return;pending=true;requestAnimationFrame(()=>{pending=false;if(!disposed&&stage.clientWidth&&stage.clientHeight)renderer.render(scene,camera)})}
 function resize(){const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;const [center,span0]=PROFILES[lineage],a=w/h,span=Math.max(span0,1.12/a);
  camera.position.set(0,center+(front?0:.15),3.235);camera.lookAt(0,center,.035);camera.left=-span*a/2;camera.right=span*a/2;camera.top=span/2;camera.bottom=-span/2;camera.updateProjectionMatrix();renderer.setSize(w,h,false);draw();onResize()}
 const ro=new ResizeObserver(resize);ro.observe(stage);
 function setYaw(n){yaw=((n%360)+360)%360;root.rotation.set(0,THREE.MathUtils.degToRad(yaw),0);draw()}
 setYaw(front?0:22);let pointer=null,x=0;
 if(!front){
 canvas.addEventListener("pointerdown",e=>{if(pointer!==null||e.button!==0)return;pointer=e.pointerId;x=e.clientX;canvas.setPointerCapture(pointer)});
 canvas.addEventListener("pointermove",e=>{if(e.pointerId!==pointer)return;setYaw(yaw+(e.clientX-x)*.45);x=e.clientX});
 for(const event of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(event,e=>{if(e.pointerId===pointer)pointer=null});
 canvas.addEventListener("contextmenu",e=>e.preventDefault());
 }
 const keydown=e=>{if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();setYaw(yaw+(e.key==="ArrowLeft"?-5:5))}};
 if(!front)stage.addEventListener("keydown",keydown);
 const disposeGroup=group=>{const all=new Set();group.traverse(o=>{if(!o.isMesh)return;all.add(o.geometry);for(const m of [o.material].flat()){if(!m)continue;all.add(m);for(const v of Object.values(m))if(v?.isTexture)all.add(v)}});for(const o of all)o.dispose?.()};
 function load(path,set){
  if(!manifest.assets[path])return Promise.reject(Error("Missing art: "+path));
  if(!loads.has(path)){
   const promise=loader.loadAsync(url(path)).then(({scene:group})=>{
    if(disposed){disposeGroup(group);throw Error("Viewer disposed")}
    resources.add(group);const tracked=[];
    group.traverse(o=>{if(!o.isMesh)return;let md=o;while(md&&!md.userData?.slot&&md!==group)md=md.parent;const slot=md?.userData?.slot;
      if(set&&slot)tracked.push({mesh:o,name:md.userData?.oathmereLabel||o.name.replaceAll("_"," "),set,slot,hideWhen:md.userData.hideWhen||"",showWhen:md.userData.showWhen||"",armInterfaceRole:md.userData.armInterfaceRole||""});o.frustumCulled=false});
    return {group,tracked};
   }).catch(e=>{loads.delete(path);throw e});
   loads.set(path,promise);
  }
  return loads.get(path);
 }
 function getEyeTexture(color){if(!eyeTextures.has(color)){
   const p=textureLoader.loadAsync(url("cosmetics/eye-"+color+".png")).then(t=>{if(disposed){t.dispose();throw Error("Viewer disposed")}t.flipY=false;t.colorSpace=THREE.SRGBColorSpace;t.needsUpdate=true;skinResources.add(t);return t}).catch(e=>{eyeTextures.delete(color);throw e});eyeTextures.set(color,p);
  }return eyeTextures.get(color)}
 async function update(input){
  const config=normalizeVisual(input),t=++revision,{gear,unavailable}=visualGear(config),lin=config.lineage;
  const sameBase=base?.lineage===lin;
  const cloth=initialCloth();
  const requested=ARMOR_SLOTS.flatMap(slot=>gear[slot]==="none"?[]:[["models/"+(gear[slot]==="steel"?lin:gear[slot])+"/"+slot+".glb",gear[slot]]]);
  if(gear.body==="oath")for(const [part,enabled] of Object.entries(cloth))if(enabled)requested.push(["models/oath/"+part+".glb","oath"]);
  const [baseAsset,pieces]=await Promise.all([
   load("models/"+lin+"/base.glb","steel"),
   Promise.all(requested.map(async ([path,set])=>[path,await load(path,set)]))
  ]);
  if(disposed||t!==revision)return null;
  if(!skins.has(lin)){
   const p=installMakeHumanSkin({THREE,tracked:baseAsset.tracked,draw,lineage:lin,assetBase}).then(s=>{if(disposed){s.dispose();disposeGroup(baseAsset.group);throw Error("Viewer disposed")}return s}).catch(e=>{skins.delete(lin);throw e});
   skins.set(lin,p);
  }
  const skinRequest=skins.get(lin);
  // Derive actual head visibility from the approved base anatomy masks,
  // not merely from whether the player owns a helmet.
  const headVisible=baseAsset.tracked.some(i=>/reference.*head|continuous.*upper skin/i.test(i.name)&&visibleFor(i,gear,cloth));
  const hairVisible=headVisible&&gear.helm==="none"&&config.appearance.hair!=="bald";
  let eyes=null,hair=null,iris=null,mount=null;
  let cosmeticsRequest=Promise.resolve([null,null,null,null]);
  if(headVisible){
   mounts??=fetch(url("cosmetics/mounts.json")).then(r=>{if(!r.ok)throw Error("Missing mounts");return r.json()});
   cosmeticsRequest=Promise.all([load("cosmetics/eyes.glb"),getEyeTexture(config.appearance.eyeColor),mounts.then(m=>m[lin]),hairVisible?load("cosmetics/"+config.appearance.hair+".glb"):null]);
  }
  const [newSkin,loadedCosmetics]=await Promise.all([skinRequest,cosmeticsRequest]);
  [eyes,iris,mount,hair]=loadedCosmetics;
  if(disposed||t!==revision)return null;
  // Commit a full appearance at once. Old pieces stay visible until ready.
  for(const part of active.values())root.remove(part.group);
  active=new Map(pieces);for(const part of active.values())root.add(part.group);
  if(!sameBase){if(base){root.remove(base.asset.group)}base={lineage:lin,asset:baseAsset};skin=newSkin;root.add(baseAsset.group)}
  lineage=lin;skin.setTone(config.appearance.skinTone);
  for(const item of [...baseAsset.tracked,...pieces.flatMap(([,p])=>p.tracked)])item.mesh.visible=visibleFor(item,gear,cloth);
  if(cosmetics)root.remove(cosmetics);
  cosmetics=new THREE.Group();
  if(eyes){
   cosmetics.scale.set(...mount.scale);cosmetics.position.set(...mount.translation);
   eyes.group.traverse(o=>{if(o.isMesh){const m=o.material;m.color.setHex(0xffffff);m.metalness=0;m.roughness=.38;m.alphaTest=.5;m.transparent=false;m.emissive.setHex(0xffffff);m.emissiveIntensity=.16;m.map=iris;m.emissiveMap=iris;m.needsUpdate=true}});
   cosmetics.add(eyes.group);
   if(hair){hair.group.traverse(o=>{if(o.isMesh)o.material.color.setHex(HAIR[config.appearance.hairColor])});cosmetics.add(hair.group)}
   root.add(cosmetics);
  }
  resize();draw();return {unavailable};
 }
 function dispose(){
  if(disposed)return;disposed=true;revision++;ro.disconnect();stage.removeEventListener("keydown",keydown);
  for(const p of skins.values())p.then(s=>s.dispose()).catch(()=>{});for(const g of resources)disposeGroup(g);for(const t of skinResources)t.dispose();scene.environment?.dispose();renderer.dispose();renderer.forceContextLoss();canvas.remove();resources.clear();loads.clear();eyeTextures.clear();
 }
 // Front-facing anchors use the actual model height and the same
 // orthographic camera as the render, so they follow resize and lineage.
 function impactPosition(region,outcome){
  if(!base||!stage.clientWidth||!stage.clientHeight)return null;
  const box=new THREE.Box3().setFromObject(base.asset.group),height=box.max.y-box.min.y;
  if(!Number.isFinite(height)||height<=0)return null;
  const anchors={head:[0,.93],chest:[0,.75],abdomen:[0,.61],
   left_arm:[.19,.66],right_arm:[-.19,.66],left_leg:[.075,.30],right_leg:[-.075,.30],left_foot:[.075,.07],right_foot:[-.075,.07]};
  const [x,y]=outcome==="miss"?[.34,.72]:(anchors[region]||anchors.chest);
  const point=new THREE.Vector3((box.min.x+box.max.x)/2+x*height,box.min.y+y*height,0);
  camera.updateMatrixWorld();point.project(camera);
  return {x:Math.max(8,Math.min(92,(point.x+1)*50)),y:Math.max(8,Math.min(92,(1-point.y)*50))};
 }
 function capturePortrait(){
  if(!front||!base)throw Error("Portrait not ready");
  renderer.render(scene,camera);
  const positions=Object.fromEntries(["head","chest","abdomen","left_arm","right_arm","left_leg","right_leg","left_foot","right_foot"].map(region=>[region,impactPosition(region,"hit")]));
  positions.miss=impactPosition(null,"miss");
  return {src:canvas.toDataURL("image/png"),width:canvas.width,height:canvas.height,positions};
 }
 return {update,dispose,impactPosition,capturePortrait};
}

// Render once at a fixed resolution, then release WebGL. Static combat images
// use the exact approved appearance and camera, not a separate art pipeline.
export async function renderCombatPortrait(visual){
 const stage=document.createElement("div");
 Object.assign(stage.style,{position:"fixed",left:"-10000px",top:"0",width:"320px",height:"400px",visibility:"hidden",pointerEvents:"none"});
 document.body.append(stage);
 let viewer;
 try{
  viewer=await createViewer(stage,{front:true});
  const result=await viewer.update(visual);
  if(!result)throw Error("Portrait cancelled");
  return {...viewer.capturePortrait(),...result};
 }finally{viewer?.dispose();stage.remove()}
}

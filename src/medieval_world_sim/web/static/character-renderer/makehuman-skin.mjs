// Phase 7r2: actual MakeHuman diffuse atlas, restored corner UVs.
// The source GLBs remain immutable. Each viewer uses a disposable UV-enabled
// geometry copy; the original positions, normals and skin weights are retained.
import {isSkinItem} from './shared-skin.mjs';
// Linear-light diffuse multipliers, applied to the original sRGB skin atlas.
// Fair is exactly the approved unmodified atlas; the remaining presets
// preserve its local pigmentation, lips, shading and pore detail.
export const skinTones=Object.freeze({
 fair:Object.freeze([1,1,1]),
 light:Object.freeze([.87,.76,.67]),
 medium:Object.freeze([.66,.49,.37]),
 tan:Object.freeze([.46,.30,.19]),
 deep:Object.freeze([.23,.135,.085]),
 orcGreen:Object.freeze([.38,.83,.48]),
 purple:Object.freeze([.53,.31,1.25])
});
export const normalizeSkinTone=tone=>Object.hasOwn(skinTones,tone)?tone:'fair';
export function tintSkinMaterials(materials,tone){
 const selected=normalizeSkinTone(tone);
 for(const material of materials)material.color.setRGB(...skinTones[selected]);
 return selected;
}
export function indexHash(array){
 let h=2166136261;for(const i of array)h=Math.imul(h^i,16777619)>>>0;return h;
}
export function mappingFor(geometry,entries){
 const indices=geometry.index?.array;
 if(!indices)return undefined;
 const hash=indexHash(indices);
 return Object.values(entries).find(e=>e.vertices===geometry.attributes.position.count&&e.indices===indices.length&&e.hash===hash);
}
export async function installMakeHumanSkin({THREE,tracked,draw,checkbox,lineage,assetBase}){
 const url=file=>new URL('cosmetics/'+file,assetBase).href;
 const get=async file=>{const r=await fetch(url(file));if(!r.ok)throw Error('Missing skin asset: '+file);return r};
 const [manifest,atlas]=await Promise.all([get('skin-uv/manifest.json').then(r=>r.json()),new THREE.TextureLoader().loadAsync(url('skin-diffuse.jpg'))]);
 atlas.flipY=false;atlas.colorSpace=THREE.SRGBColorSpace;atlas.anisotropy=4;atlas.needsUpdate=true;
 const entries=manifest[lineage],parts=[],buffers=new Map();
 if(!entries)throw Error('Missing skin UV lineage '+lineage);
 await Promise.all(tracked.filter(isSkinItem).map(async item=>{
  const mesh=item.mesh,originalGeometry=mesh.geometry,originalMaterial=mesh.material,entry=mappingFor(originalGeometry,entries);
  if(!entry)throw Error('Unrecognized skin geometry: '+item.name);
  if(!buffers.has(entry.file))buffers.set(entry.file,get('skin-uv/'+entry.file).then(r=>r.arrayBuffer()));
  const uv16=new Uint16Array(await buffers.get(entry.file));
  if(uv16.length!==entry.indices*2)throw Error('Invalid skin UV length: '+item.name);
  const geometry=originalGeometry.toNonIndexed();
  const uv=new Float32Array(uv16.length);for(let i=0;i<uv.length;i++)uv[i]=uv16[i]/65535;
  geometry.setAttribute('uv',new THREE.BufferAttribute(uv,2));
  const material=originalMaterial.clone();material.name='Oathmere · MakeHuman textured skin';material.map=atlas;material.color.setHex(0xffffff);material.roughness=.74;material.metalness=0;material.needsUpdate=true;
  parts.push({mesh,originalGeometry,originalMaterial,geometry,material});
 }));
 if(!parts.length)throw Error('No matching base skin surfaces');
 const apply=enabled=>{for(const p of parts){p.mesh.geometry=enabled?p.geometry:p.originalGeometry;p.mesh.material=enabled?p.material:p.originalMaterial;}draw()};
 if(checkbox){checkbox.checked=true;checkbox.onchange=()=>apply(checkbox.checked)}apply(true);
 let tone='fair';
 const materials=parts.map(p=>p.material);
 function setTone(next){tone=tintSkinMaterials(materials,next);draw();}
 return {count:parts.length,apply,setTone,dispose(){for(const p of parts){p.originalGeometry.dispose();p.originalMaterial.dispose()}},get tone(){return tone}};
}

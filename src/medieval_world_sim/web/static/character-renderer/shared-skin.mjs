// Oathmere Phase 7A — one UV-independent PBR skin for all lineage meshes.
// The locked GLBs remain read-only. Material replacements are viewer-local.
export const skinPreset=Object.freeze({
 id:'shared-warm-natural-v1',
 linearColor:[.53,.33,.235],
 roughness:.68,
 metallic:0,
});
export const isSkinItem=item=>item.set==='steel'&&item.slot==='base'&&
 /^Human reference · visible head and arms(?: \/ concealed by helm)?$/.test(item.mesh.material?.name||'');
// Object-space coordinate is stable on the original skinned mesh; the static
// variants have their posed coordinates baked. The same field covers all splits.
export const skinNoiseGLSL=`
varying vec3 vOathSkinPosition;
float oathHash(vec3 p) {
  p=fract(p*0.3183099+vec3(.13,.71,.37));
  p*=17.0;
  return fract(p.x*p.y*p.z*(p.x+p.y+p.z));
}
float oathNoise(vec3 p) {
  vec3 i=floor(p),f=fract(p);
  f=f*f*(3.0-2.0*f);
  return mix(mix(mix(oathHash(i),oathHash(i+vec3(1,0,0)),f.x),
                 mix(oathHash(i+vec3(0,1,0)),oathHash(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(oathHash(i+vec3(0,0,1)),oathHash(i+vec3(1,0,1)),f.x),
                 mix(oathHash(i+vec3(0,1,1)),oathHash(i+vec3(1,1,1)),f.x),f.y),f.z);
}
`;
export const skinColorGLSL=`
  vec3 pSkin=vOathSkinPosition;
  float broad=oathNoise(pSkin*24.0)-0.5;
  float fine=oathNoise(pSkin*115.0)-0.5;
  float pores=oathNoise(pSkin*640.0)-0.5;
  // Fade small-scale texture as the projected pixels become larger than pores.
  float poreVisibility=1.0-smoothstep(0.22,0.85,length(fwidth(pSkin))*640.0);
  float variation=0.075*broad+0.035*fine+0.035*pores*poreVisibility;
  diffuseColor.rgb*=1.0+variation;
  diffuseColor.rgb+=vec3(.020,-.005,-.008)*broad;
`;
export function patchSkinShader(shader){
 shader.vertexShader=shader.vertexShader.replace('#include <common>','#include <common>\nvarying vec3 vOathSkinPosition;').replace('#include <begin_vertex>','#include <begin_vertex>\nvOathSkinPosition = position;');
 shader.fragmentShader=shader.fragmentShader.replace('#include <common>','#include <common>\n'+skinNoiseGLSL).replace('#include <color_fragment>','#include <color_fragment>\n'+skinColorGLSL);
}
export function installSharedSkin(tracked,draw,checkbox){
 const replacements=new Map(), parts=[];
 for(const item of tracked){
  if(!isSkinItem(item))continue;
  const original=item.mesh.material;
  if(!replacements.has(original)){
   const material=original.clone();
   material.name='Oathmere · shared natural skin v1';
   material.color.setRGB(...skinPreset.linearColor);
   material.roughness=skinPreset.roughness;
   material.metalness=skinPreset.metallic;
   material.onBeforeCompile=patchSkinShader;
   material.customProgramCacheKey=()=>skinPreset.id;
   replacements.set(original,material);
  }
  parts.push({mesh:item.mesh,original,skin:replacements.get(original)});
 }
 if(!parts.length)throw Error('No matching base skin surfaces');
 const apply=enabled=>{
  for(const p of parts)p.mesh.material=enabled?p.skin:p.original;
  draw();
 };
 checkbox.checked=true; checkbox.onchange=()=>apply(checkbox.checked);
 apply(true);
 return {count:parts.length,apply};
}

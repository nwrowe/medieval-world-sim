export const slots=['helm','body','gloves','greaves','boots'];
export const choices=['none','steel','oath','leather'];
export const clothKeys=['cloth','front_tabard','rear_tabard','cape'];
export const initialCloth=()=>({cloth:true,front_tabard:true,rear_tabard:true,cape:false});
export const loadout=(set='oath')=>Object.fromEntries(slots.map(s=>[s,set]));
export function visibleFor(item,gear,cloth){
 const hide=(item.hideWhen||'').split(',').filter(Boolean);
 if(hide.includes('always'))return false;
 // The original gauntlet meshes supply the hands; hide added anatomy-shaped liners.
 if(item.armInterfaceRole==='hand_liner'||item.name?.startsWith('Anatomical full finger underglove '))return false;
 if(item.set!=='steel'&&item.set!=='oath')return slots.includes(item.slot)&&gear[item.slot]===item.set;
 if(item.set==='oath'){
  if(item.slot==='base') return false;
  if(clothKeys.includes(item.slot))return gear.body==='oath'&&!!cloth[item.slot];
  return gear[item.slot]==='oath';
 }
 if(item.slot!=='base')return gear[item.slot]==='steel';
 // Preserve the original equipment-dependent base concealment, except for the arms.
 const equipped=s=>slots.includes(s)&&gear[s]!=='none';
 // The two arm variants replace the old body-only forearm mesh. No duplicate skin.
 if(item.name==='Continuous exposed forearms and hands (body only)')return false;
 if(item.name==='Canonical exposed arms and hands')return equipped('body')&&!equipped('gloves');
 if(item.name==='Canonical exposed arms shoulder to wrist')return equipped('body')&&equipped('gloves');
 if(!['none','steel'].includes(gear.body)&&item.name.startsWith('Undertunic upper torso'))return false;
 return !hide.some(equipped)&&(!item.showWhen||equipped(item.showWhen));
}
export function mixedPresets(){return [
 ['Steel body / leather limbs',{...loadout('leather'),body:'steel'}],
 ['Oathbound body / leather limbs',{...loadout('leather'),body:'oath'}],
 ['Leather body / Steel gloves',{...loadout('leather'),gloves:'steel'}],
 ['Leather body / Oathbound gloves',{...loadout('leather'),gloves:'oath'}],
 ['Leather body / Steel greaves',{...loadout('leather'),greaves:'steel'}],
 ['Leather body / Oathbound greaves',{...loadout('leather'),greaves:'oath'}],
 ['Leather greaves / Steel boots',{...loadout('leather'),boots:'steel'}],
 ['Leather greaves / Oathbound boots',{...loadout('leather'),boots:'oath'}],
 ['Steel greaves / leather boots',{...loadout('leather'),greaves:'steel'}],
 ['Oathbound greaves / leather boots',{...loadout('leather'),greaves:'oath'}],
 ['Steel helm / leather body',{...loadout('leather'),helm:'steel'}],
 ['Oathbound helm / leather body',{...loadout('leather'),helm:'oath'}],
 ['Steel body / Oathbound limbs',{helm:'oath',body:'steel',gloves:'oath',greaves:'oath',boots:'oath'}],
 ['Oathbound body / Steel limbs',{helm:'steel',body:'oath',gloves:'steel',greaves:'steel',boots:'steel'}],
 ['Steel body / Oathbound gloves',{helm:'oath',body:'steel',gloves:'oath',greaves:'steel',boots:'steel'}],
 ['Oathbound body / Steel gloves',{helm:'oath',body:'oath',gloves:'steel',greaves:'oath',boots:'oath'}],
 ['Steel body / Oathbound greaves',{helm:'steel',body:'steel',gloves:'steel',greaves:'oath',boots:'oath'}],
 ['Oathbound body / Steel greaves',{helm:'oath',body:'oath',gloves:'oath',greaves:'steel',boots:'steel'}],
 ['Steel helm / Oathbound body',{helm:'steel',body:'oath',gloves:'oath',greaves:'oath',boots:'oath'}],
 ['Oathbound helm / Steel body',{helm:'oath',body:'steel',gloves:'steel',greaves:'steel',boots:'steel'}],
 ['Steel greaves / Oathbound boots',{helm:'none',body:'none',gloves:'none',greaves:'steel',boots:'oath'}],
 ['Oathbound greaves / Steel boots',{helm:'none',body:'none',gloves:'none',greaves:'oath',boots:'steel'}]
]}

"""Partition approved Phase 8C GLBs without decoding or changing a single buffer.

Usage: python tools/prepare_character_art.py /path/to/8C/studio /output/art
The result is installed as an external, versioned art directory.
"""
import argparse, copy, hashlib, json, shutil, struct
from pathlib import Path

VERSION = "phase8c-v1"
SLOTS = ("base", "helm", "body", "gloves", "greaves", "boots")
MODELS = {"human":"steel-plate-fitted.glb","elf":"elf-steel-candidate.glb",
          "dwarf":"dwarf-steel-candidate.glb","orc":"orc-steel-candidate.glb"}
def read_glb(path):
    b=path.read_bytes(); magic,v,n=struct.unpack_from("<4sII",b)
    assert magic==b"glTF" and v==2 and n==len(b)
    l,typ=struct.unpack_from("<II",b,12); assert typ==0x4e4f534a
    bl,bt=struct.unpack_from("<II",b,20+l); assert bt==0x004e4942
    return json.loads(b[20:20+l]),b[28+l:28+l+bl]
def write_glb(p,j,buf):
    s=json.dumps(j,separators=(",",":"),ensure_ascii=False).encode()
    s+=b" "*(-len(s)%4);buf+=b"\0"*(-len(buf)%4)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(s)+len(buf))+
        struct.pack("<II",len(s),0x4e4f534a)+s+struct.pack("<II",len(buf),0x004e4942)+buf)
def texture_refs(m):
    for k,v in m.items():
        if k.endswith("Texture") and isinstance(v,dict) and "index" in v: yield v
        elif isinstance(v,dict): yield from texture_refs(v)
def partition(src,dst,slot):
    j,raw=read_glb(src);nodes=j["nodes"]
    parent={c:i for i,n in enumerate(nodes) for c in n.get("children",[])}
    def inherited_slot(i):
        while True:
            n=nodes[i];s=n.get("extras",{}).get("slot")
            if s:return s
            if i not in parent:return None
            i=parent[i]
    selected={i for i,n in enumerate(nodes) if "mesh" in n and inherited_slot(i)==slot}
    if not selected:return 0
    names=["nodes","meshes","skins","accessors","bufferViews","materials","textures","images","samplers"]
    keep={k:set() for k in names}
    def node(i):
        keep["nodes"].add(i)
        if i in parent:node(parent[i])
    for i in selected:
        node(i);n=nodes[i];keep["meshes"].add(n["mesh"])
        if "skin" in n:keep["skins"].add(n["skin"])
    for k in keep["skins"]:
        skin=j["skins"][k]
        for i in skin["joints"]:node(i)
        if "skeleton" in skin:node(skin["skeleton"])
        if "inverseBindMatrices" in skin:keep["accessors"].add(skin["inverseBindMatrices"])
    for k in keep["meshes"]:
        for p in j["meshes"][k]["primitives"]:
            keep["accessors"].update(p["attributes"].values())
            if "indices" in p:keep["accessors"].add(p["indices"])
            if "material" in p:keep["materials"].add(p["material"])
            assert not p.get("targets")
    for i in keep["accessors"]:keep["bufferViews"].add(j["accessors"][i]["bufferView"])
    for i in keep["materials"]:
        keep["textures"].update(t["index"] for t in texture_refs(j["materials"][i]))
    for i in keep["textures"]:
        t=j["textures"][i]
        if "source" in t:keep["images"].add(t["source"])
        if "sampler" in t:keep["samplers"].add(t["sampler"])
        for ext in t.get("extensions",{}).values():
            if "source" in ext:keep["images"].add(ext["source"])
    remap={k:{old:new for new,old in enumerate(sorted(v))} for k,v in keep.items()}
    def idx(k,i):return remap[k][i]
    out=copy.deepcopy(j)
    for k in names:
        if k in j:out[k]=[copy.deepcopy(j[k][i]) for i in sorted(keep[k])]
    for old,n in zip(sorted(keep["nodes"]),out["nodes"]):
        if "children" in n:
            n["children"]=[idx("nodes",i) for i in n["children"] if i in keep["nodes"]]
            if not n["children"]:n.pop("children")
        if old not in selected:n.pop("mesh",None);n.pop("skin",None)
        else:
            n["mesh"]=idx("meshes",n["mesh"])
            if "skin" in n:n["skin"]=idx("skins",n["skin"])
    for s in out.get("skins",[]):
        s["joints"]=[idx("nodes",i) for i in s["joints"]]
        if "skeleton" in s:s["skeleton"]=idx("nodes",s["skeleton"])
        if "inverseBindMatrices" in s:s["inverseBindMatrices"]=idx("accessors",s["inverseBindMatrices"])
    for m in out["meshes"]:
        for p in m["primitives"]:
            p["attributes"]={k:idx("accessors",v) for k,v in p["attributes"].items()}
            if "indices" in p:p["indices"]=idx("accessors",p["indices"])
            if "material" in p:p["material"]=idx("materials",p["material"])
    for a in out["accessors"]:a["bufferView"]=idx("bufferViews",a["bufferView"])
    for m in out["materials"]:
        for t in texture_refs(m):t["index"]=idx("textures",t["index"])
    for t in out.get("textures",[]):
        if "source" in t:t["source"]=idx("images",t["source"])
        if "sampler" in t:t["sampler"]=idx("samplers",t["sampler"])
        for ext in t.get("extensions",{}).values():
            if "source" in ext:ext["source"]=idx("images",ext["source"])
    for im in out.get("images",[]):im["uri"]="../../textures/"+Path(im["uri"]).name
    buf=bytearray();virtual=0
    def copy_bytes(offset,length):
        new=len(buf);buf.extend(raw[offset:offset+length]);assert len(buf)-new==length
        buf.extend(b"\0"*(-len(buf)%4));return new
    for v in out["bufferViews"]:
        ext=v.get("extensions",{}).get("EXT_meshopt_compression")
        if ext:
            ext["byteOffset"]=copy_bytes(ext.get("byteOffset",0),ext["byteLength"])
            v["byteOffset"]=virtual;virtual+=v["byteLength"]
        else:
            assert v["buffer"]==0;v["byteOffset"]=copy_bytes(v.get("byteOffset",0),v["byteLength"])
    roots=out["scenes"][out.get("scene",0)]["nodes"]
    out["scenes"][out.get("scene",0)]["nodes"]=[idx("nodes",i) for i in roots if i in keep["nodes"]]
    assert len(out["scenes"])==1
    out["buffers"]=[{"byteLength":len(buf)}]
    if virtual:out["buffers"].append({"byteLength":virtual,"extensions":{"EXT_meshopt_compression":{"fallback":True}}})
    if not virtual:
        for k in ("extensionsRequired","extensionsUsed"):
            out[k]=[v for v in out.get(k,[]) if v!="EXT_meshopt_compression"]
    if not any(t.get("extensions",{}).get("EXT_texture_webp") for t in out.get("textures",[])):
        for k in ("extensionsRequired","extensionsUsed"):
            out[k]=[v for v in out.get(k,[]) if v!="EXT_texture_webp"]
    for k in names:
        if k in out and not out[k]:out.pop(k)
    write_glb(dst,out,bytes(buf));return len(selected)

def main(studio,output):
    output.mkdir(parents=True,exist_ok=True)
    shutil.copytree(studio/"textures",output/"textures",dirs_exist_ok=True)
    shutil.copytree(studio/"cosmetics",output/"cosmetics",dirs_exist_ok=True)
    shutil.copytree(studio/"vendor",output/"vendor",dirs_exist_ok=True)
    for p in (output/"vendor/three/examples/jsm").rglob("*.js"):
        text=p.read_text()
        if "from 'three'" in text:
            p.write_text(text.replace("from 'three'", "from '../../../build/three.module.js'"))
    counts={}
    def split(name,file,slots):
        for slot in slots:
            dest=output/"models"/name/(slot+".glb")
            count=partition(studio/file,dest,slot)
            if count:counts[str(dest.relative_to(output))]=count
    for lin,file in MODELS.items():split(lin,file,SLOTS)
    split("leather","adventurer-leather.glb",SLOTS[1:])
    split("oath","Oathbound_Armor.glb",SLOTS[1:]+("cloth","front_tabard","rear_tabard","cape"))
    # Every image and UV resource is allowed explicitly and content-hashed.
    assets={str(p.relative_to(output)):{"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in sorted(output.rglob("*")) if p.is_file() and p.name!="manifest.json" and p.suffix in {".glb",".webp",".png",".jpg",".json",".bin",".js",".mjs"}}
    # skin-uv/manifest.json is itself an actual resource, unlike root manifest.
    uv=output/"cosmetics/skin-uv/manifest.json"
    assets[str(uv.relative_to(output))]={"bytes":uv.stat().st_size,"sha256":hashlib.sha256(uv.read_bytes()).hexdigest()}
    manifest={"version":VERSION,"assets":assets,"mesh_counts":counts}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print("Partitioned",len(counts),"GLBs;",sum(a["bytes"] for a in assets.values()),"bytes")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("studio",type=Path);p.add_argument("output",type=Path);a=p.parse_args();main(a.studio,a.output)

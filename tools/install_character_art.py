"""Install a versioned Oathmere art pack from a trusted local ZIP.
No network access, account credentials or database modification.
"""
import argparse, hashlib, json, os, shutil, tempfile, zipfile
from pathlib import Path, PurePosixPath
VERSION = "phase8c-v1"
DEFAULT = Path(__file__).resolve().parents[1]/"src"/"medieval_world_sim"/"web"/"static"/"character-art"/VERSION

def install(archive, destination):
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        # The pack contains exactly one version folder.
        prefix = VERSION + "/"
        manifest = json.loads(z.read(prefix+"manifest.json"))
        if manifest["version"] != VERSION:
            raise ValueError("Wrong art pack version")
        allowed = set(manifest["assets"])
        with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
            root=Path(tmp)/VERSION;root.mkdir()
            for name,meta in manifest["assets"].items():
                rel=PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts or "\\" in name:
                    raise ValueError("Unsafe path in art manifest")
                data=z.read(prefix+name)
                if len(data)!=meta["bytes"] or hashlib.sha256(data).hexdigest()!=meta["sha256"]:
                    raise ValueError("Art checksum mismatch: "+name)
                p=root.joinpath(*rel.parts);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
            # Provenance/licences are nonserved docs.
            for filename in ("cosmetics/SOURCES.md","vendor/three/LICENSE","vendor/meshopt/LICENSE.md"):
                try: data=z.read(prefix+filename)
                except KeyError:continue
                p=root/filename;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
            (root/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
            if destination.exists():
                current=destination/"manifest.json"
                if current.is_file() and json.loads(current.read_text())==manifest:
                    # If already installed, verify every file before treating it as current.
                    if all((destination/n).is_file() and
                           hashlib.sha256((destination/n).read_bytes()).hexdigest()==manifest["assets"][n]["sha256"]
                           for n in allowed):
                        print("Verified existing installation:",destination);return
                raise FileExistsError("Art directory already exists with different or incomplete contents; choose a new directory rather than overwrite it")
            os.replace(root,destination)
    print("Installed and verified",len(allowed),"art resources at",destination)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--destination",type=Path,default=DEFAULT)
    a=p.parse_args();install(a.archive,a.destination)

"""Immutable, allowlisted character art. Game/API responses retain no-store."""
from functools import lru_cache
from pathlib import Path
from importlib.resources import files
import json
import os
import re

ART_VERSION = "phase8c-v1"
PREFIX = "/character-art/" + ART_VERSION + "/"
MIME = {".glb": "model/gltf-binary", ".webp": "image/webp", ".png": "image/png",
        ".jpg": "image/jpeg", ".bin": "application/octet-stream",
        ".json": "application/json", ".mjs": "application/javascript; charset=utf-8",
        ".js": "application/javascript; charset=utf-8"}

def root_directory():
    configured = os.environ.get("OATHMERE_CHARACTER_ART_DIR")
    return (Path(configured) if configured else Path(str(files("medieval_world_sim.web")
            .joinpath("static", "character-art", ART_VERSION)))).resolve()

@lru_cache(maxsize=4)
def _manifest(root, modified):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("version") != ART_VERSION or not isinstance(manifest.get("assets"), dict):
        raise ValueError("Invalid art manifest")
    return manifest["assets"]

def resolve_art(route):
    """Only exact manifest-listed paths, within the configured directory."""
    if not route.startswith(PREFIX):
        return None
    rel = route[len(PREFIX):]
    if not re.fullmatch(r"[a-zA-Z0-9_.\-/]+", rel) or any(
            x in ("", ".", "..") for x in rel.split("/")):
        return None
    root = root_directory()
    try:
        entries = _manifest(root, (root / "manifest.json").stat().st_mtime_ns)
        if rel != "manifest.json" and rel not in entries:
            return None
        path = (root / rel).resolve()
        if not path.is_relative_to(root) or path.suffix not in MIME or not path.is_file():
            return None
        payload = path.read_bytes()
        if rel in entries and len(payload) != entries[rel]["bytes"]:
            return None
        return payload, MIME[path.suffix]
    except (OSError, ValueError, KeyError, TypeError):
        return None

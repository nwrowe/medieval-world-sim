"""Opt-in, validated cartographer overrides for a reviewed survey.

Overrides are explicit coordinate paths, applied at realm creation. Terrain,
hydrology and settlement IDs remain intact; optional site relocations retain IDs.
"""
from dataclasses import replace
from .hexgrid import hex_distance
from .society import _crossing_kind
from .access import survey_land_access
from .landmarks import generate_landmarks
from .history import generate_history
from .resources import generate_resource_profiles


def apply_road_overrides(world, spec):
    if (spec.get("seed"), spec.get("width"), spec.get("height"),
        spec.get("generator_version")) != (world.seed, world.width, world.height, world.version):
        raise ValueError("Road override belongs to a different survey")
    routes = {}
    for row in spec["roads"]:
        key = row["a"], row["b"]
        if key in routes:
            raise ValueError("Duplicate road override")
        path = tuple(tuple(p) for p in row["path"])
        if not path or any(len(p)!=2 or any(type(v) is not int for v in p)
                           or not (0<=p[0]<world.width and 0<=p[1]<world.height)
                           for p in path):
            raise ValueError("Invalid road coordinate")
        if len(set(path)) != len(path) or any(hex_distance(a,b)!=1 for a,b in zip(path,path[1:])):
            raise ValueError("Road must be a simple contiguous hex path")
        if any(world.tile(*p).elevation_m<=0 or world.tile(*p).waterbody=="lake" for p in path):
            raise ValueError("Road must stay on dry land")
        routes[key] = path
    roads = []
    for road in world.roads:
        key = road.a, road.b
        if key not in routes:
            roads.append(road)
            continue
        path = routes.pop(key)
        if (path[0],path[-1]) != (road.path[0],road.path[-1]):
            raise ValueError("Road override must retain both settlement endpoints")
        kinds = [_crossing_kind(world.tile(*a),world.tile(*b)) for a,b in zip(path,path[1:])]
        bridges, fords = kinds.count("bridge"), kinds.count("ford")
        roads.append(replace(road,path=path,distance_km=round((len(path)-1)*world.cell_km,1),
                             crossings=bridges+fords,bridges=bridges,fords=fords))
    if routes:
        raise ValueError("Override references an unknown road")
    tiles, roads = survey_land_access(world.tiles,tuple(roads),world.width,world.height,world.cell_km)
    # Retain non-road landmarks (including authored ones) and preserve IDs of
    # unchanged road landmarks, while re-surveying the actual new crossings.
    kinds = {"bridge","ford","mountain_pass"}
    existing = {(l.kind,l.x,l.y):l for l in world.landmarks if l.kind in kinds}
    landmarks = [l for l in world.landmarks if l.kind not in kinds]
    used = {l.id for l in world.landmarks}
    for l in generate_landmarks(tiles,world.width,world.height,world.settlements,roads,world.waterways):
        if l.kind not in kinds:
            continue
        old = existing.get((l.kind,l.x,l.y))
        if old:
            landmarks.append(replace(l,id=old.id,name=old.name))
        else:
            key = f"refined-{l.kind.replace('_','-')}-{l.x}-{l.y}"
            if key in used: raise ValueError("Duplicate landmark ID")
            used.add(key)
            landmarks.append(replace(l,id=key))
    revised = replace(world,tiles=tiles,roads=roads,landmarks=tuple(landmarks))
    removed = spec.get("remove_sites", [])
    if (not isinstance(removed, list) or any(not isinstance(s, str) for s in removed)
            or len(set(removed)) != len(removed)
            or not set(removed) <= {s.id for s in revised.sites}
            or set(removed) & set(spec.get("sites", {}))):
        raise ValueError("Invalid site removal")
    revised = replace(revised, sites=tuple(s for s in revised.sites if s.id not in removed))
    if spec.get("sites"):
        from .content import apply_content, CONTENT_SCHEMA_VERSION
        changes=spec["sites"]
        if not isinstance(changes,dict) or any(not isinstance(p,dict)
                or not {"x","y"} <= set(p) <= {"x","y","name","kind","danger","clue"}
                for p in changes.values()):
            raise ValueError("Site overrides must specify coordinates and optional site metadata")
        revised=apply_content(revised,{"schema_version":CONTENT_SCHEMA_VERSION,
                                      "sites":changes})
        occupied={(s.x,s.y) for s in revised.settlements}
        occupied.update((l.x,l.y) for l in revised.landmarks)
        positions=[(s.x,s.y) for s in revised.sites]
        for site in revised.sites:
            if site.id in changes:
                p=site.x,site.y
                if p in occupied or positions.count(p)>1:
                    raise ValueError("Relocated site overlaps an existing location")
    return replace(revised,history=generate_history(revised),
                   resource_profiles=generate_resource_profiles(revised))

"""City maps represent actual settlement hexes and world-road directions."""
import json
import math
import subprocess
import unittest
from pathlib import Path

from medieval_world_sim.catalog import GEOGRAPHY
from medieval_world_sim.worldgen.hexgrid import center, hex_distance

ROOT = Path(__file__).resolve().parents[1]

def direction(a, b):
    x, y = center(*a, 1)
    xx, yy = center(*b, 1)
    return ("east", "southeast", "south", "southwest", "west", "northwest", "north", "northeast")[round(math.atan2(yy-y, xx-x)*4/math.pi)%8]

class SettlementGeographyTest(unittest.TestCase):
    def test_atlas_matches_world(self):
        source = "import {CITY_LAYOUTS as l} from './src/medieval_world_sim/web/static/city-layouts.mjs'; console.log(JSON.stringify(l));"
        maps = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", source], cwd=ROOT, text=True))
        village = next(s for s in GEOGRAPHY.sites if s.name == "Alderwick")
        places = [*GEOGRAPHY.settlements, village]
        self.assertEqual(set(maps), {s.id for s in places})
        tiles = {(t.x, t.y): t for t in GEOGRAPHY.tiles}
        for s in places:
            a = (s.x, s.y)
            g = maps[s.id]["geography"]
            self.assertEqual(g["hex"], list(a), s.name)
            self.assertEqual(maps[s.id]["name"], s.name)
            approaches = set()
            for road in GEOGRAPHY.roads:
                if a in road.path:
                    i = road.path.index(a)
                    for p in road.path[max(0, i-1):i] + road.path[i+1:i+2]:
                        approaches.add(direction(a, p))
            self.assertEqual(set(g["roadApproaches"]), approaches, s.name)
            sea = [t for t in GEOGRAPHY.tiles if t.waterbody == "sea" and hex_distance(a, (t.x, t.y)) <= 2]
            self.assertEqual(bool(g["ocean"]), bool(sea), s.name)
            if s.id != "crownreach":
                self.assertEqual(g["biome"], tiles[a].biome)
            if tiles[a].river:
                self.assertTrue(maps[s.id]["rivers"])

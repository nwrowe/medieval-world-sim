"""Candidate route changes are explicit, validated, and isolated from the live realm."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET

from medieval_world_sim.worldgen import generate_world
from medieval_world_sim.worldgen.refine import apply_road_overrides
from medieval_world_sim.worldgen.render import _river_paths, render_svg, TILE_PX
from medieval_world_sim.worldgen.inspect import render_inspector_html
from medieval_world_sim.worldgen.hexgrid import hex_distance


class RefinedAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = generate_world(7)
        cls.spec = json.loads((Path(__file__).resolve().parents[1] /
                              "data/worldgen/seed7-road-overrides.json").read_text())
        cls.revised = apply_road_overrides(cls.world,cls.spec)

    def test_only_reviewed_paths_change_and_geography_is_preserved(self):
        before,after=self.world,self.revised
        self.assertEqual(before.settlements,after.settlements)
        self.assertEqual(before.sites,after.sites)
        self.assertEqual(before.waterways,after.waterways)
        for t,u in zip(before.tiles,after.tiles):
            self.assertEqual((t.elevation_m,t.biome,t.drains_to,t.flow,t.resources),
                             (u.elevation_m,u.biome,u.drains_to,u.flow,u.resources))
        changed={(r.a,r.b) for r,s in zip(before.roads,after.roads) if r.path!=s.path}
        self.assertEqual(changed,{(r["a"],r["b"]) for r in self.spec["roads"]})
        old={(r.a,r.b):r for r in before.roads}
        new={(r.a,r.b):r for r in after.roads}
        a,b=("crownreach","settlement-06"),("crownreach","settlement-09")
        self.assertEqual(new[a].path[:4],new[b].path[:4])
        for key in changed:
            r,s=old[key],new[key]
            self.assertEqual((r.path[0],r.path[-1]),(s.path[0],s.path[-1]))
            self.assertTrue(all(hex_distance(a,b)==1 for a,b in zip(s.path,s.path[1:])))
            self.assertEqual(s.distance_km,(len(s.path)-1)*after.cell_km)
            self.assertGreater(s.travel_minutes,0)
            self.assertTrue(all(after.tile(*p).road_surface for p in s.path))
        def steepest(road):
            heights=[before.tile(*p).elevation_m for p in road.path]
            return max(abs(a-b) for a,b in zip(heights,heights[1:]))
        for key in changed-{b}:
            self.assertLess(steepest(new[key]),steepest(old[key]))

    def test_reviewed_passes_keep_their_intended_corridors(self):
        before={(r.a,r.b):r for r in self.world.roads}
        after={(r.a,r.b):r for r in self.revised.roads}
        north=after["settlement-06","settlement-07"].path
        self.assertEqual(north[:3],((29,29),(30,29),(31,29)))
        key="settlement-07","settlement-09"
        south=after[key].path
        self.assertEqual(tuple(p for p in south if p!=(38,44)),before[key].path)
        self.assertEqual(len(south),len(before[key].path)+1)

    def test_invalid_overrides_rejected(self):
        for fault in ("seed","gap","end"):
            spec=deepcopy(self.spec)
            if fault=="seed": spec["seed"]=8
            elif fault=="gap": spec["roads"][0]["path"].pop(1)
            else: spec["roads"][0]["path"].pop()
            with self.assertRaises(ValueError):
                apply_road_overrides(self.world,spec)

    def test_river_meanders_are_presentation_only_and_studio_layers_exist(self):
        w=self.revised
        self.assertNotEqual(_river_paths(w,TILE_PX),_river_paths(w,TILE_PX,organic=True))
        # Smaller survey keeps this rendering check fast.
        sample=generate_world(7,32,24,5,8)
        svg=render_svg(sample,compare=True,organic=True,original=sample)
        root=ET.fromstring(svg)
        ids=[e.get("id") for e in root.iter() if e.get("id")]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertIn("original-roads",ids)
        self.assertIn("original-river-network",ids)
        html=render_inspector_html(sample,svg,comparison=True,refined=True)
        for marker in ('id="fog-toggle"','id="fog-mask"','id="old-roads-toggle"','id="old-rivers-toggle"'):
            self.assertIn(marker,html)
        self.assertIn('id="preview-fog" transform=',html)
        self.assertIn('style="display:none" pointer-events="none"',html)

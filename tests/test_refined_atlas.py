"""Reviewed route and site changes are explicit and validated."""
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
                              "src/medieval_world_sim/worldgen/seed7-overrides.json").read_text())
        cls.revised = apply_road_overrides(cls.world,cls.spec)

    def test_only_reviewed_paths_change_and_geography_is_preserved(self):
        before,after=self.world,self.revised
        self.assertEqual(before.settlements,after.settlements)
        old_sites={s.id:s for s in before.sites}
        new_sites={s.id:s for s in after.sites}
        self.assertEqual(set(old_sites)-set(self.spec["remove_sites"]),set(new_sites))
        for sid,old_site in old_sites.items():
            if sid not in new_sites:
                continue
            new_site=new_sites[sid]
            if sid in self.spec["sites"]:
                target=self.spec["sites"][sid]
                self.assertEqual((new_site.x,new_site.y),(target["x"],target["y"]))
                self.assertEqual((new_site.name,new_site.kind,new_site.danger,new_site.clue),
                                 tuple(target.get(k, getattr(old_site,k)) for k in ("name","kind","danger","clue")))
                self.assertEqual(new_site.biome,after.tile(new_site.x,new_site.y).biome)
            else:
                self.assertEqual(old_site,new_site)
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
        self.assertEqual(south,before[key].path)

    def test_invalid_overrides_rejected(self):
        for fault in ("seed","gap","end","missing-site","duplicate-site"):
            spec=deepcopy(self.spec)
            if fault=="seed": spec["seed"]=8
            elif fault=="gap": spec["roads"][0]["path"].pop(1)
            elif fault=="end": spec["roads"][0]["path"].pop()
            elif fault=="missing-site": spec["remove_sites"].append("site-999")
            else: spec["remove_sites"].append(spec["remove_sites"][0])
            with self.assertRaises(ValueError):
                apply_road_overrides(self.world,spec)

    def test_site_moves_are_valid_lakeside_and_keep_unchanged_site(self):
        from medieval_world_sim.worldgen.hexgrid import neighbors
        sites={s.id:s for s in self.revised.sites}
        self.assertEqual((sites["site-010"].x,sites["site-010"].y),(76,52))
        for sid,point in [("site-001",(72,61)),("site-002",(72,14))]:
            s=sites[sid]
            self.assertEqual((s.x,s.y),point)
            self.assertTrue(any(self.revised.tile(*p).waterbody=="lake"
                                for p in neighbors(*point,self.revised.width,self.revised.height)))
        spec=deepcopy(self.spec)
        spec["sites"]["site-001"]={"x":72,"y":62}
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
        self.assertNotIn("illustrated-summits",ids)
        self.assertNotIn("illustrated-hachures",ids)
        self.assertIn("summit-markers",ids)
        self.assertIn("Paved road",svg)
        self.assertIn("Lake landing",svg)
        self.assertNotIn("Cobbled road",svg)
        html=render_inspector_html(sample,svg,comparison=True,refined=True)
        for marker in ('id="fog-toggle"','id="fog-mask"','id="old-roads-toggle"','id="old-rivers-toggle"'):
            self.assertIn(marker,html)
        self.assertIn('id="preview-fog" transform=',html)
        self.assertIn('mode.value==="illustrated"&&!symbolToggle.checked',html)
        self.assertIn('style="display:none" pointer-events="none"',html)

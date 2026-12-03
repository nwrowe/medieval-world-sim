"""Presentation-only map surfaces keep original geography and hit targets."""
import unittest
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from medieval_world_sim.worldgen import generate_world
from medieval_world_sim.worldgen.hexgrid import center, map_size
from medieval_world_sim.worldgen.inspect import render_inspector_html
from medieval_world_sim.worldgen.render import render_svg, TILE_PX
from medieval_world_sim.worldgen.surface import continuous_pixels
from medieval_world_sim.worldgen.terrain import Tile


@dataclass
class SmallSurvey:
    width: int = 3
    height: int = 3
    cell_km: float = 3
    seed: int = 7

    def tile(self, x, y):
        return Tile(x, y, 225 if x else 0, 12, 1000,
                    "grassland" if x else "ocean", "sedimentary", 60,
                    False, 0, {}, waterbody="land" if x else "sea",
                    seabed_depth_m=0 if x else 350)


class ContinuousAtlasTests(unittest.TestCase):
    def test_continuous_pixels_are_deterministic_and_preserve_centres(self):
        survey = SmallSurvey()
        radius = 8
        width,height,pixels = continuous_pixels(survey,radius)
        self.assertEqual((width,height), map_size(3,3,radius))
        self.assertEqual(len(pixels), width*height*3)
        self.assertEqual((width,height,pixels), continuous_pixels(survey,radius))
        def rgb(x,y):
            cx,cy=center(x,y,radius)
            p=(int(cy)*width+int(cx))*3
            return pixels[p:p+3]
        for y in range(3):
            water=rgb(0,y)
            self.assertGreater(water[2],water[0])
            for x in (1,2):
                land=rgb(x,y)
                self.assertGreater(land[1],land[2])

    def test_defined_relief_preserves_land_water_and_is_deterministic(self):
        survey=SmallSurvey()
        radius=12
        w,h,raw=continuous_pixels(survey,radius,organic=True,crisp=True)
        self.assertEqual((w,h,raw),continuous_pixels(survey,radius,organic=True,crisp=True))
        self.assertNotEqual(raw,continuous_pixels(survey,radius,organic=True)[2])
        for y in range(survey.height):
            for x in range(survey.width):
                cx,cy=center(x,y,radius)
                i=(int(cy)*w+int(cx))*3
                r,g,b=raw[i:i+3]
                self.assertGreater(b,r) if x==0 else self.assertGreater(g,b)

    def test_comparison_is_read_only_and_preserves_shared_geometry(self):
        w=generate_world(seed=7,width=32,height=24,cities=5,sites=8)
        original=w.to_dict()
        standard=render_svg(w)
        comparison=render_svg(w,compare=True)
        root=ET.fromstring(comparison)
        by_id={e.attrib["id"]:e for e in root.iter() if "id" in e.attrib}
        ids=[e.attrib["id"] for e in root.iter() if "id" in e.attrib]
        self.assertEqual(len(ids),len(set(ids)))
        for key in ("survey-surface","debug-grid","terrain-symbols","illustrated-terrain","survey-roads"):
            self.assertEqual(by_id[key].attrib.get("style"),"display:none")
        self.assertIn("continuous-relief",by_id)
        self.assertIn("rounded-road-network",by_id)
        original_root=ET.fromstring(standard)
        old_by_id={e.attrib["id"]:e for e in original_root.iter() if "id" in e.attrib}
        for layer in ("river-network","settlements","exploration-sites","road-network"):
            self.assertEqual(ET.tostring(by_id[layer]),ET.tostring(old_by_id[layer]))
        html=render_inspector_html(w,comparison,comparison=True)
        self.assertEqual(html.count("data-index=\"")+0,len(w.tiles)+1) # one JS selector
        self.assertIn('id="grid-toggle"',html)
        self.assertIn('value="illustrated"',html)
        self.assertIn('id="atlas-inspector-hit"',html)
        self.assertEqual(original,w.to_dict())


if __name__ == "__main__":
    unittest.main()

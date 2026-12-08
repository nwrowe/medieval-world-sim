# City Map Builder — Crownreach first pass

Crownreach is the first individually authored oblique SVG city layout. Its
world-map location is hex **(15, 27)**. The adjacent ocean lies west and
northwest, and the outgoing roads initially approach from the northeast
(Elderhaven) and east (the shared Goldenhaven/Elderridge road). The local map
interprets these constraints rather than pretending the world hex gives
street-level detail. The walls follow the headland, the harbor faces the
western sea, and the roads connect the gates and market. The citadel occupies
a modest hill. The Track is outside the eastern walls.

Other cities retain their existing placeholder plans until individually
authored layouts are ready. No game mechanics or service availability change.

## Start the builder

From the repository root:

```powershell
python tools/city_map_builder.py
```

Open [http://127.0.0.1:8766/tools/city-map-builder.html](http://127.0.0.1:8766/tools/city-map-builder.html).
The development server binds only to localhost. It is not part of the live
game server or a player-accessible admin feature.

- Select a layer and a feature, or click a building/tower on the preview.
- Edit numeric coordinates and materials using the property fields. The
  feature JSON field exposes every property, including roof styles, service
  marker offsets and exact vertices.
- For coastlines, roads, walls and district polygons, drag the numbered
  vertices to reshape the plan. Add/remove vertices with the buttons.
- Drag the central handle of a placed object, or use **Place selected here**.
- Use **Add feature** to create a building, gate, road, hill, district, forest
  or map label. The service mapping uses existing game service IDs.
- Camera elevation defaults to 45 degrees; change rotation, elevation,
  scale or origin to examine the same layout from a different viewpoint.
- The district generator uses the layout seed, polygons and house-size
  limits. Homes are deterministic and avoid roads, walls and other
  building footprints. Count is a maximum, not a guarantee of placement.
- Undo/redo, local browser draft saving and JSON import/export are provided.
  **Export SVG** produces standalone vector artwork with optional markers.

To incorporate an edited layout in the local game, export layout JSON from
the editor and use:

```powershell
node tools/install-city-layout.mjs "C:\Users\YOURNAME\Downloads\crownreach.json"
```

The command validates the data before replacing that city's entry in the
layout registry. It does not change other cities, modify game data, or commit
anything to Git. Reload the local Oathmere page to see the result.

## Architecture

- `web/static/city-layout-data.mjs` — independently authored city layouts,
  keyed by actual city ID. New cities can be added without new drawing code.
- `web/static/city-layouts.mjs` — map registry and stable service identifiers.
- `web/static/city-renderer.mjs` — world-to-SVG orthographic projection,
  elevation, architecture primitives, roofs and wall surfaces, terrain,
  vegetation, depth ordering, deterministic district infill and map markers.
- `web/static/city-map.mjs` — game integration and bounded render cache.
  Markers are keyboard-accessible and use the same existing service routing
  and availability rules as the regular service buttons.
- `tools/city-map-builder.html` and `tools/city-map-builder.mjs` — standalone
  visual authoring workspace; `tools/city-builder-model.mjs` validates imports
  and manages history.

Crownreach uses a restrained parchment/ink palette, individually drawn
building elevations and roof geometry, crenellated walls, three gates,
harbor piers, ships, residential blocks and nearby forest/farmland. Building
art remains vector geometry, so iterative changes to an individual landmark
or terrain feature do not require redrawing the rest of the city.

### Architecture materials (second art pass)

Curtain walls now have an editable width, staggered stone masonry, a paved
wall walk, low inner guard wall, and projecting outer merlons. Their round
towers are shared with the gatehouses, and the wall walks connect to tower
doorways at deck height. Gates have vaulted stone arches rather than solid
crossbars.

The generated lot positions, sizes and seed remain unchanged. A separate
decoration seed chooses thatch (the majority), clay or slate roofs and lime
plaster, timber framing or masonry. Roof textures and masonry courses are
drawn in the projected surface plane. Landmarks/extras can override
`material` (plaster, timber, stone) and `roofMaterial` (thatch, clay, slate)
using the editor dropdowns; their existing wall/roof colors remain editable.
The palette JSON supports separate optional color lists `thatch`, `clay`
and `slate` for generated residences. Old saved layouts remain valid and
receive automatic material defaults.


### Civic detail and terrain (third art pass)

Roads are tessellated onto the actual heightfield and rendered as unified
compound paths, so intersections share their edge and material instead of
drawing outlines through one another. Cobblestones are distributed on one
world-space grid within the city, with worn-earth approaches outside the
walls. Hill elevations project into the roads, structures and walls; a
softened, directional relief mesh replaces the decorative contour rings.

The cathedral now has an elongated buttressed nave, axial entrance tower,
pointed slate steeple and unobstructed approach. The narrower university
leaves the High Gate open and has a true open quadrangle with a grounded
well. Market stalls have pitched striped awnings, timber counters, goods
and crates around an open fountain square. Gate towers fly pennants.
The optional scenery kind `garden` reserves small open spaces from
residential infill and plants trees without overlapping roads or walls;
it can be selected in the builder.


### Harbor and event grounds (fourth art pass)

Piers have thick pegged planks, timber piles with cut end grain, bracing,
waterline ripples and dock cargo. Single-masted vessels have clinker hull
strakes, inset deck planking, rigging, rudders, pennants and curved sewn sails.
Choose `rig: "square"` or `rig: "lateen"` in the ship's editor properties.

The Track service is represented by an open stone amphitheater (kind
`amphitheater`) with two curved banks of five seating tiers, masonry
retaining walls, stair aisles and open end entrances. Legacy `track` kind
layouts also render as amphitheaters. This only changes the map artwork;
the existing Track service ID, page and gameplay remain unchanged.

Crownreach's view box is shorter, the title has no subtitle, and the sea
label is set away from the vessels.

## Regional settlement atlas

The settlement picker loads any of the twelve cities or Alderwick. Each plan
has the same independent editable data format, and exporting/importing a
specific settlement preserves the others. The River layer accepts a series
of world-space centerline points and a width. Bridges, mountains and herb
gardens are ordinary editable features with their own drawing primitives.
Cities with local coastal access may have a shore gate distinct from the
world-road gates; local footpaths do not create routes on the world map.
Alderwick is a village, not a city: its location overview appears only while
stationary at the village, with only existing gathering and training services.

The authored coordinates are local artistic interpretations of the world
hexes. The world geography test checks every settlement ID, hex, biome,
nearby sea and road approach direction against the generated world catalog.
Mistridge is on a river and has three stone bridges connecting two banks.

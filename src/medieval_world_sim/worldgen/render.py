"""Geography-faithful, dependency-free cartographic SVG for world review.

Relief is shaded from the *generated* height field (not decorative randomness),
contours are isolines of the same field, rivers use the saved downstream graph,
and road surfaces reflect inferred infrastructure. No game-state changes occur.
The embedded raster is encoded with the Python standard library; SVG vectors
remain sharp when the atlas is enlarged or exported as a PNG.
"""
from __future__ import annotations

from base64 import b64encode
from html import escape
from math import ceil, floor, hypot, log1p, sin, sqrt

from .hexgrid import center, edge_neighbor, map_size, vertices, SQRT3
from .society import FORD_MAX_FLOW
from struct import pack
from zlib import compress, crc32

TILE_PX = 14
MARGIN = 28
TOP = 85
BOTTOM = 82
BIOME_COLORS = {
    "ocean": (105, 147, 158), "lake": (114, 162, 171), "alpine": (177, 178, 171),
    "mountain": (147, 143, 132), "tundra": (185, 187, 167),
    "wetland": (102, 137, 121), "desert": (217, 189, 129),
    "steppe": (187, 177, 125), "hills": (171, 155, 119),
    "taiga": (95, 125, 108), "rainforest": (76, 117, 92),
    "forest": (112, 147, 106), "grassland": (159, 175, 119),
}


def _png_rgb(width: int, height: int, pixels: bytes) -> str:
    """Encode an RGB PNG with no third-party or platform-dependent packages."""
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return pack('>I', len(payload)) + tag + payload + pack('>I', crc32(tag + payload))

    scanlines = bytearray()
    stride = width * 3
    for row in range(height):
        scanlines.append(0)  # PNG filter: None
        scanlines.extend(pixels[row * stride:(row + 1) * stride])
    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', compress(scanlines, 6)) + chunk(b'IEND', b''))
    return b64encode(png).decode('ascii')


def _terrain_raster(world, tile_px: int) -> str:
    """Rasterize per-hex biome colors with elevation-derived hillshading.

    This intentionally does not interpolate an ocean or biome color across a
    land/water boundary; the transition is exactly the shared hex edge.
    """
    w, h = world.width, world.height
    width, height = map_size(w, h, tile_px)
    heights = [max(0, t.elevation_m) for t in world.tiles]
    output = bytearray((108, 151, 159) * (width * height))
    painted = bytearray(width * height)
    sun = (-0.62, -0.48, 0.62)
    mag = sqrt(sum(v*v for v in sun))
    sun = tuple(v/mag for v in sun)
    for t in world.tiles:
        x, y = t.x, t.y
        left, right = heights[y*w+max(0,x-1)], heights[y*w+min(w-1,x+1)]
        above, below = heights[max(0,y-1)*w+x], heights[min(h-1,y+1)*w+x]
        dx = (right-left)/(2*world.cell_km*1000)
        dy = (below-above)/(2*world.cell_km*1000)
        nx, ny, nz = -dx*14, -dy*14, 1.0
        nmag = sqrt(nx*nx+ny*ny+nz*nz)
        light = (nx*sun[0] + ny*sun[1] + nz*sun[2])/nmag
        shade = max(.62, min(1.26, .79 + .40*light))
        base = BIOME_COLORS[t.biome]
        cx, cy = center(x, y, tile_px)
        for py in range(max(0, ceil(cy-tile_px-.5)),
                        min(height, ceil(cy+tile_px-.5))):
            oy = abs(py+.5-cy)
            half_width = (SQRT3*tile_px*.5 if oy <= tile_px*.5
                          else SQRT3*(tile_px-oy))
            if half_width <= 0:
                continue
            from_x = max(0, ceil(cx-half_width-.5))
            to_x = min(width, ceil(cx+half_width-.5))
            for px in range(from_x, to_x):
                texture = ((px*71+py*113+(px*py*17))%23-11)*.18
                # A gentle intra-cell gradient keeps relief visible while the
                # biome boundaries themselves remain crisp hexagon edges.
                facet = 1 + max(-.035, min(.035,
                    -(px+.5-cx)*dx*.006 - (py+.5-cy)*dy*.006))
                pixel = py*width+px
                painted[pixel] = 1
                pos = pixel*3
                for k in range(3):
                    output[pos+k] = max(0,min(255,round(base[k]*shade*facet+texture)))
    # Straight map frames can include tiny triangular slivers beyond the
    # outermost hexes. Extend the nearest boundary hex rather than leaving
    # conspicuous default-blue triangles over inland northern/southern edges.
    for py in range(height):
        y = max(0,min(h-1,round((py+.5-tile_px)/(1.5*tile_px))))
        row_offset = (y&1)*.5
        for px in range(width):
            pixel = py*width+px
            if painted[pixel]:
                continue
            x = max(0,min(w-1,round((px+.5)/(SQRT3*tile_px)-.5-row_offset)))
            color=BIOME_COLORS[world.tile(x,y).biome]
            off=pixel*3
            output[off:off+3] = bytes(color)
    return _png_rgb(width, height, bytes(output))
def _contour_segments(world, level: int, tile_px: int) -> str:
    """Marching-squares isolines with linear interpolation on height samples."""
    w, h = world.width, world.height
    out = []
    for y in range(h - 1):
        for x in range(w - 1):
            vals = (world.tile(x, y).elevation_m,
                    world.tile(x + 1, y).elevation_m,
                    world.tile(x + 1, y + 1).elevation_m,
                    world.tile(x, y + 1).elevation_m)
            corners = (center(x,y,tile_px), center(x+1,y,tile_px),
                       center(x+1,y+1,tile_px), center(x,y+1,tile_px))
            hits = []
            for a in range(4):
                b = (a + 1) % 4
                if (vals[a] < level) != (vals[b] < level):
                    frac = (level - vals[a]) / (vals[b] - vals[a])
                    ix = corners[a][0] + (corners[b][0] - corners[a][0]) * frac
                    iy = corners[a][1] + (corners[b][1] - corners[a][1]) * frac
                    hits.append((a, ix, iy))
            if len(hits) == 2:
                (_, ax, ay), (_, bx, by) = hits
                out.append(f'M{ax:.1f},{ay:.1f}L{bx:.1f},{by:.1f}')
            elif len(hits) == 4:
                # Keep ambiguous saddles deterministic and locally consistent.
                pairings = ((0, 1), (2, 3)) if sum(vals) / 4 < level else ((0, 3), (1, 2))
                for a, b in pairings:
                    _, ax, ay = hits[a]
                    _, bx, by = hits[b]
                    out.append(f'M{ax:.1f},{ay:.1f}L{bx:.1f},{by:.1f}')
    return ''.join(out)


def _edge_path(world, scale: int, *, coastal: bool) -> str:
    """Unique hex edges, or strictly the edges between land and ocean."""
    segments = []
    for t in world.tiles:
        polygon = vertices(t.x,t.y,scale)
        for e in range(6):
            point = edge_neighbor(t.x,t.y,e)
            in_bounds = 0 <= point[0] < world.width and 0 <= point[1] < world.height
            if coastal:
                if t.elevation_m <= 0 or not in_bounds:
                    continue
                if world.tile(*point).elevation_m > 0:
                    continue
            elif in_bounds and point < (t.x,t.y):
                continue  # don't double-draw edges shared by hexes
            x1,y1 = polygon[e]
            x2,y2 = polygon[(e+1)%6]
            segments.append(f'M{x1:.2f},{y1:.2f}L{x2:.2f},{y2:.2f}')
    return ''.join(segments)



def _lake_edges(world, scale: int) -> str:
    """Trace precise hex-edge outlines of inland lakes, without smoothing."""
    segments = []
    for tile in world.tiles:
        if tile.waterbody != "lake":
            continue
        verts = vertices(tile.x, tile.y, scale)
        for edge in range(6):
            nx, ny = edge_neighbor(tile.x, tile.y, edge)
            if 0 <= nx < world.width and 0 <= ny < world.height:
                if world.tile(nx, ny).waterbody == "lake":
                    continue
            a, b = verts[edge], verts[(edge + 1) % 6]
            segments.append(f'M{a[0]:.2f},{a[1]:.2f}L{b[0]:.2f},{b[1]:.2f}')
    return ''.join(segments)


def _coast_and_contours(world, scale: int) -> list[str]:
    parts = ['<g id="elevation-contours" fill="none" stroke-linecap="round">']
    for level in range(300, 3100, 300):
        path = _contour_segments(world, level, scale)
        if path:
            major = level % 600 == 0
            parts.append(f'<path d="{path}" stroke="#504c3f" '
                         f'stroke-width="{1.0 if major else .65}" '
                         f'opacity="{.29 if major else .17}"/>')
    parts.append('</g>')
    coast = _edge_path(world,scale,coastal=True)
    parts.append('<g id="coastline" fill="none" stroke-linejoin="round" '
                 'stroke-linecap="round">')
    # A broad, land-green coastal fringe and a precise darker shoreline line.
    parts.append(f'<path d="{coast}" stroke="#587758" stroke-width="5.3" opacity=".78"/>')
    parts.append(f'<path d="{coast}" stroke="#345e59" stroke-width="1.9" opacity=".94"/>')
    parts.append('</g>')
    lakes = _lake_edges(world, scale)
    parts.append('<g id="lake-shores" fill="none" stroke-linejoin="round">')
    if lakes:
        parts.append(f'<path d="{lakes}" stroke="#e4dbbd" stroke-width="3.2" opacity=".85"/>')
        parts.append(f'<path d="{lakes}" stroke="#477381" stroke-width="1.5"/>')
    parts.append('</g>')
    return parts


def _hex_grid(world, scale: int) -> list[str]:
    edges = _edge_path(world,scale,coastal=False)
    return ['<g id="hex-grid" fill="none" stroke="#e7dfcc" stroke-width=".65" '
            'stroke-dasharray="2.3 3.7" opacity=".70">',
            f'<path d="{edges}"/>', '</g>']
def _river_paths(world, scale: int, *, organic=False, group_id="river-network") -> list[str]:
    """Draw a gently meandering cubic stream with shared confluence tangents.

    The previous renderer displaced every segment independently with a
    sinusoidal midpoint, making rivers look like repeating waves. Instead
    this builds a consistent *stream direction at each vertex* from the main
    upstream branch and the downstream node, then uses a Hermite-style cubic
    at the shared points. The underlying drainage graph is unchanged.
    """
    parts = [f'<g id="{group_id}" fill="none" stroke-linecap="round" stroke-linejoin="round">']
    widths = (1.25, 1.9, 2.7, 3.7, 4.8)
    buckets: list[list[str]] = [[] for _ in widths]
    upstream = {}
    for tile in world.tiles:
        if not tile.river or tile.drains_to is None:
            continue
        key = tile.drains_to
        incumbent = upstream.get(key)
        if incumbent is None or tile.flow > incumbent.flow:
            upstream[key] = tile

    road_cells = {p for r in world.roads for p in r.path} if organic else set()
    junctions = {}
    for t in world.tiles:
        if t.river and t.drains_to is not None:
            junctions[t.drains_to] = junctions.get(t.drains_to, 0) + 1

    def position(tile):
        cx, cy = center(tile.x, tile.y, scale)
        # Tiny, slowly varying center displacements prevent overly geometric
        # straight channels without introducing a new wave every tile.
        if not tile.river:
            return cx, cy
        if organic:
            # Pin crossings, confluences, mouths and lake outlets. Larger bends
            # in low-relief country; steep mountain streams remain constrained.
            point = tile.x,tile.y
            downstream = world.tile(*tile.drains_to) if tile.drains_to else tile
            if (point in road_cells or junctions.get(point,0)>1
                    or tile.waterbody in ("sea","lake") or downstream.waterbody in ("sea","lake")):
                return cx,cy
            grade = abs(tile.elevation_m-downstream.elevation_m)
            amplitude = scale * (.76 / (1+grade/170))
            x,y=tile.x,tile.y
            phase=world.seed*.23
            return (cx+amplitude*(.69*sin(x*.83+y*.51+phase)+.28*sin(x*.29-y*.97)),
                    cy+amplitude*(.68*sin(x*.87-y*.71-phase)+.30*sin(y*.36+x*.31+phase)))
        offset = scale * .045
        return (cx + offset * sin(tile.x * .13 + tile.y * .11 + world.seed * .23),
                cy + offset * sin(tile.x * .09 - tile.y * .14 + world.seed * .17))

    def tangent(tile):
        here = position(tile)
        before = upstream.get((tile.x, tile.y))
        after = world.tile(*tile.drains_to) if tile.drains_to is not None else None
        p = position(before) if before is not None else here
        q = position(after) if after is not None else here
        if before is None and after is None:
            return 1.0, 0.0
        dx, dy = q[0] - p[0], q[1] - p[1]
        mag = hypot(dx, dy)
        return (dx / mag, dy / mag) if mag else (1.0, 0.0)

    for t in world.tiles:
        if not t.river or t.drains_to is None:
            continue
        nxt = world.tile(*t.drains_to)
        x1, y1 = position(t)
        x2, y2 = position(nxt)
        length = hypot(x2 - x1, y2 - y1)
        if length <= 0:
            continue
        tx1, ty1 = tangent(t)
        tx2, ty2 = tangent(nxt)
        # Control handles share directions at confluences and naturally yield
        # smooth channels; the bends come from drainage geometry, not waves.
        handle = length * .32
        c1x, c1y = x1 + handle * tx1, y1 + handle * ty1
        c2x, c2y = x2 - handle * tx2, y2 - handle * ty2
        segment = (f'M{x1:.2f},{y1:.2f}C{c1x:.2f},{c1y:.2f} '
                   f'{c2x:.2f},{c2y:.2f} {x2:.2f},{y2:.2f}')
        weight = min(len(widths) - 1, int(log1p(t.flow / 72) / 1.15))
        buckets[weight].append(segment)
    for weight, segments in enumerate(buckets):
        if not segments:
            continue
        d = ''.join(segments)
        wid = widths[weight]
        parts.append(f'<path d="{d}" stroke="#345c66" stroke-width="{wid+1.2:.1f}" opacity=".70"/>')
        parts.append(f'<path d="{d}" stroke="#a6d7dc" stroke-width="{wid:.1f}"/>')
    parts.append('</g>')
    return parts


def _mountain_symbols(world, scale: int) -> list[str]:
    """Show highland ridge texture and multiple snowy crests, not a white band."""
    parts = ['<g id="mountain-relief-hachures" stroke="#534f48" stroke-linecap="round" fill="none">']
    # Engraved slope ticks follow the actual downhill direction, with an
    # irregular but deterministic density. Concentrated above 1,050 m.
    for tile in world.tiles:
        if tile.elevation_m < 1050 or (tile.x * 13 + tile.y * 7 + world.seed) % 4:
            continue
        x, y = tile.x, tile.y
        if not (0 < x < world.width-1 and 0 < y < world.height-1):
            continue
        gx = world.tile(x+1,y).elevation_m - world.tile(x-1,y).elevation_m
        gy = world.tile(x,y+1).elevation_m - world.tile(x,y-1).elevation_m
        steep = hypot(gx,gy)
        if steep < 95:
            continue
        cx,cy=center(x,y,scale)
        length=min(8,3.2+steep/175)
        dx,dy=gx/steep*length, gy/steep*length
        parts.append(f'<path d="M{cx-dx*.5:.1f},{cy-dy*.5:.1f}L{cx+dx*.5:.1f},{cy+dy*.5:.1f}" '
                     f'stroke-width="{.8 if tile.elevation_m < 1900 else 1.15}" opacity=".40"/>')
    parts.append('</g>')
    # Cartographic peak symbols give the reader an immediate mountain cue.
    # Spread them through the highland zone, with higher summits first.
    candidates = [t for t in world.tiles if t.elevation_m > 1550 and
                  ((t.x * 5 + t.y * 11 + world.seed) % 7) <= 2]
    chosen = []
    for t in sorted(candidates, key=lambda t: (-t.elevation_m, t.y, t.x)):
        if all(hypot(t.x - old.x, t.y - old.y) >= 3.0 for old in chosen):
            chosen.append(t)
        if len(chosen) >= 78:
            break
    parts.append('<g id="summit-markers" stroke="#504e49" stroke-linejoin="round" fill="none" opacity=".9">')
    for t in chosen:
        x, y = center(t.x,t.y,scale)
        r = 9.1 if t.elevation_m > 2050 else 7
        parts.append(f'<path d="M{x-r:.1f},{y+r*.49:.1f}L{x:.1f},{y-r:.1f}L{x+r:.1f},{y+r*.49:.1f}Z" '
                     'fill="#cbc6b5" fill-opacity=".85" stroke-width="1.35"/>')
        parts.append(f'<path d="M{x:.1f},{y-r:.1f}L{x+r:.1f},{y+r*.49:.1f}L{x:.1f},{y+r*.25:.1f}Z" '
                     'fill="#77756f" fill-opacity=".65" stroke="none"/>')
        if t.elevation_m > 1900:
            parts.append(f'<path d="M{x-r*.46:.1f},{y-r*.30:.1f}L{x:.1f},{y-r:.1f}'
                         f'L{x+r*.41:.1f},{y-r*.32:.1f}L{x+r*.18:.1f},{y-r*.45:.1f}'
                         f'L{x:.1f},{y-r*.18:.1f}L{x-r*.2:.1f},{y-r*.44:.1f}Z" '
                         'fill="#f5efe1" stroke="none"/>')
        parts.append(f'<title>{t.elevation_m:,} m highland</title>')
    parts.append('</g>')
    return parts


def _forest_symbols(world, scale: int) -> list[str]:
    parts = ['<g id="forest-symbols" fill="none" stroke="#385642" stroke-width="1.15" opacity=".47">']
    for tile in world.tiles:
        if tile.biome not in ('forest', 'rainforest'):
            continue
        if ((tile.x * 7 + tile.y * 11 + world.seed * 3) % 19) != 0:
            continue
        x, y = center(tile.x,tile.y,scale)
        parts.append(f'<path d="M{x:.1f},{y-5:.1f}l-3,5h2l-3,3h6l-3,-3h2z M{x:.1f},{y+3:.1f}v3"/>')
    parts.append('</g>')
    return parts


def _rounded_road_path(world, road, scale, *, organic=False):
    """Round corners inside the surveyed corridor; pin river crossings."""
    points = [center(x,y,scale) for x,y in road.path]
    if not points:
        return ""
    shared = {p for other in world.roads if other is not road for p in other.path} if organic else set()
    if organic:
        for i,(x,y) in enumerate(road.path[1:-1],1):
            tile=world.tile(x,y)
            if (tile.elevation_m<750 or (x,y) in shared or tile.river
                    or world.tile(*road.path[i-1]).river or world.tile(*road.path[i+1]).river):
                continue
            cx,cy=points[i]
            amplitude=scale*.23
            points[i]=(cx+amplitude*sin(x*.92+y*.54),cy+amplitude*sin(y*.73-x*.91))
    fmt = lambda p: f"{p[0]:.1f},{p[1]:.1f}"
    path = ["M" + fmt(points[0])]
    for i, (prev,here,nxt) in enumerate(zip(points,points[1:],points[2:]),1):
        if road.path[i] in shared or world.tile(*road.path[i]).river or world.tile(*road.path[i-1]).river:
            path.append("L"+fmt(here))
            continue
        a = tuple(v+(u-v)*.23 for u,v in zip(prev,here))
        b = tuple(v+(u-v)*.23 for u,v in zip(nxt,here))
        path.append("L"+fmt(a)+"Q"+fmt(here)+" "+fmt(b))
    if len(points)>1:
        path.append("L"+fmt(points[-1]))
    return "".join(path)


def _landscape_details(world, scale, *, organic=False):
    """An optional illustrated pass; not new geography or objects."""
    from random import Random
    rng = Random(world.seed)
    out = ['<g id="illustrated-terrain" style="display:none" pointer-events="none">']
    occupied = {(s.x,s.y) for s in world.settlements}
    occupied.update((s.x,s.y) for s in world.sites)
    roads = {xy for road in world.roads for xy in road.path}
    out.append("""<defs>
      <g id="detail-tree">
       <ellipse cx="1.3" cy="2.6" rx="3.6" ry="1.3" fill="#314a38" opacity=".30"/>
       <path d="M0 1V4" stroke="#655942" stroke-width=".7" stroke-linecap="round"/>
       <path d="M0 -5.5L-3.3 .2 -1.5 .2 -3.5 2.2 3.5 2.2 1.5 .2 3.3 .2Z" fill="#345d41" stroke="#274a35" stroke-width=".38"/>
       <path d="M0 -4.9L-2.7 .1 -1 .1 -2.7 1.8 0 1.8Z" fill="#7ca16b" opacity=".7"/>
      </g>
      <g id="detail-grass" fill="none" stroke="#63784b" stroke-linecap="round" stroke-width=".72">
       <path d="M0 2Q0 -1 -2 -2 M0 2Q1 0 2 -3 M0 2L3 .5"/>
      </g>
      <g id="detail-dune" fill="none" stroke="#9e7d4c" stroke-width=".85" stroke-linecap="round">
       <path d="M-5 2Q-1 -3 5 0 M-2 3Q2 1 5 2"/>
      </g>
    </defs>""")
    if organic:
        out.append("""<defs>
          <g id="detail-deciduous">
            <ellipse cx="1.6" cy="2.6" rx="4.3" ry="1.5" fill="#263c2e" opacity=".32"/>
            <path d="M0 1V4" stroke="#5b4936" stroke-width=".8"/>
            <path d="M-4 0Q-5 -3 -2 -3.6Q-1 -6 2 -4.5Q5 -4 4 -1Q6 1 3 2Q0 4 -3 2Z" fill="#456d42" stroke="#305337" stroke-width=".45"/>
            <path d="M-3 -1Q-4 -3 -1.6 -3.6Q0 -5 1.5 -3.5L0 -1Z" fill="#94ae66" opacity=".75"/>
          </g>
          <g id="detail-rock" fill="none" stroke="#53584f" stroke-linecap="round" stroke-width=".65">
            <path d="M-4 2L-1 -2 1 1 3 -1 5 2 M-1 -2L-2 2" />
          </g>
          <g id="detail-scrub" fill="none" stroke="#7a7f50" stroke-width=".65" stroke-linecap="round">
            <path d="M-4 2Q-4 -2 -2 0T0 2Q-1 -3 1 -1T3 2M0 2L3 -2"/>
          </g>
        </defs>""")
    for tile in world.tiles:
        if (tile.x,tile.y) in occupied or (tile.x,tile.y) in roads or tile.river:
            continue
        cx,cy=center(tile.x,tile.y,scale)
        roll=rng.random()
        if organic:
            # Continuous coarse density field produces groves and clearings
            # rather than a uniformly distributed tree stamp on every tile.
            field = .5+.24*sin(tile.x*.65+tile.y*.31)+.20*sin(tile.x*.28-tile.y*.91+world.seed)
            if tile.biome in ("taiga", "wetland"):
                if roll < .22:
                    x=cx+rng.uniform(-.38,.38)*scale
                    y=cy+rng.uniform(-.35,.35)*scale
                    sym="detail-scrub" if tile.biome=="taiga" else "detail-grass"
                    out.append(f'<use href="#{sym}" transform="translate({x:.1f},{y:.1f}) scale(.85)" opacity=".48"/>')
                continue
            if tile.biome in ("forest","rainforest") and roll<.42+.45*field:
                n=1+int(field*4)
                for k in range(n):
                    x=cx+rng.uniform(-.49,.49)*scale
                    y=cy+rng.uniform(-.38,.38)*scale
                    sym="detail-tree" if rng.random()<.30 else "detail-deciduous"
                    sz=rng.uniform(.66,1.23)
                    out.append(f'<use href="#{sym}" transform="translate({x:.1f},{y:.1f}) scale({sz:.2f})" opacity="{rng.uniform(.72,.96):.2f}"/>')
                continue
            if tile.biome in ("mountain","alpine") and roll<.45:
                x=cx+rng.uniform(-.38,.38)*scale; y=cy+rng.uniform(-.35,.35)*scale
                out.append(f'<use href="#detail-rock" transform="translate({x:.1f},{y:.1f}) rotate({rng.uniform(-35,35):.1f})" opacity=".35"/>')
            if tile.biome in ("steppe","grassland","hills") and roll<.48+.20*field:
                for k in range(1+int(field*3)):
                    x=cx+rng.uniform(-.48,.48)*scale; y=cy+rng.uniform(-.38,.38)*scale
                    sym="detail-grass" if tile.biome=="grassland" else "detail-scrub"
                    out.append(f'<use href="#{sym}" transform="translate({x:.1f},{y:.1f}) scale({rng.uniform(.65,1.1):.2f})" opacity=".46"/>')
                continue
        if tile.biome in ("forest","taiga","rainforest") and roll<.63:
            n=2+(roll<.34)
            for k in range(n):
                x=cx+rng.uniform(-.34,.34)*scale
                y=cy+rng.uniform(-.29,.29)*scale
                sz=rng.uniform(.78,1.26)
                out.append(f'<use href="#detail-tree" transform="translate({x:.1f},{y:.1f}) scale({sz:.2f})" opacity=".84"/>')
        elif tile.biome in ("steppe","grassland","hills","wetland") and roll<.32:
            x=cx+rng.uniform(-.38,.38)*scale
            y=cy+rng.uniform(-.38,.38)*scale
            out.append(f'<use href="#detail-grass" transform="translate({x:.1f},{y:.1f})" opacity=".56"/>')
        elif tile.biome=="desert" and roll<.16:
            x=cx+rng.uniform(-.35,.35)*scale
            y=cy+rng.uniform(-.35,.35)*scale
            out.append(f'<use href="#detail-dune" transform="translate({x:.1f},{y:.1f}) rotate({rng.uniform(-20,20):.1f})" opacity=".36"/>')
    # Illustrated terrain contains natural detail only. Survey peak symbols
    # and hachures belong to the independently toggled survey layer.
    out.append('</g>')
    return out


def _road_paths(world, scale: int, *, rounded=False, organic=False, group_id="road-network") -> list[str]:
    parts = [f'<g id="{group_id}" fill="none" stroke-linejoin="round" stroke-linecap="round">']
    # Bury roads slightly under the river crossings; bridges are drawn last.
    for surface in ('dirt', 'cobblestone'):
        roads = [r for r in world.roads if r.surface == surface]
        for road in roads:
            pts = ' '.join(f'{center(x,y,scale)[0]:.1f},{center(x,y,scale)[1]:.1f}' for x, y in road.path)
            line = f'path d="{_rounded_road_path(world,road,scale,organic=organic)}"' if rounded else f'polyline points="{pts}"'
            if surface == 'dirt':
                parts.append(f'<{line} class="dirt-road" stroke="#6e503a" stroke-width="4.0"/>')
                parts.append(f'<{line} stroke="#d5b079" stroke-width="2.7"/>')
                parts.append(f'<{line} stroke="#f0d4a0" stroke-width=".75" '
                             'stroke-dasharray="2 5"/>')
            else:
                parts.append(f'<{line} class="cobbled-road" stroke="#55544e" stroke-width="5.0"/>')
                parts.append(f'<{line} stroke="#ece1c8" stroke-width="3.3"/>')
                parts.append(f'<{line} stroke="#898375" stroke-width="1.25" '
                             'stroke-dasharray="1 3"/>')
            # Fords mark shallow crossings; bridges are built only when the
            # route's cost justifies traversing a larger river.
            for (px, py), (x, y) in zip(road.path, road.path[1:]):
                if not world.tile(x, y).river or world.tile(px, py).river:
                    continue
                cx, cy = center(x,y,scale)
                if world.tile(x, y).flow <= FORD_MAX_FLOW:
                    parts.append(f'<circle class="road-ford" cx="{cx:.1f}" cy="{cy:.1f}" r="2.8" '
                                 'fill="#ead8b0" stroke="#47606a" stroke-width="1.1"/>')
                    continue
                fx,fy=center(px,py,scale)
                vx, vy = cx-fx, cy-fy
                length = hypot(vx, vy)
                nx, ny = -vy / length, vx / length
                dx, dy = vx / length, vy / length
                parts.append(f'<path class="road-bridge" d="M{cx-4*dx-4*nx:.1f},{cy-4*dy-4*ny:.1f}'
                             f'L{cx+4*dx-4*nx:.1f},{cy+4*dy-4*ny:.1f}'
                             f'M{cx-4*dx+4*nx:.1f},{cy-4*dy+4*ny:.1f}'
                             f'L{cx+4*dx+4*nx:.1f},{cy+4*dy+4*ny:.1f}" '
                             'stroke="#403d36" stroke-width="1.25"/>')
    parts.append('</g>')
    return parts


def _places(world, scale: int) -> list[str]:
    parts = ['<g id="exploration-sites">']
    for site in world.sites:
        x, y = center(site.x,site.y,scale)
        parts.append(f'<path d="M{x:.1f},{y-4.2:.1f}L{x+4.2:.1f},{y:.1f}'
                     f'L{x:.1f},{y+4.2:.1f}L{x-4.2:.1f},{y:.1f}Z" '
                     'fill="#633c55" stroke="#f5e6cf" stroke-width="1.2">'
                     f'<title>{escape(site.name)} — {escape(site.kind.replace("_", " "))} '
                     f'(danger {site.danger})</title></path>')
    parts.append('</g><g id="strategic-landmarks">')
    symbols = {"bridge": "#674b39", "ford": "#9f793e",
               "mountain_pass": "#674f7d", "harbor": "#345977",
               "lake_landing": "#43807d"}
    for site in world.landmarks:
        x, y = center(site.x, site.y, scale)
        color = symbols.get(site.kind, "#635344")
        if site.kind in ("bridge", "ford"):
            # Road renderer already draws the appropriate crossing deck/ford.
            continue
        parts.append(f'<circle class="strategic-{escape(site.kind)}" '
                     f'cx="{x:.1f}" cy="{y:.1f}" r="3.8" '
                     f'fill="{color}" stroke="#fff1d7" stroke-width="1.4">'
                     f'<title>{escape(site.name)}: {escape(site.reason)}</title></circle>')
    parts.append('</g><g id="event-locations">')
    for event in world.event_locations:
        x, y = center(event.x, event.y, scale)
        parts.append(f'<circle class="authored-event" cx="{x:.1f}" cy="{y:.1f}" '
                     'r="6.0" fill="none" stroke="#fff1a5" stroke-width="2" '
                     'stroke-dasharray="2 2">'
                     f'<title>{escape(event.name)} — {escape(event.description)} '
                     f'({escape(event.starts_at)} to {escape(event.ends_at)})</title></circle>')
    parts.append('</g><g id="settlements" font-family="Georgia,serif">')
    # Place labels in the least-crowded immediate quadrant, avoiding boundary.
    occupied = []
    for settlement in sorted(world.settlements, key=lambda s: s.id != 'crownreach'):
        x, y = center(settlement.x,settlement.y,scale)
        cap = settlement.id == 'crownreach'
        r = 6.7 if cap else 4.6
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r+2:.1f}" fill="#34352c" opacity=".48"/>')
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" '
                     f'fill="{"#f3ca6a" if cap else "#f5e0aa"}" stroke="#342e24" stroke-width="1.5">'
                     f'<title>{escape(settlement.name)} ({settlement.livelihood}, population {settlement.population})</title></circle>')
        if cap:
            parts.append(f'<path d="M{x-4:.1f},{y-2:.1f}l2,3 2,-4 2,4 2,-3v6h-8z" fill="#59432e"/>')
        font = 15 if cap else 12.7
        label_width = len(settlement.name) * font * .59
        placements = [(10,-8,'start'), (-10,-8,'end'), (10,18,'start'),(-10,18,'end')]
        def cost(p):
            dx,dy,align=p
            a = x+dx if align=='start' else x+dx-label_width
            b = a+label_width
            top=y+dy-font
            overlap=sum(max(0,min(b,rx)-max(a,lx))*max(0,min(top+font,by)-max(top,ty))
                        for lx,ty,rx,by in occupied)
            outside=max(0, 4-a)+max(0, b-(map_size(world.width,world.height,scale)[0]-4))
            outside+=max(0, 4-top)+max(0, top+font-(map_size(world.width,world.height,scale)[1]-4))
            return overlap*5+outside*40
        dx,dy,align=min(placements,key=cost)
        left=x+dx if align=='start' else x+dx-label_width
        top=y+dy-font
        occupied.append((left,top,left+label_width,top+font))
        common = (f'x="{x+dx:.1f}" y="{y+dy:.1f}" text-anchor="{align}" '
                  f'font-size="{font}" font-weight="{"bold" if cap else "normal"}"')
        # Separate outline and fill: unlike paint-order, this also renders
        # correctly in common PNG rasterizers used for review thumbnails.
        parts.append(f'<text {common} fill="none" stroke="#f5ecd6" '
                     f'stroke-width="4" stroke-linejoin="round">{escape(settlement.name)}</text>')
        parts.append(f'<text {common} fill="#28251f">{escape(settlement.name)}</text>')
    parts.append('</g>')
    return parts


def render_svg(world, *, continuous: bool = False, compare: bool = False, organic: bool = False, original=None) -> str:
    """Render a geographically faithful map; does not mutate world or saved data."""
    if compare:
        continuous = True
    s = TILE_PX
    map_w, map_h = map_size(world.width,world.height,s)
    width, height = map_w + 2 * MARGIN, map_h + TOP + BOTTOM
    seed_text = f'{world.seed}'
    # cell_km is center-to-center edge length, not vertical row spacing.
    approx_w_km = world.width * world.cell_km
    approx_h_km = (1.5 * (world.height - 1) + 2) / SQRT3 * world.cell_km
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'role="img" aria-labelledby="title desc">',
        '<title id="title">Oathmere — shaded relief survey atlas</title>',
        '<desc id="desc">Procedurally generated shaded mountains, labeled contours, connected drainage, lakes and navigable waters, '
        + ('continuous biome transitions and visually smoothed coastlines, ' if continuous else 'hexagon tiles and jagged hex coastlines, ') +
        'meandering rivers, cobblestone trade roads, dirt roads, strategic river bridges and natural fords, settlements and exploration sites.</desc>',
        '<rect width="100%" height="100%" fill="#e9dec3"/>',
        f'<path d="M{MARGIN},68H{width-MARGIN}" stroke="#977c52" stroke-width="1"/>',
        '<text x="29" y="36" font-family="Georgia,serif" font-size="26" '
        'font-weight="bold" fill="#433a2d" letter-spacing="1.9">OATHMERE</text>',
        '<text x="31" y="56" font-family="Georgia,serif" font-size="13" '
        'font-style="italic" fill="#71624a">The Royal Survey · Geographical Atlas</text>',
        f'<text x="{width-30}" y="38" text-anchor="end" font-family="Georgia,serif" '
        'font-size="13" fill="#584d3d">'
        f'SEED {escape(seed_text)}  ·  {approx_w_km:.0f} × '
        f'{approx_h_km:.0f} KM APPROX.</text>',
        f'<text x="{width-30}" y="55" text-anchor="end" font-family="Georgia,serif" '
        'font-size="10" fill="#85775b" letter-spacing=".7">' +
        ('CONTINUOUS LANDSCAPE · RELIEF · RIVERS · ROADWAYS</text>' if continuous else
         'HEX SURVEY · RELIEF · RIVERS · ROADWAYS</text>'),
        f'<defs><clipPath id="map-frame"><rect x="{MARGIN}" y="{TOP}" '
        f'width="{map_w}" height="{map_h}"/></clipPath></defs>',
        f'<g clip-path="url(#map-frame)"><g transform="translate({MARGIN},{TOP})">',
    ]
    if continuous:
        from .surface import continuous_pixels
        # Render the refined surface at 1.5x atlas resolution so zooming
        # retains the new landform detail. Geometry stays at survey scale.
        raster_scale = round(s*1.5) if organic else s
        cw,ch,pixels = continuous_pixels(world,raster_scale, organic=organic, crisp=organic)
        parts.append('<g id="continuous-surface">')
        parts.append(f'<image id="continuous-relief" x="0" y="0" width="{map_w}" height="{map_h}" '
                     f'href="data:image/png;base64,{_png_rgb(cw,ch,pixels)}"/>')
        parts.append('</g>')
        if compare:
            parts.append('<g id="survey-surface" style="display:none">')
    if not continuous or compare:
        parts.append(f'<image id="shaded-relief" x="0" y="0" width="{map_w}" height="{map_h}" '
                     f'href="data:image/png;base64,{_terrain_raster(world,s)}"/>')
        parts.extend(_coast_and_contours(world,s))
        if compare:
            parts.append('</g>')
        if not continuous:
            parts.extend(_hex_grid(world,s))
    if compare:
        parts.append('<g id="debug-grid" style="display:none">')
        parts.extend(_hex_grid(world,s))
        parts.append('</g>')
    # The continuous base is readable without repeated symbols. The studio
    # can reveal the existing survey illustrations for comparison.
    if compare:
        parts.append('<g id="terrain-symbols" style="display:none">')
    if not continuous or compare:
        parts.extend(_forest_symbols(world,s))
        parts.extend(_mountain_symbols(world,s))
    if compare:
        parts.append('</g>')
        parts.extend(_landscape_details(world,s,organic=organic))
    parts.extend(_river_paths(world, s,organic=organic))
    if compare and organic:
        parts.append('<g id="original-rivers" style="display:none">')
        parts.extend(_river_paths(original or world,s,group_id="original-river-network"))
        parts.append('</g>')
    if compare:
        parts.append('<g id="survey-roads" style="display:none">')
        parts.extend(_road_paths(world,s))
        parts.append('</g><g id="continuous-roads">')
        parts.extend(_road_paths(world,s,rounded=True,organic=organic,group_id="rounded-road-network"))
        parts.append('</g>')
    else:
        parts.extend(_road_paths(world,s,rounded=continuous,organic=organic))
    if compare and original is not None:
        # Explicit comparison overlay, only for paths changed by the author.
        old_routes={(r.a,r.b):r for r in original.roads}
        parts.append('<g id="original-roads" style="display:none" fill="none" stroke="#f9bbff" stroke-width="3" stroke-dasharray="8 5" opacity=".95">')
        for r in world.roads:
            old=old_routes.get((r.a,r.b))
            if old is not None and old.path!=r.path:
                points=" ".join(f"{x:.1f},{y:.1f}" for x,y in (center(*p,s) for p in old.path))
                parts.append(f'<polyline points="{points}"/>')
        parts.append('</g>')
    parts.extend(_places(world, s))
    # Scale bar sits inside map, but above map detail.
    bar = min(150, max(55, 30 / world.cell_km * SQRT3 * s))
    parts.extend([
        f'<g transform="translate(20,{map_h-29})">',
        f'<rect x="-10" y="-16" width="{bar+59:.1f}" height="44" rx="4" '
        'fill="#efe4cc" fill-opacity=".86" stroke="#998865" stroke-width=".75"/>',
        f'<path d="M0,8h{bar/2:.1f}v8H0z" fill="#4b483f"/>'
        f'<path d="M{bar/2:.1f},8h{bar/2:.1f}v8h-{bar/2:.1f}z" fill="#e6d8bd" stroke="#4b483f" stroke-width="1"/>',
        f'<text x="0" y="3" font-size="10" fill="#3d382e">0</text>',
        f'<text x="{bar:.1f}" y="3" text-anchor="end" font-size="10" fill="#3d382e">30 km</text>',
        '</g>',
        f'<g transform="translate({map_w-39},43)" fill="none" stroke="#f6ead0" stroke-width="3">',
        '<path d="M0,-24L-11,13 0,7 11,13Z"/>',
        '<path d="M0,-24L-11,13 0,7 11,13Z" fill="#3c493e" stroke="#443d32" stroke-width="1.3"/>',
        '<path d="M0,-21L0,7 11,13Z" fill="#f4e6c7" stroke="none"/>',
        '<text x="0" y="-31" font-size="14" fill="#fff7de" stroke="#4b4435" '
        'stroke-width="2.2" paint-order="stroke" text-anchor="middle">N</text>',
        '</g>',
        '</g></g>',
        f'<rect x="{MARGIN}" y="{TOP}" width="{map_w}" height="{map_h}" fill="none" '
        'stroke="#78664a" stroke-width="2"/>',
        f'<path d="M{MARGIN},{height-53}H{width-MARGIN}" stroke="#9b855f" stroke-width=".9"/>',
    ])
    legend = [
        ('#8e8b80', 'High relief'), ('#f3f0e6', 'Snow & ice'),
        ('#9ecbd5', 'Rivers'), ('#ece1c8', 'Paved road'),
        ('#d5b079', 'Dirt road'), ('#f3ca6a', 'Settlement'),
        ('#633c55', 'Ruins / dungeons'), ('#43807d', 'Lake landing'),
        ('#345977', 'Harbor'), ('#674f7d', 'Mountain pass'),
    ]
    columns=min(len(legend),max(1,int((width-2*MARGIN)/145)))
    rows=ceil(len(legend)/columns)
    spacing=(width-2*MARGIN)/columns
    for i, (color,title) in enumerate(legend):
        lx=MARGIN+(i%columns)*spacing+7
        ly=height-29 if rows==1 else height-40+(i//columns)*21
        if 'road' in title:
            paved=title=="Paved road"
            outline,base,highlight,dash=("#55544e",5.0,"#898375","1 3") if paved else ("#6e503a",4.0,"#f0d4a0","2 5")
            parts.append(f'<path d="M{lx},{ly-4}h23" stroke="{outline}" stroke-width="{base}" stroke-linecap="round"/>')
            parts.append(f'<path d="M{lx},{ly-4}h23" stroke="{color}" stroke-width="{3.3 if paved else 2.7}" stroke-linecap="round"/>')
            parts.append(f'<path d="M{lx},{ly-4}h23" stroke="{highlight}" stroke-width="{1.25 if paved else .75}" stroke-dasharray="{dash}"/>')
        elif 'Rivers' in title:
            parts.append(f'<path d="M{lx},{ly-4}q7,-6 13,0t13,0" fill="none" '
                         f'stroke="{color}" stroke-width="3"/>')
        elif title=="Ruins / dungeons":
            x,y=lx+7,ly-4
            parts.append(f'<path d="M{x},{y-4.2}L{x+4.2},{y}L{x},{y+4.2}L{x-4.2},{y}Z" fill="{color}" stroke="#f5e6cf" stroke-width="1.2"/>')
        elif title in ("Lake landing","Harbor","Mountain pass"):
            parts.append(f'<circle cx="{lx+7}" cy="{ly-4}" r="3.8" fill="{color}" stroke="#fff1d7" stroke-width="1.4"/>')
        else:
            parts.append(f'<circle cx="{lx+7}" cy="{ly-4}" r="5" fill="{color}" '
                         'stroke="#544d43" stroke-width=".6"/>')
        parts.append(f'<text x="{lx+31}" y="{ly}" font-size="11.3" '
                     f'font-family="Georgia,serif" fill="#4a4032">{escape(title)}</text>')
    parts.append('</svg>')
    return '\n'.join(parts) + '\n'

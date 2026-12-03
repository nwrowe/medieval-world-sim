"""Continuous, designer-only cartography from the unchanged hex survey.

Interpolate colour and surface coverage between staggered hex centres. The
result is decorative: cell IDs, land access and all original geography remain
authoritative. Do not distribute a full atlas to players behind fog of war.
"""
from math import floor, hypot, sin, sqrt

from .hexgrid import SQRT3, center, neighbors, map_size

LAND_PALETTE = {
    "grassland": (151, 177, 109), "forest": (83, 130, 85),
    "rainforest": (60, 109, 76), "taiga": (85, 121, 96),
    "hills": (156, 159, 117), "mountain": (147, 143, 128),
    "alpine": (205, 205, 188), "tundra": (174, 184, 157),
    "wetland": (111, 151, 122), "desert": (205, 176, 123),
    "steppe": (182, 177, 112),
}


def _clamp(value, lower=0.0, upper=1.0):
    return max(lower, min(upper, value))


def _smoothstep(t):
    return t*t*(3-2*t)


def _mix(a, b, t):
    return tuple(u+(v-u)*t for u,v in zip(a,b))


def _node(world, tile, radius, *, unlit=False):
    """Premultiplied land and water channels + land coverage at a cell centre."""
    if tile.waterbody in ("sea", "lake"):
        if tile.waterbody == "lake":
            rgb = (80, 139, 151)
        else:
            depth = _clamp(tile.seabed_depth_m / 700)
            rgb = _mix((90, 159, 163), (48, 99, 130), depth)
        return (0.0, 0.0, 0.0, 0.0, *rgb)

    if unlit:
        # Snow is painted separately on the continuous height field; using
        # already-white cell colours here would recreate the old blurry halo.
        biome="mountain" if tile.biome=="alpine" else tile.biome
        return (1.0, *LAND_PALETTE.get(biome, LAND_PALETTE["grassland"]), 0.0,0.0,0.0)
    cx, cy = center(tile.x, tile.y, radius)
    # Sum the directional differences to obtain a smooth directional
    # gradient on the actual hex-centre mesh, not square-array positions.
    gx = gy = 0.0
    count = 0
    for x,y in neighbors(tile.x, tile.y, world.width, world.height):
        other = world.tile(x,y)
        nx, ny = center(x,y,radius)
        dx, dy = nx-cx, ny-cy
        length = hypot(dx,dy)
        delta = (other.elevation_m-tile.elevation_m)/(world.cell_km*1000)
        gx += delta*dx/length
        gy += delta*dy/length
        count += 1
    gx, gy = gx*2/max(count,1), gy*2/max(count,1)
    nx, ny = -gx*10, -gy*10
    illumination = (-.50*nx-.60*ny+.62)/sqrt(1+nx*nx+ny*ny)
    shade = _clamp(.80 + .38*illumination, .57, 1.21)
    rgb = tuple(v*shade for v in LAND_PALETTE.get(tile.biome, LAND_PALETTE["grassland"]))
    return (1.0, *rgb, 0.0, 0.0, 0.0)


def _sample_axis(coord, length):
    """Bracket sample centres; clamp outside the centre grid at map margins."""
    lo = max(0, min(length-1, floor(coord)))
    hi = min(length-1, lo+1)
    t = _clamp(coord-lo) if hi != lo else 0.0
    t = .45*t + .55*_smoothstep(t)
    return lo, hi, t


def continuous_pixels(world, radius, *, organic=False, crisp=False):
    """Return RGB pixels with continuous colours and curved coasts.

    Stagger-aware separable interpolation is bounded to adjacent rows and
    columns. Premultiplication prevents ocean blue from bleeding into the
    land biome colours (and vice versa). Near the interpolated land/water
    boundary a shallow-water fringe and narrow antialias transition portray
    a coast, while centres retain their original surface class.
    """
    width, height = map_size(world.width,world.height,radius)
    spacing = SQRT3*radius
    x_weights = [[_sample_axis((px+.5)/spacing-.5-offset,world.width)
                  for px in range(width)] for offset in (0.0,.5)]
    rows = []
    for y in range(world.height):
        nodes = [_node(world,world.tile(x,y),radius,unlit=crisp) for x in range(world.width)]
        rows.append([_mix(nodes[a],nodes[b],f) for a,b,f in x_weights[y&1]])
    pixels = bytearray(width*height*3)
    phase = (world.seed % 997)*.071
    # Low amplitude deterministic variation breaks up flat swatches without
    # adding gameplay-changing micro-terrain or crossing any cell centres.
    xs = [sin(px*.045+phase) for px in range(width)]
    xs2 = [sin(px*.14+phase*2) for px in range(width)]
    fine_x=[sin(px*.32+phase) for px in range(width)]
    broad_x=[sin(px*.021+phase) for px in range(width)]
    if crisp:
        from .relief import relief_shades
        relief=iter(relief_shades(world,radius,width,height))
    for py in range(height):
        shades=next(relief) if crisp else None
        y0,y1,v = _sample_axis((py+.5-radius)/(radius*1.5),world.height)
        row0,row1 = rows[y0],rows[y1]
        ay = 1-v
        wave = sin(py*.074-phase)
        wave2 = sin(py*.17+phase)
        fine_y=sin(py*.27-phase)
        broad_y=sin(py*.027+phase)
        for px in range(width):
            a,b = row0[px],row1[px]
            land = a[0]*ay+b[0]*v
            texture = 1.3*xs[px]*wave + .85*xs2[px]*wave2
            if organic and not crisp:
                # Layered non-grid-aligned microrelief and broad colour
                # variation. Subtle enough to keep biome colours readable.
                texture += 4.4*broad_x[px]*broad_y + 2.8*xs2[px]*wave + 1.8*fine_x[px]*fine_y
            grain = (((px*73856093)^(py*19349663)^world.seed)&15)*.13-.975
            shift = .035*xs[px]*wave + .018*xs2[px]*wave2
            cut = .5+shift
            land_alpha = _smoothstep(_clamp((land-cut+.035)/.07))
            color = [0.0,0.0,0.0]
            if land_alpha > 0:
                edge = _clamp((cut+.16-land)/.16)*.24
                if crisp:
                    shade,snow,high,variation=shades[px]
                    # Dark pigments show less absolute contrast under the same
                    # lighting. Equalize local detail by palette, not region.
                    base_green=(a[2]*ay+b[2]*v)/land
                    dark=_smoothstep(_clamp((170-base_green)/40))*(1-high)
                    local_shade=1+(shade-1)*(1+1.05*dark)
                    variation*=1+dark
                for k in range(3):
                    rgb = (a[k+1]*ay+b[k+1]*v)/land
                    if crisp:
                        # Contrast comes from local relief, not blurred colour.
                        rgb=rgb*(1-snow)+(227,228,216)[k]*snow
                        rgb=rgb*local_shade+(shade-.90)*(8,2,-12)[k]*high+variation
                    color[k] = (rgb*(1-edge)+(198,186,139)[k]*edge
                                + texture+grain)*land_alpha
            if land_alpha < 1:
                shallow = _smoothstep(_clamp((land-(cut-.27))/.27))*.64
                for k in range(3):
                    rgb = (a[k+4]*ay+b[k+4]*v)/(1-land)
                    color[k] += (rgb*(1-shallow)+(120,181,170)[k]*shallow
                                 + .35*texture+.28*grain)*(1-land_alpha)
            i = (py*width+px)*3
            pixels[i] = round(_clamp(color[0],0,255))
            pixels[i+1] = round(_clamp(color[1],0,255))
            pixels[i+2] = round(_clamp(color[2],0,255))
    return width,height,bytes(pixels)

"""Sub-tile cartographic relief. Survey elevations and biomes stay authoritative.

Instead of interpolating already-lit cell colours (which looks like a blur),
reconstruct a continuous height field, add bounded deterministic surface
detail, and illuminate its local normals. Micro-relief is illustrative, not
a claim that the world generator has measured sub-tile terrain.
"""
from math import floor, sqrt
from random import Random

from .hexgrid import SQRT3
from .surface import _clamp, _smoothstep


def _cubic_weights(position, length):
    i = floor(position)
    t = position - i
    t2, t3 = t*t, t*t*t
    indices = tuple(max(0,min(length-1,i+j)) for j in (-1,0,1,2))
    return indices, (-.5*t+t2-.5*t3, 1-2.5*t2+1.5*t3,
                     .5*t+2*t2-1.5*t3, -.5*t2+.5*t3)


def _noise_rows(width, height, cell, seed):
    """Smooth, aperiodic value noise, with no per-hex stamping."""
    rng = Random(seed)
    nx,ny = width//cell+2,height//cell+2
    lattice = [[rng.uniform(-1,1) for _ in range(nx)] for _ in range(ny)]
    weights = [(x//cell,_smoothstep((x%cell)/cell)) for x in range(width)]
    return [[row[i]+(row[i+1]-row[i])*f for i,f in weights] for row in lattice]


def relief_rows(world, radius, width, height):
    """Yield (macro elevations, decorated elevations) for each pixel row."""
    spacing=SQRT3*radius
    xweights=[[_cubic_weights((x+.5)/spacing-.5-offset, world.width)
                for x in range(width)] for offset in (0,.5)]
    heights=[]
    for y in range(world.height):
        data=[world.tile(x,y).elevation_m for x in range(world.width)]
        heights.append([sum(data[i]*w for i,w in zip(ids,ws))
                        for ids,ws in xweights[y&1]])
    cells=[max(3,round(radius*v)) for v in (1.25,.65,.30)]
    noise=[_noise_rows(width,height,c,world.seed*97+i*731) for i,c in enumerate(cells)]
    for y in range(height):
        ids,ws=_cubic_weights((y+.5-radius)/(radius*1.5),world.height)
        h0,h1,h2,h3=(heights[i] for i in ids)
        w0,w1,w2,w3=ws
        macro=[max(0,a*w0+b*w1+c*w2+d*w3)
               for a,b,c,d in zip(h0,h1,h2,h3)]
        fields=[]
        for cell,rows in zip(cells,noise):
            i=y//cell; f=_smoothstep((y%cell)/cell)
            fields.append([a+(b-a)*f for a,b in zip(rows[i],rows[i+1])])
        r0,r1,r2=fields
        # More fractured and prominent relief at higher altitudes; the
        # lowlands remain mostly flat but no longer perfectly featureless.
        detail=[]
        for h,a,b,c in zip(macro,r0,r1,r2):
            strength=15+45*_smoothstep(_clamp((h-450)/900))
            ridge=(.5-abs(a))*1.25 + .48*b + .20*c
            detail.append(h+strength*ridge)
        yield macro, detail


def relief_shades(world, radius, width, height):
    """Yield per-row local relief and snow-edge data with northwest lighting."""
    rows=iter(relief_rows(world,radius,width,height))
    current=next(rows)
    prior=current
    following=next(rows,current)
    # A pixel spans part of the tile; vertical exaggeration is cartographic.
    # Adjust for map scale so the same landscape looks similar at 2x export.
    exaggeration=9.5
    ground=world.cell_km*1000/(SQRT3*radius)
    for y in range(height):
        macro,detail=current
        before,after=prior[1],following[1]
        shading=[]
        for x,h in enumerate(macro):
            dx=(detail[min(width-1,x+1)]-detail[max(0,x-1)])*.5*exaggeration
            dy=(after[x]-before[x])*.5*exaggeration
            # Convert to slope relative to pixel ground footprint.
            nx,ny=-dx/ground,-dy/ground
            illumination=(-.52*nx-.49*ny+.70)/sqrt(1+nx*nx+ny*ny)
            high=_smoothstep(_clamp((h-500)/750))
            shade=_clamp(.97-.11*high + (.32+.24*high)*(illumination-.54),.51,1.23)
            # A narrow broken snowline plus local slope exposure replaces
            # the old wide white/gray interpolation band.
            snow=_smoothstep(_clamp((detail[x]-1880)/145))
            variation=(detail[x]-h)*(.30-.24*high)
            shading.append((shade,snow,high,variation))
        yield shading
        prior,current=current,following
        following=next(rows,following)

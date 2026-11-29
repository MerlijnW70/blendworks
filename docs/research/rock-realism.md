# Rock realism: sources and measured ranges

Notes on `rock-realism`. The shore stones of the lake example looked smooth and "almost alien": pillow shapes, no
surface relief, one uniform grey and a plastic sheen. This page lists where every number of the fix comes from.

## Granite measured as a petrographer would

Granite is two sizes of interlocking mineral grains: feldspar crystals of 4.5 mm in a groundmass of 1.6 mm quartz,
biotite and feldspar grains. `test_granite_has_the_grain_size_colour_index_and_contrast_of_granite` renders fresh granite
(rind, lichen and moss off) from above at 0.39 mm per pixel and measures its colour: each pixel a light, middle or dark
mineral by its luminance against the median, the grain size as 1.5 times the mean lineal intercept (Fullman 1953), the
colour index as the share of dark minerals, and the contrast as the 90th over the 5th percentile of luminance. It reads a
grain of 3.9 mm (the IUGS medium-grained class is 1 to 5 mm), a colour index of 0.12 (granite 0.05 to 0.20) and a contrast
of 13 (pale feldspar over near-black biotite, at least 3), with a mean albedo of 0.25.

## Literature

- **Grain sizes and composition.** Igneous rock is fine grained under 1 mm, medium 1 to 5 mm and coarse above, and granite
  is leucocratic, with a colour index of mostly 5 to 20 % (Le Maitre et al. 2002, the IUGS classification); quartz makes 20
  to 60 % of its light minerals (Streckeisen 1976). Here quartz is 22 % of the rock and biotite 12 %. Sand is 0.0625 to
  2 mm (Wentworth 1922).
- **Colours.** In the USGS Spectral Library 7 (Kokaly et al. 2017) feldspars are pale (visible reflectance above 0.3),
  quartz is clear, so it reads grey in a rock, and biotite and basalt are near black (under 0.1); sandstone is buff to red
  (0.15 to 0.45) and limestone pale (0.3 to 0.55). Granite's plagioclase is 0.33, its orthoclase pinkish at 0.29, quartz
  0.14, biotite 0.03; sandstone 0.23, limestone 0.41 and basalt 0.05. Dry rock is rough: its roughness is set at 0.8 to
  0.96, and the wet test holds dry rock's specular light under a quarter of wet rock's.
- **Beds.** Laminae are under 1 cm thick, thin beds 3 to 10 cm (Campbell 1967); sandstone uses laminae of 4 to 10 mm and beds of 6 cm on average.
- **Solution pits** on limestone are millimetres to centimetres across (Ford and Williams 2007); 8 mm here, 12 % cover.
- **Wet rock.** A water film darkens a rough surface of albedo A to `(1 - Re) A (1 - Ri) / (1 - A Ri)` with `Re` 0.066 and
  `Ri = 1 - (1 - Re) / n^2` for water, `n` 1.33 (Lekner and Dorf 1988): albedo 0.1 keeps 0.52 of itself, 0.3 keeps 0.57.
  The shore and weather wetting of the bridge darken by 0.45 and halve the roughness; the test requires at most 0.65 (0.25
  keeps 0.56).
- **Lichen growth.** Crustose thalli widen at a steady rate once established (Armstrong and Bradwell 2010, a review of
  lichenometry), so a surface colonised over time carries colonies of every size up to the oldest: radius proportional to
  an age drawn uniformly. Colonies merge where they meet; their margins are lobed. Cover is stated by the `lichen` amount.
- **Roundness.** Wadell (1932): the mean radius of the corners over the radius of the largest inscribed circle. Powers
  (1953): very angular 0.12 to 0.17, angular to 0.25, subangular to 0.35, subrounded to 0.49, rounded to 0.70. Image and
  visual estimates of one grain differ by several hundredths (Blott and Pye 2008), and a sharp corner of an outline sampled
  at 360 steps reads about 0.1, so the class ranges are Powers' bands widened: talus 0.10 to 0.42, shore 0.30 to 0.62,
  river 0.45 to 0.85.
- **Sphericity and flatness.** Krumbein's intercept sphericity `(b c / a^2)^(1/3)` (1941); flatness `c / a` (Sneed and
  Folk 1958). Fragments are blocky with about six faces and eight corners (Domokos et al. 2020, Plato's cube).
- **Abrasion.** Rounding is fast at first and slow later (Kuenen 1956); curvature-driven flows wear edges and corners first
  while flat faces stay (Firey 1974; Domokos and Gibbons 2012).

## Relief and budget

The relief displaces only where it changes what a pixel sees: through a 35 mm lens on a 36 mm sensor a 1920 px frame
covers 0.54 mm per metre of distance, so 2 mm of relief spans 0.7 px at 5 m and 0.25 px at 15 m. Cycles keeps the diced
triangles; a 256 px render of a granite boulder grew Cycles' memory by 44 MB for 249 000 estimated triangles, 177 bytes
each, so the 6 million triangle budget is about 1.1 GB, inside the judge's 8 GB with the rest of a scene.

## Rock form: broken stone, not pillows

Close up, stones made from an abraded Voronoi cell with many chips and lumpy noise read as soft pillows. Stones now start
from joints and breaks.

- **Joint blocks.** Granite breaks along three joint sets at about right angles, two steep and one of sheeting joints
  parallel to the ground (Jahns 1943; Twidale 1982), so a loose block is a hexahedron bounded by two joints of each set.
  The poles of one set scatter as a Fisher distribution (Fisher 1953) with concentrations of about 10 to 100 in field
  data (Priest 1993); `rock_joints` uses 40, a mean deviation of about 11 degrees, and draws every face on its own, so
  opposite faces are not parallel. Joint spacings are close to negative exponential (Priest and Hudson 1976); the ISRM
  (1978) classes name 0.6 to 2 m wide, the default spacing of `fracture` mode `joints`.
- **Breaks and chips.** Breaks across the joints (chip at 0.45 of the size in `stone_shape`) and smaller chips give fresh
  fracture faces; a talus block keeps them fresh, older stones weather them. Fine-grained rock breaks conchoidally,
  coarse rock hackly.
- **Weathering rounds edges to one radius.** Weathering attacks an edge from two sides and a corner from three, so they
  round first while faces stay planar (spheroidal weathering, Ollier 1971). `abrade` with `radius` makes the morphological
  opening of a convex solid by a ball: faces stay planar and every edge and corner gets the radius. A stone's radius is
  its class's weathering roundness times the radius of the outline's inscribed circle, since Wadell roundness is the
  corner radius over that radius.
- **Abrasion only after transport.** Curvature-driven abrasion runs only for shore and river stones; a talus block or a
  boulder weathered in place keeps planar faces.
- **Edge sharpness.** `rock_shape.edge_sharpness` is the share of the surface whose normals fall in the densest 5 % of
  200 equal directions: a planar face puts all its area on one direction, a rounded edge spreads it, so a sharp block
  reads near 1, a block rounded to radius r by size L about 1 - 2 pi r / L and a sphere 0.05. The class ranges (talus
  0.55 to 1, shore 0.25 to 0.95, river 0.08 to 0.8) are those of blocks rounded across each class's Wadell range; a stone
  smoothed evenly towards its ellipsoid, a pillow, falls under the talus range.
- **UVs.** Rocks are box-mapped along their own principal axes, slivers join a neighbouring side, islands are scaled to
  one texel density and packed by their bounding boxes: at least 35 % of the texture square (abraded stones covered
  8.8 % before), with a texel density spread under 10 %.

## Sandstone beds, cobbles and vesicles

- **Beds.** Bed thicknesses of sandstone successions are log-normal (Talling 2001; Carlson and Grotzinger 2001). A bed
  is a cell of a jittered one-dimensional lattice of a bed coordinate that a smooth field moves by up to 0.6 of a bed
  over six beds sideways, so beds swell and pinch out; the test reads a log standard deviation of thickness between 0.3
  and 1.1 down the face and a changing thickness along a bed. About 45 % of the beds are cross-bedded: foresets dip at up
  to about 27 degrees, under the angle of repose of sand (Allen 1963), each set to its own direction. Iron oxide stains
  patches and porous beds (Ortoleva 1994). Soft beds recess behind hard ones and bedding planes open into grooves.
- **Cobble surfaces.** Sandstone, limestone and basalt carry single coarser grains (specks), pits and stain patches
  (iron oxide on sandstone and limestone, the brown of weathered basalt), grime in the pits, and a rougher dry surface
  (sandstone 0.86 to 0.95, basalt 0.9 to 0.97); wetness comes from the existing shore and weather wetting.
- **Vesicles.** Vesicle sizes in basalt are close to log-normal (Sarda and Graham 1990; Toramaru 1990), here a median
  radius of 1.2 mm and a log deviation of 0.6. They gather in clusters (vesicle cylinders and sheets, Goff 1996): sites
  of a jittered lattice keep their pit with a chance a cluster field raises and lowers, a thinned Thomas process (Thomas
  1949), so the Clark and Evans (1954) nearest-neighbour index falls under 1. Flow stretches them along the flow, aspect
  ratios mostly 1.5 to 3 (Manga 1998); here 2 along the object's x.

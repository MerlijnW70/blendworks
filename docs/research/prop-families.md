# Prop families: sizes and sources

`prop_family` takes every default and range from the sources below; `bridge/blendworks_bridge/prop_standards.py` keeps them next to the values, and the command reports the source of each range with the variant.

| Key | Source | Used for |
| --- | --- | --- |
| `neufert` | Neufert, Architects' Data, 4th ed. (2012) | dining seats 42-48 cm high, 40-50 cm wide and 38-46 cm deep; tables 70-90 cm wide with 60 cm of edge per diner; book shelves 20-32 cm deep |
| `panero` | Panero and Zelnik, Human Dimension and Interior Space (1979) | chair backs 78-95 cm high with a 4-12 degree rake; counter stools 61-66 cm and bar stools 74-79 cm high |
| `en527` | EN 527-1:2011 | fixed work tables 740 mm +- 20 mm high |
| `joyce` | Joyce, The Technique of Furniture Making (1970) | leg, rail and tenon sizes; legs tapered on their inner faces to 55-80 %; arrises eased 1.5-3 mm |
| `panels` | EN 309, EN 13353 | boards 16-22 mm, plywood backs 4-6 mm |
| `sagulator` | Woodbin Sagulator, 0.02 inch per foot | 18 mm shelves spanning 60-90 cm under books |
| `din68150` | DIN 68150 | beech dowels 8 x 35 mm and 10 x 40 mm |
| `iso3394` | ISO 3394:2012 | 600 x 400 and 400 x 300 mm crate footprints |
| `en10230` | EN 10230-1 | 2.0 x 35 mm wire nails with a 4.5-5 mm head |
| `crates` | produce crate practice | slats 8-12 mm thick, 50-90 mm wide; ends 15-22 mm |
| `buckets` | galvanised bucket catalogue sizes | 10, 12 and 14 l pails, 0.4-0.7 mm sheet, 4-5 mm bail wire |
| `kodak` | Eastman Kodak, Ergonomic Design for People at Work (1983) | power grips 30-40 mm across and at least 100 mm long; screwdriver handles 25-40 mm |
| `pheasant` | Pheasant, Bodyspace (1996) | hand breadth 74-97 mm, so grips at least 100 mm long |
| `asme_b107` | ASME B107.41 and catalogue sizes | claw hammers 340-680 g on 280-400 mm handles; ball-peen 230-900 g; club hammers 0.9-1.8 kg |
| `iso2380` | ISO 2380-1 and -2 | slotted tips 0.8 x 4.0 to 1.2 x 8.0 mm, blades 75-150 mm |
| `iso8764` | ISO 8764-1 | Phillips PH1, PH2 and PH3 on 4.5, 6 and 8 mm shafts |
| `iso3318` | ISO 3318, ISO 7738, DIN 3113 | spanners 8-19 mm, jaws at 15 degrees, head widths about 2.1 s + 6 mm, rings 1.55 s + 4 mm, heads 0.35 s + 2 mm thick, length about 11 s + 30 mm |
| `gpi` | GPI/SPI 400-series neck finishes | thread diameter, 1.37 mm thread depth, 6 threads per inch (5 from 89 mm), finish height 10.6 or 12.7 mm |
| `bottles` | glass container practice | 330-1000 ml bottles, 250-1000 ml jars, brimful 3-7 % above the fill, walls 2-4 mm |
| `densities` | carbon steel | 7850 kg/m3, for the hammer head's mass |

## Construction rules

- A joint's member is cut out of its host, so the two touch over the whole joint and never overlap: tenons in mortises, dowels in their holes, a hammer handle in its eye, a blade in its handle, nails in slats.
- Fused features (a thread on a neck, a pommel on a turned leg, a claw on a hammer head) are joined into their part with a boolean union of closed solids.
- Edges are eased by the family's minimum radius: furniture 1.5 mm (Joyce), containers 0.3 mm (glass and pressed metal), tools 0.2 mm (the finish of a forged or ground tool).
- Glass vessels are sized by solving the straight body height whose brimful capacity is 5 % above the nominal fill; a hammer head is scaled until its steel, less the eye, weighs the stated mass.

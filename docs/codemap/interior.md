# Code map: Interior architecture

rooms, openings, windows and doors, floor, wall and trim finishes, stairs, interior age and wear, daylight through windows, the surroundings outside them, building standards. Part of [the code map index](../CODEMAP.md).

One line per module: its docstring, its first public names (`fn`, `+` means more), the commands it registers (`cmd`) and its tests (`test`). Bridge tests are `bridge/tests/test_<name>.py`; vitest ones are `test/<name>.test.ts`. A module with no `test` is covered only by the core tests (smoke, describe, crate, scene).

### bridge/blendworks_bridge/ (25)

- `building_standards`: Building dimensions from published standards: each default with the range its source allows and the source itself. | fn: value within + | test: room stairs
- `floor_build`: Floor elements as solids: each laid piece a slab with chamfered top edges, its own UVs along its grain at a random | fn: piece_uvs lifted +
- `floor_materials`: Materials of laid floors, aged: tone differing board to board, walking lines worn matte and pale, scratches and | fn: scaled wood + | test: interior_wear
- `floor_patterns`: Laying patterns of floors as plan polygons: staggered planks, herringbone and chevron parquet, and tiles, each | fn: rotate clip + | test: interior_finishes
- `interior_age`: How an interior ages, from the processes that age it: dust settling between cleanings, hands and shoes soiling | fn: years saturating + | test: interior_finishes interior_wear
- `interior_camera`: Interior framing the way architectural photographers shoot: the camera held level so verticals stay vertical | fn: level | test: interior_finishes interior_wear
- `interior_daylight`: Daylight in rooms: sky portals over every window, and the interior illuminance measured on the EN 17037 reference | fn: portal_matrix add_portal + | test: daylight
- `interior_dust`: Dust in the sunlight: the shaft the sun cuts through each window down to the floor, specks of airborne dust inside it | fn: shaft inside_shaft + | test: interior_finishes interior_wear
- `interior_exterior`: What a room's windows look out on, laid out from the house: the side the windows face, a hedge along the garden's | fn: outlook frame + | test: surroundings
- `interior_masks`: Shader masks of use and age in world space: distance to walking lines and touch points, boxes on walls, sunlit floor | fn: position segment_distance + | test: interior_wear
- `interior_materials`: Materials of interior parts built from the procedural and product presets, with wear layered through attribute masks. | fn: call preset + | test: interior_finishes interior_wear
- `interior_mesh`: Mesh pieces for interior builders: prisms, wall rings, boxes, booleans with cutters, metre UVs and material slots. | fn: Builder cut + | test: interior_finishes interior_wear
- `interior_trace`: Rays inside a house: one BVH of the house and what stands near it (walls, slabs, joinery, furniture, hedges, | fn: glazing_transmittance house_bounds + | test: daylight
- `joinery_door`: Door joinery in an opening: lining with stops, architraves on the room faces, a panelled leaf on three hinges that | fn: leaf_box turn_about + | test: joinery
- `joinery_frame`: The local frame of an opening (along the wall, up, into the room) and the parts joinery is built from in it. | fn: OpeningFrame Parts + | test: joinery
- `joinery_materials`: Materials of windows and doors, aged: chipped paint and dust by age, finger marks around handles, dirt in the | fn: dust_film paint + | test: joinery
- `joinery_window`: Window joinery in an opening: frame, mullions, sashes that may stand ajar, glazing bars, double glazing with spacers, | fn: frame_depths sash_cells + | test: joinery
- `room_build`: Room shell builder: wall rings joined into one solid, openings cut through it, inside and outside faces, floors and ceilings. | fn: opening_defaults nearest_wall + | test: room
- `room_plan`: Floor plan maths for rooms: wall centre lines, shared edges, per-edge offsets to the clear and outer outlines. | fn: signed_area counter_clockwise + | test: interior_finishes
- `stair_build`: Stair solids: treads with nosings, risers, closed strings, a landing for a quarter turn, newels, balusters and a | fn: Placed flight + | test: stairs
- `stair_rules`: Stair geometry from the rise and going rules: the number of risers, the rise and going that keep 2R + G, rise, going | fn: check solve + | test: stairs
- `trim_build`: Skirting boards and cornices: a profile run along a room's inner wall faces with mitred corners, broken at doorways. | fn: skirting_profile cornice_profile +
- `wall_materials`: Wall finishes as materials: plaster with its waviness, emulsion paint over plaster with a roller's stipple, and | fn: plaster paint +
- `wall_tiles`: Wall tiles as solids on a room's inner wall faces up to a height, set out from the corners, cut around openings, | fn: subtract face_openings +
- `wall_wear`: Where walls age: hairline cracks from the corners of openings and along the ceiling, grime beside doors at hand | fn: discoloured wall_faces +

### bridge/blendworks_bridge/commands/ (8)

- `daylight`: The daylight command: sky portals over a room's windows and the interior exposure from its measured illuminance. | fn: sun_dust clear_haze | cmd: daylight | test: daylight
- `floor_finish`: The floor_finish command: planks, herringbone, chevron or tiles laid over a room's floor, aged by use. | fn: pattern_params walking_lines + | cmd: floor_finish
- `joinery`: The window and door commands: joinery built into an opening of a room's walls, aged with the room. | fn: sash_count joinery_object + | cmd: window door | test: joinery
- `room`: The room command: rooms from floor plan polygons with solid walls, shared partitions, cut openings, floors and ceilings. | fn: moved report | cmd: room | test: room
- `stairs`: The stairs command: a straight or quarter-turn stair from the rise and going rules, with handrail and balusters. | cmd: stairs | test: stairs
- `surroundings`: The surroundings command: the world a house's windows look out on, built from the engine's own tools: weather and | fn: call grown + | cmd: surroundings | test: surroundings
- `trim`: The trim command: skirting boards along a room's walls, stopping at doorways, and a cornice at the ceiling, aged. | fn: streaks scuffs + | cmd: trim
- `wall_finish`: The wall_finish command: plaster, paint, wallpaper or tiles on a room's walls, aged by use. | cmd: wall_finish

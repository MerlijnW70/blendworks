# Code map: Shapes and modelling

sweep, lathe, loft, solids, shells, mesh edits, modifiers, objects, transforms, placement, scatter, engraving, text, cleaning, LODs. Part of [the code map index](../CODEMAP.md).

One line per module: its docstring, its first public names (`fn`, `+` means more), the commands it registers (`cmd`) and its tests (`test`). Bridge tests are `bridge/tests/test_<name>.py`; vitest ones are `test/<name>.test.ts`. A module with no `test` is covered only by the core tests (smoke, describe, crate, scene).

### bridge/blendworks_bridge/ (59)

- `analytic_paths`: Exact circle, arc and helix paths for sweeps, with segment counts from a chord tolerance. | fn: path_fields unit_axis + | test: lathe loft +3
- `builder`: Shared finishing step for shape builders. | fn: finish_shape | test: lathe loft +3
- `chain`: Geometry of roller chain parts: plates, rollers, pins and the wheel path. | fn: ChainSizes stadium + | test: outline_solids roller_chain
- `cleaning`: Mesh cleaning maths: sliver triangles, altitudes and collinear vertex removal. | fn: triangle_table triangle_altitudes + | test: clean_mesh
- `copies`: Linked and realized copies of objects with unique child names. | fn: child_name require_free_names + | test: instances scatter +1
- `cutmarks`: Marks the edges of a cut so later steps can find the engraved or booleaned faces. | fn: mark_cutter unmark + | test: clean_mesh engrave +1
- `cutters`: Cutter geometry for booleans: folded loops, crossings and triangulation. | fn: crossing folded_loop + | test: early_counts engrave_cutters
- `edge_order`: Canonical order of mesh edges so results do not depend on Blender's edge numbering. | fn: read write + | test: edge_order
- `engraving`: Engraving engine: samples the surface, chooses a solver and applies the cutter. | fn: UvSampler sampler_for + | test: engrave engrave_overlap +1
- `extrusion`: Extrusion maths for outlines: loops, insets, caps and level tables. | fn: level_table inset_loops + | test: outline_solids roller_chain
- `flatfill`: Flat polygon fill: dissolving flat faces and constrained Delaunay filling. | fn: area_vector dissolve_flat + | test: clean_mesh engrave +1
- `gears`: Gear and sprocket outlines: involute flanks, tooth angles and seats. | fn: involute polar + | test: outline_solids roller_chain
- `glyph_data`: Data table of symbol outlines used by engraving. | test: engrave
- `glyphs`: Glyph outlines from fonts and symbols: Bezier flattening and curve loops. | fn: symbol_names symbol_loops + | test: engrave
- `instancing`: Placement frames for instances along paths, edge chains, circles and points. | fn: frame_matrix normal_matrix + | test: instances scatter +1
- `lofting`: Loft maths: section matching, travel direction and ring skinning. | fn: raise_count section_matrix + | test: lathe loft +3
- `mesh_attributes`: Mesh attributes in world space: normals, slopes, curvature and surface corners. | fn: world_arrays polygon_vertex_index + | test: mesh_data mesh_edit
- `modifier_growth`: Lower bounds on the vertex counts of the modifiers that multiply a mesh, known before Blender evaluates them. | fn: InputShape input_shape + | test: early_counts
- `modifier_specs`: Field specs and unit conversion for modifier settings. | fn: Field upper + | test: modifier_kit modifiers
- `normals`: Hardened loop normals for sharp edges. | fn: hardened_loop_normals | test: mesh_edit selection_kit
- `outlines`: 2D outline helpers: winding, repeated points, circle points and offset loops. | fn: signed_area counter_clockwise + | test: engrave
- `paths`: 3D path helpers: cleaning, lengths, turn angles and corner fillets. | fn: vectors clean_path + | test: lathe loft +3
- `phyllotaxis`: Phyllotaxis layout on a disc: sites, divergence and age curves. | fn: Site Layout + | test: phyllotaxis phyllotaxis-example
- `phyllotaxis_surface`: Phyllotaxis on cylinders, cones, spheres and surfaces of revolution. | fn: uniform_scale rigid_world + | test: phyllotaxis phyllotaxis-example
- `poisson`: Poisson disc spacing: disk grid, overlap tests and thinning. | fn: DiskGrid overlaps + | test: instances scatter +1
- `profiles`: Profile schemas and presets (circle, rectangle) for sweeps. | fn: profile_fields rounded_rectangle + | test: shell_surface
- `prop_build`: Turns a prop plan into objects: parts under one root at the base centre, joints cut, wear weights and one UV atlas of near | fn: Part Joint + | test: prop_checks prop_materials
- `prop_checks`: Measurements of a built prop: rounded edges, joints that touch without interpenetrating, connected parts and even texel density. | fn: world_mesh Solid + | test: prop_checks
- `prop_containers`: Bottle and jar plans: hollow glass turned from wall profiles sized to their capacity, threaded neck finishes and screw closures. | fn: frustum_volume shoulder_curve + | test: prop_containers
- `prop_containers_more`: Crate and bucket plans: slats nailed to solid ends, and a galvanised pail with riveted ears, a wire bail and a grip. | fn: nail crate + | test: prop_checks prop_containers +5
- `prop_families`: The planner of every prop family and type. | test: prop_checks prop_containers +5
- `prop_furniture`: Chair and table plans: legs, rails tenoned into the legs, seats and tops dowelled to the rails. | fn: leg rail_dowels + | test: prop_furniture
- `prop_furniture_more`: Stool and shelf plans: legs through-tenoned and wedged into a round seat, and a carcass of boards on dowels or housings. | fn: stool_leg_profile stool + | test: prop_checks prop_containers +5
- `prop_joinery`: Joinery parts shared by the furniture families: legs, rails with tenons, dowels and wear zones. | fn: smoothstep near_floor + | test: prop_checks prop_containers +5
- `prop_materials`: Default materials of prop parts from the presets: wood species by colour, product materials, and per-part wear layers. | fn: lab_to_linear wood_params + | test: prop_materials
- `prop_shapes`: Mesh builders of prop parts with rounded edges: filleted outlines and profiles, boards, turned parts, bars and lofts. | fn: arc_steps fillet_corner + | test: prop_checks
- `prop_spec`: The judge spec a built prop must pass: its size from the family ranges, origin at the base, closed parts, a triangle budget and UVs. | fn: size_range asset_spec | test: prop_checks prop_containers +5
- `prop_standards`: Cited default dimensions, stated ranges and style choices of the prop families, in metres, degrees and litres. | fn: family_of ranges_of | test: prop_tools prop_variants
- `prop_threads`: Screw threads of neck finishes and closures: right-hand helical ridges sunk in the wall with rounded ends. | fn: finish_sizes thread_profile + | test: prop_variants
- `prop_tools`: Hammer plans: a forged steel head sized to its mass, hung on an oval wooden handle through its eye and wedged. | fn: poll ball + | test: prop_tools
- `prop_tools_more`: Screwdriver and wrench plans: a blade with an ISO tip driven into a turned handle, and a spanner forged in one piece. | fn: flute handle_profile + | test: prop_tools
- `prop_variants`: Seeded variants of a prop family: styles and dimensions drawn inside the cited ranges, with overrides. | fn: Variant chosen_styles + | test: prop_variants
- `revolve`: Lathe maths: profile cleaning, axis splitting, rings and caps. | fn: clean_profile split_axis + | test: lathe loft +3
- `scatter_frames`: Scatter instance frames: axes, tilt and instance matrices. | fn: axis_directions reference_frame + | test: scatter scatter_clearance +2
- `scatter_masks`: Scatter masks: slope, height and ramp masks over a surface. | fn: chosen_masks inside + | test: scatter scatter_clearance +2
- `scatter_plan`: Scatter planning: dart count, size checks and the resulting plan. | fn: ScatterPlan mean_square_size + | test: scatter scatter_clearance +2
- `scatter_sizes`: Scatter size distributions: power law, lognormal and histograms. | fn: power_sizes lognormal_sizes + | test: scatter scatter_clearance +2
- `scatter_surface`: The surface scatter reads: triangles, corner normals and weights. | fn: Surface corner_normals + | test: scatter scatter_clearance +2
- `shading`: Smooth and flat shading with hard corners. | fn: hard_corners apply_shading | test: lathe loft +3
- `shell`: Shell builder: spiral rings, hardening and shell mesh data. | fn: build_spiral harden_ring + | test: shell shell_surface +2
- `shell_profile`: Shell generating curve profiles. | fn: smoothstep Profile + | test: shell shell_surface +2
- `shell_rings`: Shell spiral rings. | fn: Spiral | test: shell shell_surface +2
- `shell_wall`: Shell wall thickness: probes, measured walls and cavity start. | fn: vertex_normals surface_tree + | test: shell_wall shells-example
- `skin`: Skinning of ring sections into a surface with caps and planar UVs. | fn: ring_distances mean_gap + | test: lathe loft +3
- `slivers`: Sliver detection: triangle shapes, UV aspects and link conditions. | fn: Limits loop_triangles + | test: clean_mesh engrave +1
- `surfaces`: Engraving surfaces: plane, face region, cylinder, ring and path. | fn: default_up plane_frame + | test: early_counts engrave_cutters
- `sweeping`: Sweep maths: rotation-minimising frames, miters and rings along a path. | fn: initial_normal orthogonal + | test: sweep
- `textlayout`: Text layout: splitting runs and placing glyph loops. | fn: split_runs run_loops + | test: engrave engrave_cutters
- `topology`: Mesh topology reports: manifold check, Euler characteristic and problems. | fn: manifold_report euler_characteristic + | test: clean_mesh tree_mesh

### bridge/blendworks_bridge/commands/ (19)

- `clean`: The clean_mesh command: repairs a mesh after booleans (welds, degenerate faces, slivers, normals). | fn: clean_object | cmd: clean_mesh | test: clean_mesh
- `engrave`: The engrave command: cuts or embosses text and symbols along a plane, cylinder, ring or curve. | fn: surface_properties ring_schema + | cmd: engrave | test: engrave engrave_cutters +3
- `geometry`: Commands that build geometry from data: mesh_from_data, curve_from_points and text_object. | fn: with_placement read_data_file + | cmd: mesh_from_data curve_from_points text_object | test: geometry
- `hierarchy`: Scene structure commands: add_empty and collection create, link and unlink. | fn: scene_collections get_collection + | cmd: add_empty collection_create collection_link collection_unlink | test: hierarchy
- `lods`: The generate_lods command: LOD copies of a mesh by decimation that keeps UVs and borders. | fn: core rounded_level + | cmd: generate_lods | test: lods package_math
- `mesh_edit`: Mesh edit commands: extrude, inset, bevel, subdivide, shading, normals and merge by distance. | fn: with_faces world_scale + | cmd: extrude inset bevel subdivide shade_smooth shade_flat recalc_normals merge_by_distance | test: mesh_edit
- `mesh_query`: The mesh_query and transform_selection commands: find faces and move the selected faces. | fn: selection_fields material_name + | cmd: mesh_query transform_selection | test: mesh_edit selection_kit
- `modifiers`: Modifier commands: add_modifier, apply_modifier, boolean, mirror, array, solidify and decimate. | fn: finish_modifier evaluated_counts + | cmd: apply_modifier boolean mirror array solidify decimate add_modifier | test: modifiers
- `objects`: Object commands: add_primitive, duplicate, join, rename and parent. | fn: unique_name plan_add_primitive + | cmd: add_primitive duplicate join rename parent | test: objects
- `placement`: Placement commands: instances (linked copies along points, paths and circles) and rivet_line. | fn: age_curve placements_from + | cmd: instances rivet_line | test: phyllotaxis
- `prop_family`: The prop_family command: a complete, correctly sized and joined object from a family, a type and a seed. | fn: dimension_fields style_fields + | cmd: prop_family | test: prop_checks prop_containers +5
- `remesh`: The remesh command: rebuilds a mesh as one clean surface of even voxels. | fn: surface_area shell_count + | cmd: remesh | test: remesh_blob rocks-example
- `roller_chain`: The roller_chain command: a roller chain with alternating inner and outer links. | cmd: roller_chain | test: roller_chain early_counts
- `scales`: The engrave_scale command: the tick marks of a dial cut or embossed in one boolean. | fn: class_schema scale_surface + | cmd: engrave_scale | test: scales early_counts
- `scatter`: The scatter command: copies of meshes over a surface with Poisson-disc spacing. | fn: range_pair sources_from + | cmd: scatter | test: scatter scatter_clearance +2
- `shapes`: Shape commands: lathe, sweep and loft build meshes from profiles and paths. | fn: with_shape_fields sweep_path + | cmd: lathe sweep loft | test: lathe loft +3
- `shell`: The shell command: a closed Raup shell grown from a generating curve along a spiral. | cmd: shell | test: shell shell_surface +2
- `solids`: Solid commands: extrude_outline, gear and sprocket. | fn: shape_fields bore_loop + | cmd: extrude_outline gear sprocket | test: outline_solids roller_chain
- `transforms`: Transform commands: transform, apply_transform and set_origin. | fn: editable_data_object bake | cmd: transform apply_transform set_origin | test: objects

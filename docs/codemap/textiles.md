# Code map: Textiles

cloth solver (stretch, bending, contact, self-contact, settling), patterns, fabric items, drape tester, fabric data and the fabric material with weave and age. Part of [the code map index](../CODEMAP.md).

One line per module: its docstring, its first public names (`fn`, `+` means more), the commands it registers (`cmd`) and its tests (`test`). Bridge tests are `bridge/tests/test_<name>.py`; vitest ones are `test/<name>.test.ts`. A module with no `test` is covered only by the core tests (smoke, describe, crate, scene).

### bridge/blendworks_bridge/ (15)

- `cloth_bending`: Quadratic bending of nearly inextensible cloth: the cotangent Laplacian of the rest pattern, constant over the run. | fn: scatter cot + | test: cloth cloth_contact +2
- `cloth_constraints`: Stretch and shear of cloth as compliant distance constraints (XPBD), solved colour by colour without conflicts. | fn: colour_edges Distances | test: cloth cloth_contact +2
- `cloth_contact`: Cloth contact with collision meshes and analytic shapes: cached contact planes, a thickness offset and friction. | fn: push_out Carried + | test: cloth_contact
- `cloth_finish`: Settled cloth as a Blender mesh: thickness with doubled-over hems, a closed shell, UVs along the weave and for baking. | fn: vertex_normals boundary_edges + | test: cloth cloth_items
- `cloth_hanging`: Fabric items that hang or lie: curtains gathered on a rod, a rug with curling corners, a throw over a chair back or rail. | fn: band curtain + | test: cloth_drape cloth_items
- `cloth_items`: Fabric items built on the cloth solver: a tablecloth over a table and a filled cushion, at common product sizes. | fn: table_top tablecloth_product + | test: cloth_items
- `cloth_measure`: Measurements of settled cloth: the drape coefficient and fold count of a circular sample (ISO 9073-9, BS 5058). | fn: shadow_profile shadow_area + | test: cloth cloth_contact +2
- `cloth_mesh`: Cloth patterns: flat quad grids cut as rectangles, discs and sewn pillows, with their rest shape, UVs and groups. | fn: Pattern steps + | test: cloth cloth_contact +2
- `cloth_parts`: Collision parts for cloth: one BVH tree per collider mesh, so faces hidden inside overlapping parts never pass for surface. | fn: world_parts signed + | test: cloth_contact
- `cloth_run`: Settling a cloth in the scene and turning it into a mesh object: colliders, the run, the finished mesh and its report. | fn: placement placed + | test: cloth cloth_contact +2
- `cloth_samples`: The drape tester as a simulation: a 300 mm disc of fabric clamped on a 180 mm support disc, settled and measured. | fn: drape_sample | test: cloth cloth_contact +2
- `cloth_self`: Self-collision of cloth: vertices of layers that meet are kept a radius apart, found through a spatial hash. | fn: cell_keys expand + | test: cloth cloth_contact +2
- `cloth_solver`: Cloth solver: small-step XPBD stretch and shear, explicit quadratic bending, pressure, pins, contact and settling. | fn: Settings Cloth + | test: cloth cloth_contact +2
- `cloth_window`: Hanging rules for curtains at a wall: the rod's bracket projection clears sills and frames, and the drop ends at the sill, below it or at the floor. | fn: wall_face protrusion + | test: cloth_drape
- `fabric_data`: Measured fabric properties: areal weight, KES-F bending, shear and tensile values, thickness, weave and drape ranges. | fn: entry bending_si + | test: cloth_drape

### bridge/blendworks_bridge/commands/ (1)

- `cloth`: The cloth_drape and cloth_item commands: settle cloth over collision objects and build fabric items as meshes. | fn: check_spacing check_size + | cmd: cloth_drape cloth_item drape_test | test: cloth cloth_contact +2

from ...core.limit_base import MEMORY, PHYSICAL, PROTOCOL, TIME, limit

NAME_CHARACTERS = limit("cad_name_characters", 40, "characters", PROTOCOL, "A build name prefixes every part's object name, and Blender object names hold at most 63 bytes.")
SOURCE_CHARACTERS = limit("cad_source_characters", 200_000, "characters", PROTOCOL, "CadQuery source passed inline in one call; longer models go in a workspace .py file.")
LEAST_RUN_SECONDS = limit("cad_run_seconds_min", 5.0, "s", TIME, "Loading CadQuery and OpenCascade alone takes a few seconds.")
MOST_RUN_SECONDS = limit("cad_run_seconds", 240.0, "s", TIME, "Seconds one model may run in the CAD process before it is stopped; the command's own timeout stays above it.")
DEFAULT_RUN_SECONDS = 90.0
LEAST_MEMORY_MB = limit("cad_memory_mb_min", 512, "MB", MEMORY, "OpenCascade with CadQuery loaded holds a few hundred megabytes before any model.")
MOST_MEMORY_MB = limit("cad_memory_mb", 8192, "MB", MEMORY, "Memory one CAD process may take, so a runaway model cannot starve Blender.")
DEFAULT_MEMORY_MB = 3072
MOST_PARTS = limit("cad_parts", 400, "parts", PROTOCOL, "Parts one model may make; each becomes its own object and joins the pairwise check.")
MOST_TRIANGLES = limit("cad_triangles", 3_000_000, "triangles", MEMORY, "Triangles of all parts' meshes together.")
COARSEST_TOLERANCE = limit("cad_tolerance", 0.005, "m", PHYSICAL, "Largest distance between a part's mesh and its exact surface; coarser meshes read as faceted.")
FINEST_TOLERANCE = limit("cad_tolerance_min", 0.00005, "m", PHYSICAL, "Finer meshes than 0.05 mm add triangles nobody sees.")
DEFAULT_TOLERANCE = 0.0005
MOST_MASS_KG = limit("cad_mass_kg", 1_000_000.0, "kg", PHYSICAL, "Largest expected mass a build may state: a heavy machine, not a building.")
RELATIVE_TOLERANCE = 0.002
ANGULAR_TOLERANCE = 0.25
OUTPUT_TAIL = 4000
MEASUREMENT_NAME_CHARACTERS = limit("cad_measurement_name_characters", 48, "characters", PROTOCOL, "A measurement name is a key the CAD code types, as short as a part name.")
MOST_MEASUREMENTS = limit("cad_measurements", 16, "records", PROTOCOL, "Photo measurements one build may read as ready-made profiles.")

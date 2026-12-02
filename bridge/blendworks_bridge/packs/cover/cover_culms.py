from .cover_blades import CULM_LEAVES, MAX_BLADE_SEGMENTS, add_culm, add_species_culm, blade_triangles, culm_cost, culm_triangles, species_of
from ..materials.phenology_grass import LEAF_TURNOVER
from .cover_grass_species import GRASS_SPECIES
from .cover_mesh import ElementMesh
from .cover_panicles import SIDE_LEVELS, simple_head_triangles

HEAD_DETAIL_PIXELS = 3.0
CULM_SUFFIX = "_heads"
LEAF_ONLY = 0.0
MATURE_LEVEL = 2.0
CULM_PARAMS = {"blades": 1, "seed_heads": 1.0, "spread": 0.0}


def culm_detail(p, budget):
    for segments in range(MAX_BLADE_SEGMENTS, 0, -1):
        for sides in SIDE_LEVELS:
            if culm_cost(p, segments, sides) <= budget:
                return segments, sides
    return None


def culm_element(p, rng, budget, simple):
    mesh = ElementMesh()
    name = species_of(p)
    if name is None:
        segments = next((count for count in range(MAX_BLADE_SEGMENTS, 0, -1) if culm_triangles(count) <= budget), 1)
        add_culm(mesh, p, rng, segments)
        return mesh, {"blades": 0, "segments": segments, "sides": 0, "seed_heads": 1}
    detail = None if simple else culm_detail(p, budget)
    if detail is None:
        segments = next((count for count in range(MAX_BLADE_SEGMENTS, 0, -1) if simple_culm_cost(count) <= budget), 1)
        add_species_culm(mesh, p, rng, segments, name, simple=True)
        return mesh, {"blades": 0, "segments": segments, "sides": 0, "seed_heads": 1}
    segments, sides = detail
    add_species_culm(mesh, p, rng, segments, name, sides)
    return mesh, {"blades": 0, "segments": segments, "sides": sides, "seed_heads": 1}


def simple_culm_cost(segments):
    return (1 + CULM_LEAVES["count"]) * blade_triangles(segments, False) + simple_head_triangles()


def flowering(population):
    params = population["params"]
    return population["element"] == "grass" and bool(params.get("species")) and params.get("seed_heads", 0.0) > 0.0 and population["form"] != "cards"


def maturity_as_density(response):
    return dict(response, affects="density")


def culm_population(population, patch_index):
    params = population["params"]
    responses = [response for response in population.get("responses", []) if response["affects"] == "density"]
    maturing = [maturity_as_density(response) for response in population.get("responses", []) if response["affects"] == "maturity"]
    level = MATURE_LEVEL if maturing else 1.0
    culm = dict(population, name=population["name"] + CULM_SUFFIX, element="culm", form="auto", responses=responses + maturing, patch_index=patch_index,
                density=population["density"] * params["blades"] / LEAF_TURNOVER["live_leaves"] * params["seed_heads"] * level, params=dict(params, **CULM_PARAMS))
    culm["given_params"] = sorted(set(population.get("given_params", [])) | set(CULM_PARAMS))
    return culm


def leaf_clumps(population):
    return dict(population, params=dict(population["params"], seed_heads=LEAF_ONLY))


def with_culms(populations):
    found = []
    for population in populations:
        if not flowering(population):
            found.append(population)
            continue
        found.append(leaf_clumps(population))
        found.append(culm_population(population, len(found) - 1))
    return found


def smallest_spikelet(params):
    return min(GRASS_SPECIES[name]["spikelet"] for name in params["species"])


def head_card_distance(population, cameras, distance_for_pixels):
    if population["element"] != "culm" or not cameras:
        return population
    size = smallest_spikelet(population["params"])
    reach = max(distance_for_pixels(camera, size, HEAD_DETAIL_PIXELS) for camera in cameras)
    return dict(population, card_distance=reach)

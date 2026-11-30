import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.packs.textiles import fabric_data


def test_every_fabric_drapes_inside_its_measured_range(bridge):
    """The simulated drape tester gives each fabric a drape coefficient inside the range published for it."""
    measured = {}
    for fabric in fabric_data.NAMES:
        result = bridge.ok("drape_test", fabric=fabric, time_limit=600.0)
        measured[fabric] = (result["drape_coefficient"], result["measured_range"], result["folds"])
        assert result["energy"] < result["energy_threshold"], result
    outside = {name: value for name, value in measured.items() if not value[1][0] <= value[0] <= value[1][1]}
    assert not outside, (outside, measured)


def test_swapping_silk_for_denim_stiffens_the_drape_into_fewer_larger_folds(bridge):
    silk = bridge.ok("drape_test", fabric="silk", time_limit=600.0)
    denim = bridge.ok("drape_test", fabric="denim", time_limit=600.0)
    assert denim["drape_coefficient"] > silk["drape_coefficient"] + 0.2, (silk, denim)
    assert denim["folds"] < silk["folds"], (silk["folds"], denim["folds"])
    assert denim["bending_length_mm"] > silk["bending_length_mm"]


def test_the_drape_coefficient_follows_bending_length(bridge):
    """Across all fabrics, a longer Peirce bending length gives a larger drape coefficient (Cusick 1968)."""
    pairs = sorted((fabric_data.bending_length(name), bridge.ok("drape_test", fabric=name, spacing=0.01)["drape_coefficient"])
                   for name in ("silk", "cotton", "linen", "denim"))
    coefficients = [value for _, value in pairs]
    assert coefficients == sorted(coefficients), pairs


def test_every_fabric_value_names_a_source(bridge):
    """The measured values carry their sources as data: each mechanical and optical field of every fabric maps to a
    listed reference."""
    from blendworks_bridge.packs.textiles import cloth_hanging, cloth_window
    from blendworks_bridge.packs.materials import material_fabric
    assert cloth_window.SOURCE in fabric_data.SOURCES
    assert set(material_fabric.LOOKS) == set(fabric_data.FABRICS)
    for name, look in material_fabric.LOOKS.items():
        for field, source in material_fabric.LOOK_SOURCES.items():
            assert field in look and source in fabric_data.SOURCES, (name, field, source)
    for name, entry in fabric_data.FABRICS.items():
        for field, source in fabric_data.FABRIC_SOURCES.items():
            assert field in entry and source in fabric_data.SOURCES, (name, field, source)
    assert all(key in fabric_data.SOURCES for key in (cloth_hanging.RUG_SOURCE, cloth_hanging.RUG_BENDING_SOURCE, cloth_hanging.SIZE_SOURCE))


run(globals())

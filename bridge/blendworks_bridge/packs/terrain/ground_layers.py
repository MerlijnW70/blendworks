"""The ground as named layers: bedrock with soil, talus and sediment on it, and the flow over it, kept apart so materials, cover and scatter read what the processes made."""

from dataclasses import dataclass, field

import numpy

from ...core.mesh_attributes import write_float_attribute

LAYER_ATTRIBUTES = {
    "bedrock": "bedrock_height",
    "soil": "soil_depth",
    "talus": "talus_depth",
    "sediment": "sediment_depth",
    "flow_area": "drainage_area",
}


@dataclass
class GroundLayers:
    bedrock: numpy.ndarray
    soil: numpy.ndarray = None
    talus: numpy.ndarray = None
    sediment: numpy.ndarray = None
    flow_area: numpy.ndarray = None
    flow_direction: numpy.ndarray = None
    extra: dict = field(default_factory=dict)

    def __post_init__(self):
        zeros = numpy.zeros_like(self.bedrock)
        for name in ("soil", "talus", "sediment", "flow_area"):
            if getattr(self, name) is None:
                setattr(self, name, zeros.copy())

    def height(self):
        return self.bedrock + self.soil + self.talus + self.sediment

    def grids(self):
        found = {name: getattr(self, name) for name in LAYER_ATTRIBUTES}
        found.update(self.extra)
        return found

    def write(self, mesh, block):
        for name, attribute in LAYER_ATTRIBUTES.items():
            write_float_attribute(mesh, attribute, getattr(self, name)[block].ravel())
        for name, values in self.extra.items():
            write_float_attribute(mesh, name, values[block].ravel())

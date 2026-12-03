from ...core.limit_base import PROTOCOL, limit

MATERIAL_LAYERS = limit("material_layers", 64, "layers", PROTOCOL,
                        "Layers material_layer keeps on one material for remove and replace; each is replayed on every change, and 64 is far past any real stack of wear.")

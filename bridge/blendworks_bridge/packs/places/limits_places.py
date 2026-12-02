from ...core.limit_base import PHYSICAL, PROTOCOL, limit

MAX_PLACE_ELEMENTS = limit("place_elements", 48, "elements", PROTOCOL, "A place plan names what must be in the place; four dozen elements already describe a full scene.")
MAX_PLACE_VIEWS = limit("place_views", 8, "views", PROTOCOL, "Each view is a camera the composer stands; eight cover every view rule several times.")
PHRASE_LENGTH = limit("phrase_length", 120, "characters", PROTOCOL, "An element is a short phrase such as 'reeds along the shore'.")
MAX_PLACE_EXTENT = limit("place_extent", 1000.0, "m", PHYSICAL, "The composer builds the near land at full detail; distant land carries it to the horizon.")
LEAST_PLACE_EXTENT = limit("least_place_extent", 60.0, "m", PHYSICAL, "Below 60 m a landscape holds no water body with a shore and the trees around it.")
MAX_ELEMENT_COUNT = limit("place_element_count", 64, "copies", PROTOCOL, "Counted elements such as chairs or boulders; more are cover, not single elements.")

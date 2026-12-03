from ..render import studio_settings
from . import studio_room

studio_settings.register("room", studio_room.room_set, studio_room.PARTS)

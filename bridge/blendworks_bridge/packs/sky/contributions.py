"""Sky contributions to the core: atmosphere haze domains stay out of default exports."""

from ...core import hooks
from .atmosphere_haze import is_domain

hooks.EXPORT_SKIPS.add(10, is_domain)

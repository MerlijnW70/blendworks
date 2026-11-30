"""The planner of every prop family and type."""

from .prop_containers import bottle, jar
from .prop_containers_more import bucket, crate
from .prop_furniture import chair, table
from .prop_furniture_more import shelf, stool
from .prop_tools import hammer
from .prop_tools_more import screwdriver, wrench

PLANNERS = {
    "furniture/chair": chair,
    "furniture/table": table,
    "furniture/stool": stool,
    "furniture/shelf": shelf,
    "container/bottle": bottle,
    "container/jar": jar,
    "container/crate": crate,
    "container/bucket": bucket,
    "tool/hammer": hammer,
    "tool/screwdriver": screwdriver,
    "tool/wrench": wrench,
}

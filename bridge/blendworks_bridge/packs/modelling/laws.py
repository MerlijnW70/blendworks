from .refusals import TOPOLOGY, refusal
from .mesh_laws import mesh_laws

SOLID = "solid"
SURFACE = "surface"
CARDS = "cards"
POINTS = "points"
FORMS = (SOLID, SURFACE, CARDS, POINTS)
FORM_PROPERTY = "blendworks_form"


class Law:
    def __init__(self, name, forms, measure, rule, hint):
        self.name = name
        self.forms = forms
        self.measure = measure
        self.rule = rule
        self.hint = hint


LAWS = (
    Law("finite", FORMS, lambda report: report["nonfinite"], "every vertex has finite coordinates",
        "a size, angle or scale reached infinity or NaN; give finite values"),
    Law("valid_faces", FORMS, lambda report: report["bad_faces"], "every face has distinct vertices that exist",
        "merge by distance or rebuild the faces from distinct vertices"),
    Law("non_degenerate", (SOLID, SURFACE, CARDS), lambda report: report["degenerate_faces"], "every face has an area above 1e-12 m²",
        "a size or count leaves faces with no area; make the part larger, use fewer segments, or run clean_mesh"),
    Law("manifold", (SOLID, SURFACE), lambda report: report["overshared_edges"], "no edge is shared by more than two faces",
        "faces meet three or more on one edge; separate the parts or rebuild them as one closed solid"),
    Law("closed", (SOLID,), lambda report: report["open_edges"], "a solid has no open edges",
        "the cut or edit left a hole; change the size so cutters overlap fully, or declare the part a surface"),
    Law("oriented", (SOLID,), lambda report: report["flipped_edges"], "faces on each edge wind the same way",
        "some faces point inward; run recalc_normals or rebuild the part"),
    Law("euler", (SOLID,), lambda report: report["euler"] % 2, "a closed solid has an even Euler characteristic",
        "the solid is not a proper closed surface; rebuild it"),
    Law("positive_volume", (SOLID,), lambda report: 0 if report["volume"] > 0.0 else 1, "a solid encloses a positive volume",
        "the solid is inside out or flat; recalc_normals, or give it thickness"),
)
LAW_NAMES = tuple(law.name for law in LAWS)
ADVISORY = ("non_degenerate",)


def inferred_form(report):
    if report["faces"] == 0:
        return POINTS
    if report["open_edges"] == 0 and report["overshared_edges"] == 0 and report["flipped_edges"] == 0:
        return SOLID
    if report["overshared_edges"] == 0:
        return SURFACE
    return CARDS


def declared_form(obj):
    value = obj.get(FORM_PROPERTY) if hasattr(obj, "get") else None
    return value if value in FORMS else None


def declare(obj, form):
    if form not in FORMS:
        raise ValueError(f"form must be one of {', '.join(FORMS)}")
    obj[FORM_PROPERTY] = form


def measured(report, form):
    return {law.name: law.measure(report) for law in LAWS if form in law.forms}


def broken_laws(report, form, before=None):
    now = measured(report, form)
    if before is None:
        return [name for name, count in now.items() if count > 0]
    then = measured(before["report"], form) if before.get("report") is not None else {}
    return [name for name, count in now.items() if count > then.get(name, 0)]


class Entry:
    def __init__(self, digest, geometry, report, form):
        self.digest = digest
        self.geometry = geometry
        self.report = report
        self.form = form

    def as_before(self):
        return {"report": self.report, "form": self.form}


def law_of(name):
    return next(law for law in LAWS if law.name == name)


def topology_refusal(command, obj_name, form, report, broken):
    law = law_of(broken[0])
    got = {name: law_of(name).measure(report) for name in broken}
    return refusal(TOPOLOGY, f"{command} was rolled back: {obj_name} ({form}) breaks {', '.join(broken)}: {law.rule}", at=obj_name,
                   got=got, required={name: law_of(name).rule for name in broken},
                   hint=f"{command} left {obj_name} breaking {', '.join(broken)}, so nothing changed; {law.hint}")


def law_warning(obj_name, form, report, broken):
    return {"code": "topology", "at": obj_name, "got": {name: law_of(name).measure(report) for name in broken}, "required": {name: law_of(name).rule for name in broken},
            "hint": f"{obj_name} was made as a {form} that breaks {', '.join(broken)}; {law_of(broken[0]).hint}"}


def checked_entry(command, obj, digest, geometry, before, reforms):
    report = mesh_laws(obj.data)
    declared = declared_form(obj)
    form = declared or (before.form if before is not None and not reforms else inferred_form(report))
    broken = broken_laws(report, form, before.as_before() if before is not None and before.form == form else None)
    binding = broken if declared is not None else [name for name in broken if name not in ADVISORY] if before is not None else []
    if binding:
        raise topology_refusal(command, obj.name, form, report, binding)
    return Entry(digest, geometry, report, form), law_warning(obj.name, form, report, broken) if broken else None


def summary(entry):
    report = entry.report
    return {"form": entry.form, "closed": report["open_edges"] == 0 and report["flipped_edges"] == 0 and report["faces"] > 0,
            "manifold": report["overshared_edges"] == 0, "euler": report["euler"], "components": report["components"],
            "degenerate_faces": report["degenerate_faces"], "volume": round(report["volume"], 9)}

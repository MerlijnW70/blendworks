"""External files of loaded data: every image, library or other file path outside the workspace is cut loose and reported."""

import os

import bpy

from ..errors import forbidden

REMOVED_KINDS = {
    bpy.types.Sound: "sounds",
    bpy.types.MovieClip: "movieclips",
    bpy.types.Volume: "volumes",
    bpy.types.CacheFile: "cache_files",
    bpy.types.VectorFont: "fonts",
}
PATH_SUBTYPES = ("FILE_PATH", "DIR_PATH")
MAX_DEPTH = 4
BUILTIN_FONT = "<builtin>"


def resolved(path, library=None):
    return os.path.realpath(bpy.path.abspath(path, library=library))


def outside_paths(workspace, block, paths):
    library = getattr(block, "library", None)
    found = (resolved(path, library) for path in paths if path and path != BUILTIN_FONT)
    return sorted(path for path in found if not workspace.contains(path))


def existing_blocks():
    return {block.as_pointer() for block in bpy.data.file_path_map(include_libraries=True)}


def external_map(workspace, known=frozenset()):
    found = []
    for block, paths in bpy.data.file_path_map(include_libraries=True).items():
        if block.as_pointer() in known:
            continue
        far = outside_paths(workspace, block, paths)
        if far:
            found.append((block, far))
    return found


def packed(block):
    return bool(getattr(block, "packed_files", None)) or getattr(block, "packed_file", None) is not None


def entry(kind, name, path, action):
    return {"kind": kind, "name": name, "path": path, "action": action}


def placeholder(image):
    image.buffers_free()
    image.source = "GENERATED"
    image.filepath_raw = ""


def own_data(value):
    if not isinstance(value, bpy.types.bpy_struct):
        return False
    return not isinstance(value, bpy.types.ID) or value.is_embedded_data


def path_properties(struct, depth=0, seen=None):
    seen = set() if seen is None else seen
    if struct is None or depth > MAX_DEPTH or struct.as_pointer() in seen:
        return
    seen.add(struct.as_pointer())
    for prop in struct.bl_rna.properties:
        if prop.identifier == "rna_type":
            continue
        if prop.type == "STRING" and prop.subtype in PATH_SUBTYPES and not prop.is_readonly:
            yield struct, prop.identifier
        elif prop.type == "POINTER":
            value = getattr(struct, prop.identifier, None)
            if own_data(value):
                yield from path_properties(value, depth + 1, seen)
        elif prop.type == "COLLECTION":
            for item in getattr(struct, prop.identifier, []):
                if own_data(item):
                    yield from path_properties(item, depth + 1, seen)


def names_flagged(value, flagged):
    target = os.path.normcase(value)
    return any(path == target or path.startswith(target.rstrip(os.sep) + os.sep) for path in flagged)


def clear_nested_paths(block, paths, report):
    flagged = [os.path.normcase(resolved(path, block.library)) for path in paths]
    for struct, name in list(path_properties(block)):
        value = getattr(struct, name)
        if value and names_flagged(resolved(value, block.library), flagged):
            setattr(struct, name, "")
            place = struct.path_from_id() if struct != block else ""
            report.append(entry(type(block).__name__.lower(), f"{block.name}: {place + '.' if place else ''}{name}", value, "cleared"))


def cut_loose(block, paths, report):
    kind = type(block).__name__.lower()
    if isinstance(block, bpy.types.Library):
        report.append(entry("library", block.name, paths[0], "removed"))
        bpy.data.libraries.remove(block)
    elif block.library is not None:
        library = block.library
        report.append(entry("library", library.name, resolved(library.filepath), "removed"))
        bpy.data.libraries.remove(library)
    elif isinstance(block, bpy.types.Image):
        report.append(entry("image", block.name, paths[0], "replaced by a blank image"))
        placeholder(block)
    elif isinstance(block, bpy.types.Text):
        report.append(entry("text", block.name, paths[0], "path cleared, text kept"))
        block.filepath = ""
    elif type(block) in REMOVED_KINDS:
        report.append(entry(kind, block.name, paths[0], "removed"))
        getattr(bpy.data, REMOVED_KINDS[type(block)]).remove(block)
    else:
        clear_nested_paths(block, paths, report)


def missing_file(image):
    return image.source == "FILE" and bool(image.filepath) and not packed(image) and not os.path.exists(resolved(image.filepath, image.library))


def blank_missing_images(known=frozenset()):
    """Images an import created whose file is not there: an importer may re-root an absolute path under the folder it reads,
    so the reference names no file. Each becomes a blank image, as an outside one does, and is reported."""
    report = []
    for image in list(bpy.data.images):
        if image.as_pointer() not in known and missing_file(image):
            report.append(entry("image", image.name, resolved(image.filepath, image.library), "replaced by a blank image"))
            placeholder(image)
    return report


def confine_external_files(workspace, known=frozenset()):
    report = []
    for block, paths in external_map(workspace, known):
        try:
            if packed(block):
                continue
            cut_loose(block, paths, report)
        except ReferenceError:
            continue
    for block, paths in external_map(workspace, known):
        if not packed(block) and not isinstance(block, bpy.types.Scene):
            report.append(entry(type(block).__name__.lower(), block.name, paths[0], "removed"))
            bpy.data.batch_remove([block])
    left = [(block, paths) for block, paths in external_map(workspace, known) if not packed(block)]
    if left:
        names = ", ".join(f"{block.name} ({paths[0]})" for block, paths in left[:5])
        raise forbidden(f"the file still refers to files outside the workspace: {names}")
    return report

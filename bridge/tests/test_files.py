import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
from io_scene_gltf2.io.com.path import uri_to_path

from autosave_helpers import write_gltf
from harness import close, run, skip_on_ci

from blendworks_bridge.commands.files import gltf_uri_path

OUTSIDE_PATHS = ["../escape.glb", "sub/../../escape.glb", "/tmp/escape.glb"]
if os.name == "nt":
    OUTSIDE_PATHS += ["..\\escape.glb", "C:/escape.glb", "\\\\server\\share\\escape.glb"]


def box(bridge):
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 0.0, 0.5])


def test_export_writes_each_format(bridge):
    box(bridge)
    for path, file_format in (("out/box.glb", "glb"), ("box.fbx", "fbx"), ("box.obj", "obj")):
        result = bridge.ok("export", path=path)
        assert result["format"] == file_format and result["path"] == path
        assert result["objects"] == ["Box"]
        assert result["bytes"] == os.path.getsize(os.path.join(bridge.workspace, path)) > 0
    with open(os.path.join(bridge.workspace, "out/box.glb"), "rb") as handle:
        assert handle.read(4) == b"glTF"


def test_export_refuses_paths_outside_the_workspace(bridge):
    box(bridge)
    for path in OUTSIDE_PATHS:
        bridge.refuse("export", "forbidden", path=path)
    assert not os.path.exists(os.path.join(os.path.dirname(bridge.workspace), "escape.glb"))


def test_export_refuses_other_formats(bridge):
    box(bridge)
    bridge.refuse("export", "forbidden", path="box.exe")
    bridge.refuse("export", "bad_args", path="box.obj", format="glb")
    bridge.refuse("export", "bad_args", path="box.stl", format="stl")
    bridge.ok("new_scene")
    bridge.refuse("export", "bad_args", path="empty.glb")


def test_save_blend_writes_a_copy(bridge):
    box(bridge)
    result = bridge.ok("save_blend", path="scene.blend")
    assert result["bytes"] > 0 and result["path"] == "scene.blend"
    assert bpy.data.filepath == ""


def test_save_blend_refuses_outside_and_wrong_extension(bridge):
    bridge.refuse("save_blend", "forbidden", path="../scene.blend")
    bridge.refuse("save_blend", "forbidden", path="scene.py")


def test_import_brings_objects_back(bridge):
    box(bridge)
    bridge.ok("export", path="box.glb")
    bridge.ok("export", path="box.obj")
    bridge.ok("export", path="box.fbx")
    for path in ("box.glb", "box.obj", "box.fbx"):
        bridge.ok("new_scene")
        result = bridge.ok("import", path=path)
        assert len(result["objects"]) == 1, (path, result)
        info = bridge.ok("scene_info")
        assert info["totals"]["triangles"] == 12, path
        close(info["bounds"]["min"], [-0.5, -0.5, 0.0])
        close(info["bounds"]["max"], [0.5, 0.5, 1.0])


def test_import_refuses_forbidden_files(bridge):
    for path in OUTSIDE_PATHS:
        bridge.refuse("import", "forbidden", path=path)
    with open(os.path.join(bridge.workspace, "script.py"), "w") as handle:
        handle.write("print('no')\n")
    bridge.refuse("import", "forbidden", path="script.py")
    bridge.refuse("import", "forbidden", path="scene.blend")
    bridge.refuse("import", "not_found", path="missing.glb")


def test_import_refuses_references_outside_the_workspace(bridge):
    document = {"asset": {"version": "2.0"}, "buffers": [{"uri": "../../secret.bin", "byteLength": 4}]}
    with open(os.path.join(bridge.workspace, "evil.gltf"), "w") as handle:
        json.dump(document, handle)
    bridge.refuse("import", "forbidden", path="evil.gltf")
    with open(os.path.join(bridge.workspace, "evil.obj"), "w") as handle:
        handle.write("mtllib ../evil.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    bridge.refuse("import", "forbidden", path="evil.obj")
    with open(os.path.join(bridge.workspace, "inner.mtl"), "w") as handle:
        handle.write("newmtl a\nmap_Kd ../../outside.png\n")
    with open(os.path.join(bridge.workspace, "sly.obj"), "w") as handle:
        handle.write("mtllib inner.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    bridge.refuse("import", "forbidden", path="sly.obj")


def glb_with(document):
    text = json.dumps(document).encode("utf-8")
    text += b" " * (-len(text) % 4)
    return struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text)) + struct.pack("<I4s", len(text), b"JSON") + text


@skip_on_ci("a backslash in a glTF URI separates folders only on Windows, so the encoded cases do not escape on Linux")
def test_import_decodes_gltf_uris_as_the_importer_does(bridge):
    for uri in ("%2E%2E%2F%2E%2E%2Fsecret.bin", "..%2F..%2Fsecret.bin", "%2e%2e/secret.bin", "..%5C..%5Csecret.bin", "sub%2F..%2F..%2Fsecret.bin"):
        document = {"asset": {"version": "2.0"}, "buffers": [{"uri": uri, "byteLength": 4}]}
        with open(os.path.join(bridge.workspace, "encoded.gltf"), "w") as handle:
            json.dump(document, handle)
        message = bridge.refuse("import", "forbidden", path="encoded.gltf")
        assert "outside the workspace" in message, (uri, message)
        with open(os.path.join(bridge.workspace, "encoded.glb"), "wb") as handle:
            handle.write(glb_with(document))
        bridge.refuse("import", "forbidden", path="encoded.glb")
    plain = {"asset": {"version": "2.0"}, "images": [{"uri": "data:x/..%2F..%2Fsecret.png"}], "buffers": [{"uri": "data:,%2F..%2F..%2Fsecret.bin", "byteLength": 1}]}
    with open(os.path.join(bridge.workspace, "data.gltf"), "w") as handle:
        json.dump(plain, handle)
    bridge.refuse("import", "forbidden", path="data.gltf")
    folder = os.path.join(bridge.workspace, "models")
    for uri in ("my%20tri.bin", "..%2Fmodels%2Fmy%20tri.bin", "a%5Cb%2E%2E%2Fc.png", "C:%2Fx.bin", "%2Fetc%2Fpasswd"):
        expected = os.path.join(folder, uri_to_path(uri))
        assert gltf_uri_path(folder, uri) == expected, (uri, gltf_uri_path(folder, uri), expected)


def test_import_keeps_percent_encoded_paths_inside_the_workspace(bridge):
    write_gltf(bridge.workspace, name="my tri")
    path = os.path.join(bridge.workspace, "my tri.gltf")
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    document["buffers"][0]["uri"] = "my%20tri.bin"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle)
    assert bridge.ok("import", path="my tri.gltf")["objects"] == ["my tri"]


run(globals())

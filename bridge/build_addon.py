"""Builds the installable add-on zip from the add-on folder and the bridge package."""

import os
import sys
import zipfile

BRIDGE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(BRIDGE, "addon")
PACKAGE = os.path.join(BRIDGE, "blendworks_bridge")
LOD_CORE = os.path.join(BRIDGE, "package")
NATIVE_DIST = os.path.join(os.path.dirname(BRIDGE), "kernels", "dist")
BINARY_SUFFIXES = (".dll", ".so", ".dylib")
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def addon_files():
    files = []
    for folder, prefix in ((ADDON, ""), (PACKAGE, "blendworks_bridge/"), (LOD_CORE, "package/"), (NATIVE_DIST, "blendworks_bridge/kernels/")):
        if not os.path.isdir(folder):
            continue
        for root, directories, names in os.walk(folder):
            directories[:] = sorted(name for name in directories if name != "__pycache__")
            for name in sorted(names):
                if name.endswith((".pyc", ".pyo")):
                    continue
                path = os.path.join(root, name)
                relative = os.path.relpath(path, folder).replace(os.sep, "/")
                files.append((prefix + relative, path))
    return sorted(files)


def build(output):
    folder = os.path.dirname(os.path.abspath(output))
    os.makedirs(folder, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in addon_files():
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(path, "rb") as handle:
                content = handle.read()
            archive.writestr(info, content if name.endswith(BINARY_SUFFIXES) else content.replace(bytes([13, 10]), bytes([10])))
    return output


def main(argv):
    own = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    if len(own) != 1:
        print("usage: build_addon.py -- <output.zip>", file=sys.stderr)
        raise SystemExit(2)
    output = build(own[0])
    print(f"wrote {output}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv)

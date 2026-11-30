import importlib
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.core import commands, hooks, limit_base

BRIDGE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(commands.__file__))))
NAME = "blendworks_core_alone"


def test_the_core_imports_and_lists_its_commands_with_no_pack_present(bridge):
    parent = tempfile.mkdtemp(prefix="blendworks-core-alone-")
    shutil.copytree(BRIDGE, os.path.join(parent, NAME), ignore=shutil.ignore_patterns("__pycache__", "packs"))
    sys.path.insert(0, parent)
    try:
        core = importlib.import_module(f"{NAME}.core")
        reply = core.Handler(tempfile.mkdtemp(prefix="blendworks-core-alone-work-")).handle({"id": 1, "cmd": "describe", "args": {}})
        assert reply["ok"], reply
        listed = {entry["name"] for entry in reply["result"]["commands"]}
        assert listed == commands.registered_by("blendworks_bridge.core") - {"run_python"}
        loaded = [module for name, module in sys.modules.items() if name.startswith(f"{NAME}.")]
        assert loaded and all(os.sep + "packs" + os.sep not in (getattr(module, "__file__", None) or "") for module in loaded)
        alone = importlib.import_module(f"{NAME}.core.hooks")
        assert [hook.name for hook in alone.HOOKS] == [hook.name for hook in hooks.HOOKS]
        assert all(hook.contributions() == [] for hook in alone.HOOKS)
        keys = {entry["name"] for entry in reply["result"]["limits_table"]}
        assert keys < set(limit_base.LIMITS) and "woodland_stands" not in keys and "path_length" in keys
    finally:
        sys.path.remove(parent)
        for name in [name for name in sys.modules if name == NAME or name.startswith(f"{NAME}.")]:
            del sys.modules[name]
        shutil.rmtree(parent, ignore_errors=True)


run(globals())

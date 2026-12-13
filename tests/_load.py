import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, os.path.join(ROOT, "uae-scanner"))


def load_tool(folder, module):
    """Import a skill tool module by path (tools share the uae_common copy)."""
    import importlib.util
    path = os.path.join(ROOT, folder, module + ".py")
    spec = importlib.util.spec_from_file_location(f"{folder}_{module}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.join(ROOT, folder))
    spec.loader.exec_module(mod)
    return mod

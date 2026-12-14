"""Vercel entrypoint for the bundled Lumière Barber FastAPI app.

The source archive is kept as a normal repository artifact; it is unpacked to
/tmp at cold start because Vercel Functions have a read-only deployment image.
"""
from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "lumiere-source.zip"
APP_ROOT = Path("/tmp/lumiere-barber-runtime")
APP_FILE = APP_ROOT / "application.py"

if not APP_FILE.exists():
    APP_ROOT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(BUNDLE) as archive:
        archive.extractall(APP_ROOT)

sys.path.insert(0, str(APP_ROOT))
spec = importlib.util.spec_from_file_location("lumiere_application", APP_FILE)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load the bundled Lumière application.")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

app = module.app

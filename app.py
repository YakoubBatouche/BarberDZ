"""Vercel entrypoint for the bundled Lumiere Barber FastAPI application."""
from __future__ import annotations

import base64
import importlib.util
import sys
import zipfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARTS_DIR = ROOT / "source-parts"
APP_ROOT = Path("/tmp/lumiere-barber-runtime")
APP_FILE = APP_ROOT / "application.py"

if not APP_FILE.exists():
    encoded_parts = sorted(PARTS_DIR.glob("part*.b64"))
    if not encoded_parts:
        raise RuntimeError("Lumiere source parts are missing from the deployment bundle.")
    encoded = "".join(part.read_text(encoding="ascii").strip() for part in encoded_parts)
    try:
        archive_bytes = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("Lumiere source archive parts are not valid base64.") from exc

    APP_ROOT.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(BytesIO(archive_bytes)) as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise RuntimeError(f"Lumiere source archive failed CRC validation: {bad_member}")
            archive.extractall(APP_ROOT)
    except zipfile.BadZipFile as exc:
        raise RuntimeError("Lumiere source archive is incomplete or invalid.") from exc

if not APP_FILE.is_file():
    raise RuntimeError("Lumiere application.py was not found after source extraction.")

sys.path.insert(0, str(APP_ROOT))
spec = importlib.util.spec_from_file_location("lumiere_application", APP_FILE)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load the bundled Lumiere application.")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

app = module.app

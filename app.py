"""Vercel entrypoint for the bundled Lumiere Barber FastAPI application."""
from __future__ import annotations

import base64
import importlib.util
import logging
import sys
import zipfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARTS_DIR = ROOT / "source-parts"
APP_ROOT = Path("/tmp/lumiere-barber-runtime")
APP_FILE = APP_ROOT / "application.py"
logger = logging.getLogger("lumiere.deploy")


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


def patch_frontend_bundle() -> None:
    """Fix browser module resolution and keep booking UI alive if 3D cannot load."""
    index_file = APP_ROOT / "static" / "index.html"
    if index_file.is_file():
        html = index_file.read_text(encoding="utf-8")
        if 'type="importmap"' not in html:
            import_map = (
                '<script type="importmap">\n'
                '{\n'
                '  "imports": {\n'
                '    "three": "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js"\n'
                '  }\n'
                '}\n'
                '</script>'
            )
            if "</head>" in html:
                html = html.replace("</head>", f"  {import_map}\n</head>", 1)
            else:
                module_marker = '<script type="module"'
                if module_marker in html:
                    html = html.replace(module_marker, f"{import_map}\n{module_marker}", 1)
            index_file.write_text(html, encoding="utf-8")

    app_js_file = APP_ROOT / "static" / "js" / "app.js"
    if not app_js_file.is_file():
        logger.warning("Frontend app.js is missing from the extracted source bundle.")
        return

    js = app_js_file.read_text(encoding="utf-8")
    static_import = "import { Studio3D } from './studio3d.js';\n"
    old_init = """  studio3d = new Studio3D(els.canvas, {
    onChairClick: () => openBookingSheet(),
    onChairHover: (hovered) => {
      els.chairCtaBtn.classList.toggle('is-chair-hovered', hovered);
    },
  });"""
    new_init = """  try {
    const { Studio3D } = await import('./studio3d.js');
    studio3d = new Studio3D(els.canvas, {
      onChairClick: () => openBookingSheet(),
      onChairHover: (hovered) => {
        els.chairCtaBtn.classList.toggle('is-chair-hovered', hovered);
      },
    });
  } catch (error) {
    console.error('Lumiere 3D scene failed to load; keeping the booking interface available.', error);
    if (els.canvas) els.canvas.style.display = 'none';
    document.querySelector('.studio-stage')?.classList.add('studio-stage-fallback');
  }"""

    if static_import in js and old_init in js:
        js = js.replace(static_import, "", 1)
        js = js.replace(old_init, new_init, 1)
        app_js_file.write_text(js, encoding="utf-8")
        logger.info("Applied browser-safe Three.js loading and booking UI fallback.")
    elif "await import('./studio3d.js')" in js:
        logger.info("Browser-safe Three.js loading is already applied.")
    else:
        logger.warning("Could not match the expected 3D initialization block; keeping original app.js.")


patch_frontend_bundle()

sys.path.insert(0, str(APP_ROOT))
spec = importlib.util.spec_from_file_location("lumiere_application", APP_FILE)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load the bundled Lumiere application.")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

app = module.app

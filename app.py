from fastapi import FastAPI
from pathlib import Path
import base64
import gzip

# Keep a statically-declared FastAPI entrypoint for Vercel's framework analyzer.
app = FastAPI()

_root = Path(__file__).resolve().parent
_parts = sorted((_root / "app-source").glob("part*.b64"))
if not _parts:
    raise RuntimeError("The bundled Barber Hacen runtime is missing.")
_payload_b64 = "".join(part.read_text(encoding="ascii").strip() for part in _parts)
_source = gzip.decompress(base64.b64decode(_payload_b64)).decode("utf-8")

# Register the reservation-status API handlers and frontend methods before the
# FastAPI application imports the extracted runtime. The barber dashboard calls
# getReservationStatus() as part of its initial data load.
_reservation_patch_anchor = (
    "patch_barber_login_stability()"
    + chr(10) + chr(10)
    + "sys.path.insert(0, str(APP_ROOT))"
)
_reservation_patch_replacement = (
    "patch_barber_login_stability()"
    + chr(10)
    + "patch_final_booking_controls_and_algiers()"
    + chr(10) + chr(10)
    + "sys.path.insert(0, str(APP_ROOT))"
)
if _reservation_patch_anchor in _source:
    _source = _source.replace(
        _reservation_patch_anchor, _reservation_patch_replacement, 1
    )
elif (
    "patch_final_booking_controls_and_algiers()"
    + chr(10) + chr(10)
    + "sys.path.insert(0, str(APP_ROOT))"
) not in _source:
    raise RuntimeError("Could not safely enable persistent reservation controls.")



_legacy_fetch_timeout_guard = '''        if fetcÿÿÿ¶»§q«^ÿÿÿ
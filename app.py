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
# Read the chunk bytes defensively. Some Vercel function bundles can surface
# text metadata alongside dynamically included assets; only base64 alphabet
# characters belong to this compressed source payload.
_base64_alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
_payload_chunks = []
for _part in _parts:
    _part_text = _part.read_bytes().decode("utf-8", errors="ignore")
    _payload_chunks.append("".join(ch for ch in _part_text if ch in _base64_alphabet))
_payload_b64 = "".join(_payload_chunks)
try:
    _source = gzip.decompress(base64.b64decode(_payload_b64, validate=True)).decode("utf-8")
except Exception as _bundle_error:
    raise RuntimeError("The bundled Barber Hacen runtime could not be decoded.") from _bundle_error

# Register the reservation-status API handlers and frontend methods before the
# FastAPI application imports the extracted runtime. The barber dashboard calls
# getReservationStatus() as part of its initial data load.
_reservation_patch_anchor = (
    "patch_barber_login_stability()"
    + chr(10) + chr(10)
    + "sys.path.insert(0, str(APP_ROOT))"
)
_reservation_patch¶»§q«^
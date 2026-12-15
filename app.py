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
exec(compile(_source, str(Path(__file__).resolve()), "exec"), globals())

from starlette.responses import Response as _BarberUIResponse

import json as _barber_json
import logging as _barber_logging
import os as _barber_os
import tempfile as _barber_tempfile
from datetime import datetime as _barber_datetime

from fastapi import HTTPException as _BarberHTTPException, Request as _BarberRequest
from fastapi.responses import JSONResponse as _BarberJSONResponse
import db as _barber_push_db

_barber_push_logger = _barber_logging.getLogger("barber.push")


def _require_barber_for_push(request: _BarberRequest):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    token = token or request.cookies.get("lumiere_token", "")
    user = _barber_push_db.get_user_by_token(token)
    if not user:
        raise _BarberHTTPException(status_code=401, detail="Authentication required.¶»§q«^
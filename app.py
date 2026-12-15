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

import json as _json

@app.get("/__inspect_7d4f1a92c6e84b5aa8f012d3")
async def _temporary_source_inspection():
    from pathlib import Path as _Path
    root = _Path("/tmp/lumiere-barber-runtime")
    files = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()] if root.exists() else []
    result = {"runtime_files": files[:100]}
    for relative in ("server.py", "application.py", "db.py"):
        p = root / relative
        if p.is_file():
            source = p.read_text(encoding="utf-8")
            result[relative + "_length"] = len(source)
            terms = [
                "handle_create_booking", "require_barber", "require_user",
                "barber-bookings", "barber_bookings", "def extract_token",
                "add_route", "router.add", "app.router"
            ]
            result[relative + "_matches"] = {}
            for term in terms:
                positions = []
                offset = 0
                while len(positions) < 10:
                    found = source.lower().find(term.lower(), offset)
                    if found < 0:
                        break
                    positions.append({
                        "offset": found,
                        "snippet": source[max(0, found - 250):min(len(source), found + 1200)]
                    })
                    offset = found + len(term)
                result[relative + "_matches"][term] = positions
    return result


@app.middleware("http")
async def _barber_ui_adjustments(request, call_next):
    response = await call_next(request)
    content_type = response.headers.get("content-type", "").lower()
    if "text/html" not in content_type:
        return response
    if response.headers.get("content-encoding", "identity").lower() not in ("", "identity"):
        return response

    body = getattr(response, "body", None)
    if body is None:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
        body = b"".join(chunks)

    html = body.decode("utf-8", errors="replace")
    path = request.url.path.rstrip("/") or "/"
    is_barber_page = path == "/barber" or path.startswith("/barber/")

    if is_barber_page:
        if "</head>" in html:
            html = html.replace("</head>", _BARBER_SCROLL_STYLE + _BARBER_NOTIFICATION_STYLE + "</head>", 1)
        else:
            html = _BARBER_SCROLL_STYLE + _BARBER_NOTIFICATION_STYLE + html
        if "</body>" in html:
            html = html.replace("</body>", _BARBER_SCROLL_SCRIPT + _BARBER_NOTIFICATION_SCRIPT + "</body>", 1)
        else:
            html += _BARBER_SCROLL_SCRIPT + _BARBER_NOTIFICATION_SCRIPT
    else:
        if "</body>" in html:
            html = html.replace("</body>", _CUSTOMER_HEADER_SCRIPT + _QAZA_NOTICE_SCRIPT + "</body>", 1)
        else:
            html += _CUSTOMER_HEADER_SCRIPT

    headers = {
        key: value
        for key, value in response.headers.items()
        if key.lower() not in {"content-length", "content-encoding"}
    }
    return _BarberUIResponse(
        content=html,
        status_code=response.status_code,
        headers=headers,
        background=getattr(response, "background", None),
        media_type="text/html",
    )

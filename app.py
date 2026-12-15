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


_BARBER_PERFORMANCE_PROFILE = r"""
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<script id="barber-performance-profile">
(() => {
  try {
    const coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    const memory = Number(navigator.deviceMemory || 0);
    const cores = Number(navigator.hardwareConcurrency || 0);
    const saveData = Boolean(navigator.connection && navigator.connection.saveData);
    const lite = Boolean(coarse || saveData || (memory && memory <= 4) || (cores && cores <= 4));
    window.__BARBER_PERFORMANCE_LITE__ = lite;
    if (lite) document.documentElement.classList.add("performance-lite");
  } catch (_) {}
})();
</script>
<style id="barber-performance-profile-style">
#chair-cta-btn { pointer-events: auto !important; cursor: pointer !important; }
html.performance-lite .modal-overlay,
html.performance-lite .sheet-backdrop,
html.performance-lite .booking-sheet,
html.performance-lite .modal-panel,
html.performance-lite #qaza-warning-overlay,
html.performance-lite #barber-new-booking-toast {
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
}
html.performance-lite .modal-overlay,
html.performance-lite .sheet-backdrop { background-color: rgba(7,9,13,.88); }
html.performance-lite .booking-sheet,
html.performance-lite .modal-panel {
  background-color: #141720 !important;
  box-shadow: 0 12px 36px rgba(0,0,0,.34) !important;
}
html.performance-lite .studio-vignette { opacity: .78; }
html.performance-lite .pulse-dot,
html.performance-lite .hero-subhint {
  animation: none !important;
}
html.performance-lite .chair-cta-pill {
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
  box-shadow: 0 7px 20px rgba(0,0,0,.34) !important;
}
html.performance-lite #action-modal {
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
}
</style>
"""



def _barber_replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"Expected one {label} marker, found {count}.")
    return source.replace(old, new, 1)


def _barber_optimize_studio3d(source: str) -> str:
    source = _barber_replace_once(
        source,
        "    this.isHovered = false;\n    this.sheetOpen = false;",
        """    this.isHovered = false;
    const coarsePointer = typeof window.matchMedia === "function"
      && window.matchMedia("(pointer: coarse)").matches;
    const deviceMemory = Number(navigator.deviceMemory || 8);
    const cpuCores = Number(navigator.hardwareConcurrency || 6);
    const saveData = Boolean(navigator.connection && navigator.connection.saveData);
    this.isLowEndDevice = Boolean(coarsePointer || saveData || deviceMemory <= 4 || cpuCores <= 4);
    this.frameIntervalMs = this.isLowEndDevice ? (1000 / 30) : (1000 / 60);
    this._lastFrameTime = 0;
    this._rafId = 0;
    this.sheetOpen = false;""",
        "device profile"
    )
    source = _barber_replace_once(
        source,
        """      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });""",
        """      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        antialias: !this.isLowEndDevice,
        alpha: true,
        powerPreference: this.isLowEndDevice ? 'low-power' : 'high-performance',
        stencil: false,
        depth: true,
      });""",
        "renderer options"
    )
    source = _barber_replace_once(
        source,
        "    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));",
        "    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, this.isLowEndDevice ? 1.25 : 1.5));",
        "pixel ratio"
    )
    source = _barber_replace_once(
        source,
        "    this.renderer.shadowMap.enabled = true;\n    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;",
        "    this.renderer.shadowMap.enabled = !this.isLowEndDevice;\n    this.renderer.shadowMap.type = this.isLowEndDevice ? THREE.BasicShadowMap : THREE.PCFSoftShadowMap;",
        "shadow quality"
    )
    source = _barber_replace_once(
        source,
        """    const anisotropy = this.renderer.capabilities.getMaxAnisotropy
      ? Math.min(8, this.renderer.capabilities.getMaxAnisotropy())
      : 1;""",
        """    const anisotropyLimit = this.isLowEndDevice ? 2 : 4;
    const anisotropy = this.renderer.capabilities.getMaxAnisotropy
      ? Math.min(anisotropyLimit, this.renderer.capabilities.getMaxAnisotropy())
      : 1;
    const detailSize = this.isLowEndDevice ? 512 : 1024;""",
        "texture quality"
    )
    for old, new, label in [
        ("createLeatherHeightCanvas(1024)", "createLeatherHeightCanvas(detailSize)", "leather height resolution"),
        ("size: 1024, base: 128", "size: detailSize, base: 128", "wood texture resolution"),
        ("createWalnutColorCanvas(1024)", "createWalnutColorCanvas(detailSize)", "walnut texture resolution"),
        ("createLeatherColorCanvas(1024)", "createLeatherColorCanvas(detailSize)", "leather texture resolution"),
        ("size: 1024, base: 205", "size: detailSize, base: 205", "leather roughness resolution"),
        ("    const count = 90;", "    const count = this.isLowEndDevice ? 24 : 90;", "particle count"),
    ]:
        source = _barber_replace_once(source, old, new, label)

    source = _barber_replace_once(
        source,
        "    window.addEventListener('resize', this._onResize);\n    this.canvas.addEventListener('pointermove', this._onPointerMove);",
        """    window.addEventListener('resize', this._onResize);
    this._onVisibilityChange = () => {
      if (document.hidden) {
        if (this._rafId) cancelAnimationFrame(this._rafId);
        this._rafId = 0;
        this.clock.stop();
      } else if (!this.disposed && !this._rafId) {
        this.clock.start();
        this._lastFrameTime = 0;
        this.animate();
      }
    };
    document.addEventListener('visibilitychange', this._onVisibilityChange);
    this.canvas.addEventListener('pointermove', this._onPointerMove);""",
        "visibility pause handler"
    )
    source = _barber_replace_once(
        source,
        """  animate() {
    if (this.disposed) return;
    requestAnimationFrame(() => this.animate());

    const dt = Math.min(this.clock.getDelta(), 0.05);""",
        """  animate() {
    if (this.disposed || document.hidden || this._rafId) return;
    this._rafId = requestAnimationFrame(() => {
      this._rafId = 0;
      this.animate();
    });

    const frameNow = performance.now();
    if (this._lastFrameTime && frameNow - this._lastFrameTime < this.frameIntervalMs) return;
    this._lastFrameTime = frameNow;
    const dt = Math.min(this.clock.getDelta(), 0.05);""",
        "frame pacing"
    )
    source = _barber_replace_once(
        source,
        """      const desired = new THREE.Vector3(
        this.targetCamPos.x + swayX,
        this.targetCamPos.y + swayY,
        this.targetCamPos.z
      );
      this.camera.position.lerp(desired, 0.032);""",
        """      if (!this._desiredCameraPosition) this._desiredCameraPosition = new THREE.Vector3();
      this._desiredCameraPosition.set(
        this.targetCamPos.x + swayX,
        this.targetCamPos.y + swayY,
        this.targetCamPos.z
      );
      this.camera.position.lerp(this._desiredCameraPosition, 0.032);""",
        "per-frame vector reuse"
    )
    source = _barber_replace_once(
        source,
        "    this.disposed = true;\n    window.removeEventListener('resize', this._onResize);",
        """    this.disposed = true;
    if (this._rafId) cancelAnimationFrame(this._rafId);
    this._rafId = 0;
    document.removeEventListener('visibilitychange', this._onVisibilityChange);
    window.removeEventListener('resize', this._onResize);""",
        "animation cleanup"
    )
    return source


def _barber_optimize_app_startup(source: str) -> str:
    old = """  try {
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
  }

  bindGlobalEvents();
  await Promise.all([refreshSession(), loadServices()]);"""
    new = """  bindGlobalEvents();

  // Keep booking controls responsive even if the Three.js CDN is slow.
  if (els.chairCtaBtn && !els.chairCtaBtn.dataset.bookingBound) {
    els.chairCtaBtn.dataset.bookingBound = 'true';
    els.chairCtaBtn.setAttribute('aria-hidden', 'false');
    els.chairCtaBtn.setAttribute('role', 'button');
    els.chairCtaBtn.style.setProperty('pointer-events', 'auto', 'important');
    els.chairCtaBtn.style.setProperty('cursor', 'pointer', 'important');
    els.chairCtaBtn.setAttribute('tabindex', '0');
    els.chairCtaBtn.addEventListener('click', () => openBookingSheet());
    els.chairCtaBtn.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        openBookingSheet();
      }
    });
  }

  let studioLoadStarted = false;
  const startStudio3D = async () => {
    if (studioLoadStarted || document.hidden) return;
    studioLoadStarted = true;
    try {
      const { Studio3D } = await import('./studio3d.js');
      studio3d = new Studio3D(els.canvas, {
        onChairClick: () => openBookingSheet(),
        onChairHover: (hovered) => {
          els.chairCtaBtn.classList.toggle('is-chair-hovered', hovered);
        },
      });
    } catch (error) {
      console.warn('3D studio unavailable; the booking interface remains active.', error);
      if (els.canvas) els.canvas.style.display = 'none';
      document.querySelector('.studio-stage')?.classList.add('studio-stage-fallback');
    }
  };

  const scheduleStudio3D = () => {
    const run = () => {
      if (document.hidden) {
        const onVisible = () => {
          if (!document.hidden) startStudio3D();
        };
        document.addEventListener('visibilitychange', onVisible, { once: true });
        return;
      }
      startStudio3D();
    };
    if (typeof window.requestIdleCallback === 'function') {
      window.requestIdleCallback(run, { timeout: 1400 });
    } else {
      window.setTimeout(run, 220);
    }
  };
  scheduleStudio3D();

  await Promise.all([refreshSession(), loadServices()]);"""
    return _barber_replace_once(source, old, new, "non-blocking 3D startup")


def _barber_optimize_api_requests(source: str) -> str:
    auth_old = """  } catch {
    // ignore storage restriction
  }
}

async function request(path, options = {}) {"""
    auth_new = """  } catch {
    // ignore storage restriction
  }
  try { window.dispatchEvent(new Event('barber-auth-changed')); } catch {}
}

async function request(path, options = {}) {"""
    if "barber-auth-changed" not in source and auth_old in source:
        source = source.replace(auth_old, auth_new, 1)

    fetch_old = """  const res = await fetch(path, {
    ...options,
    headers,
    credentials: 'same-origin',
  });"""
    fetch_new = """  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 15000);
  let res;
  try {
    res = await fetch(path, {
      ...options,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      signal: controller.signal,
    });
  } catch (error) {
    if (error && error.name === 'AbortError') {
      const timeoutError = new Error('The server took too long to respond. Please try again.');
      timeoutError.status = 408;
      throw timeoutError;
    }
    const networkError = new Error('Connection problem. Check your internet and try again.');
    networkError.cause = error;
    throw networkError;
  } finally {
    window.clearTimeout(timeoutId);
  }"""
    if "window.setTimeout(() => controller.abort(), 15000)" not in source and fetch_old in source:
        source = source.replace(fetch_old, fetch_new, 1)
    return source



def _barber_apply_runtime_performance_patches() -> None:
    static_dir = Path("/tmp/lumiere-barber-runtime/static")
    js_dir = static_dir / "js"
    if not js_dir.is_dir():
        _barber_push_logger.warning("Runtime static directory not found; skipping performance patches.")
        return

    patchers = {
        "studio3d.js": _barber_optimize_studio3d,
        "app.js": _barber_optimize_app_startup,
        "api.js": _barber_optimize_api_requests,
    }
    for filename, patcher in patchers.items():
        asset_path = js_dir / filename
        try:
            if not asset_path.is_file():
                continue
            current = asset_path.read_text(encoding="utf-8")
            if "this.isLowEndDevice ? 1.25 : 1.5" in current or (
                filename == "app.js" and "Keep booking controls responsive even if the Three.js CDN is slow." in current
            ) or (
                filename == "api.js" and "controller.abort(), 15000" in current
            ):
                continue
            optimized = patcher(current)
            asset_path.write_text(optimized, encoding="utf-8")
            _barber_push_logger.info("Applied mobile performance optimizations to %s.", filename)
        except Exception:
            _barber_push_logger.exception("Could not optimize runtime asset %s.", filename)

    # Put the low-cost effects profile in both static pages without intercepting HTML responses.
    for filename in ("index.html", "barber.html"):
        page_path = static_dir / filename
        try:
            if not page_path.is_file():
                continue
            html = page_path.read_text(encoding="utf-8")
            if "barber-performance-profile" not in html and "</head>" in html:
                html = html.replace("</head>", _BARBER_PERFORMANCE_PROFILE + "</head>", 1)
                page_path.write_text(html, encoding="utf-8")
                _barber_push_logger.info("Added device performance profile to %s.", filename)
        except Exception:
            _barber_push_logger.exception("Could not optimize runtime page %s.", filename)


_barber_apply_runtime_performance_patches()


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
            html = html.replace(
                "</head>",
                '<link rel="manifest" href="/barber-manifest.webmanifest">' + _BARBER_SCROLL_STYLE + _BARBER_NOTIFICATION_STYLE + _BARBER_PUSH_STYLE + "</head>",
                1
            )
        else:
            html = '<link rel="manifest" href="/barber-manifest.webmanifest">' + _BARBER_SCROLL_STYLE + _BARBER_NOTIFICATION_STYLE + _BARBER_PUSH_STYLE + html
        if "</body>" in html:
            html = html.replace("</body>", _BARBER_SCROLL_SCRIPT + _BARBER_NOTIFICATION_SCRIPT + _BARBER_PUSH_SCRIPT + "</body>", 1)
        else:
            html += _BARBER_SCROLL_SCRIPT + _BARBER_NOTIFICATION_SCRIPT + _BARBER_PUSH_SCRIPT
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

@app.middleware("http")
async def _barber_send_booking_push_middleware(request: _BarberRequest, call_next):
    response = await call_next(request)
    if request.method != "POST" or request.url.path != "/api/bookings" or response.status_code != 201:
        return response

    body = getattr(response, "body", None)
    if body is None:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
        body = b"".join(chunks)

    try:
        result = _barber_json.loads(body.decode("utf-8"))
        booking = result.get("booking") if result.get("ok") else None
        if booking:
            booking_date = str(booking.get("booking_date", ""))
            booking_time = str(booking.get("booking_time", ""))
            reference = str(booking.get("ref_code", booking.get("id", "")))
            await _send_barber_push({
                "title": "New booking · Barber Hacen",
                "body": "A new appointment was booked for " + booking_date + " at " + booking_time + ".",
                "url": "/barber",
                "tag": "barber-booking-" + reference,
                "vibrate": [300, 120, 300, 120, 650],
            })
    except Exception:
        _barber_push_logger.exception("A new booking was saved, but its push notification could not be sent.")

    headers = {
        key: value
        for key, value in response.headers.items()
        if key.lower() not in {"content-length", "content-encoding", "transfer-encoding"}
    }
    return _BarberUIResponse(
        content=body,
        status_code=response.status_code,
        headers=headers,
        background=getattr(response, "background", None),
        media_type=response.media_type,
    )

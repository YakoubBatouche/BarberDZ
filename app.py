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
    source = _barber_replace_once(
        source,
        """    } catch {
      // ignore storage restriction
    }
  }
}

async function request(path, options = {}) {""",
        """    } catch {
      // ignore storage restriction
    }
    try { window.dispatchEvent(new Event('barber-auth-changed')); } catch {}
  }
}

async function request(path, options = {}) {""",
        "authentication change event"
    )
    source = _barber_replace_once(
        source,
        """  const res = await fetch(path, {
    ...options,
    headers,
    credentials: 'same-origin',
  });""",
        """  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 12000);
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
  }""",
        "API timeout"
    )
    return source





def _require_barber_for_push(request: _BarberRequest):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    token = token or request.cookies.get("lumiere_token", "")
    user = _barber_push_db.get_user_by_token(token)
    if not user:
        raise _BarberHTTPException(status_code=401, detail="Authentication required.")
    if user.get("role") != "barber":
        raise _BarberHTTPException(status_code=403, detail="Barber admin privileges required.")
    return user


def _ensure_barber_push_schema():
    with _barber_push_db.get_connection() as conn:
        if _barber_push_db.is_postgres():
            conn.execute("""
                CREATE TABLE IF NOT EXISTS barber_push_subscriptions (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    endpoint TEXT NOT NULL UNIQUE,
                    subscription_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS barber_push_subscriptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    endpoint TEXT NOT NULL UNIQUE,
                    subscription_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_barber_push_user
            ON barber_push_subscriptions (user_id)
        """)


async def _send_barber_push(payload):
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    if not public_key or not private_key:
        _barber_push_logger.error("Push delivery is not configured: missing VAPID environment.")
        return {"sent": 0, "total": 0, "configured": False}

    try:
        _ensure_barber_push_schema()
        with _barber_push_db.get_connection() as conn:
            rows = conn.execute(
                "SELECT id, subscription_json FROM barber_push_subscriptions ORDER BY id ASC"
            ).fetchall()
        subscriptions = [dict(row) for row in rows]
    except Exception:
        _barber_push_logger.exception("Could not load barber push subscriptions.")
        return {"sent": 0, "total": 0, "configured": True}

    if not subscriptions:
        return {"sent": 0, "total": 0, "configured": True}

    try:
        from pywebpush import webpush_async, WebPushException
    except Exception:
        _barber_push_logger.exception("pywebpush is not available in this deployment.")
        return {"sent": 0, "total": len(subscriptions), "configured": False}

    private_key_path = None
    sent = 0
    try:
        with _barber_tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".pem", prefix="barber-vapid-", delete=False
        ) as key_file:
            key_file.write(private_key)
            key_file.flush()
            private_key_path = key_file.name
        try:
            _barber_os.chmod(private_key_path, 0o600)
        except Exception:
            pass

        for row in subscriptions:
            try:
                subscription = _barber_json.loads(row["subscription_json"])
                await webpush_async(
                    subscription_info=subscription,
                    data=_barber_json.dumps(payload, ensure_ascii=False),
                    vapid_private_key=private_key_path,
                    vapid_claims={
                        "sub": _barber_os.environ.get(
                            "BARBER_PUSH_SUBJECT", "mailto:barber.hacen@barberdz.app"
                        )
                    },
                    ttl=300,
                    timeout=10,
                )
                sent += 1
            except WebPushException as exc:
                status = getattr(exc, "status_code", None)
                if status in (404, 410):
                    try:
                        with _barber_push_db.get_connection() as conn:
                            conn.execute(
                                "DELETE FROM barber_push_subscriptions WHERE id = ?",
                                (row["id"],),
                            )
                    except Exception:
                        _barber_push_logger.exception("Could not remove an expired push subscription.")
                else:
                    _barber_push_logger.warning("Push provider rejected a notification (status %s).", status)
            except Exception:
                _barber_push_logger.exception("Could not deliver a barber push notification.")
    finally:
        if private_key_path:
            try:
                _barber_os.unlink(private_key_path)
            except Exception:
                pass

    return {"sent": sent, "total": len(subscriptions), "configured": True}


@app.get("/api/barber/push/public-key")
async def _barber_push_public_key(request: _BarberRequest):
    _require_barber_for_push(request)
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    if not public_key:
        return _BarberJSONResponse(
            {"ok": False, "error": "Background notifications are not configured yet."},
            status_code=503,
        )
    return {"ok": True, "public_key": public_key}


@app.get("/api/barber/push/status")
async def _barber_push_status(request: _BarberRequest):
    user = _require_barber_for_push(request)
    _ensure_barber_push_schema()
    with _barber_push_db.get_connection() as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM barber_push_subscriptions WHERE user_id = ?",
            (user["id"],),
        ).fetchone()["c"]
    return {
        "ok": True,
        "enabled": int(count or 0) > 0,
        "subscription_count": int(count or 0),
        "configured": bool(
            _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
            and _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
        ),
    }


@app.post("/api/barber/push/subscribe")
async def _barber_push_subscribe(request: _BarberRequest):
    user = _require_barber_for_push(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    endpoint = str(data.get("endpoint", "")).strip()
    keys = data.get("keys") if isinstance(data.get("keys"), dict) else {}
    p256dh = str(keys.get("p256dh", "")).strip()
    auth = str(keys.get("auth", "")).strip()
    if not endpoint.startswith("https://") or len(endpoint) > 4096 or not p256dh or not auth:
        return _BarberJSONResponse(
            {"ok": False, "error": "The browser returned an invalid push subscription."},
            status_code=400,
        )

    subscription = {"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}}
    serialized = _barber_json.dumps(subscription, separators=(",", ":"))
    now = _barber_datetime.utcnow().isoformat(timespec="seconds")
    _ensure_barber_push_schema()
    with _barber_push_db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO barber_push_subscriptions
                (user_id, endpoint, subscription_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (endpoint) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                subscription_json = EXCLUDED.subscription_json,
                updated_at = EXCLUDED.updated_at
            """,
            (user["id"], endpoint, serialized, now, now),
        )
    return {"ok": True, "subscribed": True}


@app.delete("/api/barber/push/subscribe")
async def _barber_push_unsubscribe(request: _BarberRequest):
    user = _require_barber_for_push(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    endpoint = str(data.get("endpoint", "")).strip()
    _ensure_barber_push_schema()
    with _barber_push_db.get_connection() as conn:
        if endpoint:
            conn.execute(
                "DELETE FROM barber_push_subscriptions WHERE user_id = ? AND endpoint = ?",
                (user["id"], endpoint),
            )
        else:
            conn.execute(
                "DELETE FROM barber_push_subscriptions WHERE user_id = ?",
                (user["id"],),
            )
    return {"ok": True, "unsubscribed": True}


@app.post("/api/barber/push/test")
async def _barber_push_test(request: _BarberRequest):
    _require_barber_for_push(request)
    result = await _send_barber_push({
        "title": "Barber Hacen · Background alerts",
        "body": "Your phone is ready to receive new booking notifications.",
        "url": "/barber",
        "tag": "barber-push-test",
        "vibrate": [250, 120, 250, 120, 550],
    })
    if not result["configured"]:
        return _BarberJSONResponse(
            {"ok": False, "error": "Push delivery is not configured on the server."},
            status_code=503,
        )
    if result["sent"] < 1:
        return _BarberJSONResponse(
            {"ok": False, "error": "No active phone subscription was found. Enable background alerts again."},
            status_code=409,
        )
    return {"ok": True, "sent": result["sent"]}


_BARBER_PUSH_SERVICE_WORKER = r"""
const BARBER_HOME = "/barber";

self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (_) {
    payload = { body: event.data ? event.data.text() : "A new appointment was booked." };
  }

  const title = payload.title || "New booking · Barber Hacen";
  const options = {
    body: payload.body || "A new appointment has just been booked.",
    icon: "/barber-icon.svg",
    badge: "/barber-icon.svg",
    tag: payload.tag || ("barber-booking-" + Date.now()),
    renotify: true,
    requireInteraction: true,
    silent: false,
    vibrate: Array.isArray(payload.vibrate) ? payload.vibrate : [250, 120, 250, 120, 550],
    data: { url: payload.url || BARBER_HOME }
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(
    (event.notification.data && event.notification.data.url) || BARBER_HOME,
    self.location.origin
  ).href;

  event.waitUntil(
    clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (windows) => {
      for (const client of windows) {
        if ("focus" in client) {
          try {
            if ("navigate" in client && client.url !== target) await client.navigate(target);
            return client.focus();
          } catch (_) {}
        }
      }
      return clients.openWindow(target);
    })
  );
});
"""


@app.get("/barber-sw.js")
async def _barber_service_worker():
    return _BarberUIResponse(
        content=_BARBER_PUSH_SERVICE_WORKER,
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Service-Worker-Allowed": "/",
        },
    )


@app.get("/barber-manifest.webmanifest")
async def _barber_manifest():
    return _BarberJSONResponse({
        "id": "/barber",
        "name": "Barber Hacen · Barber Dashboard",
        "short_name": "Barber Hacen",
        "description": "Barber Hacen booking and appointment dashboard.",
        "start_url": "/barber?source=installed-app",
        "scope": "/",
        "display": "standalone",
        "background_color": "#0b0d12",
        "theme_color": "#0b0d12",
        "icons": [
            {"src": "/barber-icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}
        ],
    })


@app.get("/barber-icon.svg")
async def _barber_icon():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
      <rect width="512" height="512" rx="112" fill="#0b0d12"/>
      <rect x="22" y="22" width="468" height="468" rx="96" fill="none" stroke="#d4af7a" stroke-width="12"/>
      <path d="M128 364V148h52l76 112 76-112h52v216h-52V229l-76 111-76-111v135z" fill="#f0d5ad"/>
      <circle cx="256" cy="412" r="12" fill="#d4af7a"/>
    </svg>"""
    return _BarberUIResponse(content=svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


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
            ref = str(booking.get("ref_code", booking.get("id", "")))
            await _send_barber_push({
                "title": "New booking · Barber Hacen",
                "body": "A new appointment was booked for " + booking_date + " at " + booking_time + ".",
                "url": "/barber",
                "tag": "barber-booking-" + ref,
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



_BARBER_PUSH_STYLE = r"""
<style id="barber-background-push-style">
#barber-push-toggle {
  display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;gap:7px;
  min-height:40px;margin-inline-start:7px;padding:0 13px;border:1px solid rgba(111,176,222,.46);
  border-radius:999px;background:rgba(70,137,189,.12);color:#c7e6ff;font:inherit;
  font-size:.74rem;font-weight:700;line-height:1.2;white-space:nowrap;cursor:pointer;
  transition:background .18s ease,border-color .18s ease,transform .18s ease;
}
#barber-push-toggle:hover{border-color:rgba(161,211,248,.8);background:rgba(70,137,189,.2);transform:translateY(-1px)}
#barber-push-toggle.is-enabled{border-color:rgba(111,203,157,.5);background:rgba(60,150,103,.14);color:#a9edc6}
#barber-push-toggle:disabled{opacity:.58;cursor:wait;transform:none}
#barber-push-toggle:focus-visible{outline:2px solid #a1d3f8;outline-offset:3px}
#barber-push-toggle .barber-push-icon{font-size:15px}
@media(max-width:520px){#barber-push-toggle{min-height:36px;gap:5px;margin-inline-start:2px;padding:0 8px;font-size:.64rem}}
</style>
"""


_BARBER_PUSH_SCRIPT = r"""

<script id="barber-background-push-script">
(() => {
  if (window.__barberBackgroundPushInstalled) return;
  window.__barberBackgroundPushInstalled = true;

  const TOKEN_KEY = "lumiere_auth_token";
  const copy = {
    ar: {
      enable: "تفعيل تنبيهات الهاتف",
      enabled: "تنبيهات الهاتف مفعّلة",
      working: "جارٍ التفعيل...",
      disable: "إيقاف تنبيهات الهاتف",
      denied: "اسمح بالإشعارات من إعدادات Chrome",
      unsupported: "الإشعارات غير مدعومة في هذا المتصفح",
      success: "تم تفعيل إشعارات الهاتف. أرسلنا إشعار اختبار.",
      disabled: "تم إيقاف تنبيهات الهاتف.",
      failed: "تعذّر التفعيل. تحقق من إذن الإشعارات ثم أعد المحاولة."
    },
    fr: {
      enable: "Activer les alertes mobiles",
      enabled: "Alertes mobiles actives",
      working: "Activation...",
      disable: "Désactiver les alertes",
      denied: "Autorisez les notifications dans Chrome",
      unsupported: "Notifications non prises en charge",
      success: "Alertes mobiles activées. Notification de test envoyée.",
      disabled: "Alertes mobiles désactivées.",
      failed: "Activation impossible. Vérifiez les autorisations Chrome."
    },
    en: {
      enable: "Enable phone alerts",
      enabled: "Phone alerts enabled",
      working: "Enabling...",
      disable: "Disable phone alerts",
      denied: "Allow notifications in Chrome settings",
      unsupported: "Notifications are not supported here",
      success: "Phone alerts enabled. A test notification was sent.",
      disabled: "Phone alerts disabled.",
      failed: "Could not enable alerts. Check Chrome notification permission."
    }
  };

  let button = null;
  let busy = false;
  let enabled = false;
  let statusMessage = "";
  let lastToken = "";

  const currentCopy = () => {
    const lang = (document.documentElement.lang || "en").toLowerCase();
    return labelsFor(lang);
  };
  const labelsFor = (lang) => lang.startsWith("ar") ? copy.ar : lang.startsWith("fr") ? copy.fr : copy.en;

  const readToken = () => {
    try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; }
  };

  const authHeaders = () => {
    const token = readToken();
    return token ? { "Authorization": "Bearer " + token } : {};
  };

  async function api(path, options) {
    const opts = options || {};
    const headers = Object.assign({ "Accept": "application/json" }, authHeaders(), opts.headers || {});
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    const response = await fetch(path, Object.assign({}, opts, {
      headers,
      credentials: "same-origin",
      cache: "no-store"
    }));
    let data = {};
    try { data = await response.json(); } catch (_) {}
    if (!response.ok || data.ok === false) throw new Error(data.error || data.detail || "Request failed.");
    return data;
  }

  function showMessage(message) {
    let node = document.getElementById("barber-push-message");
    if (!node) {
      node = document.createElement("div");
      node.id = "barber-push-message";
      node.style.cssText = "position:fixed;z-index:12001;inset-inline:16px;bottom:max(16px,env(safe-area-inset-bottom));margin:auto;max-width:420px;padding:13px 16px;border:1px solid rgba(212,175,122,.35);border-radius:14px;background:rgba(17,20,27,.96);color:#f4eee4;box-shadow:0 14px 40px rgba(0,0,0,.35);font:inherit;font-size:13px;line-height:1.6;text-align:center;opacity:0;transition:opacity .2s ease;";
      document.body.appendChild(node);
    }
    node.textContent = message;
    node.dir = document.documentElement.lang === "ar" ? "rtl" : "ltr";
    node.style.opacity = "1";
    window.clearTimeout(node._hideTimer);
    node._hideTimer = window.setTimeout(() => { node.style.opacity = "0"; }, 5200);
  }

  function paintButton() {
    if (!button) return;
    const text = currentCopy();
    button.disabled = busy;
    button.classList.toggle("is-enabled", enabled);
    button.setAttribute("aria-pressed", String(enabled));
    const label = busy ? text.working : (statusMessage || (enabled ? text.enabled : text.enable));
    button.innerHTML = '<span class="barber-push-icon" aria-hidden="true">' + (enabled ? "●" : "◉") + '</span><span>' + label + '</span>';
    button.title = enabled ? text.disable : text.enable;
  }

  function ensureButton() {
    const token = readToken();
    const header = document.querySelector("#barber-modal .modal-header");
    const barberPanel = document.querySelector("#barber-modal .modal-panel");
    if (!token || !header || !barberPanel || barberPanel.classList.contains("login-mode")) {
      if (button && !token) { button.remove(); button = null; }
      return;
    }

    if (!button) {
      button = document.createElement("button");
      button.type = "button";
      button.id = "barber-push-toggle";
      button.addEventListener("click", togglePush);
    }
    if (!button.isConnected) {
      const soundButton = document.getElementById("barber-notification-toggle");
      const closeButton = document.getElementById("barber-modal-close");
      const anchor = soundButton || closeButton || null;
      if (anchor && anchor.parentElement === header) header.insertBefore(button, anchor);
      else header.appendChild(button);
    }
    paintButton();
  }

  function decodeBase64Url(value) {
    const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized + "=".repeat((4 - normalized.length % 4) % 4);
    const binary = window.atob(padded);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }

  async function refreshStatus() {
    const token = readToken();
    if (!token) {
      enabled = false;
      ensureButton();
      return;
    }
    try {
      const status = await api("/api/barber/push/status");
      enabled = status.enabled === true;
      statusMessage = "";
      ensureButton();
      paintButton();
    } catch (_) {
      ensureButton();
    }
  }

  async function enablePush() {
    if (!window.isSecureContext || !("serviceWorker" in navigator) ||
        !("PushManager" in window) || !("Notification" in window)) {
      statusMessage = currentCopy().unsupported;
      paintButton();
      return;
    }

    // Ask for permission immediately within the tap gesture, before awaiting network work.
    const permission = Notification.permission === "granted"
      ? "granted"
      : await Notification.requestPermission();

    if (permission !== "granted") {
      statusMessage = permission === "denied" ? currentCopy().denied : currentCopy().failed;
      paintButton();
      showMessage(statusMessage);
      return;
    }

    const registration = await navigator.serviceWorker.register("/barber-sw.js", { scope: "/" });
    await navigator.serviceWorker.ready;
    const keyResponse = await api("/api/barber/push/public-key");
    const existing = await registration.pushManager.getSubscription();
    const subscription = existing || await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: decodeBase64Url(keyResponse.public_key)
    });

    const saved = await api("/api/barber/push/subscribe", {
      method: "POST",
      body: JSON.stringify(subscription.toJSON())
    });
    if (!saved.subscribed) throw new Error("Subscription could not be saved.");

    enabled = true;
    statusMessage = "";
    paintButton();

    // A real OS-level test notification confirms that the device subscription works.
    await api("/api/barber/push/test", { method: "POST", body: "{}" });
    showMessage(currentCopy().success);
  }

  async function disablePush() {
    const registration = await navigator.serviceWorker.getRegistration("/");
    const subscription = registration ? await registration.pushManager.getSubscription() : null;
    await api("/api/barber/push/subscribe", {
      method: "DELETE",
      body: JSON.stringify({ endpoint: subscription ? subscription.endpoint : "" })
    });
    if (subscription) await subscription.unsubscribe();
    enabled = false;
    statusMessage = "";
    paintButton();
    showMessage(currentCopy().disabled);
  }

  async function togglePush() {
    if (busy) return;
    busy = true;
    statusMessage = "";
    paintButton();
    try {
      if (enabled) await disablePush();
      else await enablePush();
    } catch (error) {
      statusMessage = currentCopy().failed;
      paintButton();
      showMessage(statusMessage);
    } finally {
      busy = false;
      paintButton();
    }
  }

  window.addEventListener("barber-auth-changed", () => {
    const token = readToken();
    lastToken = token;
    ensureButton();
    if (token) refreshStatus();
  });

  window.addEventListener("focus", refreshStatus);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshStatus();
  });

  // Header controls are static; check auth infrequently instead of observing the full dashboard DOM.
  window.setInterval(() => {
    const token = readToken();
    if (token !== lastToken) {
      lastToken = token;
      ensureButton();
      if (token) refreshStatus();
      else {
        enabled = false;
        ensureButton();
      }
    } else if (button && !button.isConnected) {
      ensureButton();
    }
  }, 12000);

  document.addEventListener("click", (event) => {
    if (event.target && event.target.closest && event.target.closest("[data-locale]")) {
      window.setTimeout(paintButton, 0);
    }
  }, true);

  window.setTimeout(() => {
    ensureButton();
    refreshStatus();
  }, 500);
})();
</script>

"""


_BARBER_PUSH_SERVICE_WORKER = r"""
const BARBER_HOME = "/barber";
self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; }
  catch (_) { payload = { body: event.data ? event.data.text() : "A new appointment was booked." }; }
  const title = payload.title || "New booking · Barber Hacen";
  event.waitUntil(self.registration.showNotification(title, {
    body: payload.body || "A new appointment has just been booked.",
    icon: "/barber-icon.svg",
    badge: "/barber-icon.svg",
    tag: payload.tag || ("barber-booking-" + Date.now()),
    renotify: true,
    requireInteraction: true,
    silent: false,
    vibrate: Array.isArray(payload.vibrate) ? payload.vibrate : [250, 120, 250, 120, 550],
    data: { url: payload.url || BARBER_HOME }
  }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL((event.notification.data && event.notification.data.url) || BARBER_HOME, self.location.origin).href;
  event.waitUntil(clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (windows) => {
    for (const client of windows) {
      if ("focus" in client) {
        try {
          if ("navigate" in client && client.url !== target) await client.navigate(target);
          return client.focus();
        } catch (_) {}
      }
    }
    return clients.openWindow(target);
  }));
});

"""



_BARBER_SCROLL_STYLE = r"""
<style id="barber-dashboard-scroll-fix">
html, body {
  height: auto !important;
  min-height: 100% !important;
  overflow-x: hidden !important;
  overflow-y: auto !important;
  -webkit-overflow-scrolling: touch !important;
  overscroll-behavior-y: auto !important;
}
body { min-height: 100vh !important; }
#app, #root, #barber-app, #barber-root, main,
.dashboard, .dashboard-shell, .dashboard-layout,
.admin-dashboard, .admin-shell, .admin-layout,
.barber-dashboard, .barber-shell, .barber-layout {
  max-height: none !important;
}
.barber-portal-page #action-modal {
  position: fixed !important;
  inset: 0 !important;
  z-index: 10000 !important;
  align-items: center;
  justify-content: center;
}
.barber-portal-page #action-modal.open {
  display: flex !important;
}
.barber-portal-page #action-modal .modal-panel {
  position: relative !important;
  max-height: 88dvh !important;
  overflow: hidden !important;
}
.barber-portal-page #action-modal .modal-body {
  min-height: 0 !important;
  overflow-x: hidden !important;
  overflow-y: auto !important;
  -webkit-overflow-scrolling: touch !important;
}
</style>
"""

_BARBER_SCROLL_SCRIPT = r"""
<script id="barber-dashboard-scroll-unlock">
(() => {
  const unlockDashboardScroll = () => {
    const root = document.documentElement;
    const body = document.body;
    if (!body) return;
    for (const el of [root, body]) {
      el.style.setProperty('height', 'auto', 'important');
      el.style.setProperty('overflow-y', 'auto', 'important');
      el.style.setProperty('overflow-x', 'hidden', 'important');
    }
    const nodes = document.querySelectorAll('body *');
    for (const el of nodes) {
      if (el === body || el === root) continue;

      // Modal overlays and their panels must retain their fixed positioning.
      // The action modal is used by Edit Service and Add Service.
      if (el.matches('.modal-overlay, .modal-panel, #action-modal, #barber-modal, .toast-container')) continue;

      const style = getComputedStyle(el);
      const clipped = style.overflowY === 'hidden' || style.overflowY === 'clip';
      const tallShell = el.clientHeight >= Math.max(240, window.innerHeight * 0.62);
      const className = typeof el.className === 'string' ? el.className : '';
      const namedShell = /barber|dashboard|admin|app-root|^root$/i.test((el.id || '') + ' ' + className);
      const outerShell = el.parentElement === body;
      const largeFixedShell = style.position === 'fixed' && tallShell && (namedShell || outerShell);
      const overflowingShell = clipped && el.scrollHeight > el.clientHeight + 3 && (tallShell || namedShell || outerShell);
      if (overflowingShell || largeFixedShell) {
        el.style.setProperty('overflow-y', 'auto', 'important');
        el.style.setProperty('overscroll-behavior-y', 'contain', 'important');
        if (largeFixedShell) {
          el.style.setProperty('position', 'relative', 'important');
          el.style.setProperty('height', 'auto', 'important');
          el.style.setProperty('max-height', 'none', 'important');
        }
      }
    }
  };
  unlockDashboardScroll();
  window.addEventListener('load', unlockDashboardScroll, { once: true });
  window.addEventListener('resize', unlockDashboardScroll, { passive: true });
  if (document.body) {
    new MutationObserver(unlockDashboardScroll).observe(document.body, {
      childList: true,
      subtree: true
    });
  }
})();
</script>
"""

_CUSTOMER_HEADER_SCRIPT = r"""
<script id="customer-hide-barber-shortcut">
(() => {
  const isBarberPath = (value) => {
    if (!value) return false;
    try {
      const path = new URL(value, window.location.origin).pathname.replace(/\/+$/, '');
      return path === '/barber';
    } catch (_) {
      return value === '/barber' || value.startsWith('/barber?') || value.startsWith('/barber#');
    }
  };
  const removeBarberShortcut = () => {
    // The customer header is populated later by app.js. Remove its generated
    // button by ID and label whenever the header is re-rendered.
    const topbar = document.getElementById('topbar-actions');
    if (topbar) {
      topbar.querySelectorAll('#btn-open-barber').forEach((el) => el.remove());
      topbar.querySelectorAll('button').forEach((el) => {
        const label = (el.textContent || '').trim().toLowerCase();
        if (label === 'barber' || label === 'barber studio') el.remove();
      });
    }
    document.querySelectorAll('a[href], [data-href]').forEach((el) => {
      const href = el.getAttribute('href') || el.getAttribute('data-href') || '';
      if (isBarberPath(href)) el.remove();
    });
    document.querySelectorAll('button[onclick], [role="link"][onclick]').forEach((el) => {
      const action = el.getAttribute('onclick') || '';
      if (action.includes('/barber')) el.remove();
    });
  };
  removeBarberShortcut();
  if (document.documentElement) {
    new MutationObserver(removeBarberShortcut).observe(document.documentElement, {
      childList: true,
      subtree: true
    });
  }
})();
</script>
"""


_QAZA_NOTICE_SCRIPT = r"""
<style id="qaza-warning-popup-style">
#qaza-warning-overlay {
  position: fixed;
  inset: 0;
  z-index: 2147483000;
  display: grid;
  place-items: center;
  padding: 18px;
  background: rgba(4, 6, 10, .82);
  -webkit-backdrop-filter: blur(14px);
  backdrop-filter: blur(14px);
  opacity: 0;
  animation: qazaWarningFadeIn .28s ease forwards;
}
@keyframes qazaWarningFadeIn { to { opacity: 1; } }
#qaza-warning-card {
  position: relative;
  width: min(500px, 100%);
  max-height: min(92dvh, 850px);
  overflow: auto;
  padding: 30px clamp(18px, 5vw, 34px) 26px;
  border: 1px solid rgba(212, 175, 122, .36);
  border-radius: 24px;
  color: #f4f0e9;
  text-align: center;
  background:
    radial-gradient(ellipse at 50% 0%, rgba(212,175,122,.12), transparent 52%),
    linear-gradient(145deg, #171b24, #0e1118);
  box-shadow: 0 30px 100px rgba(0,0,0,.56), inset 0 1px 0 rgba(255,255,255,.045);
  transform: translateY(14px) scale(.985);
  animation: qazaWarningCardIn .34s cubic-bezier(.2,.8,.2,1) .04s forwards;
}
@keyframes qazaWarningCardIn { to { transform: translateY(0) scale(1); } }
#qaza-warning-close {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 2;
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1px solid rgba(255,255,255,.12);
  border-radius: 50%;
  color: #f7f2e9;
  background: rgba(255,255,255,.07);
  font: inherit;
  font-size: 23px;
  line-height: 1;
  cursor: pointer;
  transition: background .18s ease, border-color .18s ease, transform .18s ease;
}
#qaza-warning-close:hover {
  background: rgba(255,255,255,.14);
  border-color: rgba(255,255,255,.25);
  transform: rotate(90deg);
}
#qaza-warning-kicker {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin: 0 auto 12px;
  padding: 7px 12px;
  border: 1px solid rgba(239,85,85,.25);
  border-radius: 999px;
  color: #ff9999;
  background: rgba(214,55,55,.09);
  font-size: .74rem;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
}
#qaza-warning-title {
  margin: 0 auto 10px;
  max-width: 390px;
  color: #f6eee2;
  font-size: clamp(1.2rem, 4vw, 1.55rem);
  font-weight: 750;
  line-height: 1.55;
}
#qaza-warning-copy {
  margin: 0 auto 19px;
  max-width: 390px;
  color: #b7bbc5;
  font-size: .91rem;
  line-height: 1.85;
}
#qaza-warning-image-frame {
  position: relative;
  width: min(100%, 310px);
  aspect-ratio: 1 / 1;
  margin: 0 auto 22px;
  overflow: hidden;
  border: 1px solid rgba(255,255,255,.12);
  border-radius: 19px;
  background: #090b10;
  box-shadow: 0 16px 38px rgba(0,0,0,.36);
}
#qaza-warning-image {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
#qaza-warning-mark {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 2;
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  border: 2px solid rgba(255,255,255,.92);
  border-radius: 50%;
  color: #fff;
  background: #d93636;
  box-shadow: 0 5px 18px rgba(0,0,0,.38), 0 0 18px rgba(217,54,54,.34);
  font: 800 34px/1 Arial, sans-serif;
}
#qaza-warning-image-frame::after {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(180deg, rgba(0,0,0,.08), transparent 35%, rgba(0,0,0,.1));
}

#qaza-warning-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
}
#qaza-warning-understood {
  min-width: 170px;
  min-height: 47px;
  padding: 11px 24px;
  border: 1px solid rgba(244,213,169,.65);
  border-radius: 13px;
  color: #17120c;
  background: linear-gradient(140deg, #e7c795, #c49a62);
  box-shadow: 0 8px 22px rgba(0,0,0,.22);
  font: inherit;
  font-size: .9rem;
  font-weight: 750;
  cursor: pointer;
  transition: transform .18s ease, filter .18s ease;
}
#qaza-warning-understood:hover {
  filter: brightness(1.07);
  transform: translateY(-1px);
}
#qaza-warning-understood:focus-visible,
#qaza-warning-close:focus-visible {
  outline: 3px solid rgba(231,199,149,.65);
  outline-offset: 3px;
}
@media (max-width: 520px) {
  #qaza-warning-overlay { padding: 12px; }
  #qaza-warning-card { padding: 27px 17px 21px; border-radius: 20px; }
  #qaza-warning-image-frame { width: min(100%, 270px); margin-bottom: 18px; }
  #qaza-warning-copy { font-size: .85rem; margin-bottom: 15px; }
}
@media (prefers-reduced-motion: reduce) {
  #qaza-warning-overlay, #qaza-warning-card { animation: none; opacity: 1; transform: none; }
}
</style>
<script id="qaza-warning-popup-script">
(() => {
  if (window.location.pathname === '/barber' || window.location.pathname.startsWith('/barber/')) return;
  if (document.getElementById('qaza-warning-overlay')) return;

  const copy = {
    ar: {
      kicker: 'تنبيه بخصوص قصات الشعر',
      title: 'عذرًا، لا نقدّم هذا النوع من قصّات الشعر',
      body: 'نعتذر، خدمة الحلاقة لدينا لا تشمل هذا النمط. شكرًا لتفهمكم.',
      close: 'فهمت، متابعة',
      closeLabel: 'إغلاق التنبيه'
    },
    fr: {
      kicker: 'Information sur les coupes',
      title: 'Désolé, nous ne proposons pas ce type de coupe',
      body: 'Ce style ne fait pas partie des coupes proposées chez Barber Hacen. Merci de votre compréhension.',
      close: 'Compris, continuer',
      closeLabel: 'Fermer cet avertissement'
    },
    en: {
      kicker: 'Haircut notice',
      title: "Sorry, we don't offer this type of haircut",
      body: 'This style is not among the haircuts offered at Barber Hacen. Thank you for your understanding.',
      close: 'Understood, continue',
      closeLabel: 'Close this notice'
    }
  };

  const getLocale = () => {
    const lang = (document.documentElement.lang || 'en').toLowerCase();
    return lang.startsWith('ar') ? 'ar' : lang.startsWith('fr') ? 'fr' : 'en';
  };

  const overlay = document.createElement('div');
  overlay.id = 'qaza-warning-overlay';
  overlay.innerHTML =
    "<section id='qaza-warning-card' role='dialog' aria-modal='true' aria-labelledby='qaza-warning-title' aria-describedby='qaza-warning-copy'>" +
      "<button id='qaza-warning-close' type='button' data-qaza-dismiss aria-label='Close'>×</button>" +
      "<div id='qaza-warning-kicker'></div>" +
      "<h2 id='qaza-warning-title'></h2>" +
      "<p id='qaza-warning-copy'></p>" +
      "<div id='qaza-warning-image-frame'>" +
        "<img id='qaza-warning-image' alt='Example of a partially shaved haircut marked with a red cross' loading='eager' decoding='async'>" +
        "<span id='qaza-warning-mark' aria-hidden='true'>×</span>" +
      "</div>" +
      "<div id='qaza-warning-actions'><button id='qaza-warning-understood' type='button' data-qaza-dismiss></button></div>" +
    "</section>";

  const localize = () => {
    const locale = getLocale();
    const text = copy[locale];
    overlay.dir = locale === 'ar' ? 'rtl' : 'ltr';
    overlay.querySelector('#qaza-warning-kicker').textContent = text.kicker;
    overlay.querySelector('#qaza-warning-title').textContent = text.title;
    overlay.querySelector('#qaza-warning-copy').textContent = text.body;
    overlay.querySelector('#qaza-warning-understood').textContent = text.close;
    overlay.querySelector('#qaza-warning-close').setAttribute('aria-label', text.closeLabel);
  };

  const image = overlay.querySelector('#qaza-warning-image');
  const imageSources = [
    'https://i.pinimg.com/736x/8c/ef/33/8cef336bb259ca25318c61c39ea617f3.jpg',
    'https://www.newsroom.info/UploadCache/libfiles/19/8/800x450o/290.jpg',
    'https://pbs.twimg.com/media/D92HZKzWsAYcu9M.jpg'
  ];
  let imageSourceIndex = 0;
  image.src = imageSources[imageSourceIndex];
  image.addEventListener('error', () => {
    imageSourceIndex += 1;
    if (imageSourceIndex < imageSources.length) image.src = imageSources[imageSourceIndex];
  });

  const previousBodyOverflow = document.body.style.overflow;
  const previousRootOverflow = document.documentElement.style.overflow;
  const close = () => {
    overlay.remove();
    document.body.style.overflow = previousBodyOverflow;
    document.documentElement.style.overflow = previousRootOverflow;
    document.removeEventListener('keydown', onKeyDown);
  };
  const onKeyDown = (event) => {
    if (event.key === 'Escape') close();
  };

  overlay.querySelectorAll('[data-qaza-dismiss]').forEach((button) => {
    button.addEventListener('click', close);
  });
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay) close();
  });

  localize();
  document.body.appendChild(overlay);
  document.body.style.overflow = 'hidden';
  document.addEventListener('keydown', onKeyDown);
  overlay.querySelector('#qaza-warning-close').focus();

  document.addEventListener('click', (event) => {
    if (event.target.closest && event.target.closest('[data-locale]')) {
      window.setTimeout(localize, 0);
    }
  }, true);
  new MutationObserver(localize).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['lang']
  });
})();
</script>
"""
_BARBER_NOTIFICATION_STYLE = r"""

<style id="barber-notification-sound-style">
#barber-notification-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex: 0 0 auto;
  min-height: 40px;
  margin-inline-start: auto;
  padding: 0 13px;
  border: 1px solid rgba(212,175,122,.42);
  border-radius: 999px;
  background: rgba(212,175,122,.10);
  color: #f0d5ad;
  font: inherit;
  font-size: .76rem;
  font-weight: 700;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
  transition: background .18s ease, border-color .18s ease, color .18s ease, transform .18s ease;
}
#barber-notification-toggle:hover {
  border-color: rgba(240,213,173,.78);
  background: rgba(212,175,122,.17);
  transform: translateY(-1px);
}
#barber-notification-toggle.is-enabled {
  border-color: rgba(111,203,157,.48);
  background: rgba(60,150,103,.15);
  color: #a9edc6;
}
#barber-notification-toggle:focus-visible {
  outline: 2px solid #e5c18c;
  outline-offset: 3px;
}
#barber-notification-toggle:disabled {
  opacity: .5;
  cursor: not-allowed;
  transform: none;
}
#barber-notification-toggle .barber-sound-icon {
  display: inline-grid;
  place-items: center;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: rgba(212,175,122,.13);
  font-size: 13px;
}
#barber-notification-toggle.is-enabled .barber-sound-icon {
  background: rgba(111,203,157,.16);
}
#barber-new-booking-toast {
  position: fixed;
  z-index: 12000;
  inset-inline-end: 18px;
  bottom: max(18px, env(safe-area-inset-bottom));
  width: min(360px, calc(100vw - 36px));
  padding: 14px 16px;
  border: 1px solid rgba(212,175,122,.38);
  border-radius: 16px;
  background: rgba(17,20,27,.96);
  color: #f4eee4;
  box-shadow: 0 16px 44px rgba(0,0,0,.38);
  font: inherit;
  font-size: .88rem;
  line-height: 1.55;
  opacity: 0;
  transform: translateY(9px);
  transition: opacity .2s ease, transform .2s ease;
  pointer-events: none;
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
}
#barber-new-booking-toast.is-visible {
  opacity: 1;
  transform: translateY(0);
}
@media (max-width: 520px) {
  #barber-notification-toggle {
    min-height: 36px;
    gap: 6px;
    padding: 0 9px;
    font-size: .67rem;
  }
  #barber-notification-toggle .barber-sound-icon {
    width: 17px;
    height: 17px;
  }
  .barber-portal-page #barber-modal .modal-header {
    gap: 8px;
  }
}
</style>

"""

_BARBER_NOTIFICATION_SCRIPT = r"""

<script id="barber-notification-sound-script">
(() => {
  if (window.__barberOrderSoundInstalled) return;
  window.__barberOrderSoundInstalled = true;

  const TOKEN_KEY = 'lumiere_auth_token';
  const POLL_MS = 10000;
  const labels = {
    ar: {
      enable: 'تفعيل صوت الحجوزات',
      enabled: 'الصوت مفعّل',
      disable: 'إيقاف الصوت',
      unavailable: 'الصوت غير مدعوم',
      one: 'وصل حجز جديد',
      many: 'حجوزات جديدة'
    },
    fr: {
      enable: 'Activer le son',
      enabled: 'Son activé',
      disable: 'Désactiver le son',
      unavailable: 'Son non disponible',
      one: 'Nouvelle réservation reçue',
      many: 'nouvelles réservations'
    },
    en: {
      enable: 'Enable order sound',
      enabled: 'Sound is on',
      disable: 'Turn sound off',
      unavailable: 'Sound unavailable',
      one: 'New booking received',
      many: 'new bookings'
    }
  };

  let activeToken = '';
  let baselineReady = false;
  let requestInFlight = false;
  let soundEnabled = false;
  let audioContext = null;
  let button = null;
  let toastTimer = null;
  const seenBookingIds = new Set();

  const locale = () => {
    const value = (document.documentElement.lang || 'en').toLowerCase();
    return value.startsWith('ar') ? 'ar' : value.startsWith('fr') ? 'fr' : 'en';
  };

  const copy = () => labels[locale()];

  const readToken = () => {
    try {
      return localStorage.getItem(TOKEN_KEY) || '';
    } catch (_) {
      return '';
    }
  };

  const updateButton = () => {
    if (!button) return;
    const text = copy();
    const isArmed = soundEnabled && audioContext && audioContext.state === 'running';
    button.classList.toggle('is-enabled', Boolean(isArmed));
    button.setAttribute('aria-pressed', String(Boolean(isArmed)));
    button.innerHTML =
      '<span class="barber-sound-icon" aria-hidden="true">' + (isArmed ? '♫' : '♪') + '</span>' +
      '<span>' + (isArmed ? text.enabled : text.enable) + '</span>';
    button.title = isArmed ? text.disable : text.enable;
  };

  const hideButton = () => {
    if (button) {
      button.remove();
      button = null;
    }
  };

  const ensureButton = () => {
    const header = document.querySelector('#barber-modal .modal-header');
    if (!header) return;
    const closeButton = document.getElementById('barber-modal-close');

    if (!button) {
      button = document.createElement('button');
      button.type = 'button';
      button.id = 'barber-notification-toggle';
      button.addEventListener('click', toggleSound);
    }
    if (!button.isConnected) {
      if (closeButton && closeButton.parentElement === header) {
        header.insertBefore(button, closeButton);
      } else {
        header.appendChild(button);
      }
    }
    updateButton();
  };

  const playChime = () => {
    if (!soundEnabled || !audioContext || audioContext.state !== 'running') return;

    // A brighter, repeated five-second alert. The browser/device volume still
    // controls the final output level.
    const now = audioContext.currentTime;
    const notes = [
      { frequency: 784, offset: 0, duration: 0.28 },
      { frequency: 988, offset: 0.22, duration: 0.28 },
      { frequency: 1174, offset: 0.44, duration: 0.34 },
      { frequency: 988, offset: 0.86, duration: 0.28 },
      { frequency: 1174, offset: 1.08, duration: 0.38 }
    ];

    for (let repeat = 0; repeat < 3; repeat += 1) {
      const cycleOffset = repeat * 1.62;
      notes.forEach((note) => {
        const start = now + cycleOffset + note.offset;
        const oscillator = audioContext.createOscillator();
        const overtone = audioContext.createOscillator();
        const gain = audioContext.createGain();
        const overtoneGain = audioContext.createGain();

        oscillator.type = 'sine';
        oscillator.frequency.setValueAtTime(note.frequency, start);
        overtone.type = 'triangle';
        overtone.frequency.setValueAtTime(note.frequency * 2, start);

        gain.gain.setValueAtTime(0.0001, start);
        gain.gain.exponentialRampToValueAtTime(0.21, start + 0.025);
        gain.gain.setValueAtTime(0.16, start + note.duration * 0.48);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + note.duration);

        overtoneGain.gain.setValueAtTime(0.0001, start);
        overtoneGain.gain.exponentialRampToValueAtTime(0.035, start + 0.03);
        overtoneGain.gain.exponentialRampToValueAtTime(0.0001, start + note.duration * 0.82);

        oscillator.connect(gain);
        gain.connect(audioContext.destination);
        overtone.connect(overtoneGain);
        overtoneGain.connect(audioContext.destination);

        oscillator.start(start);
        overtone.start(start);
        oscillator.stop(start + note.duration + 0.02);
        overtone.stop(start + note.duration);
      });
    }
  };

  async function toggleSound() {
    if (soundEnabled) {
      soundEnabled = false;
      updateButton();
      return;
    }

    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) {
      if (button) {
        button.disabled = true;
        button.textContent = copy().unavailable;
      }
      return;
    }

    try {
      if (!audioContext || audioContext.state === 'closed') {
        audioContext = new AudioContextClass();
      }
      await audioContext.resume();
      if (audioContext.state !== 'running') {
        throw new Error('Browser audio is still blocked');
      }
      soundEnabled = true;
      updateButton();
      playChime();
    } catch (_) {
      soundEnabled = false;
      updateButton();
    }
  }

  const showNewBookingToast = (bookings) => {
    const text = copy();
    const toast = document.createElement('div');
    toast.id = 'barber-new-booking-toast';
    toast.setAttribute('role', 'status');
    toast.setAttribute('aria-live', 'polite');
    toast.dir = locale() === 'ar' ? 'rtl' : 'ltr';

    if (bookings.length === 1) {
      const reference = bookings[0].ref_code || bookings[0].id || '';
      toast.textContent = text.one + (reference ? ' · ' + String(reference) : '');
    } else {
      toast.textContent = String(bookings.length) + ' ' + text.many;
    }

    const previous = document.getElementById('barber-new-booking-toast');
    if (previous) previous.remove();
    document.body.appendChild(toast);
    window.requestAnimationFrame(() => toast.classList.add('is-visible'));
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      toast.classList.remove('is-visible');
      window.setTimeout(() => toast.remove(), 250);
    }, 6500);
  };

  const resetSession = () => {
    activeToken = '';
    baselineReady = false;
    seenBookingIds.clear();
    soundEnabled = false;
    hideButton();
    if (audioContext && audioContext.state !== 'closed') {
      audioContext.close().catch(() => {});
    }
    audioContext = null;
  };

  const bookingKey = (booking) => {
    if (!booking) return '';
    const value = booking.id !== undefined && booking.id !== null
      ? booking.id
      : booking.ref_code;
    return value === undefined || value === null ? '' : String(value);
  };

  async function pollBookings() {
    if (requestInFlight || !navigator.onLine) return;
    const token = readToken();

    if (!token) {
      if (activeToken) resetSession();
      return;
    }

    if (token !== activeToken) {
      resetSession();
      activeToken = token;
    }

    requestInFlight = true;
    try {
      const response = await fetch('/api/barber/bookings', {
        method: 'GET',
        headers: {
          'Authorization': 'Bearer ' + token,
          'Accept': 'application/json'
        },
        credentials: 'same-origin',
        cache: 'no-store'
      });

      if (response.status === 401 || response.status === 403) {
        resetSession();
        return;
      }
      if (!response.ok) return;

      const payload = await response.json();
      if (payload.ok === false || !Array.isArray(payload.bookings)) return;

      ensureButton();

      if (!baselineReady) {
        payload.bookings.forEach((booking) => {
          const key = bookingKey(booking);
          if (key) seenBookingIds.add(key);
        });
        baselineReady = true;
        return;
      }

      const newBookings = [];
      payload.bookings.forEach((booking) => {
        const key = bookingKey(booking);
        if (!key || seenBookingIds.has(key)) return;
        seenBookingIds.add(key);
        newBookings.push(booking);
      });

      if (newBookings.length) {
        if (soundEnabled && audioContext) {
          if (audioContext.state === 'running') {
            playChime();
          } else {
            audioContext.resume().then(() => {
              if (soundEnabled) playChime();
            }).catch(() => {});
          }
        }
        showNewBookingToast(newBookings);
      }
    } catch (_) {
      // Network interruptions are retried on the next polling cycle.
    } finally {
      requestInFlight = false;
    }
  }

  document.addEventListener('click', (event) => {
    if (event.target && event.target.closest && event.target.closest('[data-locale]')) {
      window.setTimeout(updateButton, 0);
    }
  }, true);

  window.addEventListener('focus', pollBookings);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) pollBookings();
  });

  window.setInterval(pollBookings, POLL_MS);
  window.setTimeout(pollBookings, 1200);
})();
</script>

"""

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
    if "</head>" in html:
        html = html.replace("</head>", _BARBER_PERFORMANCE_PROFILE + "</head>", 1)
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



@app.middleware("http")
async def _barber_static_asset_optimizations(request: _BarberRequest, call_next):
    response = await call_next(request)
    path = request.url.path
    is_studio = path.endswith("/static/js/studio3d.js")
    is_app = path.endswith("/static/js/app.js")
    is_api = path.endswith("/static/js/api.js")
    if response.status_code != 200 or not (is_studio or is_app or is_api):
        return response

    body = getattr(response, "body", None)
    if body is None:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
        body = b"".join(chunks)

    source = body.decode("utf-8", errors="replace")
    try:
        if is_studio:
            source = _barber_optimize_studio3d(source)
        elif is_app:
            source = _barber_optimize_app_startup(source)
        elif is_api:
            source = _barber_optimize_api_requests(source)
    except Exception:
        _barber_push_logger.exception("Could not apply mobile performance patch to %s.", path)

    headers = {
        key: value
        for key, value in response.headers.items()
        if key.lower() not in {"content-length", "content-encoding", "etag", "last-modified"}
    }
    headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=86400"
    return _BarberUIResponse(
        content=source,
        status_code=response.status_code,
        headers=headers,
        background=getattr(response, "background", None),
        media_type=response.media_type or "application/javascript",
    )


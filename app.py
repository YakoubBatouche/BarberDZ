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


_legacy_fetch_timeout_guard = '''        if fetch_old not in api_js:
            raise RuntimeError("Could not locate the API fetch request for timeout handling.")'''
_safe_fetch_timeout_guard = '''        if fetch_old not in api_js and "const controller = new AbortController();" not in api_js:
            raise RuntimeError("Could not locate the API fetch request for timeout handling.")'''
if _legacy_fetch_timeout_guard not in _source:
    raise RuntimeError("Could not safely detect the legacy API timeout patch.")
_source = _source.replace(_legacy_fetch_timeout_guard, _safe_fetch_timeout_guard, 1)

_legacy_barber_login_guard = '''        if login_count != 1:
            raise RuntimeError("Could not safely patch the barber login submit handler.")'''
_safe_barber_login_guard = '''        if login_count != 1 and "const loginForm = document.getElementById('barber-login-form')" not in js:
            raise RuntimeError("Could not safely patch the barber login submit handler.")'''
if _legacy_barber_login_guard not in _source:
    raise RuntimeError("Could not safely detect the legacy barber login patch.")
_source = _source.replace(_legacy_barber_login_guard, _safe_barber_login_guard, 1)

exec(compile(_source, str(Path(__file__).resolve()), "exec"), globals())


def _patch_barber_booking_assets():
    """Keep the barber order list in sync with the same uncached feed used by alerts."""
    import logging as _booking_patch_logging

    _logger = _booking_patch_logging.getLogger("barber.booking-ui")
    _runtime_root = Path("/tmp/lumiere-barber-runtime")
    _app_js_path = _runtime_root / "static" / "js" / "app.js"
    _api_js_path = _runtime_root / "static" / "js" / "api.js"

    if _app_js_path.is_file():
        _js = _app_js_path.read_text(encoding="utf-8")
        _js = _js.replace(
            "barberFilter: 'upcoming', // 'all' | 'upcoming' | 'today' | 'cancelled' | 'completed'",
            "barberFilter: 'all', // Show new and existing bookings by default.",
            1,
        )
        _js = _js.replace(
            "const todayIso = new Date().toISOString().slice(0, 10);",
            """const localToday = new Date();
  const todayIso = [
    localToday.getFullYear(),
    String(localToday.getMonth() + 1).padStart(2, '0'),
    String(localToday.getDate()).padStart(2, '0'),
  ].join('-');""",
            1,
        )
        _js = _js.replace(
            "  const filtered = state.barberBookings.filter((b) => {\n"
            "    if (state.barberFilter === 'today' && !(b.booking_date === todayIso && b.status === 'confirmed')) return false;\n"
            "    if (state.barberFilter === 'upcoming' && !(b.booking_date >= todayIso && b.status === 'confirmed')) return false;\n"
            "    if (state.barberFilter === 'cancelled' && !b.status.startsWith('cancelled')) return false;\n"
            "    if (state.barberFilter === 'completed' && b.status !== 'completed') return false;",
            """  const orderedBookings = [...state.barberBookings].sort((a, b) => Number(b.id || 0) - Number(a.id || 0));
  const filtered = orderedBookings.filter((b) => {
    const bookingDate = String(b.booking_date || '').slice(0, 10);
    const bookingStatus = String(b.status || '').toLowerCase();
    if (state.barberFilter === 'today' && !(bookingDate === todayIso && bookingStatus === 'confirmed')) return false;
    if (state.barberFilter === 'upcoming' && !(bookingDate >= todayIso && bookingStatus === 'confirmed')) return false;
    if (state.barberFilter === 'cancelled' && !bookingStatus.startsWith('cancelled')) return false;
    if (state.barberFilter === 'completed' && bookingStatus !== 'completed') return false;""",
            1,
        )
        _listener_marker = "\ninit();"
        _listener = """
if (!window.__barberNewBookingUiListener) {
  window.__barberNewBookingUiListener = true;
  window.addEventListener('barber-new-bookings', async () => {
    if (!state.user || state.user.role !== 'barber') return;
    state.barberTab = 'bookings';
    state.barberFilter = 'all';
    try {
      await refreshBarberData();
      renderBarberModal();
      window.dispatchEvent(new Event('barber-dashboard-rendered'));
    } catch (error) {
      showToast(error.message || 'A new booking arrived, but the list could not refresh.', true);
    }
  });
}

init();"""
        if _listener_marker in _js and "barber-new-bookings" not in _js:
            _js = _js.replace(_listener_marker, "\n" + _listener, 1)
        _chair_click_old = "onChairClick: () => openBookingSheet(),"
        _chair_click_new = "onChairClick: () => (typeof window.showQazaWarning === 'function' ? window.showQazaWarning(() => openBookingSheet()) : openBookingSheet()),"
        if _chair_click_old in _js:
            _js = _js.replace(_chair_click_old, _chair_click_new, 1)
        elif _chair_click_new not in _js:
            _logger.warning("Could not locate the 3D chair booking callback for the haircut notice.")
        _app_js_path.write_text(_js, encoding="utf-8")

    if _api_js_path.is_file():
        _api_js = _api_js_path.read_text(encoding="utf-8")
        _fetch_options = """      credentials: 'same-origin',
      signal: controller.signal,
    });"""
        _fetch_options_fresh = """      credentials: 'same-origin',
      cache: options.cache || 'no-store',
      signal: controller.signal,
    });"""
        if _fetch_options in _api_js and "cache: options.cache || 'no-store'" not in _api_js:
            _api_js = _api_js.replace(_fetch_options, _fetch_options_fresh, 1)
        _api_js_path.write_text(_api_js, encoding="utf-8")

    _logger.info("Applied uncached barber bookings, newest-first order visibility, and live dashboard refresh.")



_patch_barber_booking_assets()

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




# Client PWA + reservation reminder push notifications.
import asyncio as _client_push_asyncio
import urllib.request as _client_push_urllib
import urllib.error as _client_push_urllib_error
from datetime import datetime as _client_push_datetime, timedelta as _client_push_timedelta
from zoneinfo import ZoneInfo as _client_push_zoneinfo

def _require_client_for_push(request: _BarberRequest):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    token = token or request.cookies.get("lumiere_token", "")
    user = _barber_push_db.get_user_by_token(token)
    if not user:
        raise _BarberHTTPException(status_code=401, detail="Please sign in to enable reservation reminders.")
    if user.get("role") != "client":
        raise _BarberHTTPException(status_code=403, detail="Client account required.")
    return user


def _ensure_client_push_schema():
    with _barber_push_db.get_connection() as conn:
        if _barber_push_db.is_postgres():
            conn.execute("""
                CREATE TABLE IF NOT EXISTS client_push_subscriptions (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    endpoint TEXT NOT NULL UNIQUE,
                    subscription_json TEXT NOT NULL,
                    locale TEXT NOT NULL DEFAULT 'ar',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS client_push_reminder_events (
                    booking_id BIGINT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                    reminder_type TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    PRIMARY KEY (booking_id, reminder_type)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS client_push_confirmation_events (
                    booking_id BIGINT PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
                    due_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    claimed_at TEXT,
                    sent_at TEXT
                )
            """)
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS client_push_subscriptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    endpoint TEXT NOT NULL UNIQUE,
                    subscription_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS client_push_reminder_events (
                    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                    reminder_type TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    PRIMARY KEY (booking_id, reminder_type)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS client_push_confirmation_events (
                    booking_id INTEGER PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
                    due_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    claimed_at TEXT,
                    sent_at TEXT
                )
            """)
        if _barber_push_db.is_postgres():
            conn.execute("""
                ALTER TABLE client_push_subscriptions
                ADD COLUMN IF NOT EXISTS locale TEXT NOT NULL DEFAULT 'ar'
            """)
        else:
            columns = conn.execute(
                "PRAGMA table_info(client_push_subscriptions)"
            ).fetchall()
            if not any(str(row["name"]) == "locale" for row in columns):
                conn.execute("""
                    ALTER TABLE client_push_subscriptions
                    ADD COLUMN locale TEXT NOT NULL DEFAULT 'ar'
                """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_client_push_user
            ON client_push_subscriptions (user_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_client_push_confirmation_due
            ON client_push_confirmation_events (status, due_at)
        """)


def _client_push_locale(value):
    locale = str(value or "ar").strip().lower().split("-", 1)[0]
    return locale if locale in ("ar", "fr", "en") else "ar"


def _client_push_appointment_label(booking_date, booking_time, locale):
    date_label = str(booking_date or "").strip()
    time_label = str(booking_time or "").strip()
    if locale == "ar":
        return date_label + " على الساعة " + time_label
    if locale == "fr":
        return "le " + date_label + " à " + time_label
    return "on " + date_label + " at " + time_label


def _client_push_copy(kind, appointment_label, locale):
    if locale == "ar":
        if kind == "thank_you":
            return {
                "title": "شكراً لحجز موعدك لدى BarberDZ!",
                "body": "تم تأكيد موعدك " + appointment_label + ". نتطلع إلى رؤيتك."
            }
        if kind == "24h":
            return {
                "title": "موعدك لدى BarberDZ غداً",
                "body": "تذكير: موعدك غداً " + appointment_label + "."
            }
        return {
            "title": "موعدك لدى BarberDZ بعد ساعتين",
            "body": "ننتظرك بعد ساعتين " + appointment_label + "."
        }

    if locale == "fr":
        if kind == "thank_you":
            return {
                "title": "Merci pour votre réservation !",
                "body": "Votre rendez-vous est confirmé " + appointment_label + ". Au plaisir de vous accueillir."
            }
        if kind == "24h":
            return {
                "title": "Votre rendez-vous BarberDZ est demain",
                "body": "Rappel : votre rendez-vous est prévu " + appointment_label + "."
            }
        return {
            "title": "Votre rendez-vous BarberDZ est dans 2 heures",
            "body": "Votre barbier vous attend " + appointment_label + "."
        }

    if kind == "thank_you":
        return {
            "title": "Thank you for your booking!",
            "body": "Your appointment is confirmed " + appointment_label + ". We look forward to seeing you."
        }
    if kind == "24h":
        return {
            "title": "Your BarberDZ appointment is tomorrow",
            "body": "A reminder for your appointment " + appointment_label + "."
        }
    return {
        "title": "Your BarberDZ appointment is in 2 hours",
        "body": "Your barber is expecting you " + appointment_label + "."
    }


def _schedule_client_booking_thank_you(booking):
    booking_id = booking.get("id") if isinstance(booking, dict) else None
    booking_status = str(booking.get("status", "")).lower() if isinstance(booking, dict) else ""
    if not booking_id or booking_status != "confirmed":
        return False

    _ensure_client_push_schema()
    now = _client_push_datetime.now(tz=_client_push_zoneinfo("Africa/Algiers"))
    created_at = now.isoformat(timespec="seconds")
    due_at = (now + _client_push_timedelta(minutes=1)).isoformat(timespec="seconds")
    with _barber_push_db.get_connection() as conn:
        conn.execute("""
            INSERT INTO client_push_confirmation_events
                (booking_id, due_at, status, created_at, claimed_at, sent_at)
            VALUES (?, ?, 'pending', ?, NULL, NULL)
            ON CONFLICT (booking_id) DO NOTHING
        """, (booking_id, due_at, created_at))
    return True


@app.get("/api/push/public-key")
async def _client_push_public_key():
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    if not public_key:
        return _BarberJSONResponse(
            {"ok": False, "error": "Reservation reminders are not configured yet."},
            status_code=503,
        )
    return {"ok": True, "public_key": public_key}


@app.get("/api/push/status")
async def _client_push_status(request: _BarberRequest):
    user = _require_client_for_push(request)
    _ensure_client_push_schema()
    with _barber_push_db.get_connection() as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM client_push_subscriptions WHERE user_id = ?",
            (user["id"],),
        ).fetchone()["c"]
    configured = bool(
        _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
        and _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    )
    return {
        "ok": True,
        "enabled": int(count or 0) > 0,
        "subscription_count": int(count or 0),
        "configured": configured,
    }


@app.post("/api/push/subscribe")
async def _client_push_subscribe(request: _BarberRequest):
    user = _require_client_for_push(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    endpoint = str(data.get("endpoint", "")).strip()
    locale = _client_push_locale(data.get("locale", "ar"))
    keys = data.get("keys") if isinstance(data.get("keys"), dict) else {}
    p256dh = str(keys.get("p256dh", "")).strip()
    auth = str(keys.get("auth", "")).strip()
    if not endpoint.startswith("https://") or len(endpoint) > 4096 or not p256dh or not auth:
        return _BarberJSONResponse(
            {"ok": False, "error": "The browser returned an invalid notification subscription."},
            status_code=400,
        )
    if not (
        _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
        and _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    ):
        return _BarberJSONResponse(
            {"ok": False, "error": "Reservation reminders are not configured on the server."},
            status_code=503,
        )
    serialized = _barber_json.dumps(
        {"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
        separators=(",", ":"),
    )
    now = _barber_datetime.utcnow().isoformat(timespec="seconds")
    _ensure_client_push_schema()
    with _barber_push_db.get_connection() as conn:
        conn.execute("""
            INSERT INTO client_push_subscriptions
                (user_id, endpoint, subscription_json, locale, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (endpoint) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                subscription_json = EXCLUDED.subscription_json,
                locale = EXCLUDED.locale,
                updated_at = EXCLUDED.updated_at
        """, (user["id"], endpoint, serialized, locale, now, now))
    return {"ok": True, "subscribed": True}


@app.post("/api/push/unsubscribe")
async def _client_push_unsubscribe(request: _BarberRequest):
    user = _require_client_for_push(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    endpoint = str(data.get("endpoint", "")).strip()
    _ensure_client_push_schema()
    with _barber_push_db.get_connection() as conn:
        if endpoint:
            conn.execute(
                "DELETE FROM client_push_subscriptions WHERE user_id = ? AND endpoint = ?",
                (user["id"], endpoint),
            )
        else:
            conn.execute(
                "DELETE FROM client_push_subscriptions WHERE user_id = ?",
                (user["id"],),
            )
    return {"ok": True, "unsubscribed": True}


def _client_push_parse_appointment(row, tz):
    booking_date = str(row["booking_date"])
    booking_time = str(row["booking_time"]).strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return _client_push_datetime.strptime(booking_date + " " + booking_time, fmt).replace(tzinfo=tz)
        except ValueError:
            pass
    for fmt in ("%I:%M %p", "%I:%M%p"):
        try:
            return _client_push_datetime.strptime(booking_date + " " + booking_time, "%Y-%m-%d " + fmt).replace(tzinfo=tz)
        except ValueError:
            pass
    try:
        parsed = _client_push_datetime.fromisoformat(booking_date + "T" + booking_time)
        return parsed.replace(tzinfo=tz) if parsed.tzinfo is None else parsed.astimezone(tz)
    except Exception:
        return None


async def _client_push_send_subscription(subscription, payload, private_key_path):
    from pywebpush import webpush_async, WebPushException
    try:
        await webpush_async(
            subscription_info=subscription,
            data=_barber_json.dumps(payload, ensure_ascii=False),
            vapid_private_key=private_key_path,
            vapid_claims={
                "sub": _barber_os.environ.get(
                    "BARBER_PUSH_SUBJECT", "mailto:barber.hacen@barberdz.app"
                )
            },
            ttl=3600,
            timeout=12,
        )
        return True, False
    except WebPushException as exc:
        status = getattr(exc, "status_code", None)
        return False, status in (404, 410)
    except Exception:
        _barber_push_logger.exception("A client reservation reminder could not be delivered.")
        return False, False


async def _dispatch_client_booking_thank_you(now, private_key_path):
    _ensure_client_push_schema()
    now_iso = now.isoformat(timespec="seconds")
    stale_claim = (now - _client_push_timedelta(minutes=10)).isoformat(timespec="seconds")
    expiry_cutoff = (now - _client_push_timedelta(hours=24)).isoformat(timespec="seconds")

    with _barber_push_db.get_connection() as conn:
        conn.execute("""
            UPDATE client_push_confirmation_events
            SET status = 'pending', claimed_at = NULL
            WHERE status = 'sending' AND claimed_at < ?
        """, (stale_claim,))
        conn.execute("""
            UPDATE client_push_confirmation_events
            SET status = 'expired', claimed_at = NULL
            WHERE status = 'pending' AND created_at < ?
        """, (expiry_cutoff,))
        rows = conn.execute("""
            SELECT e.booking_id, b.client_id, b.booking_date, b.booking_time, b.status
            FROM client_push_confirmation_events e
            JOIN bookings b ON b.id = e.booking_id
            WHERE e.status = 'pending' AND e.due_at <= ?
            ORDER BY e.due_at ASC
            LIMIT 50
        """, (now_iso,)).fetchall()
        events = [dict(row) for row in rows]

    delivered_events = 0
    for event in events:
        booking_id = event["booking_id"]
        with _barber_push_db.get_connection() as conn:
            claim = conn.execute("""
                UPDATE client_push_confirmation_events
                SET status = 'sending', claimed_at = ?
                WHERE booking_id = ? AND status = 'pending'
            """, (now_iso, booking_id))
            if getattr(claim, "rowcount", 0) != 1:
                continue

        if str(event.get("status", "")).lower() != "confirmed":
            with _barber_push_db.get_connection() as conn:
                conn.execute("""
                    UPDATE client_push_confirmation_events
                    SET status = 'cancelled', claimed_at = NULL
                    WHERE booking_id = ?
                """, (booking_id,))
            continue

        with _barber_push_db.get_connection() as conn:
            rows = conn.execute("""
                SELECT id, subscription_json, locale
                FROM client_push_subscriptions
                WHERE user_id = ?
                ORDER BY id ASC
            """, (event["client_id"],)).fetchall()
            subscriptions = [dict(row) for row in rows]

        if not subscriptions:
            # Keep this event available for up to 24 hours in case the client enables notifications shortly after booking.
            with _barber_push_db.get_connection() as conn:
                conn.execute("""
                    UPDATE client_push_confirmation_events
                    SET status = 'pending', claimed_at = NULL
                    WHERE booking_id = ?
                """, (booking_id,))
            continue

        delivered = 0
        for sub in subscriptions:
            try:
                subscription = _barber_json.loads(sub["subscription_json"])
            except Exception:
                continue
            locale = _client_push_locale(sub.get("locale", "ar"))
            appointment_label = _client_push_appointment_label(
                event.get("booking_date"), event.get("booking_time"), locale
            )
            copy = _client_push_copy("thank_you", appointment_label, locale)
            ok, is_expired = await _client_push_send_subscription(
                subscription,
                {
                    "title": copy["title"],
                    "body": copy["body"],
                    "url": "/",
                    "tag": "barberdz-booking-thank-you-" + str(booking_id),
                    "booking_id": booking_id,
                    "event": "booking_thank_you",
                },
                private_key_path,
            )
            if ok:
                delivered += 1
            if is_expired:
                with _barber_push_db.get_connection() as conn:
                    conn.execute(
                        "DELETE FROM client_push_subscriptions WHERE id = ?",
                        (sub["id"],),
                    )

        final_status = "sent" if delivered else "pending"
        sent_at = now_iso if delivered else None
        with _barber_push_db.get_connection() as conn:
            conn.execute("""
                UPDATE client_push_confirmation_events
                SET status = ?, sent_at = ?, claimed_at = NULL
                WHERE booking_id = ?
            """, (final_status, sent_at, booking_id))
        if delivered:
            delivered_events += 1

    return delivered_events


async def _dispatch_client_booking_reminders():
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    if not public_key or not private_key:
        return {"ok": False, "error": "Push delivery is not configured.", "sent": 0}
    try:
        from pywebpush import webpush_async, WebPushException
    except Exception:
        _barber_push_logger.exception("pywebpush is unavailable for client reservation reminders.")
        return {"ok": False, "error": "Push delivery dependency is unavailable.", "sent": 0}

    tz = _client_push_zoneinfo("Africa/Algiers")
    now = _barber_datetime.now(tz=tz)
    grace_windows = {
        "24h": _client_push_timedelta(minutes=15),
        "2h": _client_push_timedelta(minutes=15),
    }
    thresholds = {"24h": _client_push_timedelta(hours=24), "2h": _client_push_timedelta(hours=2)}
    day_start = now.date().isoformat()
    day_end = (now.date() + _client_push_timedelta(days=2)).isoformat()
    _ensure_client_push_schema()

    with _barber_push_db.get_connection() as conn:
        bookings = conn.execute("""
            SELECT id, client_id, booking_date, booking_time, status
            FROM bookings
            WHERE status = ? AND booking_date >= ? AND booking_date <= ?
            ORDER BY booking_date ASC, booking_time ASC
        """, ("confirmed", day_start, day_end)).fetchall()
        booking_rows = [dict(row) for row in bookings]

    private_key = private_key.replace("\\n", "\n")
    private_key_path = None
    sent = 0
    checked = 0
    skipped = 0
    expired = 0
    thank_you_sent = 0
    try:
        with _barber_tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".pem", prefix="client-vapid-", delete=False
        ) as key_file:
            key_file.write(private_key)
            key_file.flush()
            private_key_path = key_file.name
        try:
            _barber_os.chmod(private_key_path, 0o600)
        except Exception:
            pass

        for booking in booking_rows:
            appointment = _client_push_parse_appointment(booking, tz)
            if not appointment or appointment <= now:
                skipped += 1
                continue
            until_appointment = appointment - now
            reminder_type = None
            for kind in ("24h", "2h"):
                elapsed_since_target = thresholds[kind] - until_appointment
                if _client_push_timedelta(0) <= elapsed_since_target < grace_windows[kind]:
                    reminder_type = kind
                    break
            if not reminder_type:
                continue
            checked += 1
            with _barber_push_db.get_connection() as conn:
                already = conn.execute("""
                    SELECT 1 FROM client_push_reminder_events
                    WHERE booking_id = ? AND reminder_type = ?
                """, (booking["id"], reminder_type)).fetchone()
                if already:
                    continue
                subs = conn.execute("""
                    SELECT id, endpoint, subscription_json, locale
                    FROM client_push_subscriptions
                    WHERE user_id = ?
                    ORDER BY id ASC
                """, (booking["client_id"],)).fetchall()
                subscriptions = [dict(row) for row in subs]

            if not subscriptions:
                continue

            appointment_date_label = appointment.strftime("%d/%m/%Y")
            appointment_time_label = appointment.strftime("%H:%M")

            delivered = 0
            for sub in subscriptions:
                try:
                    subscription = _barber_json.loads(sub["subscription_json"])
                except Exception:
                    continue
                locale = _client_push_locale(sub.get("locale", "ar"))
                appointment_label = _client_push_appointment_label(
                    appointment_date_label, appointment_time_label, locale
                )
                copy = _client_push_copy(reminder_type, appointment_label, locale)
                ok, is_expired = await _client_push_send_subscription(
                    subscription,
                    {
                        "title": copy["title"],
                        "body": copy["body"],
                        "url": "/",
                        "tag": "barberdz-booking-" + str(booking["id"]) + "-" + reminder_type,
                        "booking_id": booking["id"],
                        "reminder": reminder_type,
                    },
                    private_key_path,
                )
                if ok:
                    delivered += 1
                if is_expired:
                    expired += 1
                    with _barber_push_db.get_connection() as conn:
                        conn.execute(
                            "DELETE FROM client_push_subscriptions WHERE id = ?",
                            (sub["id"],),
                        )

            if delivered:
                sent += delivered
                with _barber_push_db.get_connection() as conn:
                    conn.execute("""
                        INSERT INTO client_push_reminder_events (booking_id, reminder_type, sent_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT (booking_id, reminder_type) DO NOTHING
                    """, (booking["id"], reminder_type, now.isoformat(timespec="seconds")))

        thank_you_sent = await _dispatch_client_booking_thank_you(now, private_key_path)

    finally:
        if private_key_path:
            try:
                _barber_os.unlink(private_key_path)
            except Exception:
                pass

    return {
        "ok": True,
        "checked": checked,
        "sent": sent,
        "thank_you_sent": thank_you_sent,
        "skipped": skipped,
        "expired_subscriptions": expired,
        "timezone": "Africa/Algiers",
    }


def _verify_github_reminder_run(run_id, bearer_token):
    if not run_id or not str(run_id).isdigit() or not bearer_token:
        return False
    url = "https://api.github.com/repos/YakoubBatouche/BarberDZ/actions/runs/" + str(run_id)
    request = _client_push_urllib.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + bearer_token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "BarberDZ-reminder-dispatch",
        },
        method="GET",
    )
    try:
        with _client_push_urllib.urlopen(request, timeout=10) as response:
            if response.status != 200:
                return False
            run = _barber_json.loads(response.read().decode("utf-8"))
    except Exception:
        _barber_push_logger.warning("Could not verify the GitHub Actions reminder run.", exc_info=True)
        return False
    repository = run.get("repository") or {}
    workflow_path = str(run.get("path", "")).lstrip("/")
    return bool(
        repository.get("full_name", "").lower() == "yakoubbatouche/barberdz"
        and workflow_path == ".github/workflows/barberdz-booking-reminders.yml"
        and run.get("head_branch") == "main"
        and run.get("event") in ("push", "schedule", "workflow_dispatch")
        and run.get("status") == "in_progress"
    )


@app.post("/api/cron/push-reminders")
async def _client_push_reminder_dispatch(request: _BarberRequest):
    authorization = request.headers.get("authorization", "")
    bearer_token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    try:
        data = await request.json()
    except Exception:
        data = {}
    run_id = str(data.get("run_id", "")).strip()
    verified = await _client_push_asyncio.to_thread(
        _verify_github_reminder_run, run_id, bearer_token
    )
    if not verified:
        return _BarberJSONResponse({"ok": False, "error": "Unauthorized reminder scheduler."}, status_code=401)
    result = await _dispatch_client_booking_reminders()
    return _BarberJSONResponse(result, status_code=200 if result.get("ok") else 503)


@app.get("/service-worker.js")
async def _client_service_worker():
    worker = r"""
self.addEventListener("install", (event) => event.waitUntil(self.skipWaiting()));
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; }
  catch (_) { payload = { body: event.data ? event.data.text() : "You have an upcoming appointment." }; }
  const title = payload.title || "BarberDZ reservation reminder";
  const options = {
    body: payload.body || "You have an upcoming appointment.",
    icon: "/client-icon.svg",
    badge: "/client-icon.svg",
    tag: payload.tag || ("barberdz-" + Date.now()),
    renotify: false,
    data: { url: payload.url || "/" }
  };
  event.waitUntil(self.registration.showNotification(title, options));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL((event.notification.data && event.notification.data.url) || "/", self.location.origin).href;
  event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (windows) => {
    for (const client of windows) {
      try {
        if ("navigate" in client && client.url !== target) await client.navigate(target);
        if ("focus" in client) return client.focus();
      } catch (_) {}
    }
    return self.clients.openWindow(target);
  }));
});
"""
    return _BarberUIResponse(
        content=worker,
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Service-Worker-Allowed": "/",
        },
    )


@app.get("/manifest.webmanifest")
async def _client_manifest():
    return _BarberJSONResponse(
        {
            "id": "/",
            "name": "الحلاق حسان",
            "short_name": "الحلاق حسان",
            "description": "احجز موعدك لدى الحلاق حسان وتابع حجوزاتك بسهولة.",
            "start_url": "/?source=installed-app",
            "scope": "/",
            "display": "standalone",
            "orientation": "portrait",
            "background_color": "#D99A18",
            "theme_color": "#D99A18",
            "icons": [
                {"src": "/client-icon-192.png?v=gold-scissors-1", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                {"src": "/client-icon-512.png?v=gold-scissors-1", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
                {"src": "/client-icon.svg?v=gold-scissors-1", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"},
            ],
        },
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


import math as _client_icon_math
import struct as _client_icon_struct
import zlib as _client_icon_zlib


def _client_render_gold_barber_icon(size=192):
    scale = size / 192.0
    pixels = [bytearray(size * 3) for _ in range(size)]

    def point(x, y):
        return int(round(x * scale)), int(round(y * scale))

    def set_pixel(x, y, color):
        if 0 <= x < size and 0 <= y < size:
            offset = x * 3
            pixels[y][offset:offset + 3] = bytes(color)

    # Warm metallic-gold background with a soft top-left highlight.
    for y in range(size):
        ny = y / max(1, size - 1)
        for x in range(size):
            nx = x / max(1, size - 1)
            dx = (nx - 0.34) / 0.9
            dy = (ny - 0.20) / 0.95
            glow = max(0.0, 1.0 - (dx * dx + dy * dy) ** 0.5)
            edge = min(nx, ny, 1.0 - nx, 1.0 - ny)
            shade = max(0.0, min(1.0, edge * 5.0))
            color = (
                int(132 + 118 * glow + 9 * shade),
                int(72 + 113 * glow + 42 * shade),
                int(4 + 38 * glow + 18 * shade),
            )
            set_pixel(x, y, color)

    def line(x1, y1, x2, y2, color, width=1):
        x1, y1 = point(x1, y1)
        x2, y2 = point(x2, y2)
        w = max(1.0, width * scale)
        radius = w / 2.0
        min_x = max(0, int(min(x1, x2) - radius - 1))
        max_x = min(size - 1, int(max(x1, x2) + radius + 1))
        min_y = max(0, int(min(y1, y2) - radius - 1))
        max_y = min(size - 1, int(max(y1, y2) + radius + 1))
        dx, dy = x2 - x1, y2 - y1
        length_sq = dx * dx + dy * dy
        for py in range(min_y, max_y + 1):
            for px in range(min_x, max_x + 1):
                if length_sq == 0:
                    t = 0.0
                else:
                    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length_sq))
                qx, qy = x1 + t * dx, y1 + t * dy
                if (px - qx) ** 2 + (py - qy) ** 2 <= radius * radius:
                    set_pixel(px, py, color)

    def polygon(points, fill, outline=None, width=1):
        scaled = [point(x, y) for x, y in points]
        min_x = max(0, min(p[0] for p in scaled))
        max_x = min(size - 1, max(p[0] for p in scaled))
        min_y = max(0, min(p[1] for p in scaled))
        max_y = min(size - 1, max(p[1] for p in scaled))
        for py in range(min_y, max_y + 1):
            for px in range(min_x, max_x + 1):
                inside = False
                j = len(scaled) - 1
                for i in range(len(scaled)):
                    xi, yi = scaled[i]
                    xj, yj = scaled[j]
                    if ((yi > py) != (yj > py)) and (
                        px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi
                    ):
                        inside = not inside
                    j = i
                if inside:
                    set_pixel(px, py, fill)
        if outline:
            for i in range(len(scaled)):
                a, b = scaled[i], scaled[(i + 1) % len(scaled)]
                line(a[0] / scale, a[1] / scale, b[0] / scale, b[1] / scale, outline, width)

    def ellipse(cx, cy, rx, ry, fill=None, outline=None, width=1):
        cx, cy = point(cx, cy)
        rx, ry = max(1, int(rx * scale)), max(1, int(ry * scale))
        border = max(1.0, width * scale)
        min_x, max_x = max(0, cx - rx - 1), min(size - 1, cx + rx + 1)
        min_y, max_y = max(0, cy - ry - 1), min(size - 1, cy + ry + 1)
        for py in range(min_y, max_y + 1):
            for px in range(min_x, max_x + 1):
                d = ((px - cx) / rx) ** 2 + ((py - cy) / ry) ** 2
                if d <= 1.0 and fill:
                    set_pixel(px, py, fill)
                elif outline and d <= 1.0 and d >= max(0.0, 1.0 - border / max(1, min(rx, ry)) * 2):
                    set_pixel(px, py, outline)

    # Fine inset frame and decorative ring.
    line(22, 12, 170, 12, (255, 235, 155), 2)
    line(22, 180, 170, 180, (105, 54, 3), 2)
    ellipse(96, 96, 68, 68, None, (255, 222, 127), 2)
    ellipse(96, 96, 63, 63, None, (124, 69, 5), 1)

    # Barber pole cylinder with clipped diagonal red / white / blue stripes.
    for y in range(38, 155):
        for x in range(75, 117):
            if ((x - 96) / 19.0) ** 2 + ((y - 96) / 59.0) ** 4 > 1.12:
                continue
            stripe = (x - 0.48 * y + 112) % 28
            if stripe < 10:
                c = (190, 24, 34)
            elif stripe < 20:
                c = (245, 244, 224)
            else:
                c = (18, 54, 100)
            highlight = max(0.0, 1.0 - abs(x - 84) / 14.0)
            c = tuple(min(255, int(v + (255 - v) * highlight * 0.22)) for v in c)
            set_pixel(x, y, c)
    line(77, 47, 77, 143, (92, 47, 4), 3)
    line(79, 43, 79, 145, (255, 248, 204), 2)
    line(114, 44, 114, 146, (92, 47, 4), 3)

    # Metallic top and bottom caps.
    ellipse(96, 43, 23, 13, (145, 82, 5), (91, 48, 3), 3)
    ellipse(96, 41, 19, 9, (244, 193, 73), (255, 235, 157), 2)
    line(77, 49, 115, 49, (255, 245, 185), 3)
    ellipse(96, 151, 23, 13, (145, 82, 5), (91, 48, 3), 3)
    ellipse(96, 148, 19, 9, (230, 168, 45), (255, 235, 157), 2)
    line(78, 143, 114, 143, (255, 239, 162), 3)

    # Scissor blades, crossing cleanly over the pole.
    blade = (245, 205, 105)
    dark_gold = (104, 56, 4)
    shine = (255, 246, 194)
    polygon([(17, 36), (91, 91), (105, 108), (92, 106), (50, 75)], blade, dark_gold, 3)
    polygon([(175, 36), (101, 91), (87, 108), (100, 106), (142, 75)], blade, dark_gold, 3)
    line(24, 41, 91, 96, shine, 2)
    line(168, 41, 101, 96, shine, 2)

    # Handles and finger rings.
    line(96, 105, 62, 136, (112, 63, 5), 10)
    line(96, 105, 130, 136, (112, 63, 5), 10)
    line(96, 104, 62, 135, (255, 224, 132), 5)
    line(96, 104, 130, 135, (255, 224, 132), 5)
    ellipse(49, 143, 20, 23, (126, 72, 5), (84, 43, 2), 4)
    ellipse(49, 143, 13, 16, (222, 160, 42), (255, 233, 154), 3)
    ellipse(143, 143, 20, 23, (126, 72, 5), (84, 43, 2), 4)
    ellipse(143, 143, 13, 16, (222, 160, 42), (255, 233, 154), 3)

    # Raised gold pivot.
    ellipse(96, 105, 10, 10, (105, 57, 4), (255, 225, 134), 3)
    ellipse(96, 104, 6, 6, (240, 190, 79), (255, 249, 206), 1)
    line(93, 101, 99, 107, (113, 68, 8), 1)
    line(99, 101, 93, 107, (113, 68, 8), 1)

    raw = b"".join(b"\\x00" + bytes(row) for row in pixels)

    def chunk(tag, data):
        return (
            _client_icon_struct.pack("!I", len(data))
            + tag + data
            + _client_icon_struct.pack("!I", _client_icon_zlib.crc32(tag + data) & 0xffffffff)
        )

    png = b"\\x89PNG\\r\\n\\x1a\\n"
    png += chunk(b"IHDR", _client_icon_struct.pack("!2I5B", size, size, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", _client_icon_zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    return png


_CLIENT_PWA_ICON_192 = _client_render_gold_barber_icon(192)
_CLIENT_PWA_ICON_512 = _client_render_gold_barber_icon(512)_CLIENT_PWA_ICON_512 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAgAAAAIACAIAAAB7GkOtAAAMQ0lEQVR42u3cQQ3EMBAEQUOI5EeIG1SImIdRRPLsllQIMr7t341nvgA0NHwCAAEAQAAAEAAABAAAAQBAAAAQAAAEAAABAEAAABAAAAQAAAEAQAAAEAAABAAAAQBAAAAQAAAEAAABAEAAABAAAAEAQAAAEAAABAAAAQBAAAAQAAAEAAABAEAAABAAAAQAAAEAQAAAEAAABAAAAQAgPAD7WwBtCQCAAAgAgAAIAIAACACAAAgAgAAIAIAACACAAAgAgAAIAIAACACAAAgAgACkBMAfNgGJBEAAAAEQAAEABEAABAAQAAEQAEAABEAAAAEQAAEABEAABAAQAAEAEAABABAAAQAQAAEAEAABAHDfBADAfRMAAPdNAAAEwAcCEAAfCEAAfCAAARAAAAEQAAABEAAAARAAAAEQAAABEABAAARAAAABEAABAARAAAQAEAABEABAAARAAAABEAABAARAAAAEQAAABEAAAARAAAAEQAAABEAAANw3AQBw3wQAwH0TAAAB8IEABMAHAhAAHwhAAAQAQAAEAEAABABAAAQAQAAEABAAARAAQAAEQAAAARAAAQAEQAAEABAAARAAQAAEQAAAARAAzwgQAAEg9ZXzB29PAAQAARAABEAAEAABQAAEAAEQANw3AUAABAD3TQAQAAHAfRMABEAAEAAfCAEQAATAB0IABAAB8IEQAAFAAAQAARAABEAAEAABQAAEAAEQAARAALxyBAABEACvHAFAAATAK0cA/DQEQAAEAAHw0xAAARAABMBPQwAEQAAQAAEQAK9cABAAARAAr1wAEAABEACvXADw0xAAAUAA8NMQAAFAAPDTEAABQAAEAAEQAARAABAAAUAABAABEAAEQABw3wQAARAA3DcBQAAEAPdNABAAAUAAfCAEQAAQAB8IARAABMAHQgAEAAEQAARAABAAAUAABAABEAAcYgFAAATAK0cAEAAB8MoRAD8NARAArxwB8NMQAAEQAATAT0MABEAAEAA/DQHwytNPsO9vdwRAABwC7I4ACIBDgN0NJAAC4BBgdwMJgAA4BNjdQAIgAA4BdjeQAHhnDgF2FwAB8M4cAuwuAALgnTkE2F0ABMAzcgiwuwAIAA4BdhcAAcAhsLvdBUAAcAjsbncBEADvzCGwu90FQAC8M4fA7nZ33wTAO3MI7G53900AHAKHwO52d98EwCFwCOxudwHwgRwCh8DudhcAH8ghcAjsbncB8IEcAofA7nYXAAFwCAxkd7sLgAA4BAayu90FQAAcAgPZHQEQAIcAuyMAAuAQYHcEQAAcAuxuIAEQAIcAuxtIAATAIcDuBhIAAXAIsLsACIB35hBgdwEQAO/MIcDuAiAA3plDgN0FQABwCLC7AAgADgF2FwABwCGwu90FQAC8M4fA7nYXAAHwzhwCu9tdAATAO3MI7G53900AHAKHwO52d98EwCFwCOxud/dNABwCh8DudhcAH8ghcAjsbncB8IEcAofA7nYXAAFwCAxkd7sLgAA4BAayu90FQAAcAgPZ3QQCIAAOgQnsjgAIgEOA3REAAXAIsLuBBEAAHALsbiABEACHALsbSAAEwCHA7gYSAO/MIcDuAiAA3plDgN0FQAC8M4cAuwuAAHhJDgF2FwABwCHA7gIgADgEdre7AAiAd+YQ2N3uAiAA3plDYHe7C4AAeGcOgd3t7r4JgHfmENjd7u6bADgEDoHd7e6+CYBD4BDY3e4C4AM5BA6B3e0uAD6QQ+AQ2N3uAuADOQQOgd3tLgAC4BAYyO52FwABcAgMZHe7C4AAOAQGsjsCIAAOAXZHAATAIcDuCIAAOATY3UACIAAOAXY3kAAIgEOA3Q0kAALgEGB3ARAA78whwO4CIADemUOA3QVAALwzhwC7C4AA4BBgdwEQABwC7C4AAoBDYHe7C4AAeGcOgd3tLgAC4J3RgZcvAAKAAAgAAiAA3hkCgAAIgHeGAOC+CYB3hgDgvgmAACAAuG8CIAAIAALgAwkAAoAA+EACgAAgAD6QACAACIAACAACgAAIgAAgAAiAAAgAAoAACIAAIAAIgAAIAAKAAAiAACAAfpgCIAACgAD4YQqAAAgAAuCHKQACIAAIgAAIgFcuAAiAAAiAVy4ACIAACIBXLgD4aQiAACAA+GkIgAAgAPhpCIAAIAACgAAIgHeGACAAAuCdIQAIgAB4ZwgA7psACAACgPsmAAKAAOC+CYAAIAAIgA8kAAgAAuADCQACgAD4QAKAACAAAiAACAACIAACgAAgAAIgAAgAAiAAAoAAIAACIAAIgB+mAAiAACAAfpgCIAACgAD4YQqAAAgAAuCHKQBeeXoAfH+7IwAC4BBgdwRAABwC7G4gARAAhwC7G0gABMAhwO4GEgABcAiwu4EEwDtzCLC7AAiAd+YQYHcBEADvzCHA7gIgAJ6RQ4DdBUAAcAiwuwAIAA6B3e0uAAKAQ2B3uwuAAHhnDoHd7S4AAuCdOQR2t7v7JgDemUNgd7u7bwLgEDgEdre7+yYADoFDYHe7C4AP5BA4BHa3uwD4QA6BQ2B3uwuAD+QQOAR2t7sACIBDYCC7210ABMAhMJDd7S4AAuAQGMjuCIAAOATYHQEQAIcAuyMAAuAQYHcDCYAAOATY3UACIAAOAXY3kAAIgEOA3QVAALwzhwC7C4AAeGcOAXYXAAHwzhwC7C4AAoBDgN0FQABwCLC7AAgADoHd7S4AAuCdOQR2t7sACIB35hDY3e4CIADemUNgd7u7bwLgEDgEdre7+yYADoFDYHe7u28C4BA4BHa3uwD4QA6BQ2B3uwuAD+QQOAR2t7sACIBDYCC7210ABMAhMJDd7S4AAuAQGMjuJhAAAXAITGB3BEAAHALsjgAIgEOA3Q0kAALgEGB3AwmAADgE2N1AAiAADgF2N5AAeGcOAXYXAAHwzhwC7C4AAuCdOQTYXQAEwEtyCLC7AAgADgF2FwABwCGwu90FQAC8M4fA7nYXAAHwzhwCu9tdAATAO3MI7G53900AvDOHwO52d98EwCFwCOxud/dNABwCh8DudhcAH8ghcAjsbncB8IEcAofA7nYXAB/IIXAI7G53ARAAh8BAdre7AAiAQ2Agu9tdAATAITCQ3REAAXAIsDsCIAAOAXZHAATAIcDuBhIAAXAIsLuBBEAAHALsbiABEACHALsLgAB4Zw4BdhcAAfDOHALsLgAC4J05BNhdAAQAhwC7C4AA4BBgdwEQABwCu9tdAATAO3MI7G53ARAA74wOvHwBEAAEQAAQAAHwzhAABEAAvDMEAPdNALwzBAD3TQAEAAHAfRMAAUAAEAAfSAAQAATABxIABAAB8IEEAAFAAARAABAABEAABAABQAAEQAAQAARAAAQAAUAABEAAEAAEQAAEAAHwwxQAARAABMAPUwAEQAAQAD9MARAAAUAABEAAvHIBQAAEQAC8cgFAAARAALxyAcBPQwAEAAHAT0MABAABwE9DAAQAARAABEAAvDMEAAEQAO8MAUAABMA7QwBw3wRAABAA3DcBEAAEAPdNAAQAAUAAfCABQAAQAB9IABAABMAHEgAEAAEQAAFAABAAARAABAABEAABQAAQAAEQAAQAARAAAUAA/DAFQAAEAAHwwxQAARAABMAPUwAEQAAQAD9MAfDKAQEQAAEABEAABAAQAAHwjAABEAAAARAAAAEQAAABEAAAARAAAPdNAADcNwEAcN8EAEAAfCAAAfCBAATABwIQAAEAEAABABAAAQAQAAEAEAABABAAAQAEQAAEABAAARAAQAAEQAAAARAAAQAEQAAEABAAARAAQAAEAEAABABAAAQAQAAEAEAABABAAAQAwH0TAAD3TQAA3DcBABAAHwhAAHwgAAEQAAABEAAAARAAAAEQAAABEAAAARAAQAAEQAAAARAAAQAEQAAEABAAARAAQAAEQAAAARAAAQAEQAC8JEAABABAAAQAQAAEAEAABABAAOoEAKAqAQAQAAEAEAABABAAAQAQAAEAEAABABAAAQAQAAEAEAABABAAAQAQAAEAEIAbAgCAAAAgAAAIAAACAIAAACAAAAgAAAIAgAAAIAAACACAAPgEAAIAgAAAIAAACAAAAgCAAAAgAAAIAAACAIAAACAAAAgAAAIAgAAAIAAACAAAAgCAAAAgAAAIAAACAIAAACAAAAIAgAAAIAAACAAAAgCAAAAQ6wDmWbTW9ymWEgAAAABJRU5ErkJggg==")


@app.get("/client-icon-192.png")
async def _client_pwa_icon_192():
    return _BarberUIResponse(content=_CLIENT_PWA_ICON_192, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/client-icon-512.png")
async def _client_pwa_icon_512():
    return _BarberUIResponse(content=_CLIENT_PWA_ICON_512, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/client-icon.svg")
async def _client_pwa_icon():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
      <defs>
        <linearGradient id="gold-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#FFF0A0"/>
          <stop offset=".24" stop-color="#F8C744"/>
          <stop offset=".58" stop-color="#D98D08"/>
          <stop offset="1" stop-color="#8A4B05"/>
        </linearGradient>
        <radialGradient id="gold-light" cx=".35" cy=".2" r=".9">
          <stop offset="0" stop-color="#FFF8C6" stop-opacity=".7"/>
          <stop offset=".55" stop-color="#F9C84A" stop-opacity=".08"/>
          <stop offset="1" stop-color="#6F3900" stop-opacity=".42"/>
        </radialGradient>
        <linearGradient id="metal" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#FFF7C9"/>
          <stop offset=".2" stop-color="#F9D66C"/>
          <stop offset=".43" stop-color="#A86105"/>
          <stop offset=".62" stop-color="#FFE99A"/>
          <stop offset=".83" stop-color="#C17A08"/>
          <stop offset="1" stop-color="#6B3904"/>
        </linearGradient>
        <linearGradient id="blade" x1="0" y1="0" x2=".9" y2="1">
          <stop offset="0" stop-color="#FFFDE2"/>
          <stop offset=".24" stop-color="#F9D878"/>
          <stop offset=".52" stop-color="#B9750A"/>
          <stop offset=".78" stop-color="#FFF0AC"/>
          <stop offset="1" stop-color="#7F4706"/>
        </linearGradient>
        <linearGradient id="steel" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stop-color="#153D70"/>
          <stop offset=".24" stop-color="#F7F8F2"/>
          <stop offset=".52" stop-color="#C9D6DA"/>
          <stop offset=".78" stop-color="#FFFDF2"/>
          <stop offset="1" stop-color="#1A4D86"/>
        </linearGradient>
        <clipPath id="pole-clip"><rect x="211" y="112" width="90" height="292" rx="43"/></clipPath>
        <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%">
          <feGaussianBlur in="SourceAlpha" stdDeviation="9"/>
          <feOffset dy="10"/>
          <feComponentTransfer><feFuncA type="linear" slope=".38"/></feComponentTransfer>
          <feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge>
        </filter>
        <filter id="soft-glow" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="8" result="blur"/>
          <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
        </filter>
      </defs>

      <!-- Rich gold app-icon tile -->
      <rect width="512" height="512" rx="112" fill="url(#gold-bg)"/>
      <rect width="512" height="512" rx="112" fill="url(#gold-light)"/>
      <rect x="13" y="13" width="486" height="486" rx="101" fill="none" stroke="#FFF0A2" stroke-opacity=".78" stroke-width="5"/>
      <rect x="25" y="25" width="462" height="462" rx="91" fill="none" stroke="#8B5107" stroke-opacity=".45" stroke-width="3"/>
      <circle cx="256" cy="256" r="184" fill="none" stroke="#FFE89A" stroke-opacity=".52" stroke-width="5"/>
      <circle cx="256" cy="256" r="172" fill="none" stroke="#8D5309" stroke-opacity=".28" stroke-width="2"/>

      <!-- Classic red, white and blue barber pole -->
      <g filter="url(#shadow)">
        <rect x="211" y="112" width="90" height="292" rx="43" fill="url(#steel)" stroke="#713F08" stroke-width="8"/>
        <g clip-path="url(#pole-clip)">
          <rect x="211" y="112" width="90" height="292" fill="url(#steel)"/>
          <path d="M190 181 L313 105 L338 143 L215 219 Z M190 281 L313 205 L338 243 L215 319 Z M190 381 L313 305 L338 343 L215 419 Z" fill="#C6202B"/>
          <path d="M194 223 L317 147 L332 169 L209 245 Z M194 323 L317 247 L332 269 L209 345 Z" fill="#F9FBF7"/>
          <path d="M211 112h13v292h-13z" fill="#153D70" opacity=".72"/>
          <path d="M291 112h10v292h-10z" fill="#092D5A" opacity=".55"/>
          <path d="M222 112v292" stroke="#FFF" stroke-opacity=".52" stroke-width="5"/>
        </g>
        <path d="M202 122 Q202 91 235 91 H277 Q310 91 310 122 V141 H202Z" fill="url(#metal)" stroke="#774305" stroke-width="7"/>
        <path d="M216 115 Q216 76 256 76 Q296 76 296 115" fill="url(#metal)" stroke="#FFEAA0" stroke-width="5"/>
        <path d="M202 140h108v18H202z" fill="url(#metal)" stroke="#744105" stroke-width="6"/>
        <path d="M202 378h108v19q0 20-22 20h-64q-22 0-22-20z" fill="url(#metal)" stroke="#744105" stroke-width="7"/>
        <path d="M215 405q0 38 41 38t41-38" fill="url(#metal)" stroke="#FFE89A" stroke-width="5"/>
      </g>

      <!-- Crossed barber scissors: gold blades and elegant handles -->
      <g filter="url(#shadow)" stroke-linejoin="round">
        <path d="M247 266 C198 224 137 165 75 116 C102 179 163 244 231 288 C242 294 254 285 247 266Z"
              fill="url(#blade)" stroke="#704006" stroke-width="5"/>
        <path d="M265 266 C314 224 375 165 437 116 C410 179 349 244 281 288 C270 294 258 285 265 266Z"
              fill="url(#blade)" stroke="#704006" stroke-width="5"/>
        <path d="M91 135 C151 191 196 235 235 267" fill="none" stroke="#FFF9C8" stroke-width="5" stroke-linecap="round" opacity=".88"/>
        <path d="M421 135 C361 191 316 235 277 267" fill="none" stroke="#FFF9C8" stroke-width="5" stroke-linecap="round" opacity=".88"/>

        <path d="M247 276 C222 298 196 320 165 345" fill="none" stroke="url(#metal)" stroke-width="22" stroke-linecap="round"/>
        <path d="M265 276 C290 298 316 320 347 345" fill="none" stroke="url(#metal)" stroke-width="22" stroke-linecap="round"/>

        <ellipse cx="133" cy="376" rx="43" ry="51" fill="#9B5B09" stroke="#704006" stroke-width="7"/>
        <ellipse cx="133" cy="376" rx="31" ry="39" fill="url(#gold-bg)" stroke="#FFF0A4" stroke-width="5"/>
        <ellipse cx="379" cy="376" rx="43" ry="51" fill="#9B5B09" stroke="#704006" stroke-width="7"/>
        <ellipse cx="379" cy="376" rx="31" ry="39" fill="url(#gold-bg)" stroke="#FFF0A4" stroke-width="5"/>
        <path d="M111 345q-14 20-12 39" fill="none" stroke="#FFF9D1" stroke-width="4" stroke-linecap="round"/>
        <path d="M401 345q14 20 12 39" fill="none" stroke="#FFF9D1" stroke-width="4" stroke-linecap="round"/>

        <circle cx="256" cy="274" r="23" fill="#754306" opacity=".55"/>
        <circle cx="256" cy="270" r="19" fill="url(#metal)" stroke="#6F3D05" stroke-width="5"/>
        <circle cx="256" cy="270" r="7" fill="#8A5108"/>
        <path d="M248 262l16 16 M264 262l-16 16" stroke="#FFF0A7" stroke-width="2.5" opacity=".8"/>
      </g>

      <path d="M73 255q9-96 88-139 M439 255q-9-96-88-139" fill="none" stroke="#FFF0A6" stroke-width="4" stroke-linecap="round" opacity=".65"/>
      <circle cx="82" cy="214" r="5" fill="#FFF8D1" filter="url(#soft-glow)"/>
      <circle cx="430" cy="214" r="5" fill="#FFF8D1" filter="url(#soft-glow)"/>
    </svg>"""
    return _BarberUIResponse(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


_CLIENT_PWA_SCRIPT = r"""
<style id="barberdz-client-pwa-style">
.bdz-pwa-backdrop{position:fixed;inset:0;z-index:14000;display:grid;place-items:end center;padding:16px;background:rgba(7,10,13,.64);backdrop-filter:blur(12px);opacity:0;transition:opacity .22s ease}
.bdz-pwa-backdrop.is-visible{opacity:1}
.bdz-pwa-card{width:min(100%,440px);padding:24px 22px calc(20px + env(safe-area-inset-bottom));border:1px solid rgba(215,181,122,.28);border-radius:24px;background:linear-gradient(155deg,#20262a,#111518 70%);color:#f6f1e7;box-shadow:0 24px 80px rgba(0,0,0,.45);font-family:inherit;transform:translateY(18px);transition:transform .24s ease}
.bdz-pwa-backdrop.is-visible .bdz-pwa-card{transform:translateY(0)}
.bdz-pwa-mark{width:54px;height:54px;display:grid;place-items:center;margin:0 auto 14px;border-radius:17px;background:#101317;border:1px solid rgba(215,181,122,.55);color:#e5c894;font-size:26px;font-weight:800}
.bdz-pwa-kicker{text-align:center;color:#d7b57a;font-size:10px;font-weight:800;letter-spacing:.19em}
.bdz-pwa-card h2{margin:9px 0 9px;text-align:center;font-size:24px;line-height:1.18;font-weight:750}
.bdz-pwa-copy{margin:0 auto 17px;max-width:340px;color:#c1c7c7;text-align:center;font-size:13px;line-height:1.65}
.bdz-pwa-benefits{display:grid;gap:9px;margin:0 0 20px;padding:13px 14px;border-radius:15px;background:rgba(255,255,255,.045);color:#e2e5e1;font-size:12px}
.bdz-pwa-benefits span:before{content:"✦";margin-inline-end:9px;color:#d7b57a}
.bdz-pwa-primary{width:100%;min-height:48px;border:0;border-radius:14px;background:linear-gradient(135deg,#e6c994,#c9a66e);color:#141719;font:inherit;font-size:14px;font-weight:800;cursor:pointer}
.bdz-pwa-secondary{width:100%;min-height:42px;margin-top:7px;border:0;background:transparent;color:#aeb5b5;font:inherit;font-size:12px;cursor:pointer}
.bdz-pwa-steps{margin:0 0 18px;padding:13px 15px;border-radius:14px;background:rgba(255,255,255,.05);color:#d9dfdc;font-size:13px;line-height:1.8}
.bdz-pwa-close{position:absolute;top:13px;inset-inline-end:15px;width:34px;height:34px;border:0;border-radius:50%;background:rgba(255,255,255,.08);color:#e9ece8;font-size:22px;cursor:pointer}
@media(min-width:700px){.bdz-pwa-backdrop{place-items:center}.bdz-pwa-card{padding-bottom:22px}}
</style>
<script id="barberdz-client-pwa-script">
(() => {
  if (window.__barberdzClientPwaReady) return;
  window.__barberdzClientPwaReady = true;

  const DISMISSED = "barberdz_install_dismissed_until";
  const INSTALLED = "barberdz_pwa_installed";
  const TOKEN_KEY = "lumiere_auth_token";
  let deferredInstallPrompt = null;
  let activeBackdrop = null;
  let reminderCheckTimer = null;
  let reminderPromptShownThisLaunch = false;
  let reminderStatusCheckInFlight = false;
  let syncedReminderLocale = "";
  let reminderLocaleSyncInFlight = false;

  const isMobile = () => window.matchMedia("(max-width: 820px)").matches ||
    /android|iphone|ipad|ipod/i.test(navigator.userAgent) || isIOS();
  const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const isStandalone = () => Boolean(
    window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true
  );
  const token = () => {
    try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; }
  };
  const later = (key, days) => {
    try { localStorage.setItem(key, String(Date.now() + days * 86400000)); } catch (_) {}
  };
  const isSnoozed = (key) => {
    try { return Number(localStorage.getItem(key) || 0) > Date.now(); } catch (_) { return false; }
  };
  const language = () => {
    try {
      const saved = (localStorage.getItem("lumiere_locale") || "ar").toLowerCase().split("-", 1)[0];
      return ["ar", "fr", "en"].includes(saved) ? saved : "ar";
    } catch (_) {
      return "ar";
    }
  };
  const words = {
    en: {
      kicker: "YOUR BARBER, ONE TAP AWAY",
      reminderKicker: "BARBERDZ REMINDERS",
      installTitle: "Add the barber app to your phone.",
      installCopy: "Add the barber app to your phone for faster bookings, easy access and appointment reminders.",
      benefits: ["Quick access from your home screen", "A clean, full-screen app experience", "Appointment reminders when you enable them"],
      install: "Add the barber app", later: "Maybe later", stepsTitle: "Add the barber app to your Home Screen",
      iosSteps: "1. Tap the Share button in your browser (Safari: the Share icon; Chrome: ⋯).\\n2. Find and tap “Add to Home Screen”.\\n3. Tap “Add” to confirm.",
      androidSteps: "1. Open your browser menu (⋮).\\n2. Tap “Install app” or “Add to Home screen”.\\n3. Confirm the installation.",
      enableTitle: "Never miss your barber appointment.",
      enableCopy: "Allow BarberDZ to send two useful reminders: one day before and two hours before your reservation.",
      iosInstallCopy: "To enable notifications on iPhone, add BarberDZ to your Home Screen first, then open it from its new icon.",
      iosInstallAction: "Show iPhone installation steps",
      enable: "Enable reservation reminders", notNow: "Not now", enabled: "Reservation reminders are enabled.",
      denied: "Notifications are blocked. In Chrome, open ⋮ → Settings → Site settings → Notifications → BarberDZ → Allow, then return and reload.",
      deniedIos: "Notifications are blocked. On your iPhone, open Settings → Notifications → الحلاق حسان and turn on Allow Notifications, then reopen the app.",
      failed: "We could not enable reminders right now. Please try again."
    },
    fr: {
      kicker: "VOTRE BARBIER, À UN CLIC",
      reminderKicker: "RAPPELS BARBERDZ",
      installTitle: "Ajoutez l’application du barbier à votre téléphone.",
      installCopy: "Ajoutez l’application du barbier à votre téléphone pour réserver plus vite et retrouver facilement vos rendez-vous.",
      benefits: ["Accès rapide depuis l’écran d’accueil", "Une expérience plein écran", "Rappels de rendez-vous après activation"],
      install: "Ajouter l’application", later: "Plus tard", stepsTitle: "Ajouter l’application du barbier à l’écran d’accueil",
      iosSteps: "1. Touchez le bouton Partager du navigateur (Safari : icône de partage ; Chrome : ⋯).\\n2. Choisissez « Sur l’écran d’accueil ».\\n3. Touchez « Ajouter » pour confirmer.",
      androidSteps: "1. Ouvrez le menu du navigateur (⋮).\\n2. Choisissez « Installer l’application » ou « Ajouter à l’écran d’accueil ».\\n3. Confirmez l’installation.",
      enableTitle: "Ne manquez plus votre rendez-vous.",
      enableCopy: "Autorisez deux rappels utiles : la veille et deux heures avant votre réservation.",
      iosInstallCopy: "Pour activer les notifications sur iPhone, ajoutez d’abord BarberDZ à votre écran d’accueil, puis ouvrez l’application depuis sa nouvelle icône.",
      iosInstallAction: "Afficher les étapes d’installation iPhone",
      enable: "Activer les rappels", notNow: "Plus tard", enabled: "Les rappels sont activés.",
      denied: "Les notifications sont bloquées. Dans Chrome, ouvrez ⋮ → Paramètres → Paramètres des sites → Notifications → BarberDZ → Autoriser, puis revenez et actualisez.",
      deniedIos: "Les notifications sont bloquées. Sur votre iPhone, ouvrez Réglages → Notifications → الحلاق حسان et activez Autoriser les notifications, puis rouvrez l’application.",
      failed: "Impossible d’activer les rappels pour le moment. Réessayez."
    },
    ar: {
      kicker: "حلاقك على بُعد لمسة واحدة",
      reminderKicker: "تذكيرات BARBERDZ",
      installTitle: "اضف تطبيق الحلاق الى هاتفك",
      installCopy: "أضف تطبيق الحلاق حسان إلى الشاشة الرئيسية لتسهيل الحجز والوصول إلى مواعيدك.",
      benefits: ["وصول سريع من الشاشة الرئيسية", "تجربة استخدام بملء الشاشة", "تذكيرات بالمواعيد بعد تفعيلها"],
      install: "إضافة التطبيق", later: "لاحقاً", stepsTitle: "إضافة تطبيق الحلاق إلى الشاشة الرئيسية",
      iosSteps: "1. اضغط على زر المشاركة في المتصفح (في Safari رمز المشاركة، وفي Chrome زر ⋯).\\n2. ابحث عن «إضافة إلى الشاشة الرئيسية» واضغط عليه.\\n3. اضغط «إضافة» للتأكيد.",
      androidSteps: "1. افتح قائمة المتصفح (⋮).\\n2. اختر «تثبيت التطبيق» أو «إضافة إلى الشاشة الرئيسية».\\n3. أكّد التثبيت.",
      enableTitle: "لا تفوّت موعدك مع الحلاق.",
      enableCopy: "فعّل تذكيرين: قبل الموعد بيوم وقبل ساعتين.",
      iosInstallCopy: "لتفعيل الإشعارات على iPhone، أضف BarberDZ أولاً إلى الشاشة الرئيسية، ثم افتحه من الأيقونة الجديدة.",
      iosInstallAction: "عرض خطوات التثبيت على iPhone",
      enable: "تفعيل تذكيرات المواعيد", notNow: "ليس الآن", enabled: "تم تفعيل تذكيرات المواعيد.",
      denied: "الإشعارات محظورة. افتح Chrome ثم ⋮ ← الإعدادات ← إعدادات المواقع ← الإشعارات ← BarberDZ ← السماح، ثم ارجع وحدّث الصفحة.",
      deniedIos: "الإشعارات محظورة. على iPhone افتح الإعدادات ← الإشعارات ← الحلاق حسان، ثم فعّل السماح بالإشعارات وأعد فتح التطبيق.",
      failed: "تعذر تفعيل التذكيرات الآن. حاول مرة أخرى."
    }
  };
  const t = () => words[language()] || words.ar;

  function closeModal() {
    if (!activeBackdrop) return;
    const old = activeBackdrop;
    activeBackdrop = null;
    old.classList.remove("is-visible");
    window.setTimeout(() => old.remove(), 220);
  }

  function modal(content) {
    closeModal();
    const backdrop = document.createElement("div");
    backdrop.className = "bdz-pwa-backdrop";
    backdrop.innerHTML = '<section class="bdz-pwa-card" role="dialog" aria-modal="true"></section>';
    const card = backdrop.querySelector(".bdz-pwa-card");
    card.lang = language();
    card.dir = language() === "ar" ? "rtl" : "ltr";
    card.innerHTML = content;
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) closeModal();
    });
    document.body.appendChild(backdrop);
    activeBackdrop = backdrop;
    requestAnimationFrame(() => backdrop.classList.add("is-visible"));
    return card;
  }

  function showInstall() {
    if (!isMobile() || isStandalone() || location.pathname.startsWith("/barber") ||
        isSnoozed(DISMISSED) || activeBackdrop) return;
    if (localStorage.getItem(INSTALLED) === "1") return;
    const copy = t();
    const card = modal(
      '<button class="bdz-pwa-close" type="button" aria-label="Close">×</button>' +
      '<div class="bdz-pwa-mark">B</div><div class="bdz-pwa-kicker">' + copy.kicker + '</div>' +
      '<h2>' + copy.installTitle + '</h2><p class="bdz-pwa-copy">' + copy.installCopy + '</p>' +
      '<div class="bdz-pwa-benefits">' + copy.benefits.map((item) => '<span>' + item + '</span>').join("") + '</div>' +
      '<button class="bdz-pwa-primary" data-install type="button">' + copy.install + '</button>' +
      '<button class="bdz-pwa-secondary" data-later type="button">' + copy.later + '</button>'
    );
    card.querySelector(".bdz-pwa-close").addEventListener("click", () => {
      later(DISMISSED, 30); closeModal();
    });
    card.querySelector("[data-later]").addEventListener("click", () => {
      later(DISMISSED, 30); closeModal();
    });
    card.querySelector("[data-install]").addEventListener("click", async () => {
      const installEvent = deferredInstallPrompt;
      if (installEvent) {
        deferredInstallPrompt = null;
        try {
          await installEvent.prompt();
          const choice = await installEvent.userChoice;
          if (choice && choice.outcome === "accepted") {
            try { localStorage.setItem(INSTALLED, "1"); } catch (_) {}
            closeModal();
            return;
          }
        } catch (_) {}
      }

      // iOS does not expose an API to open the browser's Add to Home Screen menu.
      // Show browser-specific instructions instead of opening the generic share sheet.
      const steps = isIOS() ? copy.iosSteps : copy.androidSteps;
      card.querySelector(".bdz-pwa-copy").textContent = copy.stepsTitle;
      card.querySelector(".bdz-pwa-benefits").innerHTML =
        '<div class="bdz-pwa-steps">' + steps.replace(/\\n/g, "<br>") + '</div>';
      card.querySelector("[data-install]").textContent = copy.later;
      card.querySelector("[data-install]").onclick = () => { later(DISMISSED, 30); closeModal(); };
    });
  }

  function base64UrlToBytes(value) {
    const padding = "=".repeat((4 - value.length % 4) % 4);
    const base64 = (value + padding).replace(/-/g, "+").replace(/_/g, "/");
    const raw = atob(base64);
    const bytes = new Uint8Array(raw.length);
    for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
    return bytes;
  }

  async function api(path, options) {
    const response = await fetch(path, Object.assign({
      credentials: "same-origin",
      cache: "no-store",
      headers: Object.assign({ "Accept": "application/json" },
        token() ? { "Authorization": "Bearer " + token() } : {})
    }, options || {}));
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) throw new Error(data.detail || data.error || "Request failed");
    return data;
  }

  async function subscribeToReminders() {
    if (!token()) throw new Error("Sign in to your client account first.");
    if (!("Notification" in window) || !("serviceWorker" in navigator) ||
        !("PushManager" in window)) throw new Error(t().failed);
    const permissionPromise = Notification.permission === "default"
      ? Notification.requestPermission()
      : Promise.resolve(Notification.permission);
    const permission = await permissionPromise;
    if (permission !== "granted") throw new Error(permission === "denied" ? t().denied : t().failed);

    const reg = await navigator.serviceWorker.register("/service-worker.js", { scope: "/" });
    const keyData = await api("/api/push/public-key");
    let subscription = await reg.pushManager.getSubscription();
    if (!subscription) {
      subscription = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: base64UrlToBytes(keyData.public_key)
      });
    }
    await api("/api/push/subscribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({}, subscription.toJSON(), { locale: language() }))
    });
    syncedReminderLocale = language();
    return true;
  }

  async function syncReminderLocale() {
    const locale = language();
    if (syncedReminderLocale === locale || reminderLocaleSyncInFlight || !token() ||
        !("serviceWorker" in navigator) || !("PushManager" in window)) return;
    reminderLocaleSyncInFlight = true;
    try {
      const reg = await navigator.serviceWorker.ready;
      const subscription = await reg.pushManager.getSubscription();
      if (!subscription) return;
      await api("/api/push/subscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({}, subscription.toJSON(), { locale }))
      });
      syncedReminderLocale = locale;
    } catch (_) {
      // A future app visit or locale change will retry the sync.
    } finally {
      reminderLocaleSyncInFlight = false;
    }
  }

  function showReminderOptIn() {
    const iosInstallRequired = isIOS() && !isStandalone();
    const blocked = !iosInstallRequired && "Notification" in window &&
      Notification.permission === "denied";
    if (!isMobile() || !token() || activeBackdrop) return;
    if (!iosInstallRequired && (!("Notification" in window) ||
        !("serviceWorker" in navigator) || !("PushManager" in window))) return;

    const copy = t();
    const description = iosInstallRequired
      ? copy.iosInstallCopy
      : (blocked ? (isIOS() ? copy.deniedIos : copy.denied) : copy.enableCopy);
    const action = iosInstallRequired
      ? '<button class="bdz-pwa-primary" data-ios-install-guide type="button">' + copy.iosInstallAction + '</button>'
      : (blocked ? '' : '<button class="bdz-pwa-primary" data-enable type="button">' + copy.enable + '</button>');
    const card = modal(
      '<div class="bdz-pwa-mark">🔔</div><div class="bdz-pwa-kicker">' + copy.reminderKicker + '</div>' +
      '<h2>' + copy.enableTitle + '</h2><p class="bdz-pwa-copy">' + description + '</p>' +
      action +
      '<button class="bdz-pwa-secondary" data-later type="button">' + copy.notNow + '</button>'
    );

    card.querySelector("[data-later]").addEventListener("click", closeModal);

    const installGuideButton = card.querySelector("[data-ios-install-guide]");
    if (installGuideButton) installGuideButton.addEventListener("click", () => {
      const copySteps = copy.iosSteps.replace(/\\\\n/g, "<br>");
      const copyNode = card.querySelector(".bdz-pwa-copy");
      copyNode.textContent = copy.stepsTitle;
      const steps = document.createElement("div");
      steps.className = "bdz-pwa-steps";
      steps.innerHTML = copySteps;
      copyNode.after(steps);
      installGuideButton.remove();
    });

    const enableButton = card.querySelector("[data-enable]");
    if (enableButton) enableButton.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      button.textContent = "...";
      try {
        await subscribeToReminders();
        closeModal();
        showToast(copy.enabled);
      } catch (error) {
        button.disabled = false;
        button.textContent = copy.enable;
        showToast(error && error.message ? error.message : copy.failed);
      }
    });
  }

  function showToast(message) {
    const node = document.createElement("div");
    node.textContent = message;
    node.lang = language();
    node.dir = language() === "ar" ? "rtl" : "ltr";
    node.style.cssText = "position:fixed;z-index:14010;left:16px;right:16px;bottom:calc(20px + env(safe-area-inset-bottom));max-width:420px;margin:auto;padding:13px 16px;border-radius:13px;background:#20262a;color:#f6f1e7;border:1px solid rgba(215,181,122,.35);box-shadow:0 12px 40px rgba(0,0,0,.32);font-size:13px;line-height:1.5;text-align:center";
    document.body.appendChild(node);
    window.setTimeout(() => node.remove(), 3600);
  }

  async function checkReminderSetup() {
    if (!isMobile() || !token() || activeBackdrop ||
        reminderPromptShownThisLaunch || reminderStatusCheckInFlight) return;

    // iOS web push is available only to a Home Screen web app. In Safari/other
    // browser tabs, show the Home Screen installation steps instead of calling
    // Notification.requestPermission(), which cannot grant iOS web push there.
    const iosInstallRequired = isIOS() && !isStandalone();
    if (iosInstallRequired) {
      reminderPromptShownThisLaunch = true;
      showReminderOptIn();
      return;
    }

    if (!("Notification" in window) || !("serviceWorker" in navigator) ||
        !("PushManager" in window)) return;

    if (Notification.permission !== "granted") {
      reminderPromptShownThisLaunch = true;
      showReminderOptIn();
      return;
    }

    reminderStatusCheckInFlight = true;
    try {
      const status = await api("/api/push/status");
      if (status.enabled) {
        await syncReminderLocale();
        return;
      }
      reminderPromptShownThisLaunch = true;
      showReminderOptIn();
    } catch (_) {
      // The next app entry or auth event will retry the account/subscription check.
    } finally {
      reminderStatusCheckInFlight = false;
    }
  }

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredInstallPrompt = event;
  });
  window.addEventListener("appinstalled", () => {
    try { localStorage.setItem(INSTALLED, "1"); } catch (_) {}
    closeModal();
  });
  window.addEventListener("focus", checkReminderSetup);
  window.addEventListener("pageshow", checkReminderSetup);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      reminderPromptShownThisLaunch = false;
      return;
    }
    if (document.visibilityState === "visible") checkReminderSetup();
  });
  window.addEventListener("barber-auth-changed", () => {
    checkReminderSetup();
  });
  window.addEventListener("lumiere:localechange", () => {
    syncedReminderLocale = "";
    syncReminderLocale();
  });
  window.addEventListener("storage", (event) => {
    if (event.key === TOKEN_KEY) checkReminderSetup();
    if (event.key === "lumiere_locale") {
      syncedReminderLocale = "";
      syncReminderLocale();
    }
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/service-worker.js", { scope: "/" }).catch(() => {});
  }
  if (isMobile() && !location.pathname.startsWith("/barber")) {
    if (!isStandalone()) {
      window.setTimeout(showInstall, 850);
      window.setTimeout(checkReminderSetup, 1500);
    } else {
      checkReminderSetup();
    }
    let attempts = 0;
    reminderCheckTimer = window.setInterval(() => {
      attempts += 1;
      checkReminderSetup();
      if (attempts >= 30) window.clearInterval(reminderCheckTimer);
    }, 2000);
  }
})();
</script>
"""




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
    let controls = header.querySelector("#barber-alert-controls");
    if (!controls) {
      controls = document.createElement("div");
      controls.id = "barber-alert-controls";
      header.appendChild(controls);
    }
    if (button.parentElement !== controls) controls.appendChild(button);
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

  // Auth and dashboard-render events replace the old document-wide observer.
  window.addEventListener("barber-auth-changed", () => {
    lastToken = readToken();
    window.setTimeout(() => {
      ensureButton();
      refreshStatus();
    }, 0);
  });
  window.addEventListener("barber-dashboard-rendered", ensureButton);

  window.addEventListener("focus", refreshStatus);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshStatus();
  });

  // A low-frequency fallback only checks for an auth change.
  window.setInterval(() => {
    const token = readToken();
    if (token !== lastToken) {
      lastToken = token;
      ensureButton();
      refreshStatus();
    }
  }, 12000);

  document.addEventListener("click", (event) => {
    if (event.target && event.target.closest && event.target.closest("[data-locale]")) {
      window.setTimeout(paintButton, 0);
    }
  }, true);

  window.setTimeout(() => {
    lastToken = readToken();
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
      el.style.setProperty('overflow-x', 'hidden', 'important');
      el.style.setProperty('overflow-y', 'auto', 'important');
      el.style.setProperty('-webkit-overflow-scrolling', 'touch');
    }
  };
  unlockDashboardScroll();
  window.addEventListener('load', unlockDashboardScroll, { once: true });
  window.addEventListener('resize', unlockDashboardScroll, { passive: true });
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
  if (window.__barberQazaNoticeReady) return;
  window.__barberQazaNoticeReady = true;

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

  const acceptedAlready = () => {
    if (window.__barberQazaAccepted) return true;
    try { return sessionStorage.getItem('barberdz_qaza_notice_accepted') === '1'; }
    catch (_) { return false; }
  };

  let activeOverlay = null;
  let refreshLocale = null;

  window.showQazaWarning = (onContinue) => {
    if (acceptedAlready()) {
      if (typeof onContinue === 'function') onContinue();
      return;
    }
    if (activeOverlay || document.getElementById('qaza-warning-overlay')) return;

    const overlay = document.createElement('div');
    overlay.id = 'qaza-warning-overlay';
    overlay.innerHTML =
      "<section id='qaza-warning-card' role='dialog' aria-modal='true' aria-labelledby='qaza-warning-title' aria-describedby='qaza-warning-copy'>" +
        "<button id='qaza-warning-close' type='button' aria-label='Close'>×</button>" +
        "<div id='qaza-warning-kicker'></div>" +
        "<h2 id='qaza-warning-title'></h2>" +
        "<p id='qaza-warning-copy'></p>" +
        "<div id='qaza-warning-image-frame'>" +
          "<img id='qaza-warning-image' alt='Example of a partially shaved haircut marked with a red cross' loading='eager' decoding='async'>" +
          "<span id='qaza-warning-mark' aria-hidden='true'>×</span>" +
        "</div>" +
        "<div id='qaza-warning-actions'><button id='qaza-warning-understood' type='button'></button></div>" +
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
    let localeObserver = null;

    const close = () => {
      overlay.remove();
      activeOverlay = null;
      refreshLocale = null;
      document.body.style.overflow = previousBodyOverflow;
      document.documentElement.style.overflow = previousRootOverflow;
      document.removeEventListener('keydown', onKeyDown);
      if (localeObserver) localeObserver.disconnect();
    };

    const onKeyDown = (event) => {
      if (event.key === 'Escape') close();
    };

    overlay.querySelector('#qaza-warning-close').addEventListener('click', close);
    overlay.querySelector('#qaza-warning-understood').addEventListener('click', () => {
      window.__barberQazaAccepted = true;
      try { sessionStorage.setItem('barberdz_qaza_notice_accepted', '1'); } catch (_) {}
      close();
      if (typeof onContinue === 'function') onContinue();
    });
    overlay.addEventListener('click', (event) => {
      if (event.target === overlay) close();
    });

    localize();
    refreshLocale = localize;
    activeOverlay = overlay;
    document.body.appendChild(overlay);
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';
    document.addEventListener('keydown', onKeyDown);
    overlay.querySelector('#qaza-warning-close').focus();

    localeObserver = new MutationObserver(() => {
      if (refreshLocale) refreshLocale();
    });
    localeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['lang']
    });
  };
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
<style id="barber-alert-controls-layout">
#barber-alert-controls {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: 0 0 auto;
  margin-inline-start: auto;
}
#barber-modal .modal-header { position: relative; }
@media (max-width: 520px) {
  #barber-modal .modal-header {
    position: relative !important;
    display: block !important;
    min-height: 88px !important;
    padding: 12px 14px !important;
  }
  #barber-modal-title { display: none !important; }
  #barber-alert-controls {
    position: absolute !important;
    top: 10px !important;
    right: 14px !important;
    display: flex !important;
    flex-direction: column !important;
    align-items: flex-end !important;
    justify-content: flex-start !important;
    gap: 7px !important;
    width: max-content;
    max-width: calc(100% - 64px);
    margin: 0 !important;
    z-index: 10;
  }
  #barber-alert-controls button {
    display: inline-flex;
    align-items: center;
    justify-content: flex-end;
    min-height: 34px !important;
    max-width: 100%;
    margin: 0 !important;
    padding: 0 10px !important;
    font-size: .67rem !important;
    white-space: nowrap;
  }
  #barber-modal-close {
    position: absolute !important;
    top: 12px !important;
    left: 14px !important;
    right: auto !important;
    margin: 0 !important;
    z-index: 11;
  }
}
</style>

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
    let controls = header.querySelector('#barber-alert-controls');
    if (!controls) {
      controls = document.createElement('div');
      controls.id = 'barber-alert-controls';
      header.appendChild(controls);
    }
    if (button.parentElement !== controls) controls.appendChild(button);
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
        window.dispatchEvent(new CustomEvent('barber-new-bookings', {
          detail: { bookings: newBookings }
        }));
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

  window.addEventListener('barber-auth-changed', () => {
    const token = readToken();
    if (token !== activeToken) {
      resetSession();
      activeToken = token;
    }
    if (token) pollBookings();
  });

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
        import re as _client_pwa_html_re
        html = _client_pwa_html_re.sub(
            r'(<meta\s+name=["\']apple-mobile-web-app-title["\']\s+content=["\'])[^"\']*(["\']\s*/?>)',
            lambda _match: _match.group(1) + "الحلاق حسان" + _match.group(2),
            html,
            count=1,
            flags=_client_pwa_html_re.IGNORECASE,
        )
        if "</head>" in html:
            html = html.replace(
                "</head>",
                '<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#D99A18"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="الحلاق حسان"><link rel="apple-touch-icon" sizes="192x192" href="/client-icon-192.png?v=gold-scissors-1"></head>',
                1,
            )
        if "</body>" in html:
            html = html.replace("</body>", _CUSTOMER_HEADER_SCRIPT + _QAZA_NOTICE_SCRIPT + _CLIENT_PWA_SCRIPT + "</body>", 1)
        else:
            html += _CUSTOMER_HEADER_SCRIPT + _CLIENT_PWA_SCRIPT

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
            if str(booking.get("status", "")).lower() == "confirmed":
                try:
                    queued = _schedule_client_booking_thank_you(booking)
                    _barber_push_logger.info(
                        "Client thank-you notification queue result: booking_id=%s queued=%s",
                        booking.get("id"), queued,
                    )
                except Exception:
                    _barber_push_logger.exception("A booking was confirmed, but its client thank-you notification could not be scheduled.")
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

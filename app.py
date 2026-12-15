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


def patch_database_bundle() -> None:
    """Use Vercel Marketplace Postgres pooling when it is provisioned."""
    db_file = APP_ROOT / "db.py"
    if not db_file.is_file():
        logger.warning("Database module is missing from the extracted source bundle.")
        return

    source = db_file.read_text(encoding="utf-8")
    old_is_postgres = '''def is_postgres() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())'''
    new_is_postgres = '''def _database_url() -> str:
    return (
        os.environ.get("DATABASE_URL_POOLED", "").strip()
        or os.environ.get("DATABASE_URL", "").strip()
    )


def is_postgres() -> bool:
    return bool(_database_url())'''

    if old_is_postgres in source:
        source = source.replace(old_is_postgres, new_is_postgres, 1)

    old_pool_url = '''        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError("DATABASE_URL is required for the production database.")'''
    new_pool_url = '''        database_url = _database_url()
        if not database_url:
            raise RuntimeError("DATABASE_URL or DATABASE_URL_POOLED is required for the production database.")'''
    if old_pool_url in source:
        source = source.replace(old_pool_url, new_pool_url, 1)

    old_pool_kwargs = '''            kwargs={"row_factory": dict_row},'''
    new_pool_kwargs = '''            kwargs={"row_factory": dict_row, "prepare_threshold": None},'''
    if old_pool_kwargs in source:
        source = source.replace(old_pool_kwargs, new_pool_kwargs, 1)

    db_file.write_text(source, encoding="utf-8")
    logger.info("Configured the database adapter to prefer Vercel's pooled Postgres URL.")


def patch_frontend_bundle() -> None:
    """Fix module resolution, login UX, and Arabic rendering in the extracted app."""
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

        old_font_url = "https://fonts.googleapis.com/css2?family=Alexandria:wght@400;500;600;700&display=swap"
        new_font_url = "https://fonts.googleapis.com/css2?family=Alexandria:wght@400;500;600;700&family=Noto+Sans+Arabic:wght@400;500;600;700&display=swap"
        if old_font_url in html:
            html = html.replace(old_font_url, new_font_url, 1)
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
        logger.info("Applied browser-safe Three.js loading and booking UI fallback.")
    elif "await import('./studio3d.js')" not in js:
        logger.warning("Could not match the expected 3D initialization block.")

    state_needle = "  authMode: 'register', // 'register' | 'login'\n"
    state_add = (
        state_needle
        + "  clientAuthMode: 'login',\n"
        + "  clientAuthError: '',\n"
    )
    if state_needle in js and "clientAuthMode: 'login'" not in js:
        js = js.replace(state_needle, state_add, 1)

    # The guest header's primary action is Login; signed-in users retain My Bookings.
    top_start = js.find("function renderTopBar()")
    top_end = js.find("function bindGlobalEvents()", top_start)
    if top_start >= 0 and top_end > top_start:
        topbar = js[top_start:top_end]
        guest_label = "        <span>My Bookings</span>"
        guest_pos = topbar.rfind(guest_label)
        if guest_pos >= 0:
            topbar = topbar[:guest_pos] + "        <span>Login</span>" + topbar[guest_pos + len(guest_label):]
            js = js[:top_start] + topbar + js[top_end:]

    # Replace only the signed-out branch; keep the existing bookings list unchanged.
    render_start = js.find("function renderClientModal() {")
    first_title = js.find("els.clientModalTitle.innerHTML", render_start)
    second_title = js.find("els.clientModalTitle.innerHTML", first_title + 1)
    if render_start >= 0 and first_title >= 0 and second_title > first_title:
        new_guest_branch = """function renderClientModal() {
  if (!state.user || state.user.role !== 'client') {
    const isRegister = state.clientAuthMode === 'register';
    els.clientModalTitle.innerHTML = UI_ICONS.user + '<span>' + (isRegister ? 'Create Account' : 'Login') + '</span>';

    const errorMarkup = state.clientAuthError
      ? '<div class="form-error-banner" role="alert">' + escapeHtml(state.clientAuthError) + '</div>'
      : '';

    if (isRegister) {
      els.clientModalBody.innerHTML =
        '<p class="sheet-subtitle">Create an account to manage your appointments and booking details.</p>' +
        '<div id="client-auth-err" aria-live="polite">' + errorMarkup + '</div>' +
        '<form class="form-grid client-auth-form" id="client-register-form" novalidate>' +
          '<div class="field-group">' +
            '<label class="field-label" for="cl-full-name">Full Name</label>' +
            '<input class="text-input" id="cl-full-name" type="text" placeholder="Your name" autocomplete="name" />' +
          '</div>' +
          '<div class="field-row-2">' +
            '<div class="field-group">' +
              '<label class="field-label" for="cl-phone">Phone Number</label>' +
              '<input class="text-input" id="cl-phone" type="tel" placeholder="e.g. 0612345678" autocomplete="tel" required />' +
            '</div>' +
            '<div class="field-group">' +
              '<label class="field-label" for="cl-phone-confirm">Confirm Phone Number</label>' +
              '<input class="text-input" id="cl-phone-confirm" type="tel" placeholder="Re-enter phone number" autocomplete="off" required />' +
            '</div>' +
          '</div>' +
          '<div class="field-group">' +
            '<label class="field-label" for="cl-email"><span>Email Address</span><span class="optional-tag">Optional</span></label>' +
            '<input class="text-input" id="cl-email" type="email" placeholder="you@example.com" autocomplete="email" />' +
          '</div>' +
          '<div class="field-row-2">' +
            '<div class="field-group">' +
              '<label class="field-label" for="cl-pw">Password</label>' +
              '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw" type="password" minlength="4" autocomplete="new-password" placeholder="Choose a password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw">' + UI_ICONS.eye + '</button></div>' +
            '</div>' +
            '<div class="field-group">' +
              '<label class="field-label" for="cl-pw-confirm">Confirm Password</label>' +
              '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw-confirm" type="password" minlength="4" autocomplete="new-password" placeholder="Confirm your password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw-confirm">' + UI_ICONS.eye + '</button></div>' +
            '</div>' +
          '</div>' +
          '<button class="btn btn-primary" type="submit">Create Account</button>' +
        '</form>' +
        '<div class="client-auth-switch"><span>Already have an account?</span><button type="button" id="client-back-to-login">Login</button></div>';

      bindPasswordToggles(els.clientModalBody);
      document.getElementById('client-register-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const phone = document.getElementById('cl-phone').value.trim();
        const password = document.getElementById('cl-pw').value;
        const confirmPassword = document.getElementById('cl-pw-confirm').value;
        if (password !== confirmPassword) {
          state.clientAuthError = 'Passwords do not match. Please re-check both fields.';
          renderClientModal();
          return;
        }
        try {
          const result = await api.register({
            full_name: document.getElementById('cl-full-name').value.trim(),
            phone,
            confirm_phone: document.getElementById('cl-phone-confirm').value.trim(),
            email: document.getElementById('cl-email').value.trim(),
            password,
            confirm_password: confirmPassword,
          });
          setToken(result.token);
          state.user = result.user;
          state.clientAuthError = '';
          await loadMyBookings();
          renderTopBar();
          renderClientModal();
          showToast('Account created successfully.');
        } catch (error) {
          state.clientAuthError = error.message || 'Account creation failed. Please try again.';
          renderClientModal();
        }
      });

      document.getElementById('client-back-to-login').addEventListener('click', () => {
        state.clientAuthMode = 'login';
        state.clientAuthError = '';
        renderClientModal();
      });
    } else {
      els.clientModalBody.innerHTML =
        '<p class="sheet-subtitle">Sign in with your phone number to access your bookings.</p>' +
        '<div id="client-auth-err" aria-live="polite">' + errorMarkup + '</div>' +
        '<form class="form-grid client-auth-form" id="client-login-form">' +
          '<div class="field-group">' +
            '<label class="field-label" for="cl-phone">Phone Number</label>' +
            '<input class="text-input" id="cl-phone" type="tel" placeholder="Enter your phone number" autocomplete="tel" required />' +
          '</div>' +
          '<div class="field-group">' +
            '<label class="field-label" for="cl-pw">Password</label>' +
            '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw" type="password" autocomplete="current-password" placeholder="Enter your password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw">' + UI_ICONS.eye + '</button></div>' +
          '</div>' +
          '<button class="btn btn-primary" type="submit">Login</button>' +
        '</form>' +
        '<div class="client-auth-switch"><span>New to Lumière?</span><button type="button" id="client-create-account">Create Account</button></div>';

      bindPasswordToggles(els.clientModalBody);
      document.getElementById('client-login-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        try {
          const result = await api.login({
            phone: document.getElementById('cl-phone').value.trim(),
            password: document.getElementById('cl-pw').value,
          });
          setToken(result.token);
          state.user = result.user;
          state.clientAuthError = '';
          await loadMyBookings();
          renderTopBar();
          renderClientModal();
        } catch (error) {
          state.clientAuthError = error.message || 'Sign in failed. Please try again.';
          renderClientModal();
        }
      });

      document.getElementById('client-create-account').addEventListener('click', () => {
        state.clientAuthMode = 'register';
        state.clientAuthError = '';
        renderClientModal();
      });
    }
    return;
  }
"""
        js = js[:render_start] + new_guest_branch + js[second_title:]

    # Reset to Login whenever a guest opens the account modal from the header.
    old_open_client = """async function openClientModal() {
  openModal(els.clientModal);"""
    new_open_client = """async function openClientModal() {
  if (!state.user || state.user.role !== 'client') {
    state.clientAuthMode = 'login';
    state.clientAuthError = '';
  }
  openModal(els.clientModal);"""
    if old_open_client in js:
        js = js.replace(old_open_client, new_open_client, 1)

    app_js_file.write_text(js, encoding="utf-8")

    # Add translations for the new guest account flow without replacing existing wording.
    i18n_file = APP_ROOT / "static" / "js" / "i18n.js"
    if i18n_file.is_file():
        i18n = i18n_file.read_text(encoding="utf-8")
        additions = {
            "Login": "  'Login': ['Connexion', 'تسجيل الدخول'],",
            "New to Lumière?": "  'New to Lumière?': ['Nouveau chez Lumière ?', 'جديد في لوميير؟'],",
            "Already have an account?": "  'Already have an account?': ['Vous avez déjà un compte ?', 'لديك حساب بالفعل؟'],",
            "Create an account to manage your appointments and booking details.": "  'Create an account to manage your appointments and booking details.': ['Créez un compte pour gérer vos rendez-vous et réservations.', 'أنشئ حساباً لإدارة مواعيدك وحجوزاتك.'],",
            "Sign in with your phone number to access your bookings.": "  'Sign in with your phone number to access your bookings.': ['Connectez-vous avec votre numéro de téléphone pour accéder à vos réservations.', 'سجّل الدخول برقم هاتفك للوصول إلى حجوزاتك.'],",
            "Full Name": "  'Full Name': ['Nom complet', 'الاسم الكامل'],",
            "Confirm Phone Number": "  'Confirm Phone Number': ['Confirmer le numéro de téléphone', 'تأكيد رقم الهاتف'],",
            "Confirm Password": "  'Confirm Password': ['Confirmer le mot de passe', 'تأكيد كلمة المرور'],",
            "Enter your phone number": "  'Enter your phone number': ['Saisissez votre numéro de téléphone', 'أدخل رقم هاتفك'],",
            "Enter your password": "  'Enter your password': ['Saisissez votre mot de passe', 'أدخل كلمة المرور'],",
            "Choose a password": "  'Choose a password': ['Choisissez un mot de passe', 'اختر كلمة مرور'],",
            "Confirm your password": "  'Confirm your password': ['Confirmez votre mot de passe', 'أكد كلمة المرور'],",
        }
        dict_start = i18n.find("const PHRASES = {")
        dict_end = i18n.find("\n};", dict_start)
        if dict_start >= 0 and dict_end > dict_start:
            missing = [line for key, line in additions.items() if "'" + key + "':" not in i18n[dict_start:dict_end]]
            if missing:
                i18n = i18n[:dict_end] + "\n" + "\n".join(missing) + i18n[dict_end:]
                i18n_file.write_text(i18n, encoding="utf-8")

    logger.info("Applied the signed-out Login/Create Account flow and account translations.")


def patch_arabic_styles() -> None:
    """Prevent Arabic glyph clipping and keep action controls aligned in RTL."""
    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if not css_file.is_file():
        logger.warning("Frontend styles.css is missing from the extracted source bundle.")
        return

    css = css_file.read_text(encoding="utf-8")
    marker = "/* Lumiere Arabic readability and RTL control alignment */"
    if marker not in css:
        css += """

/* Lumiere Arabic readability and RTL control alignment */
.client-auth-form {
  margin-top: 8px;
}
.client-auth-form .btn {
  width: 100%;
}
.client-auth-switch {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid rgba(212, 175, 122, 0.16);
  color: var(--text-secondary);
  font-size: 0.84rem;
  text-align: center;
}
.client-auth-switch button {
  min-height: 40px;
  padding: 6px 8px;
  border: 0;
  background: transparent;
  color: var(--gold-soft);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.client-auth-switch button:hover {
  color: var(--text-primary);
}

body.locale-ar {
  font-family: 'Noto Sans Arabic', 'Alexandria', Tahoma, Arial, sans-serif;
  line-height: 1.95;
}
body.locale-ar button,
body.locale-ar input,
body.locale-ar textarea,
body.locale-ar select,
body.locale-ar label,
body.locale-ar p,
body.locale-ar small {
  font-family: 'Noto Sans Arabic', 'Alexandria', Tahoma, Arial, sans-serif;
  line-height: 1.8;
}
body.locale-ar .glass-pill-btn,
body.locale-ar .btn,
body.locale-ar .auth-tab,
body.locale-ar .chair-cta-pill,
body.locale-ar .language-switch button {
  height: auto;
  min-height: 44px;
  padding-top: 7px;
  padding-bottom: 7px;
  line-height: 1.75;
  white-space: normal;
}
body.locale-ar .text-input,
body.locale-ar .text-area {
  height: auto;
  min-height: 48px;
  padding-top: 9px;
  padding-bottom: 9px;
  line-height: 1.8;
}
body.locale-ar .field-label,
body.locale-ar .field-hint,
body.locale-ar .sheet-title,
body.locale-ar .sheet-subtitle,
body.locale-ar .modal-title,
body.locale-ar .modal-body,
body.locale-ar .sheet-body {
  line-height: 1.95;
  overflow: visible;
}
body.locale-ar .field-label {
  align-items: flex-start;
  padding-block: 2px;
}
body.locale-ar .topbar-actions {
  direction: rtl;
  flex-wrap: wrap;
  gap: 8px;
}
body.locale-ar .field-row-2,
body.locale-ar .client-auth-switch {
  direction: rtl;
}
body.locale-ar .sheet-header,
body.locale-ar .calendar-nav,
body.locale-ar .footer-actions {
  direction: rtl;
}
body.locale-ar .language-switch {
  right: auto;
  left: clamp(12px, 4vw, 40px);
}
@media (max-width: 680px) {
  body.locale-ar .topbar-actions {
    max-width: calc(100vw - 150px);
    justify-content: flex-start;
  }
  body.locale-ar .glass-pill-btn {
    padding-inline: 10px;
    font-size: 0.76rem;
  }
  body.locale-ar .booking-sheet .sheet-footer .footer-actions {
    gap: 8px;
    flex-wrap: wrap;
  }
}
"""
        css_file.write_text(css, encoding="utf-8")
        logger.info("Applied Arabic font metrics, flexible button heights, and RTL alignment.")




def patch_barber_hacen_features() -> None:
    """Add persistent home-visit booking and location-based prices."""
    db_file = APP_ROOT / "db.py"
    db = db_file.read_text(encoding="utf-8")
    old_url = '''def _database_url() -> str:
    return (
        os.environ.get("DATABASE_URL_POOLED", "").strip()
        or os.environ.get("DATABASE_URL", "").strip()
    )'''
    new_url = '''def _database_url() -> str:
    for key in ("DATABASE_URL_POOLED", "DATABASE_URL", "POSTGRES_URL", "PRISMA_DATABASE_URL"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return ""'''
    if old_url in db:
        db = db.replace(old_url, new_url, 1)
    if "def _database_url() -> str:" not in db:
        old = '''def is_postgres() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())'''
        new = new_url + '''


def is_postgres() -> bool:
    return bool(_database_url())'''
        db = db.replace(old, new, 1)
    db = db.replace('kwargs={"row_factory": dict_row},',
                    'kwargs={"row_factory": dict_row, "prepare_threshold": None},', 1)
    migration = '''def _ensure_visit_schema(conn) -> None:
    if is_postgres():
        conn.execute("ALTER TABLE services ADD COLUMN IF NOT EXISTS price_at_shop DOUBLE PRECISION")
        conn.execute("ALTER TABLE services ADD COLUMN IF NOT EXISTS price_at_home DOUBLE PRECISION")
        conn.execute("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS visit_type TEXT NOT NULL DEFAULT 'salon'")
        conn.execute("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS visit_address TEXT NOT NULL DEFAULT ''")
    else:
        sc = {r["name"] for r in conn.execute("PRAGMA table_info(services)").fetchall()}
        bc = {r["name"] for r in conn.execute("PRAGMA table_info(bookings)").fetchall()}
        if "price_at_shop" not in sc:
            conn.execute("ALTER TABLE services ADD COLUMN price_at_shop REAL")
        if "price_at_home" not in sc:
            conn.execute("ALTER TABLE services ADD COLUMN price_at_home REAL")
        if "visit_type" not in bc:
            conn.execute("ALTER TABLE bookings ADD COLUMN visit_type TEXT NOT NULL DEFAULT 'salon'")
        if "visit_address" not in bc:
            conn.execute("ALTER TABLE bookings ADD COLUMN visit_address TEXT NOT NULL DEFAULT ''")


'''
    if "_ensure_visit_schema" not in db:
        db = db.replace("def init_db() -> None:", migration + "def init_db() -> None:", 1)
    schema = "        conn.executescript(_postgres_schema() if is_postgres() else _sqlite_schema())"
    if schema in db and "\n        _ensure_visit_schema(conn)" not in db:
        db = db.replace(schema, schema + "\n        _ensure_visit_schema(conn)", 1)
    db = db.replace("if admin_phone and len(admin_password) >= 12:",
                    "if admin_phone and len(admin_password) >= 8:", 1)
    existing_admin_marker = '        svc_count = conn.execute("SELECT COUNT(*) AS c FROM services").fetchone()["c"]'
    existing_admin_update = '''        else:
            admin_phone = os.environ.get("BARBER_ADMIN_PHONE", "").strip()
            admin_password = os.environ.get("BARBER_ADMIN_PASSWORD", "")
            admin_email = os.environ.get("BARBER_ADMIN_EMAIL", "").strip()
            admin_name = os.environ.get("BARBER_ADMIN_NAME", "Barber Hacen").strip()
            if admin_phone and len(admin_password) >= 8:
                conn.execute(
                    "UPDATE users SET phone = ?, email = ?, password_hash = ?, full_name = ? WHERE id = ?",
                    (normalize_phone(admin_phone), admin_email, hash_password(admin_password), admin_name, barber["id"]),
                )

'''
    if existing_admin_update.strip() not in db and existing_admin_marker in db:
        db = db.replace(existing_admin_marker, existing_admin_update + existing_admin_marker, 1)
    seed_point = "        # Sample/demo users and bookings are only for local development and automated demos."
    backfill = '''        conn.execute("UPDATE services SET price_at_shop = price WHERE price_at_shop IS NULL")
        conn.execute("UPDATE services SET price_at_home = price WHERE price_at_home IS NULL")

'''
    if backfill.strip() not in db and seed_point in db:
        db = db.replace(seed_point, backfill + seed_point, 1)
    db_file.write_text(db, encoding="utf-8")

    server_file = APP_ROOT / "server.py"
    server = server_file.read_text(encoding="utf-8")
    old_input = '''    service_ids = data.get("service_ids", [])

    try:
        date.fromisoformat(booking_date)'''
    new_input = '''    service_ids = data.get("service_ids", [])
    visit_type = str(data.get("visit_type", "salon")).strip().lower()
    visit_address = str(data.get("visit_address", "")).strip()[:500]
    if visit_type not in {"salon", "domicile"}:
        return json_error("Please choose the salon or a home visit.")
    if visit_type == "domicile" and len(visit_address) < 5:
        return json_error("Please enter your full home address.")
    if visit_type == "salon":
        visit_address = ""

    try:
        date.fromisoformat(booking_date)'''
    if old_input in server:
        server = server.replace(old_input, new_input, 1)
    server = server.replace(
        "SELECT id, name, price, duration_min, icon\n            FROM services",
        "SELECT id, name, price, price_at_shop, price_at_home, duration_min, icon\n            FROM services", 1)
    old_calc = '''        selected_services = [dict(r) for r in svc_rows]
        total_price = sum(float(s["price"]) for s in selected_services)'''
    new_calc = '''        selected_services = [dict(r) for r in svc_rows]
        for service in selected_services:
            location_price = service.get("price_at_home") if visit_type == "domicile" else service.get("price_at_shop")
            service["price"] = float(location_price if location_price is not None else service["price"])
        total_price = sum(float(s["price"]) for s in selected_services)'''
    if old_calc in server:
        server = server.replace(old_calc, new_calc, 1)
    old_insert = '''            INSERT INTO bookings (
                ref_code, client_id, booking_date, booking_time,
                services_json, total_price, total_duration,
                status, barber_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', '', ?, ?)'''
    new_insert = '''            INSERT INTO bookings (
                ref_code, client_id, booking_date, booking_time, visit_type, visit_address,
                services_json, total_price, total_duration,
                status, barber_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', '', ?, ?)'''
    if old_insert in server:
        server = server.replace(old_insert, new_insert, 1)
    server = server.replace(
        '''                booking_time,
                json.dumps(selected_services),''',
        '''                booking_time,
                visit_type,
                visit_address,
                json.dumps(selected_services),''', 1)
    old_price = 'price = max(0.0, float(data.get("price", 25)))'
    new_price = '''price_at_shop = max(0.0, float(data.get("price_at_shop", data.get("price", 25))))
        price_at_home = max(0.0, float(data.get("price_at_home", data.get("price", 25))))
        price = price_at_shop'''
    if old_price in server:
        server = server.replace(old_price, new_price)
    server = server.replace(
        '''INSERT INTO services (name, description, duration_min, price, icon, active, sort_order)
            VALUES (?, ?, ?, ?, ?, 1, ?)''',
        '''INSERT INTO services (name, description, duration_min, price, price_at_shop, price_at_home, icon, active, sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)''', 1)
    server = server.replace(
        "(name, description, duration_min, price, icon, max_order + 1),",
        "(name, description, duration_min, price, price_at_shop, price_at_home, icon, max_order + 1),", 1)
    server = server.replace(
        '''SET name = ?, description = ?, duration_min = ?, price = ?, icon = ?, active = ?
            WHERE id = ?''',
        '''SET name = ?, description = ?, duration_min = ?, price = ?, price_at_shop = ?, price_at_home = ?, icon = ?, active = ?
            WHERE id = ?''', 1)
    server = server.replace(
        "(name, description, duration_min, price, icon, active, svc_id),",
        "(name, description, duration_min, price, price_at_shop, price_at_home, icon, active, svc_id),", 1)
    server_file.write_text(server, encoding="utf-8")

    index_file = APP_ROOT / "static" / "index.html"
    html = index_file.read_text(encoding="utf-8")
    html = html.replace("<title>LUMIÈRE — Luxury Barber Atelier</title>",
                        "<title>Barber Hacen (الحلاق حسان) — Barber Studio</title>", 1)
    html = html.replace('aria-label="Lumière Barber Studio"',
                        'aria-label="Barber Hacen — الحلاق حسان"', 1)
    html = html.replace('<span class="brand-text">LUMIÈRE</span>',
        '<span class="brand-text"><span class="brand-name">Barber Hacen</span><span class="brand-name-ar" lang="ar" dir="rtl">الحلاق حسان</span></span>', 1)
    index_file.write_text(html, encoding="utf-8")

    app_file = APP_ROOT / "static" / "js" / "app.js"
    js = app_file.read_text(encoding="utf-8")
    js = js.replace(
        "  selectedServiceIds: [],\n  authMode: 'register', // 'register' | 'login'",
        "  selectedServiceIds: [],\n  visitType: '',\n  visitAddress: '',\n  visitStepComplete: false,\n  authMode: 'register', // 'register' | 'login'", 1)
    js = js.replace(
        "    state.selectedServiceIds = [];\n    state.daySlots = [];",
        "    state.selectedServiceIds = [];\n    state.visitType = '';\n    state.visitAddress = '';\n    state.visitStepComplete = false;\n    state.daySlots = [];", 1)

    top_start = js.find("function renderTopBar() {")
    top_end = js.find("/* ============================================================================", top_start)
    if top_start >= 0 and top_end > top_start:
        topbar = js[top_start:top_end]
        label = "<span>My Bookings</span>"
        p = topbar.rfind(label)
        if p >= 0:
            topbar = topbar[:p] + "<span>Login</span>" + topbar[p + len(label):]
            js = js[:top_start] + topbar + js[top_end:]

    old_steps = '''  const steps = [
    { num: 1, label: 'Date & Hour' },
    { num: 2, label: 'Services' },
    { num: 3, label: state.user ? 'Confirm' : 'Account' },
  ];
  els.sheetStepper.innerHTML = steps
    .map((s, idx) => {
      const isDone = state.step > s.num || state.step === 4;
      const isActive = state.step === s.num;'''
    new_steps = '''  const steps = [
    { num: 1, label: 'Visit location' },
    { num: 2, label: 'Date & Hour' },
    { num: 3, label: 'Services' },
    { num: 4, label: state.user ? 'Confirm' : 'Account' },
  ];
  const visibleStep = state.visitStepComplete ? Math.min(state.step + 1, 4) : 1;
  els.sheetStepper.innerHTML = steps
    .map((s, idx) => {
      const isDone = visibleStep > s.num || state.step === 4;
      const isActive = state.step !== 4 && visibleStep === s.num;'''
    if old_steps in js:
        js = js.replace(old_steps, new_steps, 1)
    js = js.replace(
        '''  if (state.step === 1) {
    renderStepCalendar();''',
        '''  if (!state.visitStepComplete) {
    renderStepVisitType();
  } else if (state.step === 1) {
    renderStepCalendar();''', 1)

    visit_renderer = '''function renderStepVisitType() {
  const isSalon = state.visitType === 'salon';
  const isHome = state.visitType === 'domicile';
  els.sheetBody.innerHTML =
    '<h2 class="sheet-title" id="sheet-heading">Where would you like your appointment?</h2>' +
    '<p class="sheet-subtitle">Choose the salon or have the barber come to your home.</p>' +
    '<div class="visit-mode-grid">' +
      '<button type="button" class="visit-mode-card ' + (isSalon ? 'selected' : '') + '" data-visit-type="salon" aria-pressed="' + isSalon + '">' +
        '<span class="visit-mode-icon" aria-hidden="true">✂</span><strong>At the salon</strong><small>Visit the barber\\'s salon</small>' +
      '</button>' +
      '<button type="button" class="visit-mode-card ' + (isHome ? 'selected' : '') + '" data-visit-type="domicile" aria-pressed="' + isHome + '">' +
        '<span class="visit-mode-icon" aria-hidden="true">⌂</span><strong>At your home</strong><small>The barber comes to your address</small>' +
      '</button>' +
    '</div>' +
    (isHome
      ? '<div class="field-group visit-address-field"><label class="field-label" for="visit-address">Home address</label><textarea class="text-area" id="visit-address" rows="3" maxlength="500" placeholder="Enter the full address">' + escapeHtml(state.visitAddress) + '</textarea><small class="field-hint">Include the street, building, and area so the barber can find you.</small></div>'
      : '<p class="visit-price-note">Service prices depend on the visit location.</p>');
  els.sheetFooter.innerHTML = '<div class="footer-actions"><button type="button" class="btn btn-primary" id="visit-type-next" ' +
    (!state.visitType ? 'disabled' : '') + '>Continue</button></div>';
  els.sheetBody.querySelectorAll('[data-visit-type]').forEach((button) => {
    button.addEventListener('click', () => { state.visitType = button.dataset.visitType; renderSheet(); });
  });
  const addressInput = document.getElementById('visit-address');
  if (addressInput) addressInput.addEventListener('input', () => { state.visitAddress = addressInput.value; });
  document.getElementById('visit-type-next').addEventListener('click', () => {
    if (!state.visitType) return showToast('Choose a visit location first.', true);
    if (state.visitType === 'domicile' && state.visitAddress.trim().length < 5) return showToast('Enter your full home address.', true);
    state.visitStepComplete = true;
    state.step = 1;
    renderSheet();
  });
}


'''
    if "function renderStepVisitType()" not in js:
        js = js.replace("function renderStepCalendar() {", visit_renderer + "function renderStepCalendar() {", 1)

    cal_old = '''    <p class="sheet-subtitle">Closed or fully booked days are locked. Tap an open day to view hours.</p>

    <div class="calendar-card">'''
    cal_new = '''    <p class="sheet-subtitle">Closed or fully booked days are locked. Tap an open day to view hours.</p>
    <div class="visit-selection-summary">
      <span><strong>${state.visitType === 'domicile' ? 'Home visit' : 'At the salon'}</strong>${state.visitType === 'domicile' ? ' · ' + escapeHtml(state.visitAddress) : ''}</span>
      <button type="button" class="link-btn" id="change-visit-type-btn">Change</button>
    </div>

    <div class="calendar-card">'''
    if cal_old in js:
        js = js.replace(cal_old, cal_new, 1)
    change_marker = "  const retryCalendarBtn = document.getElementById('cal-retry-btn');"
    change_code = '''  const changeVisitTypeBtn = document.getElementById('change-visit-type-btn');
  if (changeVisitTypeBtn) changeVisitTypeBtn.addEventListener('click', () => {
    state.visitStepComplete = false;
    renderSheet();
  });

'''
    if change_code not in js and change_marker in js:
        js = js.replace(change_marker, change_code + change_marker, 1)

    price_helper = '''function getServicePrice(service) {
  const value = state.visitType === 'domicile' ? service.price_at_home : service.price_at_shop;
  return Number(value ?? service.price ?? 0);
}

'''
    if "function getServicePrice(service)" not in js:
        js = js.replace("function getSelectedServicesSummary() {", price_helper + "function getSelectedServicesSummary() {", 1)
    js = js.replace("chosen.reduce((acc, s) => acc + Number(s.price), 0)",
                    "chosen.reduce((acc, s) => acc + getServicePrice(s), 0)", 1)
    js = js.replace("${Number(svc.price).toFixed(0)}", "${getServicePrice(svc).toFixed(0)}", 1)

    old_booking_payload = '''      date: state.selectedDate,
      time: state.selectedTime,
      service_ids: state.selectedServiceIds,'''
    new_booking_payload = '''      date: state.selectedDate,
      time: state.selectedTime,
      service_ids: state.selectedServiceIds,
      visit_type: state.visitType,
      visit_address: state.visitAddress,'''
    if old_booking_payload in js:
        js = js.replace(old_booking_payload, new_booking_payload, 1)

    old_ticket = '''        <div class="ticket-row"><span>Date & Time</span><strong>${escapeHtml(formatReadableDate(b.booking_date))} · ${escapeHtml(b.booking_time)}</strong></div>'''
    new_ticket = old_ticket + '''
        <div class="ticket-row"><span>Visit location</span><strong>${b.visit_type === 'domicile' ? 'Home visit · ' + escapeHtml(b.visit_address || '') : 'At the salon'}</strong></div>'''
    if old_ticket in js:
        js = js.replace(old_ticket, new_ticket, 1)
    old_booking_date = '''<div class="booking-datetime">${escapeHtml(formatReadableDate(b.booking_date))} at ${escapeHtml(b.booking_time)}</div>'''
    new_booking_date = old_booking_date + '''
              <div class="booking-location">${b.visit_type === 'domicile' ? 'Home visit · ' + escapeHtml(b.visit_address || '') : 'At the salon'}</div>'''
    js = js.replace(old_booking_date, new_booking_date)

    old_price_form = '''      <div class="field-row-2">
        <div class="field-group">
          <label class="field-label" for="svc-price">Price ($)</label>
          <input class="text-input" id="svc-price" type="number" min="0" step="1" value="${svc ? svc.price : 30}" required />
        </div>
        <div class="field-group">
          <label class="field-label" for="svc-dur">Duration (min)</label>
          <input class="text-input" id="svc-dur" type="number" min="5" max="240" step="5" value="${svc ? svc.duration_min : 30}" required />
        </div>
      </div>'''
    new_price_form = '''      <div class="field-row-2">
        <div class="field-group">
          <label class="field-label" for="svc-price-shop">Salon price ($)</label>
          <input class="text-input" id="svc-price-shop" type="number" min="0" step="1" value="${svc ? (svc.price_at_shop ?? svc.price) : 30}" required />
        </div>
        <div class="field-group">
          <label class="field-label" for="svc-price-home">Home visit price ($)</label>
          <input class="text-input" id="svc-price-home" type="number" min="0" step="1" value="${svc ? (svc.price_at_home ?? svc.price) : 40}" required />
        </div>
      </div>
      <div class="field-group">
        <label class="field-label" for="svc-dur">Duration (min)</label>
        <input class="text-input" id="svc-dur" type="number" min="5" max="240" step="5" value="${svc ? svc.duration_min : 30}" required />
      </div>'''
    if old_price_form in js:
        js = js.replace(old_price_form, new_price_form, 1)
    old_price_payload = "      price: Number(document.getElementById('svc-price').value),"
    new_price_payload = '''      price: Number(document.getElementById('svc-price-shop').value),
      price_at_shop: Number(document.getElementById('svc-price-shop').value),
      price_at_home: Number(document.getElementById('svc-price-home').value),'''
    if old_price_payload in js:
        js = js.replace(old_price_payload, new_price_payload, 1)
    old_admin_price = '''<div style="font-size:0.76rem; color:var(--gold-soft); margin-top:3px;">${Number(svc.price).toFixed(0)} · ${svc.duration_min} min</div>'''
    new_admin_price = '''<div style="font-size:0.76rem; color:var(--gold-soft); margin-top:3px;">Salon ${Number(svc.price_at_shop ?? svc.price).toFixed(0)} · Home ${Number(svc.price_at_home ?? svc.price).toFixed(0)} · ${svc.duration_min} min</div>'''
    if old_admin_price in js:
        js = js.replace(old_admin_price, new_admin_price, 1)
    app_file.write_text(js, encoding="utf-8")

    i18n_file = APP_ROOT / "static" / "js" / "i18n.js"
    if i18n_file.is_file():
        i18n = i18n_file.read_text(encoding="utf-8")
        lines = [
            "  'Visit location': ['Lieu du rendez-vous', 'مكان الموعد'],",
            "  'Where would you like your appointment?': ['Où souhaitez-vous votre rendez-vous ?', 'أين ترغب في أن يكون موعدك؟'],",
            "  'Choose the salon or have the barber come to your home.': ['Choisissez le salon ou faites venir le barbier chez vous.', 'اختر الصالون أو اطلب من الحلاق المجيء إلى منزلك.'],",
            "  'At the salon': ['Au salon', 'في الصالون'],",
            "  'Visit the barber\\'s salon': ['Rendez-vous au salon du barbier', 'اذهب إلى صالون الحلاقة'],",
            "  'At your home': ['À domicile', 'في منزلك'],",
            "  'The barber comes to your address': ['Le barbier se déplace à votre adresse', 'يأتي الحلاق إلى عنوانك'],",
            "  'Home address': ['Adresse du domicile', 'عنوان المنزل'],",
            "  'Enter the full address': ['Saisissez votre adresse complète', 'أدخل العنوان كاملاً'],",
            "  'Include the street, building, and area so the barber can find you.': ['Indiquez la rue, le bâtiment et le quartier pour que le barbier vous trouve.', 'اذكر الشارع والمبنى والحي حتى يتمكن الحلاق من الوصول إليك.'],",
            "  'Continue': ['Continuer', 'متابعة'],",
            "  'Change': ['Modifier', 'تغيير'],",
            "  'Choose a visit location first.': ['Choisissez d’abord le lieu du rendez-vous.', 'اختر مكان الموعد أولاً.'],",
            "  'Enter your full home address.': ['Saisissez votre adresse complète.', 'أدخل عنوان منزلك كاملاً.'],",
            "  'Service prices depend on the visit location.': ['Les tarifs varient selon le lieu du rendez-vous.', 'تختلف أسعار الخدمات حسب مكان الموعد.'],",
            "  'Home visit': ['À domicile', 'زيارة منزلية'],",
        ]
        if "const PHRASES = {" in i18n:
            missing = [line for line in lines if ("'" + line.split("'")[1] + "':") not in i18n]
            if missing:
                i18n = i18n.replace("const PHRASES = {", "const PHRASES = {\n" + "\n".join(missing), 1)
                i18n_file.write_text(i18n, encoding="utf-8")

    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        css_marker = "/* Barber Hacen home-visit booking and mobile Arabic fixes */"
        if css_marker not in css:
            css += '''

/* Barber Hacen home-visit booking and mobile Arabic fixes */
.brand-text { display:flex; flex-direction:column; align-items:flex-start; gap:2px; letter-spacing:.04em; line-height:1.08; }
.brand-name { font-size:.98rem; font-weight:700; letter-spacing:.035em; }
.brand-name-ar { font-family:'Noto Sans Arabic','Alexandria',Tahoma,sans-serif; font-size:.7rem; font-weight:600; letter-spacing:0; line-height:1.7; direction:rtl; }
.visit-mode-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; margin-top:18px; }
.visit-mode-card { display:flex; min-width:0; min-height:148px; flex-direction:column; align-items:flex-start; justify-content:center; gap:8px; padding:18px; border:1px solid rgba(212,175,122,.24); border-radius:16px; background:rgba(255,255,255,.035); color:var(--text-primary); text-align:start; cursor:pointer; }
.visit-mode-card:hover,.visit-mode-card.selected { border-color:var(--gold-soft); background:rgba(212,175,122,.1); }
.visit-mode-card.selected { box-shadow:0 0 0 1px rgba(212,175,122,.24),0 8px 24px rgba(0,0,0,.16); }
.visit-mode-icon { display:grid; width:42px; height:42px; place-items:center; border-radius:12px; background:rgba(212,175,122,.12); color:var(--gold-soft); font-size:1.6rem; }
.visit-mode-card strong { font-size:.98rem; line-height:1.7; }
.visit-mode-card small,.visit-price-note { color:var(--text-secondary); font-size:.8rem; line-height:1.8; }
.visit-address-field { margin-top:18px; }
.visit-selection-summary { display:flex; align-items:center; justify-content:space-between; gap:10px; margin:0 0 14px; padding:10px 12px; border:1px solid rgba(212,175,122,.2); border-radius:12px; color:var(--text-secondary); font-size:.82rem; line-height:1.8; }
.booking-location { margin-top:5px; color:var(--gold-soft); font-size:.8rem; line-height:1.8; overflow-wrap:anywhere; }
body.locale-ar .brand-text,html[lang="ar"] .brand-text { align-items:flex-start; letter-spacing:0; }
body.locale-ar .brand-name-ar,html[lang="ar"] .brand-name-ar { align-self:flex-start; line-height:1.8; }
body.locale-ar,body.locale-ar button,body.locale-ar input,body.locale-ar textarea,body.locale-ar select,html[lang="ar"] body,html[lang="ar"] button,html[lang="ar"] input,html[lang="ar"] textarea,html[lang="ar"] select { font-family:'Noto Sans Arabic','Alexandria',Tahoma,Arial,sans-serif; line-height:1.9; letter-spacing:0; }
body.locale-ar .sheet-title,body.locale-ar .sheet-subtitle,body.locale-ar .step-chip,body.locale-ar .field-label,body.locale-ar .field-hint,body.locale-ar .service-name,body.locale-ar .service-desc,body.locale-ar .btn,body.locale-ar .glass-pill-btn,body.locale-ar .booking-ref,body.locale-ar .booking-location,body.locale-ar .ticket-row,body.locale-ar .visit-mode-card,body.locale-ar .visit-selection-summary,html[lang="ar"] .sheet-title,html[lang="ar"] .sheet-subtitle,html[lang="ar"] .field-label,html[lang="ar"] .service-name,html[lang="ar"] .service-desc { height:auto; min-height:0; max-height:none; overflow:visible; text-overflow:clip; white-space:normal; line-height:1.95; padding-block:2px; }
body.locale-ar .sheet-body,body.locale-ar .modal-body,body.locale-ar .booking-sheet { min-height:0; overflow-wrap:anywhere; }
body.locale-ar .booking-sheet,body.locale-ar .modal-panel { overflow-y:auto; -webkit-overflow-scrolling:touch; }
body.locale-ar .field-group,body.locale-ar .field-row-2,body.locale-ar .service-card,body.locale-ar .service-info { min-width:0; }
body.locale-ar .field-label { align-items:flex-start; }
body.locale-ar input[type="tel"],body.locale-ar input[type="email"] { direction:ltr; text-align:left; }
@media (max-width:680px) {
  .visit-mode-grid { grid-template-columns:1fr; }
  .visit-mode-card { min-height:104px; padding:14px; }
  body.locale-ar .topbar { align-items:flex-start; gap:8px; }
  body.locale-ar .topbar-actions { max-width:calc(100vw - 150px); flex-wrap:wrap; justify-content:flex-start; }
  body.locale-ar .glass-pill-btn,body.locale-ar .topbar-actions button { height:auto; min-height:44px; max-width:100%; padding:8px 10px; line-height:1.65; white-space:normal; }
  body.locale-ar .stepper { flex-wrap:wrap; gap:7px; align-items:center; }
  body.locale-ar .step-chip { height:auto; min-height:34px; padding:6px 8px; line-height:1.65; }
  body.locale-ar .field-row-2 { grid-template-columns:minmax(0,1fr); }
  body.locale-ar .service-card { min-height:0; height:auto; overflow:visible; align-items:start; }
  body.locale-ar .service-info { overflow:visible; }
  body.locale-ar .service-name,body.locale-ar .service-desc { display:block; overflow:visible; white-space:normal; }
  body.locale-ar .footer-actions { flex-wrap:wrap; gap:8px; }
  body.locale-ar .footer-actions .btn { min-height:46px; height:auto; white-space:normal; line-height:1.7; }
}
'''
            css_file.write_text(css, encoding="utf-8")
    logger.info("Applied Barber Hacen home-visit selection, prices, branding, and Arabic mobile fixes.")




def patch_mobile_sheet_and_arabic_default() -> None:
    """Keep the booking actions fixed, prevent iOS input zoom, and default to Arabic."""
    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        css_marker = "/* Fixed booking footer, mobile no-zoom, and Arabic default */"
        if css_marker not in css:
            css += '''

/* Fixed booking footer, mobile no-zoom, and Arabic default */
/* The sheet itself must never become the scrolling region. Only its body scrolls. */
.booking-sheet,
body.locale-ar .booking-sheet {
  display: flex;
  flex-direction: column;
  overflow: hidden !important;
  min-height: 0;
}
.sheet-handle-row,
.sheet-header {
  flex: 0 0 auto;
}
.sheet-body,
body.locale-ar .sheet-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto !important;
  overscroll-behavior-y: contain;
  -webkit-overflow-scrolling: touch;
}
.sheet-footer {
  position: relative;
  z-index: 20;
  flex: 0 0 auto;
  width: 100%;
  margin-top: auto;
  background: rgba(14, 17, 24, 0.97);
  box-shadow: 0 -10px 28px rgba(0, 0, 0, 0.22);
  border-top: 1px solid rgba(255, 255, 255, 0.09);
}
.field-hint.error,
.field-hint.ok {
  display: block;
  min-height: 1.35em;
  margin-top: 5px;
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.6;
}
.field-hint.error { color: #ff8585; }
.field-hint.ok { color: #71d7a2; }

@media (max-width: 679px) {
  /* iOS Safari zooms focused controls below 16px. Keep editable controls at 16px. */
  .text-input,
  .text-area,
  input[type="text"],
  input[type="tel"],
  input[type="email"],
  input[type="password"],
  input[type="number"],
  input[type="search"],
  select {
    font-size: 16px !important;
  }
  .sheet-footer {
    padding-bottom: max(14px, env(safe-area-inset-bottom));
  }
  .sheet-footer .footer-actions {
    min-width: 0;
    flex-wrap: wrap;
  }
  .sheet-footer .btn {
    min-height: 46px;
    height: auto;
  }
}
'''
            css_file.write_text(css, encoding="utf-8")

    i18n_file = APP_ROOT / "static" / "js" / "i18n.js"
    if i18n_file.is_file():
        i18n = i18n_file.read_text(encoding="utf-8")
        i18n = i18n.replace("let activeLocale = 'en';", "let activeLocale = 'ar';", 1)
        i18n = i18n.replace(
            "return ['en', 'fr', 'ar'].includes(stored) ? stored : 'en';",
            "return ['en', 'fr', 'ar'].includes(stored) ? stored : 'ar';",
            1,
        )
        i18n = i18n.replace("return 'en';", "return 'ar';", 1)
        i18n_file.write_text(i18n, encoding="utf-8")

    app_file = APP_ROOT / "static" / "js" / "app.js"
    if app_file.is_file():
        js = app_file.read_text(encoding="utf-8")
        js = js.replace(
            '<span class="field-hint" id="phone-match-hint"></span>',
            '<span class="field-hint" id="phone-match-hint" role="status" aria-live="polite"></span>',
            1,
        )
        js = js.replace(
            '<span class="field-hint" id="pw-match-hint"></span>',
            '<span class="field-hint" id="pw-match-hint" role="status" aria-live="polite"></span>',
            1,
        )
        old_phone_check = '''    const checkPhoneMatch = () => {
      const a = p1.value.replace(/\\\\s+/g, '');
      const b = p2.value.replace(/\\\\s+/g, '');
      if (!b) {
        p2.classList.remove('valid', 'invalid');
        pHint.textContent = '';
        pHint.className = 'field-hint';
      } else if (a === b) {'''
        new_phone_check = '''    const checkPhoneMatch = () => {
      const a = p1.value.replace(/\\\\D/g, '');
      const b = p2.value.replace(/\\\\D/g, '');
      if (!b) {
        p2.classList.remove('valid', 'invalid');
        pHint.textContent = '';
        pHint.className = 'field-hint';
      } else if (a.length > 0 && a === b) {'''
        if old_phone_check in js:
            js = js.replace(old_phone_check, new_phone_check, 1)
        # Normalize phone input to digits only (spaces, dashes, and plus signs are ignored).
        js = js.replace("const a = p1.value.replace(/\\s+/g, '');", "const a = p1.value.replace(/\\D/g, '');")
        js = js.replace("const b = p2.value.replace(/\\s+/g, '');", "const b = p2.value.replace(/\\D/g, '');")
        app_file.write_text(js, encoding="utf-8")

    logger.info("Applied fixed footer, mobile 16px inputs, live match feedback, and Arabic default.")



def patch_final_customer_booking_ux() -> None:
    app_file = APP_ROOT / "static" / "js" / "app.js"
    if app_file.is_file():
        js = app_file.read_text(encoding="utf-8")
        js = js.replace(
            "  visitStepComplete: false,\n  authMode: 'register', // 'register' | 'login'",
            "  visitStepComplete: false,\n  customerFullName: '',\n  customerPhone: '',\n  confirmPhone: '',\n  customerEmail: '',\n  authMode: 'register', // 'register' | 'login'", 1
        )
        if "function formatPrice(value)" not in js:
            js = js.replace("function showToast(message, isError = false) {",
                "function formatPrice(value) { const amount = Number(value) || 0; return new Intl.NumberFormat(localeTag(), { maximumFractionDigits: 0 }).format(amount) + ' دج'; }\n\nfunction showToast(message, isError = false) {", 1)

        draft = """const BOOKING_DRAFT_KEY = 'barberhacen_booking_draft_v1';
function clearBookingDraft() {
  try { sessionStorage.removeItem(BOOKING_DRAFT_KEY); } catch {}
  state.customerFullName = ''; state.customerPhone = ''; state.confirmPhone = ''; state.customerEmail = '';
}
function persistBookingDraft() {
  if (state.step === 4 || state.confirmedBooking) { try { sessionStorage.removeItem(BOOKING_DRAFT_KEY); } catch {} return; }
  const hasProgress = Boolean(state.visitType || state.visitStepComplete || state.selectedDate || state.selectedTime ||
    state.selectedServiceIds.length || state.step > 1 || state.customerFullName || state.customerPhone || state.confirmPhone || state.customerEmail);
  try {
    if (!hasProgress) { sessionStorage.removeItem(BOOKING_DRAFT_KEY); return; }
    sessionStorage.setItem(BOOKING_DRAFT_KEY, JSON.stringify({
      version: 1, step: state.step, visitType: state.visitType, visitAddress: state.visitAddress,
      visitStepComplete: state.visitStepComplete, selectedDate: state.selectedDate, selectedTime: state.selectedTime,
      selectedServiceIds: state.selectedServiceIds, authMode: state.authMode,
      customerFullName: state.customerFullName, customerPhone: state.customerPhone,
      confirmPhone: state.confirmPhone, customerEmail: state.customerEmail
    }));
  } catch {}
}
function restoreBookingDraft() {
  try {
    const raw = sessionStorage.getItem(BOOKING_DRAFT_KEY);
    if (!raw) return false;
    const d = JSON.parse(raw);
    if (!d || d.version !== 1) return false;
    state.step = Math.min(3, Math.max(1, Number(d.step) || 1));
    state.visitType = ['salon', 'domicile'].includes(d.visitType) ? d.visitType : '';
    state.visitAddress = String(d.visitAddress || '').slice(0, 500);
    state.visitStepComplete = Boolean(d.visitStepComplete) || state.step > 1;
    state.selectedDate = String(d.selectedDate || '');
    state.selectedTime = String(d.selectedTime || '');
    state.selectedServiceIds = Array.isArray(d.selectedServiceIds) ? d.selectedServiceIds.map(Number).filter(Number.isFinite) : [];
    state.authMode = d.authMode === 'login' ? 'login' : 'register';
    state.customerFullName = String(d.customerFullName || '');
    state.customerPhone = String(d.customerPhone || '');
    state.confirmPhone = String(d.confirmPhone || '');
    state.customerEmail = String(d.customerEmail || '');
    state.authError = ''; state.confirmedBooking = null; state.daySlots = [];
    return Boolean(state.visitType || state.visitStepComplete || state.selectedDate || state.selectedTime ||
      state.selectedServiceIds.length || state.step > 1 || state.customerFullName || state.customerPhone || state.confirmPhone || state.customerEmail);
  } catch { return false; }
}

"""
        if "const BOOKING_DRAFT_KEY = 'barberhacen_booking_draft_v1';" not in js:
            js = js.replace("async function openBookingSheet() {", draft + "async function openBookingSheet() {", 1)
        js = js.replace(
            "  const startingNewBooking = !state.sheetOpen;\n  state.sheetOpen = true;\n  if (startingNewBooking) {",
            "  const startingNewBooking = !state.sheetOpen;\n  const restoredDraft = startingNewBooking ? restoreBookingDraft() : false;\n  state.sheetOpen = true;\n  if (startingNewBooking && !restoredDraft) {", 1
        )
        js = js.replace("    state.visitStepComplete = false;\n    state.daySlots = [];",
            "    state.visitStepComplete = false;\n    state.customerFullName = '';\n    state.customerPhone = '';\n    state.confirmPhone = '';\n    state.customerEmail = '';\n    state.daySlots = [];", 1)
        js = js.replace("  if (startingNewBooking || state.services.length === 0) requests.push(loadServices());\n  await Promise.all(requests);",
            """  if (startingNewBooking || state.services.length === 0) requests.push(loadServices());
  if (state.step === 1 && state.selectedDate) {
    requests.push(api.getSlots(state.selectedDate).then((res) => {
      state.daySlots = res.slots || [];
      if (state.sheetOpen && state.step === 1) renderSheet();
    }).catch(() => { state.daySlots = []; }));
  }
  await Promise.all(requests);""", 1)
        js = js.replace("function closeBookingSheet() {\n  state.sheetOpen = false;",
            "function closeBookingSheet() {\n  persistBookingDraft();\n  state.sheetOpen = false;", 1)
        js = js.replace("  state.selectedDate = dateStr;\n  state.selectedTime = '';\n  renderSheet();",
            "  state.selectedDate = dateStr;\n  state.selectedTime = '';\n  persistBookingDraft();\n  renderSheet();", 1)
        js = js.replace("      state.selectedTime = btn.dataset.time;\n      renderSheet();",
            "      state.selectedTime = btn.dataset.time;\n      persistBookingDraft();\n      renderSheet();", 1)
        js = js.replace("  document.getElementById('step1-next-btn').addEventListener('click', () => {\n    state.step = 2;\n    renderSheet();",
            "  document.getElementById('step1-next-btn').addEventListener('click', () => {\n    state.step = 2;\n    persistBookingDraft();\n    renderSheet();", 1)
        js = js.replace("      state.visitType = button.dataset.visitType;\n      renderSheet();",
            "      state.visitType = button.dataset.visitType;\n      persistBookingDraft();\n      renderSheet();", 1)
        js = js.replace("      state.visitAddress = addressInput.value;\n    });",
            "      state.visitAddress = addressInput.value;\n      persistBookingDraft();\n    });", 1)
        js = js.replace("    state.visitStepComplete = true;\n    state.step = 1;\n    renderSheet();",
            "    state.visitStepComplete = true;\n    state.step = 1;\n    persistBookingDraft();\n    renderSheet();", 1)
        js = js.replace("    state.visitStepComplete = false;\n    renderSheet();",
            "    state.visitStepComplete = false;\n    persistBookingDraft();\n    renderSheet();", 1)
        js = js.replace("      state.selectedServiceIds = [...state.selectedServiceIds, id];\n      }\n      renderSheet();",
            "      state.selectedServiceIds = [...state.selectedServiceIds, id];\n      }\n      persistBookingDraft();\n      renderSheet();", 1)
        js = js.replace(
            "      state.step = 2;\n      renderSheet();\n    });\n  });\n\n  document.getElementById('step2-back-btn')",
            "      state.step = 2;\n      persistBookingDraft();\n      renderSheet();\n    });\n  });\n\n  document.getElementById('step2-back-btn')", 1
        )
        js = js.replace(
            "      state.step = 1;\n      renderSheet();\n    });\n  });\n\n  document.querySelectorAll('#services-list",
            "      state.step = 1;\n      persistBookingDraft();\n      renderSheet();\n    });\n  });\n\n  document.querySelectorAll('#services-list", 1
        )
        js = js.replace(
            "      state.step = 2;\n      renderSheet();\n    });\n  });\n\n  document.getElementById('book-now-btn')",
            "      state.step = 2;\n      persistBookingDraft();\n      renderSheet();\n    });\n  });\n\n  document.getElementById('book-now-btn')", 1
        )
        js = js.replace("      state.step = 3;\n      state.authError = '';\n      renderSheet();",
            "      state.step = 3;\n      state.authError = '';\n      persistBookingDraft();\n      renderSheet();", 1)

        form_old = '      <form class="form-grid" id="register-form" novalidate>\n        <div class="field-row-2">'
        form_new = """      <form class="form-grid" id="register-form" novalidate>
        <div class="field-group">
          <label class="field-label" for="reg-name">Full Name</label>
          <input class="text-input" id="reg-name" type="text" value="¤{escapeHtml(state.customerFullName)}" placeholder="Enter your full name" autocomplete="name" maxlength="100" required />
        </div>
        <div class="field-row-2">"""
        if form_old in js: js = js.replace(form_old, form_new, 1)
        js = js.replace('<input class="text-input" id="reg-phone" type="tel" placeholder="e.g. 0612345678" autocomplete="tel" required />',
            '<input class="text-input" id="reg-phone" type="tel" value="¤{escapeHtml(state.customerPhone)}" placeholder="e.g. 0612345678" autocomplete="tel" required />', 1)
        js = js.replace('<input class="text-input" id="reg-phone-confirm" type="tel" placeholder="Re-enter phone number" autocomplete="off" required />',
            '<input class="text-input" id="reg-phone-confirm" type="tel" value="¤{escapeHtml(state.confirmPhone)}" placeholder="Re-enter phone number" autocomplete="off" required />', 1)
        js = js.replace('<input class="text-input" id="reg-email" type="email" placeholder="you@example.com" autocomplete="email" />',
            '<input class="text-input" id="reg-email" type="email" value="¤{escapeHtml(state.customerEmail)}" placeholder="you@example.com" autocomplete="email" />', 1)
        js = js.replace('<input class="text-input" id="login-phone" type="tel" placeholder="Enter your phone number" autocomplete="tel" required />',
            '<input class="text-input" id="login-phone" type="tel" value="¤{escapeHtml(state.customerPhone)}" placeholder="Enter your phone number" autocomplete="tel" required />', 1)
        js = js.replace('<span class="field-hint" id="phone-match-hint" role="status" aria-live="polite"></span>',
            '<span class="field-hint match-feedback" id="phone-match-hint" role="status" aria-live="polite"></span>', 1)
        js = js.replace('<span class="field-hint" id="pw-match-hint" role="status" aria-live="polite"></span>',
            '<span class="field-hint match-feedback" id="pw-match-hint" role="status" aria-live="polite"></span>', 1)
        eye_old = """              <button type="button" class="pw-toggle-btn" data-toggle-pw="reg-pw" aria-label="Show password">¤{UI_ICONS.eye}</button>
            </div>
          </div>
          <div class="field-group">"""
        eye_new = """              <button type="button" class="pw-toggle-btn" data-toggle-pw="reg-pw" aria-label="Show password">¤{UI_ICONS.eye}</button>
            </div>
            <span class="field-hint match-feedback" id="pw-strength-hint" role="status" aria-live="polite"></span>
          </div>
          <div class="field-group">"""
        if eye_old in js: js = js.replace(eye_old, eye_new, 1)

        old_listeners = """    p1.addEventListener('input', checkPhoneMatch);
    p2.addEventListener('input', checkPhoneMatch);
    pw1.addEventListener('input', checkPwMatch);
    pw2.addEventListener('input', checkPwMatch);

    document.getElementById('auth-submit-btn').addEventListener('click', handleRegisterAndBook);"""
        new_listeners = """    const pwStrength = document.getElementById('pw-strength-hint');
    const nameInput = document.getElementById('reg-name');
    const emailInput = document.getElementById('reg-email');
    const saveRegistrationFields = () => {
      state.customerFullName = nameInput.value.trim();
      state.customerPhone = p1.value.trim();
      state.confirmPhone = p2.value.trim();
      state.customerEmail = emailInput.value.trim();
      persistBookingDraft();
    };
    const showPhoneMatch = () => {
      const a = p1.value.replace(/\\D/g, '');
      const b = p2.value.replace(/\\D/g, '');
      if (!b) {
        p2.classList.remove('valid', 'invalid');
        pHint.textContent = a ? 'Re-enter phone number to confirm.' : '';
        pHint.className = 'field-hint match-feedback';
      } else if (a.length >= 7 && a === b) {
        p2.classList.add('valid'); p2.classList.remove('invalid');
        pHint.textContent = 'Phone numbers match';
        pHint.className = 'field-hint match-feedback ok';
      } else {
        p2.classList.add('invalid'); p2.classList.remove('valid');
        pHint.textContent = 'Phone numbers do not match';
        pHint.className = 'field-hint match-feedback error';
      }
    };
    const showPasswordMatch = () => {
      if (!pw1.value) { pwStrength.textContent = ''; pwStrength.className = 'field-hint match-feedback'; }
      else if (pw1.value.length < 4) {
        pwStrength.textContent = 'Use at least 4 characters';
        pwStrength.className = 'field-hint match-feedback error';
      } else {
        pwStrength.textContent = 'Password length looks good';
        pwStrength.className = 'field-hint match-feedback ok';
      }
      if (!pw2.value) {
        pw2.classList.remove('valid', 'invalid');
        pwHint.textContent = pw1.value ? 'Re-enter your password to confirm.' : '';
        pwHint.className = 'field-hint match-feedback';
      } else if (pw1.value === pw2.value) {
        pw2.classList.add('valid'); pw2.classList.remove('invalid');
        pwHint.textContent = 'Passwords match';
        pwHint.className = 'field-hint match-feedback ok';
      } else {
        pw2.classList.add('invalid'); pw2.classList.remove('valid');
        pwHint.textContent = 'Passwords do not match';
        pwHint.className = 'field-hint match-feedback error';
      }
    };
    [nameInput, p1, p2, emailInput].forEach((el) => el.addEventListener('input', saveRegistrationFields));
    p1.addEventListener('input', showPhoneMatch);
    p2.addEventListener('input', showPhoneMatch);
    pw1.addEventListener('input', showPasswordMatch);
    pw2.addEventListener('input', showPasswordMatch);
    showPhoneMatch();
    showPasswordMatch();
    document.getElementById('auth-submit-btn').addEventListener('click', handleRegisterAndBook);"""
        if old_listeners in js: js = js.replace(old_listeners, new_listeners, 1)

        login_listener_old = """  } else {
    document.getElementById('auth-submit-btn').addEventListener('click', handleLoginAndBook);
  }
}"""
        login_listener_new = """  } else {
    const loginPhoneInput = document.getElementById('login-phone');
    loginPhoneInput.addEventListener('input', () => {
      state.customerPhone = loginPhoneInput.value.trim();
      persistBookingDraft();
    });
    document.getElementById('auth-submit-btn').addEventListener('click', handleLoginAndBook);
  }
}"""
        if login_listener_old in js: js = js.replace(login_listener_old, login_listener_new, 1)

        js = js.replace("    state.authMode = 'register';\n    state.authError = '';\n    renderSheet();",
            "    state.authMode = 'register';\n    state.authError = '';\n    persistBookingDraft();\n    renderSheet();", 1)
        js = js.replace("    state.authMode = 'login';\n    state.authError = '';\n    renderSheet();",
            "    state.authMode = 'login';\n    state.authError = '';\n    persistBookingDraft();\n    renderSheet();", 1)

        js = js.replace("  const phone = document.getElementById('reg-phone').value.trim();",
            "  const full_name = document.getElementById('reg-name').value.trim();\n  const phone = document.getElementById('reg-phone').value.trim();", 1)
        js = js.replace(
            "  const confirm_password = document.getElementById('reg-pw-confirm').value;\n\n  state.authError = '';",
            "  const confirm_password = document.getElementById('reg-pw-confirm').value;\n  state.customerFullName = full_name; state.customerPhone = phone; state.confirmPhone = confirm_phone; state.customerEmail = email;\n  if (!full_name) { state.authError = 'Please enter your full name.'; state.isSubmitting = false; renderSheet(); return; }\n  persistBookingDraft();\n\n  state.authError = '';",
            1
        )
        js = js.replace("    const res = await api.register({\n      phone,",
            "    const res = await api.register({\n      full_name,\n      phone,", 1)
        js = js.replace(
            "  const phone = document.getElementById('login-phone').value.trim();\n  const password = document.getElementById('login-pw').value;",
            "  const phone = document.getElementById('login-phone').value.trim();\n  const password = document.getElementById('login-pw').value;\n  state.customerPhone = phone;\n  persistBookingDraft();", 1
        )

        changes = [
            ("$¤{getServicePrice(svc).toFixed(0)}", "¤{formatPrice(getServicePrice(svc))}"),
            ("$¤{totalPrice.toFixed(0)}", "¤{formatPrice(totalPrice)}"),
            ("$¤{Number(b.total_price).toFixed(0)}", "¤{formatPrice(b.total_price)}"),
            ("$¤{Number(s.price).toFixed(0)}", "¤{formatPrice(s.price)}"),
            ("$¤{Number(svc.price).toFixed(0)} · ¤{svc.duration_min} min",
             "Salon ¤{formatPrice(svc.price_at_shop ?? svc.price)} · Home ¤{formatPrice(svc.price_at_home ?? svc.price)} · ¤{svc.duration_min} min"),
        ]
        for old, new in changes:
            old = old.replace("¤{", chr(36) + "{")
            new = new.replace("¤{", chr(36) + "{")
            js = js.replace(old, new)
        js = js.replace("Salon price ($)", "Salon price (DZD)")
        js = js.replace("Home visit price ($)", "Home visit price (DZD)")
        js = js.replace("    state.confirmedBooking = res.booking;\n    state.step = 4;",
            "    state.confirmedBooking = res.booking;\n    state.step = 4;\n    clearBookingDraft();", 1)
        js = js.replace("    state.selectedDate = '';\n    state.selectedTime = '';\n    state.selectedServiceIds = [];\n    closeBookingSheet();",
            "    state.selectedDate = '';\n    state.selectedTime = '';\n    state.selectedServiceIds = [];\n    clearBookingDraft();\n    closeBookingSheet();", 1)
        js = js.replace("¤{", chr(36) + "{")
        app_file.write_text(js, encoding="utf-8")

    i18n_file = APP_ROOT / "static" / "js" / "i18n.js"
    if i18n_file.is_file():
        i18n = i18n_file.read_text(encoding="utf-8")
        lines = [
            "  'Full Name': ['Nom complet', 'الاسم الكامل'],",
            "  'Enter your full name': ['Saisissez votre nom complet', 'أدخل اسمك الكامل'],",
            "  'Please enter your full name.': ['Veuillez saisir votre nom complet.', 'يرجى إدخال اسمك الكامل.'],",
            "  'Re-enter phone number to confirm.': ['Saisissez à nouveau le numéro pour confirmer.', 'أعد إدخال رقم الهاتف للتأكيد.'],",
            "  'Password length looks good': ['Longueur du mot de passe correcte', 'طول كلمة المرور مناسب'],",
            "  'Use at least 4 characters': ['Utilisez au moins 4 caractères', 'استخدم 4 أحرف على الأقل'],",
            "  'Re-enter your password to confirm.': ['Saisissez à nouveau votre mot de passe pour confirmer.', 'أعد إدخال كلمة المرور للتأكيد.'],",
            "  'Salon price (DZD)': ['Tarif au salon (DZD)', 'السعر في الصالون (دج)'],",
            "  'Home visit price (DZD)': ['Tarif à domicile (DZD)', 'السعر في المنزل (دج)'],",
        ]
        if "const PHRASES = {" in i18n:
            missing = [line for line in lines if ("'" + line.split("'")[1] + "':") not in i18n]
            if missing: i18n = i18n.replace("const PHRASES = {", "const PHRASES = {\n" + "\n".join(missing), 1)
            i18n_file.write_text(i18n, encoding="utf-8")

    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        marker = "/* Final booking UX: DZD, RTL actions, clear validation, and mobile touch targets */"
        if marker not in css:
            css += '''

/* Final booking UX: DZD, RTL actions, clear validation, and mobile touch targets */
.match-feedback { display:block !important; width:100%; min-height:1.5em; margin-top:6px; font-size:.8rem; font-weight:650; line-height:1.65; text-align:start; }
.match-feedback.error { color:#ff8585 !important; }
.match-feedback.ok { color:#71d7a2 !important; }
.match-feedback:not(.error):not(.ok) { color:var(--text-muted); }
#register-form .field-group { gap:6px; }
#register-form .field-row-2 { align-items:start; }
#register-form .field-row-2 .field-group { min-width:0; }
.service-price,.footer-total-value,.ticket-row strong { font-variant-numeric:tabular-nums; }
.service-card,.visit-mode-card,.slot-btn,.cal-day,.sheet-footer .btn,.auth-tab { -webkit-tap-highlight-color:transparent; touch-action:manipulation; }
.sheet-footer .btn { min-height:48px; border-radius:13px; }
html[dir="rtl"] .sheet-footer .footer-actions,body.locale-ar .sheet-footer .footer-actions {
  direction:ltr !important; justify-content:flex-start !important; margin-left:0 !important; margin-right:auto !important; width:100%;
}
html[dir="rtl"] .sheet-footer .footer-actions .btn,body.locale-ar .sheet-footer .footer-actions .btn { direction:rtl; text-align:center; }
html[dir="rtl"] #step1-next-btn,body.locale-ar #step1-next-btn { direction:rtl; flex-direction:row; gap:10px; }
html[dir="rtl"] #step1-next-btn svg,body.locale-ar #step1-next-btn svg { transform:scaleX(-1); }
html[dir="rtl"] #step1-next-btn span,body.locale-ar #step1-next-btn span { direction:rtl; }
@media (max-width:679px) {
  #register-form .field-row-2 { grid-template-columns:minmax(0,1fr); gap:14px; }
  #register-form .field-group { gap:7px; }
  #register-form .text-input,#register-form .input-wrap { width:100%; min-width:0; }
  .match-feedback { font-size:.82rem; min-height:1.6em; }
  .sheet-footer .footer-actions { gap:10px; flex-wrap:wrap; }
  .sheet-footer .footer-actions .btn { min-width:112px; min-height:48px; padding:9px 16px; }
}
'''
            css_file.write_text(css, encoding="utf-8")
    logger.info("Applied full-name registration, visible password checks, RTL footer actions, DZD prices, and resumable drafts.")




def patch_registration_and_barber_dashboard_fixes() -> None:
    app_file = APP_ROOT / "static" / "js" / "app.js"
    if app_file.is_file():
        js = app_file.read_text(encoding="utf-8")
        # This missing DOM node previously threw before the form submit handler was attached.
        old = '''              <button type="button" class="pw-toggle-btn" data-toggle-pw="reg-pw" aria-label="Show password">${UI_ICONS.eye}</button>
            </div>
          </div>
          <div class="field-group">'''
        new = '''              <button type="button" class="pw-toggle-btn" data-toggle-pw="reg-pw" aria-label="Show password">${UI_ICONS.eye}</button>
            </div>
            <span class="field-hint match-feedback" id="pw-strength-hint" role="status" aria-live="polite"></span>
          </div>
          <div class="field-group">'''
        if 'id="pw-strength-hint"' not in js and old in js:
            js = js.replace(old, new, 1)
        js = js.replace(
            "      if (!pw1.value) { pwStrength.textContent = ''; pwStrength.className = 'field-hint match-feedback'; }",
            "      if (!pw1.value) { if (pwStrength) { pwStrength.textContent = ''; pwStrength.className = 'field-hint match-feedback'; } }", 1
        )
        js = js.replace(
            "        pwStrength.textContent = 'Use at least 4 characters';\n        pwStrength.className = 'field-hint match-feedback error';",
            "        if (pwStrength) { pwStrength.textContent = 'Use at least 4 characters'; pwStrength.className = 'field-hint match-feedback error'; }", 1
        )
        js = js.replace(
            "        pwStrength.textContent = 'Password length looks good';\n        pwStrength.className = 'field-hint match-feedback ok';",
            "        if (pwStrength) { pwStrength.textContent = 'Password length looks good'; pwStrength.className = 'field-hint match-feedback ok'; }", 1
        )
        old_meta = '''          <div class="barber-client-meta">
            <span class="phone-highlight">${escapeHtml(b.client_phone)}</span>'''
        new_meta = '''          <div class="barber-client-meta">
            <strong class="barber-client-name">${escapeHtml(b.client_name || 'Client')}</strong>
            <span class="phone-highlight">${escapeHtml(b.client_phone)}</span>'''
        if old_meta in js:
            js = js.replace(old_meta, new_meta, 1)
        app_file.write_text(js, encoding="utf-8")

    i18n_file = APP_ROOT / "static" / "js" / "i18n.js"
    if i18n_file.is_file():
        i18n = i18n_file.read_text(encoding="utf-8")
        lines = [
            "  'Phone Number': ['Numéro de téléphone', 'رقم الهاتف'],",
            "  'Confirm Phone Number': ['Confirmer le numéro', 'تأكيد رقم الهاتف'],",
            "  'Email Address': ['Adresse e-mail', 'البريد الإلكتروني'],",
            "  'Optional': ['Facultatif', 'اختياري'],",
            "  'Password': ['Mot de passe', 'كلمة المرور'],",
            "  'Confirm Password': ['Confirmer le mot de passe', 'تأكيد كلمة المرور'],",
            "  'Enter your full name': ['Saisissez votre nom complet', 'أدخل اسمك الكامل'],",
            "  'Your name': ['Votre nom', 'اسمك'],",
            "  'Re-enter phone number': ['Saisissez à nouveau le numéro', 'أعد إدخال رقم الهاتف'],",
            "  'Re-enter password': ['Saisissez à nouveau le mot de passe', 'أعد إدخال كلمة المرور'],",
            "  'Min. 4 characters': ['4 caractères minimum', '4 أحرف على الأقل'],",
            "  'Phone numbers match': ['Les numéros correspondent', 'رقما الهاتف متطابقان'],",
            "  'Phone numbers do not match': ['Les numéros ne correspondent pas', 'رقما الهاتف غير متطابقين'],",
            "  'Passwords match': ['Les mots de passe correspondent', 'كلمتا المرور متطابقتان'],",
            "  'Passwords do not match': ['Les mots de passe ne correspondent pas', 'كلمتا المرور غير متطابقتين'],",
            "  'Password length looks good': ['Longueur du mot de passe correcte', 'طول كلمة المرور مناسب'],",
            "  'Use at least 4 characters': ['Utilisez au moins 4 caractères', 'استخدم 4 أحرف على الأقل'],",
            "  'Re-enter your password to confirm.': ['Saisissez à nouveau le mot de passe pour confirmer.', 'أعد إدخال كلمة المرور للتأكيد.'],",
            "  'Barber Studio Admin Login': ['Connexion administrateur', 'تسجيل دخول الحلاق'],",
            "  'Barber Access Portal': ['Portail barbier', 'بوابة الحلاق'],",
            "  'Sign in with your barber credentials to manage appointments, call clients, send notes, and customize services.': ['Connectez-vous pour gérer les rendez-vous et les services.', 'سجّل الدخول لإدارة المواعيد والاتصال بالعملاء وإرسال الملاحظات وتخصيص الخدمات.'],",
            "  'Barber Phone or ID': ['Téléphone ou identifiant du barbier', 'رقم هاتف الحلاق أو المعرّف'],",
            "  'Admin Password': ['Mot de passe administrateur', 'كلمة مرور الإدارة'],",
            "  'Enter your barber phone or ID': ['Saisissez le téléphone ou identifiant', 'أدخل رقم هاتف الحلاق أو المعرّف'],",
            "  'Enter barber password': ['Saisissez le mot de passe barbier', 'أدخل كلمة مرور الحلاق'],",
            "  'Enter Barber Dashboard': ['Accéder au tableau de bord', 'الدخول إلى لوحة التحكم'],",
            "  'Welcome back to the Barber Studio.': ['Bon retour au salon.', 'مرحباً بعودتك إلى صالون الحلاقة.'],",
            "  'LUMIÈRE · Barber Command Center': ['LUMIÈRE · Centre de gestion', 'Barber Hacen · مركز إدارة الحلاق'],",
            "  'Today\\'s Sessions': ['Rendez-vous du jour', 'مواعيد اليوم'],",
            "  'Upcoming Confirmed': ['Confirmés à venir', 'المواعيد القادمة المؤكدة'],",
            "  'Active Services': ['Services actifs', 'الخدمات النشطة'],",
            "  'Booked Sessions': ['Rendez-vous réservés', 'الحجوزات'],",
            "  'Services Menu': ['Menu des services', 'قائمة الخدمات'],",
            "  'Closed Days': ['Jours fermés', 'أيام الإغلاق'],",
            "  'Upcoming': ['À venir', 'القادمة'],",
            "  'Today': ['Aujourd’hui', 'اليوم'],",
            "  'All': ['Tout', 'الكل'],",
            "  'Cancelled': ['Annulé', 'ملغى'],",
            "  'Cancelled by Barber': ['Annulé par le barbier', 'ألغاه الحلاق'],",
            "  'Cancelled by Client': ['Annulé par le client', 'ألغاه العميل'],",
            "  'Confirmed': ['Confirmé', 'مؤكد'],",
            "  'Completed': ['Terminé', 'مكتمل'],",
            "  'Search phone, ref, service...': ['Rechercher téléphone, référence, service…', 'ابحث بالهاتف أو المرجع أو الخدمة...'],",
            "  'No bookings match this filter.': ['Aucune réservation ne correspond au filtre.', 'لا توجد حجوزات مطابقة لهذا التصفية.'],",
            "  'Home visit': ['À domicile', 'زيارة منزلية'],",
            "  'At the salon': ['Au salon', 'في الصالون'],",
            "  'Note Sent to Client': ['Note envoyée au client', 'ملاحظة مرسلة إلى العميل'],",
            "  'Call Client': ['Appeler le client', 'اتصل بالعميل'],",
            "  'Copy #': ['Copier le numéro', 'نسخ الرقم'],",
            "  'Mark Done': ['Marquer comme terminé', 'تحديد كمكتمل'],",
            "  'Cancel & Put Note': ['Annuler et ajouter une note', 'إلغاء وإضافة ملاحظة'],",
            "  'Edit Note': ['Modifier la note', 'تعديل الملاحظة'],",
            "  'Cancel Booking & Notify Client': ['Annuler et informer le client', 'إلغاء الحجز وإبلاغ العميل'],",
            "  'Update Barber Note': ['Modifier la note du barbier', 'تحديث ملاحظة الحلاق'],",
            "  'Note sent to client\\'s booking list': ['Note dans les réservations du client', 'ملاحظة في قائمة حجوزات العميل'],",
            "  'Write a clear message for the client...': ['Écrivez un message clair au client…', 'اكتب رسالة واضحة للعميل...'],",
            "  'Confirm Cancel & Send Note': ['Confirmer l’annulation et envoyer la note', 'تأكيد الإلغاء وإرسال الملاحظة'],",
            "  'Save Note': ['Enregistrer la note', 'حفظ الملاحظة'],",
            "  'Tap any date below to close or reopen the studio for that day.': ['Touchez une date pour fermer ou rouvrir le salon.', 'اضغط على أي تاريخ لإغلاق الصالون أو إعادة فتحه.'],",
            "  'Closed': ['Fermé', 'مغلق'],",
            "  'Full': ['Complet', 'ممتلئ'],",
            "  'open': ['disponible', 'متاح'],",
            "  'New Studio Service': ['Nouveau service', 'خدمة جديدة'],",
            "  'Edit Service': ['Modifier le service', 'تعديل الخدمة'],",
            "  'Service Name': ['Nom du service', 'اسم الخدمة'],",
            "  'Description': ['Description', 'الوصف'],",
            "  'Salon price (DZD)': ['Tarif au salon (DZD)', 'السعر في الصالون (دج)'],",
            "  'Home visit price (DZD)': ['Tarif à domicile (DZD)', 'السعر في المنزل (دج)'],",
            "  'Duration (min)': ['Durée (min)', 'المدة (دقيقة)'],",
            "  'Icon': ['Icône', 'الأيقونة'],",
            "  'Save Changes': ['Enregistrer les modifications', 'حفظ التغييرات'],",
            "  'Create Service': ['Créer le service', 'إنشاء الخدمة'],",
            "  'Add Service': ['Ajouter un service', 'إضافة خدمة'],",
            "  'Service updated.': ['Service mis à jour.', 'تم تحديث الخدمة.'],",
            "  'New service added.': ['Nouveau service ajouté.', 'تمت إضافة خدمة جديدة.'],",
            "  'Service removed.': ['Service supprimé.', 'تم حذف الخدمة.'],",
            "  'Service hidden from booking menu.': ['Service masqué du menu.', 'تم إخفاء الخدمة من قائمة الحجز.'],",
            "  'Service activated.': ['Service activé.', 'تم تفعيل الخدمة.'],",
            "  'Session marked as completed.': ['Rendez-vous marqué comme terminé.', 'تم تحديد الموعد كمكتمل.'],",
        ]
        anchor = "const PHRASES = {"
        if anchor in i18n:
            missing = []
            for line in lines:
                key = line.split("':", 1)[0].strip()
                if key not in i18n:
                    missing.append(line)
            if missing:
                i18n = i18n.replace(anchor, anchor + "\n" + "\n".join(missing), 1)
            i18n_file.write_text(i18n, encoding="utf-8")

    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        marker = "/* Registration feedback and barber client name */"
        if marker not in css:
            css += '''

/* Registration feedback and barber client name */
#register-form .match-feedback,
#client-register-form .field-hint { display:block; min-height:1.5em; width:100%; margin-top:6px; font-size:.8rem; font-weight:650; line-height:1.6; }
#register-form #pw-strength-hint { display:block !important; }
.barber-client-name { display:block; margin-bottom:4px; color:var(--text-primary); font-size:.95rem; font-weight:700; line-height:1.5; }
'''
            css_file.write_text(css, encoding="utf-8")
    logger.info("Fixed password hint rendering, customer registration labels, barber client names, and Arabic dashboard translations.")




def patch_client_account_validation_and_hero_cue() -> None:
    app_file = APP_ROOT / "static" / "js" / "app.js"
    if app_file.is_file():
        js = app_file.read_text(encoding="utf-8")

        old_phone_confirm = """            '<input class="text-input" id="cl-phone-confirm" type="tel" placeholder="Re-enter phone number" autocomplete="off" required />' +
            '</div>' +"""
        new_phone_confirm = """            '<input class="text-input" id="cl-phone-confirm" type="tel" placeholder="Re-enter phone number" autocomplete="off" required />' +
            '<span class="field-hint match-feedback" id="cl-phone-match-hint" role="status" aria-live="polite"></span>' +
            '</div>' +"""
        if 'id="cl-phone-match-hint"' not in js and old_phone_confirm in js:
            js = js.replace(old_phone_confirm, new_phone_confirm, 1)

        old_password = """              '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw" type="password" minlength="4" autocomplete="new-password" placeholder="Choose a password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw">' + UI_ICONS.eye + '</button></div>' +
            '</div>' +"""
        new_password = """              '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw" type="password" minlength="4" autocomplete="new-password" placeholder="Choose a password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw">' + UI_ICONS.eye + '</button></div>' +
              '<span class="field-hint match-feedback" id="cl-pw-strength-hint" role="status" aria-live="polite"></span>' +
            '</div>' +"""
        if 'id="cl-pw-strength-hint"' not in js and old_password in js:
            js = js.replace(old_password, new_password, 1)

        old_confirm_password = """              '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw-confirm" type="password" minlength="4" autocomplete="new-password" placeholder="Confirm your password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw-confirm">' + UI_ICONS.eye + '</button></div>' +
            '</div>' +"""
        new_confirm_password = """              '<div class="input-wrap"><input class="text-input has-toggle" id="cl-pw-confirm" type="password" minlength="4" autocomplete="new-password" placeholder="Confirm your password" required /><button type="button" class="pw-toggle-btn" data-toggle-pw="cl-pw-confirm">' + UI_ICONS.eye + '</button></div>' +
              '<span class="field-hint match-feedback" id="cl-pw-match-hint" role="status" aria-live="polite"></span>' +
            '</div>' +"""
        if 'id="cl-pw-match-hint"' not in js and old_confirm_password in js:
            js = js.replace(old_confirm_password, new_confirm_password, 1)

        feedback_setup = """      bindPasswordToggles(els.clientModalBody);
      const clPhone = document.getElementById('cl-phone');
      const clPhoneConfirm = document.getElementById('cl-phone-confirm');
      const clPassword = document.getElementById('cl-pw');
      const clPasswordConfirm = document.getElementById('cl-pw-confirm');
      const phoneHint = document.getElementById('cl-phone-match-hint');
      const passwordStrengthHint = document.getElementById('cl-pw-strength-hint');
      const passwordMatchHint = document.getElementById('cl-pw-match-hint');
      const normalizedPhone = (value) => value.replace(/\\D/g, '');
      const setFeedback = (element, message, status) => {
        if (!element) return;
        element.textContent = message;
        element.className = 'field-hint match-feedback' + (status ? ' ' + status : '');
      };
      const checkClientPhoneMatch = () => {
        const a = normalizedPhone(clPhone.value);
        const b = normalizedPhone(clPhoneConfirm.value);
        if (!b) {
          clPhoneConfirm.classList.remove('valid', 'invalid');
          setFeedback(phoneHint, a ? 'Re-enter phone number to confirm.' : '', '');
        } else if (a.length >= 7 && a === b) {
          clPhoneConfirm.classList.add('valid');
          clPhoneConfirm.classList.remove('invalid');
          setFeedback(phoneHint, 'Phone numbers match', 'ok');
        } else {
          clPhoneConfirm.classList.add('invalid');
          clPhoneConfirm.classList.remove('valid');
          setFeedback(phoneHint, 'Phone numbers do not match', 'error');
        }
      };
      const checkClientPasswordMatch = () => {
        if (!clPassword.value) {
          setFeedback(passwordStrengthHint, '', '');
        } else if (clPassword.value.length < 4) {
          setFeedback(passwordStrengthHint, 'Use at least 4 characters', 'error');
        } else {
          setFeedback(passwordStrengthHint, 'Password length looks good', 'ok');
        }
        if (!clPasswordConfirm.value) {
          clPasswordConfirm.classList.remove('valid', 'invalid');
          setFeedback(passwordMatchHint, clPassword.value ? 'Re-enter your password to confirm.' : '', '');
        } else if (clPassword.value === clPasswordConfirm.value) {
          clPasswordConfirm.classList.add('valid');
          clPasswordConfirm.classList.remove('invalid');
          setFeedback(passwordMatchHint, 'Passwords match', 'ok');
        } else {
          clPasswordConfirm.classList.add('invalid');
          clPasswordConfirm.classList.remove('valid');
          setFeedback(passwordMatchHint, 'Passwords do not match', 'error');
        }
      };
      clPhone.addEventListener('input', checkClientPhoneMatch);
      clPhoneConfirm.addEventListener('input', checkClientPhoneMatch);
      clPassword.addEventListener('input', checkClientPasswordMatch);
      clPasswordConfirm.addEventListener('input', checkClientPasswordMatch);
      checkClientPhoneMatch();
      checkClientPasswordMatch();

      document.getElementById('client-register-form').addEventListener('submit', async (event) => {"""
        if "const checkClientPhoneMatch" not in js:
            js = js.replace(
                "      bindPasswordToggles(els.clientModalBody);\n      document.getElementById('client-register-form').addEventListener('submit', async (event) => {",
                feedback_setup, 1
            )

        submit_old = """        const phone = document.getElementById('cl-phone').value.trim();
        const password = document.getElementById('cl-pw').value;
        const confirmPassword = document.getElementById('cl-pw-confirm').value;
        if (password !== confirmPassword) {
          state.clientAuthError = 'Passwords do not match. Please re-check both fields.';
          renderClientModal();
          return;
        }"""
        submit_new = """        const fullName = document.getElementById('cl-full-name').value.trim();
        const phone = clPhone.value.trim();
        const confirmPhone = clPhoneConfirm.value.trim();
        const password = clPassword.value;
        const confirmPassword = clPasswordConfirm.value;
        if (!fullName) {
          document.getElementById('cl-full-name').focus();
          showToast('Please enter your full name.', true);
          return;
        }
        if (normalizedPhone(phone).length < 7 || normalizedPhone(phone) !== normalizedPhone(confirmPhone)) {
          checkClientPhoneMatch();
          clPhoneConfirm.focus();
          return;
        }
        if (password.length < 4) {
          checkClientPasswordMatch();
          clPassword.focus();
          return;
        }
        if (password !== confirmPassword) {
          checkClientPasswordMatch();
          clPasswordConfirm.focus();
          return;
        }"""
        if submit_old in js:
            js = js.replace(submit_old, submit_new, 1)
        js = js.replace(
            "            full_name: document.getElementById('cl-full-name').value.trim(),\n            phone,\n            confirm_phone: document.getElementById('cl-phone-confirm').value.trim(),",
            "            full_name: fullName,\n            phone,\n            confirm_phone: confirmPhone,", 1
        )
        app_file.write_text(js, encoding="utf-8")

    index_file = APP_ROOT / "static" / "index.html"
    if index_file.is_file():
        html = index_file.read_text(encoding="utf-8")
        old_button_open = '<button class="chair-cta-pill" id="chair-cta-btn" type="button">'
        new_button_open = '<div class="chair-cta-pill" id="chair-cta-btn" aria-hidden="true">'
        if old_button_open in html:
            html = html.replace(old_button_open, new_button_open, 1)
            html = html.replace(
                '      <span>Reserve Your Chair</span>\n    </button>\n    <span class="hero-subhint">',
                '      <span>Reserve Your Chair</span>\n    </div>\n    <span class="hero-subhint">', 1
            )
        index_file.write_text(html, encoding="utf-8")

    if app_file.is_file():
        js = app_file.read_text(encoding="utf-8")
        js = js.replace(
            "  els.chairCtaBtn.addEventListener('click', () => openBookingSheet());\n",
            "", 1
        )
        app_file.write_text(js, encoding="utf-8")

    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        marker = "/* Chair-only booking interaction and animated hero instruction */"
        if marker not in css:
            css += '''

/* Chair-only booking interaction and animated hero instruction */
.chair-cta-pill {
  cursor: default !important;
  pointer-events: none !important;
  user-select: none;
  -webkit-user-select: none;
}
.hero-subhint {
  color: rgba(176, 178, 183, 0.82);
  text-shadow: 0 0 0 rgba(212, 175, 122, 0);
  animation: barberHintGoldGlow 3.2s ease-in-out infinite;
}
@keyframes barberHintGoldGlow {
  0%, 100% {
    color: rgba(169, 172, 179, 0.72);
    text-shadow: 0 0 0 rgba(212, 175, 122, 0);
  }
  48%, 58% {
    color: #e8c58d;
    text-shadow: 0 0 7px rgba(212, 175, 122, 0.52), 0 0 18px rgba(212, 175, 122, 0.22);
  }
}
@media (prefers-reduced-motion: reduce) {
  .hero-subhint { animation: none; color: var(--gold-soft); text-shadow: 0 0 8px rgba(212, 175, 122, 0.2); }
}
'''
            css_file.write_text(css, encoding="utf-8")
    logger.info("Applied standalone client registration validation and chair-only hero interaction with animated subtitle.")




def patch_mobile_visit_cards_and_algerian_phone() -> None:
    """Tighten visit cards for mobile and enforce local Algerian mobile numbers."""
    server_file = APP_ROOT / "server.py"
    if server_file.is_file():
        server = server_file.read_text(encoding="utf-8")
        old_register_validation = '''    digits_only = "".join(ch for ch in phone if ch.isdigit())
    if len(digits_only) < 7 or len(digits_only) > 16:
        return json_error("Please enter a valid phone number (7 to 16 digits).")'''
        new_register_validation = '''    digits_only = "".join(ch for ch in phone if ch.isdigit())
    if len(digits_only) != 10 or not digits_only.startswith("0") or phone != digits_only:
        return json_error("Please enter a 10-digit Algerian mobile number starting with 0.")'''
        if old_register_validation in server:
            server=server.replace(old_register_validation,new_register_validation,1)

        old_login_validation = '''    if not phone or not password:
        return json_error("Phone number and password are required.")

    with get_connection() as conn:'''
        new_login_validation = '''    if not phone or not password:
        return json_error("Phone number and password are required.")
    if len(phone) != 10 or not phone.startswith("0") or not phone.isdigit():
        return json_error("Please enter a 10-digit Algerian mobile number starting with 0.")

    with get_connection() as conn:'''
        if old_login_validation in server:
            server=server.replace(old_login_validation,new_login_validation,1)
        server_file.write_text(server,encoding="utf-8")

    js_file = APP_ROOT / "static" / "js" / "app.js"
    if js_file.is_file():
        js=js_file.read_text(encoding="utf-8")

        # Numeric keyboard and a hard ten-character browser limit on every client phone field.
        js=js.replace(
            'type="tel"',
            'type="tel" inputmode="numeric" maxlength="10" pattern="0[0-9]{9}" title="Enter a 10-digit Algerian mobile number starting with 0"'
        )

        # Sanitize dynamically-created phone inputs too: strip punctuation, cap at ten,
        # and insert the leading zero automatically while preserving the typing caret.
        bind_marker="function bindGlobalEvents() {\n"
        phone_listener='''function bindGlobalEvents() {
  if (!document.documentElement.dataset.dzPhoneInputBound) {
    document.documentElement.dataset.dzPhoneInputBound = 'true';
    document.addEventListener('input', (event) => {
      const field = event.target;
      if (!(field instanceof HTMLInputElement) || field.type !== 'tel') return;
      const oldValue = field.value;
      const oldCaret = field.selectionStart === null ? oldValue.length : field.selectionStart;
      const digitsBeforeCaret = oldValue.slice(0, oldCaret).replace(/\\\\D/g, '').length;
      let digits = oldValue.replace(/\\\\D/g, '').slice(0, 10);
      const addLeadingZero = digits.length > 0 && digits[0] !== '0';
      if (addLeadingZero) digits = '0' + digits.slice(0, 9);
      if (field.value !== digits) {
        field.value = digits;
        const nextCaret = Math.min(digits.length, digitsBeforeCaret + (addLeadingZero ? 1 : 0));
        try { field.setSelectionRange(nextCaret, nextCaret); } catch { /* unsupported input type */ }
      }
    });
  }
'''
        if bind_marker in js and "dzPhoneInputBound" not in js:
            js=js.replace(bind_marker,phone_listener,1)

        # Green only when both exact Algerian numbers are valid and equal.
        js=js.replace(
            "a.length >= 7 && a === b",
            "a.length === 10 && a.startsWith('0') && a === b"
        )
        js=js.replace(
            "normalizedPhone(phone).length < 7 || normalizedPhone(phone) !== normalizedPhone(confirmPhone)",
            "normalizedPhone(phone).length !== 10 || !normalizedPhone(phone).startsWith('0') || normalizedPhone(phone) !== normalizedPhone(confirmPhone)"
        )
        js_file.write_text(js,encoding="utf-8")

    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css=css_file.read_text(encoding="utf-8")
        marker="/* Refined mobile visit choices and Algerian phone input */"
        if marker not in css:
            css += '''

/* Refined mobile visit choices and Algerian phone input */
@media (max-width: 679px) {
  .visit-mode-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    margin-top: 18px;
  }
  .visit-mode-card {
    display: grid;
    direction: rtl;
    grid-template-columns: 52px minmax(0, 1fr);
    grid-template-rows: auto auto;
    grid-template-areas:
      "icon title"
      "icon description";
    align-content: center;
    align-items: center;
    justify-items: stretch;
    column-gap: 14px;
    row-gap: 4px;
    width: 100%;
    min-width: 0;
    min-height: 112px;
    height: auto;
    padding: 16px 18px;
    border-radius: 17px;
    text-align: right;
    overflow: hidden;
  }
  .visit-mode-icon {
    grid-area: icon;
    width: 48px;
    height: 48px;
    min-width: 48px;
    min-height: 48px;
    margin: 0;
    padding: 0;
    place-self: center;
    display: grid;
    place-items: center;
    border-radius: 14px;
    line-height: 1;
    font-size: 1.45rem;
    box-shadow: inset 0 1px 0 rgba(255,255,255,.06);
  }
  .visit-mode-card strong {
    grid-area: title;
    display: block;
    align-self: end;
    justify-self: stretch;
    margin: 0;
    padding: 0;
    text-align: right;
    line-height: 1.55;
    font-size: .96rem;
  }
  .visit-mode-card small {
    grid-area: description;
    display: block;
    align-self: start;
    justify-self: stretch;
    margin: 0;
    padding: 0;
    text-align: right;
    line-height: 1.65;
    font-size: .78rem;
    white-space: normal;
  }
  .visit-mode-card.selected {
    border-color: var(--gold-soft);
    background: linear-gradient(115deg, rgba(212,175,122,.12), rgba(212,175,122,.045));
    box-shadow: 0 0 0 1px rgba(212,175,122,.15), 0 8px 22px rgba(0,0,0,.16);
  }
}
'''
            css_file.write_text(css,encoding="utf-8")
    logger.info("Applied compact mobile visit choice cards and ten-digit Algerian mobile validation.")




def patch_mobile_calendar_arrows_and_selected_day() -> None:
    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        marker = "/* Mobile RTL calendar arrow direction and persistent selected day */"
        if marker not in css:
            css += '''

/* Mobile RTL calendar arrow direction and persistent selected day */
html[dir="rtl"] .calendar-nav .cal-nav-btn svg,
body.locale-ar .calendar-nav .cal-nav-btn svg {
  transform: scaleX(-1);
}
html[dir="rtl"] .calendar-nav .cal-nav-btn,
body.locale-ar .calendar-nav .cal-nav-btn {
  direction: ltr;
}
.cal-day.selected,
.cal-day.selected:hover:not(:disabled):not(.empty),
.cal-day.selected:focus,
.cal-day.selected:focus-visible,
.cal-day.selected:active {
  background: linear-gradient(145deg, var(--gold), #b98f58) !important;
  border-color: var(--gold-soft) !important;
  color: #13100b !important;
  box-shadow: 0 6px 18px rgba(212, 175, 122, 0.28) !important;
  transform: none !important;
  opacity: 1 !important;
  outline: none;
  -webkit-tap-highlight-color: transparent;
}
.cal-day.selected .day-num,
.cal-day.selected:hover:not(:disabled):not(.empty) .day-num {
  color: #13100b !important;
  opacity: 1 !important;
}
.cal-day.selected .day-tag,
.cal-day.selected:hover:not(:disabled):not(.empty) .day-tag {
  color: #2b2113 !important;
  font-weight: 700 !important;
  opacity: 1 !important;
}
@media (hover: none), (pointer: coarse) {
  .cal-day:hover:not(:disabled):not(.empty):not(.selected) {
    transform: none;
    border-color: rgba(255, 255, 255, 0.06);
    background: rgba(255, 255, 255, 0.025);
  }
}
'''
            css_file.write_text(css, encoding="utf-8")
    logger.info("Applied mobile RTL calendar arrow and persistent selected-day styling.")




def patch_mobile_selected_time_visual_state() -> None:
    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        marker = "/* Mobile time-slot selection must override sticky touch hover */"
        if marker not in css:
            css += '''

/* Mobile time-slot selection must override sticky touch hover */
.slot-btn.selected,
.slot-btn.selected:hover:not(:disabled),
.slot-btn.selected:focus,
.slot-btn.selected:focus-visible,
.slot-btn.selected:active {
  background: linear-gradient(145deg, var(--gold), #b98f58) !important;
  border-color: var(--gold-soft) !important;
  color: #13100b !important;
  font-weight: 700 !important;
  box-shadow: 0 4px 14px rgba(212, 175, 122, 0.28) !important;
  transform: none !important;
  opacity: 1 !important;
  outline: none;
  -webkit-tap-highlight-color: transparent;
}
@media (hover: none), (pointer: coarse) {
  .slot-btn:hover:not(:disabled):not(.selected) {
    border-color: rgba(255, 255, 255, 0.08);
    background: rgba(255, 255, 255, 0.03);
  }
}
'''
            css_file.write_text(css, encoding="utf-8")
    logger.info("Applied persistent selected time-slot styling on touch devices.")




def patch_standalone_barber_portal() -> None:
    """Make /barber a dedicated login-first page, separate from the public site."""
    js_file = APP_ROOT / "static" / "js" / "app.js"
    if js_file.is_file():
        js = js_file.read_text(encoding="utf-8")
        if "const IS_DEDICATED_BARBER_PORTAL" not in js:
            js = js.replace(
                "let studio3d = null;\n\nasync function init() {",
                "const IS_DEDICATED_BARBER_PORTAL = window.location.pathname === '/barber' || window.location.pathname.startsWith('/barber/');\n\nlet studio3d = null;\n\nasync function init() {",
                1
            )
        boot_marker = """  document.querySelectorAll('[data-locale]').forEach((button) => {
    button.addEventListener('click', () => setLocale(button.dataset.locale));
  });
  els.brandIcon.innerHTML = getServiceIcon('scissors');"""
        boot_replacement = """  document.querySelectorAll('[data-locale]').forEach((button) => {
    button.addEventListener('click', () => setLocale(button.dataset.locale));
  });
  if (IS_DEDICATED_BARBER_PORTAL) {
    bindBarberPortalEvents();
    await refreshSession();
    if (state.user && state.user.role === 'barber') {
      try { await refreshBarberData(); }
      catch (error) { showToast(error.message || 'Could not load the barber dashboard.', true); }
    } else {
      state.user = null;
    }
    renderBarberModal();
    return;
  }
  els.brandIcon.innerHTML = getServiceIcon('scissors');"""
        if boot_marker in js:
            js = js.replace(boot_marker, boot_replacement, 1)

        if "function bindBarberPortalEvents()" not in js:
            portal_events = """function bindBarberPortalEvents() {
  els.barberModalClose.innerHTML = UI_ICONS.logout;
  els.barberModalClose.setAttribute('aria-label', 'Sign out');
  els.barberModalClose.addEventListener('click', async () => {
    try { await api.logout(); } catch { /* local token is removed regardless */ }
    setToken('');
    state.user = null;
    state.barberBookings = [];
    state.barberServices = [];
    state.barberClosedDays = [];
    state.barberStats = { today: 0, upcoming: 0, cancelled: 0, completed: 0 };
    renderBarberModal();
  });
  els.actionModalClose.innerHTML = UI_ICONS.close;
  els.actionModalClose.addEventListener('click', () => closeModal(els.actionModal));
  els.actionModal.addEventListener('click', (event) => {
    if (event.target === els.actionModal) closeModal(els.actionModal);
  });
  window.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && els.actionModal.classList.contains('open')) closeModal(els.actionModal);
  });
}

"""
            js = js.replace("function bindGlobalEvents() {", portal_events + "function bindGlobalEvents() {", 1)

        js = js.replace(
            "function renderBarberModal() {\n  if (!state.user || state.user.role !== 'barber') {",
            """function renderBarberModal() {
  const barberPanel = els.barberModal.querySelector('.modal-panel');
  if (!state.user || state.user.role !== 'barber') {
    barberPanel.classList.add('login-mode');
    els.barberModalClose.hidden = true;""",
            1
        )
        bt = chr(96)
        js = js.replace(
            "  const statsHtml = " + bt,
            """  barberPanel.classList.remove('login-mode');
  els.barberModalClose.hidden = false;
  if (IS_DEDICATED_BARBER_PORTAL) {
    els.barberModalTitle.innerHTML = UI_ICONS.shield + '<span>Barber Hacen · Dashboard</span>';
  }
  const statsHtml = """ + bt,
            1
        )
        js = js.replace(
            "        renderTopBar();\n        await refreshBarberData();",
            "        if (!IS_DEDICATED_BARBER_PORTAL) renderTopBar();\n        await refreshBarberData();",
            1
        )
        js_file.write_text(js, encoding="utf-8")

    html = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0b0d12">
<meta name="robots" content="noindex,nofollow">
<title>Barber Hacen | Dashboard</title>
<link rel="stylesheet" href="/static/css/styles.css">
</head>
<body class="barber-portal-page">
<header class="portal-topline">
  <div class="portal-brand"><span class="portal-brand-mark">BH</span><span><strong>Barber Hacen</strong><small>لوحة إدارة الحلاق</small></span></div>
  <div class="language-switch"><button data-locale="ar" type="button">عربي</button><button data-locale="fr" type="button">FR</button><button data-locale="en" type="button">EN</button></div>
</header>
<main class="portal-main">
  <div class="portal-heading"><h1>إدارة الصالون</h1><p>المواعيد والخدمات وجدول العمل في مكان واحد.</p></div>
  <div class="modal-overlay open" id="barber-modal" role="dialog" aria-modal="true">
    <div class="modal-panel wide portal-panel">
      <div class="modal-header"><div class="modal-title" id="barber-modal-title"></div><button class="icon-close-btn" id="barber-modal-close" type="button" aria-label="Sign out" hidden></button></div>
      <div class="modal-body" id="barber-modal-body"></div>
    </div>
  </div>
</main>
<div class="modal-overlay" id="action-modal" role="dialog" aria-modal="true">
  <div class="modal-panel"><div class="modal-header"><div class="modal-title" id="action-modal-title"></div><button class="icon-close-btn" id="action-modal-close" type="button"></button></div><div class="modal-body" id="action-modal-body"></div></div>
</div>
<div class="toast-container" id="toast-container"></div>
<script type="module" src="/static/js/app.js"></script>
</body>
</html>
"""
    (APP_ROOT / "static" / "barber.html").write_text(html, encoding="utf-8")

    application_file = APP_ROOT / "application.py"
    if application_file.is_file():
        application = application_file.read_text(encoding="utf-8")
        application = application.replace(
            'return FileResponse(STATIC_DIR / "index.html")\n\n\n# Public account and service routes.',
            'return FileResponse(STATIC_DIR / "barber.html")\n\n\n# Public account and service routes.',
            1
        )
        application_file.write_text(application, encoding="utf-8")

    css_file = APP_ROOT / "static" / "css" / "styles.css"
    if css_file.is_file():
        css = css_file.read_text(encoding="utf-8")
        marker = "/* Standalone Barber Hacen portal shell */"
        if marker not in css:
            css += """
/* Standalone Barber Hacen portal shell */
body.barber-portal-page { min-height:100%; height:auto; overflow-x:hidden; overflow-y:auto; background:radial-gradient(ellipse at 50% 0%,rgba(212,175,122,.13),transparent 48%),#0b0d12; font-family:'Alexandria','Plus Jakarta Sans',sans-serif; user-select:text; }
.barber-portal-page .portal-topline,.barber-portal-page .portal-main { width:min(1240px,calc(100% - 32px)); margin:0 auto; }
.barber-portal-page .portal-topline { padding:max(16px,env(safe-area-inset-top)) 0 12px; display:flex; align-items:center; justify-content:space-between; gap:14px; }
.barber-portal-page .portal-brand { display:flex; align-items:center; gap:10px; color:var(--text-primary); }
.barber-portal-page .portal-brand small { display:block; margin-top:3px; color:var(--text-secondary); }
.barber-portal-page .portal-brand-mark { display:grid; place-items:center; width:40px; height:40px; border-radius:13px; color:#15110b; background:linear-gradient(145deg,var(--gold-soft),#b98f58); font-weight:800; }
.barber-portal-page .portal-heading { margin:12px 0 20px; }
.barber-portal-page .portal-heading h1 { font-size:1.5rem; }
.barber-portal-page .portal-heading p { margin-top:6px; color:var(--text-secondary); }
.barber-portal-page #barber-modal { position:static; display:flex !important; width:100%; min-height:220px; padding:0; background:transparent; backdrop-filter:none; -webkit-backdrop-filter:none; }
.barber-portal-page #barber-modal .portal-panel { width:100%; max-width:none; max-height:none; min-height:420px; border-radius:22px; }
.barber-portal-page #barber-modal .portal-panel.login-mode { width:min(470px,100%); min-height:0; max-height:none; margin:4vh auto; }
.barber-portal-page #barber-modal .modal-body { overflow:visible; }
.barber-portal-page .language-switch { position:static; flex-shrink:0; }
.barber-portal-page #action-modal { position:fixed; inset:0; z-index:100; background:rgba(7,9,13,.82); backdrop-filter:blur(12px); }
@media(max-width:680px) {
 .barber-portal-page .portal-topline,.barber-portal-page .portal-main { width:calc(100% - 22px); }
 .barber-portal-page .portal-heading { margin:6px 0 14px; }
 .barber-portal-page #barber-modal .modal-body { padding:15px 12px; }
 .barber-portal-page #barber-modal .modal-header { padding:14px; }
 .barber-portal-page .barber-tabs-row { overflow-x:auto; flex-wrap:nowrap; }
 .barber-portal-page .barber-tab-btn { flex:0 0 auto; }
}
"""
            css_file.write_text(css, encoding="utf-8")
    logger.info("Created dedicated login-first barber admin page at /barber.")


patch_database_bundle()
patch_frontend_bundle()
patch_arabic_styles()
patch_barber_hacen_features()
patch_mobile_sheet_and_arabic_default()
patch_final_customer_booking_ux()
patch_registration_and_barber_dashboard_fixes()
patch_client_account_validation_and_hero_cue()
patch_mobile_visit_cards_and_algerian_phone()
patch_mobile_calendar_arrows_and_selected_day()
patch_mobile_selected_time_visual_state()
patch_standalone_barber_portal()

sys.path.insert(0, str(APP_ROOT))
spec = importlib.util.spec_from_file_location("lumiere_application", APP_FILE)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load the bundled Lumiere application.")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

app = module.app

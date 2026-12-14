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


patch_database_bundle()
patch_frontend_bundle()
patch_arabic_styles()

sys.path.insert(0, str(APP_ROOT))
spec = importlib.util.spec_from_file_location("lumiere_application", APP_FILE)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load the bundled Lumiere application.")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

app = module.app

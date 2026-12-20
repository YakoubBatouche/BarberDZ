import base64
import gzip
from pathlib import Path

from fastapi import FastAPI

app = FastAPI()

_root = Path(__file__).resolve().parent
_parts = sorted((_root / "app-source").glob("part*.b64"))
if not _parts:
    raise RuntimeError("The bundled Barber Hacen runtime is missing.")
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

_legacy_guest_login_open = '''    new_open_client = """async function openClientModal() {
  if (!state.user || state.user.role !== 'client') {
    state.clientAuthMode = 'login';
    state.clientAuthError = '';
  }
  openModal(els.clientModal);"""'''
_fixed_guest_login_open = '''    new_open_client = """async function openClientModal() {
  if (!state.user || state.user.role !== 'client') {
    state.clientAuthMode = 'login';
    state.clientAuthError = '';
  }
  openModal(els.clientModal);
  if (!state.user || state.user.role !== 'client') {
    renderClientModal();
  }"""'''
if _legacy_guest_login_open in _source:
    _source = _source.replace(_legacy_guest_login_open, _fixed_guest_login_open, 1)
elif _fixed_guest_login_open not in _source:
    raise RuntimeError("Could not safely patch the guest login modal renderer.")

_legacy_guest_create_account = '''        '<div class="client-auth-switch"><span>New to Lumière?</span><button type="button" id="client-create-account">Create Account</button></div>';'''
_visible_guest_create_account = '''        '<div class="client-auth-switch" style="display:flex;flex-direction:column;align-items:stretch;justify-content:center;gap:10px;margin-top:18px;padding-top:16px;border-top:1px solid rgba(212,175,122,.24);color:#a2aab8;font-size:13px;text-align:center;"><span>New to Lumière?</span><button type="button" class="btn btn-primary" id="client-create-account" style="display:flex;width:100%;align-items:center;justify-content:center;min-height:48px;padding:0 20px;white-space:nowrap;font-weight:700;">Create Account</button></div>';'''
if _legacy_guest_create_account in _source:
    _source = _source.replace(_legacy_guest_create_account, _visible_guest_create_account, 1)
elif _visible_guest_create_account not in _source:
    raise RuntimeError("Could not safely style the client create-account action.")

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

    _studio3d_path = _runtime_root / "static" / "js" / "studio3d.js"
    if _studio3d_path.is_file():
        _studio = _studio3d_path.read_text(encoding="utf-8")

        _quality_old = """    this.lastChairTapAt = 0;

    this.heroCameraPos = new THREE.Vector3(0.45, 1.95, 4.35);"""
        _quality_new = """    this.lastChairTapAt = 0;

    // Detect constrained phones without relying on a browser-specific model list.
    const _deviceMemory = Number(navigator.deviceMemory || 0);
    const _cpuCores = Number(navigator.hardwareConcurrency || 0);
    this.isMobile = (typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches) || window.innerWidth < 760;
    this.quality = ((_deviceMemory > 0 && _deviceMemory <= 3) || (_cpuCores > 0 && _cpuCores <= 4)) ? 'low' : (this.isMobile ? 'medium' : 'high');
    this.textureSizeHigh = this.quality === 'low' ? 640 : (this.quality === 'medium' ? 768 : 1024);
    this.textureSizeLow = this.quality === 'low' ? 320 : (this.quality === 'medium' ? 384 : 512);
    this.maxPixelRatio = this.quality === 'low' ? 1.0 : (this.quality === 'medium' ? 1.2 : 1.5);
    this.frameInterval = 1000 / 60;
    this.animationFrameId = 0;
    this.lastFrameAt = 0;
    this.pageVisible = !document.hidden;
    this._onVisibilityChange = () => {
      this.pageVisible = !document.hidden;
      if (!this.pageVisible) {
        if (this.animationFrameId) cancelAnimationFrame(this.animationFrameId);
        this.animationFrameId = 0;
      } else if (!this.sheetOpen && !this.disposed) {
        this.lastFrameAt = 0;
        this.animate();
      }
    };
    document.addEventListener('visibilitychange', this._onVisibilityChange);
    if (this.quality === 'low') document.documentElement.classList.add('performance-lite');
    if (this.isMobile) document.documentElement.classList.add('performance-mobile');

    this.heroCameraPos = new THREE.Vector3(0.45, 1.95, 4.35);"""
        if _quality_old in _studio:
            _studio = _studio.replace(_quality_old, _quality_new, 1)
        elif _quality_new not in _studio:
            raise RuntimeError("Could not safely add device-aware 3D quality settings.")

        _renderer_old = """      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });"""
        _renderer_new = """      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        antialias: this.quality !== 'low',
        alpha: true,
        powerPreference: this.quality === 'low' ? 'low-power' : 'default',
        stencil: false,
      });"""
        _renderer_has_native_fallback = (
            "failIfMajorPerformanceCaveat: false" in _studio
            and "catch (primaryError)" in _studio
            and "powerPreference: 'low-power'" in _studio
        )
        if _renderer_old in _studio:
            _studio = _studio.replace(_renderer_old, _renderer_new, 1)
        elif _renderer_new not in _studio and not _renderer_has_native_fallback:
            raise RuntimeError("Could not safely tune the WebGL renderer.")

        _pixel_old = """    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;"""
        _pixel_new = """    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, this.maxPixelRatio));
    this.renderer.setSize(width, height);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = this.quality === 'low' ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap;"""
        if _pixel_old in _studio:
            _studio = _studio.replace(_pixel_old, _pixel_new, 1)
        elif _pixel_new not in _studio and "this.currentPixelRatio" not in _studio:
            raise RuntimeError("Could not safely reduce mobile pixel fill-rate and shadows.")

        _texture_start = _studio.find("  buildMaterialTextures() {")
        _texture_end = _studio.find("\n  buildLights()", _texture_start)
        if _texture_start < 0 or _texture_end < 0:
            raise RuntimeError("Could not locate the 3D texture builder.")
        _texture_method = _studio[_texture_start:_texture_end]
        _native_texture_tiers = all(
            marker in _texture_method
            for marker in (
                "const leatherRes = this.isMobile ? 512 : 768;",
                "const woodRes = this.isMobile ? 384 : 640;",
                "const detailRes = this.isMobile ? 320 : 512;",
            )
        )
        if "this.textureSizeHigh" not in _texture_method and not _native_texture_tiers:
            _texture_method = _texture_method.replace(
                "    const anisotropy = this.renderer.capabilities.getMaxAnisotropy\n      ? Math.min(8, this.renderer.capabilities.getMaxAnisotropy())",
                "    const _anisotropyLimit = this.quality === 'low' ? 2 : (this.quality === 'medium' ? 4 : 8);\n    const anisotropy = this.renderer.capabilities.getMaxAnisotropy\n      ? Math.min(_anisotropyLimit, this.renderer.capabilities.getMaxAnisotropy())",
                1,
            )
            _texture_method = _texture_method.replace("1024", "this.textureSizeHigh")
            _texture_method = _texture_method.replace("512", "this.textureSizeLow")
            if "createLeatherHeightCanvas(this.textureSizeHigh)" not in _texture_method:
                raise RuntimeError("Could not safely scale procedural texture generation.")
            _studio = _studio[:_texture_start] + _texture_method + _studio[_texture_end:]
        elif _native_texture_tiers:
            _logger.info("Preserving the recovered scene's native mobile texture tiers.")

        _dust_old = """  buildFloatingDust() {
    const count = 90;"""
        _dust_new = """  buildFloatingDust() {
    const count = this.quality === 'low' ? 0 : (this.quality === 'medium' ? 24 : 90);
    if (count === 0) return;"""
        if _dust_old in _studio:
            _studio = _studio.replace(_dust_old, _dust_new, 1)
        elif _dust_new not in _studio and "const count = this.isMobile ? 18 : 42;" not in _studio:
            raise RuntimeError("Could not safely reduce the animated dust particle workload.")

        _animate_old = """  animate() {
    if (this.disposed) return;
    requestAnimationFrame(() => this.animate());

    const dt = Math.min(this.clock.getDelta(), 0.05);"""
        _animate_new = """  animate() {
    if (this.disposed || !this.renderer || !this.pageVisible || this.sheetOpen) return;
    this.animationFrameId = requestAnimationFrame(() => this.animate());
    const _frameNow = performance.now();
    if (this.lastFrameAt && _frameNow - this.lastFrameAt < this.frameInterval) return;
    this.lastFrameAt = _frameNow;

    const dt = Math.min(this.clock.getDelta(), 0.05);"""
        if _animate_old in _studio:
            _studio = _studio.replace(_animate_old, _animate_new, 1)
        elif _animate_new not in _studio:
            raise RuntimeError("Could not safely throttle the continuous 3D render loop.")

        _sheet_old = """  setSheetOpen(isOpen) {
    this.sheetOpen = isOpen;
    this.updateResponsiveFraming();
  }"""
        _sheet_new = """  setSheetOpen(isOpen) {
    this.sheetOpen = Boolean(isOpen);
    this.updateResponsiveFraming();
    if (this.sheetOpen) {
      if (this.animationFrameId) cancelAnimationFrame(this.animationFrameId);
      this.animationFrameId = 0;
    } else if (this.pageVisible && !this.disposed) {
      this.lastFrameAt = 0;
      this.animate();
    }
  }"""
        if _sheet_old in _studio:
            _studio = _studio.replace(_sheet_old, _sheet_new, 1)
        elif _sheet_new not in _studio:
            if "if (isOpen && this.hasCompletedChairSequence" not in _studio or "this.cinematicCameraPos" not in _studio:
                raise RuntimeError("Could not safely pause the 3D renderer behind the booking sheet.")
            _sheet_start = _studio.find("  setSheetOpen(isOpen) {")
            _sheet_end = _studio.find("\n  bindEvents()", _sheet_start)
            if _sheet_start < 0 or _sheet_end < 0:
                raise RuntimeError("Could not locate the cinematic booking-sheet camera state.")
            _sheet_method = _studio[_sheet_start:_sheet_end]
            if "if (this.animationFrameId) cancelAnimationFrame(this.animationFrameId);" not in _sheet_method:
                _sheet_method = _sheet_method.replace(
                    "    this.sheetOpen = isOpen;",
                    """    this.sheetOpen = Boolean(isOpen);
    if (this.sheetOpen) {
      if (this.animationFrameId) cancelAnimationFrame(this.animationFrameId);
      this.animationFrameId = 0;
    }""",
                    1,
                )
            if "this.lastFrameAt = 0;" not in _sheet_method:
                _sheet_method = _sheet_method.replace(
                    "    this.updateResponsiveFraming();",
                    """    this.updateResponsiveFraming();
    if (!this.sheetOpen && this.pageVisible && !this.disposed && this.renderer) {
      this.lastFrameAt = 0;
      this.animate();
    }""",
                    1,
                )
            _studio = _studio[:_sheet_start] + _sheet_method + _studio[_sheet_end:]

        _dispose_old = """  dispose() {
    this.disposed = true;
    window.removeEventListener('resize', this._onResize);"""
        _dispose_new = """  dispose() {
    this.disposed = true;
    if (this.animationFrameId) cancelAnimationFrame(this.animationFrameId);
    this.animationFrameId = 0;
    document.removeEventListener('visibilitychange', this._onVisibilityChange);
    window.removeEventListener('resize', this._onResize);"""
        if _dispose_old in _studio:
            _studio = _studio.replace(_dispose_old, _dispose_new, 1)
        elif _dispose_new not in _studio:
            raise RuntimeError("Could not safely clean up the 3D animation lifecycle.")

        _studio3d_path.write_text(_studio, encoding="utf-8")

        _studio = _studio3d_path.read_text(encoding="utf-8")
        _render_tier_old = """    this.isLowPowerMobile = this.isMobile && (
      (deviceMemory > 0 && deviceMemory <= 3) ||
      (hardwareConcurrency > 0 && hardwareConcurrency <= 4)
    );
    this.maxPixelRatio = this.isMobile ? (this.isLowPowerMobile ? 1.0 : 1.3) : 1.65;
    this.currentPixelRatio = Math.min(window.devicePixelRatio || 1, this.maxPixelRatio);"""
        _render_tier_new = """    const _saveDataMode = Boolean(navigator.connection && navigator.connection.saveData);
    this.isLowPowerMobile = this.isMobile && (
      _saveDataMode ||
      (deviceMemory > 0 && deviceMemory <= 3) ||
      (hardwareConcurrency > 0 && hardwareConcurrency <= 4)
    );
    this.isHighPerformanceMobile = this.isMobile && !this.isLowPowerMobile &&
      hardwareConcurrency >= 8 && (deviceMemory === 0 || deviceMemory >= 6);
    this.maxPixelRatio = this.isMobile
      ? (this.isLowPowerMobile ? 1.2 : (this.isHighPerformanceMobile ? 2.0 : 1.8))
      : 1.9;
    this.currentPixelRatio = Math.min(window.devicePixelRatio || 1, this.maxPixelRatio);"""
        if _render_tier_old in _studio:
            _studio = _studio.replace(_render_tier_old, _render_tier_new, 1)
        elif _render_tier_new not in _studio:
            raise RuntimeError("Could not safely install the adaptive mobile render tiers.")

        _texture_tiers_old = """    const leatherRes = this.isMobile ? 512 : 768;
    const woodRes = this.isMobile ? 384 : 640;
    const detailRes = this.isMobile ? 320 : 512;"""
        _texture_tiers_new = """    const leatherRes = this.isMobile ? (this.isLowPowerMobile ? 512 : (this.isHighPerformanceMobile ? 1024 : 768)) : 1024;
    const woodRes = this.isMobile ? (this.isLowPowerMobile ? 384 : (this.isHighPerformanceMobile ? 768 : 640)) : 768;
    const detailRes = this.isMobile ? (this.isLowPowerMobile ? 320 : (this.isHighPerformanceMobile ? 640 : 512)) : 640;"""
        if _texture_tiers_old in _studio:
            _studio = _studio.replace(_texture_tiers_old, _texture_tiers_new, 1)
        elif _texture_tiers_new not in _studio:
            raise RuntimeError("Could not safely raise the chair and studio material texture tiers.")

        _fps_slow_old = "if (averageFps < 43) {"
        _fps_slow_new = "if (averageFps < (this.isLowPowerMobile ? 36 : 46)) {"
        if _fps_slow_old in _studio:
            _studio = _studio.replace(_fps_slow_old, _fps_slow_new, 1)
        elif _fps_slow_new not in _studio:
            raise RuntimeError("Could not safely align the adaptive FPS downshift threshold.")

        _fps_fast_old = "} else if (averageFps > 55) {"
        _fps_fast_new = "} else if (averageFps > (this.isLowPowerMobile ? 45 : 56)) {"
        if _fps_fast_old in _studio:
            _studio = _studio.replace(_fps_fast_old, _fps_fast_new, 1)
        elif _fps_fast_new not in _studio:
            raise RuntimeError("Could not safely align the adaptive FPS recovery threshold.")

        _studio3d_path.write_text(_studio, encoding="utf-8")

    if _app_js_path.is_file():
        _js = _app_js_path.read_text(encoding="utf-8")
        _init_mobile_old = """async function init() {
  initI18n();"""
        _init_mobile_new = """async function init() {
  const _perfMemory = Number(navigator.deviceMemory || 0);
  const _perfCores = Number(navigator.hardwareConcurrency || 0);
  const _perfMobile = (typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches) || window.innerWidth < 760;
  if ((_perfMemory > 0 && _perfMemory <= 3) || (_perfCores > 0 && _perfCores <= 4)) {
    document.documentElement.classList.add('performance-lite');
  }
  if (_perfMobile) document.documentElement.classList.add('performance-mobile');
  initI18n();"""
        if _init_mobile_old in _js:
            _js = _js.replace(_init_mobile_old, _init_mobile_new, 1)
        elif _init_mobile_new not in _js:
            raise RuntimeError("Could not safely add the frontend device-tier marker.")

        _old_3d_init = """  try {
    const { Studio3D } = await import('./studio3d.js');
    studio3d = new Studio3D(els.canvas, {
      onChairClick: () => (typeof window.showQazaWarning === 'function' ? window.showQazaWarning(() => openBookingSheet()) : openBookingSheet()),
      onChairHover: (hovered) => {
        els.chairCtaBtn.classList.toggle('is-chair-hovered', hovered);
      },
    });
  } catch (error) {
    console.error('Lumiere 3D scene failed to load; keeping the booking interface available.', error);
    if (els.canvas) els.canvas.style.display = 'none';
    document.querySelector('.studio-stage')?.classList.add('studio-stage-fallback');
  }

  bindGlobalEvents();"""
        _new_3d_init = """  const _openChairBooking = () => (typeof window.showQazaWarning === 'function' ? window.showQazaWarning(() => openBookingSheet()) : openBookingSheet());

  // The canvas remains tappable while the optional 3D module is being fetched.
  if (els.canvas) {
    els.canvas.addEventListener('click', () => {
      if (!studio3d) _openChairBooking();
    }, { passive: true });
  }
  if (els.chairCtaBtn) {
    els.chairCtaBtn.removeAttribute('aria-hidden');
    els.chairCtaBtn.setAttribute('role', 'button');
    els.chairCtaBtn.tabIndex = 0;
    els.chairCtaBtn.style.setProperty('pointer-events', 'auto', 'important');
    els.chairCtaBtn.style.cursor = 'pointer';
    els.chairCtaBtn.addEventListener('click', _openChairBooking);
    els.chairCtaBtn.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        _openChairBooking();
      }
    });
  }

  bindGlobalEvents();"""
        _direct_3d_init = """  studio3d = new Studio3D(els.canvas, {
    onChairClick: () => (typeof window.showQazaWarning === 'function' ? window.showQazaWarning(() => openBookingSheet()) : openBookingSheet()),
    onChairHover: (hovered) => {
      els.chairCtaBtn.classList.toggle('is-chair-hovered', hovered);
    },
  });

  bindGlobalEvents();"""
        if _old_3d_init in _js:
            _js = _js.replace(_old_3d_init, _new_3d_init, 1)
        elif _direct_3d_init in _js:
            _js = _js.replace(_direct_3d_init, _new_3d_init, 1)
            _js = _js.replace("import { Studio3D } from './studio3d.js';\\n", "", 1)
        elif _new_3d_init not in _js:
            raise RuntimeError("Could not safely defer the 3D scene initialization.")

        _after_data_old = """  await Promise.all([refreshSession(), loadServices()]);
  renderTopBar();

  if (window.location.pathname === '/barber' || window.location.hash === '#barber') {"""
        _after_data_new = """  await Promise.all([refreshSession(), loadServices()]);
  renderTopBar();

  const _startStudio3D = async () => {
    if (studio3d || !els.canvas || document.hidden) return;
    try {
      const { Studio3D } = await import('./studio3d.js');
      if (studio3d || !els.canvas) return;
      studio3d = new Studio3D(els.canvas, {
        onChairClick: _openChairBooking,
        onChairHover: (hovered) => {
          els.chairCtaBtn.classList.toggle('is-chair-hovered', hovered);
        },
      });
      if (state.sheetOpen) studio3d.setSheetOpen(true);
    } catch (error) {
      console.error('Lumiere 3D scene failed to load; keeping the booking interface available.', error);
      if (els.canvas) els.canvas.style.display = 'none';
      document.querySelector('.studio-stage')?.classList.add('studio-stage-fallback');
    }
  };
  const _scheduleStudio3D = () => {
    if (studio3d || document.hidden) return;
    if (typeof window.requestIdleCallback === 'function') {
      window.requestIdleCallback(() => _startStudio3D(), { timeout: 1800 });
    } else {
      window.setTimeout(_startStudio3D, 350);
    }
  };
  window.setTimeout(_scheduleStudio3D, 180);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && !studio3d) _scheduleStudio3D();
  }, { passive: true });

  if (window.location.pathname === '/barber' || window.location.hash === '#barber') {"""
        if _after_data_old in _js:
            _js = _js.replace(_after_data_old, _after_data_new, 1)
        elif _after_data_new not in _js:
            raise RuntimeError("Could not safely schedule the deferred 3D import.")

        _app_js_path.write_text(_js, encoding="utf-8")

    _css_path = _runtime_root / "static" / "css" / "styles.css"
    if _css_path.is_file():
        _css = _css_path.read_text(encoding="utf-8")
        _mobile_perf_css = r"""
/* Adaptive rendering: keep the premium layout but avoid expensive blur layers on weak GPUs. */
html.performance-mobile .sheet-backdrop,
html.performance-mobile .modal-overlay {
  -webkit-backdrop-filter: blur(4px);
  backdrop-filter: blur(4px);
}
html.performance-lite .brand-mark,
html.performance-lite .glass-pill-btn,
html.performance-lite .chair-cta-pill,
html.performance-lite .chair-cursor-hint,
html.performance-lite .sheet-backdrop,
html.performance-lite .booking-sheet,
html.performance-lite .modal-overlay,
html.performance-lite .toast,
html.performance-lite .language-switch,
html.performance-lite .booking-loading-overlay,
html.performance-lite .reservations-paused-overlay {
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
}
html.performance-lite .booking-sheet {
  background: rgba(14, 17, 24, .985);
  will-change: auto !important;
}
html.performance-lite .modal-overlay {
  background: rgba(7, 9, 13, .94);
}
html.performance-lite .pulse-dot,
html.performance-lite .hero-subhint,
html.performance-lite .cal-day-skeleton {
  animation: none !important;
}
html.performance-lite .brand-mark,
html.performance-lite .glass-pill-btn,
html.performance-lite .chair-cta-pill,
html.performance-lite .language-switch,
html.performance-lite .toast,
html.performance-lite .btn-primary {
  box-shadow: none !important;
}
html.performance-lite .service-admin-row,
html.performance-lite .client-booking-tab,
html.performance-lite .text-input,
html.performance-lite .text-area {
  transition: none !important;
}
"""
        if "Adaptive rendering: keep the premium layout" not in _css:
            _css += "\n" + _mobile_perf_css
            _css_path.write_text(_css, encoding="utf-8")


    _i18n_path = _runtime_root / "static" / "js" / "i18n.js"
    if _i18n_path.is_file():
        import json as _locale_json
        _i18n_js = _i18n_path.read_text(encoding="utf-8")
        _locale_phrases = [
            ("My Reservations", "Mes réservations", "حجوزاتي"),
            ("History", "Historique", "سجل الحجوزات"),
            ("Loading your reservations...", "Chargement de vos réservations...", "جارٍ تحميل حجوزاتك..."),
            ("Your bookings", "Vos réservations", "حجوزاتك"),
            ("You have no active reservations.", "Vous n’avez aucune réservation active.", "ليس لديك حجوزات نشطة."),
            ("Your completed and cancelled bookings will appear here.", "Vos rendez-vous terminés et annulés apparaîtront ici.", "ستظهر هنا مواعيدك المكتملة والملغاة."),
            ("You have no barber sessions yet.", "Vous n’avez pas encore de rendez-vous chez le barbier.", "ليس لديك أي مواعيد حلاقة بعد."),
            ("Confirmed", "Confirmé", "مؤكد"),
            ("Cancelled by Barber", "Annulé par le barbier", "ألغاه الحلاق"),
            ("Note from Your Barber", "Note de votre barbier", "ملاحظة من الحلاق"),
            ("Cancel Booking", "Annuler la réservation", "إلغاء الحجز"),
            ("Booking cancelled.", "Réservation annulée.", "تم إلغاء الحجز."),
            ("Enter your phone number", "Saisissez votre numéro de téléphone", "أدخل رقم هاتفك"),
            ("Please wait...", "Veuillez patienter...", "يرجى الانتظار..."),
            ("Signing in...", "Connexion...", "جارٍ تسجيل الدخول..."),
            ("Signing out...", "Déconnexion...", "جارٍ تسجيل الخروج..."),
            ("Signed out cleanly.", "Déconnexion effectuée.", "تم تسجيل الخروج بنجاح."),
            ("Creating your profile", "Création de votre profil", "جارٍ إنشاء ملفك الشخصي"),
            ("Please wait while we securely set up your account.", "Veuillez patienter pendant la création sécurisée de votre compte.", "يرجى الانتظار ريثما نُعدّ حسابك بأمان."),
            ("Signing you in", "Connexion en cours", "جارٍ تسجيل دخولك"),
            ("Verifying your details securely.", "Vérification sécurisée de vos informations.", "جارٍ التحقق من بياناتك بأمان."),
            ("Confirming your reservation", "Confirmation de votre réservation", "جارٍ تأكيد حجزك"),
            ("Checking the selected time and securing your barber session...", "Vérification de l’horaire choisi et confirmation de votre rendez-vous...", "جارٍ التحقق من الوقت المختار وتأكيد موعدك..."),
            ("Your luxury barber chair is reserved.", "Votre fauteuil de barbier est réservé.", "تم حجز موعدك لدى الحلاق."),
            ("You can view status and updates anytime in My Bookings.", "Vous pouvez consulter le statut et les mises à jour à tout moment dans Mes réservations.", "يمكنك الاطلاع على حالة الحجز وتحديثاته في أي وقت من خلال حجوزاتي."),
            ("Select language", "Choisir la langue", "اختيار اللغة"),
            ("English", "Anglais", "الإنجليزية"),
            ("Français", "Français", "الفرنسية"),
            ("Close booking sheet", "Fermer la fenêtre de réservation", "إغلاق نافذة الحجز"),
            ("Close", "Fermer", "إغلاق"),
            ("A new booking arrived, but the list could not refresh.", "Une nouvelle réservation est arrivée, mais la liste n’a pas pu être actualisée.", "وصل حجز جديد، لكن تعذّر تحديث القائمة."),
            ("Saving...", "Enregistrement...", "جارٍ الحفظ..."),
            ("Saving note...", "Enregistrement de la note...", "جارٍ حفظ الملاحظة..."),
            ("Hiding...", "Masquage...", "جارٍ الإخفاء..."),
            ("Showing...", "Affichage...", "جارٍ الإظهار..."),
            ("Removing...", "Suppression...", "جارٍ الحذف..."),
            ("Saving changes...", "Enregistrement des modifications...", "جارٍ حفظ التغييرات..."),
            ("Creating service...", "Création du service...", "جارٍ إنشاء الخدمة..."),
            ("Updating...", "Mise à jour...", "جارٍ التحديث..."),
            ("Cancelling...", "Annulation...", "جارٍ الإلغاء..."),
            ("BOOK", "RÉSERVER", "احجز"),
            ("AM", "AM", "ص"),
            ("PM", "PM", "م"),
            ("At the salon", "Au salon", "في الصالون"),
            ("Home visit", "Visite à domicile", "زيارة منزلية"),
        ]
        _missing_locale_phrases = [
            phrase for phrase in _locale_phrases
            if (
                _locale_json.dumps(phrase[0], ensure_ascii=False) + ":"
            ) not in _i18n_js
            and ("'" + phrase[0] + "':") not in _i18n_js
        ]
        if _missing_locale_phrases:
            _phrase_anchor = "\n};\n\nconst SORTED_PHRASES ="
            if _phrase_anchor in _i18n_js:
                _phrase_lines = "\n".join(
                    "  "
                    + _locale_json.dumps(english, ensure_ascii=False)
                    + ": ["
                    + _locale_json.dumps(french, ensure_ascii=False)
                    + ", "
                    + _locale_json.dumps(arabic, ensure_ascii=False)
                    + "],"
                    for english, french, arabic in _missing_locale_phrases
                )
                _i18n_js = _i18n_js.replace(
                    _phrase_anchor,
                    "\n" + _phrase_lines + _phrase_anchor,
                    1,
                )
                _i18n_path.write_text(_i18n_js, encoding="utf-8")
            else:
                _logger.warning("Could not locate the phrase dictionary end for Arabic UI localization.")

    if _app_js_path.is_file():
        _locale_app_js = _app_js_path.read_text(encoding="utf-8")
        _datetime_old = '${escapeHtml(formatReadableDate(b.booking_date))} at ${escapeHtml(b.booking_time)}'
        _datetime_new = "${escapeHtml(formatReadableDate(b.booking_date))}${getLocale() === 'ar' ? '، الساعة ' : getLocale() === 'fr' ? ' à ' : ' at '}${escapeHtml(b.booking_time)}"
        if _datetime_old in _locale_app_js:
            _locale_app_js = _locale_app_js.replace(_datetime_old, _datetime_new, 1)
        elif _datetime_new not in _locale_app_js:
            _logger.warning("Could not locate the customer reservation date/time text for localization.")

        _duration_old = '${b.total_duration} min · Total'
        _duration_new = "${b.total_duration} ${getLocale() === 'ar' ? 'دقيقة' : 'min'} · Total"
        if _duration_old in _locale_app_js:
            _locale_app_js = _locale_app_js.replace(_duration_old, _duration_new, 1)
        elif _duration_new not in _locale_app_js:
            _logger.warning("Could not locate the customer reservation duration text for localization.")
        _app_js_path.write_text(_locale_app_js, encoding="utf-8")

    if _app_js_path.is_file():
        _ready_js = _app_js_path.read_text(encoding="utf-8")
        _ready_success_old = """      if (state.sheetOpen) studio3d.setSheetOpen(true);
    } catch (error) {"""
        _ready_success_new = """      if (state.sheetOpen) studio3d.setSheetOpen(true);
      window.dispatchEvent(new Event('barber:app-ready'));
    } catch (error) {"""
        if _ready_success_old in _ready_js:
            _ready_js = _ready_js.replace(_ready_success_old, _ready_success_new, 1)
        elif _ready_success_new not in _ready_js:
            raise RuntimeError("Could not safely add the studio-ready signal.")
        _ready_fallback_old = """      document.querySelector('.studio-stage')?.classList.add('studio-stage-fallback');
    }
  };"""
        _ready_fallback_new = """      document.querySelector('.studio-stage')?.classList.add('studio-stage-fallback');
      window.dispatchEvent(new Event('barber:app-ready'));
    }
  };"""
        if _ready_fallback_old in _ready_js:
            _ready_js = _ready_js.replace(_ready_fallback_old, _ready_fallback_new, 1)
        elif _ready_fallback_new not in _ready_js:
            raise RuntimeError("Could not safely add the startup fallback-ready signal.")
        _app_js_path.write_text(_ready_js, encoding="utf-8")

    _index_path = _runtime_root / "static" / "index.html"
    if _index_path.is_file():
        _index_html = _index_path.read_text(encoding="utf-8")
        if 'id="barber-site-loader"' not in _index_html:
            _loader_styles = r"""
<style id="barber-site-loader-styles">
html.barber-site-loading, html.barber-site-loading body { overflow: hidden !important; }
#barber-site-loader {
  position: fixed; inset: 0; z-index: 2147483000; display: grid; place-items: center;
  padding: 24px; color: #f3e7d4; background:
    radial-gradient(ellipse at 50% 42%, rgba(99, 67, 33, .22), transparent 44%),
    linear-gradient(145deg, #101116 0%, #090a0e 58%, #07080b 100%);
  opacity: 1; visibility: visible; pointer-events: auto;
  transition: opacity .48s ease, visibility .48s ease;
}
#barber-site-loader.is-hidden { opacity: 0; visibility: hidden; pointer-events: none; }
#barber-site-loader .barber-loader-content {
  display: flex; width: min(300px, 100%); flex-direction: column; align-items: center;
  gap: 13px; text-align: center;
}
#barber-site-loader .barber-loader-emblem {
  display: grid; width: 64px; height: 64px; place-items: center; border-radius: 50%;
  border: 1px solid rgba(212, 175, 122, .62); color: #e5c18b;
  box-shadow: 0 0 0 7px rgba(212, 175, 122, .055), 0 0 36px rgba(212, 175, 122, .16);
  font: 500 27px/1 Georgia, serif; animation: barber-loader-breathe 1.9s ease-in-out infinite;
}
#barber-site-loader .barber-loader-wordmark {
  margin-top: 6px; color: #f2e2c8; font: 600 11px/1.5 system-ui, sans-serif;
  letter-spacing: .28em; text-indent: .28em;
}
#barber-site-loader .barber-loader-caption {
  color: rgba(235, 224, 206, .62); font: 400 12px/1.5 system-ui, sans-serif;
  letter-spacing: .06em;
}
#barber-site-loader .barber-loader-progress {
  position: relative; overflow: hidden; width: 118px; height: 2px; margin-top: 13px;
  border-radius: 8px; background: rgba(212, 175, 122, .16);
}
#barber-site-loader .barber-loader-progress span {
  position: absolute; inset: 0 auto 0 -42%; width: 42%; border-radius: inherit;
  background: linear-gradient(90deg, transparent, #d4af7a, #f3dfbd, transparent);
  animation: barber-loader-progress 1.45s ease-in-out infinite;
}
@keyframes barber-loader-progress {
  0% { transform: translateX(0); }
  100% { transform: translateX(340%); }
}
@keyframes barber-loader-breathe {
  0%, 100% { transform: scale(.97); box-shadow: 0 0 0 7px rgba(212, 175, 122, .045), 0 0 26px rgba(212, 175, 122, .12); }
  50% { transform: scale(1.035); box-shadow: 0 0 0 9px rgba(212, 175, 122, .07), 0 0 40px rgba(212, 175, 122, .2); }
}
@media (prefers-reduced-motion: reduce) {
  #barber-site-loader .barber-loader-emblem, #barber-site-loader .barber-loader-progress span { animation: none !important; }
  #barber-site-loader { transition-duration: .01ms; }
}
</style>"""
            _loader_markup = """
<div id="barber-site-loader" role="status" aria-live="polite" aria-label="Preparing Barber Hacen">
  <div class="barber-loader-content">
    <div class="barber-loader-emblem" aria-hidden="true">B</div>
    <div class="barber-loader-wordmark">BARBER HACEN</div>
    <div class="barber-loader-caption">Preparing your studio</div>
    <div class="barber-loader-progress" aria-hidden="true"><span></span></div>
  </div>
</div>"""
            _loader_runtime = r"""
<script id="barber-site-loader-runtime">
(() => {
  const root = document.documentElement;
  const loader = document.getElementById('barber-site-loader');
  if (!loader || loader.dataset.initialized === 'true') return;
  loader.dataset.initialized = 'true';
  root.classList.add('barber-site-loading');
  const startedAt = performance.now();
  let appReady = false;
  let assetsReady = document.readyState === 'complete';
  let fontsReady = !document.fonts || !document.fonts.ready;
  let hidden = false;

  const hide = () => {
    if (hidden) return;
    hidden = true;
    const minimumDisplay = Math.max(0, 480 - (performance.now() - startedAt));
    window.setTimeout(() => {
      loader.classList.add('is-hidden');
      root.classList.remove('barber-site-loading');
      window.setTimeout(() => loader.remove(), 540);
    }, minimumDisplay);
  };
  const maybeHide = () => {
    if (appReady && assetsReady && fontsReady) hide();
  };
  const finishFonts = () => {
    const fontPromise = document.fonts && document.fonts.ready
      ? document.fonts.ready
      : Promise.resolve();
    Promise.race([fontPromise, new Promise(resolve => window.setTimeout(resolve, 1500))])
      .then(() => { fontsReady = true; maybeHide(); });
  };

  window.addEventListener('barber:app-ready', () => {
    appReady = true;
    maybeHide();
  }, { once: true });
  if (!assetsReady) {
    window.addEventListener('load', () => {
      assetsReady = true;
      finishFonts();
      maybeHide();
    }, { once: true });
  } else {
    finishFonts();
  }
  // Do not trap visitors behind the cover if an API or browser capability is unavailable.
  window.setTimeout(hide, 8500);
})();
</script>"""
            if "</head>" not in _index_html or "<body>" not in _index_html or "</body>" not in _index_html:
                raise RuntimeError("Could not safely locate the page shell for the startup loader.")
            _index_html = _index_html.replace("</head>", _loader_styles + "\n</head>", 1)
            _index_html = _index_html.replace("<body>", "<body>\n" + _loader_markup, 1)
            _body_close = _index_html.rfind("</body>")
            _index_html = _index_html[:_body_close] + _loader_runtime + "\n" + _index_html[_body_close:]
            _index_path.write_text(_index_html, encoding="utf-8")
        elif 'id="barber-site-loader-runtime"' not in _index_html:
            raise RuntimeError("The startup loader markup exists without its runtime.")

    _logger.info("Applied adaptive studio rendering, startup loader, uncached bookings, and live dashboard refresh.")



_patch_barber_booking_assets()


def _patch_chair_instruction_copy_only():
    """Change only the non-interactive chair instruction and remove its subtitle."""
    import re as _chair_re
    from pathlib import Path as _ChairPath

    _static = _ChairPath("/tmp/lumiere-barber-runtime/static")
    _index = _static / "index.html"
    if _index.is_file():
        _html = _index.read_text(encoding="utf-8")
        _label_old = "<span>Reserve Your Chair</span>"
        _label_new = "<span>Tap the chair to book!</span>"
        if _label_old in _html:
            _html = _html.replace(_label_old, _label_new, 1)
        elif _label_new not in _html:
            raise RuntimeError("Could not safely locate the existing chair instruction label.")

        _html, _subtitle_count = _chair_re.subn(
            r'\s*<span class="hero-subhint">.*?</span>',
            "",
            _html,
            count=1,
            flags=_chair_re.S,
        )
        if _subtitle_count == 0 and 'class="hero-subhint"' in _html:
            raise RuntimeError("Could not safely remove the old chair subtitle.")
        _index.write_text(_html, encoding="utf-8")

    _i18n = _static / "js" / "i18n.js"
    if _i18n.is_file():
        _locale = _i18n.read_text(encoding="utf-8")
        _old_label_phrase = "  'Reserve Your Chair': ['Réservez votre fauteuil', 'احجز كرسيك'],"
        _new_label_phrase = "  'Tap the chair to book!': ['Touchez le fauteuil pour réserver !', 'اضغط على الكرسي للحجز!'],"
        if _old_label_phrase in _locale:
            _locale = _locale.replace(_old_label_phrase, _new_label_phrase, 1)
        elif _new_label_phrase not in _locale:
            raise RuntimeError("Could not safely update the chair instruction translations.")

        _old_subtitle_phrase = "  'Click the chair to open calendar': ['Cliquez sur le fauteuil pour ouvrir le calendrier', 'اضغط على الكرسي لفتح التقويم'],\n"
        if _old_subtitle_phrase in _locale:
            _locale = _locale.replace(_old_subtitle_phrase, "", 1)
        elif "'Click the chair to open calendar':" in _locale:
            raise RuntimeError("Could not safely remove the old chair subtitle translations.")
        _i18n.write_text(_locale, encoding="utf-8")

    _css_file = _static / "css" / "styles.css"
    if _css_file.is_file():
        _css = _css_file.read_text(encoding="utf-8")
        _css_marker = "/* Chair instruction copy-only visual treatment */"
        if _css_marker not in _css:
            _css += r"""

/* Chair instruction copy-only visual treatment */
#chair-cta-btn.chair-cta-pill {
  position: relative !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 10px 8px !important;
  border: 0 !important;
  border-radius: 0 !important;
  background: transparent !important;
  color: #f0d5aa !important;
  box-shadow: none !important;
  font-size: clamp(13px, 1.05vw, 15px) !important;
  font-weight: 600 !important;
  letter-spacing: .025em !important;
  line-height: 1.55 !important;
  text-align: center !important;
  text-shadow: 0 1px 12px rgba(212, 175, 122, .28) !important;
  cursor: default !important;
  pointer-events: none !important;
  user-select: none !important;
  -webkit-user-select: none !important;
  transform: none !important;
  transition: none !important;
  isolation: isolate;
}
#chair-cta-btn.chair-cta-pill::before {
  content: "";
  position: absolute;
  z-index: -1;
  pointer-events: none;
  inset: -70% -26%;
  border-radius: 50%;
  background: radial-gradient(
    ellipse at center,
    rgba(212, 175, 122, .25) 0%,
    rgba(212, 175, 122, .11) 38%,
    rgba(212, 175, 122, .035) 60%,
    transparent 76%
  );
  filter: blur(13px);
  opacity: .82;
  animation: chairInstructionGoldBreath 3.3s ease-in-out infinite;
}
#chair-cta-btn.chair-cta-pill .pulse-dot {
  display: none !important;
}
#chair-cta-btn.chair-cta-pill:hover,
#chair-cta-btn.chair-cta-pill.is-chair-hovered {
  border: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  transform: none !important;
}
@keyframes chairInstructionGoldBreath {
  0%, 100% { opacity: .58; transform: scale(.92); }
  50% { opacity: 1; transform: scale(1.08); }
}
@media (prefers-reduced-motion: reduce) {
  #chair-cta-btn.chair-cta-pill::before {
    animation: none !important;
    opacity: .82;
  }
}
"""
            _css_file.write_text(_css, encoding="utf-8")

    _studio_file = _static / "js" / "studio3d.js"
    if _studio_file.is_file():
        _studio = _studio_file.read_text(encoding="utf-8")
        _old_spin_duration = "spinDuration: 2.25,"
        _new_spin_duration = "spinDuration: 1.8,"
        if _old_spin_duration in _studio:
            _studio = _studio.replace(_old_spin_duration, _new_spin_duration, 1)
        elif _new_spin_duration not in _studio:
            raise RuntimeError("Could not safely locate the chair spin duration.")
        _old_camera_duration = "cameraDuration: 1.8,"
        _new_camera_duration = "cameraDuration: 1.4,"
        if _old_camera_duration in _studio:
            _studio = _studio.replace(_old_camera_duration, _new_camera_duration, 1)
        elif _new_camera_duration not in _studio:
            raise RuntimeError("Could not safely locate the chair camera duration.")
        _studio_file.write_text(_studio, encoding="utf-8")


_patch_chair_instruction_copy_only()

def _patch_persistent_mobile_booking_cta_visibility():
    from pathlib import Path as _CtaPath
    _css_path = _CtaPath("/tmp/lumiere-barber-runtime/static/css/styles.css")
    if not _css_path.is_file():
        return
    _css = _css_path.read_text(encoding="utf-8")
    _marker = "/* Keep the booking call-to-action visible and tappable on touch devices */"
    if _marker not in _css:
        _css += """

/* Keep the booking call-to-action visible and tappable on touch devices */
#chair-cta-btn.chair-cta-pill {
  display:inline-flex !important;
  opacity:1 !important;
  visibility:visible !important;
  pointer-events:auto !important;
  cursor:pointer !important;
}
#chair-cta-btn.chair-cta-pill[aria-hidden="true"] {
  display:inline-flex !important;
  opacity:1 !important;
  visibility:visible !important;
}
@media (hover:none), (pointer:coarse), (max-width:680px) {
  #chair-cta-btn.chair-cta-pill {
    display:inline-flex !important;
    opacity:1 !important;
    visibility:visible !important;
    pointer-events:auto !important;
    -webkit-tap-highlight-color:transparent;
  }
}
"""
        _css_path.write_text(_css, encoding="utf-8")


_patch_persistent_mobile_booking_cta_visibility()


def _patch_loader_brand_header_and_language_dropdown():
    """Visual-only site chrome updates; preserve all existing language and booking handlers."""
    import re as _brand_re
    from pathlib import Path as _BrandPath

    _static = _BrandPath("/tmp/lumiere-barber-runtime/static")
    _index_path = _static / "index.html"
    if _index_path.is_file():
        _html = _index_path.read_text(encoding="utf-8")

        _loader_old = '<div class="barber-loader-emblem" aria-hidden="true">B</div>'
        _loader_new = '<div class="barber-loader-emblem" aria-hidden="true"><img src="/client-icon-192.png?v=black-scissors-2" alt=""></div>'
        if _loader_old in _html:
            _html = _html.replace(_loader_old, _loader_new, 1)
        elif _loader_new not in _html:
            raise RuntimeError("Could not safely locate the existing global loading emblem.")

        _loader_word_old = '<div class="barber-loader-wordmark">BARBER HACEN</div>'
        _loader_word_new = '<div class="barber-loader-wordmark" lang="ar" dir="rtl">الحلاق حسان</div>'
        if _loader_word_old in _html:
            _html = _html.replace(_loader_word_old, _loader_word_new, 1)
        elif _loader_word_new not in _html:
            raise RuntimeError("Could not safely localize the loading screen wordmark.")

        _loader_caption_old = '<div class="barber-loader-caption">Preparing your studio</div>'
        _loader_caption_new = '<div class="barber-loader-caption" lang="ar" dir="rtl">جارٍ التجهيز...</div>'
        if _loader_caption_old in _html:
            _html = _html.replace(_loader_caption_old, _loader_caption_new, 1)
        elif _loader_caption_new not in _html:
            raise RuntimeError("Could not safely localize the loading screen caption.")

        _loader_aria_old = 'aria-label="Preparing Barber Hacen"'
        _loader_aria_new = 'aria-label="جارٍ تحميل موقع الحلاق حسان"'
        if _loader_aria_old in _html:
            _html = _html.replace(_loader_aria_old, _loader_aria_new, 1)
        elif _loader_aria_new not in _html:
            raise RuntimeError("Could not safely localize the loading screen accessibility label.")

        _brand_old = '<span class="brand-text"><span class="brand-name">Barber Hacen</span><span class="brand-name-ar" lang="ar" dir="rtl">الحلاق حسان</span></span>'
        _brand_new = '<span class="brand-text"><span class="brand-name-ar" lang="ar" dir="rtl">الحلاق حسان</span></span>'
        if _brand_old in _html:
            _html = _html.replace(_brand_old, _brand_new, 1)
        elif _brand_new not in _html:
            raise RuntimeError("Could not safely reduce the header wordmark to its Arabic one-line title.")
        _html = _html.replace(
            'aria-label="Barber Hacen — الحلاق حسان"',
            'aria-label="الحلاق حسان"',
            1,
        )

        _language_pattern = _brand_re.compile(
            r'<div class="language-switch" id="language-switch" role="group" aria-label="Select language">\s*(.*?)\s*</div>',
            _brand_re.S,
        )
        _language_new = (
            '<details class="language-switch language-dropdown" id="language-switch">'
            '<summary aria-label="تغيير اللغة"><span class="language-current-label" aria-hidden="true"></span></summary>'
            '<div class="language-dropdown-menu">\\1</div></details>'
        )
        if 'class="language-switch language-dropdown"' not in _html:
            _html, _language_count = _language_pattern.subn(_language_new, _html, count=1)
            if _language_count != 1:
                raise RuntimeError("Could not safely convert the existing language choices into a dropdown.")

        if 'rel="preload" as="image" href="/client-icon-192.png?v=black-scissors-2"' not in _html:
            _preload = '<link rel="preload" as="image" href="/client-icon-192.png?v=black-scissors-2">'
            if "</head>" not in _html:
                raise RuntimeError("Could not safely preload the existing white-scissors app icon.")
            _html = _html.replace("</head>", _preload + "\\n</head>", 1)

        _index_path.write_text(_html, encoding="utf-8")

    _app_path = _static / "js" / "app.js"
    if _app_path.is_file():
        _app = _app_path.read_text(encoding="utf-8")
        _move_old = "  els.topbarActions.innerHTML = html;"
        _move_new = """  const languageSwitch = document.getElementById('language-switch');
  els.topbarActions.innerHTML = html;
  if (languageSwitch) els.topbarActions.appendChild(languageSwitch);"""
        if _move_old in _app:
            _app = _app.replace(_move_old, _move_new, 1)
        elif _move_new not in _app:
            raise RuntimeError("Could not safely place the language dropdown beside the header actions.")
        _app_path.write_text(_app, encoding="utf-8")

    _css_path = _static / "css" / "styles.css"
    if _css_path.is_file():
        _css = _css_path.read_text(encoding="utf-8")
        _css_marker = "/* Scissors branding, Arabic loader and inline header language dropdown */"
        if _css_marker not in _css:
            _css += r"""

/* Scissors branding, Arabic loader and inline header language dropdown */

/* Exact client-app scissors icon, kept white in the loader. */
#barber-site-loader .barber-loader-emblem {
  width: 76px;
  height: 76px;
  padding: 0;
  overflow: hidden;
  border: 0;
  border-radius: 17px;
  background: #050608;
  box-shadow: 0 0 0 7px rgba(212, 175, 122, .055), 0 0 38px rgba(212, 175, 122, .18);
  animation: barber-loader-breathe 1.9s ease-in-out infinite;
}
#barber-site-loader .barber-loader-emblem img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: inherit;
  filter: none;
}
#barber-site-loader .barber-loader-wordmark {
  font-family: 'Alexandria', 'Noto Sans Arabic', Tahoma, Arial, sans-serif;
  font-size: 14px;
  letter-spacing: 0;
  text-indent: 0;
  direction: rtl;
}
#barber-site-loader .barber-loader-caption {
  font-family: 'Alexandria', 'Noto Sans Arabic', Tahoma, Arial, sans-serif;
  direction: rtl;
  letter-spacing: 0;
  font-size: 12px;
}

/* Reuse the app icon's scissors silhouette for the header, tinted warm gold. */
.brand-emblem {
  width: 30px !important;
  height: 30px !important;
  flex: 0 0 30px;
  overflow: hidden;
  border: 0 !important;
  border-radius: 8px !important;
  background: #050608;
  color: #d4af7a;
  box-shadow: 0 0 16px rgba(212, 175, 122, .12);
}
#brand-emblem-icon svg { display: none !important; }
#brand-emblem-icon::before {
  content: "";
  display: block;
  width: 100%;
  height: 100%;
  border-radius: inherit;
  background: center / cover no-repeat url('/client-icon-192.png?v=black-scissors-2');
  filter: sepia(1) saturate(4.5) hue-rotate(4deg) brightness(1.1);
}
.brand-text {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  letter-spacing: 0 !important;
  text-transform: none;
}
.brand-name-ar {
  display: block;
  white-space: nowrap;
  direction: rtl;
  font-family: 'Alexandria', 'Noto Sans Arabic', Tahoma, Arial, sans-serif;
  font-size: 14px;
  line-height: 1.5;
  font-weight: 700;
  letter-spacing: 0 !important;
}
@media (max-width: 480px) {
  .brand-name-ar { font-size: 12px; }
  .brand-mark { gap: 8px; padding: 7px 11px 7px 9px; }
}

/* Native details/summary dropdown, positioned inline with Login and other actions. */
.language-switch.language-dropdown {
  position: relative !important;
  top: auto !important;
  right: auto !important;
  bottom: auto !important;
  left: auto !important;
  z-index: 40 !important;
  display: block !important;
  flex: 0 0 auto;
  width: auto;
  margin: 0;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
  -webkit-backdrop-filter: none;
  backdrop-filter: none;
}
.language-dropdown > summary {
  list-style: none;
  display: inline-flex;
  min-width: 54px;
  height: 38px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 0 11px;
  border: 1px solid rgba(212, 175, 122, .3);
  border-radius: 999px;
  color: #ead3af;
  background: rgba(16, 19, 27, .78);
  box-shadow: 0 6px 20px rgba(0, 0, 0, .22);
  cursor: pointer;
  font: 600 .72rem/1 'Alexandria', 'Noto Sans Arabic', Tahoma, Arial, sans-serif;
  white-space: nowrap;
  -webkit-tap-highlight-color: transparent;
}
.language-dropdown > summary::-webkit-details-marker { display: none; }
.language-dropdown > summary::after {
  content: "⌄";
  color: rgba(233, 207, 168, .82);
  font: 600 13px/1 Arial, sans-serif;
  transform: translateY(-1px);
}
.language-current-label::before { content: "عربي"; }
body.locale-fr .language-current-label::before { content: "FR"; }
html[lang="en"] .language-current-label::before { content: "EN"; }
.language-dropdown-menu {
  position: absolute;
  top: calc(100% + 8px);
  inset-inline-end: 0;
  z-index: 50;
  display: grid;
  min-width: 126px;
  gap: 3px;
  padding: 6px;
  border: 1px solid rgba(212, 175, 122, .26);
  border-radius: 14px;
  background: rgba(10, 12, 17, .96);
  box-shadow: 0 14px 36px rgba(0, 0, 0, .42), 0 0 22px rgba(212, 175, 122, .07);
  -webkit-backdrop-filter: blur(16px);
  backdrop-filter: blur(16px);
}
.language-dropdown-menu button {
  display: flex !important;
  width: 100%;
  min-width: 0 !important;
  height: 36px !important;
  align-items: center;
  justify-content: flex-start;
  padding: 0 10px !important;
  border: 0 !important;
  border-radius: 9px !important;
  color: rgba(238, 232, 222, .78) !important;
  background: transparent !important;
  text-align: start;
  font: 500 .76rem/1.4 'Alexandria', 'Noto Sans Arabic', Tahoma, Arial, sans-serif;
  cursor: pointer;
}
.language-dropdown-menu button.active {
  color: #f1d39f !important;
  background: rgba(212, 175, 122, .16) !important;
}
.language-dropdown-menu button:focus-visible,
.language-dropdown > summary:focus-visible {
  outline: 2px solid #d4af7a;
  outline-offset: 3px;
}
@media (max-width: 480px) {
  .language-dropdown > summary { min-width: 48px; height: 36px; padding: 0 9px; }
  .language-dropdown-menu { min-width: 116px; }
}
"""
            _css_path.write_text(_css, encoding="utf-8")


_patch_loader_brand_header_and_language_dropdown()


def _patch_barber_booking_visit_details():
    """Add visit type and home address to barber booking cards only."""
    import logging as _visit_patch_logging

    _logger = _visit_patch_logging.getLogger("barber.booking-visit-ui")
    _runtime_root = Path("/tmp/lumiere-barber-runtime")
    _app_js_path = _runtime_root / "static" / "js" / "app.js"
    _css_path = _runtime_root / "static" / "css" / "styles.css"

    if not _app_js_path.is_file():
        _logger.warning("Could not locate the barber dashboard script for visit details.")
        return

    _js = _app_js_path.read_text(encoding="utf-8")
    try:
        _start = _js.index("function buildBarberBookingsHtml()")
        _end = _js.index("\nfunction bindBarberBookingsEvents()", _start)
    except ValueError:
        _logger.warning("Could not locate the barber booking-card renderer.")
        return

    _section = _js[_start:_end]
    _status_vars = """      const statusLabel = {
        confirmed: 'Confirmed',
        cancelled_by_barber: 'Cancelled by Barber',
        cancelled_by_client: 'Cancelled by Client',
        completed: 'Completed',
      }[b.status] || b.status;"""
    _status_vars_new = _status_vars + """
      const isHomeVisit = String(b.visit_type || 'salon').trim().toLowerCase() === 'domicile';
      const visitAddress = String(b.visit_address || '').trim();"""

    _old_badge = """            <span class="status-badge ${escapeHtml(b.status)}">${escapeHtml(statusLabel)}</span>""".replace("$", chr(36))
    _new_badge = """            <div class="booking-badges">
              <span class="booking-visit-badge ${isHomeVisit ? 'home-visit' : 'at-salon'}">
                <span class="booking-visit-icon" aria-hidden="true">${isHomeVisit ? '⌂' : '✂'}</span>
                <span>${isHomeVisit ? 'Home visit' : 'At salon'}</span>
              </span>
              <span class="status-badge ${escapeHtml(b.status)}">${escapeHtml(statusLabel)}</span>
            </div>""".replace("$", chr(36))

    _old_meta = """          <div class="barber-client-meta">
            <strong class="barber-client-name">${escapeHtml(b.client_name || 'Client')}</strong>
            <span class="phone-highlight">${escapeHtml(b.client_phone)}</span>
            ${b.client_email ? `<span>${escapeHtml(b.client_email)}</span>` : ''}
          </div>

          <div class="booking-services-chips">${chips}</div>""".replace("$", chr(36)).replace("`", chr(96))
    _new_meta = """          <div class="barber-client-meta">
            <strong class="barber-client-name">${escapeHtml(b.client_name || 'Client')}</strong>
            <span class="phone-highlight">${escapeHtml(b.client_phone)}</span>
            ${b.client_email ? `<span>${escapeHtml(b.client_email)}</span>` : ''}
          </div>

          ${isHomeVisit ? `
            <div class="booking-location-card">
              <span class="booking-location-icon" aria-hidden="true">⌖</span>
              <div class="booking-location-copy">
                <span class="booking-location-label">Client address</span>
                <span class="booking-location-value">${escapeHtml(visitAddress || 'No address provided')}</span>
              </div>
            </div>
          ` : ''}

          <div class="booking-services-chips">${chips}</div>""".replace("$", chr(36)).replace("`", chr(96))

    if "const isHomeVisit = String(b.visit_type || 'salon')" not in _section:
        if _section.count(_status_vars) != 1:
            _logger.warning("Could not safely locate the booking status data in the card renderer.")
            return
        _section = _section.replace(_status_vars, _status_vars_new, 1)

    if "booking-badges" not in _section:
        if _old_badge not in _section:
            _logger.warning("Could not safely locate the booking status badge.")
            return
        _section = _section.replace(_old_badge, _new_badge, 1)

    if _old_meta in _section:
        _section = _section.replace(_old_meta, _new_meta, 1)
    elif "booking-location-card" not in _section:
        _logger.warning("Could not safely locate the booking contact-details section.")
        return

    _js = _js[:_start] + _section + _js[_end:]
    _app_js_path.write_text(_js, encoding="utf-8")

    _style_marker = "/* Barber visit type and location details */"
    if _css_path.is_file():
        _css = _css_path.read_text(encoding="utf-8")
        if _style_marker not in _css:
            _css += """

/* Barber visit type and location details */
.booking-badges {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  margin-left: auto;
}
.booking-visit-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  font-size: 0.72rem;
  font-weight: 700;
  line-height: 1.35;
  white-space: nowrap;
}
.booking-visit-badge.home-visit {
  color: #f0c27f;
  background: rgba(229, 174, 102, 0.14);
  border: 1px solid rgba(229, 174, 102, 0.32);
}
.booking-visit-badge.at-salon {
  color: #9bd8c6;
  background: rgba(104, 174, 154, 0.13);
  border: 1px solid rgba(104, 174, 154, 0.28);
}
.booking-visit-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  font-size: 0.9rem;
  line-height: 1;
}
.booking-location-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid rgba(229, 188, 115, 0.18);
  border-left: 2px solid var(--gold);
  border-radius: 11px;
  background: rgba(229, 188, 115, 0.07);
}
.booking-location-icon {
  display: inline-flex;
  flex: 0 0 26px;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 8px;
  color: var(--gold);
  background: rgba(229, 188, 115, 0.12);
  font-size: 1.05rem;
}
.booking-location-copy {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.booking-location-label {
  color: var(--gold);
  font-size: 0.66rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
}
.booking-location-value {
  color: var(--text-primary);
  font-size: 0.84rem;
  line-height: 1.45;
  overflow-wrap: anywhere;
}
@media (max-width: 600px) {
  .booking-badges {
    width: 100%;
    justify-content: flex-start;
    margin-left: 0;
  }
  .booking-location-card {
    padding: 9px 10px;
  }
}
"""
            _css_path.write_text(_css, encoding="utf-8")
    _logger.info("Added home-visit/salon badges and client addresses to barber booking cards.")


_patch_barber_booking_visit_details()



def _patch_booking_sheet_open_latency():
    """Warm reservation availability in parallel so the booking sheet opens promptly after the chair sequence."""
    import logging as _sheet_latency_logging

    _logger = _sheet_latency_logging.getLogger("barber.booking-sheet-latency")
    _app_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
    if not _app_js_path.is_file():
        _logger.warning("Could not locate the customer booking script for availability preloading.")
        return

    _js = _app_js_path.read_text(encoding="utf-8")

    _helper_marker = "const RESERVATION_AVAILABILITY_CACHE_TTL = 30000;"
    _helper = r"""const RESERVATION_AVAILABILITY_CACHE_TTL = 30000;
let reservationAvailabilityCache = null;
let reservationAvailabilityFetchedAt = 0;
let reservationAvailabilityPromise = null;

// Warm all public booking settings together while the visitor is viewing the
// chair. This does not alter the chair animation or its completion callback.
function getReservationAvailability() {
  const cacheIsFresh = reservationAvailabilityCache &&
    Date.now() - reservationAvailabilityFetchedAt < RESERVATION_AVAILABILITY_CACHE_TTL;
  if (cacheIsFresh) return Promise.resolve(reservationAvailabilityCache);

  if (!reservationAvailabilityPromise) {
    reservationAvailabilityPromise = Promise.all([
      api.getReservationStatus(),
      api.getReservationModes(),
      api.getMunicipalitySettings(),
    ]).then(([reservationStatus, visitModes, municipalityResponse]) => {
      const availability = { reservationStatus, visitModes, municipalityResponse };
      reservationAvailabilityCache = availability;
      reservationAvailabilityFetchedAt = Date.now();
      return availability;
    }).finally(() => {
      reservationAvailabilityPromise = null;
    });
  }

  return reservationAvailabilityPromise;
}"""

    if _helper_marker not in _js:
        _open_marker = "async function openBookingSheet() {"
        if _js.count(_open_marker) != 1:
            raise RuntimeError("Could not safely locate the booking-sheet open function.")
        _js = _js.replace(_open_marker, _helper + "\n\n" + _open_marker, 1)

    _availability_old = """  try {
    const reservationStatus = await api.getReservationStatus();
    if (reservationStatus.enabled === false) {
      showReservationsPausedNotice();
      return;
    }
    const visitModes = await api.getReservationModes();
    state.reservationModes = {
      salonEnabled: visitModes.salon_enabled !== false,
      homeEnabled: visitModes.home_enabled !== false,
    };
    const municipalityResponse = await api.getMunicipalitySettings();
    state.municipalitySettings = Object.fromEntries(
      (municipalityResponse.municipalities || []).map((item) => [item.value, {
        enabled: item.enabled !== false,
        fee: Number(item.fee || 0),
      }])
    );
    const currentMunicipality = state.municipalitySettings[state.visitMunicipality];
    if (currentMunicipality && currentMunicipality.enabled === false) {
      state.visitMunicipality = '';
      state.visitMunicipalityLabel = '';
    }
  } catch (error) {
    console.warn("Could not read reservation availability; booking API will perform the final check.", error);
  }"""

    _availability_new = """  try {
    const { reservationStatus, visitModes, municipalityResponse } = await getReservationAvailability();
    if (reservationStatus.enabled === false) {
      showReservationsPausedNotice();
      return;
    }
    state.reservationModes = {
      salonEnabled: visitModes.salon_enabled !== false,
      homeEnabled: visitModes.home_enabled !== false,
    };
    state.municipalitySettings = Object.fromEntries(
      (municipalityResponse.municipalities || []).map((item) => [item.value, {
        enabled: item.enabled !== false,
        fee: Number(item.fee || 0),
      }])
    );
    const currentMunicipality = state.municipalitySettings[state.visitMunicipality];
    if (currentMunicipality && currentMunicipality.enabled === false) {
      state.visitMunicipality = '';
      state.visitMunicipalityLabel = '';
    }
  } catch (error) {
    console.warn("Could not read reservation availability; booking API will perform the final check.", error);
  }"""

    if _availability_old in _js:
        _js = _js.replace(_availability_old, _availability_new, 1)
    elif _availability_new not in _js:
        raise RuntimeError("Could not safely replace the sequential booking-availability requests.")

    _init_old = "  initI18n();"
    _init_new = """  initI18n();
  // Start availability checks while the visitor views the chair, so they are
  // usually complete before the chair's existing animation finishes.
  void getReservationAvailability().catch((error) => {
    console.warn("Reservation availability preloading failed; it will retry when booking opens.", error);
  });"""
    if "void getReservationAvailability().catch" not in _js:
        if _js.count(_init_old) != 1:
            raise RuntimeError("Could not safely start the booking availability preloader.")
        _js = _js.replace(_init_old, _init_new, 1)

    _app_js_path.write_text(_js, encoding="utf-8")
    _logger.info("Preloaded reservation availability in parallel for faster booking-sheet opening.")


# Booking-sheet latency patch is invoked after all frontend runtime patches.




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
    if user.get("role") not in {"barber", "admin"}:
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


def _barber_vapid_key_pair_matches(public_key, private_key):
    """Validate that the configured public and private VAPID keys belong together."""
    try:
        from cryptography.hazmat.primitives import serialization as _vapid_serialization
        from cryptography.hazmat.primitives.asymmetric import ec as _vapid_ec
        from cryptography.hazmat.primitives.serialization import Encoding as _VapidEncoding
        from cryptography.hazmat.primitives.serialization import PublicFormat as _VapidPublicFormat

        private_object = _vapid_serialization.load_pem_private_key(
            private_key.encode("utf-8"), password=None
        )
        if not isinstance(private_object, _vapid_ec.EllipticCurvePrivateKey):
            _barber_push_logger.error("VAPID private key is not an EC private key.")
            return False
        if not isinstance(private_object.curve, _vapid_ec.SECP256R1):
            _barber_push_logger.error("VAPID private key is not on the P-256 curve.")
            return False
        derived_public = private_object.public_key().public_bytes(
            _VapidEncoding.X962, _VapidPublicFormat.UncompressedPoint
        )
        padded_public = public_key + "=" * ((4 - len(public_key) % 4) % 4)
        configured_public = base64.urlsafe_b64decode(padded_public.encode("ascii"))
        matches = derived_public == configured_public
        if not matches:
            _barber_push_logger.error("VAPID public and private keys do not form a matching pair.")
        return matches
    except Exception:
        _barber_push_logger.exception("Could not validate the configured VAPID key pair.")
        return False


async def _send_barber_push(payload):
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    private_key = private_key.replace("\\n", "\n")
    if not public_key or not private_key:
        _barber_push_logger.error("Push delivery is not configured: missing VAPID environment.")
        return {"sent": 0, "total": 0, "configured": False}
    if not _barber_vapid_key_pair_matches(public_key, private_key):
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
        _barber_push_logger.warning("Barber push is configured but has no saved phone subscriptions.")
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

    _barber_push_logger.info(
        "Barber push delivery summary: sent=%s total=%s",
        sent, len(subscriptions),
    )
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




import asyncio as _client_push_asyncio
import urllib.request as _client_push_urllib
import urllib.error as _client_push_urllib_error
from datetime import datetime as _client_push_datetime, timedelta as _client_push_timedelta
from zoneinfo import ZoneInfo as _client_push_zoneinfo
import threading as _client_push_threading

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


_CLIENT_PUSH_SCHEMA_LOCK = _client_push_threading.Lock()
_CLIENT_PUSH_SCHEMA_READY = False


def _ensure_client_push_schema():
    """Create notification tables once per warm process, retrying if setup fails."""
    global _CLIENT_PUSH_SCHEMA_READY
    if _CLIENT_PUSH_SCHEMA_READY:
        return
    with _CLIENT_PUSH_SCHEMA_LOCK:
        if _CLIENT_PUSH_SCHEMA_READY:
            return
        _ensure_client_push_schema_once()
        _CLIENT_PUSH_SCHEMA_READY = True


def _ensure_client_push_schema_once():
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
    try:
        with _barber_push_db.get_connection() as conn:
            pending_rows = conn.execute("""
                SELECT b.id, b.client_id, b.booking_date, b.booking_time, b.status
                FROM client_push_confirmation_events e
                JOIN bookings b ON b.id = e.booking_id
                WHERE e.status = 'pending' AND b.client_id = ? AND b.status = 'confirmed'
                ORDER BY e.due_at ASC
                LIMIT 20
            """, (user["id"],)).fetchall()
            pending_bookings = [dict(row) for row in pending_rows]
        for pending_booking in pending_bookings:
            await _send_client_booking_thank_you_now(pending_booking)
    except Exception:
        _barber_push_logger.exception(
            "Client push subscription saved, but queued thank-you notifications could not be retried."
        )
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


@app.post("/api/push/test")
async def _client_push_test(request: _BarberRequest):
    user = _require_client_for_push(request)
    result = await _send_client_push_to_user(
        user["id"],
        {
            "title": "BarberDZ · Notifications enabled",
            "body": "Your phone is ready to receive booking confirmations and reminders.",
            "url": "/",
            "tag": "barberdz-client-push-test",
            "event": "push_test",
        },
    )
    if not result["configured"]:
        return _BarberJSONResponse(
            {"ok": False, "error": "Push delivery is not configured on the server."},
            status_code=503,
        )
    if result["sent"] < 1:
        return _BarberJSONResponse(
            {"ok": False, "error": "No active phone subscription could receive the test notification. Please enable reminders again."},
            status_code=409,
        )
    return {"ok": True, "sent": result["sent"]}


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
    try:
        from pywebpush import webpush_async, WebPushException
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
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        if status is not None:
            _barber_push_logger.warning(
                "Client push provider rejected a notification (status %s).", status
            )
        else:
            _barber_push_logger.exception("A client reservation push could not be delivered.")
        return False, status in (404, 410)


async def _send_client_push_to_user(user_id, payload):
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    private_key = private_key.replace("\\n", "\n")
    if not public_key or not private_key:
        _barber_push_logger.error("Client push delivery is not configured: missing VAPID environment.")
        return {"configured": False, "sent": 0, "total": 0}
    if not _barber_vapid_key_pair_matches(public_key, private_key):
        return {"configured": False, "sent": 0, "total": 0}

    try:
        _ensure_client_push_schema()
        with _barber_push_db.get_connection() as conn:
            rows = conn.execute(
                "SELECT id, subscription_json FROM client_push_subscriptions WHERE user_id = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
        subscriptions = [dict(row) for row in rows]
    except Exception:
        _barber_push_logger.exception("Could not load client push subscriptions.")
        return {"configured": True, "sent": 0, "total": 0}

    if not subscriptions:
        _barber_push_logger.warning(
            "Client push is configured but user_id=%s has no saved phone subscriptions.", user_id
        )
        return {"configured": True, "sent": 0, "total": 0}

    sent = 0
    private_key_path = None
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

        for row in subscriptions:
            try:
                subscription = _barber_json.loads(row["subscription_json"])
            except Exception:
                _barber_push_logger.warning(
                    "A client push subscription row could not be parsed (id=%s).", row["id"]
                )
                continue
            ok, is_expired = await _client_push_send_subscription(subscription, payload, private_key_path)
            if ok:
                sent += 1
            if is_expired:
                with _barber_push_db.get_connection() as conn:
                    conn.execute("DELETE FROM client_push_subscriptions WHERE id = ?", (row["id"],))
    except Exception:
        _barber_push_logger.exception("Client push test delivery failed before completing.")
    finally:
        if private_key_path:
            try:
                _barber_os.unlink(private_key_path)
            except Exception:
                pass

    _barber_push_logger.info(
        "Client push delivery summary: user_id=%s sent=%s total=%s",
        user_id, sent, len(subscriptions),
    )
    return {"configured": True, "sent": sent, "total": len(subscriptions)}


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


async def _send_client_booking_thank_you_now(booking):
    if not isinstance(booking, dict) or str(booking.get("status", "")).lower() != "confirmed":
        return {"sent": 0, "total": 0, "configured": True}
    booking_id = booking.get("id")
    client_id = booking.get("client_id")
    if not booking_id:
        _barber_push_logger.warning("Immediate thank-you push skipped: booking id missing.")
        return {"sent": 0, "total": 0, "configured": True}

    _ensure_client_push_schema()
    if not client_id:
        with _barber_push_db.get_connection() as conn:
            saved_booking = conn.execute(
                "SELECT client_id, booking_date, booking_time, status FROM bookings WHERE id = ?",
                (booking_id,),
            ).fetchone()
        if saved_booking:
            saved_booking = dict(saved_booking)
            client_id = saved_booking.get("client_id")
            booking = dict(booking, **saved_booking)
    if not client_id:
        _barber_push_logger.warning("Immediate thank-you push skipped: client id missing for booking_id=%s.", booking_id)
        return {"sent": 0, "total": 0, "configured": True}

    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    private_key = private_key.replace("\\n", "\n")
    if not public_key or not private_key:
        _barber_push_logger.error("Immediate thank-you push is not configured: missing VAPID environment.")
        return {"sent": 0, "total": 0, "configured": False}
    if not _barber_vapid_key_pair_matches(public_key, private_key):
        return {"sent": 0, "total": 0, "configured": False}

    with _barber_push_db.get_connection() as conn:
        rows = conn.execute(
            "SELECT id, subscription_json, locale FROM client_push_subscriptions WHERE user_id = ? ORDER BY id ASC",
            (client_id,),
        ).fetchall()
        subscriptions = [dict(row) for row in rows]
    if not subscriptions:
        _barber_push_logger.warning(
            "Immediate thank-you push has no saved client subscription: booking_id=%s client_id=%s",
            booking_id, client_id,
        )
        return {"sent": 0, "total": 0, "configured": True}

    sent = 0
    private_key_path = None
    now_iso = _client_push_datetime.now(
        tz=_client_push_zoneinfo("Africa/Algiers")
    ).isoformat(timespec="seconds")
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

        for row in subscriptions:
            try:
                subscription = _barber_json.loads(row["subscription_json"])
            except Exception:
                continue
            locale = _client_push_locale(row.get("locale", "ar"))
            appointment_label = _client_push_appointment_label(
                booking.get("booking_date"), booking.get("booking_time"), locale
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
                sent += 1
            if is_expired:
                with _barber_push_db.get_connection() as conn:
                    conn.execute("DELETE FROM client_push_subscriptions WHERE id = ?", (row["id"],))
    except Exception:
        _barber_push_logger.exception("Immediate booking thank-you push failed: booking_id=%s", booking_id)
    finally:
        if private_key_path:
            try:
                _barber_os.unlink(private_key_path)
            except Exception:
                pass

    if sent:
        with _barber_push_db.get_connection() as conn:
            conn.execute(
                "UPDATE client_push_confirmation_events SET status = 'sent', sent_at = ?, claimed_at = NULL WHERE booking_id = ?",
                (now_iso, booking_id),
            )
    _barber_push_logger.info(
        "Immediate booking thank-you push result: booking_id=%s sent=%s total=%s",
        booking_id, sent, len(subscriptions),
    )
    return {"sent": sent, "total": len(subscriptions), "configured": True}


async def _dispatch_client_booking_reminders():
    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    if not public_key or not private_key:
        return {"ok": False, "error": "Push delivery is not configured.", "sent": 0}
    if not _barber_vapid_key_pair_matches(public_key, private_key):
        return {"ok": False, "error": "The configured push keys do not match.", "sent": 0}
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
    icon: payload.icon || "/client-icon-192.png?v=black-scissors-2",
    badge: payload.badge || payload.icon || "/client-icon-192.png?v=black-scissors-2",
    tag: payload.tag || ("barberdz-" + Date.now()),
    renotify: payload.renotify === true,
    requireInteraction: payload.requireInteraction === true,
    vibrate: Array.isArray(payload.vibrate) ? payload.vibrate : undefined,
    data: { url: payload.url || "/", bookingId: payload.booking_id || null }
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
            "background_color": "#000000",
            "theme_color": "#000000",
            "icons": [
                {"src": "/client-icon-192.png?v=black-scissors-2", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                {"src": "/client-icon-512.png?v=black-scissors-2", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            ],
        },
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


_CLIENT_PWA_ICON_192 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAAAAAB3tzPbAAAPuklEQVR42u1df3BU13X+7g8JBAaxIMDIFDe2AWMwCQkCXJpxMSZ0UpI4Hdclk6kNxAqZeDzVjN3OtNOJ5E4znQmTKk07LVkHxZ5pg6nd2pk4HYwCTcfYKItjbAEhYOPYUAQIJITAktj37v36x65W761Wu29330rLzJ6/POLtvfc7555zvnPvec9ARSpSkYpUpCIVqUhFKlKRilSkIhWpSEUqkhQpynNZN7tagz4o5ENSlJ8NNDbNCAZL2hkvsOx2kXb/8gtXVTALYHL8R1DlteOq0MhVUEGN9ff8l7LyGaGwjR2BVySxdIh7I+WDQEi0ko9DBw+j+13GygaBUIjSXKwLHlk0HuVA2SAQClEO8vmgHgBAiNmXGC8TBEIhyrixD4jgAKAQpeuUBQKhEKVjeEznE9iVWGUMywGBkIjSocOngrswAEjZQZcOY7UTi0BI/IBxWvbPQ16pVeNpOqTDY3n+MHT5R8ZJl6/mqUiBeddoad037lk8caxCYP7vrj1tLQ035RGDkm7873ToOuuwrG7ibCDvQvVhawxP1eRLLxU+T0NrL/0+qiZu/yjc9RYNHe7Iz4UBCFHzPg0tna/n/dsQGfSqHrqkdZbmH0s0WuiQxrJxomxQhYZeuqTLAwXEQok7P7aWtC4bocTE6L+XLkmXXylkF0j8jC5Ja9gyEVWyxrZ+GpKWF24ppELU+CpdkrQuo+Nvgyo0koYkHT6bbwxNBuFbumhJknFGIcY1IwuFRrqGJGlMQ0EAoPFdOmRCCVE9npxCSDTRJLTnMiYLm1pi6Y3EGKTDg+PI64RClG5ybpeNhQZyiV9aN4UgFinMkAXMqxBlPDmxtdfmFkoFNBo5DGAcEUggOrx3SYc/LnhaIeq6rR0Z6e0V45GUJSJ7R9ZPY9YVrjeF5z1DuextKD0ChUjMu36+pwuP4Eo8kAjF44dAIRJL7X+SDluKmVLoY14Ehr1rS4tAYaFX/7R24M5iop/GU97haOg0lhKBRkPPSNwg6fKnRUVvgXn9tF4EJSWnw/TTq7FNxYU+iVf9I5aSnKbo58hs7JpWXD2osMnrBCUlpyn66XXh7xa5Y5OFWZoNSkJOR+inZ65CSrF0tTT73LhU5NRLP0dc2O4vmoBJLIy7aQBKQE699NOrqceKj3lS/i9v2FEIwiWnPvrpWX//7OIv66RY1kG6oxCESe189NPja11fDkNLArrFoWNLh8BPP1MTcHd9OFaWwOqOUQEiPHKaRj+H1X9uM8LSkNDQzU76HC57G8JIymn0Mzk2d9eHGasVsPpXNGY0Ah3K+uNp0Z+XNyNcziU0pn2faYoy7N1Y7DQaK95OG9Yl9y4KP1UqYOPJNCMYskhyqkfRN+uw70mUgvIKjdp0Ixi3OHI6ev0J9cvSHIAkjWBDI6caa3t90a106h/TCNawtVByqtHo+NZfUvWnjPDIOV/ST5DTQuasQiOt8anfaUGpi26hUb/bb4Q4owV0hiTop/Wpv2N1adWfMsJmvxEc7pqWLwIh0eJzJ4dOix6fyyChUL/bx+/yJ0bp9NMYdqzGeJ1dQgObL3v5XTxPBFL46adDNmvo8buDEAqL9nqN4DA2MzgCCR31nR7y5MbxU3/KCE/2eYzg8lRgYiQROehZv0N+v3Y81T9cqWHRXg/JDk5O/fTTToT6MxohKDn1r3+C1D9ihINM3YEEI6c++mldnpsg9Q+vpspTbgYhpz76ligb9US2wyTLTTcoOfWuP9yysZhysyVVbuYip176GXrZWEy52TFc6WQnpx76aR2e24yJ6yMZVfMP87ts5NRDP11yT1moP0O5ORY59dDPUtctRVY6mcmph34m65by6o/3lpuZyOkI/bRuual/tBFGyKlUCX8YoZ/jUDYWY4RkpeMwNhNaJJYpFPQw/bQOnaYyVP+octPlqQYAuG3duiUAhunnuJWNxZebLnu+MG3lT66Szpubq7cdppOs2vVEp96g5aYhTw8wEVtPkIY0HNeysZhy8xwdS2tI13Vd17V0DekwPr5lYzFGSFQ6JtHqYmkSdctaCIWbQTTwZD8taXlq26b9if+awLqlACMILDhsjbXXFwPiGI21lz9boteiSjIoJWbUQVjxy5OTa+RuWHDyfFRZ3Cyi8Ik+WlrbNR3APrq05MMT2UWer1Ujh+mSNHx56bxv05I0ZjzavUJbfyxZNlq610dK/psEgfQem7gjx3eGvQ24CcKolLO8t6bWeu8EbwIEQqHde2xrfE2D3bPL/bXs5Gtf3ntM3xVSLFLeCIRG1H9x8L0t3mN4l7EaUc7pWKPVf+x/SOJ73r+4fFGp8kWg8DDj1ndpIKv8eyrO1vINplLc2Wus/+JJpntFnA+XbShS+LnHAYY9NvE6qqfztHuukGXqAC2+VvHOZMQRCs/5/mFfeZpAYYNH/4a99w6vU8opMd99Wks5uoEUsy+M3Ltb4826EpHDnpTgcn0Z2kDjRZ+WfexZ4RMe9zb2/chEZgMhtVZSSqU9p9AaTb6Lx1Y/+9d42OcGL3k2kVBaSymV1uOSIaT2p16RVPEKd+Ti3bAjPV1ptPoAPpFEILQvIuWf5fJ8XpLQC1cvWBax8qMzxw6fBZQlhJz85nI7vBTaoeUfSJtOkt76lFGpJwbXdkoLIQ0wc8XqumUQzls9bx4fAJQpKdXE8h1Hh1KavPr60/MBDY02nwNsHe2kEsuve23UOVUJBUz7s5cvjGS5D3ZtUCU8eVTAmteGSLL7UPvP2zsvk+SVtnpobPXt8LZMYVL5HnLYBo3qv/mIJK9+0N7efuD8DZJ85yslO7xTqG8bJIdef7ohAgCq7oEdR0me/xZu9yn39NSMO1njP3wI/gRf7ST54a4vL5gCADPu2fJyL8l9q0v1fsLGc+TAruWJLZ0wtN7wGsn/6RiJ8tZ112Tm/ELNPO3JFLbrP0l2bp2eyHWJ8eY3nydvNJXi40AKjSR/vAwQOqEgIZQGsOEQSS+Faxorz0qscf0t6me3VgNKJceTWgJz/naQjCLsDxEIjWay73Gk6UYoiUmtHg7t8sWxeYI/WcS5dz7SbiqFBtaeJPdEQnZljSayZxW0zHS29/VU85WxF2Zn4Zoa+1IIHEYzhXGhMTNGvhTuHaxCI21PxnYaWb0O2J683rOGG7LFECnmXki6i8MosPK2DGg1IjEyGmYsklhj2ZPxXKoKLdwBfCNR+Tr2r7MTTYX11xNP8llg68D+TCfWCpEY2RQeAiGnnbbOfZmWprHFOtwze/hTLC/k7lb5Jh3S5X8BLTTcmWmZEpHTxlkR2gGGwj+TTZn2j8Kqj61xeGQVXqFr2DkzZwTXeI7G2A9vqXuRxrrcnjnprYnz7eqQ0oHE4jjbM80jMaebhnTY97nqbpru5bnNLuTUw9bhfQt+xThpHT6Y6TcazeRjIW0iKV/j4KIM9hSipiNBgVzykS8ZRoNUWhp/Srbe3ZsIR8ZcvifT0KrqhOmaE0rVoLCSfC6TMpR6gTdSrU7/epRngnzAQuIVXvnO4DD5c/jbTPtO4zHm+1WnMQG02YHFImP/yZbLI+1vjDvcktvoEksGbTyVu13y21MzwBZy0nFzLIxjPIFb+/lvmRcmRhr4rMuHjtiO3PlTYweH/vBsKhv0PjLWc18j/ygEL9B4jO66Me5HNSJ7E1nY5RN4JrOrpIGuPm73o+Fja4c7EjLfPAlRd962hQBA4qf89Zj3owrYSWvocCfkwiH+Ra5dq3Cfy0cltiSywcGZY/5AoY1na4smdQJ1l/jDsRUhFbY7vMF2aFF9lAdy7SGNZziwCJPQwhsud2bpnNDiUYZw/qLwWcuHsuhVKKzt5juzpNRoZVculUn8N2NSCC1+RG7P9lavwG39/Kui45DGExy8O+vOVrjzZ5+GgsYWxj+V3QkEak6zDQoCNa9uys44xaTj3BOCBZ7n+1OyRzOZoMUSK27wa9lVJrF0kN+ETvBomWPqF/jrnIE0V9Ag6vHRgGC2Z6wUggDx4TXU53Kp2ZPxGxCgENLmePYEZlcTRQEQrJmLK7nMZEkAEG4/bkeOGW+Hcw0EQOZsPehDTT2KtUDNfBwJxmsprr2Hu7IDELgLV07lAjls/COYOr9YAKCTRyCQiOd6JJ7H9wQ04ABFAoAIpq+gR5X5JCYGeFwGGyfwjAwwGPMAgKIBCBm8TUboIG9wiMBbsirA+nI8QNn/HhoQqFVJ2OlLcCS70YkjmLUkWFAQWIm+nA6fcyj3GiYH9brqKvTl2rV9EDVBLTAVTn+xACROYvE0KwLtxsWRRJLKZoHfXsOng3myxYqcOTSIE7+FujsCzSjwSTnYmR2AFefPYEUg7xR2yhJ0OrJIJ7Y46lZ9MmCw+gwuns2xOBk/gWWTbCB9LJiHd3KqLjcXOtWFLwZRmTBT1+OdAcUcy3oDi5cxAMeUYuNkcyhn/MgJQF0/gJW3BHACKZbW4ye5NGaxd0jdH2RLWq7jyaOi6F5Nhc8z0AdLFX7AK7fmNrl4w76rg+jjjuv8TgjnKgLTu4J8p0iIWRf5au76Q+Np2gAf71NooV0dxtmcwjO0f5BzJI1mmgAlrBBzLtr9OZ8TYla32R/KLYfEHXF7INeMQs7stieCdHcr/DCAQjSaWdindjPN+E+0G3LMqPF3tI8gUHRZeMX+IsfSpJzTbQ5PDud4WohIj31vatYCXGHFEH8RbMcqNDPVajAmjdtD3h/WFYfCE2RbNlIq5ZR3Gf9MsFJFqNr3bf+92VZXha0M4UTCg2AfuX1sBELhObI56IQK622qnyvzfmy4bi/MCa8zTYq5Fzn2q8JCIUq2B1eYRguzfMhBo6GX3BDuLd+qy4aNmd8hUQJRMjYrj6NwhSgZi2T2gyo09NI0htsxofEgyW9gNAShoaPkhby6ooVEOxmbl+HeWUms7WH4bXUKG3vIZ2vTIEgNLDpIxhbld6UoVO0u8v82AsobKoWSQNMQ2SR0+J+oajhHnthaDUitpBBCKi2Auc09LOC7fwLYSZpdywBopYQQQmkFYEM7GW8sRYu4xry9JN9tnO/54z3NXSRbC3i/UCg8foUc2HWfZ69M/+JrJH9Tou/iKmDbCZK9L//5A78TmRlZ8rlvvT5Esn19Yb0lEovaDMmj//DHqyKRyOz7t+76kGRPS22pOp6EQG3LcZJkf/el7sQF5cFtKLQvQwEPvvIxSbL7UvdlkuS56OJS/n+4FDDpS22dw01zVw/t+D0U8X6hVMDdT+27ONyAc/qlrXOR5/t+eepOSAOoRbfeO4PizEenzyT/UrhGaIFZS2fdS+Ee7js+kPxL6QAAQsJ4PJHFNklKaa0nJxoCpQUAQIhE0iXDeblQSAgAhCUqUpGKVKQiFalIRSpSkYpUJLD8PwJw2IhLjls6AAAAAElFTkSuQmCC")
_CLIENT_PWA_ICON_512 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAgAAAAIACAAAAADRE4smAAAlbElEQVR42u19a5Bd1XXm2vucbqxHS2pJPFomjnkIbItHBG4JhkliwBqNE4pKKoaBpMYgxW1NjYYZZcxUzculzkzNTKXApRRjZ+RWgcFVRsEm5aL8KAU7EGIZi1YAm6fVPGwHSwiQWlKDZNRn7/3Nj9tq9T2Pe/e59+zzuuv7ZRp8713PvdZea+1FxGAwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBiNPCGZBL0vEZw0oGyT1d/j/6wQLtkjBGlAm+Ob2lR0KsyMH8BcPk8caUB700ef/QeQmf5L0YYxRjl/IaA2P/hR/Qn6eB8638P98Yg0oR/jn0efwxvw8D2WPbjDYPcgaUBL5bwfuztMBkBDzJhTGWQPKIf8xBO+vylcWPt2FX7MGlEX+75uncpaEpFWBCVgDSmL/CiO5ngBEJOkxKNaAcsjfmHeW530v49OtUAgwPkgey6FY+SPAWO5SEGLhQRjWgEIhBY0hADTWiNyF4NEOBECA8SHWgILkT/6M/F/oz/9a1qNhrQEoHBjOOwBhNOQ/uBsBgACfL0ICUu6BAqAwyRpQjPzHEQAwmBoqojjr050IwBpQtPyh8J1CUjFBQ+8aAwCaNaBA+UPjhmKiMI8enP0JrAEFyv/VecU0Z3h0rdZgDSiE9bPyR4CtRbFe+K+ANaBg+cMEFxZ1G+vT6OzP0Ji8hjUgL/kPnZa/wmOyqNt4SRecaISBADSCEdaAfOxu+AAUZhXg1uLYLunbp3+JNmANyEf+k6e5bnBgYXH9uR7dcCoIAGAUa0De8keQcytQ+Cpg4AAMa0De8j9tdNB6bZGlGJ++OBuNsAYUIH+FcVlkQ4akVSdPe4AZDehjOblCX0j+KNziJD1lVFgDeGQkJ/uHMe+eXeyQnk8jmKsAMBpbSLIGuGH2+mb5I8CDBTdjCLH8HWPQ7APG2Ae4MrZm+UPj2qK7cRpNaU2Yxhjx6KgD+X8WKiz/F/yiGe2JNSGtBAL8dR+Pj2duaXciMGFG39l1CNhtDqHpJy9KE/m1/2oArAGZyl//uw8d8NH0N3i/foRM8Z7p86EzIMADdP7IAvYBmWZbm++kNcd1kwtQ+HYJpjIEDb0L03Qw/eN8jwavms8jI5nx2KM/Xkf9dDt0M6dvKENDtkdfn+sCtNk7zxOS5l81j31AVjZGf/y75FE/3TY3CtSYyKAVKAsr/frcTxG0/KPaM+LE88MfAvuALOSP+f9m/xOeltN0+Vx5G3rk1x5K8PvEvFfnJgIGR24mnwQtuvFs9gFZ2P/8/3g9eeTR4ENNZ60JVpXjlPVpa1MYqIER6iNBdOU5rAEZyH/zeQ35jzexWZm/K0mUJenC5gRVK4yQR0KIK1ewBnQr/0Wbzz8l/+nmHOAzZam8SvlYqCCgsIk8QSQunccy7E7+8249n2RzG+BMHeidM8ty39oYFQ9pwPZGQYAdQJf+/6r5JENtgDO3LWOlGcoVYuEBhG4pFcbIkyz/LuW/4KoFJBttAM3yh9YFjIQnu4C7wxUhTGOM+CqoW/mvXUCCfFoTkb/CHlke7nq0VocrQgiwi9+P6U7+S5bNI0E+bZyKKbjdWabmOynHjYpqAL8e0pX8z7lSkqC+aBsAYMy7Q2U6XyONQTOnAGtAF4HVB68URMKjkXAbQClagcK/dvnbxiDGB6xkDejUq54niISkLc0VoFMh4LXlYqxHD0TCQAAKh3lmtBvD8mgMKkb+eMUvV4Lliesi5xS/HtJtECAFjTVf/8261tGycVX4LyRpAE8Nd3oIzLwCFoExxy8oW4I1+2JQ1Fvx1HCnx+rMK2AxVvXd0iXYklaeiAkDT00N87RQJ/Ifj5c/VL7bIWw14NsxmSBPC3Uu/6VJ8jc4sLB8l+zNo+IITQtt42mhtEfq8ESCQSHAF0t4qAoxbyJRA2ZKQwxbxJV/TrPz5Koy3rH7dFeCy+LSUAf2nyx/lft2CNsgYFVgkhQAAe4dYA2wln94ChRlGglP1oDHErWWS0Op/H9M+WduK9Dyco5eRhuDuDTUWTgdV/4pZStQOAxceBDJhwCvFrDjokeb4q7/59yslagVKKy6O5LDQF4tYCv/7W3kX8R2CFsFGNYaLTVgcpgvBVvGUR6NtTpHC9sOYfnzZ3ZItNYA9gEt4uiE8t+cW8CpofK22iZWhOY4sMmbWQOS5T/4UBsGFrUdwvIAm90h0UIDuDSUfIQmln/KNhKeTMKDbSng0lAr+U+3k39R2yFsabi2dRjID8m14N3KtvZf5HYIy0Pg9A6JZA3gh+Ri46fhw60j6IK3Q9iSMdpWixulIS4ONqFl+W9OCPiYLDffmnZIoOV1JpeGmgxnjYX8i90OYasB37YghOfGwvKPmf6KbwUq+xOcLRqDuDiY7P9blf9Qku0QtlcBAwdgLDSAi4OzLGtT/ivNdghbb/ZFizAQQIBnVvOlIJGQNBo3/RUXAYzL8h+b4R0SXBhoa/9jLct/FWgFCmvAU0axBthyS7Qr/5RoO4TtGTACOwXgbZPJ01+xZ+aDlQiaojskWmlAb8+NJU9/xTLr2mpEzTE7JJKJ6um5MZvyX6m2Q1iSFbNDolVhoGeLgy2mv2JPgDur4ixF/wspNKBn58ZaTX/FhYAnVlbl7jS6Q6J9cbD3roXtyj8l2w5h6QHCOyQsioM9Vxjw08m/7K1A4cPt6ylcQE/OjbWe/oqT/8S86qxi8+j30hDXg6Uh2/LPHA7dVaF8ObxDgktDEQuxLP+UbzuErYPbmuoM6K25sbbTX3Ej4X9XqTMyskPCJsrtlbmxttNfsdz5TLWYE9khYVka6oFLwfbTX7Ej4WdWaxtvm1HxJA1YU38f0H76q1Ij4clh4MIDSHkIQGNqY901QNLgrpThUdm2Q9i6gLs7oLP2c2Opyj8l3Q5hS+larZFaA2peGrKZ/qp2HWhuGDhuVGpS6z03ZjX9FdsKNFS97UspGoN6ZW7Mbvqruq1A4TAwdoeEXWlIyHrKf7IT+ZdvO4Stv3tAT3dALgKM+TUsDfl0TYfyV6/4VXSJnrgWRnWmAbvrNzfm00gA3QE3zHT5tkNYHgL0hQCB6UgDalca6qMRGN0RL7BzSUXDYklr96Ajr1c3DWhMf5mOYuL9t1TZ7fmjQQd5T93mxuynvyI3QNi5ospJkUe0dg86uBGqVWlI2k9/hXoAsP8WqrYdCJ/8rejECdRnbqyj8k/D/B9aUf07EY9o/b5OnIDG5Po6aICkgXs7uf4LcPQOqgMDhE+L7+nECWigBnNjnZV/oIBdF9XlUrxTJ6BV9YuDnZV/6mP+3TmB6s+NpZv+Cpl/ne7CPKL1E+kj4arPjaWb/jpt/lN1Mv9ZJ7BsZ3onUO25sb5Oyj8K2HNFvcx/1gncsj+9E6jw3Fgn5T8TIBj169kYJzxasTP91XCAh6pZGvLp5sm05R8N7Flb30FJn+iW/anrQxUtDKSe/gIQINjqk1/fnjjh0YqHUjuBSs6NpZ/+gtZ4ei3VfD7KJ7rjaFonUL25sQ6mvxAA9wzU2fxnWCPpol1pnUDV5sY6mP7SGvvWU0+MRzacQMrhyEoVBzuY/lLAPYvrb/4z/OnACVRpbix9+c+onjH/WSewJWW7WHXmxtJPfwXAjp4x/1knkLZdrCpzY6nLfzNtX732crrXaBdL4QSqMTeWuvwXADtX9OJDeY12sTRXJVWYG0s7/TVj/j35XK7wyd8apORWyefG0k5/Vb7rs3sn8HSqTpGSz42lLP+YAId61fxnncBAuk6RUs+NpZz+avR99PgGxdTtYgF2l7UwkG76q25tX104gcX3pEkIS1scTDf9pevX9tWdE7C/Gg4wvrR8GpBu+ovNP+wEdqSIBBQmSlcaEpK22U9/KYPdbP7NTiBNu1j5SkOppr9MgGC0j80/ZEArUvSMlm1uLFX5R9W77avzEJpu2W/tRMs1N5Zq+ks1uj4FizwaRaXoGS1TaShN+Udr7FlLvDM3yQl81rpdrFEaKo38p60rP9vY/Fs5AftOEaOwqQzXaB4N2dp/D7V9dZEOWPeMGoXtxWuAT8MHLFU2AO5Z3OtXv23jqUa7mLaMpwqfG7Of/jJs/taRgLUTKHxuzL78F/RS12f3TmC35RODBc+NWU9/GYX9bP4p+Npn2y5WaGnIevqr0fbF5p/mZs22Z7S4uTFhO/3Vo12f3TG38cSgsvMBK4tgrpC0xermssfbvrpICC2fGFQ4XEBhQFiWf+rw2F9xTmCbVX2oiOKg9OzKPwrYxebfuROwaxfLf25MEo1Z6Cb3fXTtZu1eF8t7bsxy+qtWj/0V6gRMuYqDduU/Nv+MIgErJ5Dn3Jhd+U9x12dmTuBmi3YxozGaj7f1afUzbTXSBAhG2fyzcgI27WJ5zY1ZXf832r7Y/LNzAjY9o7nMjdnIv86P/RWWDti0i+UwN+bTNW3LPzOP/fHVb7aMt3li0PncmM30V4Dprdz25cQJtG8Xc1wctJj+0hr7riHB5u/ECbTvFHE5N2Yz/cV9Hy6dgM3rYu7mxiymv2a6Pjn4L9IJuCoNWUx/sfk7h80Tg27mxtpPfxmFCW77ysMJtGsXczE31n76KwB2LmPzz8UJtGsXy7401Lb8w21fuTqBdhtps54ba1v+4bavXNG+XSzbubF201/c9pV7Qth2I22Wc2Ptpr9qsuO1ck6gTbtYZnNjbaa/uO+jMCfQplMko7kxn9a0kj+3fZXXCQTY1f3cmE8bp5LLP2z+pXYCGZSGWk9/cdtXCZxAq4203c6NtZ7+queO18o5gZYbabubG2s9/VXbHa+VcwKt2sW6mRtrOf3FbV+lcQKt28U6Lw1J0aL8o/mxv/KgdbuYwuQ1nWiAJD95+qv2O16r5wSSN9JqBCPpNUDS4O4k+ffEjtfKOYHkThFt0hcHW5X/emTHa8WcQKtOEZN6bqyF/Pmxv1I7gfigPe3cWIvpL8VtX2VFq3Yxk6o0lFz+6bkdr5VzAokbaVOUhpKnv3pwx2vlnEBiu1iAewciGiCEEFH5r4+f/uK2rwqgxUbacGlI+o0zQXj+3ADRTyr/9OyO16ppQOJG2qbSUEPmiweXLJnzj9Qo/8WVf3p5x2vFEsLkjbQBxpeS7xGRJ4k+dvt9f//25OTkU3+zZY3X8OzSS5r+4q7PijmB+I20ChPDRJI8onWPzlWR5zb2kxSSKH76i3e8Vs4JJGykVTh80++RpOsfBaACZYwxSgUGeH4jEV27cVuc/fOO1yo6gfh2MQ3gs/Q/AN0kaK2AbyxYfSQug+C2r4o6gfiNtEYbPBPzGL0OsO8QAs07XuvlBOKvhlXCHw2bf82cQOxG2qQ3PmKiP97xWnUnkGYjLe94rZ8TSLeRlne81g/tNtIawztea+4EWvWMKg2Y+Ooh73itkxOI30hrDHD0CGILB7zjtV5OIK5TxAD3XX/m0jVbj0Y0gNu+6pcO3HE0pAHGHFrf+LcXPRXSAMU7XuuGRruYabbyT1KfJ4Tso7MONl0NGH7tq56RwL+de9GrcB/1N/5VH9021zvo4O4eMv+eSXJ1P50/l1iBrwrd+J9KfOuwh7k8OdZvwDZTL/TRtrknvcGRM0nMHhBPNLkAfIVv/+p3Aow0ZYIGh5ecVgD6flOEGGBT3nsIGe7l33wdaILLT73pLsS8XzblASbACPuAusk/VBMKsPWUlfv0u6HWEaNYA2oufxh99DzqE0TCF+Lp8FUQa0Dd5Q9o7B0ikpLI3xG9DGYNqFP8f1tsT4DG/g3LiBas2xNXKmINqI/9Dx+Pf0xQA4efeOyfkuZJtbmaNaAW8k/c89ZoDU3sENOHh1kD6ix/AEYp3WrxBGtAveXfdic5a0C14XUl/xkN4LJgheX/8a7kzxpQbUgafL3tvuG2ncFvn8kaUFn5j3crf0BhfJA7w3tX/qwBlZZ/gAwQsAb0tPxZAyopf7ksM/k3npbhAdEqQXj0/daLfttNCoc14MeCnwerkPwljdnZv4l7EyBWA3bwnEB14HtjdvG/xoFf2v2XAcZ4UKwy8qcv2Pl/jclVqyzvCqexnRtFq5IADB8KjO09r3W1IMAmLgxVQ/7nT8Ja/r51vdAo82m+FK5CAtC3x+pYP1XrtdcAfeIyvg6oQAAwapUAnO73sdYAhWc9TgVKDo+uN4GVOZ/u+EvuGoyEAds4DCj7AbD0VZu7neae36S+4RgfsI7DgJIfAN+wCQDCPd9+whvh0ZcED54pOAwo8wGwwSYAiPb822qAwjf5ECh1BvieNh3I314DAmxmDSh1Btg+AIif/Y3ODycozxTnghXPABOm/8MvCHAuWNMMcBrb4514H22zKSFwLljtDDC5rCd8uyIy54JVzgADjCUW9i3bCDgXrHAG2Er+RMKz0gDOBSubAbaW/4wGKM4F65oBtm/ssvMBnAtWMwO0ae20ayflXLCKGaC2au62ayjnXLB6GaA2P11q47ftRso4F6xaBmiUWm1ntJIGn4PmXLBmGWCALbZO26NL321bGOJcsFoZoMKj9i7bp802GsW5YHUyQG3ePjuFx/bpmxZnCueCVcoAU7V0S3HmwbZRJeeCrkx6BhlmgAG+nM5de7SufSaQIhdMR1PPSl56vn86U5fS89uamF0GiJ8OpLRVn7a19ysWuWAnNPXoSe6f4pI3uGRwcMngvFM88z2ZQQbopf093rNtP7hNLtgpTfkyvhRxvIQmovm/+RvDyy/H0DlERPTeK+IXv3z+jYljRCSlMfGuWm+4T7Vzw8r/s7/0VdrfZC7bPb/dxbH2Hr4p4ZM7p6n3bF8S0cB1o4/+U5zFvfPEtj88l4hEnOPMPgPMJhfshqaeEz8Rnbvhb96Y2dgWKKWNMcYYrVQQNO5jpn5w50eJKOI2XWSAGeSCXdHUY3c4HtEZNz4yBUAHKtaWjQoUAPWjkbOJPM95Bth1LtglTb1m/WdvfRlAqze7GwwDcHDHJURzbdlNBthdLtgtTb0kfp/okrGDgLYZyDBaAScfWUenOzpcZYBd5IJd09RD8IjOuuckoKwfczYBgO9dMrvV11UG2Hku2D1NveT9+//7W4DVUy5zxKlx8r4PkpRE5NEmGwe9pZuKjaTLpqzrghnQ1Evmv/4F2I1kh7mNt+4g8smjq42rDDB1LjhKfVnQ1DPwafE9aS1lrtPcdRH58qy3jLMMMF0uiACfpg90T1OvPEUpJK3fB93xIgcT4Oi/J/qxnWC6PFytckGjJy+jT3VL0x09Egl4RFvR3Tu+CrhvzEb+X+7er1rlggp7R7un6aFlvXAM+DS4qwtTmZ3wbz8F0FUGmDIXNLavDrd0AhM9sKLKp9XP2D3j2cZgVHsl6SYDTJkLQmfwNHmAyZvrfgr4dM1kds+4u8wAU+aCmUABm+p9KeTTSNDemhqFk66Z+WhW1mSVC2ZCk1bYXmcN8Gmk9VFpVBCcig+0PlU46wQZZIApc8FsaFJtxlcrL/8W5OtghsknJo8cmTx66o+6wwMgw4d9rXLBjGiazlkDcvwqX42M6aTLDhghiU68+OJr48Gr7xGRt8q77DdXX7qUCDo9Q5T/V5tTNwG1yAX1ukd1an3qjCbl7/icBHrL/o0C8MZ9f/ih8P9p2fV3vYQ01ZVMM8CUuWBGNAUYq2M22OLu3gTA1NduXEREwvM9TwohhPA835dE5P2zu95IqQJZZYBpc8GMaJrGlvrtpvDo0sMJ1z8KOLj1XCLyov1RwvOJaNHG51Pds2WWAXacC3ZFk5nG7XXzAUIuey7egozC0a1nEyV2ywvPJ+rfuA/Wa6AzzAA7ywW7pcno42tqNnXm0ffj2aeAnRdTm31MwiNa/D+nLX1wphlgJ7lgKpqC+BjmrbNr1Sjm02j8/W+A/beQxTou4ROt3WO1CcYoOFntYp0LGhxIQ1NsYBTgUeHXyf6vjzUeo/HQCsvOaOFT/xdsLgUC/G83F+oerbN5iVSbb6yw7O8RPvmjiGVNgK31CQOEjO/e1MCWFI0wZ9AWrSz879OuLlLs3iJW+CadIayVitYfjtMAo6avqk0Y4MV3bypMrk/RCufT7TZPgevJy1211wmv70mLMEDjK/YuSPi0cjzueNR4baAmLUIe3RxnOAqHh1Oku5LWHLeoEE3D4W43SRZ9aIBKtWHQT9hzHuDL9agNCzkYxzWF8ZUp2CTFWW9ZOIBpjLq8Q7HqRIUJ8MkUpHk0cG+8hfx2LTTAoy/F+E2FvYMpyBNSPGn1huv9bkMnj0ZsDgF96LwUB7gk2hGjARpP+zU4BKS4MqYCqjF5XhpR+VZv+Grsne/4FQ67ooDG3sEUspNS/DjWSDbXwAV49PdR2ow+NJyGtj7aYsF2k87wOjvQ/KQrrZArepj60mjA0vHoAWf05GDlX5Xx6KYY+ac7JMmnT2O6/dGr031qx5far1sFI9vSBCPx4aXCl6ruAoQ8YyLKriBducujSye1zTafP8vj7kTS8GGLXxOkK+h4dLWKnJRGBxdX/EbYo9uiDkDh4TS8kYmFpHDMlI+59NEXrc6j42vS/B4/7pRTeKDaLkDIM34W8WzavJomQhLS6tSFMUdzMRch5/3EpjCp8fZZaSKSuGKT0e9X2wUkOIDr0z3a+Fd2ddiczCWWpvjf8+NUqYA4661Ix0TVXYDwXzJRmr6c7nC8DnaNoca8f34O1+dxNMXjffx5Gul5dHPUBeRDkztjuT7mAEh3xy3kwv8AW5P7c/fmEkdTUll6x1Cqi5y4QyAXmhwy67sxFKW/rL/ZbprI4OBC53lzHE0JXSFbUzZdS3H+0XB+kQtN7hKmC06E6zcKj6eWv0+rn7HSAIVbXSeCcTQlzvmlvcj1aWuMwdxa2caAuPq5xieEl/6DBnfZPL2h8Jjrl1Ys9xMrTAynr0oJufxQ1GIeq+zrMcJ/JZwvKTzeSUzjEW236Qw3wYWOQ6YYmmLLgbuXdmK3Ho1G40DnNLk7La+LpDUan+goppEebYLNkxCjrquB17V/28AojPkdkSnEsogLcE6TQ2Z9LewtO3QARCQ8Wn+4rfPVeKVf5ExTXPi3pdPHH2NcgHOanDlLGjgQbuPV5tqOkxovoXcqVIlf6zJriqMpJvxb3/F7T0IseyfsAhzT5NBYbgiflhov+J0rs0+DD6FNGSbA3S79ZQxN0V/wzOoufkLM6lrHNDmMl/8ySsrnuyHFI9rW5ikehX902UQTQ1Pk+N812BWNYo3WudLkzl32vxyyFoNjQ13Nowsv/MJIxCGY9y9yGDNHaWoe7tIG27t87E3KPeEowC1N7m5MLj4ZSWm/2y0hPl1zYI4NmhgX4HCuMoamph+hEGzqdgOAT/8pGjo7pcnZB1/dH1mJ8s1uv095P7pyrx/M/JMRL0+F/gPQJwh50mSeE2b2x01+4itel4tgDD0y7eVIk8N46f6QJhtMndP9iyQeDdw7cyuo8YvlPwz5S42fuUua4mh6b+mDM3+bxvjKDML16BnglCaHx+XPQselwneycDiSqDFPZ8zxtfSfw/7SnHR3YMbR9D1a+hxUY85xMAtPHXMGuKQp1xAgm6NMeLRxCgoBbicR8y0bXB2Y8TQJuvSQNhrYls1bv7HfsqFyiaBHfxQJZjPT4z5aM4H3MUr9UZsM8H9dMSuBpn76JE5iamNWM6m50uQwY/4/IUemsS+zk8ynZU/gPuHHnMoKP3RVPUuiyafP4c01mYkoV5ocHgHfC1lLgK9md6Ppkfdfl5AgP9KgZ/DWgKPH7xJpkvRfPpydieZKk7sY8AMvR/zYHRn6MXFKJqvDOxrMrz/iKGJKpklmmU/nSpOrjxVY9MGQzkrzbIbZLBpbN0GvT4rmT8UHznNjLS1oMp7Ibg1snjSRO726eIFp+smQxycow2W50CAiyHdfC32qodVumNWKJp3hRU2eNDm8CZwnw3q9f0pkf58lzL6IX1nANBV/BNCakBKDfv6+cPFFP4v8ZZgM01S4B5CRk+0nLr4s7mM9pqlwBQD9VuTQOu7mq04gbC0XDkAwTUUrwPLIF427KGkZevmYRDOzlvSDaSr8CHg/8hfl5ouiHxtMM00FK4DAvHPD7hKacuGWwIJzXeRMdaTJ4REQZhbksZdcBLIxn4sPuGFWHWlydwQgiPzFkbuM+dyAaSo+BhAWf+FvKv6bemprPYMVgMEKwMhFAYrsYwbTVLgCRBeewFE1IyYR85mmohVABMeadVZg0UVurmcGwp8r1DEn9lJHmlwpAMS7E6EfDH+xm+uZvtDnQkxNuGBWHWlyGQNEXZaj22wduTSRHtNUvAJMR4KYK5y4S7pokQl9rjJMU9EKIOmpsLukQSfBBi30w/HTS6FiKtNUhjRQ0MdcnGKCVkVCZoBpKloBQM+GPlrQBX1O3NhHIl/9EzcX53WkyaEHOBJR6/MWOuhqMvSxCGuOuGJWHWly5gF+fkKEkuYFH86eCIH554dTZnqRwDQVrQDinXdCHfOm7/Lsv03gN4bQ/KkyeM2RAtSQJocKcOL1SMh8hZN4KfRoC8R7P3elAPWjyV0MIOnl0E+WdLWns2fW70Rk8ovjAkxT4UEg7Y2cYx8dyjxi0t4/D5Fg6KeBZJoKVwBDz+lQzqQXXJn11wmc/ZFIFPasq4C5jjS5awqliYPhGWf6g6y/xaN1C3Qzazz9pKsxujrS5A4efSvyzsWbWb9zISP7Wwx+tcCZtdSRJoddwU+EQhlhzvmdbL9PmHOix+Xe4x6YpuIVwNAPtRf+000ZW6T4l4tC3hL0hLvXdOpIE7nzAAt+FXrL1+DNbDdgSfpO5N02/XGXXq1+NLkMAh6Ivnqc6QYsKSIbvDT2nSGYplLcAwh6LOq4RjJ8TIkk/vW8kLc09ORJSUxTOc6AoWPh99xN8NHsdiELccar0Z0kv+92ZUz9aCKHziX8riIU7s/yscjIFmeDg25fVKwjTc7g059Ew5ns1qHHraYPsMOtsdSRJof+cuFBGGfr0OPWuGusccusOtLkMmbeEXn5PjNziTMWjRdcb1aoI00OmTUcWbOZmbn49JmIsXS5laxXaXIYMsm9MSfmFVnknsJb9GrYWIx5b8h5uFRHmhyay+0x69D/IQtz8el/xXz0/e5PyzrS5C5kEgsOhhehQmFz9yR5tPpkZJ+8xsfdM6uONLk0l5h16Hrqgm4dpvD6nkH0KH48j70adaTJoblE16FD4QeiS6X2aTS6wrXT1fRMk2NzCaL7lUe7C2w9WmdUdGfo4/nUzOpIk0tzORwxFyh8shtuSXHWwegOaZWXsdSRJpfm8t8iJyaMOXRe54QJKZ5EjLH8bV7GUkea3JmL7J+IarbG3sFOSRM+jcXwXwcX58WsOtLk0lxuipIGhfH5nYW3wqft0SMYCl/Kz1nWkSaX3PrbGG4FuJ86ukD3aVMMr7R+c1AKpqmMkOLi6cj9BhBgzE/v34RHmxDEfdpteRpLHWnKOW0CAuxOvW1bCtqOGM4r/EB6TFNZ40Cv79kYh4kA40PpuOWRPxb3SUa/d0G+0VIdaXLoMOmyqRgVh8KBa8g+bBI+De2OszsE2JC3s6wjTe7g0+ZYIhWCLdaPoHpE6w/E2QoCfCP/knkdaXLJrYdjuaWBXRdZLcWTHi2+B7G80ua1pZ5gmkodBojB1yOVLgAwCkfv6Gv7Dqb0iD61D9rEfYQ2VxVxWNaRJpdH5scndRy3oIA964hEsr4LzyO6ZGe8qQABRoo5LOtIk0uH+em4XLdhMHh0HRFJXyZwii657yTieY1pbCvqsKwjTS65tSn2yASgNfCjkXOJSPi+d2rUUgjP8yURDdz4yMkkU8E07qc+wTRVQgO2YzqeYigDHHtkw4dm2CSlPJVJLbvxq2/M/AfxvnJ8foHXpTWgKT/mCU+Njagkz6bJIzrxwpPPvf6SajzIuVheeO4VV69eSmSQxA/l711/RBb3ekoNaMrReoTULbhFMI2455h59T0i8j7mLyEiMib5WqVo+deTJpf2QmOJHrMROwVKN/+jafGfT2N8sOhkqY40OeZWS/oBGKOUUkqZNv9dSXhVR5pcekzaAmhkAKNw70AZeFVHmpzay8appNQpDZTBtpKsvawjTQ7RR2sOJFyfpECAYIRKc1leR5pc5s5DuxLvQKxd5cQ1ZborqyNN7uARbQ26MZgA2LmsXHfldaTJHaSktXs6Nhitsf8WKhuv6kiTU5fpjyaWQtp5SuxcUcajso40OXWZl3wPUCnZZQLg+U9ROY/KOtLkNHeidXsAo+zPTa2AX23sp7I2y9eRJrenZt/GnwKWoZNRBnhj9KxSn5R1pMmtz/TWPaoAHeh2nFIAntu4iMp+UtaRJrc+ky676w0AJrFGYlSgARz72jqvCqyqI01O2SWIFt341V+eqpQpM1swMUaroGFHhx7ZcC5VhVXVoql4lkqpiOZf/i9++/LlM39pFMNPtVEd2/fk4z86TOSRQVX0ukI0lcGmhCRNREtWrrpweHAlFs+UQ46IN998/hfPvniIiKQ01eqRqAxNoiz8EjPcGMTQOURE9N4rYko3XCqqY/uVo0mUimEUYouUVE3hV4em0oVVYvagNERVln3NaWIwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBoPBYDAYDAaDwWAwGAwGg8FgMBgMBoPBYDAYDEZX+P+Bcr2i3JV83gAAAABJRU5ErkJggg==")


@app.get("/client-icon-192.png")
async def _client_pwa_icon_192():
    return _BarberUIResponse(content=_CLIENT_PWA_ICON_192, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/client-icon-512.png")
async def _client_pwa_icon_512():
    return _BarberUIResponse(content=_CLIENT_PWA_ICON_512, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/client-icon.svg")
async def _client_pwa_icon():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
      <rect width="512" height="512" fill="#000000"/>
      <g fill="#FFFFFF" stroke="#FFFFFF" stroke-linecap="round" stroke-linejoin="round">
        <path d="M250 260 54 70 92 168 266 286Z" stroke="none"/>
        <path d="M262 260 458 70 420 168 246 286Z" stroke="none"/>
        <path d="M248 275 C224 299 198 334 174 366" fill="none" stroke-width="30"/>
        <path d="M264 275 C288 299 314 334 338 366" fill="none" stroke-width="30"/>
        <circle cx="150" cy="390" r="62"/>
        <circle cx="150" cy="390" r="44" fill="#000000" stroke="none"/>
        <circle cx="362" cy="390" r="62"/>
        <circle cx="362" cy="390" r="44" fill="#000000" stroke="none"/>
        <circle cx="256" cy="268" r="18"/>
      </g>
      <circle cx="256" cy="268" r="6" fill="#000000"/>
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

  function hasCurrentApplicationServerKey(subscription, expectedKey) {
    const currentKey = subscription && subscription.options
      ? subscription.options.applicationServerKey
      : null;
    if (!currentKey) return false;
    const currentBytes = new Uint8Array(currentKey);
    return currentBytes.length === expectedKey.length &&
      currentBytes.every((value, index) => value === expectedKey[index]);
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

    await navigator.serviceWorker.register("/service-worker.js", { scope: "/" });
    const reg = await navigator.serviceWorker.ready;
    const keyData = await api("/api/push/public-key");
    const expectedKey = base64UrlToBytes(keyData.public_key);
    let subscription = await reg.pushManager.getSubscription();
    if (subscription && !hasCurrentApplicationServerKey(subscription, expectedKey)) {
      await subscription.unsubscribe();
      subscription = null;
    }
    if (!subscription) {
      subscription = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: expectedKey
      });
    }
    await api("/api/push/subscribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({}, subscription.toJSON(), { locale: language() }))
    });
    const testResult = await api("/api/push/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    });
    if (!testResult.sent) throw new Error("The phone subscription did not accept a test notification.");
    syncedReminderLocale = language();
    return true;
  }

  async function syncReminderLocale() {
    const locale = language();
    if (syncedReminderLocale === locale || reminderLocaleSyncInFlight || !token() ||
        !("serviceWorker" in navigator) || !("PushManager" in window)) return;
    reminderLocaleSyncInFlight = true;
    try {
      await navigator.serviceWorker.register("/service-worker.js", { scope: "/" });
      const reg = await navigator.serviceWorker.ready;
      const keyData = await api("/api/push/public-key");
      const expectedKey = base64UrlToBytes(keyData.public_key);
      let subscription = await reg.pushManager.getSubscription();
      if (!subscription || !hasCurrentApplicationServerKey(subscription, expectedKey)) {
        await subscribeToReminders();
        return;
      }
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
      if (Notification.permission === "granted") {
        try {
          await subscribeToReminders();
          showToast(t().enabled);
          return;
        } catch (error) {
          showToast(error && error.message ? error.message : t().failed);
        }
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
    icon: payload.icon || "/barber-icon.svg",
    badge: payload.badge || payload.icon || "/barber-icon.svg",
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
  const PUSH_OPT_OUT_KEY = "barber_push_opt_out";
  let autoEnableAttempted = false;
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

  function hasCurrentApplicationServerKey(subscription, expectedKey) {
    const currentKey = subscription && subscription.options
      ? subscription.options.applicationServerKey
      : null;
    if (!currentKey) return false;
    const currentBytes = new Uint8Array(currentKey);
    return currentBytes.length === expectedKey.length &&
      currentBytes.every((value, index) => value === expectedKey[index]);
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
      const registration = await navigator.serviceWorker.getRegistration("/");
      let localSubscription = registration
        ? await registration.pushManager.getSubscription()
        : null;
      if (status.enabled && localSubscription) {
        const keyResponse = await api("/api/barber/push/public-key");
        const expectedKey = decodeBase64Url(keyResponse.public_key);
        if (!hasCurrentApplicationServerKey(localSubscription, expectedKey)) {
          await localSubscription.unsubscribe();
          localSubscription = null;
        }
      }
      enabled = status.enabled === true && Boolean(localSubscription);
      statusMessage = "";
      ensureButton();
      paintButton();

      let optedOut = false;
      try { optedOut = localStorage.getItem(PUSH_OPT_OUT_KEY) === "1"; } catch (_) {}
      if (!enabled && !autoEnableAttempted && !optedOut &&
          "Notification" in window && Notification.permission === "granted" &&
          "serviceWorker" in navigator && "PushManager" in window) {
        autoEnableAttempted = true;
        busy = true;
        paintButton();
        try {
          await enablePush();
        } catch (error) {
          enabled = false;
          statusMessage = error && error.message ? error.message : currentCopy().failed;
          showMessage(statusMessage);
        } finally {
          busy = false;
          paintButton();
        }
      }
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

    await navigator.serviceWorker.register("/barber-sw.js", { scope: "/" });
    const registration = await navigator.serviceWorker.ready;
    const keyResponse = await api("/api/barber/push/public-key");
    const expectedKey = decodeBase64Url(keyResponse.public_key);
    let existing = await registration.pushManager.getSubscription();
    if (existing && !hasCurrentApplicationServerKey(existing, expectedKey)) {
      await existing.unsubscribe();
      existing = null;
    }
    const subscription = existing || await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: expectedKey
    });

    const saved = await api("/api/barber/push/subscribe", {
      method: "POST",
      body: JSON.stringify(subscription.toJSON())
    });
    if (!saved.subscribed) throw new Error("Subscription could not be saved.");

    // Do not show an enabled state until the provider accepts a real test push.
    const testResult = await api("/api/barber/push/test", { method: "POST", body: "{}" });
    if (!testResult.sent) throw new Error("The phone subscription did not accept a test notification.");
    enabled = true;
    statusMessage = "";
    try { localStorage.removeItem(PUSH_OPT_OUT_KEY); } catch (_) {}
    paintButton();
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
    try { localStorage.setItem(PUSH_OPT_OUT_KEY, "1"); } catch (_) {}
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
      enabled = false;
      statusMessage = error && error.message ? error.message : currentCopy().failed;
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
    icon: payload.icon || "/barber-icon.svg",
    badge: payload.badge || payload.icon || "/barber-icon.svg",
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

_CLIENT_AUTH_MOBILE_STYLE = r"""
<style id="client-auth-mobile-registration-visibility">
@media (max-width: 640px) {
  .client-auth-switch { display:flex!important; flex-direction:column!important; align-items:stretch!important; position:sticky!important; bottom:0!important; z-index:1000!important; width:100%!important; box-sizing:border-box!important; margin:16px 0 0!important; padding:14px 0 max(14px,env(safe-area-inset-bottom))!important; border-top:1px solid rgba(212,175,122,.38)!important; background:linear-gradient(180deg,rgba(17,20,27,.92),#11141b 35%)!important; color:#d8dce4!important; text-align:center!important; visibility:visible!important; opacity:1!important; }
  #client-create-account { display:flex!important; visibility:visible!important; opacity:1!important; pointer-events:auto!important; width:100%!important; min-height:50px!important; align-items:center!important; justify-content:center!important; margin:0!important; border:1px solid rgba(212,175,122,.7)!important; border-radius:12px!important; background:linear-gradient(135deg,#e2bd82,#bd8b4e)!important; color:#171717!important; font-size:15px!important; font-weight:800!important; box-shadow:0 5px 18px rgba(212,175,122,.18)!important; -webkit-tap-highlight-color:transparent; }
}
</style>
"""

_CLIENT_AUTH_REGISTER_SCRIPT = r"""
<script id="client-auth-register-flow">
(() => {
  if (window.__clientAuthRegisterFlowInstalled) return;
  window.__clientAuthRegisterFlowInstalled = true;

  const body = document.getElementById('client-modal-body');
  if (!body) return;

  const addRegistrationAction = () => {
    const loginForm = body.querySelector('#standalone-login-form');
    if (!loginForm || body.querySelector('#client-create-account')) return;

    const switcher = document.createElement('div');
    switcher.className = 'client-auth-switch';
    switcher.style.cssText = 'display:flex!important;flex-direction:column!important;align-items:stretch!important;gap:9px!important;margin:16px 0 4px!important;padding:14px 0 8px!important;border-top:1px solid rgba(212,175,122,.28)!important;text-align:center!important;color:#c3c7d0!important;';
    const message = document.createElement('span');
    message.textContent = "New to Barber Hacen?";
    message.style.cssText = 'display:block!important;font-size:13px!important;color:#c3c7d0!important;';
    const button = document.createElement('button');
    button.type = 'button';
    button.id = 'client-create-account';
    button.className = 'btn btn-primary';
    button.textContent = 'Create Account';
    button.style.cssText = 'display:flex!important;visibility:visible!important;opacity:1!important;pointer-events:auto!important;width:100%!important;min-height:50px!important;align-items:center!important;justify-content:center!important;margin:0!important;border:1px solid rgba(212,175,122,.7)!important;border-radius:12px!important;background:linear-gradient(135deg,#e2bd82,#bd8b4e)!important;color:#171717!important;font-size:15px!important;font-weight:800!important;box-shadow:0 5px 18px rgba(212,175,122,.18)!important;cursor:pointer!important;-webkit-tap-highlight-color:transparent;';
    button.addEventListener('click', () => showRegistration(loginForm, switcher));
    switcher.append(message, button);
    loginForm.insertAdjacentElement('afterend', switcher);
  };

  const showRegistration = (loginForm, switcher) => {
    if (body.querySelector('#client-registration-panel')) return;
    loginForm.style.display = 'none';
    switcher.style.display = 'none';

    const panel = document.createElement('section');
    panel.id = 'client-registration-panel';
    panel.style.cssText = 'display:block;width:100%;box-sizing:border-box;padding:4px 0 12px;';
    panel.innerHTML =
      '<p class="sheet-subtitle" style="margin:0 0 16px;">Create your client account to manage your bookings.</p>' +
      '<div id="client-registration-error" aria-live="polite"></div>' +
      '<form class="form-grid" id="client-registration-form" novalidate>' +
        '<div class="field-group"><label class="field-label" for="client-reg-name">Full Name</label><input class="text-input" id="client-reg-name" type="text" autocomplete="name" maxlength="100" placeholder="Enter your full name" required></div>' +
        '<div class="field-group"><label class="field-label" for="client-reg-phone">Phone Number</label><input class="text-input" id="client-reg-phone" type="tel" inputmode="numeric" maxlength="10" pattern="0[0-9]{9}" autocomplete="tel" placeholder="e.g. 0612345678" required></div>' +
        '<div class="field-group"><label class="field-label" for="client-reg-phone-confirm">Confirm Phone Number</label><input class="text-input" id="client-reg-phone-confirm" type="tel" inputmode="numeric" maxlength="10" pattern="0[0-9]{9}" placeholder="Re-enter your phone number" required></div>' +
        '<div class="field-group"><label class="field-label" for="client-reg-email">Email Address <span class="optional-tag">Optional</span></label><input class="text-input" id="client-reg-email" type="email" autocomplete="email" placeholder="you@example.com"></div>' +
        '<div class="field-group"><label class="field-label" for="client-reg-password">Password</label><input class="text-input" id="client-reg-password" type="password" autocomplete="new-password" minlength="4" placeholder="At least 4 characters" required></div>' +
        '<div class="field-group"><label class="field-label" for="client-reg-password-confirm">Confirm Password</label><input class="text-input" id="client-reg-password-confirm" type="password" autocomplete="new-password" minlength="4" placeholder="Re-enter your password" required></div>' +
        '<button class="btn btn-primary" id="client-registration-submit" type="submit" style="width:100%;min-height:48px;">Create Account</button>' +
      '</form>' +
      '<button class="link-btn" id="client-registration-back" type="button" style="display:block;margin:16px auto 0;">Already have an account? Sign in</button>';
    switcher.insertAdjacentElement('afterend', panel);

    panel.querySelector('#client-registration-back').addEventListener('click', () => {
      panel.remove();
      loginForm.style.display = '';
      switcher.style.display = 'flex';
      const phone = document.getElementById('cl-phone');
      if (phone) phone.focus();
    });

    panel.querySelector('#client-registration-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      const value = (id) => panel.querySelector(id).value.trim();
      const full_name = value('#client-reg-name');
      const phone = value('#client-reg-phone');
      const confirm_phone = value('#client-reg-phone-confirm');
      const email = value('#client-reg-email');
      const password = panel.querySelector('#client-reg-password').value;
      const confirm_password = panel.querySelector('#client-reg-password-confirm').value;
      const errorBox = panel.querySelector('#client-registration-error');
      const submit = panel.querySelector('#client-registration-submit');

      const showError = (message) => {
        errorBox.innerHTML = '';
        const item = document.createElement('div');
        item.className = 'form-error-banner';
        item.textContent = message;
        errorBox.appendChild(item);
      };

      if (!full_name) return showError('Please enter your full name.');
      if (!/^0[0-9]{9}$/.test(phone)) return showError('Enter a valid 10-digit phone number starting with 0.');
      if (phone !== confirm_phone) return showError('The phone numbers do not match.');
      if (email && !panel.querySelector('#client-reg-email').checkValidity()) return showError('Please enter a valid email address.');
      if (password.length < 4) return showError('Your password must contain at least 4 characters.');
      if (password !== confirm_password) return showError('The passwords do not match.');

      submit.disabled = true;
      submit.textContent = 'Creating account...';
      errorBox.innerHTML = '';
      try {
        const response = await fetch('/api/auth/register', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
          credentials: 'same-origin',
          cache: 'no-store',
          body: JSON.stringify({ full_name, phone, confirm_phone, email, password, confirm_password })
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok || data.ok === false) {
          throw new Error(data.error || data.detail || 'Could not create your account. Please try again.');
        }
        if (!data.token) throw new Error('Your account was created, but sign-in could not be completed. Please sign in.');
        try {
          localStorage.setItem('lumiere_auth_token', data.token);
        } catch (_) {
          throw new Error('Your browser blocked account sign-in storage. Please allow site storage and try again.');
        }
        window.dispatchEvent(new Event('barber-auth-changed'));
        window.location.reload();
      } catch (error) {
        showError(error && error.message ? error.message : 'Could not create your account. Please try again.');
        submit.disabled = false;
        submit.textContent = 'Create Account';
      }
    });
    panel.querySelector('#client-reg-name').focus();
  };

  const observer = new MutationObserver(addRegistrationAction);
  observer.observe(body, { childList: true, subtree: true });
  addRegistrationAction();
})();
</script>
""";


_CLIENT_AUTH_ARABIC_FIX_STYLE = r"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@700;800&display=swap" rel="stylesheet">
<style id="client-auth-arabic-presentation">
#client-modal .client-auth-title-tajawal,
#client-registration-panel .sheet-subtitle.client-auth-title-tajawal {
  font-family: "Tajawal", sans-serif !important;
  font-weight: 800 !important;
}
/* Booking-process step titles use Tajawal Bold; labels and body copy keep their existing typeface. */
html[lang="ar"] .sheet-title,
body.locale-ar .sheet-title {
  font-family: "Tajawal", sans-serif !important;
  font-weight: 800 !important;
  letter-spacing: 0 !important;
}
#client-registration-panel[dir="rtl"] {
  direction: rtl !important;
  text-align: right !important;
}
#client-registration-panel[dir="rtl"] .sheet-subtitle,
#client-registration-panel[dir="rtl"] .field-group,
#client-registration-panel[dir="rtl"] .field-label,
#client-registration-panel[dir="rtl"] #client-registration-back,
#client-registration-panel[dir="rtl"] #client-registration-error {
  direction: rtl !important;
  text-align: right !important;
}
#client-registration-panel[dir="rtl"] .field-label {
  display: block !important;
  width: 100%;
}
#client-registration-panel[dir="rtl"] .text-input {
  direction: rtl !important;
  text-align: right !important;
}
#client-registration-panel[dir="rtl"] #client-reg-phone,
#client-registration-panel[dir="rtl"] #client-reg-phone-confirm,
#client-registration-panel[dir="rtl"] #client-reg-email {
  direction: ltr !important;
  text-align: right !important;
}
#client-registration-panel .client-reg-validation {
  display: block;
  margin: 7px 2px 0;
  font-size: .76rem;
  font-weight: 700;
  line-height: 1.55;
  text-align: start;
}
#client-registration-panel .client-reg-validation[hidden] {
  display: none !important;
}
#client-registration-panel .client-reg-validation.is-valid {
  color: #76d8a0;
}
#client-registration-panel .client-reg-validation.is-invalid {
  color: #ff8585;
}
#client-registration-panel[dir="rtl"] .optional-tag {
  direction: rtl;
}
#standalone-login-form[dir="rtl"] {
  direction: rtl !important;
  text-align: right !important;
}
#standalone-login-form[dir="rtl"] .field-group,
#standalone-login-form[dir="rtl"] .form-group,
#standalone-login-form[dir="rtl"] .form-row,
#standalone-login-form[dir="rtl"] label,
#standalone-login-form[dir="rtl"] .field-label {
  direction: rtl !important;
  text-align: right !important;
}
#standalone-login-form[dir="rtl"] input:not([type="email"]) {
  direction: rtl !important;
  text-align: right !important;
}
#standalone-login-form[dir="rtl"] input[type="email"] {
  direction: ltr !important;
  text-align: right !important;
}
</style>
"""


_CLIENT_AUTH_ARABIC_FIX_SCRIPT = r"""
<script id="client-auth-arabic-presentation-script">
(() => {
  if (window.__clientAuthArabicPresentationInstalled) return;
  window.__clientAuthArabicPresentationInstalled = true;

  const body = document.getElementById('client-modal-body');
  if (!body) return;

  const copy = {
    ar: {
      switchMessage: 'جديد في الحلاق حسان؟',
      createAccount: 'إنشاء حساب',
      loginTitle: 'تسجيل الدخول',
      registerTitle: 'إنشاء حساب',
      loginSubtitle: 'سجّل الدخول برقم هاتفك لمتابعة حجوزاتك وإدارة مواعيدك.',
      registerSubtitle: 'أنشئ حسابك لإدارة حجوزاتك ومتابعة مواعيدك بسهولة.',
      name: 'الاسم الكامل',
      phone: 'رقم الهاتف',
      confirmPhone: 'تأكيد رقم الهاتف',
      email: 'البريد الإلكتروني',
      optional: 'اختياري',
      password: 'كلمة المرور',
      confirmPassword: 'تأكيد كلمة المرور',
      namePlaceholder: 'أدخل اسمك الكامل',
      phonePlaceholder: 'أدخل رقم هاتفك',
      confirmPhonePlaceholder: 'أعد إدخال رقم هاتفك',
      emailPlaceholder: 'أدخل بريدك الإلكتروني',
      passwordPlaceholder: 'أدخل كلمة المرور (4 أحرف على الأقل)',
      confirmPasswordPlaceholder: 'أعد إدخال كلمة المرور',
      back: 'لديك حساب بالفعل؟ سجّل الدخول',
      submitting: 'جارٍ إنشاء الحساب...',
      phoneValid: '✓ رقم الهاتف صحيح',
      phoneInvalid: '✕ رقم الهاتف غير صحيح. أدخل 10 أرقام تبدأ بـ 0.',
      phonesMatch: '✓ رقما الهاتف متطابقان',
      phonesMismatch: '✕ رقما الهاتف غير متطابقين',
      passwordValid: '✓ كلمة المرور صحيحة',
      passwordInvalid: '✕ يجب أن تتكون كلمة المرور من 4 أحرف على الأقل.',
      passwordsMatch: '✓ كلمتا المرور متطابقتان',
      passwordsMismatch: '✕ كلمتا المرور غير متطابقتين',
      errors: {
        'Please enter your full name.': 'يرجى إدخال الاسم الكامل.',
        'Enter a valid 10-digit phone number starting with 0.': 'أدخل رقم هاتف صحيحًا من 10 أرقام يبدأ بالرقم 0.',
        'The phone numbers do not match.': 'رقما الهاتف غير متطابقين.',
        'Please enter a valid email address.': 'يرجى إدخال بريد إلكتروني صحيح.',
        'Your password must contain at least 4 characters.': 'يجب أن تتكون كلمة المرور من 4 أحرف على الأقل.',
        'The passwords do not match.': 'كلمتا المرور غير متطابقتين.',
        'Could not create your account. Please try again.': 'تعذّر إنشاء حسابك. يرجى المحاولة مرة أخرى.',
        'Your account was created, but sign-in could not be completed. Please sign in.': 'تم إنشاء حسابك، لكن تعذّر تسجيل الدخول تلقائيًا. يرجى تسجيل الدخول.',
        'Your browser blocked account sign-in storage. Please allow site storage and try again.': 'منع المتصفح حفظ بيانات تسجيل الدخول. اسمح بتخزين بيانات الموقع ثم حاول مجددًا.'
      }
    },
    fr: {
      switchMessage: 'Nouveau chez le coiffeur Hacen ?',
      createAccount: 'Créer un compte',
      loginTitle: 'Se connecter',
      registerTitle: 'Créer un compte',
      loginSubtitle: 'Connectez-vous avec votre numéro de téléphone pour gérer vos réservations.',
      registerSubtitle: 'Créez votre compte pour gérer vos réservations et suivre vos rendez-vous.',
      name: 'Nom complet',
      phone: 'Numéro de téléphone',
      confirmPhone: 'Confirmer le numéro de téléphone',
      email: 'Adresse e-mail',
      optional: 'Facultatif',
      password: 'Mot de passe',
      confirmPassword: 'Confirmer le mot de passe',
      namePlaceholder: 'Saisissez votre nom complet',
      phonePlaceholder: 'Saisissez votre numéro de téléphone',
      confirmPhonePlaceholder: 'Saisissez à nouveau votre numéro',
      emailPlaceholder: 'you@example.com',
      passwordPlaceholder: '4 caractères minimum',
      confirmPasswordPlaceholder: 'Saisissez à nouveau votre mot de passe',
      back: 'Vous avez déjà un compte ? Se connecter',
      submitting: 'Création du compte...',
      phoneValid: '✓ Numéro de téléphone valide',
      phoneInvalid: '✕ Saisissez 10 chiffres commençant par 0.',
      phonesMatch: '✓ Les numéros correspondent',
      phonesMismatch: '✕ Les numéros ne correspondent pas',
      passwordValid: '✓ Mot de passe valide',
      passwordInvalid: '✕ Le mot de passe doit contenir au moins 4 caractères.',
      passwordsMatch: '✓ Les mots de passe correspondent',
      passwordsMismatch: '✕ Les mots de passe ne correspondent pas',
      errors: {}
    },
    en: {
      switchMessage: 'New to Barber Hacen?',
      createAccount: 'Create Account',
      loginTitle: 'Client Account & Bookings',
      registerTitle: 'Create Account',
      loginSubtitle: 'Sign in with your phone number to manage your bookings and appointments.',
      registerSubtitle: 'Create your client account to manage your bookings.',
      name: 'Full Name',
      phone: 'Phone Number',
      confirmPhone: 'Confirm Phone Number',
      email: 'Email Address',
      optional: 'Optional',
      password: 'Password',
      confirmPassword: 'Confirm Password',
      namePlaceholder: 'Enter your full name',
      phonePlaceholder: 'e.g. 0551234567',
      confirmPhonePlaceholder: 'Re-enter your phone number',
      emailPlaceholder: 'you@example.com',
      passwordPlaceholder: 'At least 4 characters',
      confirmPasswordPlaceholder: 'Re-enter your password',
      back: 'Already have an account? Sign in',
      submitting: 'Creating account...',
      phoneValid: '✓ Phone number is valid',
      phoneInvalid: '✕ Enter 10 digits starting with 0.',
      phonesMatch: '✓ Phone numbers match',
      phonesMismatch: '✕ Phone numbers do not match',
      passwordValid: '✓ Password is valid',
      passwordInvalid: '✕ Password must contain at least 4 characters.',
      passwordsMatch: '✓ Passwords match',
      passwordsMismatch: '✕ Passwords do not match',
      errors: {}
    }
  };

  const getLocale = () => {
    const lang = (document.documentElement.lang || 'en').toLowerCase();
    return lang.startsWith('ar') ? 'ar' : lang.startsWith('fr') ? 'fr' : 'en';
  };
  const setText = (element, value) => {
    if (element && element.textContent !== value) element.textContent = value;
  };

  const modal = document.getElementById('client-modal') || body.closest('[role="dialog"]') || body.parentElement;
  const findModalHeading = () => {
    if (!modal) return null;
    const selector = '[data-client-auth-heading], #client-modal-title, .modal-header .modal-title, .modal-header h1, .modal-header h2, .modal-header h3, .sheet-title';
    let heading = modal.querySelector(selector);
    if (!heading) {
      const header = modal.querySelector('.modal-header');
      if (header) {
        heading = Array.from(header.querySelectorAll('h1,h2,h3,[class*="title"]'))
          .find((element) => !element.closest('button,a') && (element.textContent || '').trim());
      }
    }
    if (heading) heading.setAttribute('data-client-auth-heading', 'true');
    return heading;
  };

  const setHeadingText = (heading, value) => {
    if (!heading) return;
    const known = ['حساب العميل والحجوزات', 'Client Account & Bookings', 'Create Account', 'إنشاء حساب', 'تسجيل الدخول'];
    const leaf = Array.from(heading.querySelectorAll('span'))
      .find((element) => element.children.length === 0 && (element.textContent || '').trim());
    if (leaf && known.includes(leaf.textContent.trim())) {
      setText(leaf, value);
      return;
    }
    const directText = Array.from(heading.childNodes)
      .find((node) => node.nodeType === Node.TEXT_NODE && (node.textContent || '').trim());
    if (directText) {
      if (directText.textContent.trim() !== value) directText.textContent = value;
      return;
    }
    if (leaf) {
      setText(leaf, value);
      return;
    }
    setText(heading, value);
  };

  const statusElement = (group, key) => {
    let element = group.querySelector('[data-client-validation="' + key + '"]');
    if (!element) {
      element = document.createElement('small');
      element.className = 'client-reg-validation';
      element.setAttribute('data-client-validation', key);
      element.setAttribute('aria-live', 'polite');
      element.hidden = true;
      group.appendChild(element);
    }
    return element;
  };

  const setStatus = (element, message, valid) => {
    if (!element) return;
    element.hidden = !message;
    element.classList.toggle('is-valid', Boolean(message) && Boolean(valid));
    element.classList.toggle('is-invalid', Boolean(message) && !valid);
    setText(element, message || '');
  };

  const localizeErrors = (panel, t, locale) => {
    const box = panel.querySelector('#client-registration-error');
    if (!box) return;
    box.querySelectorAll('.form-error-banner').forEach((element) => {
      if (!element.dataset.originalClientError) {
        element.dataset.originalClientError = (element.textContent || '').trim();
      }
      const original = element.dataset.originalClientError;
      const translated = locale === 'ar' ? (t.errors[original] || original) : original;
      setText(element, translated);
    });
  };

  const apply = () => {
    const locale = getLocale();
    const t = copy[locale];
    const isArabic = locale === 'ar';
    const panel = body.querySelector('#client-registration-panel');
    const loginForm = body.querySelector('#standalone-login-form');
    const switcher = body.querySelector('.client-auth-switch');

    if (switcher) {
      switcher.dir = isArabic ? 'rtl' : 'ltr';
      setText(switcher.querySelector('span'), t.switchMessage);
      setText(switcher.querySelector('#client-create-account'), t.createAccount);
    }

    if (loginForm) {
      loginForm.dir = isArabic ? 'rtl' : 'ltr';
      const loginSubtitle = loginForm.querySelector('.sheet-subtitle') ||
        (!panel ? body.querySelector('.sheet-subtitle') : null);
      setText(loginSubtitle, t.loginSubtitle);
      if (loginSubtitle) {
        loginSubtitle.classList.toggle('client-auth-title-tajawal', isArabic);
        loginSubtitle.dir = isArabic ? 'rtl' : 'ltr';
      }

      // Localize the standalone login controls and their placeholders without
      // altering any of the original form submit or authentication listeners.
      loginForm.querySelectorAll('input:not([type="hidden"])').forEach((input) => {
        const type = (input.type || '').toLowerCase();
        const fieldIdentity = ((input.id || '') + ' ' + (input.name || '') + ' ' + (input.autocomplete || '')).toLowerCase();
        const isPassword = type === 'password' || fieldIdentity.includes('password');
        const isEmail = type === 'email' || fieldIdentity.includes('email');
        const isPhone = type === 'tel' || fieldIdentity.includes('phone') || input.autocomplete === 'tel';
        const group = input.closest('.field-group, .form-group, .form-row') || input.parentElement;
        if (group) {
          group.dir = isArabic ? 'rtl' : 'ltr';
          const label = group.querySelector('label') ||
            (input.id ? loginForm.querySelector('label[for="' + input.id + '"]') : null);
          if (label) {
            if (label.dataset.clientAuthOriginalText === undefined) {
              label.dataset.clientAuthOriginalText = (label.textContent || '').trim();
            }
            const originalLabel = label.dataset.clientAuthOriginalText;
            const arabicLabel = isPassword ? 'كلمة المرور' : isEmail ? 'البريد الإلكتروني' : isPhone ? 'رقم الهاتف' : originalLabel;
            setText(label, isArabic ? arabicLabel : originalLabel);
            label.dir = isArabic ? 'rtl' : 'ltr';
          }
        }
        if (input.dataset.clientAuthOriginalPlaceholder === undefined) {
          input.dataset.clientAuthOriginalPlaceholder = input.getAttribute('placeholder') || '';
        }
        if (isArabic) {
          const placeholder = isPassword ? 'أدخل كلمة المرور' : isEmail ? 'أدخل بريدك الإلكتروني' : isPhone ? 'أدخل رقم هاتفك' : input.dataset.clientAuthOriginalPlaceholder;
          if (placeholder && input.getAttribute('placeholder') !== placeholder) input.setAttribute('placeholder', placeholder);
          input.dir = isEmail ? 'ltr' : 'rtl';
        } else {
          const originalPlaceholder = input.dataset.clientAuthOriginalPlaceholder;
          if (input.getAttribute('placeholder') !== originalPlaceholder) input.setAttribute('placeholder', originalPlaceholder);
          input.dir = 'ltr';
        }
      });
    }

    if (panel) {
      panel.dir = isArabic ? 'rtl' : 'ltr';
      const subtitle = panel.querySelector('.sheet-subtitle');
      setText(subtitle, t.registerSubtitle);
      if (subtitle) subtitle.classList.toggle('client-auth-title-tajawal', isArabic);

      const fieldLabels = [
        ['#client-reg-name', t.name],
        ['#client-reg-phone', t.phone],
        ['#client-reg-phone-confirm', t.confirmPhone],
        ['#client-reg-password', t.password],
        ['#client-reg-password-confirm', t.confirmPassword]
      ];
      fieldLabels.forEach(([inputSelector, labelText]) => {
        const input = panel.querySelector(inputSelector);
        const label = input && panel.querySelector('label[for="' + input.id + '"]');
        setText(label, labelText);
        if (label) label.dir = isArabic ? 'rtl' : 'ltr';
      });

      const emailInput = panel.querySelector('#client-reg-email');
      const emailLabel = emailInput && panel.querySelector('label[for="client-reg-email"]');
      if (emailLabel) {
        const optional = emailLabel.querySelector('.optional-tag');
        if (optional) {
          const textNode = Array.from(emailLabel.childNodes).find((node) => node.nodeType === Node.TEXT_NODE);
          if (textNode) {
            if (textNode.textContent !== t.email + ' ') textNode.textContent = t.email + ' ';
          } else {
            emailLabel.insertBefore(document.createTextNode(t.email + ' '), optional);
          }
          setText(optional, t.optional);
        } else {
          setText(emailLabel, t.email);
        }
        emailLabel.dir = isArabic ? 'rtl' : 'ltr';
      }

      const placeholders = [
        ['#client-reg-name', t.namePlaceholder],
        ['#client-reg-phone', t.phonePlaceholder],
        ['#client-reg-phone-confirm', t.confirmPhonePlaceholder],
        ['#client-reg-email', t.emailPlaceholder],
        ['#client-reg-password', t.passwordPlaceholder],
        ['#client-reg-password-confirm', t.confirmPasswordPlaceholder]
      ];
      placeholders.forEach(([selector, value]) => {
        const input = panel.querySelector(selector);
        if (input) {
          if (input.getAttribute('placeholder') !== value) input.setAttribute('placeholder', value);
          input.dir = isArabic && !['#client-reg-phone', '#client-reg-phone-confirm', '#client-reg-email'].includes(selector) ? 'rtl' : 'ltr';
        }
      });

      const submit = panel.querySelector('#client-registration-submit');
      setText(submit, submit && submit.disabled ? t.submitting : t.createAccount);
      setText(panel.querySelector('#client-registration-back'), t.back);
      localizeErrors(panel, t, locale);

      const phone = panel.querySelector('#client-reg-phone');
      const confirm = panel.querySelector('#client-reg-phone-confirm');
      if (phone && confirm) {
        const phoneGroup = phone.closest('.field-group');
        const confirmGroup = confirm.closest('.field-group');
        const phoneStatus = phoneGroup && statusElement(phoneGroup, 'phone');
        const confirmStatus = confirmGroup && statusElement(confirmGroup, 'confirm-phone');

        const updateValidation = () => {
          const phoneValue = phone.value.trim();
          const confirmValue = confirm.value.trim();
          const validPhone = /^0[0-9]{9}$/.test(phoneValue);
          setStatus(
            phoneStatus,
            phoneValue ? (validPhone ? t.phoneValid : t.phoneInvalid) : '',
            validPhone
          );
          const matches = Boolean(phoneValue && confirmValue && validPhone && phoneValue === confirmValue);
          setStatus(
            confirmStatus,
            confirmValue ? (matches ? t.phonesMatch : t.phonesMismatch) : '',
            matches
          );
        };

        if (phone.dataset.clientValidationBound !== '1') {
          phone.addEventListener('input', updateValidation);
          phone.dataset.clientValidationBound = '1';
        }
        if (confirm.dataset.clientValidationBound !== '1') {
          confirm.addEventListener('input', updateValidation);
          confirm.dataset.clientValidationBound = '1';
        }
        updateValidation();
      }

      const passwordInput = panel.querySelector('#client-reg-password');
      const passwordConfirmInput = panel.querySelector('#client-reg-password-confirm');
      if (passwordInput && passwordConfirmInput) {
        const passwordGroup = passwordInput.closest('.field-group');
        const passwordConfirmGroup = passwordConfirmInput.closest('.field-group');
        const passwordStatus = passwordGroup && statusElement(passwordGroup, 'password');
        const passwordConfirmStatus = passwordConfirmGroup && statusElement(passwordConfirmGroup, 'confirm-password');

        const updatePasswordValidation = () => {
          const passwordValue = passwordInput.value;
          const confirmValue = passwordConfirmInput.value;
          const validPassword = passwordValue.length >= 4;

          setStatus(
            passwordStatus,
            passwordValue ? (validPassword ? t.passwordValid : t.passwordInvalid) : '',
            validPassword
          );

          const passwordsMatch = Boolean(confirmValue && validPassword && passwordValue === confirmValue);
          setStatus(
            passwordConfirmStatus,
            confirmValue ? (passwordsMatch ? t.passwordsMatch : t.passwordsMismatch) : '',
            passwordsMatch
          );
        };

        if (passwordInput.dataset.clientPasswordValidationBound !== '1') {
          passwordInput.addEventListener('input', updatePasswordValidation);
          passwordInput.dataset.clientPasswordValidationBound = '1';
        }
        if (passwordConfirmInput.dataset.clientPasswordValidationBound !== '1') {
          passwordConfirmInput.addEventListener('input', updatePasswordValidation);
          passwordConfirmInput.dataset.clientPasswordValidationBound = '1';
        }
        updatePasswordValidation();
      }
    }

    const heading = findModalHeading();
    if (heading && (panel || loginForm)) {
      setHeadingText(heading, panel ? t.registerTitle : (locale === 'ar' ? 'تسجيل الدخول' : locale === 'fr' ? 'Se connecter' : 'Log in'));
      heading.classList.toggle('client-auth-title-tajawal', isArabic);
      heading.dir = isArabic ? 'rtl' : 'ltr';
    }
  };

  const observer = new MutationObserver(apply);
  observer.observe(body, { childList: true, subtree: true, characterData: true });
  const languageObserver = new MutationObserver(apply);
  languageObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  apply();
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
  display: none !important;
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
                '<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#D99A18"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="الحلاق حسان"><link rel="apple-touch-icon" sizes="192x192" href="/client-icon-192.png?v=black-scissors-2">' + _CLIENT_AUTH_MOBILE_STYLE + _CLIENT_AUTH_ARABIC_FIX_STYLE + '</head>',
                1,
            )
        if "</body>" in html:
            html = html.replace("</body>", _CUSTOMER_HEADER_SCRIPT + _QAZA_NOTICE_SCRIPT + _CLIENT_PWA_SCRIPT + _CLIENT_AUTH_REGISTER_SCRIPT + _CLIENT_AUTH_ARABIC_FIX_SCRIPT + "</body>", 1)
        else:
            html += _CUSTOMER_HEADER_SCRIPT + _CLIENT_PWA_SCRIPT + _CLIENT_AUTH_REGISTER_SCRIPT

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
            barber_push_result = await _send_barber_push({
                "title": "New booking · Barber Hacen",
                "body": "A new appointment was booked for " + booking_date + " at " + booking_time + ".",
                "url": "/barber",
                "tag": "barber-booking-" + reference,
                "vibrate": [300, 120, 300, 120, 650],
            })
            _barber_push_logger.info(
                "New booking barber push result: booking_id=%s sent=%s total=%s configured=%s",
                booking.get("id"), barber_push_result.get("sent", 0),
                barber_push_result.get("total", 0), barber_push_result.get("configured", False),
            )
            try:
                thank_you_result = await _send_client_booking_thank_you_now(booking)
                _barber_push_logger.info(
                    "Immediate booking thank-you result: booking_id=%s sent=%s total=%s configured=%s",
                    booking.get("id"), thank_you_result.get("sent", 0),
                    thank_you_result.get("total", 0), thank_you_result.get("configured", False),
                )
            except Exception:
                _barber_push_logger.exception(
                    "Booking was saved but immediate client thank-you push failed: booking_id=%s",
                    booking.get("id"),
                )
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


import re as _barber_cancel_re
from zoneinfo import ZoneInfo as _barber_cancel_zoneinfo


def _ensure_booking_cancellation_push_schema():
    with _barber_push_db.get_connection() as conn:
        if _barber_push_db.is_postgres():
            conn.execute("""
                CREATE TABLE IF NOT EXISTS booking_cancellation_push_events (
                    booking_id BIGINT PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
                    cancelled_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    sent_at TEXT,
                    sent_count INTEGER NOT NULL DEFAULT 0,
                    delivery_status TEXT NOT NULL DEFAULT 'pending'
                )
            """)
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS booking_cancellation_push_events (
                    booking_id INTEGER PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
                    cancelled_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    sent_at TEXT,
                    sent_count INTEGER NOT NULL DEFAULT 0,
                    delivery_status TEXT NOT NULL DEFAULT 'pending'
                )
            """)


async def _send_client_booking_cancelled_push(booking):
    client_id = booking.get("client_id")
    if not client_id:
        return {"configured": True, "sent": 0, "total": 0}

    public_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PUBLIC_KEY", "").strip()
    private_key = _barber_os.environ.get("BARBER_PUSH_VAPID_PRIVATE_KEY", "").strip()
    private_key = private_key.replace("\\n", "\n")
    if not public_key or not private_key or not _barber_vapid_key_pair_matches(public_key, private_key):
        return {"configured": False, "sent": 0, "total": 0}

    _ensure_client_push_schema()
    with _barber_push_db.get_connection() as conn:
        rows = conn.execute("""
            SELECT id, subscription_json, locale
            FROM client_push_subscriptions
            WHERE user_id = ?
            ORDER BY id ASC
        """, (client_id,)).fetchall()
    subscriptions = [dict(row) for row in rows]
    if not subscriptions:
        return {"configured": True, "sent": 0, "total": 0}

    private_key_path = None
    sent = 0
    try:
        with _barber_tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".pem", prefix="client-cancel-vapid-", delete=False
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
            except Exception:
                continue

            locale = _client_push_locale(row.get("locale", "ar"))
            appointment = _client_push_appointment_label(
                booking.get("booking_date", ""),
                booking.get("booking_time", ""),
                locale,
            )
            note = str(booking.get("barber_note") or "").strip()
            if locale == "ar":
                title = "❌ تم إلغاء موعدك لدى BarberDZ"
                body = "نعتذر، تم إلغاء موعدك " + appointment + "."
                if note:
                    body += " السبب: " + note
            elif locale == "fr":
                title = "❌ Votre rendez-vous est annulé"
                body = "Nous sommes désolés, votre rendez-vous " + appointment + " a été annulé."
                if note:
                    body += " Motif : " + note
            else:
                title = "❌ Your BarberDZ appointment was cancelled"
                body = "We're sorry, your appointment " + appointment + " has been cancelled."
                if note:
                    body += " Reason: " + note

            ok, is_expired = await _client_push_send_subscription(
                subscription,
                {
                    "title": title,
                    "body": body,
                    "url": "/",
                    "tag": "barberdz-booking-cancelled-" + str(booking.get("id")),
                    "booking_id": booking.get("id"),
                    "event": "booking_cancelled",
                    "icon": "/booking-cancelled.svg",
                    "badge": "/booking-cancelled.svg",
                    "renotify": True,
                    "requireInteraction": True,
                    "vibrate": [350, 140, 350, 140, 700],
                },
                private_key_path,
            )
            if ok:
                sent += 1
            if is_expired:
                with _barber_push_db.get_connection() as conn:
                    conn.execute(
                        "DELETE FROM client_push_subscriptions WHERE id = ?",
                        (row["id"],),
                    )
    finally:
        if private_key_path:
            try:
                _barber_os.unlink(private_key_path)
            except Exception:
                pass

    return {"configured": True, "sent": sent, "total": len(subscriptions)}


@app.get("/booking-cancelled.svg")
async def _booking_cancelled_notification_icon():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
      <rect x="4" y="4" width="120" height="120" rx="30" fill="#C62828"/>
      <circle cx="64" cy="64" r="39" fill="none" stroke="#FFFFFF" stroke-width="9"/>
      <path d="M49 49 79 79M79 49 49 79" fill="none" stroke="#FFFFFF" stroke-width="10" stroke-linecap="round"/>
    </svg>"""
    return _BarberUIResponse(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.middleware("http")
async def _booking_cancellation_push_middleware(request: _BarberRequest, call_next):
    path = request.url.path.rstrip("/") or "/"
    client_match = _barber_cancel_re.fullmatch(r"/api/bookings/([0-9]+)/client-cancel", path)
    barber_match = _barber_cancel_re.fullmatch(r"/api/barber/bookings/([0-9]+)/cancel", path)

    cancelled_by = "client" if client_match else "barber" if barber_match else ""
    booking_id = int((client_match or barber_match).group(1)) if (client_match or barber_match) else None
    before_status = ""

    if request.method == "POST" and booking_id:
        try:
            with _barber_push_db.get_connection() as conn:
                before = conn.execute(
                    "SELECT status FROM bookings WHERE id = ?",
                    (booking_id,),
                ).fetchone()
            before_status = str(before["status"] or "").lower() if before else ""
        except Exception:
            _barber_push_logger.exception("Could not read booking state before cancellation push handling.")

    response = await call_next(request)
    if not (request.method == "POST" and booking_id and before_status == "confirmed"):
        return response
    if response.status_code < 200 or response.status_code >= 300:
        return response

    response_body = getattr(response, "body", None)
    rebuild_response = response_body is None
    if rebuild_response:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
        response_body = b"".join(chunks)

    try:
        result = _barber_json.loads(response_body.decode("utf-8"))
        if not isinstance(result, dict) or result.get("ok") is not True:
            if rebuild_response:
                headers = {
                    key: value for key, value in response.headers.items()
                    if key.lower() not in {"content-length", "content-encoding", "transfer-encoding"}
                }
                return _BarberUIResponse(
                    content=response_body,
                    status_code=response.status_code,
                    headers=headers,
                    background=getattr(response, "background", None),
                    media_type=response.media_type,
                )
            return response

        with _barber_push_db.get_connection() as conn:
            row = conn.execute("""
                SELECT id, client_id, booking_date, booking_time, status, ref_code, barber_note
                FROM bookings
                WHERE id = ?
            """, (booking_id,)).fetchone()
        booking = dict(row) if row else None
        expected_status = "cancelled_by_client" if cancelled_by == "client" else "cancelled_by_barber"
        if not booking or str(booking.get("status", "")).lower() != expected_status:
            if rebuild_response:
                headers = {
                    key: value for key, value in response.headers.items()
                    if key.lower() not in {"content-length", "content-encoding", "transfer-encoding"}
                }
                return _BarberUIResponse(
                    content=response_body,
                    status_code=response.status_code,
                    headers=headers,
                    background=getattr(response, "background", None),
                    media_type=response.media_type,
                )
            return response

        _ensure_booking_cancellation_push_schema()
        created_at = _barber_datetime.now(tz=_barber_cancel_zoneinfo("Africa/Algiers")).isoformat(timespec="seconds")
        with _barber_push_db.get_connection() as conn:
            claim = conn.execute("""
                INSERT INTO booking_cancellation_push_events
                    (booking_id, cancelled_by, created_at, sent_at, sent_count, delivery_status)
                VALUES (?, ?, ?, NULL, 0, 'pending')
                ON CONFLICT (booking_id) DO NOTHING
            """, (booking_id, cancelled_by, created_at))
            claimed = getattr(claim, "rowcount", 0) == 1

        if claimed:
            try:
                if cancelled_by == "client":
                    reference = str(booking.get("ref_code") or booking_id)
                    push_result = await _send_barber_push({
                        "title": "❌ Booking cancelled",
                        "body": "The client cancelled booking " + reference + " for "
                                + str(booking.get("booking_date") or "") + " at "
                                + str(booking.get("booking_time") or "") + ".",
                        "url": "/barber",
                        "tag": "barber-booking-cancelled-" + str(booking_id),
                        "event": "booking_cancelled",
                        "icon": "/booking-cancelled.svg",
                        "badge": "/booking-cancelled.svg",
                        "renotify": True,
                        "requireInteraction": True,
                        "vibrate": [350, 140, 350, 140, 700],
                    })
                else:
                    push_result = await _send_client_booking_cancelled_push(booking)

                sent_count = int(push_result.get("sent", 0) or 0)
                delivery_status = "sent" if sent_count else (
                    "not_configured" if not push_result.get("configured", False) else "no_active_subscription"
                )
                with _barber_push_db.get_connection() as conn:
                    conn.execute("""
                        UPDATE booking_cancellation_push_events
                        SET sent_at = ?, sent_count = ?, delivery_status = ?
                        WHERE booking_id = ?
                    """, (
                        _barber_datetime.now(tz=_barber_cancel_zoneinfo("Africa/Algiers")).isoformat(timespec="seconds"),
                        sent_count,
                        delivery_status,
                        booking_id,
                    ))
                _barber_push_logger.info(
                    "Booking cancellation push result: booking_id=%s cancelled_by=%s sent=%s status=%s",
                    booking_id, cancelled_by, sent_count, delivery_status,
                )
            except Exception:
                _barber_push_logger.exception(
                    "Booking was cancelled but its cancellation push failed: booking_id=%s cancelled_by=%s",
                    booking_id, cancelled_by,
                )
                with _barber_push_db.get_connection() as conn:
                    conn.execute("""
                        UPDATE booking_cancellation_push_events
                        SET delivery_status = 'error'
                        WHERE booking_id = ?
                    """, (booking_id,))
    except Exception:
        _barber_push_logger.exception(
            "Cancellation push processing failed without changing the booking result: booking_id=%s",
            booking_id,
        )

    if rebuild_response:
        headers = {
            key: value
            for key, value in response.headers.items()
            if key.lower() not in {"content-length", "content-encoding", "transfer-encoding"}
        }
        return _BarberUIResponse(
            content=response_body,
            status_code=response.status_code,
            headers=headers,
            background=getattr(response, "background", None),
            media_type=response.media_type,
        )
    return response


def _barberdz_seed_secondary_admin():
    if getattr(module, "_barberdz_admin_seed_ready", False):
        return
    original_init_db = module.init_db
    admin_email = "admin@lumiere.atelier"
    admin_phone = "ADMIN-001"
    admin_hash = "8847586adeb7acc210542e8b0f041830$b9aa6928f3255993e70643acaea4b79820f76d3bacc45dc827082cceb84ed1c6"

    def init_db_with_admin():
        original_init_db()
        with _barber_push_db.get_connection() as conn:
            existing = conn.execute(
                "SELECT id, role FROM users WHERE lower(email) = lower(?) OR phone = ? LIMIT 1",
                (admin_email, admin_phone),
            ).fetchone()
            if existing:
                if str(existing["role"]).lower() != "admin":
                    raise RuntimeError("Reserved admin account identifier conflicts with a non-admin user.")
                return
            conn.execute(
                "INSERT INTO users (phone,email,password_hash,role,full_name,created_at) VALUES (?,?,?,'admin',?,?)",
                (admin_phone, admin_email, admin_hash, "Lumiere Admin", _barber_datetime.now().isoformat(timespec="seconds")),
            )

    module.init_db = init_db_with_admin
    module._barberdz_admin_seed_ready = True


_barberdz_seed_secondary_admin()
_barberdz_server = module.legacy_handlers


def _barberdz_require_staff(request):
    user = _barberdz_server.require_user(request)
    if user.get("role") not in {"barber", "admin"}:
        raise _barberdz_server.web.HTTPForbidden(
            text=_barberdz_server.json.dumps({"ok": False, "error": "Staff privileges required."}),
            content_type="application/json",
        )
    return user


_barberdz_server.require_barber = _barberdz_require_staff


def _barberdz_require_admin(request):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    token = token or request.cookies.get("lumiere_token", "")
    user = _barber_push_db.get_user_by_token(token)
    if not user:
        raise _BarberHTTPException(status_code=401, detail="Authentication required.")
    if user.get("role") != "admin":
        raise _BarberHTTPException(status_code=403, detail="Admin privileges required.")
    return user


@app.post("/api/auth/staff-login")
async def _barberdz_staff_login(request: _BarberRequest):
    try:
        data = await request.json()
    except Exception:
        data = {}
    identifier = str((data or {}).get("identifier", (data or {}).get("phone", ""))).strip()
    password = str((data or {}).get("password", ""))
    if not identifier or not password:
        return _BarberJSONResponse({"ok": False, "error": "Staff ID/email and password are required."}, status_code=400)
    normalized_phone = _barber_push_db.normalize_phone(identifier)
    with _barber_push_db.get_connection() as conn:
        row = conn.execute(
            "SELECT id,phone,email,password_hash,role,full_name,created_at FROM users "
            "WHERE role IN ('barber','admin') AND (phone = ? OR lower(email) = lower(?) OR (lower(?) = 'barber' AND role = 'barber')) "
            "ORDER BY CASE WHEN role = 'barber' THEN 0 ELSE 1 END LIMIT 1",
            (normalized_phone, identifier, identifier),
        ).fetchone()
        if not row or not _barber_push_db.verify_password(password, row["password_hash"]):
            return _BarberJSONResponse({"ok": False, "error": "Invalid staff credentials."}, status_code=401)
        token = _barber_push_db.create_session(conn, row["id"])
    user = {
        "id": row["id"], "phone": row["phone"], "email": row["email"],
        "role": row["role"], "full_name": row["full_name"], "created_at": row["created_at"],
    }
    response = _BarberJSONResponse({"ok": True, "token": token, "user": user})
    response.set_cookie(
        "lumiere_token", token, max_age=14 * 86400, path="/", samesite="Lax",
        httponly=True,
        secure=(_barber_os.environ.get("VERCEL") == "1" or _barber_os.environ.get("APP_ENV") == "production"),
    )
    return response


@app.get("/api/admin/accounts")
async def _barberdz_admin_list_accounts(request: _BarberRequest):
    _barberdz_require_admin(request)
    with _barber_push_db.get_connection() as conn:
        rows = conn.execute(
            "SELECT u.id,u.full_name,u.phone,u.email,u.created_at,"
            "(SELECT COUNT(*) FROM bookings b WHERE b.client_id = u.id) AS booking_count "
            "FROM users u WHERE u.role = 'client' ORDER BY u.created_at DESC,u.id DESC"
        ).fetchall()
    return _BarberJSONResponse({"ok": True, "accounts": [dict(row) for row in rows]})


@app.delete("/api/admin/accounts/{account_id}")
async def _barberdz_admin_delete_account(account_id: int, request: _BarberRequest):
    _barberdz_require_admin(request)
    if account_id <= 0:
        raise _BarberHTTPException(status_code=400, detail="Invalid customer account.")
    _ensure_client_push_schema()
    _ensure_booking_cancellation_push_schema()
    with _barber_push_db.get_connection() as conn:
        account = conn.execute("SELECT id,role FROM users WHERE id = ?", (account_id,)).fetchone()
        if not account or account["role"] != "client":
            raise _BarberHTTPException(status_code=404, detail="Customer account not found.")
        count_row = conn.execute("SELECT COUNT(*) AS total FROM bookings WHERE client_id = ?", (account_id,)).fetchone()
        booking_count = int(count_row["total"] or 0)
        conn.execute("DELETE FROM client_push_reminder_events WHERE booking_id IN (SELECT id FROM bookings WHERE client_id = ?)", (account_id,))
        conn.execute("DELETE FROM client_push_confirmation_events WHERE booking_id IN (SELECT id FROM bookings WHERE client_id = ?)", (account_id,))
        conn.execute("DELETE FROM booking_cancellation_push_events WHERE booking_id IN (SELECT id FROM bookings WHERE client_id = ?)", (account_id,))
        subscriptions = conn.execute("DELETE FROM client_push_subscriptions WHERE user_id = ?", (account_id,))
        deleted_subscriptions = max(0, int(getattr(subscriptions, "rowcount", 0) or 0))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (account_id,))
        conn.execute("DELETE FROM bookings WHERE client_id = ?", (account_id,))
        deleted = conn.execute("DELETE FROM users WHERE id = ? AND role = 'client'", (account_id,))
        if int(getattr(deleted, "rowcount", 0) or 0) != 1:
            raise _BarberHTTPException(status_code=404, detail="Customer account no longer exists.")
    return _BarberJSONResponse({
        "ok": True, "deleted_account_id": account_id,
        "deleted_bookings": booking_count, "deleted_subscriptions": deleted_subscriptions,
    })


def _patch_barber_admin_dashboard_assets():
    root = Path("/tmp/lumiere-barber-runtime")
    app_js_path = root / "static" / "js" / "app.js"
    api_js_path = root / "static" / "js" / "api.js"
    css_path = root / "static" / "css" / "styles.css"
    if not app_js_path.is_file() or not api_js_path.is_file():
        raise RuntimeError("Admin dashboard assets are missing.")
    js = app_js_path.read_text(encoding="utf-8")

    def replace_segment(text, start, end, old, new, label):
        a = text.index(start)
        b = text.index(end, a + len(start))
        part = text[a:b]
        if old in part:
            if part.count(old) != 1:
                raise RuntimeError("Ambiguous frontend patch anchor: " + label)
            part = part.replace(old, new, 1)
        elif new not in part:
            raise RuntimeError("Missing frontend patch anchor: " + label)
        return text[:a] + part + text[b:]

    old_top = "  } else if (state.user && state.user.role === 'barber') {"
    new_top = "  } else if (state.user && ['barber', 'admin'].includes(state.user.role)) {"
    if old_top in js:
        js = js.replace(old_top, new_top, 1)
    elif new_top not in js:
        raise RuntimeError("Topbar staff role branch not found.")

    js = replace_segment(
        js, "async function openBarberPortal()", "async function refreshBarberData()",
        "if (state.user && state.user.role === 'barber') {",
        "if (state.user && ['barber', 'admin'].includes(state.user.role)) {",
        "staff portal open",
    )
    js = replace_segment(
        js, "function renderBarberModal()", "function buildBarberBookingsHtml()",
        "if (!state.user || state.user.role !== 'barber') {",
        "if (!state.user || !['barber', 'admin'].includes(state.user.role)) {",
        "staff portal render",
    )

    state_old = "  barberCalDays: [],\n};"
    state_new = "  barberCalDays: [],\n  adminAccounts: [],\n  adminAccountsLoading: false,\n  adminAccountsError: '',\n  adminAccountsSearch: '',\n};"
    if state_old in js:
        js = js.replace(state_old, state_new, 1)
    elif "adminAccountsLoading" not in js:
        raise RuntimeError("Dashboard admin state anchor missing.")

    schedule_anchor = 'data-btab="schedule">Closed Days</button>'
    dollar = chr(36)
    tab_expr = dollar + "{state.user.role === 'admin' ? '<button type=\"button\" class=\"barber-tab-btn ' + (state.barberTab === 'accounts' ? 'active' : '') + '\" data-btab=\"accounts\">Customer Accounts</button>' : ''}"
    if schedule_anchor in js and 'data-btab="accounts"' not in js:
        js = js.replace(schedule_anchor, schedule_anchor + "\n      " + tab_expr, 1)

    body_old = (
        "  } else if (state.barberTab === 'services') {\n"
        "    bodyContent = buildBarberServicesHtml();\n"
        "  } else {\n"
        "    bodyContent = buildBarberScheduleHtml();\n"
        "  }"
    )
    body_new = (
        "  } else if (state.barberTab === 'services') {\n"
        "    bodyContent = buildBarberServicesHtml();\n"
        "  } else if (state.barberTab === 'accounts' && state.user.role === 'admin') {\n"
        "    bodyContent = buildBarberAdminAccountsHtml();\n"
        "  } else {\n"
        "    bodyContent = buildBarberScheduleHtml();\n"
        "  }"
    )
    if body_old in js:
        js = js.replace(body_old, body_new, 1)
    elif "bodyContent = buildBarberAdminAccountsHtml();" not in js:
        raise RuntimeError("Dashboard account content branch missing.")

    bind_old = (
        "  if (state.barberTab === 'bookings') bindBarberBookingsEvents();\n"
        "  else if (state.barberTab === 'services') bindBarberServicesEvents();\n"
        "  else bindBarberScheduleEvents();"
    )
    bind_new = (
        "  if (state.barberTab === 'bookings') bindBarberBookingsEvents();\n"
        "  else if (state.barberTab === 'services') bindBarberServicesEvents();\n"
        "  else if (state.barberTab === 'accounts' && state.user.role === 'admin') bindBarberAdminAccountsEvents();\n"
        "  else bindBarberScheduleEvents();"
    )
    if bind_old in js:
        js = js.replace(bind_old, bind_new, 1)
    elif "bindBarberAdminAccountsEvents();" not in js:
        raise RuntimeError("Dashboard account event branch missing.")

    click_old = "      state.barberTab = btn.dataset.btab;\n      renderBarberModal();"
    click_new = (
        "      state.barberTab = btn.dataset.btab;\n"
        "      if (state.barberTab === 'accounts' && state.user.role === 'admin') { loadBarberAdminAccounts(); return; }\n"
        "      renderBarberModal();"
    )
    if click_old in js:
        js = js.replace(click_old, click_new, 1)
    elif "loadBarberAdminAccounts();" not in js:
        raise RuntimeError("Dashboard accounts tab click handler missing.")

    js = js.replace(
        '<label class="field-label" for="barber-id">Barber Phone or ID</label>',
        '<label class="field-label" for="barber-id">Barber phone, ID or admin email</label>', 1
    )
    js = js.replace(
        'placeholder="Enter your barber phone or ID"',
        'placeholder="Enter barber ID or admin email"', 1
    )

    account_js = r'''
async function loadBarberAdminAccounts() {
  state.adminAccountsLoading = true;
  renderBarberModal();
  try {
    const result = await api.adminAccounts();
    state.adminAccounts = Array.isArray(result.accounts) ? result.accounts : [];
    state.adminAccountsError = '';
  } catch (error) {
    state.adminAccountsError = error.message || 'Could not load customer accounts.';
  } finally {
    state.adminAccountsLoading = false;
    renderBarberModal();
  }
}
function buildBarberAdminAccountsHtml() {
  const accounts = Array.isArray(state.adminAccounts) ? state.adminAccounts : [];
  const query = String(state.adminAccountsSearch || '').trim().toLowerCase();
  const filtered = accounts.filter((a) => [a.full_name || '', a.phone || '', a.email || ''].join(' ').toLowerCase().includes(query));
  let rows = '';
  if (state.adminAccountsLoading) rows = '<div class="admin-accounts-empty">Loading customer accounts…</div>';
  else if (state.adminAccountsError) rows = '<div class="admin-accounts-empty error">' + escapeHtml(state.adminAccountsError) + '</div>';
  else if (!filtered.length) rows = '<div class="admin-accounts-empty">' + (query ? 'No matches.' : 'No customer accounts registered yet.') + '</div>';
  else rows = filtered.map((a) => {
    const name = String(a.full_name || 'Unnamed customer');
    const phone = String(a.phone || 'No phone number');
    const email = String(a.email || '');
    const when = String(a.created_at || '').replace('T', ' ').slice(0, 16);
    return '<article class="admin-customer-card"><div class="admin-customer-identity">' +
      '<div class="admin-customer-avatar">' + escapeHtml(name.slice(0,1).toUpperCase()) + '</div>' +
      '<div class="admin-customer-details"><strong class="admin-customer-name">' + escapeHtml(name) + '</strong>' +
      '<span class="admin-customer-contact">' + escapeHtml(phone) + (email ? ' · ' + escapeHtml(email) : '') + '</span>' +
      '<span class="admin-customer-meta">Registered ' + escapeHtml(when) + ' · ' + Number(a.booking_count || 0) + ' bookings</span></div></div>' +
      '<button type="button" class="btn btn-danger btn-sm" data-admin-delete-account="' + Number(a.id) + '">Delete account</button></article>';
  }).join('');
  return '<section class="barber-admin-accounts"><div class="barber-admin-accounts-header"><div>' +
    '<div class="admin-accounts-eyebrow">ACCOUNT MANAGEMENT</div><h3>Registered Customers</h3>' +
    '<p>Deleting a customer removes their profile, bookings, sessions and notification history.</p></div>' +
    '<div class="admin-accounts-total"><strong>' + accounts.length + '</strong><span>Customers</span></div></div>' +
    '<div class="barber-admin-accounts-toolbar"><div class="search-box">' + UI_ICONS.search +
    '<input id="barber-admin-accounts-search" class="text-input" type="search" placeholder="Search name, phone or email..." value="' + escapeHtml(state.adminAccountsSearch || '') + '"></div>' +
    '<button type="button" class="btn btn-ghost btn-sm" data-admin-accounts-refresh>Refresh</button></div>' +
    '<div class="barber-admin-accounts-list">' + rows + '</div>' +
    '<p class="admin-accounts-warning">Deletion is permanent and cannot be undone.</p></section>';
}
function bindBarberAdminAccountsEvents() {
  const input = document.getElementById('barber-admin-accounts-search');
  if (input) input.addEventListener('input', (event) => {
    state.adminAccountsSearch = event.target.value;
    const pos = event.target.selectionStart;
    renderBarberModal();
    const restored = document.getElementById('barber-admin-accounts-search');
    if (restored) { restored.focus(); restored.setSelectionRange(pos, pos); }
  });
  const refresh = els.barberModalBody.querySelector('[data-admin-accounts-refresh]');
  if (refresh) refresh.addEventListener('click', loadBarberAdminAccounts);
  els.barberModalBody.querySelectorAll('[data-admin-delete-account]').forEach((button) => {
    button.addEventListener('click', async () => {
      const id = Number(button.dataset.adminDeleteAccount || 0);
      const account = state.adminAccounts.find((a) => Number(a.id) === id);
      if (!id || !account) return;
      const name = account.full_name || account.email || account.phone || 'this customer';
      if (!window.confirm('Permanently delete ' + name + '? All related bookings, sessions, subscriptions and notification records will also be deleted.')) return;
      const oldLabel = button.textContent;
      button.disabled = true;
      button.textContent = 'Deleting…';
      try {
        const result = await api.adminDeleteAccount(id);
        state.adminAccounts = state.adminAccounts.filter((a) => Number(a.id) !== id);
        showToast(name + ' deleted permanently. ' + Number(result.deleted_bookings || 0) + ' bookings removed.');
        try { await refreshBarberData(); } catch (error) { /* deletion already committed */ }
        renderBarberModal();
      } catch (error) {
        button.disabled = false;
        button.textContent = oldLabel;
        showToast(error.message || 'Could not delete this customer.', true);
      }
    });
  });
}
'''
    if "function buildBarberAdminAccountsHtml()" not in js:
        js += "\n" + account_js
    app_js_path.write_text(js, encoding="utf-8")

    api_js = api_js_path.read_text(encoding="utf-8")
    old_login = (
        "  barberLogin: (payload) =>\n"
        "    request('/api/auth/barber-login', { method: 'POST', body: JSON.stringify(payload) }),"
    )
    new_login = (
        "  barberLogin: (payload) =>\n"
        "    request('/api/auth/staff-login', { method: 'POST', body: JSON.stringify(payload) }),"
    )
    if old_login in api_js:
        api_js = api_js.replace(old_login, new_login, 1)
    elif "/api/auth/staff-login" not in api_js:
        raise RuntimeError("Staff login API anchor missing.")
    api_anchor = new_login
    api_methods = api_anchor + (
        "\n  adminAccounts: () => request('/api/admin/accounts'),"
        "\n  adminDeleteAccount: (id) => request('/api/admin/accounts/' + encodeURIComponent(id), { method: 'DELETE' }),"
    )
    if "adminAccounts:" not in api_js:
        if api_anchor not in api_js:
            raise RuntimeError("Admin API methods insertion point missing.")
        api_js = api_js.replace(api_anchor, api_methods, 1)
    api_js_path.write_text(api_js, encoding="utf-8")

    marker = "/* Lumiere admin customer accounts */"
    if css_path.is_file():
        css = css_path.read_text(encoding="utf-8")
        if marker not in css:
            css += r'''
/* Lumiere admin customer accounts */
.barber-admin-accounts{display:flex;flex-direction:column;gap:14px;min-width:0}
.barber-admin-accounts-header{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}
.barber-admin-accounts-header h3{margin:4px 0 5px;font-family:var(--font-display);font-size:1.18rem}
.barber-admin-accounts-header p{max-width:560px;margin:0;color:var(--text-secondary);font-size:.82rem;line-height:1.5}
.admin-accounts-eyebrow{color:var(--gold);font-size:.64rem;font-weight:800;letter-spacing:.12em}
.admin-accounts-total{display:flex;flex:0 0 auto;flex-direction:column;align-items:center;justify-content:center;min-width:76px;padding:9px 12px;border:1px solid rgba(229,188,115,.2);border-radius:12px;background:rgba(229,188,115,.07)}
.admin-accounts-total strong{color:var(--gold);font-size:1.2rem}
.admin-accounts-total span{color:var(--text-secondary);font-size:.64rem}
.barber-admin-accounts-toolbar{display:flex;align-items:center;gap:9px}
.barber-admin-accounts-toolbar .search-box{flex:1 1 auto;min-width:0}
.barber-admin-accounts-list{display:flex;flex-direction:column;gap:8px}
.admin-customer-card{display:flex;align-items:center;justify-content:space-between;gap:14px;min-width:0;padding:13px 14px;border:1px solid rgba(255,255,255,.08);border-radius:13px;background:rgba(20,24,34,.76)}
.admin-customer-identity{display:flex;align-items:center;gap:11px;min-width:0}
.admin-customer-avatar{display:flex;flex:0 0 38px;align-items:center;justify-content:center;width:38px;height:38px;border:1px solid rgba(229,188,115,.26);border-radius:12px;color:var(--gold);background:rgba(229,188,115,.1);font-weight:800}
.admin-customer-details{display:flex;flex-direction:column;gap:3px;min-width:0}
.admin-customer-name{color:var(--text-primary);font-size:.88rem;overflow-wrap:anywhere}
.admin-customer-contact{color:var(--text-secondary);font-size:.76rem;overflow-wrap:anywhere}
.admin-customer-meta{color:var(--text-muted);font-size:.68rem}
.admin-accounts-warning{margin:0;color:var(--text-muted);font-size:.7rem;line-height:1.5}
.admin-accounts-empty{padding:24px 14px;border:1px dashed rgba(255,255,255,.14);border-radius:12px;color:var(--text-secondary);text-align:center;font-size:.84rem}
.admin-accounts-empty.error{color:var(--danger)}
@media(max-width:600px){.barber-admin-accounts-header{align-items:center}.admin-customer-card{align-items:flex-start;flex-direction:column}.barber-admin-accounts-toolbar{align-items:stretch}}
'''
            css_path.write_text(css, encoding="utf-8")

    _barber_push_logger.info("Added separate admin dashboard and customer account management.")


_patch_barber_admin_dashboard_assets()


def _patch_client_booking_experience_and_barber_profile():
    """Add isolated client UX enhancements without changing booking or auth logic."""
    import logging as _client_ux_logging

    _logger = _client_ux_logging.getLogger("barber.client-ux")
    _static = Path("/tmp/lumiere-barber-runtime/static")
    _index_path = _static / "index.html"
    _css_path = _static / "css" / "styles.css"

    if not _index_path.is_file() or not _css_path.is_file():
        raise RuntimeError("Could not locate the client page assets for the requested UX improvements.")

    _css = _css_path.read_text(encoding="utf-8")
    _css_marker = "/* BarberDZ booking scroll, logout confirmation and Hassan profile */"
    if _css_marker not in _css:
        _css += r"""
/* BarberDZ booking scroll, logout confirmation and Hassan profile */
.bdz-dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1000000;
  display: grid;
  place-items: center;
  padding: 22px;
  background: rgba(2, 4, 8, .78);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
  animation: bdzDialogFade .18s ease-out both;
}
.bdz-dialog {
  position: relative;
  width: min(440px, 100%);
  max-height: min(86vh, 720px);
  overflow: auto;
  padding: 34px 30px 28px;
  border: 1px solid rgba(212, 175, 122, .28);
  border-radius: 22px;
  color: #f4eee5;
  background: linear-gradient(155deg, rgba(25, 27, 32, .98), rgba(9, 11, 15, .985));
  box-shadow: 0 28px 90px rgba(0, 0, 0, .58), inset 0 1px 0 rgba(255,255,255,.055);
  text-align: center;
  animation: bdzDialogRise .22s cubic-bezier(.2,.75,.25,1) both;
}
.bdz-dialog-close {
  position: absolute;
  top: 13px;
  inset-inline-end: 13px;
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border: 1px solid rgba(255,255,255,.1);
  border-radius: 50%;
  color: #d7d0c5;
  background: rgba(255,255,255,.045);
  font-size: 20px;
  cursor: pointer;
}
.bdz-dialog-emblem {
  display: grid;
  width: 58px;
  height: 58px;
  place-items: center;
  margin: 0 auto 17px;
  border: 1px solid rgba(212, 175, 122, .44);
  border-radius: 18px;
  color: #e5c18d;
  background: linear-gradient(145deg, rgba(212,175,122,.2), rgba(212,175,122,.045));
  box-shadow: 0 0 34px rgba(212,175,122,.1);
  font-family: Georgia, serif;
  font-size: 25px;
  font-weight: 700;
}
.bdz-dialog-eyebrow {
  margin: 0 0 8px;
  color: #d4af7a;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: .2em;
  text-transform: uppercase;
}
.bdz-dialog h2 {
  margin: 0 0 9px;
  color: #f7f1e8;
  font-family: var(--font-display, Georgia, serif);
  font-size: clamp(25px, 5vw, 31px);
  font-weight: 600;
  letter-spacing: .015em;
}
.bdz-dialog-role {
  margin: 0 0 17px;
  color: #d9b987;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
}
.bdz-dialog-copy {
  margin: 0 auto;
  max-width: 340px;
  color: #b9b5ad;
  font-size: 13px;
  line-height: 1.8;
}
.bdz-dialog-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  margin-top: 25px;
}
.bdz-dialog-btn {
  display: inline-flex;
  min-width: 116px;
  min-height: 44px;
  align-items: center;
  justify-content: center;
  padding: 0 18px;
  border: 1px solid rgba(255,255,255,.13);
  border-radius: 999px;
  color: #e5dfd5;
  background: rgba(255,255,255,.055);
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  transition: border-color .18s ease, background .18s ease, transform .18s ease;
}
.bdz-dialog-btn:hover { transform: translateY(-1px); border-color: rgba(212,175,122,.4); }
.bdz-dialog-btn.primary {
  border-color: rgba(212,175,122,.65);
  color: #17130d;
  background: linear-gradient(135deg, #e7c895, #c99b60);
  box-shadow: 0 7px 22px rgba(196,151,88,.18);
}
.bdz-dialog-btn.danger {
  border-color: rgba(194,105,88,.45);
  color: #fff1eb;
  background: linear-gradient(135deg, #9c5548, #71392f);
}
@keyframes bdzDialogFade { from { opacity: 0; } to { opacity: 1; } }
@keyframes bdzDialogRise { from { opacity: 0; transform: translateY(10px) scale(.985); } to { opacity: 1; transform: translateY(0) scale(1); } }
@media (max-width: 480px) {
  .bdz-dialog { padding: 32px 22px 23px; border-radius: 19px; }
  .bdz-dialog-actions { gap: 8px; }
  .bdz-dialog-btn { min-width: 0; flex: 1 1 0; padding: 0 12px; }
}
@media (prefers-reduced-motion: reduce) {
  .bdz-dialog-backdrop, .bdz-dialog { animation: none !important; }
  .bdz-dialog-btn { transition: none !important; }
}
"""
        _css_path.write_text(_css, encoding="utf-8")

    _html = _index_path.read_text(encoding="utf-8")
    _script_marker = '<script id="barberdz-interaction-patch">'
    if _script_marker not in _html:
        _script = r"""<script id="barberdz-interaction-patch">
(() => {
  if (window.__barberDZInteractionPatchInstalled) return;
  window.__barberDZInteractionPatchInstalled = true;

  const visible = (element) => {
    if (!element) return false;
    const style = window.getComputedStyle(element);
    return style.display !== 'none' && style.visibility !== 'hidden' &&
      (element.offsetWidth > 0 || element.offsetHeight > 0 || element.getClientRects().length > 0);
  };

  function showDialog(kind, trigger) {
    const existing = document.getElementById('bdz-interaction-dialog');
    if (existing) existing.remove();

    const isLogout = kind === 'logout';
    const overlay = document.createElement('div');
    overlay.id = 'bdz-interaction-dialog';
    overlay.className = 'bdz-dialog-backdrop';
    overlay.innerHTML = isLogout
      ? '<section class="bdz-dialog" role="dialog" aria-modal="true" aria-labelledby="bdz-dialog-title">' +
          '<button type="button" class="bdz-dialog-close" data-bdz-close aria-label="Close">×</button>' +
          '<div class="bdz-dialog-emblem" aria-hidden="true">↗</div>' +
          '<p class="bdz-dialog-eyebrow">Your Lumière session</p>' +
          '<h2 id="bdz-dialog-title">Log out?</h2>' +
          '<p class="bdz-dialog-copy">Are you sure you want to log out of your account?</p>' +
          '<div class="bdz-dialog-actions">' +
            '<button type="button" class="bdz-dialog-btn" data-bdz-cancel>Cancel</button>' +
            '<button type="button" class="bdz-dialog-btn danger" data-bdz-confirm>Log out</button>' +
          '</div>' +
        '</section>'
      : '<section class="bdz-dialog" role="dialog" aria-modal="true" aria-labelledby="bdz-profile-title">' +
          '<button type="button" class="bdz-dialog-close" data-bdz-close aria-label="Close">×</button>' +
          '<div class="bdz-dialog-emblem" aria-hidden="true">H</div>' +
          '<p class="bdz-dialog-eyebrow">Meet your barber</p>' +
          '<h2 id="bdz-profile-title">Hassan</h2>' +
          '<p class="bdz-dialog-role">Barber at Lumière</p>' +
          '<p class="bdz-dialog-copy">A personal, detail-focused approach to men’s grooming. Every appointment is shaped around your preferred style, with care and attention from the first consultation to the final finish.</p>' +
          '<div class="bdz-dialog-actions">' +
            '<button type="button" class="bdz-dialog-btn primary" data-bdz-close>Close</button>' +
          '</div>' +
        '</section>';

    document.body.appendChild(overlay);
    const close = () => {
      document.removeEventListener('keydown', onKey);
      overlay.remove();
    };
    const onKey = (event) => {
      if (event.key === 'Escape') close();
    };
    overlay.addEventListener('click', (event) => {
      if (event.target === overlay || event.target.closest('[data-bdz-close], [data-bdz-cancel]')) close();
    });
    document.addEventListener('keydown', onKey);

    if (isLogout) {
      const confirm = overlay.querySelector('[data-bdz-confirm]');
      confirm.addEventListener('click', () => {
        close();
        window.__barberDZConfirmedLogout = trigger;
        trigger.click();
        window.setTimeout(() => {
          if (window.__barberDZConfirmedLogout === trigger) window.__barberDZConfirmedLogout = null;
        }, 1200);
      });
    }
    const focusTarget = overlay.querySelector('[data-bdz-cancel], [data-bdz-close]');
    if (focusTarget) focusTarget.focus();
  }

  function findLogoutButton(target) {
    const element = target.closest('button, a, [role="button"]');
    if (!element) return null;
    const clues = [
      element.id,
      element.className,
      element.getAttribute('aria-label') || '',
      element.getAttribute('title') || '',
      element.getAttribute('data-action') || '',
      element.textContent || ''
    ].join(' ').toLowerCase();
    return /(logout|log\s*out|sign\s*out|déconnexion|deconnexion|تسجيل\s*الخروج)/i.test(clues)
      ? element
      : null;
  }

  function findDateButton(target) {
    const element = target.closest(
      '#cal-grid .cal-day[data-date]:not(:disabled), [data-date], [data-booking-date], [data-day], .date-cell, [class*="date-cell"], ' +
      '.calendar-day, .calendar-day-btn, [class*="calendar"] button, [id*="calendar"] button, button[class*="day"]'
    );
    if (!element || element.disabled) return null;
    const clues = [
      element.id,
      element.className,
      element.getAttribute('aria-label') || '',
      element.getAttribute('title') || '',
      element.getAttribute('data-action') || ''
    ].join(' ').toLowerCase();
    if (/(prev|previous|next|month|year|navigate|arrow)/i.test(clues)) return null;

    const rawDate = element.getAttribute('data-date') ||
      element.getAttribute('data-booking-date') ||
      element.getAttribute('data-day') || '';
    const label = (element.getAttribute('aria-label') || element.textContent || '').trim();
    return rawDate || /^\d{1,2}$/.test(label) || /\b\d{4}-\d{2}-\d{2}\b/.test(label)
      ? element
      : null;
  }

  function findTimeSection() {
    const root = document.querySelector(
      '#booking-sheet, #booking-modal, #bookingModal, .booking-modal, .booking-sheet, [data-booking-modal], .modal.show, .modal.active'
    ) || document;

    const preferred = root.querySelector(
      '#slots-grid, #slots-dropdown.open, .slots-grid, .slots-dropdown.open, [data-time-slots], #time-slots, #booking-time-slots, .time-slots, .time-slot-grid, ' +
      '.booking-times, .booking-time-grid, .time-grid, .time-picker'
    );
    if (visible(preferred)) return preferred;

    const slots = Array.from(root.querySelectorAll('button, [role="button"], [data-time]'))
      .filter((element) => {
        if (!visible(element) || element.disabled) return false;
        const label = (element.getAttribute('data-time') || element.textContent || '').trim();
        const classes = String(element.className || '').toLowerCase();
        return /^([01]?\d|2[0-3]):[0-5]\d/.test(label) ||
          Boolean(element.getAttribute('data-time')) ||
          /time-slot|slot-time/.test(classes);
      });
    if (slots.length) {
      return slots[0].closest(
        '#slots-grid, .slots-grid, .slots-dropdown.open, .time-slots, .booking-times, .time-grid, .time-slot-grid, [class*="time-slot"], [class*="booking-time"]'
      ) || slots[0].parentElement?.parentElement || slots[0].parentElement;
    }

    const headings = Array.from(root.querySelectorAll('h2, h3, h4, label, p, div, span'))
      .filter((element) => visible(element) && element.children.length < 3 &&
        /select a time|available times|choose a time|اختر الوقت|الأوقات المتاحة/i.test(element.textContent || ''));
    return headings[0]?.closest('section, .form-group, .booking-section') || headings[0] || null;
  }

  function scrollToTimeSlots(attempt) {
    const section = findTimeSection();
    if (section && visible(section)) {
      section.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
      return;
    }
    if (attempt < 7) window.setTimeout(() => scrollToTimeSlots(attempt + 1), 140);
  }

  document.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    const logout = findLogoutButton(target);
    if (logout) {
      if (window.__barberDZConfirmedLogout === logout) {
        window.__barberDZConfirmedLogout = null;
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
      showDialog('logout', logout);
      return;
    }

    // Only the actual barber-name element (or a clickable control whose
    // complete label is exactly the barber name) may open the profile dialog.
    // Never inspect broad ancestor text: dropdowns and their options can contain
    // similar words and must keep their native selection behaviour.
    const profileTarget = target.closest(
      '[data-barber-profile], [data-barber-name], .brand-text, .brand-name, .brand-name-ar'
    );
    const profileLabel = (profileTarget?.getAttribute('aria-label') ||
      profileTarget?.getAttribute('title') ||
      profileTarget?.textContent || '').replace(/\s+/g, ' ').trim();
    const clickedControl = target.closest('a, button, [role="button"]');
    const controlLabel = (clickedControl?.getAttribute('aria-label') ||
      clickedControl?.getAttribute('title') ||
      clickedControl?.textContent || '').replace(/\s+/g, ' ').trim();
    const isExplicitProfileTrigger = Boolean(profileTarget) &&
      /(hassan|hacen|حسان|حسن)/i.test(profileLabel);
    const isExactNameControl = /^(hassan|hacen|حسان|حسن)$/i.test(controlLabel);
    if (isExplicitProfileTrigger || isExactNameControl) {
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
      showDialog('profile');
      return;
    }

    if (findDateButton(target)) {
      window.setTimeout(() => scrollToTimeSlots(0), 110);
    }
  }, true);
})();
</script>"""
        if "</body>" not in _html:
            raise RuntimeError("Could not safely attach the booking and profile interaction script.")
        _html = _html.replace("</body>", _script + "\n</body>", 1)
        _index_path.write_text(_html, encoding="utf-8")

    _logger.info("Added date-to-time auto-scroll, logout confirmation and Hassan profile dialog.")


_patch_client_booking_experience_and_barber_profile()


def _patch_booking_back_and_same_day_cutoff():
    """Return to the visit-type step and enforce a two-hour same-day booking lead time."""
    import datetime as _booking_datetime
    import logging as _booking_flow_logging
    import sys as _booking_flow_sys
    from zoneinfo import ZoneInfo as _BookingZoneInfo

    _logger = _booking_flow_logging.getLogger("barber.booking-flow")
    _app_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
    if not _app_js_path.is_file():
        raise RuntimeError("Could not locate the booking flow JavaScript.")

    _js = _app_js_path.read_text(encoding="utf-8")

    _footer_end = '''        ${UI_ICONS.chevRight}
      </button>
    </div>
  `;'''
    _footer_end_with_back = '''        ${UI_ICONS.chevRight}
      </button>
      <button
        type="button"
        class="btn btn-ghost"
        id="step1-back-btn"
      >Back</button>
    </div>
  `;'''
    if 'id="step1-back-btn"' not in _js:
        if _js.count(_footer_end) != 1:
            raise RuntimeError("Could not safely locate the end of the date/time footer.")
        _js = _js.replace(_footer_end, _footer_end_with_back, 1)

    _back_listener_marker = "  const retryCalendarBtn = document.getElementById('cal-retry-btn');"
    _back_listener = '''  const backToVisitBtn = document.getElementById('step1-back-btn');
  if (backToVisitBtn) {
    backToVisitBtn.addEventListener('click', () => {
      state.step = 1;
      state.visitStepComplete = false;
      renderSheet();
    });
  }

'''
    if "const backToVisitBtn = document.getElementById('step1-back-btn');" not in _js:
        if _js.count(_back_listener_marker) != 1:
            raise RuntimeError("Could not safely attach the booking Back button handler.")
        _js = _js.replace(_back_listener_marker, _back_listener + _back_listener_marker, 1)

    _service_footer_old = '''    <div class="footer-actions">
      <button type="button" class="btn btn-ghost" id="step2-back-btn">Back</button>
      <button
        type="button"
        class="btn btn-primary"
        id="book-now-btn"
        ${chosen.length === 0 || state.isSubmitting ? 'disabled' : ''}
      >
        <span>${state.isSubmitting ? 'Booking...' : 'Book Now'}</span>
      </button>
    </div>'''
    _service_footer_new = '''    <div class="footer-actions">
      <button
        type="button"
        class="btn btn-primary"
        id="book-now-btn"
        ${chosen.length === 0 || state.isSubmitting ? 'disabled' : ''}
      >
        <span>${state.isSubmitting ? 'Booking...' : 'Book Now'}</span>
      </button>
      <button type="button" class="btn btn-ghost" id="step2-back-btn">Back</button>
    </div>'''
    if 'id="book-now-btn"' in _js and _js.find('id="step2-back-btn"') < _js.find('id="book-now-btn"'):
        if _service_footer_old not in _js:
            raise RuntimeError("Could not safely locate the services footer buttons.")
        _js = _js.replace(_service_footer_old, _service_footer_new, 1)

    _app_js_path.write_text(_js, encoding="utf-8")

    _styles_path = Path("/tmp/lumiere-barber-runtime/static/css/styles.css")
    if not _styles_path.is_file():
        raise RuntimeError("Could not locate the booking stylesheet.")
    _styles = _styles_path.read_text(encoding="utf-8")
    _layout_marker = "/* BarberDZ booking action order: primary left, back right */"
    if _layout_marker not in _styles:
        _styles += """
/* BarberDZ booking action order: primary left, back right */
.footer-actions {
  direction: ltr;
  flex-direction: row;
}
.footer-actions > button {
  direction: rtl;
}
"""
        _styles_path.write_text(_styles, encoding="utf-8")

    _db_module = next(
        (
            _module for _module in list(_booking_flow_sys.modules.values())
            if _module is not None
            and str(getattr(_module, "__file__", "")).endswith("/db.py")
            and callable(getattr(_module, "get_day_slots", None))
        ),
        None,
    )
    if _db_module is None:
        raise RuntimeError("Could not locate the loaded booking availability module.")

    _original_get_day_slots = _db_module.get_day_slots
    if not getattr(_original_get_day_slots, "_barberdz_two_hour_same_day_guard", False):
        def _get_day_slots_with_two_hour_cutoff(target_date_str):
            _availability = _original_get_day_slots(target_date_str)
            try:
                _local_now = _booking_datetime.datetime.now(
                    _BookingZoneInfo("Africa/Algiers")
                ).replace(second=0, microsecond=0)
                _target_date = _booking_datetime.date.fromisoformat(str(target_date_str))
            except (TypeError, ValueError):
                return _availability

            if _target_date != _local_now.date():
                return _availability

            _cutoff = _local_now + _booking_datetime.timedelta(hours=2)
            _slots = _availability.get("slots", []) if isinstance(_availability, dict) else []
            for _slot in _slots:
                if not isinstance(_slot, dict):
                    continue
                try:
                    _slot_clock = _booking_datetime.datetime.strptime(
                        str(_slot.get("time", "")).strip(), "%H:%M"
                    ).time()
                    _slot_datetime = _booking_datetime.datetime.combine(
                        _local_now.date(), _slot_clock, tzinfo=_local_now.tzinfo
                    )
                except ValueError:
                    continue

                if _slot_datetime < _cutoff and _slot.get("available"):
                    _slot["available"] = False
                    _slot["status"] = "past"

            if isinstance(_availability, dict) and "available_count" in _availability:
                _availability["available_count"] = sum(
                    1 for _slot in _slots
                    if isinstance(_slot, dict) and _slot.get("available")
                )
            return _availability

        _get_day_slots_with_two_hour_cutoff._barberdz_two_hour_same_day_guard = True

        for _module in list(_booking_flow_sys.modules.values()):
            if _module is not None and getattr(_module, "get_day_slots", None) is _original_get_day_slots:
                setattr(_module, "get_day_slots", _get_day_slots_with_two_hour_cutoff)
        _db_module.get_day_slots = _get_day_slots_with_two_hour_cutoff

    _logger.info("Added Back to visit selection and enforced a two-hour same-day booking cutoff in Africa/Algiers time.")


_patch_booking_back_and_same_day_cutoff()


def _patch_barber_stand_tools_only():
    """Replace only the small props on the console with recognizable barber tools."""
    _studio3d_path = Path("/tmp/lumiere-barber-runtime/static/js/studio3d.js")
    if not _studio3d_path.is_file():
        raise RuntimeError("Could not locate the 3D studio scene for the console tool replacement.")
    _studio = _studio3d_path.read_text(encoding="utf-8")

    _props_start = "    const bottleGlass = new THREE.MeshPhysicalMaterial({ color: 0x171512"
    _props_end = "    for (const side of [-1, 1]) {"
    _props_call = "    this.buildBarberToolsOnConsole(studioGroup, brassMat, darkBronzeMat);"
    if _props_call not in _studio:
        _start = _studio.find(_props_start)
        _end = _studio.find(_props_end, _start + 1) if _start >= 0 else -1
        if _start < 0 or _end < 0:
            raise RuntimeError("Could not safely locate the existing console accessories.")
        _studio = _studio[:_start] + _props_call + "\n\n" + _studio[_end:]

    _method_marker = "  buildBarberChair() {"
    if "  buildBarberToolsOnConsole(studioGroup, brassMat, darkBronzeMat) {" not in _studio:
        if _studio.count(_method_marker) != 1:
            raise RuntimeError("Could not safely insert the console tool builder.")
        _method = r"""  buildBarberToolsOnConsole(studioGroup, brassMat, darkBronzeMat) {
    if (this.barberStandToolsGroup) return;

    const toolsGroup = new THREE.Group();
    toolsGroup.name = 'barber-professional-tools-on-console';

    const clipperBodyMat = new THREE.MeshPhysicalMaterial({
      color: 0x121519, roughness: 0.28, metalness: 0.58,
      clearcoat: 0.8, clearcoatRoughness: 0.2,
    });
    const rubberMat = new THREE.MeshStandardMaterial({
      color: 0x090b0e, roughness: 0.82, metalness: 0.08,
    });
    const bladeMat = new THREE.MeshStandardMaterial({
      color: 0xb8c0c5, roughness: 0.24, metalness: 0.92,
    });
    const combMat = new THREE.MeshStandardMaterial({
      color: 0x111419, roughness: 0.36, metalness: 0.14,
    });

    const add = (mesh, parent) => {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      parent.add(mesh);
      return mesh;
    };

    // Cordless professional clipper: satin-black body, gold trim and a metal tooth blade.
    const clipper = new THREE.Group();
    clipper.name = 'cordless-barber-clipper';
    clipper.position.set(-1.02, 1.334, -2.40);
    clipper.rotation.set(0.025, 0.04, -0.16);
    toolsGroup.add(clipper);

    add(new THREE.Mesh(new THREE.BoxGeometry(0.086, 0.214, 0.062), clipperBodyMat), clipper).position.set(0, 0.112, 0);
    add(new THREE.Mesh(new THREE.BoxGeometry(0.104, 0.034, 0.071), clipperBodyMat), clipper).position.set(0, 0.229, 0);
    add(new THREE.Mesh(new THREE.BoxGeometry(0.106, 0.012, 0.074), bladeMat), clipper).position.set(0, 0.253, 0.002);

    const bladeTeeth = new THREE.Group();
    bladeTeeth.position.set(0, 0.263, 0.003);
    for (let i = 0; i < 9; i++) {
      const tooth = new THREE.Mesh(new THREE.BoxGeometry(0.007, 0.014, 0.013), bladeMat);
      tooth.position.set(-0.038 + i * 0.0095, 0.002, 0.001);
      add(tooth, bladeTeeth);
    }
    clipper.add(bladeTeeth);

    const clipperTrim = new THREE.Mesh(new THREE.BoxGeometry(0.089, 0.006, 0.064), brassMat);
    clipperTrim.position.set(0, 0.177, 0.001);
    add(clipperTrim, clipper);
    const gripPanel = new THREE.Mesh(new THREE.BoxGeometry(0.054, 0.095, 0.004), rubberMat);
    gripPanel.position.set(0, 0.105, 0.033);
    add(gripPanel, clipper);
    const powerButton = new THREE.Mesh(new THREE.SphereGeometry(0.009, 16, 10), brassMat);
    powerButton.position.set(0.025, 0.132, 0.038);
    add(powerButton, clipper);
    const statusLight = new THREE.Mesh(
      new THREE.SphereGeometry(0.0045, 12, 8),
      new THREE.MeshBasicMaterial({ color: 0xd4af75 })
    );
    statusLight.position.set(-0.021, 0.132, 0.039);
    add(statusLight, clipper);

    // Open barber scissors with two metal blades, finger rings and a brass pivot.
    const scissors = new THREE.Group();
    scissors.name = 'stainless-barber-scissors';
    scissors.position.set(-0.25, 1.337, -2.405);
    scissors.rotation.z = 0.08;
    toolsGroup.add(scissors);

    const bladeShape = new THREE.Shape();
    bladeShape.moveTo(0, -0.0055);
    bladeShape.lineTo(0.218, -0.0014);
    bladeShape.lineTo(0.218, 0.0014);
    bladeShape.lineTo(0, 0.0055);
    bladeShape.closePath();

    const bladeA = new THREE.Mesh(new THREE.ShapeGeometry(bladeShape, 16), bladeMat);
    bladeA.position.set(-0.012, 0.005, 0.008);
    bladeA.rotation.z = 0.065;
    add(bladeA, scissors);
    const bladeB = new THREE.Mesh(new THREE.ShapeGeometry(bladeShape, 16), bladeMat);
    bladeB.position.set(-0.012, -0.005, 0.009);
    bladeB.rotation.z = -0.065;
    add(bladeB, scissors);

    const handleStemA = new THREE.Mesh(new THREE.BoxGeometry(0.105, 0.008, 0.007), bladeMat);
    handleStemA.position.set(-0.064, 0.018, 0.008);
    handleStemA.rotation.z = 0.28;
    add(handleStemA, scissors);
    const handleStemB = new THREE.Mesh(new THREE.BoxGeometry(0.105, 0.008, 0.007), bladeMat);
    handleStemB.position.set(-0.064, -0.018, 0.008);
    handleStemB.rotation.z = -0.28;
    add(handleStemB, scissors);

    const fingerRingA = new THREE.Mesh(new THREE.TorusGeometry(0.025, 0.0055, 8, 28), darkBronzeMat);
    fingerRingA.position.set(-0.115, 0.045, 0.011);
    add(fingerRingA, scissors);
    const fingerRingB = new THREE.Mesh(new THREE.TorusGeometry(0.025, 0.0055, 8, 28), bladeMat);
    fingerRingB.position.set(-0.115, -0.045, 0.011);
    add(fingerRingB, scissors);

    const pivot = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.009, 18), brassMat);
    pivot.rotation.x = Math.PI / 2;
    pivot.position.set(-0.01, 0, 0.016);
    add(pivot, scissors);

    // Fine-tooth barber comb with a clean, compact silhouette.
    const comb = new THREE.Group();
    comb.name = 'black-barber-comb';
    comb.position.set(0.47, 1.346, -2.405);
    comb.rotation.z = -0.045;
    toolsGroup.add(comb);

    const combSpine = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.03, 0.014), combMat);
    combSpine.position.set(0, 0.028, 0);
    add(combSpine, comb);
    for (let i = 0; i < 21; i++) {
      const tooth = new THREE.Mesh(new THREE.BoxGeometry(0.0045, 0.026, 0.009), combMat);
      tooth.position.set(-0.148 + i * 0.0148, 0.001, 0);
      add(tooth, comb);
    }
    const combHeel = new THREE.Mesh(new THREE.BoxGeometry(0.025, 0.03, 0.016), brassMat);
    combHeel.position.set(0.17, 0.028, 0);
    add(combHeel, comb);

    studioGroup.add(toolsGroup);
    this.barberStandToolsGroup = toolsGroup;
  }"""
        _studio = _studio.replace(_method_marker, _method + "\n\n" + _method_marker, 1)

    _studio3d_path.write_text(_studio, encoding="utf-8")


_patch_barber_stand_tools_only()



def _patch_arabic_default_and_registration_email():
    """Use Arabic as the first-visit locale, complete client-facing phrases, and hide registration email."""
    import logging as _arabic_patch_logging

    _logger = _arabic_patch_logging.getLogger("barber.arabic-default")
    _static = Path("/tmp/lumiere-barber-runtime/static")
    _i18n_path = _static / "js" / "i18n.js"
    _app_path = _static / "js" / "app.js"
    if not _i18n_path.is_file() or not _app_path.is_file():
        raise RuntimeError("Could not locate the language and registration assets.")

    _i18n = _i18n_path.read_text(encoding="utf-8")
    # Reset to Arabic on each fresh website load; the in-page selector can still switch locales.
    _locale_default_script = "try { localStorage.setItem('lumiere_locale', 'ar'); } catch (_) {}\n"
    if not _i18n.startswith(_locale_default_script):
        _i18n = _locale_default_script + _i18n
    _fallback_old = "    return ['en', 'fr', 'ar'].includes(stored) ? stored : 'en';"
    _fallback_new = "    return ['en', 'fr', 'ar'].includes(stored) ? stored : 'ar';"
    if _fallback_old in _i18n:
        _i18n = _i18n.replace(_fallback_old, _fallback_new, 1)
    elif _fallback_new not in _i18n:
        raise RuntimeError("Could not safely set Arabic as the default language.")

    _catch_old = "  } catch {\n    return 'en';\n  }\n}"
    _catch_new = "  } catch {\n    return 'ar';\n  }\n}"
    if _catch_old in _i18n:
        _i18n = _i18n.replace(_catch_old, _catch_new, 1)
    elif _catch_new not in _i18n:
        raise RuntimeError("Could not safely set the fallback language to Arabic.")

    _active_old = "let activeLocale = 'en';"
    _active_new = "let activeLocale = 'ar';"
    if _active_old in _i18n:
        _i18n = _i18n.replace(_active_old, _active_new, 1)
    elif _active_new not in _i18n:
        raise RuntimeError("Could not safely initialize the language engine in Arabic.")

    _extra_phrases = """  'Your Lumière session': ['Votre session Lumière', 'جلسة حسابك'],
  'Log out?': ['Voulez-vous vous déconnecter ?', 'هل تريد تسجيل الخروج؟'],
  'Are you sure you want to log out of your account?': ['Voulez-vous vraiment vous déconnecter de votre compte ?', 'هل أنت متأكد من رغبتك في تسجيل الخروج من حسابك؟'],
  'Log out': ['Se déconnecter', 'تسجيل الخروج'],
  'Meet your barber': ['Rencontrez votre barbier', 'تعرّف على حلاقك'],
  'Barber at Lumière': ['Barbier chez Lumière', 'حلاق في صالون لوميير'],
  'A personal, detail-focused approach to men’s grooming. Every appointment is shaped around your preferred style, with care and attention from the first consultation to the final finish.': ['Une approche personnelle et minutieuse du soin masculin. Chaque rendez-vous est adapté à votre style, avec attention du premier échange jusqu’à la finition.', 'نهج شخصي ودقيق للعناية بمظهر الرجل. نحرص على أن يكون كل موعد مناسباً لأسلوبك، مع الاهتمام بكل التفاصيل من الاستشارة الأولى حتى اللمسات النهائية.'],
  'Close': ['Fermer', 'إغلاق'],
  'Loading your reservations...': ['Chargement de vos réservations...', 'جارٍ تحميل حجوزاتك...'],
  'Your bookings': ['Vos réservations', 'حجوزاتك'],
  'My Reservations': ['Mes réservations', 'حجوزاتي'],
  'History': ['Historique', 'السجل'],
  'You have no active reservations.': ['Vous n’avez aucune réservation active.', 'ليس لديك أي حجوزات نشطة حالياً.'],
  'Your completed and cancelled bookings will appear here.': ['Vos réservations terminées et annulées apparaîtront ici.', 'ستظهر حجوزاتك المكتملة والملغاة هنا.'],
  'You have no barber sessions yet.': ['Vous n’avez pas encore de rendez-vous chez le barbier.', 'ليس لديك أي مواعيد حلاقة بعد.'],
  'No bookings match this filter.': ['Aucune réservation ne correspond à ce filtre.', 'لا توجد حجوزات تطابق عامل التصفية هذا.'],
  'Confirmed': ['Confirmée', 'مؤكد'],
  'Cancelled by Barber': ['Annulée par le barbier', 'ألغاه الحلاق'],
  'e.g. 0612345678': ['Ex. : 0612345678', 'مثال: 0612345678'],
  'Re-enter phone number': ['Saisissez à nouveau le numéro', 'أعد إدخال رقم الهاتف'],
  'Enter your phone number': ['Saisissez votre numéro de téléphone', 'أدخل رقم هاتفك'],
  'No reservations yet.': ['Aucune réservation pour le moment.', 'لا توجد حجوزات بعد.'],
  'No history yet.': ['Aucun historique pour le moment.', 'لا يوجد سجل حجوزات بعد.'],
  'Reservation details': ['Détails de la réservation', 'تفاصيل الحجز'],
  'Booking details': ['Détails du rendez-vous', 'تفاصيل الموعد'],
"""
    if "'Your Lumière session':" not in _i18n:
        _sorter_marker = "\nconst SORTED_PHRASES = Object.entries(PHRASES)"
        _sorter_position = _i18n.find(_sorter_marker)
        _dictionary_end = _i18n.rfind("\n};", 0, _sorter_position)
        if _sorter_position < 0 or _dictionary_end < 0:
            raise RuntimeError("Could not safely extend the Arabic and French phrase dictionary.")
        _i18n = (
            _i18n[:_dictionary_end]
            + "\n"
            + _extra_phrases
            + _i18n[_dictionary_end:]
        )
    _i18n_path.write_text(_i18n, encoding="utf-8")

    _app = _app_path.read_text(encoding="utf-8")
    import re as _arabic_re
    _email_removed_marker = "<!-- BarberDZ registration email field removed -->"
    _email_input_match = _arabic_re.search(r'<input\b[^>]*\bid="reg-email"[^>]*>', _app)
    if _email_input_match:
        _email_field_start = _app.rfind('<div class="field-group">', 0, _email_input_match.start())
        _email_field_end = _app.find("</div>", _email_input_match.end())
        if _email_field_start < 0 or _email_field_end < 0:
            raise RuntimeError("Could not safely locate the registration email field container.")
        _email_field_end += len("</div>")
        _email_field_markup = _app[_email_field_start:_email_field_end]
        if 'id="reg-email"' not in _email_field_markup or 'type="email"' not in _email_field_markup:
            raise RuntimeError("The located registration field is not the expected email field.")
        _app = _app[:_email_field_start] + _email_removed_marker + _app[_email_field_end:]
    elif 'id="reg-email"' in _app:
        raise RuntimeError("The registration email field was not safely recognized.")
    elif _email_removed_marker not in _app:
        raise RuntimeError("Could not verify removal of the registration email field.")

    _email_read_old = "const email = document.getElementById('reg-email').value.trim();"
    _email_read_new = "const email = ''; // Email collection is disabled for client registration."
    if _email_read_old in _app:
        _app = _app.replace(_email_read_old, _email_read_new, 1)
    elif _email_read_new not in _app:
        raise RuntimeError("Could not safely remove the registration email input dependency.")
    _email_draft_binding = "    const emailInput = document.getElementById('reg-email');"
    if _email_draft_binding in _app:
        _app = _app.replace(_email_draft_binding, "", 1)
    _app = _app.replace("      state.customerEmail = emailInput.value.trim();", "      state.customerEmail = '';", 1)
    _email_listener_old = "    [nameInput, p1, p2, emailInput].forEach((el) => el.addEventListener('input', saveRegistrationFields));"
    _email_listener_new = "    [nameInput, p1, p2].forEach((el) => el.addEventListener('input', saveRegistrationFields));"
    if _email_listener_old in _app:
        _app = _app.replace(_email_listener_old, _email_listener_new, 1)
    elif _email_listener_new not in _app:
        raise RuntimeError("Could not safely detach email from the registration draft listener.")
    _app_path.write_text(_app, encoding="utf-8")
    _logger.info("Defaulted first-time visitors to Arabic, completed client-facing Arabic phrases, and removed the registration email field without changing the registration API.")
    

_patch_arabic_default_and_registration_email()


def _patch_logout_confirmation_execution():
    """Call the app's actual logout flow directly from the confirmation dialog."""
    import logging as _logout_patch_logging

    _logger = _logout_patch_logging.getLogger("barber.logout-confirmation")
    _runtime = Path("/tmp/lumiere-barber-runtime/static")
    _app_path = _runtime / "js" / "app.js"
    _index_path = _runtime / "index.html"
    if not _app_path.is_file() or not _index_path.is_file():
        raise RuntimeError("Could not locate the logout confirmation assets.")

    _app = _app_path.read_text(encoding="utf-8")
    _helper_marker = "window.__barberDZPerformLogout = async function(trigger) {"
    _helper = r"""window.__barberDZPerformLogout = async function(trigger) {
  const isBarberPortalLogout = Boolean(trigger && trigger.id === 'barber-modal-close');
  if (isBarberPortalLogout) {
    try { await api.logout(); } catch { /* local credentials are cleared regardless */ }
    setToken('');
    state.user = null;
    state.barberBookings = [];
    state.barberServices = [];
    state.barberClosedDays = [];
    state.barberStats = { today: 0, upcoming: 0, cancelled: 0, completed: 0 };
    renderBarberModal();
    closeModal(els.barberModal);
    return;
  }

  const logoutButton = document.getElementById('btn-client-logout') || trigger;
  if (logoutButton) setButtonLoading(logoutButton, 'Signing out...');
  try { await api.logout(); } catch { /* local credentials are cleared regardless */ }
  setToken('');
  state.user = null;
  state.myBookings = [];
  renderTopBar();
  showToast('Signed out cleanly.');
};"""
    if _helper_marker not in _app:
        _init_marker = "\ninit();"
        if _app.count(_init_marker) != 1:
            raise RuntimeError("Could not safely locate the app initialization point for logout handling.")
        _app = _app.replace(_init_marker, "\n" + _helper + _init_marker, 1)
        _app_path.write_text(_app, encoding="utf-8")

    _html = _index_path.read_text(encoding="utf-8")
    _capture_old = """    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    const logout = findLogoutButton(target);"""
    _capture_new = """    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    // Buttons inside this dialog are actions, not new logout requests.
    if (target.closest('[data-bdz-confirm], [data-bdz-cancel], [data-bdz-close]')) return;

    const logout = findLogoutButton(target);"""
    if _capture_old in _html:
        _html = _html.replace(_capture_old, _capture_new, 1)
    elif _capture_new not in _html:
        raise RuntimeError("Could not safely exclude the logout dialog controls from the global click interceptor.")

    _old_confirm = """      confirm.addEventListener('click', () => {
        close();
        window.__barberDZConfirmedLogout = trigger;
        trigger.click();
        window.setTimeout(() => {
          if (window.__barberDZConfirmedLogout === trigger) window.__barberDZConfirmedLogout = null;
        }, 1200);
      });"""
    _new_confirm = """      confirm.addEventListener('click', async () => {
        confirm.disabled = true;
        close();
        if (typeof window.__barberDZPerformLogout !== 'function') {
          console.error('BarberDZ logout handler is not available.');
          window.alert('تسجيل الخروج غير جاهز. يرجى تحديث الصفحة والمحاولة مجدداً.');
          confirm.disabled = false;
          return;
        }
        await window.__barberDZPerformLogout(trigger);
      });"""
    if _old_confirm in _html:
        _html = _html.replace(_old_confirm, _new_confirm, 1)
    elif _new_confirm not in _html:
        raise RuntimeError("Could not safely replace the logout confirmation action.")
    _index_path.write_text(_html, encoding="utf-8")
    _logger.info("Connected the logout confirmation button directly to the existing client and barber logout actions.")


_patch_logout_confirmation_execution()


def _patch_login_home_and_barber_schedule_controls():
    """Close the standalone login modal and add date-specific barber slot controls."""
    import logging as _schedule_logging
    import sys as _schedule_sys
    from datetime import date as _schedule_date

    _logger = _schedule_logging.getLogger("barber.schedule-controls")
    _runtime = Path("/tmp/lumiere-barber-runtime/static")
    _app_js_path = _runtime / "js" / "app.js"
    _api_js_path = _runtime / "js" / "api.js"
    _css_path = _runtime / "css" / "styles.css"
    if not _app_js_path.is_file() or not _api_js_path.is_file() or not _css_path.is_file():
        raise RuntimeError("Could not locate the client, API, and stylesheet assets for schedule controls.")

    _js = _app_js_path.read_text(encoding="utf-8")
    _login_old = """        setToken(res.token);
        state.user = res.user;
        state.clientBookingsLoading = true;
        renderClientModal();
        await loadMyBookings();
        state.clientBookingsLoading = false;
        renderTopBar();
        renderClientModal();"""
    _login_new = """        setToken(res.token);
        state.user = res.user;
        closeModal(els.clientModal);
        state.clientBookingsLoading = false;
        renderTopBar();
        loadMyBookings().catch((error) => console.warn('Could not preload client bookings after sign-in.', error));
        showToast('Signed in successfully.');"""
    if _login_old in _js:
        _js = _js.replace(_login_old, _login_new, 1)
    elif _login_new not in _js:
        raise RuntimeError("Could not safely update the standalone client sign-in success flow.")

    _state_old = "  barberCalDays: [],"
    _state_new = """  barberCalDays: [],
  barberSelectedDate: '',
  barberSelectedDaySlots: null,
  barberSelectedSlotsLoading: false,"""
    if _state_old in _js:
        _js = _js.replace(_state_old, _state_new, 1)
    elif _state_new not in _js:
        raise RuntimeError("Could not safely add the selected-date schedule state.")

    _build_start = _js.find("function buildBarberScheduleHtml() {")
    _bind_start = _js.find("function bindBarberScheduleEvents() {", _build_start)
    if _build_start < 0 or _bind_start < 0:
        raise RuntimeError("Could not locate the barber schedule calendar renderer.")
    _new_builder = r"""function buildBarberScheduleHtml() {
  const monthLabel = MONTH_NAMES[state.barberCalMonth - 1] + ' ' + state.barberCalYear;
  const firstWeekday = state.barberCalDays.length > 0 ? state.barberCalDays[0].weekday : 0;
  let daysHtml = '';
  for (let i = 0; i < firstWeekday; i++) daysHtml += '<div class="cal-day empty"></div>';

  for (const d of state.barberCalDays) {
    const cls = ['cal-day'];
    if (d.is_past) cls.push('past');
    else if (d.is_manual_closed) cls.push('closed');
    else if (d.is_fully_booked) cls.push('selected');
    if (d.date === state.barberSelectedDate) cls.push('selected-day');

    const tag = d.is_past ? '' : d.is_manual_closed ? 'Closed' : d.is_fully_booked ? 'Full' : (d.available_count + ' open');
    daysHtml += '<button type="button" class="' + cls.join(' ') + '" data-select-day="' + d.date + '" aria-pressed="' + (d.date === state.barberSelectedDate ? 'true' : 'false') + '"' + (d.is_past ? ' disabled' : '') + '>' +
      '<span class="day-num">' + d.day + '</span>' +
      (tag ? '<span class="day-tag">' + tag + '</span>' : '') +
      '</button>';
  }

  const selectedDate = state.barberSelectedDate;
  let detailHtml = '<div class="barber-day-detail barber-day-empty"><span class="barber-day-detail-kicker">DAILY AVAILABILITY</span><p>Select a date on the calendar to manage its opening hours.</p></div>';
  if (selectedDate && state.barberSelectedSlotsLoading) {
    detailHtml = '<div class="barber-day-detail barber-day-empty"><span class="ui-spinner" aria-hidden="true"></span><p>Loading the selected date...</p></div>';
  } else if (selectedDate && state.barberSelectedDaySlots) {
    const dayInfo = state.barberSelectedDaySlots;
    const dateLabel = new Date(selectedDate + 'T12:00:00').toLocaleDateString(undefined, {
      weekday: 'long', year: 'numeric', month: 'long', day: 'numeric'
    });
    const isDayClosed = Boolean(dayInfo.is_manual_closed);
    const stateLabel = isDayClosed ? 'Day closed' : (dayInfo.is_fully_booked ? 'No times available' : 'Day open');
    const labels = { available: 'Available', blocked: 'Turned off', booked: 'Booked', past: 'Passed', closed: 'Day closed' };
    const slotRows = (dayInfo.slots || []).map((slot) => {
      const statusLabel = labels[slot.status] || slot.status;
      const locked = ['booked', 'past', 'closed'].includes(slot.status);
      const action = locked
        ? '<span class="barber-slot-locked">' + statusLabel + '</span>'
        : '<button type="button" class="barber-slot-action ' + (slot.status === 'blocked' ? 'is-off' : '') + '" data-toggle-slot="' + selectedDate + '" data-slot-time="' + slot.time + '">' + (slot.status === 'blocked' ? 'Turn on' : 'Turn off') + '</button>';
      return '<div class="barber-slot-row">' +
        '<span class="barber-slot-time">' + slot.time + '</span>' +
        '<span class="barber-slot-status status-' + slot.status + '">' + statusLabel + '</span>' +
        action + '</div>';
    }).join('');

    detailHtml = '<section class="barber-day-detail">' +
      '<div class="barber-day-detail-head"><div>' +
      '<span class="barber-day-detail-kicker">SELECTED DATE</span>' +
      '<h3>' + dateLabel + '</h3>' +
      '<p>' + dayInfo.available_count + ' available time' + (dayInfo.available_count === 1 ? '' : 's') + '</p>' +
      '</div><span class="barber-day-state ' + (isDayClosed ? 'is-closed' : 'is-open') + '">' + stateLabel + '</span></div>' +
      '<div class="barber-day-detail-actions"><span>Studio availability</span>' +
      '<button type="button" id="bcal-toggle-selected-day" class="barber-day-toggle ' + (isDayClosed ? 'is-open' : 'is-closed') + '">' + (isDayClosed ? 'Reopen this day' : 'Close this day') + '</button></div>' +
      '<div class="barber-slot-list">' + slotRows + '</div></section>';
  }

  return '<p class="sheet-subtitle">Choose a date to manage its hours. You can close the whole day or turn off individual time slots.</p>' +
    '<div class="calendar-card">' +
    '<div class="calendar-nav">' +
    '<button class="cal-nav-btn" id="bcal-prev" type="button">' + UI_ICONS.chevLeft + '</button>' +
    '<span class="calendar-month-label">' + monthLabel + '</span>' +
    '<button class="cal-nav-btn" id="bcal-next" type="button">' + UI_ICONS.chevRight + '</button>' +
    '</div><div class="calendar-weekdays">' +
    '<span>Mon</span><span>Tue</span><span>Wed</span><span>Thu</span><span>Fri</span><span>Sat</span><span>Sun</span>' +
    '</div><div class="calendar-grid">' + daysHtml + '</div></div>' + detailHtml;
}"""
    _js = _js[:_build_start] + _new_builder + "\n\n" + _js[_bind_start:]

    _bind_start = _js.find("function bindBarberScheduleEvents() {")
    _bind_end = _js.find("\n\n\nif (!window.__barberNewBookingUiListener)", _bind_start)
    if _bind_start < 0 or _bind_end < 0:
        raise RuntimeError("Could not safely locate the barber schedule event handlers.")
    _new_binder = r"""function bindBarberScheduleEvents() {
  document.getElementById('bcal-prev').addEventListener('click', async () => {
    state.barberCalMonth -= 1;
    if (state.barberCalMonth < 1) {
      state.barberCalMonth = 12;
      state.barberCalYear -= 1;
    }
    state.barberSelectedDate = '';
    state.barberSelectedDaySlots = null;
    state.barberSelectedSlotsLoading = false;
    await refreshBarberData();
    renderBarberModal();
  });

  document.getElementById('bcal-next').addEventListener('click', async () => {
    state.barberCalMonth += 1;
    if (state.barberCalMonth > 12) {
      state.barberCalMonth = 1;
      state.barberCalYear += 1;
    }
    state.barberSelectedDate = '';
    state.barberSelectedDaySlots = null;
    state.barberSelectedSlotsLoading = false;
    await refreshBarberData();
    renderBarberModal();
  });

  els.barberModalBody.querySelectorAll('[data-select-day]:not(:disabled)').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const selectedDate = btn.dataset.selectDay;
      state.barberSelectedDate = selectedDate;
      state.barberSelectedDaySlots = null;
      state.barberSelectedSlotsLoading = true;
      renderBarberModal();
      try {
        const result = await api.getSlots(selectedDate);
        if (state.barberSelectedDate === selectedDate) {
          state.barberSelectedDaySlots = result;
        }
      } catch (error) {
        showToast(error.message || 'Could not load this date.', true);
      } finally {
        if (state.barberSelectedDate === selectedDate) {
          state.barberSelectedSlotsLoading = false;
          renderBarberModal();
        }
      }
    });
  });

  const dayToggle = document.getElementById('bcal-toggle-selected-day');
  if (dayToggle) {
    dayToggle.addEventListener('click', async () => {
      const selectedDate = state.barberSelectedDate;
      if (!selectedDate) return;
      setButtonLoading(dayToggle, 'Updating...');
      try {
        const result = await api.barberToggleClosedDay(selectedDate, 'Closed by Barber');
        await refreshBarberData();
        state.barberSelectedDaySlots = await api.getSlots(selectedDate);
        state.barberSelectedSlotsLoading = false;
        renderBarberModal();
        showToast(result.is_manual_closed ? (selectedDate + ' marked Closed.') : (selectedDate + ' reopened.'));
      } catch (error) {
        restoreButton(dayToggle);
        showToast(error.message || 'Could not update this date.', true);
      }
    });
  }

  els.barberModalBody.querySelectorAll('[data-toggle-slot]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const selectedDate = btn.dataset.toggleSlot;
      const selectedTime = btn.dataset.slotTime;
      setButtonLoading(btn, 'Saving...');
      try {
        const result = await api.barberToggleBlockedSlot(selectedDate, selectedTime);
        await refreshBarberData();
        state.barberSelectedDate = selectedDate;
        state.barberSelectedDaySlots = await api.getSlots(selectedDate);
        state.barberSelectedSlotsLoading = false;
        renderBarberModal();
        showToast(result.is_blocked ? (selectedTime + ' turned off.') : (selectedTime + ' is available again.'));
      } catch (error) {
        restoreButton(btn);
        showToast(error.message || 'Could not update this time slot.', true);
      }
    });
  });
}"""
    _js = _js[:_bind_start] + _new_binder + _js[_bind_end:]
    _app_js_path.write_text(_js, encoding="utf-8")

    _api_js = _api_js_path.read_text(encoding="utf-8")
    _api_old = """  barberToggleClosedDay: (date, reason) =>
    request('/api/barber/closed-days/toggle', {
      method: 'POST',
      body: JSON.stringify({ date, reason }),
    }),"""
    _api_new = _api_old + """
  barberToggleBlockedSlot: (date, time) =>
    request('/api/barber/blocked-slots/toggle', {
      method: 'POST',
      body: JSON.stringify({ date, time }),
    }),"""
    if _api_old in _api_js:
        _api_js = _api_js.replace(_api_old, _api_new, 1)
    elif "barberToggleBlockedSlot: (date, time)" not in _api_js:
        raise RuntimeError("Could not safely add the blocked-time API client method.")
    _api_js_path.write_text(_api_js, encoding="utf-8")

    _css = _css_path.read_text(encoding="utf-8")
    _css_marker = "/* Barber day and time availability controls */"
    if _css_marker not in _css:
        _css += r"""

/* Barber day and time availability controls */
.barber-day-detail {
  margin-top: 18px;
  padding: 20px;
  border: 1px solid rgba(212, 175, 122, .2);
  border-radius: 18px;
  background: linear-gradient(145deg, rgba(25, 32, 42, .94), rgba(15, 20, 28, .96));
}
.barber-day-detail-head,
.barber-day-detail-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}
.barber-day-detail-kicker {
  display: block;
  color: #c7a779;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: .15em;
}
.barber-day-detail-head h3 {
  margin: 6px 0 4px;
  color: #f2eee7;
  font-size: 18px;
  font-weight: 700;
}
.barber-day-detail-head p,
.barber-day-detail-actions > span {
  margin: 0;
  color: #9ba5b3;
  font-size: 12px;
}
.barber-day-state,
.barber-slot-status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  padding: 6px 10px;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
  background: rgba(148, 163, 184, .12);
  color: #cbd5e1;
}
.barber-day-state.is-open,
.barber-slot-status.status-available {
  background: rgba(45, 184, 132, .12);
  color: #73d7aa;
}
.barber-day-state.is-closed,
.barber-slot-status.status-blocked,
.barber-slot-status.status-closed {
  background: rgba(220, 91, 91, .12);
  color: #f19b9b;
}
.barber-slot-status.status-booked {
  background: rgba(212, 175, 122, .14);
  color: #e6c99c;
}
.barber-day-detail-actions {
  margin: 18px 0 14px;
  padding: 14px 0;
  border-top: 1px solid rgba(212, 175, 122, .14);
  border-bottom: 1px solid rgba(212, 175, 122, .14);
}
.barber-day-toggle,
.barber-slot-action {
  min-height: 34px;
  padding: 0 13px;
  border: 1px solid rgba(212, 175, 122, .32);
  border-radius: 10px;
  background: rgba(212, 175, 122, .1);
  color: #e7c99b;
  font: inherit;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}
.barber-day-toggle.is-open,
.barber-slot-action.is-off {
  border-color: rgba(75, 190, 145, .32);
  background: rgba(75, 190, 145, .1);
  color: #83d6b0;
}
.barber-slot-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 9px;
}
.barber-slot-row {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  min-height: 54px;
  padding: 8px 10px;
  border: 1px solid rgba(148, 163, 184, .12);
  border-radius: 12px;
  background: rgba(255, 255, 255, .025);
}
.barber-slot-time {
  color: #f3eee5;
  font-size: 13px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.barber-slot-locked {
  color: #8994a3;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
}
.barber-slot-action {
  min-height: 30px;
  padding: 0 10px;
}
.barber-day-empty {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  color: #9ba5b3;
}
.barber-day-empty p { margin: 0; font-size: 13px; }
.cal-day.selected-day {
  outline: 2px solid #d4af7a;
  outline-offset: 2px;
}
@media (max-width: 600px) {
  .barber-day-detail { padding: 15px; }
  .barber-day-detail-head { align-items: flex-start; flex-direction: column; }
  .barber-day-detail-actions { align-items: flex-start; flex-direction: column; }
  .barber-slot-list { grid-template-columns: 1fr; }
}
"""
        _css_path.write_text(_css, encoding="utf-8")

    import db as _db
    import server as _server
    import application as _application
    if not hasattr(_db, "_barber_original_get_day_slots"):
        _db._barber_original_get_day_slots = _db.get_day_slots
        _db._barber_original_get_month_availability = _db.get_month_availability

    _schema_ready = False

    def _ensure_blocked_slots_table():
        nonlocal _schema_ready
        if _schema_ready:
            return
        with _db.get_connection() as _conn:
            _conn.execute(
                """CREATE TABLE IF NOT EXISTS barber_blocked_slots (
                    booking_date TEXT NOT NULL,
                    booking_time TEXT NOT NULL,
                    PRIMARY KEY (booking_date, booking_time)
                )"""
            )
        _schema_ready = True

    def _get_day_slots_with_blocks(target_date_str):
        _ensure_blocked_slots_table()
        _info = _db._barber_original_get_day_slots(target_date_str)
        with _db.get_connection() as _conn:
            _rows = _conn.execute(
                "SELECT booking_time FROM barber_blocked_slots WHERE booking_date = ?",
                (target_date_str,),
            ).fetchall()
        _blocked = {str(_row["booking_time"]) for _row in _rows}
        for _slot in _info.get("slots", []):
            if _slot.get("time") in _blocked and _slot.get("status") == "available":
                _slot["available"] = False
                _slot["status"] = "blocked"
        _available_count = sum(1 for _slot in _info.get("slots", []) if _slot.get("status") == "available")
        _info["available_count"] = _available_count
        _is_past = bool(_info.get("is_past"))
        _is_manual_closed = bool(_info.get("is_manual_closed"))
        _is_fully_booked = (not _is_past) and (not _is_manual_closed) and (_available_count == 0)
        _info["is_fully_booked"] = _is_fully_booked
        _info["is_closed"] = _is_past or _is_manual_closed or _is_fully_booked
        if _is_fully_booked and not _info.get("closed_reason"):
            _info["closed_reason"] = "No available time slots"
        return _info

    def _get_month_availability_with_blocks(year, month):
        _days = _db._barber_original_get_month_availability(year, month)
        if not _days:
            return _days

        _start_date = _days[0]["date"]
        _end_date = _days[-1]["date"]
        _ensure_blocked_slots_table()
        with _db.get_connection() as _conn:
            _blocked_rows = _conn.execute(
                """SELECT blocked.booking_date, blocked.booking_time
                   FROM barber_blocked_slots AS blocked
                   LEFT JOIN bookings AS booking
                     ON booking.booking_date = blocked.booking_date
                    AND booking.booking_time = blocked.booking_time
                    AND booking.status = 'confirmed'
                   WHERE blocked.booking_date BETWEEN ? AND ?
                     AND booking.id IS NULL""",
                (_start_date, _end_date),
            ).fetchall()

        _blocked_by_day = {}
        for _row in _blocked_rows:
            _blocked_by_day.setdefault(str(_row["booking_date"]), set()).add(str(_row["booking_time"]))

        _today = _db.date.today()
        _now_hhmm = _db.datetime.now().strftime("%H:%M")
        _valid_slots = set(_db.STUDIO_SLOTS)
        for _day in _days:
            if _day.get("is_past") or _day.get("is_manual_closed"):
                continue

            _blocked_times = _blocked_by_day.get(_day["date"], set()) & _valid_slots
            if _day.get("is_today"):
                _blocked_times = {slot for slot in _blocked_times if slot > _now_hhmm}

            if _blocked_times:
                _day["available_count"] = max(0, int(_day.get("available_count", 0)) - len(_blocked_times))

            _is_fully_booked = int(_day.get("available_count", 0)) == 0
            _day["is_fully_booked"] = _is_fully_booked
            _day["is_closed"] = bool(_day.get("is_past") or _day.get("is_manual_closed") or _is_fully_booked)
            if _is_fully_booked and not _day.get("is_manual_closed"):
                _day["reason"] = "No available time slots"

        return _days

    _db.get_day_slots = _get_day_slots_with_blocks
    _db.get_month_availability = _get_month_availability_with_blocks
    _server.get_day_slots = _get_day_slots_with_blocks
    _server.get_month_availability = _get_month_availability_with_blocks

    async def _handle_barber_toggle_blocked_slot(_request):
        _server.require_barber(_request)
        _data = await _server.read_json(_request)
        _target_date = str(_data.get("date", "")).strip()
        _target_time = str(_data.get("time", "")).strip()
        try:
            _schedule_date.fromisoformat(_target_date)
        except Exception:
            return _server.json_error("Invalid date format. Expected YYYY-MM-DD.")
        if _target_time not in _db.STUDIO_SLOTS:
            return _server.json_error("Invalid time slot.")

        _info = _get_day_slots_with_blocks(_target_date)
        _slot = next((_item for _item in _info.get("slots", []) if _item.get("time") == _target_time), None)
        if not _slot or _slot.get("status") not in {"available", "blocked"}:
            return _server.json_error("Only future, unbooked time slots can be changed.", status=409)

        with _db.get_connection() as _conn:
            _existing = _conn.execute(
                "SELECT booking_time FROM barber_blocked_slots WHERE booking_date = ? AND booking_time = ?",
                (_target_date, _target_time),
            ).fetchone()
            if _existing:
                _conn.execute(
                    "DELETE FROM barber_blocked_slots WHERE booking_date = ? AND booking_time = ?",
                    (_target_date, _target_time),
                )
                _is_blocked = False
            else:
                _conn.execute(
                    "INSERT INTO barber_blocked_slots (booking_date, booking_time) VALUES (?, ?) ON CONFLICT DO NOTHING",
                    (_target_date, _target_time),
                )
                _is_blocked = True

        return _server.web.json_response({
            "ok": True,
            "date": _target_date,
            "time": _target_time,
            "is_blocked": _is_blocked,
        })

    _route_path = "/api/barber/blocked-slots/toggle"
    _existing_paths = {getattr(_route, "path", None) for _route in getattr(app, "routes", [])}
    if _route_path not in _existing_paths:
        app.add_api_route(
            _route_path,
            _application._route(_handle_barber_toggle_blocked_slot),
            methods=["POST"],
        )

    _logger.info("Standalone login now returns to the home page; barber date and per-time availability controls are enabled.")


_patch_login_home_and_barber_schedule_controls()



def _patch_barber_dashboard_arabic_refresh():
    """Apply Arabic-only barber dashboard, inline calendar details and sliding switches."""
    import re as _barber_re
    from pathlib import Path as _barber_Path

    _root = _barber_Path("/tmp/lumiere-barber-runtime/static")
    _js_path = _root / "js" / "app.js"
    _css_path = _root / "css" / "styles.css"
    _html_path = _root / "barber.html"
    if not _js_path.is_file() or not _css_path.is_file() or not _html_path.is_file():
        raise RuntimeError("Could not locate barber dashboard assets.")

    _html = _html_path.read_text(encoding="utf-8")
    _html = _html.replace("<title>Barber Hacen | Dashboard</title>", "<title>لوحة التحكم</title>", 1)
    _html = _barber_re.sub(r'<header class="portal-topline">.*?</header>\s*', "", _html, count=1, flags=_barber_re.S)
    _html = _barber_re.sub(r'<div class="portal-heading">.*?</div>\s*', "", _html, count=1, flags=_barber_re.S)
    _html = _html.replace('aria-label="Sign out"', 'aria-label="تسجيل الخروج"', 1)
    _html_path.write_text(_html, encoding="utf-8")

    _js = _js_path.read_text(encoding="utf-8")
    _js = _js.replace("const language = getLocale();", "const language = IS_DEDICATED_BARBER_PORTAL ? 'ar' : getLocale();", 1)

    _render_start = _js.find("function renderBarberModal() {")
    _login_start = _js.find("    barberPanel.classList.add('login-mode');", _render_start)
    _login_end = _js.find("    bindPasswordToggles(els.barberModalBody);", _login_start)
    if _render_start < 0 or _login_start < 0 or _login_end < 0:
        raise RuntimeError("Could not locate barber login markup.")
    _login = r"""    barberPanel.classList.add('login-mode');
    els.barberModalClose.hidden = true;
    els.barberModal.setAttribute('dir', 'rtl');
    els.barberModal.setAttribute('lang', 'ar');
    els.barberModalTitle.textContent = 'لوحة التحكم';
    els.barberModalTitle.setAttribute('dir', 'rtl');
    els.barberModalBody.setAttribute('dir', 'rtl');
    els.barberModalBody.innerHTML =
      '<form class="form-grid barber-login-minimal" id="barber-login-form" dir="rtl" autocomplete="on">' +
        '<div id="barber-login-err" aria-live="polite"></div>' +
        '<input class="text-input" id="barber-id" name="username" type="text" placeholder="رقم الهاتف أو المعرّف أو البريد الإلكتروني" aria-label="رقم الهاتف أو المعرّف أو البريد الإلكتروني" autocomplete="username" required />' +
        '<div class="input-wrap barber-login-password-wrap">' +
          '<input class="text-input has-toggle" id="barber-pw" name="password" type="password" placeholder="كلمة المرور" aria-label="كلمة المرور" autocomplete="current-password" required />' +
          '<button type="button" class="pw-toggle-btn" data-toggle-pw="barber-pw" aria-label="إظهار كلمة المرور" title="إظهار كلمة المرور">' + UI_ICONS.eye + '</button>' +
        '</div>' +
        '<button class="btn btn-primary barber-login-submit" type="submit" aria-label="تسجيل الدخول" title="تسجيل الدخول"><span aria-hidden="true">↵</span></button>' +
      '</form>';
"""
    _js = _js[:_login_start] + _login + _js[_login_end:]
    _js = _js.replace("submitButton.textContent = 'Signing in…';", "submitButton.textContent = 'جارٍ تسجيل الدخول…';", 1)
    _js = _js.replace("escapeHtml(err.message || 'Sign in failed. Please try again.')", "escapeHtml(barberArabicErrorMessage(err.message))", 1)

    _tick = chr(96)
    _dollar = chr(36)
    _old_title = "els.barberModalTitle.innerHTML = " + _tick + _dollar + "{UI_ICONS.shield}<span>LUMIÈRE · Barber Command Center</span>" + _tick + ";"
    _js = _js.replace(_old_title, "els.barberModalTitle.textContent = 'لوحة التحكم';", 1)
    _js = _js.replace(
        "els.barberModalTitle.innerHTML = UI_ICONS.shield + '<span>Barber Hacen · Dashboard</span>';",
        "els.barberModalTitle.textContent = 'لوحة التحكم';",
        1,
    )

    _builder_start = _js.find("function buildBarberScheduleHtml() {")
    _builder_end = _js.find("\nfunction bindBarberScheduleEvents()", _builder_start)
    if _builder_start < 0 or _builder_end < 0:
        raise RuntimeError("Could not locate barber calendar renderer.")
    _builder = r"""function buildBarberScheduleHtml() {
  const monthLabel = new Date(state.barberCalYear, state.barberCalMonth - 1, 1).toLocaleDateString('ar-DZ', { month: 'long', year: 'numeric' });
  const firstWeekday = state.barberCalDays.length > 0 ? state.barberCalDays[0].weekday : 0;
  const selectedDate = state.barberSelectedDate;
  let daysHtml = '';
  for (let i = 0; i < firstWeekday; i++) daysHtml += '<div class="cal-day empty"></div>';

  let detailHtml = '';
  if (selectedDate && state.barberSelectedSlotsLoading) {
    detailHtml = '<section class="barber-day-detail barber-day-empty" aria-live="polite"><span class="ui-spinner" aria-hidden="true"></span><p>جارٍ تحميل تفاصيل اليوم…</p></section>';
  } else if (selectedDate && state.barberSelectedDaySlots) {
    const dayInfo = state.barberSelectedDaySlots;
    const dateLabel = new Date(selectedDate + 'T12:00:00').toLocaleDateString('ar-DZ', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
    const isDayClosed = Boolean(dayInfo.is_manual_closed);
    const isDayEnabled = !isDayClosed;
    const stateLabel = isDayClosed ? 'اليوم مغلق' : (dayInfo.is_fully_booked ? 'لا توجد أوقات متاحة' : 'اليوم مفتوح');
    const labels = { available: 'متاح', blocked: 'متوقف', booked: 'محجوز', past: 'انتهى الوقت', closed: 'اليوم مغلق' };
    const slotRows = (dayInfo.slots || []).map((slot) => {
      const statusLabel = labels[slot.status] || 'غير متاح';
      const locked = ['booked', 'past', 'closed'].includes(slot.status);
      const enabled = slot.status === 'available';
      const action = locked
        ? '<span class="barber-slot-locked">' + statusLabel + '</span>'
        : '<button type="button" role="switch" class="barber-switch barber-slot-switch ' + (enabled ? 'is-on' : 'is-off') + '" aria-checked="' + (enabled ? 'true' : 'false') + '" aria-label="' + (enabled ? 'إيقاف الفترة ' : 'تفعيل الفترة ') + slot.time + '" data-toggle-slot="' + selectedDate + '" data-slot-time="' + slot.time + '"><span class="barber-switch-thumb" aria-hidden="true"></span></button>';
      return '<div class="barber-slot-row"><span class="barber-slot-time">' + slot.time + '</span><span class="barber-slot-status status-' + slot.status + '">' + statusLabel + '</span>' + action + '</div>';
    }).join('');
    detailHtml = '<section class="barber-day-detail">' +
      '<div class="barber-day-detail-head"><div><span class="barber-day-detail-kicker">إدارة اليوم المحدد</span><h3>' + dateLabel + '</h3><p>' + dayInfo.available_count + ' فترة متاحة</p></div>' +
      '<span class="barber-day-state ' + (isDayClosed ? 'is-closed' : 'is-open') + '">' + stateLabel + '</span></div>' +
      '<div class="barber-day-detail-actions"><span>استقبال الحجوزات في هذا اليوم</span>' +
      '<button type="button" role="switch" id="bcal-toggle-selected-day" class="barber-switch barber-day-switch ' + (isDayEnabled ? 'is-on' : 'is-off') + '" aria-checked="' + (isDayEnabled ? 'true' : 'false') + '" aria-label="' + (isDayEnabled ? 'إغلاق اليوم' : 'فتح اليوم') + '"><span class="barber-switch-thumb" aria-hidden="true"></span></button></div>' +
      '<div class="barber-slot-list">' + slotRows + '</div></section>';
  }

  for (const d of state.barberCalDays) {
    const cls = ['cal-day'];
    if (d.is_past) cls.push('past');
    else if (d.is_manual_closed) cls.push('closed');
    else if (d.is_fully_booked) cls.push('selected');
    if (d.date === selectedDate) cls.push('selected-day');
    const tag = d.is_past ? '' : d.is_manual_closed ? 'مغلق' : d.is_fully_booked ? 'ممتلئ' : (d.available_count + ' متاح');
    const dayButton = '<button type="button" class="' + cls.join(' ') + '" data-select-day="' + d.date + '" aria-pressed="' + (d.date === selectedDate ? 'true' : 'false') + '" aria-expanded="' + (d.date === selectedDate ? 'true' : 'false') + '" aria-label="إدارة يوم ' + d.day + '"' + (d.is_past ? ' disabled' : '') + '><span class="day-num">' + d.day + '</span>' + (tag ? '<span class="day-tag">' + tag + '</span>' : '') + '</button>';
    daysHtml += d.date === selectedDate
      ? '<div class="barber-calendar-expanded-day"><div class="barber-calendar-expanded-head">' + dayButton + '</div>' + detailHtml + '</div>'
      : dayButton;
  }

  return '<div class="barber-schedule-content" dir="rtl"><div class="calendar-card">' +
    '<div class="calendar-nav"><button class="cal-nav-btn" id="bcal-prev" type="button" aria-label="الشهر السابق">' + UI_ICONS.chevRight + '</button>' +
    '<span class="calendar-month-label">' + monthLabel + '</span>' +
    '<button class="cal-nav-btn" id="bcal-next" type="button" aria-label="الشهر التالي">' + UI_ICONS.chevLeft + '</button></div>' +
    '<div class="calendar-weekdays" dir="ltr"><span>الاثنين</span><span>الثلاثاء</span><span>الأربعاء</span><span>الخميس</span><span>الجمعة</span><span>السبت</span><span>الأحد</span></div>' +
    '<div class="calendar-grid" dir="ltr">' + daysHtml + '</div></div></div>';
}"""
    _js = _js[:_builder_start] + _builder + _js[_builder_end:]

    _binder_start = _js.find("function bindBarberScheduleEvents() {")
    _binder_end = _js.find("\n\n\nif (!window.__barberNewBookingUiListener)", _binder_start)
    if _binder_start < 0 or _binder_end < 0:
        raise RuntimeError("Could not locate barber calendar event handlers.")
    _binder = r"""function bindBarberScheduleEvents() {
  document.getElementById('bcal-prev').addEventListener('click', async () => {
    state.barberCalMonth -= 1;
    if (state.barberCalMonth < 1) { state.barberCalMonth = 12; state.barberCalYear -= 1; }
    state.barberSelectedDate = '';
    state.barberSelectedDaySlots = null;
    state.barberSelectedSlotsLoading = false;
    await refreshBarberData();
    renderBarberModal();
  });
  document.getElementById('bcal-next').addEventListener('click', async () => {
    state.barberCalMonth += 1;
    if (state.barberCalMonth > 12) { state.barberCalMonth = 1; state.barberCalYear += 1; }
    state.barberSelectedDate = '';
    state.barberSelectedDaySlots = null;
    state.barberSelectedSlotsLoading = false;
    await refreshBarberData();
    renderBarberModal();
  });
  els.barberModalBody.querySelectorAll('[data-select-day]:not(:disabled)').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const selectedDate = btn.dataset.selectDay;
      if (state.barberSelectedDate === selectedDate) {
        state.barberSelectedDate = '';
        state.barberSelectedDaySlots = null;
        state.barberSelectedSlotsLoading = false;
        renderBarberModal();
        return;
      }
      state.barberSelectedDate = selectedDate;
      state.barberSelectedDaySlots = null;
      state.barberSelectedSlotsLoading = true;
      renderBarberModal();
      try {
        const result = await api.getSlots(selectedDate);
        if (state.barberSelectedDate === selectedDate) state.barberSelectedDaySlots = result;
      } catch (error) {
        showToast(error.message || 'تعذر تحميل تفاصيل هذا اليوم.', true);
      } finally {
        if (state.barberSelectedDate === selectedDate) {
          state.barberSelectedSlotsLoading = false;
          renderBarberModal();
        }
      }
    });
  });
  const dayToggle = document.getElementById('bcal-toggle-selected-day');
  if (dayToggle) dayToggle.addEventListener('click', async () => {
    const selectedDate = state.barberSelectedDate;
    if (!selectedDate) return;
    dayToggle.disabled = true;
    dayToggle.classList.add('is-loading');
    try {
      const result = await api.barberToggleClosedDay(selectedDate, 'Closed by Barber');
      await refreshBarberData();
      state.barberSelectedDaySlots = await api.getSlots(selectedDate);
      state.barberSelectedSlotsLoading = false;
      renderBarberModal();
      showToast(result.is_manual_closed ? 'تم إغلاق اليوم.' : 'تم فتح اليوم مجدداً.');
    } catch (error) {
      dayToggle.disabled = false;
      dayToggle.classList.remove('is-loading');
      showToast(error.message || 'تعذر تحديث حالة اليوم.', true);
    }
  });
  els.barberModalBody.querySelectorAll('[data-toggle-slot]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const selectedDate = btn.dataset.toggleSlot;
      const selectedTime = btn.dataset.slotTime;
      btn.disabled = true;
      btn.classList.add('is-loading');
      try {
        const result = await api.barberToggleBlockedSlot(selectedDate, selectedTime);
        await refreshBarberData();
        state.barberSelectedDate = selectedDate;
        state.barberSelectedDaySlots = await api.getSlots(selectedDate);
        state.barberSelectedSlotsLoading = false;
        renderBarberModal();
        showToast(result.is_blocked ? 'تم إيقاف الفترة الزمنية.' : 'تم تفعيل الفترة الزمنية.');
      } catch (error) {
        btn.disabled = false;
        btn.classList.remove('is-loading');
        showToast(error.message || 'تعذر تحديث هذه الفترة.', true);
      }
    });
  });
}"""
    _js = _js[:_binder_start] + _binder + _js[_binder_end:]

    _arabic_runtime = r"""
function barberArabicText(value, useFallback = false) {
  const raw = String(value == null ? '' : value);
  const normalized = raw.trim().replace(/\s+/g, ' ');
  const map = {
    'Dashboard opened, but some information could not be refreshed.': 'تم فتح لوحة التحكم، لكن تعذر تحديث بعض المعلومات.',
    'Could not load the barber dashboard.': 'تعذر تحميل لوحة التحكم.',
    'Signing in...': 'جارٍ تسجيل الدخول…', 'Signing in…': 'جارٍ تسجيل الدخول…',
    'You are signed in. Some dashboard information could not load; please refresh to retry.': 'تم تسجيل الدخول، لكن تعذر تحميل بعض بيانات اللوحة. حدّث الصفحة للمحاولة مجدداً.',
    'Welcome back to the Barber Studio.': 'مرحباً بعودتك.',
    'You are signed in, but the dashboard could not fully load. Please refresh to retry.': 'تم تسجيل الدخول، لكن تعذر تحميل لوحة التحكم بالكامل. حدّث الصفحة للمحاولة مجدداً.',
    'Signed in successfully.': 'تم تسجيل الدخول بنجاح.', 'Signed out cleanly.': 'تم تسجيل الخروج بنجاح.',
    'Sign out': 'تسجيل الخروج', 'Sign in failed. Please try again.': 'فشل تسجيل الدخول. تحقق من البيانات وحاول مجدداً.',
    'Invalid credentials': 'بيانات الدخول غير صحيحة.', 'Invalid barber credentials.': 'بيانات دخول الحلاق غير صحيحة.',
    'Reservation status': 'حالة الحجوزات',
    'Reservations are open and clients can book.': 'الحجوزات مفتوحة ويمكن للعملاء الحجز.',
    'Reservations are temporarily paused. No new bookings will be accepted.': 'الحجوزات متوقفة مؤقتاً ولن يتم قبول حجوزات جديدة.',
    'Turn off reservations': 'إيقاف الحجوزات', 'Turn on reservations': 'تفعيل الحجوزات',
    'Reservations paused.': 'تم إيقاف الحجوزات مؤقتاً.', 'Reservations resumed.': 'تم استئناف الحجوزات.',
    'Could not update reservation status.': 'تعذر تحديث حالة الحجوزات.',
    "Today's Sessions": 'مواعيد اليوم', 'Upcoming Confirmed': 'الحجوزات القادمة',
    'Active Services': 'الخدمات النشطة', 'Completed': 'مكتمل',
    'Booked Sessions': 'الحجوزات', 'Services Menu': 'الخدمات', 'Closed Days': 'جدول العمل',
    'Customer Accounts': 'حسابات العملاء',
    'Upcoming': 'القادمة', 'Today': 'اليوم', 'All': 'الكل', 'Cancelled': 'ملغاة', 'Confirmed': 'مؤكد',
    'Cancelled by Barber': 'ألغاه الحلاق', 'Cancelled by Client': 'ألغاه العميل',
    'Home visit': 'زيارة منزلية', 'At salon': 'في الصالون', 'Client': 'العميل',
    'Client address': 'عنوان العميل', 'No address provided': 'لم يتم تقديم عنوان',
    'Note Sent to Client': 'ملاحظة مرسلة للعميل', 'Call Client': 'اتصال بالعميل',
    'Copy #': 'نسخ الرقم', 'Mark Done': 'تحديد كمكتمل', 'Cancel & Put Note': 'إلغاء وإضافة ملاحظة',
    'Edit Note': 'تعديل الملاحظة', 'Search phone, ref, service...': 'ابحث برقم الهاتف أو المرجع أو الخدمة…',
    'No bookings match this filter.': 'لا توجد حجوزات مطابقة لهذا الاختيار.',
    'No bookings found.': 'لا توجد حجوزات.', 'No bookings yet.': 'لا توجد حجوزات بعد.',
    'Session marked as completed.': 'تم تحديد الموعد كمكتمل.',
    'Booking cancelled and note sent to client.': 'تم إلغاء الحجز وإرسال الملاحظة للعميل.',
    'Client note updated.': 'تم تحديث ملاحظة العميل.',
    'Changes update the client booking sheet immediately.': 'تُطبّق التغييرات مباشرة في صفحة حجز العملاء.',
    'Add Service': 'إضافة خدمة', '(Hidden)': '(مخفية)', 'Hidden': 'مخفي',
    'Hide': 'إخفاء', 'Show': 'إظهار', 'Edit': 'تعديل', 'Salon': 'الصالون', 'Home': 'المنزل',
    'Service hidden from booking menu.': 'تم إخفاء الخدمة من قائمة الحجز.',
    'Service activated.': 'تم تفعيل الخدمة.', 'Service removed.': 'تم حذف الخدمة.',
    'Hiding...': 'جارٍ الإخفاء…', 'Showing...': 'جارٍ الإظهار…', 'Removing...': 'جارٍ الحذف…',
    'Saving...': 'جارٍ الحفظ…', 'Updating...': 'جارٍ التحديث…',
    'Edit Service': 'تعديل الخدمة', 'New Studio Service': 'إضافة خدمة جديدة',
    'Service Name': 'اسم الخدمة', 'e.g. Executive Fade & Rinse': 'مثال: قص وتصفيف الشعر',
    'Description': 'الوصف', 'Describe what is included...': 'اكتب تفاصيل الخدمة…',
    'Salon price (DZD)': 'السعر في الصالون (دج)', 'Home visit price (DZD)': 'السعر للزيارة المنزلية (دج)',
    'Duration (min)': 'المدة (دقيقة)', 'Icon': 'الأيقونة', 'Cancel': 'إلغاء', 'Back': 'رجوع',
    'Save Changes': 'حفظ التغييرات', 'Create Service': 'إنشاء الخدمة',
    'Saving changes...': 'جارٍ حفظ التغييرات…', 'Creating service...': 'جارٍ إنشاء الخدمة…',
    'Cancel Booking & Notify Client': 'إلغاء الحجز وإبلاغ العميل',
    'Update Barber Note': 'تحديث ملاحظة الحلاق',
    'Running behind schedule today — please pick another open hour.': 'يوجد تأخير في المواعيد اليوم، يرجى اختيار ساعة أخرى متاحة.',
    'Studio emergency closure — kindly rebook at your convenience.': 'إغلاق طارئ للصالون، يرجى إعادة الحجز في الوقت المناسب لكم.',
    'Apologies, I need to reschedule this slot. Call me to arrange priority seating.': 'نعتذر، أحتاج إلى تغيير هذا الموعد. يرجى الاتصال بي لتحديد موعد بديل.',
    "Note sent to client's booking list": 'الملاحظة التي ستظهر في قائمة حجوزات العميل',
    'Write a clear message for the client...': 'اكتب رسالة واضحة للعميل…',
    'Confirm Cancel & Send Note': 'تأكيد الإلغاء وإرسال الملاحظة', 'Save Note': 'حفظ الملاحظة',
    'Create Barber Account': 'إنشاء حساب حلاق', 'Barber Accounts': 'حسابات الحلاقين',
    'Phone or ID': 'رقم الهاتف أو المعرّف', 'Password': 'كلمة المرور',
    'Active': 'نشط', 'Inactive': 'غير نشط', 'Account Management': 'إدارة الحسابات',
    'Search accounts...': 'ابحث عن حساب…', 'No accounts found.': 'لم يتم العثور على حسابات.',
    'Save': 'حفظ', 'Delete': 'حذف', 'Enable': 'تفعيل', 'Disable': 'إيقاف', 'Create': 'إنشاء', 'Update': 'تحديث'
  };
  if (Object.prototype.hasOwnProperty.call(map, normalized)) return map[normalized];
  let translated = normalized.replace(/\s+at\s+/gi, ' في ').replace(/\bmin\b/gi, 'دقيقة').replace(/\bDZD\b/gi, 'دج');
  const copied = translated.match(/^Copied\s+(.+)$/i);
  if (copied) return 'تم نسخ الرقم ' + copied[1];
  const phone = translated.match(/^Phone:\s*(.+)$/i);
  if (phone) return 'رقم الهاتف: ' + phone[1];
  if (useFallback && /[A-Za-zÀ-ÿ]/.test(translated)) return 'تعذر إتمام العملية. يرجى المحاولة مرة أخرى.';
  return raw;
}
function barberArabicErrorMessage(message) {
  return barberArabicText(message || 'تعذر تسجيل الدخول. تحقق من البيانات وحاول مجدداً.', true);
}
function localizeBarberDashboardArabic() {
  if (els.barberModal) {
    els.barberModal.setAttribute('dir', 'rtl');
    els.barberModal.setAttribute('lang', 'ar');
    if (els.barberModalTitle) {
      els.barberModalTitle.textContent = 'لوحة التحكم';
      els.barberModalTitle.setAttribute('dir', 'rtl');
    }
    if (els.barberModalBody) els.barberModalBody.setAttribute('dir', 'rtl');
  }
  const roots = [els.barberModalTitle, els.barberModalBody, els.actionModalTitle, els.actionModalBody].filter(Boolean);
  for (const root of roots) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const parent = node.parentElement;
      if (!parent || parent.closest('script,style,svg,.barber-client-name,.barber-client-meta,.phone-highlight,.booking-ref,.booking-location-value,.svc-chip,.service-desc,#svc-name,#svc-desc,#barber-note-textarea')) continue;
      if (parent.closest('.service-name') && !parent.closest('.optional-tag')) continue;
      if (parent.closest('.barber-note-callout') && !parent.closest('strong')) continue;
      const result = barberArabicText(node.nodeValue, true);
      if (result !== node.nodeValue) node.nodeValue = result;
    }
    root.querySelectorAll('[placeholder],[aria-label],[title],[aria-roledescription]').forEach((element) => {
      for (const attribute of ['placeholder','aria-label','title','aria-roledescription']) {
        if (!element.hasAttribute(attribute)) continue;
        const value = element.getAttribute(attribute);
        const result = barberArabicText(value, true);
        if (result !== value) element.setAttribute(attribute, result);
      }
    });
  }
}
const _barberRenderBeforeArabic = renderBarberModal;
renderBarberModal = function() {
  const result = _barberRenderBeforeArabic.apply(this, arguments);
  localizeBarberDashboardArabic();
  return result;
};
const _barberOpenModalBeforeArabic = openModal;
openModal = function(overlay) {
  const result = _barberOpenModalBeforeArabic.apply(this, arguments);
  if (overlay === els.actionModal && state.user && ['barber','admin'].includes(state.user.role)) localizeBarberDashboardArabic();
  return result;
};
const _barberToastBeforeArabic = showToast;
showToast = function(message, isError = false) {
  if (state.user && ['barber','admin'].includes(state.user.role)) message = barberArabicText(message, true);
  return _barberToastBeforeArabic(message, isError);
};
if (IS_DEDICATED_BARBER_PORTAL) {
  document.documentElement.lang = 'ar';
  document.documentElement.dir = 'rtl';
  document.body.setAttribute('dir', 'rtl');
}
"""
    _arabic_runtime = _arabic_runtime.replace(
        r"  let translated = normalized.replace(/\s+at\s+/gi, ' في ').replace(/\bmin\b/gi, 'دقيقة').replace(/\bDZD\b/gi, 'دج');",
        r"  let translated = normalized.replace(/\s+at\s+/gi, ' في ').replace(/\bmin\b/gi, 'دقيقة').replace(/\bDZD\b/gi, 'دج').replace(/\bSalon\b/gi, 'الصالون').replace(/\bHome\b/gi, 'المنزل');",
        1,
    )
    _js = _js.replace("els.barberModalClose.setAttribute('aria-label', 'Sign out');", "els.barberModalClose.setAttribute('aria-label', 'تسجيل الخروج');", 1)
    _js += "\n" + _arabic_runtime

    _dollar = chr(36)
    _js = _js.replace(_dollar + "{b.total_duration} min</div>", _dollar + "{b.total_duration} دقيقة</div>", 1)
    _date_old = _dollar + "{escapeHtml(formatReadableDate(b.booking_date))} at " + _dollar + "{escapeHtml(b.booking_time)}"
    _date_new = _dollar + "{escapeHtml(new Date(String(b.booking_date).slice(0, 10) + 'T12:00:00').toLocaleDateString('ar-DZ', { day: 'numeric', month: 'long', year: 'numeric' }))} في " + _dollar + "{escapeHtml(b.booking_time)}"
    _js = _js.replace(_date_old, _date_new, 1)
    _js = _js.replace("escapeHtml(b.client_name || 'Client')", "escapeHtml(b.client_name || 'العميل')", 1)
    _js_path.write_text(_js, encoding="utf-8")

    _css = _css_path.read_text(encoding="utf-8")
    _css_marker = "/* Arabic-only barber dashboard and animated availability switches */"
    if _css_marker not in _css:
        _css += r"""
/* Arabic-only barber dashboard and animated availability switches */
.barber-portal-page #barber-modal .modal-header { direction:rtl; justify-content:space-between; text-align:right; }
.barber-portal-page #barber-modal .modal-title { width:100%; direction:rtl; justify-content:flex-start; text-align:right; font-family:'Alexandria',sans-serif; }
.barber-portal-page #barber-modal .modal-title svg { display:none; }
.barber-portal-page #barber-modal .modal-body { direction:rtl; text-align:right; }
.barber-portal-page #barber-modal .barber-schedule-content { direction:rtl; }
.barber-portal-page #barber-modal .calendar-nav { direction:rtl; }
.barber-portal-page #barber-modal .calendar-grid,
.barber-portal-page #barber-modal .calendar-weekdays { direction:ltr; }
.barber-portal-page #barber-modal .calendar-weekdays span { direction:rtl; text-align:center; font-family:'Alexandria',sans-serif; }
.barber-portal-page #barber-modal .barber-day-detail,
.barber-portal-page #barber-modal .barber-day-detail-head,
.barber-portal-page #barber-modal .barber-day-detail-actions,
.barber-portal-page #barber-modal .barber-slot-row { direction:rtl; text-align:right; }
.barber-portal-page #barber-modal .barber-calendar-expanded-day {
  grid-column:1 / -1; width:100%; display:grid; gap:12px; padding:13px;
  border:1px solid rgba(212,175,122,.28); border-radius:16px;
  background:linear-gradient(145deg,rgba(25,32,42,.98),rgba(15,20,28,.99));
  animation:barber-day-expand .24s ease-out both; direction:rtl;
}
.barber-portal-page #barber-modal .barber-calendar-expanded-head { display:flex; justify-content:flex-start; }
.barber-portal-page #barber-modal .barber-calendar-expanded-head .cal-day { width:74px; min-height:58px; outline:2px solid #d4af7a; outline-offset:2px; }
.barber-portal-page #barber-modal .barber-calendar-expanded-day .barber-day-detail { margin:0; width:100%; box-sizing:border-box; }
@keyframes barber-day-expand { from { opacity:0; transform:translateY(-7px); } to { opacity:1; transform:translateY(0); } }
.barber-portal-page #barber-modal .barber-switch {
  position:relative; display:inline-flex; align-items:center; justify-content:flex-start;
  flex:0 0 50px; width:50px; min-width:50px; height:28px; min-height:28px;
  padding:3px; border:0; border-radius:999px; background:#46505f;
  direction:ltr; cursor:pointer; transition:background .22s ease, box-shadow .22s ease, opacity .2s ease;
  vertical-align:middle; box-shadow:inset 0 1px 3px rgba(0,0,0,.28);
}
.barber-portal-page #barber-modal .barber-switch.is-on { background:#27966d; box-shadow:0 0 0 3px rgba(39,150,109,.12),inset 0 1px 3px rgba(0,0,0,.2); }
.barber-portal-page #barber-modal .barber-switch.is-off { background:#515b69; }
.barber-portal-page #barber-modal .barber-switch-thumb {
  display:block; width:22px; height:22px; flex:0 0 22px; border-radius:50%;
  background:#fff; box-shadow:0 1px 4px rgba(0,0,0,.28);
  transform:translateX(0); transition:transform .22s cubic-bezier(.2,.8,.2,1);
}
.barber-portal-page #barber-modal .barber-switch.is-on .barber-switch-thumb { transform:translateX(22px); }
.barber-portal-page #barber-modal .barber-switch:disabled { cursor:wait; opacity:.65; }
.barber-portal-page #barber-modal .barber-switch.is-loading .barber-switch-thumb { animation:barber-switch-pulse .65s ease-in-out infinite alternate; }
@keyframes barber-switch-pulse { from { opacity:.65; } to { opacity:1; } }
.barber-portal-page #barber-modal .barber-slot-row { grid-template-columns:minmax(0,1fr) minmax(0,1fr) 50px; }
.barber-portal-page #barber-modal .barber-slot-row .barber-slot-time { text-align:right; }
.barber-portal-page #barber-modal .barber-slot-row .barber-slot-status { justify-self:start; }
.barber-portal-page #barber-modal .barber-slot-row .barber-switch { justify-self:end; }
.barber-portal-page #barber-modal .barber-day-detail-actions { flex-direction:row; }
.barber-portal-page #barber-modal .barber-day-detail-actions > span { text-align:right; }
.barber-portal-page #barber-modal .barber-day-detail-head h3,
.barber-portal-page #barber-modal .barber-day-detail-head p { text-align:right; }
.barber-portal-page #barber-modal .barber-day-detail-kicker { letter-spacing:0; }
.barber-portal-page #barber-modal .barber-login-minimal {
  width:min(100%,360px); margin:8px auto 18px; display:grid; gap:13px;
  direction:rtl; text-align:right; padding:8px 0;
}
.barber-portal-page #barber-modal .barber-login-minimal .text-input {
  min-height:50px; direction:rtl; text-align:right; font-family:'Alexandria',sans-serif;
}
.barber-portal-page #barber-modal .barber-login-password-wrap { direction:rtl; position:relative; }
.barber-portal-page #barber-modal .barber-login-password-wrap .text-input { padding-left:48px; padding-right:14px; }
.barber-portal-page #barber-modal .barber-login-password-wrap .pw-toggle-btn {
  left:12px; right:auto; top:50%; transform:translateY(-50%);
  z-index:2; width:32px; height:32px; display:grid; place-items:center;
}
.barber-portal-page #barber-modal .barber-login-submit {
  width:100%; height:50px; min-height:50px; justify-self:stretch; align-self:stretch;
  box-sizing:border-box; padding:0; font-size:24px; line-height:1;
  display:grid; place-items:center;
}
.barber-portal-page #barber-modal .barber-login-submit span { transform:rotate(180deg); }

/* Crystal-blue diamond finish for the home-visit address card. */
.barber-portal-page #barber-modal .booking-location-card {
  position:relative; isolation:isolate; overflow:hidden;
  border:1px solid rgba(143,215,255,.40); border-left:2px solid #93ddff;
  border-radius:12px;
  background:
    radial-gradient(ellipse at 8% 4%, rgba(142,224,255,.24), transparent 42%),
    radial-gradient(ellipse at 94% 100%, rgba(91,151,255,.25), transparent 48%),
    linear-gradient(118deg, #102b50 0%, #164878 48%, #1b639c 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.14), 0 7px 18px rgba(2,13,31,.22);
}
.barber-portal-page #barber-modal .booking-location-card::before {
  content:""; position:absolute; z-index:0; pointer-events:none;
  width:116px; height:116px; left:-35px; top:-72px;
  transform:rotate(45deg);
  border:1px solid rgba(196,238,255,.20);
  background:linear-gradient(135deg, rgba(231,249,255,.16), rgba(91,179,255,.025));
}
.barber-portal-page #barber-modal .booking-location-card::after {
  content:""; position:absolute; z-index:0; inset:0; pointer-events:none;
  background:linear-gradient(135deg, transparent 0 44%, rgba(192,235,255,.075) 44.2% 44.8%, transparent 45% 100%);
}
.barber-portal-page #barber-modal .booking-location-card > * { position:relative; z-index:1; }
.barber-portal-page #barber-modal .booking-location-icon {
  color:#e7f8ff; border:1px solid rgba(190,236,255,.28);
  background:linear-gradient(145deg, rgba(131,220,255,.30), rgba(65,139,219,.32));
  box-shadow:inset 0 1px 0 rgba(255,255,255,.15);
}
.barber-portal-page #barber-modal .booking-location-label {
  color:#bceaff !important; letter-spacing:0; text-shadow:0 1px 3px rgba(0,16,40,.34);
}
.barber-portal-page #barber-modal .booking-location-value {
  color:#f5fbff !important; font-weight:600; text-shadow:0 1px 3px rgba(0,16,40,.35);
}
@media (max-width:600px) {
  .barber-portal-page #barber-modal .barber-calendar-expanded-day { padding:10px; }
  .barber-portal-page #barber-modal .barber-slot-list { grid-template-columns:1fr; }
  .barber-portal-page #barber-modal .barber-day-detail-actions { align-items:center; flex-direction:row; }
}
"""
        _css_path.write_text(_css, encoding="utf-8")


_patch_barber_dashboard_arabic_refresh()


_client_ui_index_path = Path('/tmp/lumiere-barber-runtime/static/index.html')
if not _client_ui_index_path.is_file():
    raise RuntimeError('Could not locate the client homepage for the barber profile/loading-screen update.')
_client_ui_html = _client_ui_index_path.read_text(encoding='utf-8')
_client_ui_replacements = [
    ("'<section class=\"bdz-dialog\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"bdz-profile-title\">' +", "'<section class=\"bdz-dialog bdz-profile-dialog\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"bdz-profile-title\">' +"),
    ("'<p class=\"bdz-dialog-eyebrow\">Meet your barber</p>' +", "'' +"),
    ("'<h2 id=\"bdz-profile-title\">Hassan</h2>' +", "'<h2 id=\"bdz-profile-title\" lang=\"ar\" dir=\"rtl\">الحلاق حسان</h2>' +"),
    ("'<p class=\"bdz-dialog-role\">Barber at Lumière</p>' +", "'' +"),
    ("'<p class=\"bdz-dialog-copy\">A personal, detail-focused approach to men’s grooming. Every appointment is shaped around your preferred style, with care and attention from the first consultation to the final finish.</p>' +", "'<p class=\"bdz-dialog-copy\" lang=\"ar\" dir=\"rtl\">مرحبًا، أنا الحلاق حسان، حلاق محترف لدي أكثر من 40 عامًا من الخبرة في هذا المجال. مع هذه المنصة الجديدة، ستتمكن من حجز قصة شعرك التالية بسهولة ويسر دون إضاعة الوقت في المستقبل!</p>' +"),
]
for _old, _new in _client_ui_replacements:
    _count = _client_ui_html.count(_old)
    if _count != 1:
        raise RuntimeError('Could not safely locate one barber profile content fragment: ' + _old[:72])
    _client_ui_html = _client_ui_html.replace(_old, _new, 1)
_old_font_link = '<link href="https://fonts.googleapis.com/css2?family=Alexandria:wght@400;500;600;700&family=Noto+Sans+Arabic:wght@400;500;600;700&display=swap" rel="stylesheet" />'
_new_font_link = '<link href="https://fonts.googleapis.com/css2?family=Alexandria:wght@400;500;600;700&family=Noto+Sans+Arabic:wght@400;500;600;700&family=Tajawal:wght@400;500;600;700;800&display=swap" rel="stylesheet" />'
if _old_font_link in _client_ui_html:
    _client_ui_html = _client_ui_html.replace(_old_font_link, _new_font_link, 1)
elif _new_font_link not in _client_ui_html:
    raise RuntimeError('Could not safely add Tajawal to the homepage font request.')
_client_ui_style = r'''<style id="barber-profile-loader-polish">
/* Barber profile: only the requested Arabic name and biography remain visible. */
#bdz-interaction-dialog .bdz-profile-dialog { direction:rtl; text-align:right; }
#bdz-interaction-dialog .bdz-profile-dialog .bdz-dialog-emblem,
#bdz-interaction-dialog .bdz-profile-dialog .bdz-dialog-eyebrow,
#bdz-interaction-dialog .bdz-profile-dialog .bdz-dialog-role,
#bdz-interaction-dialog .bdz-profile-dialog .bdz-dialog-actions { display:none !important; }
#bdz-interaction-dialog .bdz-profile-dialog #bdz-profile-title {
  direction:rtl; text-align:right; margin:2px 0 15px;
  font-family:'Tajawal',sans-serif; font-size:27px; font-weight:800;
  letter-spacing:0; line-height:1.5;
}
#bdz-interaction-dialog .bdz-profile-dialog .bdz-dialog-copy {
  direction:rtl; text-align:right; width:100%; max-width:390px; margin:0;
  font-family:'Tajawal',sans-serif; font-size:17px; font-weight:500;
  letter-spacing:0; line-height:2; color:#e6eaf0;
}
/* Larger centered loader emblem and Tajawal Arabic typography. */
#barber-site-loader .barber-loader-content {
  width:min(360px,100%); gap:16px;
}
#barber-site-loader .barber-loader-emblem {
  width:88px; height:88px; flex:0 0 88px;
}
#barber-site-loader .barber-loader-emblem img {
  display:block; width:74px; height:74px; max-width:100%; max-height:100%; object-fit:contain;
}
#barber-site-loader .barber-loader-wordmark {
  margin-top:7px; font-family:'Tajawal',sans-serif !important;
  font-size:20px; font-weight:800; line-height:1.6;
  letter-spacing:0 !important; text-indent:0 !important; word-spacing:normal;
  direction:rtl; unicode-bidi:plaintext; text-rendering:optimizeLegibility;
}
#barber-site-loader .barber-loader-caption {
  font-family:'Tajawal',sans-serif !important; font-size:15px; font-weight:500;
  line-height:1.7; letter-spacing:0 !important; text-indent:0 !important;
  direction:rtl; unicode-bidi:plaintext; text-rendering:optimizeLegibility;
}
@media (max-width:600px) {
  #barber-site-loader .barber-loader-emblem { width:88px; height:88px; }
  #barber-site-loader .barber-loader-wordmark {
    font-size:21px; letter-spacing:0 !important; text-indent:0 !important;
    word-spacing:normal; white-space:normal;
  }
  #barber-site-loader .barber-loader-caption {
    font-size:16px; letter-spacing:0 !important; text-indent:0 !important;
    word-spacing:normal; white-space:normal;
  }
}
</style>
'''
if 'id="barber-profile-loader-polish"' not in _client_ui_html:
    if _client_ui_html.count('</head>') != 1:
        raise RuntimeError('Could not safely inject client profile/loading-screen styles.')
    _client_ui_html = _client_ui_html.replace('</head>', _client_ui_style + '</head>', 1)
_client_ui_index_path.write_text(_client_ui_html, encoding='utf-8')



_client_booking_app_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
if _client_booking_app_js_path.is_file():
    _client_booking_app_js = _client_booking_app_js_path.read_text(encoding="utf-8")
    _client_booking_titles = [
        (
            'els.clientModalTitle.innerHTML = `${UI_ICONS.user}<span>Client Account & Bookings</span>`;',
            'els.clientModalTitle.innerHTML = `${UI_ICONS.user}<span>${getLocale() === \'ar\' ? \'تسجيل الدخول\' : getLocale() === \'fr\' ? \'Se connecter\' : \'Log in\'}</span>`;',
        ),
        (
            'els.clientModalTitle.innerHTML = `${UI_ICONS.calendar}<span>My Bookings (${state.myBookings.length})</span>`;',
            'els.clientModalTitle.innerHTML = `${UI_ICONS.calendar}<span>${getLocale() === \'ar\' ? \'حجوزاتي\' : getLocale() === \'fr\' ? \'Mes réservations\' : \'My reservations\'}</span>`;',
        ),
        (
            "els.clientModalTitle.innerHTML = '<span>My Bookings</span>';",
            "els.clientModalTitle.innerHTML = `${UI_ICONS.calendar}<span>${getLocale() === \'ar\' ? \'حجوزاتي\' : getLocale() === \'fr\' ? \'Mes réservations\' : \'My reservations\'}</span>`;",
        ),
    ]
    for _old_title, _new_title in _client_booking_titles:
        if _client_booking_app_js.count(_old_title) != 1:
            raise RuntimeError("Could not safely update one client bookings modal title.")
        _client_booking_app_js = _client_booking_app_js.replace(_old_title, _new_title, 1)
    _client_booking_app_js_path.write_text(_client_booking_app_js, encoding="utf-8")

_client_booking_i18n_path = Path("/tmp/lumiere-barber-runtime/static/js/i18n.js")
if _client_booking_i18n_path.is_file():
    _client_booking_i18n = _client_booking_i18n_path.read_text(encoding="utf-8")
    _client_booking_i18n_anchor = "  'My Bookings': ['Mes réservations', 'حجوزاتي'],"
    _client_booking_i18n_entry = _client_booking_i18n_anchor + chr(10) + "  'Reserve Your Chair': ['Réservez votre fauteuil', 'احجز كرسيك'],"
    if _client_booking_i18n_anchor not in _client_booking_i18n:
        if "'Reserve Your Chair':" not in _client_booking_i18n:
            raise RuntimeError("Could not locate the client booking translations.")
    elif "'Reserve Your Chair':" not in _client_booking_i18n:
        _client_booking_i18n = _client_booking_i18n.replace(_client_booking_i18n_anchor, _client_booking_i18n_entry, 1)
    _client_booking_i18n_path.write_text(_client_booking_i18n, encoding="utf-8")


_visit_mode_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
_visit_mode_css_path = Path("/tmp/lumiere-barber-runtime/static/css/styles.css")
if not _visit_mode_js_path.is_file() or not _visit_mode_css_path.is_file():
    raise RuntimeError("The client booking assets could not be located.")

_visit_mode_js = _visit_mode_js_path.read_text(encoding="utf-8")
_visit_house_svg = """<span class="visit-mode-icon" aria-hidden="true"><svg class="visit-mode-illustration visit-mode-illustration-home" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="visit-house-roof-front" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f7e4b8"/><stop offset=".52" stop-color="#c9a56c"/><stop offset="1" stop-color="#866044"/></linearGradient><linearGradient id="visit-house-roof-side" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#e4c58c"/><stop offset="1" stop-color="#98704b"/></linearGradient><linearGradient id="visit-house-wall-front" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f0f4f7"/><stop offset="1" stop-color="#8da9bd"/></linearGradient><linearGradient id="visit-house-wall-side" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#b8d1e2"/><stop offset="1" stop-color="#52758f"/></linearGradient><linearGradient id="visit-house-door" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#37536b"/><stop offset="1" stop-color="#172c40"/></linearGradient><linearGradient id="visit-house-window" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#e8fbff"/><stop offset="1" stop-color="#77b6d5"/></linearGradient><filter id="visit-house-shadow" x="-30%" y="-30%" width="160%" height="170%"><feGaussianBlur stdDeviation="2.2"/></filter></defs><ellipse cx="32" cy="56.5" rx="22" ry="4.2" fill="#071522" opacity=".28" filter="url(#visit-house-shadow)"/><path d="M7.5 29.5 29 10.5v10L7.5 39.2Z" fill="url(#visit-house-roof-front)" stroke="#fff0cf" stroke-opacity=".58" stroke-width=".8"/><path d="M29 10.5 56.5 29.5v9.8L29 20.5Z" fill="url(#visit-house-roof-side)" stroke="#f5dfb3" stroke-opacity=".45" stroke-width=".8"/><path d="m12.5 33.5 16.5-11.8v31.5l-16.5 3.1Z" fill="url(#visit-house-wall-front)" stroke="#edf8ff" stroke-opacity=".65" stroke-width=".8"/><path d="m29 21.7 22 15.4v18.1l-22-2Z" fill="url(#visit-house-wall-side)" stroke="#e6f6ff" stroke-opacity=".48" stroke-width=".8"/><path d="m18.2 38.7 7.3-5.1v19.1l-7.3 1.3Z" fill="url(#visit-house-door)" stroke="#d5e8f5" stroke-opacity=".65" stroke-width=".7"/><path d="m35.1 33.8 9 6.2v7.2l-9-6Z" fill="url(#visit-house-window)" stroke="#eefaff" stroke-width=".9"/><path d="m39.6 36.8v7.1M35.2 37.4l8.9 6" stroke="#6b9fbd" stroke-width=".8" opacity=".9"/><path d="m10.8 29.3 18.2-15.8 23.1 16" fill="none" stroke="#fff5de" stroke-width="1.15" stroke-linecap="round" opacity=".85"/><path d="m29 23.3 19.6 13.6" stroke="#eaf8ff" stroke-width=".8" opacity=".5"/></svg></span>"""
_visit_scissors_svg = """<span class="visit-mode-icon" aria-hidden="true"><svg class="visit-mode-illustration visit-mode-illustration-scissors" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="visit-scissor-steel-top" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#ffffff"/><stop offset=".28" stop-color="#b9d7e8"/><stop offset=".58" stop-color="#658ca6"/><stop offset="1" stop-color="#e7f4fa"/></linearGradient><linearGradient id="visit-scissor-steel-bottom" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#dff4ff"/><stop offset=".46" stop-color="#6f9ab5"/><stop offset="1" stop-color="#f7fdff"/></linearGradient><linearGradient id="visit-scissor-ring" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#fff0cf"/><stop offset=".4" stop-color="#c6a16b"/><stop offset="1" stop-color="#79573e"/></linearGradient><linearGradient id="visit-scissor-arm" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f4fbff"/><stop offset=".5" stop-color="#7398b0"/><stop offset="1" stop-color="#d9edf7"/></linearGradient><filter id="visit-scissor-shadow" x="-30%" y="-30%" width="170%" height="170%"><feGaussianBlur stdDeviation="1.5"/></filter></defs><ellipse cx="34" cy="55" rx="23" ry="3.2" fill="#071522" opacity=".25" filter="url(#visit-scissor-shadow)"/><path d="M20.2 21.5 31.3 31.2M20.2 42.5l11.1-9.7" fill="none" stroke="#27445a" stroke-width="8.2" stroke-linecap="round"/><path d="M20.2 21.5 31.3 31.2M20.2 42.5l11.1-9.7" fill="none" stroke="url(#visit-scissor-arm)" stroke-width="5.6" stroke-linecap="round"/><path d="M30.6 30.7 50.6 8.4c2.8-3.1 6.2-3.8 8-1.8 1.8 2.1.7 5.2-2.2 7.8L33.2 35.5Z" fill="url(#visit-scissor-steel-top)" stroke="#eaf8ff" stroke-width=".8"/><path d="M31.2 33.4 51.5 54.8c2.8 2.9 6.1 3.5 7.8 1.3 1.7-2.1.4-5.1-2.6-7.5L33.6 29.1Z" fill="url(#visit-scissor-steel-bottom)" stroke="#f4fbff" stroke-width=".8"/><path d="m34.1 29.7 20.5-19.4M34.2 34.4l20.2 17.8" stroke="#ffffff" stroke-width="1.05" stroke-linecap="round" opacity=".82"/><ellipse cx="14.1" cy="17.7" rx="8.2" ry="10.1" transform="rotate(-17 14.1 17.7)" fill="url(#visit-scissor-ring)" stroke="#f4dfb8" stroke-width=".9"/><ellipse cx="14.1" cy="17.7" rx="4.4" ry="6.1" transform="rotate(-17 14.1 17.7)" fill="#222b35" stroke="#e8f1f5" stroke-opacity=".52" stroke-width=".75"/><ellipse cx="14.1" cy="46.3" rx="8.2" ry="10.1" transform="rotate(17 14.1 46.3)" fill="url(#visit-scissor-ring)" stroke="#f4dfb8" stroke-width=".9"/><ellipse cx="14.1" cy="46.3" rx="4.4" ry="6.1" transform="rotate(17 14.1 46.3)" fill="#222b35" stroke="#e8f1f5" stroke-opacity=".52" stroke-width=".75"/><circle cx="31.4" cy="32" r="4.8" fill="url(#visit-scissor-ring)" stroke="#fff1d4" stroke-width=".9"/><circle cx="31.4" cy="32" r="1.75" fill="#354c5d" stroke="#e7f5fc" stroke-width=".55"/></svg></span>"""
_visit_old_scissors = '<span class="visit-mode-icon" aria-hidden="true">✂</span>'
_visit_old_house = '<span class="visit-mode-icon" aria-hidden="true">⌂</span>'
if _visit_mode_js.count(_visit_old_scissors) != 1 or _visit_mode_js.count(_visit_old_house) != 1:
    raise RuntimeError("Could not safely locate the two visit-mode symbols.")
_visit_mode_js = _visit_mode_js.replace(_visit_old_scissors, _visit_scissors_svg, 1)
_visit_mode_js = _visit_mode_js.replace(_visit_old_house, _visit_house_svg, 1)
_visit_mode_js_path.write_text(_visit_mode_js, encoding="utf-8")

_visit_css_marker = "/* Visit mode selection finish */"
_visit_mode_css = _visit_mode_css_path.read_text(encoding="utf-8")
if _visit_css_marker not in _visit_mode_css:
    _visit_mode_css += """
    
/* Visit mode selection finish */
.visit-mode-card { position:relative; isolation:isolate; }
.visit-mode-icon {
  width:52px; height:52px; border-radius:14px;
  background:linear-gradient(145deg,rgba(212,175,122,.20),rgba(133,97,58,.13));
  box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 3px 10px rgba(0,0,0,.18);
}
.visit-mode-icon .visit-mode-illustration {
  display:block; width:49px; height:49px; overflow:visible;
  filter:drop-shadow(0 2px 3px rgba(0,0,0,.28));
}
.visit-mode-card[data-visit-type="domicile"].selected {
  position:relative; isolation:isolate; overflow:hidden;
  border:1px solid rgba(143,215,255,.72);
  background:
    radial-gradient(ellipse at 8% 4%,rgba(142,224,255,.24),transparent 42%),
    radial-gradient(ellipse at 94% 100%,rgba(91,151,255,.25),transparent 48%),
    linear-gradient(118deg,#102b50 0%,#164878 48%,#1b639c 100%);
  color:#f5fbff;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.16),0 0 0 1px rgba(147,221,255,.20),0 9px 24px rgba(5,28,53,.34);
}
.visit-mode-card[data-visit-type="domicile"].selected::before {
  content:""; position:absolute; z-index:0; pointer-events:none;
  width:116px; height:116px; left:-35px; top:-72px; transform:rotate(45deg);
  border:1px solid rgba(196,238,255,.22);
  background:linear-gradient(135deg,rgba(231,249,255,.16),rgba(91,179,255,.025));
}
.visit-mode-card[data-visit-type="domicile"].selected::after {
  content:""; position:absolute; z-index:0; inset:0; pointer-events:none;
  background:linear-gradient(135deg,transparent 0 44%,rgba(192,235,255,.075) 44.2% 44.8%,transparent 45% 100%);
}
.visit-mode-card[data-visit-type="domicile"].selected > * { position:relative; z-index:1; }
.visit-mode-card[data-visit-type="domicile"].selected strong { color:#f5fbff; }
.visit-mode-card[data-visit-type="domicile"].selected small { color:#c9e6f7; }
.visit-mode-card[data-visit-type="domicile"].selected .visit-mode-icon {
  border:1px solid rgba(190,236,255,.34);
  background:linear-gradient(145deg,rgba(131,220,255,.30),rgba(65,139,219,.32));
  box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 4px 12px rgba(2,19,36,.25);
}
.visit-mode-card[data-visit-type="salon"].selected {
  position:relative; isolation:isolate; overflow:hidden;
  border:1px solid rgba(255,222,160,.76);
  background:
    radial-gradient(ellipse at 8% 4%,rgba(255,237,198,.25),transparent 42%),
    radial-gradient(ellipse at 94% 100%,rgba(255,193,105,.24),transparent 48%),
    linear-gradient(118deg,#49301b 0%,#91622d 48%,#bd8741 100%);
  color:#fff8e9;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 0 0 1px rgba(255,220,157,.20),0 9px 24px rgba(43,27,10,.34);
}
.visit-mode-card[data-visit-type="salon"].selected::before {
  content:""; position:absolute; z-index:0; pointer-events:none;
  width:116px; height:116px; left:-35px; top:-72px; transform:rotate(45deg);
  border:1px solid rgba(255,238,202,.24);
  background:linear-gradient(135deg,rgba(255,249,229,.17),rgba(225,169,91,.035));
}
.visit-mode-card[data-visit-type="salon"].selected::after {
  content:""; position:absolute; z-index:0; inset:0; pointer-events:none;
  background:linear-gradient(135deg,transparent 0 44%,rgba(255,237,201,.085) 44.2% 44.8%,transparent 45% 100%);
}
.visit-mode-card[data-visit-type="salon"].selected > * { position:relative; z-index:1; }
.visit-mode-card[data-visit-type="salon"].selected strong { color:#fffaf0; }
.visit-mode-card[data-visit-type="salon"].selected small { color:#f4dfbb; }
.visit-mode-card[data-visit-type="salon"].selected .visit-mode-icon {
  border:1px solid rgba(255,231,186,.40);
  background:linear-gradient(145deg,rgba(255,225,166,.34),rgba(176,119,50,.38));
  box-shadow:inset 0 1px 0 rgba(255,255,255,.20),0 4px 12px rgba(45,27,9,.25);
}
"""
    _visit_mode_css_path.write_text(_visit_mode_css, encoding="utf-8")


_admin_accounts_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
_admin_accounts_css_path = Path("/tmp/lumiere-barber-runtime/static/css/styles.css")
if not _admin_accounts_js_path.is_file() or not _admin_accounts_css_path.is_file():
    raise RuntimeError("Admin account dashboard assets are missing.")

_admin_accounts_js = _admin_accounts_js_path.read_text(encoding="utf-8")

_admin_translation_anchor = """    'Active': 'نشط', 'Inactive': 'غير نشط', 'Account Management': 'إدارة الحسابات',
    'Search accounts...': 'ابحث عن حساب…', 'No accounts found.': 'لم يتم العثور على حسابات.',
"""
_admin_translation_replacement = """    'Active': 'نشط', 'Inactive': 'غير نشط', 'Account Management': 'إدارة الحسابات',
    'Search accounts...': 'ابحث عن حساب…', 'No accounts found.': 'لم يتم العثور على حسابات.',
    'ACCOUNT MANAGEMENT': 'إدارة الحسابات',
    'Registered Customers': 'العملاء المسجلون',
    'Deleting a customer removes their profile, bookings, sessions and notification history.': 'يؤدي حذف حساب العميل إلى إزالة ملفه الشخصي وحجوزاته وجلساته وسجل الإشعارات المرتبط به.',
    'Customers': 'عدد العملاء',
    'Search name, phone or email...': 'ابحث بالاسم أو رقم الهاتف أو البريد الإلكتروني...',
    'Refresh': 'تحديث',
    'Loading customer accounts…': 'جارٍ تحميل حسابات العملاء…',
    'Could not load customer accounts.': 'تعذر تحميل حسابات العملاء.',
    'No matches.': 'لا توجد نتائج مطابقة.',
    'No customer accounts registered yet.': 'لا توجد حسابات عملاء مسجلة بعد.',
    'Unnamed customer': 'عميل بدون اسم',
    'No phone number': 'لا يوجد رقم هاتف',
    'Delete account': 'حذف الحساب',
    'Deleting…': 'جارٍ الحذف…',
    'Could not delete this customer.': 'تعذر حذف حساب العميل.',
    'Deletion is permanent and cannot be undone.': 'الحذف نهائي ولا يمكن التراجع عنه.',
"""
if _admin_accounts_js.count(_admin_translation_anchor) != 1:
    raise RuntimeError("Could not safely locate the Arabic dashboard translation map.")
_admin_accounts_js = _admin_accounts_js.replace(_admin_translation_anchor, _admin_translation_replacement, 1)

_admin_skip_anchor = "parent.closest('script,style,svg,.barber-client-name,.barber-client-meta,.phone-highlight,.booking-ref,.booking-location-value,.svc-chip,.service-desc,#svc-name,#svc-desc,#barber-note-textarea')"
_admin_skip_replacement = "parent.closest('script,style,svg,.barber-client-name,.barber-client-meta,.admin-customer-name,.admin-customer-contact,.admin-customer-avatar,.phone-highlight,.booking-ref,.booking-location-value,.svc-chip,.service-desc,#svc-name,#svc-desc,#barber-note-textarea,[data-no-translate]')"
if _admin_accounts_js.count(_admin_skip_anchor) != 1:
    raise RuntimeError("Could not safely isolate customer-provided account details from translation.")
_admin_accounts_js = _admin_accounts_js.replace(_admin_skip_anchor, _admin_skip_replacement, 1)

_admin_meta_anchor = "  const phone = translated.match(/^Phone:\\s*(.+)$/i);\n  if (phone) return 'رقم الهاتف: ' + phone[1];"
_admin_meta_replacement = """  const phone = translated.match(/^Phone:\\s*(.+)$/i);
  if (phone) return 'رقم الهاتف: ' + phone[1];
  const registeredAccount = translated.match(/^Registered\\s+(.+?)\\s+·\\s+(\\d+)\\s+bookings$/i);
  if (registeredAccount) return 'تاريخ التسجيل: ' + registeredAccount[1] + ' · عدد الحجوزات: ' + registeredAccount[2];
  const deletedAccount = translated.match(/^(.+?) deleted permanently\\.\\s*(\\d+) bookings removed\\.$/i);
  if (deletedAccount) return 'تم حذف حساب ' + deletedAccount[1] + ' نهائياً، وإزالة ' + deletedAccount[2] + ' حجوزات مرتبطة به.';
"""
if _admin_accounts_js.count(_admin_meta_anchor) != 1:
    raise RuntimeError("Could not safely add account metadata translation.")
_admin_accounts_js = _admin_accounts_js.replace(_admin_meta_anchor, _admin_meta_replacement, 1)

_admin_confirm_old = "if (!window.confirm('Permanently delete ' + name + '? All related bookings, sessions, subscriptions and notification records will also be deleted.')) return;"
_admin_confirm_new = "if (!window.confirm('هل تريد حذف حساب ' + name + ' نهائياً؟ سيتم أيضاً حذف جميع الحجوزات والجلسات والاشتراكات وسجلات الإشعارات المرتبطة به.')) return;"
if _admin_accounts_js.count(_admin_confirm_old) != 1:
    raise RuntimeError("Could not safely localize the account deletion confirmation.")
_admin_accounts_js = _admin_accounts_js.replace(_admin_confirm_old, _admin_confirm_new, 1)

_admin_accounts_js_path.write_text(_admin_accounts_js, encoding="utf-8")

_admin_accounts_css_marker = "/* Admin customer account layout corrections */"
_admin_accounts_css = _admin_accounts_css_path.read_text(encoding="utf-8")
if _admin_accounts_css_marker not in _admin_accounts_css:
    _admin_accounts_css += r"""

/* Admin customer account layout corrections */
.barber-admin-accounts,
.barber-admin-accounts * ,
.barber-admin-accounts *::before,
.barber-admin-accounts *::after {
  box-sizing:border-box;
}
.barber-admin-accounts {
  display:flex;
  width:100%;
  max-width:100%;
  min-width:0;
  flex-direction:column;
  gap:16px;
  direction:rtl;
  text-align:right;
}
.barber-admin-accounts-header {
  display:grid;
  width:100%;
  min-width:0;
  grid-template-columns:minmax(0,1fr) auto;
  align-items:start;
  gap:14px;
  direction:rtl;
}
.barber-admin-accounts-header > div:first-child { min-width:0; }
.barber-admin-accounts-header h3 {
  max-width:100%;
  margin:4px 0 7px;
  font-size:1.12rem;
  line-height:1.55;
  letter-spacing:0;
  overflow-wrap:anywhere;
  word-break:normal;
  text-align:right;
}
.barber-admin-accounts-header p {
  width:100%;
  max-width:620px;
  margin:0;
  font-size:.84rem;
  line-height:1.85;
  letter-spacing:0;
  white-space:normal;
  overflow-wrap:anywhere;
  text-align:right;
}
.barber-admin-accounts .admin-accounts-eyebrow {
  direction:rtl;
  text-align:right;
  letter-spacing:0;
  line-height:1.6;
}
.barber-admin-accounts .admin-accounts-total {
  flex:0 0 auto;
  min-width:82px;
  max-width:100%;
}
.barber-admin-accounts-toolbar {
  display:flex;
  width:100%;
  min-width:0;
  flex-wrap:wrap;
  align-items:center;
  gap:10px;
  direction:rtl;
}
.barber-admin-accounts-toolbar .search-box {
  display:flex;
  flex:1 1 280px;
  width:100%;
  min-width:0;
  align-items:center;
  gap:9px;
  direction:rtl;
}
.barber-admin-accounts-toolbar .search-box input,
#barber-admin-accounts-search {
  display:block;
  flex:1 1 auto;
  width:100%;
  min-width:0;
  max-width:100%;
  direction:rtl;
  text-align:right;
  letter-spacing:0;
  text-overflow:ellipsis;
}
.barber-admin-accounts-toolbar [data-admin-accounts-refresh] {
  flex:0 0 auto;
  white-space:nowrap;
}
.barber-admin-accounts-list {
  display:flex;
  width:100%;
  min-width:0;
  flex-direction:column;
  gap:10px;
}
.barber-admin-accounts .admin-customer-card {
  display:grid;
  width:100%;
  min-width:0;
  grid-template-columns:minmax(0,1fr) auto;
  align-items:center;
  gap:14px;
  direction:rtl;
  padding:15px;
}
.barber-admin-accounts .admin-customer-identity {
  display:flex;
  width:100%;
  min-width:0;
  align-items:center;
  gap:12px;
  direction:rtl;
}
.barber-admin-accounts .admin-customer-avatar {
  flex:0 0 42px;
  width:42px;
  height:42px;
  direction:ltr;
}
.barber-admin-accounts .admin-customer-details {
  display:flex;
  flex:1 1 auto;
  width:100%;
  min-width:0;
  flex-direction:column;
  align-items:stretch;
  gap:5px;
  direction:rtl;
  text-align:right;
}
.barber-admin-accounts .admin-customer-name,
.barber-admin-accounts .admin-customer-contact,
.barber-admin-accounts .admin-customer-meta {
  display:block;
  width:100%;
  max-width:100%;
  min-width:0;
  margin:0;
  line-height:1.75;
  letter-spacing:0;
  white-space:normal;
  overflow-wrap:anywhere;
  word-break:break-word;
  text-align:right;
}
.barber-admin-accounts .admin-customer-name { font-size:.94rem; font-weight:750; }
.barber-admin-accounts .admin-customer-contact { font-size:.82rem; direction:rtl; unicode-bidi:plaintext; }
.barber-admin-accounts .admin-customer-meta { font-size:.74rem; direction:rtl; }
.barber-admin-accounts .admin-customer-card > .btn {
  justify-self:start;
  align-self:center;
  max-width:100%;
  white-space:nowrap;
}
.barber-admin-accounts .admin-accounts-empty {
  width:100%;
  min-width:0;
  padding:18px 16px;
  line-height:1.9;
  text-align:center;
  overflow-wrap:anywhere;
}
.barber-admin-accounts .admin-accounts-warning {
  margin:0;
  line-height:1.8;
  text-align:right;
  overflow-wrap:anywhere;
}
@media (max-width:680px) {
  .barber-admin-accounts-header {
    grid-template-columns:minmax(0,1fr) auto;
    gap:10px;
  }
  .barber-admin-accounts-header h3 { font-size:1rem; }
  .barber-admin-accounts-header p { font-size:.78rem; }
  .barber-admin-accounts-toolbar { align-items:stretch; }
  .barber-admin-accounts-toolbar .search-box { flex:1 1 100%; }
  .barber-admin-accounts-toolbar [data-admin-accounts-refresh] { width:100%; }
  .barber-admin-accounts .admin-customer-card {
    grid-template-columns:minmax(0,1fr);
    gap:12px;
    padding:13px;
  }
  .barber-admin-accounts .admin-customer-card > .btn {
    width:100%;
    justify-self:stretch;
  }
}
"""
    _admin_accounts_css_path.write_text(_admin_accounts_css, encoding="utf-8")


from datetime import datetime as _visit_modes_datetime


def _barberdz_read_visit_modes(conn):
    _rows = conn.execute(
        "SELECT setting_key, setting_value FROM studio_settings "
        "WHERE setting_key IN (?, ?)",
        ("reservation_salon_enabled", "reservation_home_enabled"),
    ).fetchall()
    _values = {str(_row["setting_key"]): str(_row["setting_value"]).strip().lower() for _row in _rows}
    return {
        "salon_enabled": _values.get("reservation_salon_enabled", "true") not in {"0", "false", "off", "no"},
        "home_enabled": _values.get("reservation_home_enabled", "true") not in {"0", "false", "off", "no"},
    }


def _barberdz_store_visit_mode(conn, setting_key, enabled, now_iso):
    _setting_value = "true" if enabled else "false"
    if _barber_push_db.is_postgres():
        conn.execute(
            "INSERT INTO studio_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT (setting_key) DO UPDATE SET setting_value = EXCLUDED.setting_value, updated_at = EXCLUDED.updated_at",
            (setting_key, _setting_value, now_iso),
        )
    else:
        conn.execute(
            "INSERT OR REPLACE INTO studio_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
            (setting_key, _setting_value, now_iso),
        )


def _barberdz_require_reservation_manager(request):
    _authorization = request.headers.get("authorization", "")
    _token = _authorization[7:].strip() if _authorization.lower().startswith("bearer ") else ""
    _token = _token or request.cookies.get("lumiere_token", "")
    _user = _barber_push_db.get_user_by_token(_token)
    if not _user:
        raise _BarberHTTPException(status_code=401, detail="Authentication required.")
    if _user.get("role") not in {"barber", "admin"}:
        raise _BarberHTTPException(status_code=403, detail="Staff privileges required.")
    return _user


@app.get("/api/reservations/modes")
async def _barberdz_get_reservation_modes(request: _BarberRequest):
    with _barber_push_db.get_connection() as _conn:
        _modes = _barberdz_read_visit_modes(_conn)
    return _BarberJSONResponse({"ok": True, **_modes})


@app.post("/api/barber/reservations/modes")
async def _barberdz_update_reservation_modes(request: _BarberRequest):
    _barberdz_require_reservation_manager(request)
    try:
        _data = await request.json()
    except Exception:
        _data = {}
    if not isinstance(_data, dict):
        return _BarberJSONResponse({"ok": False, "error": "Invalid reservation settings."}, status_code=400)

    with _barber_push_db.get_connection() as _conn:
        _current = _barberdz_read_visit_modes(_conn)
        _salon_enabled = _current["salon_enabled"]
        _home_enabled = _current["home_enabled"]

        if "salon_enabled" in _data:
            if not isinstance(_data["salon_enabled"], bool):
                return _BarberJSONResponse({"ok": False, "error": "Invalid salon reservation setting."}, status_code=400)
            _salon_enabled = _data["salon_enabled"]
        if "home_enabled" in _data:
            if not isinstance(_data["home_enabled"], bool):
                return _BarberJSONResponse({"ok": False, "error": "Invalid home reservation setting."}, status_code=400)
            _home_enabled = _data["home_enabled"]
        if "salon_enabled" not in _data and "home_enabled" not in _data:
            return _BarberJSONResponse({"ok": False, "error": "No reservation setting was provided."}, status_code=400)

        _now_iso = _visit_modes_datetime.now().isoformat(timespec="seconds")
        _barberdz_store_visit_mode(_conn, "reservation_salon_enabled", _salon_enabled, _now_iso)
        _barberdz_store_visit_mode(_conn, "reservation_home_enabled", _home_enabled, _now_iso)

    return _BarberJSONResponse({
        "ok": True,
        "salon_enabled": _salon_enabled,
        "home_enabled": _home_enabled,
    })


_barberdz_booking_route = next(
    (
        _route_item for _route_item in app.routes
        if getattr(_route_item, "path", None) == "/api/bookings"
        and "POST" in (getattr(_route_item, "methods", None) or set())
        and hasattr(_route_item, "dependant")
    ),
    None,
)
if _barberdz_booking_route is None:
    raise RuntimeError("Could not locate the customer booking endpoint for visit-mode enforcement.")

if not getattr(_barberdz_booking_route, "_barberdz_visit_modes_guarded", False):
    _barberdz_original_booking_endpoint = _barberdz_booking_route.dependant.call

    async def _barberdz_guard_booking_visit_mode(request: _BarberRequest):
        try:
            _booking_data = await request.json()
        except Exception:
            _booking_data = {}
        _visit_type = str((_booking_data or {}).get("visit_type", "salon")).strip().lower()
        if _visit_type in {"salon", "domicile"}:
            with _barber_push_db.get_connection() as _conn:
                _modes = _barberdz_read_visit_modes(_conn)
            _enabled = _modes["salon_enabled"] if _visit_type == "salon" else _modes["home_enabled"]
            if not _enabled:
                _error = (
                    "حجوزات الصالون متوقفة حالياً. يرجى اختيار الزيارة المنزلية."
                    if _visit_type == "salon"
                    else "حجوزات الزيارات المنزلية متوقفة حالياً. يرجى اختيار الصالون."
                )
                return _BarberJSONResponse({"ok": False, "error": _error}, status_code=409)
        return await _barberdz_original_booking_endpoint(request)

    _barberdz_guard_booking_visit_mode.__name__ = "barberdz_guard_booking_visit_mode"
    _barberdz_booking_route.endpoint = _barberdz_guard_booking_visit_mode
    _barberdz_booking_route.dependant.call = _barberdz_guard_booking_visit_mode
    _barberdz_booking_route._barberdz_visit_modes_guarded = True


_visit_modes_app_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
_visit_modes_api_js_path = Path("/tmp/lumiere-barber-runtime/static/js/api.js")
_visit_modes_css_path = Path("/tmp/lumiere-barber-runtime/static/css/styles.css")
if not all(_path.is_file() for _path in (_visit_modes_app_js_path, _visit_modes_api_js_path, _visit_modes_css_path)):
    raise RuntimeError("The booking and barber dashboard assets are missing.")

_visit_modes_api_js = _visit_modes_api_js_path.read_text(encoding="utf-8")
_visit_modes_api_anchor = "  getReservationStatus: () => request('/api/reservations/status'),"
_visit_modes_api_replacement = (
    _visit_modes_api_anchor + "\n"
    + "  getReservationModes: () => request('/api/reservations/modes'),\n"
    + "  setReservationModes: (payload) => request('/api/barber/reservations/modes', { method: 'POST', body: JSON.stringify(payload) }),"
)
if "getReservationModes:" not in _visit_modes_api_js:
    if _visit_modes_api_js.count(_visit_modes_api_anchor) != 1:
        raise RuntimeError("Could not safely add reservation mode API methods.")
    _visit_modes_api_js = _visit_modes_api_js.replace(_visit_modes_api_anchor, _visit_modes_api_replacement, 1)
_visit_modes_api_js_path.write_text(_visit_modes_api_js, encoding="utf-8")


_visit_modes_app_js = _visit_modes_app_js_path.read_text(encoding="utf-8")
_visit_modes_state_anchor = "  reservationsEnabled: true,\n  visitStepComplete: false,"
_visit_modes_state_replacement = (
    "  reservationsEnabled: true,\n"
    "  reservationModes: { salonEnabled: true, homeEnabled: true },\n"
    "  visitStepComplete: false,"
)
if "reservationModes:" not in _visit_modes_app_js:
    if _visit_modes_app_js.count(_visit_modes_state_anchor) != 1:
        raise RuntimeError("Could not safely add visit reservation state.")
    _visit_modes_app_js = _visit_modes_app_js.replace(_visit_modes_state_anchor, _visit_modes_state_replacement, 1)


_visit_modes_refresh_anchor = "function renderBarberModal() {"
_visit_modes_refresh_wrapper = """const _refreshBarberDataBeforeVisitModes = refreshBarberData;
refreshBarberData = async function() {
  const failures = await _refreshBarberDataBeforeVisitModes.apply(this, arguments);
  try {
    const modes = await api.getReservationModes();
    state.reservationModes = {
      salonEnabled: modes.salon_enabled !== false,
      homeEnabled: modes.home_enabled !== false,
    };
  } catch (error) {
    return failures + 1;
  }
  return failures;
};

function buildReservationModesControlsHtml() {
  const salonEnabled = state.reservationModes.salonEnabled !== false;
  const homeEnabled = state.reservationModes.homeEnabled !== false;
  const switchHtml = (mode, enabled) =>
    '<div class="reservation-mode-switch-row">' +
      '<span class="reservation-mode-state">' + (enabled ? 'متاح للعملاء' : 'متوقف مؤقتًا') + '</span>' +
      '<button type="button" class="reservation-mode-switch ' + (enabled ? 'is-on' : 'is-off') +
        '" data-reservation-mode-toggle="' + mode + '" role="switch" aria-checked="' + enabled +
        '" aria-label="' + (mode === 'salon' ? 'تبديل حجوزات الصالون' : 'تبديل الزيارات المنزلية') + '">' +
        '<span class="reservation-mode-switch-track"><span class="reservation-mode-switch-thumb"></span></span>' +
      '</button>' +
    '</div>';
  return '<section class="reservation-modes-panel">' +
    '<header class="reservation-modes-heading">' +
      '<div><span>التحكم في نوع الموعد</span><h3>إتاحة الحجوزات</h3>' +
      '<p>تحكم بشكل مستقل في استقبال حجوزات الصالون والزيارات المنزلية.</p></div>' +
    '</header>' +
    '<div class="reservation-modes-grid">' +
      '<article class="reservation-mode-card salon-mode ' + (salonEnabled ? 'is-on' : 'is-off') + '">' +
        '<div class="reservation-mode-main"><span class="reservation-mode-icon">✂</span>' +
          '<div><strong>حجوزات الصالون</strong><p>السماح للعملاء بالحجز داخل الصالون.</p></div></div>' +
        switchHtml('salon', salonEnabled) +
      '</article>' +
      '<article class="reservation-mode-card home-mode ' + (homeEnabled ? 'is-on' : 'is-off') + '">' +
        '<div class="reservation-mode-main"><span class="reservation-mode-icon">⌂</span>' +
          '<div><strong>الزيارات المنزلية</strong><p>السماح للعملاء بحجز زيارة منزلية.</p></div></div>' +
        switchHtml('home', homeEnabled) +
      '</article>' +
    '</div>' +
  '</section>';
}

""" + _visit_modes_refresh_anchor
if "function buildReservationModesControlsHtml()" not in _visit_modes_app_js:
    if _visit_modes_app_js.count(_visit_modes_refresh_anchor) != 1:
        raise RuntimeError("Could not safely add the dashboard reservation controls.")
    _visit_modes_app_js = _visit_modes_app_js.replace(_visit_modes_refresh_anchor, _visit_modes_refresh_wrapper, 1)


_visit_modes_render_anchor = "els.barberModalBody.innerHTML = reservationToggleHtml + statsHtml + tabsHtml + bodyContent;"
_visit_modes_render_replacement = "els.barberModalBody.innerHTML = reservationToggleHtml + buildReservationModesControlsHtml() + statsHtml + tabsHtml + bodyContent;"
if _visit_modes_render_anchor in _visit_modes_app_js:
    _visit_modes_app_js = _visit_modes_app_js.replace(_visit_modes_render_anchor, _visit_modes_render_replacement, 1)
elif _visit_modes_render_replacement not in _visit_modes_app_js:
    raise RuntimeError("Could not safely insert the independent reservation controls.")

_visit_modes_listener_anchor = "  els.barberModalBody.querySelectorAll('[data-btab]').forEach((btn) => {"
_visit_modes_listener_code = """  els.barberModalBody.querySelectorAll('[data-reservation-mode-toggle]').forEach((button) => {
    button.addEventListener('click', async () => {
      const mode = button.dataset.reservationModeToggle;
      if (!['salon', 'home'].includes(mode)) return;
      const salonEnabled = mode === 'salon' ? !state.reservationModes.salonEnabled : state.reservationModes.salonEnabled;
      const homeEnabled = mode === 'home' ? !state.reservationModes.homeEnabled : state.reservationModes.homeEnabled;
      button.disabled = true;
      try {
        const result = await api.setReservationModes({
          salon_enabled: salonEnabled,
          home_enabled: homeEnabled,
        });
        state.reservationModes = {
          salonEnabled: result.salon_enabled !== false,
          homeEnabled: result.home_enabled !== false,
        };
        renderBarberModal();
        const label = mode === 'salon' ? 'حجوزات الصالون' : 'الزيارات المنزلية';
        showToast((mode === 'salon' ? state.reservationModes.salonEnabled : state.reservationModes.homeEnabled)
          ? 'تم تفعيل ' + label + '.'
          : 'تم إيقاف ' + label + ' مؤقتًا.');
      } catch (error) {
        button.disabled = false;
        showToast(error.message || 'تعذر تحديث إعدادات الحجوزات.', true);
      }
    });
  });

""" + _visit_modes_listener_anchor
if _visit_modes_app_js.count(_visit_modes_listener_anchor) != 1:
    raise RuntimeError("Could not safely attach reservation mode switches.")
if "els.barberModalBody.querySelectorAll('[data-reservation-mode-toggle]')" not in _visit_modes_app_js:
    _visit_modes_app_js = _visit_modes_app_js.replace(_visit_modes_listener_anchor, _visit_modes_listener_code, 1)
_visit_modes_app_js_path.write_text(_visit_modes_app_js, encoding="utf-8")


_visit_open_booking_anchor = """    if (reservationStatus.enabled === false) {
      showReservationsPausedNotice();
      return;
    }"""
_visit_open_booking_replacement = _visit_open_booking_anchor + """
    const visitModes = await api.getReservationModes();
    state.reservationModes = {
      salonEnabled: visitModes.salon_enabled !== false,
      homeEnabled: visitModes.home_enabled !== false,
    };"""
if _visit_modes_app_js.count(_visit_open_booking_anchor) != 1:
    raise RuntimeError("Could not safely load visit-mode availability before opening booking.")
_visit_modes_app_js = _visit_modes_app_js.replace(_visit_open_booking_anchor, _visit_open_booking_replacement, 1)


_visit_render_type_anchor = """  const isSalon = state.visitType === 'salon';
  const isHome = state.visitType === 'domicile';"""
_visit_render_type_replacement = """  const salonEnabled = state.reservationModes.salonEnabled !== false;
  const homeEnabled = state.reservationModes.homeEnabled !== false;
  if (!salonEnabled && state.visitType === 'salon') state.visitType = '';
  if (!homeEnabled && state.visitType === 'domicile') state.visitType = '';
  const isSalon = state.visitType === 'salon';
  const isHome = state.visitType === 'domicile';"""
if _visit_modes_app_js.count(_visit_render_type_anchor) != 1:
    raise RuntimeError("Could not safely read visit-mode status in the booking selector.")
_visit_modes_app_js = _visit_modes_app_js.replace(_visit_render_type_anchor, _visit_render_type_replacement, 1)


_visit_salon_button_anchor = """<button type="button" class="visit-mode-card ${isSalon ? 'selected' : ''}" data-visit-type="salon" aria-pressed="${isSalon}">"""
_visit_salon_button_replacement = """<button type="button" class="visit-mode-card ${isSalon ? 'selected' : ''} ${salonEnabled ? '' : 'is-locked'}" data-visit-type="salon" aria-pressed="${isSalon}" ${salonEnabled ? '' : 'disabled aria-disabled="true"'}>"""
if _visit_modes_app_js.count(_visit_salon_button_anchor) != 1:
    raise RuntimeError("Could not safely lock the salon booking option.")
_visit_modes_app_js = _visit_modes_app_js.replace(_visit_salon_button_anchor, _visit_salon_button_replacement, 1)

_visit_home_button_anchor = """<button type="button" class="visit-mode-card ${isHome ? 'selected' : ''}" data-visit-type="domicile" aria-pressed="${isHome}">"""
_visit_home_button_replacement = """<button type="button" class="visit-mode-card ${isHome ? 'selected' : ''} ${homeEnabled ? '' : 'is-locked'}" data-visit-type="domicile" aria-pressed="${isHome}" ${homeEnabled ? '' : 'disabled aria-disabled="true"'}>"""
if _visit_modes_app_js.count(_visit_home_button_anchor) != 1:
    raise RuntimeError("Could not safely lock the home booking option.")
_visit_modes_app_js = _visit_modes_app_js.replace(_visit_home_button_anchor, _visit_home_button_replacement, 1)


def _visit_modes_add_locked_badge(source, marker, badge):
    _start = source.find(marker)
    if _start < 0:
        raise RuntimeError("A visit-mode button was missing while adding its lock indicator.")
    _close = source.find("</button>", _start)
    if _close < 0:
        raise RuntimeError("A visit-mode button was not closed correctly.")
    if "visit-mode-lock-badge" in source[_start:_close]:
        return source
    return source[:_close] + badge + source[_close:]


_visit_salon_lock_badge = """${!salonEnabled ? '<span class="visit-mode-lock-badge"><svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="8" rx="2"/><path d="M5 7V5a3 3 0 0 1 6 0v2"/></svg><span>مغلق مؤقتًا</span></span>' : ''}"""
_visit_home_lock_badge = """${!homeEnabled ? '<span class="visit-mode-lock-badge"><svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="8" rx="2"/><path d="M5 7V5a3 3 0 0 1 6 0v2"/></svg><span>مغلق مؤقتًا</span></span>' : ''}"""
_visit_modes_app_js = _visit_modes_add_locked_badge(_visit_modes_app_js, 'data-visit-type="salon"', _visit_salon_lock_badge)
_visit_modes_app_js = _visit_modes_add_locked_badge(_visit_modes_app_js, 'data-visit-type="domicile"', _visit_home_lock_badge)
_visit_modes_app_js_path.write_text(_visit_modes_app_js, encoding="utf-8")


_visit_modes_css = _visit_modes_css_path.read_text(encoding="utf-8")
_visit_modes_css_marker = "/* Independent reservation availability controls */"
if _visit_modes_css_marker not in _visit_modes_css:
    _visit_modes_css += r"""

/* Independent reservation availability controls */
.reservation-modes-panel {
  display:flex;
  width:100%;
  min-width:0;
  flex-direction:column;
  gap:13px;
  margin:0 0 18px;
  padding:16px;
  direction:rtl;
  text-align:right;
  border:1px solid rgba(148,170,196,.16);
  border-radius:18px;
  background:linear-gradient(145deg,rgba(31,39,54,.76),rgba(13,17,26,.82));
  box-shadow:inset 0 1px 0 rgba(255,255,255,.04),0 12px 32px rgba(0,0,0,.14);
}
.reservation-modes-heading span {
  display:block;
  margin-bottom:4px;
  color:var(--gold);
  font-size:.68rem;
  font-weight:800;
}
.reservation-modes-heading h3 {
  margin:0 0 5px;
  color:var(--text-primary);
  font-size:1rem;
  line-height:1.5;
}
.reservation-modes-heading p {
  margin:0;
  color:var(--text-secondary);
  font-size:.77rem;
  line-height:1.75;
}
.reservation-modes-grid {
  display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
  gap:11px;
}
.reservation-mode-card {
  display:flex;
  min-width:0;
  min-height:116px;
  flex-direction:column;
  justify-content:space-between;
  gap:16px;
  padding:14px;
  border:1px solid rgba(255,255,255,.09);
  border-radius:15px;
  background:rgba(7,11,18,.36);
  transition:border-color .2s,background .2s,box-shadow .2s;
}
.reservation-mode-card.salon-mode.is-on {
  border-color:rgba(230,187,115,.42);
  background:linear-gradient(135deg,rgba(129,88,39,.17),rgba(28,25,23,.24));
  box-shadow:inset 0 1px 0 rgba(255,236,202,.07),0 5px 18px rgba(110,72,27,.09);
}
.reservation-mode-card.home-mode.is-on {
  border-color:rgba(103,183,239,.42);
  background:linear-gradient(135deg,rgba(37,103,153,.19),rgba(15,26,40,.25));
  box-shadow:inset 0 1px 0 rgba(207,239,255,.07),0 5px 18px rgba(27,92,143,.1);
}
.reservation-mode-main {
  display:flex;
  min-width:0;
  align-items:center;
  gap:11px;
}
.reservation-mode-icon {
  display:grid;
  flex:0 0 42px;
  width:42px;
  height:42px;
  place-items:center;
  border:1px solid rgba(255,255,255,.10);
  border-radius:12px;
  color:#e9d4b1;
  background:linear-gradient(145deg,rgba(214,184,137,.15),rgba(255,255,255,.035));
  font-size:1.2rem;
}
.reservation-mode-card.home-mode .reservation-mode-icon {
  color:#b7e3ff;
  border-color:rgba(119,191,242,.22);
  background:linear-gradient(145deg,rgba(84,161,214,.2),rgba(255,255,255,.035));
}
.reservation-mode-main > div { min-width:0; }
.reservation-mode-main strong {
  display:block;
  margin-bottom:4px;
  color:var(--text-primary);
  font-size:.88rem;
  line-height:1.5;
}
.reservation-mode-main p {
  margin:0;
  color:var(--text-secondary);
  font-size:.72rem;
  line-height:1.65;
}
.reservation-mode-switch-row {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:12px;
}
.reservation-mode-state {
  color:var(--text-secondary);
  font-size:.72rem;
  font-weight:700;
}
.reservation-mode-card.is-on .reservation-mode-state { color:#86d6ae; }
.reservation-mode-switch {
  position:relative;
  display:inline-flex;
  flex:0 0 auto;
  align-items:center;
  justify-content:center;
  width:56px;
  height:31px;
  padding:3px;
  border:1px solid rgba(255,255,255,.13);
  border-radius:999px;
  background:#343b48;
  cursor:pointer;
  transition:background .2s,border-color .2s,box-shadow .2s;
}
.reservation-mode-switch.is-on { background:linear-gradient(110deg,#267eaa,#36a8c3); border-color:rgba(131,221,255,.5); box-shadow:0 0 14px rgba(64,167,212,.19); }
.reservation-mode-card.salon-mode .reservation-mode-switch.is-on { background:linear-gradient(110deg,#956027,#d1a45c); border-color:rgba(255,224,168,.48); box-shadow:0 0 14px rgba(192,139,65,.18); }
.reservation-mode-switch-track { display:flex; width:100%; height:100%; align-items:center; justify-content:flex-start; }
.reservation-mode-switch-thumb {
  display:block;
  width:23px;
  height:23px;
  border-radius:50%;
  background:linear-gradient(145deg,#fff,#d6e0ea);
  box-shadow:0 2px 5px rgba(0,0,0,.3);
  transition:transform .22s cubic-bezier(.2,.75,.25,1);
}
.reservation-mode-switch.is-on .reservation-mode-switch-track { justify-content:flex-end; }
.reservation-mode-switch:disabled { opacity:.58; cursor:wait; }
.visit-mode-card.is-locked,
.visit-mode-card:disabled {
  cursor:not-allowed !important;
  opacity:.57;
  filter:saturate(.52);
  box-shadow:none !important;
}
.visit-mode-card.is-locked::before,
.visit-mode-card.is-locked::after { opacity:.35; }
.visit-mode-lock-badge {
  display:inline-flex;
  align-items:center;
  align-self:flex-start;
  gap:6px;
  margin-top:9px;
  padding:5px 9px;
  border:1px solid rgba(255,255,255,.12);
  border-radius:999px;
  color:#c4cbd5;
  background:rgba(8,12,19,.48);
  font-size:.67rem;
  font-weight:750;
  line-height:1.3;
}
.visit-mode-lock-badge svg {
  width:13px;
  height:13px;
  fill:none;
  stroke:currentColor;
  stroke-width:1.5;
  stroke-linecap:round;
  stroke-linejoin:round;
}
@media (max-width:680px) {
  .reservation-modes-grid { grid-template-columns:minmax(0,1fr); }
  .reservation-modes-panel { padding:13px; }
  .reservation-mode-card { min-height:0; }
  .visit-mode-card.is-locked .visit-mode-lock-badge {
    display:inline-flex !important;
    width:max-content !important;
    min-width:max-content !important;
    max-width:calc(100% - 20px) !important;
    box-sizing:border-box;
    flex:0 0 auto !important;
    flex-shrink:0 !important;
    align-self:flex-start !important;
    align-items:center;
    justify-content:center;
    flex-direction:row;
    flex-wrap:nowrap;
    gap:7px;
    padding:7px 12px;
    white-space:nowrap !important;
    direction:rtl;
    text-align:center;
    line-height:1.5;
  }
  .visit-mode-card.is-locked .visit-mode-lock-badge span {
    display:inline-block !important;
    flex:0 0 auto !important;
    min-width:max-content !important;
    white-space:nowrap !important;
    word-break:normal !important;
    overflow-wrap:normal !important;
  }
  .visit-mode-card.is-locked .visit-mode-lock-badge svg {
    flex:0 0 13px;
  }
}
"""
    _visit_modes_css_path.write_text(_visit_modes_css, encoding="utf-8")

_barberdz_visit_modes_initialized = True


import json
_BALADIYA_BACKEND_APP_JS = Path("/tmp/lumiere-barber-runtime/static/js/app.js").read_text(encoding="utf-8")
import re as _baladiya_re
_BALADIYA_BACKEND_MATCH = _baladiya_re.search(r"const ALGIERS_MUNICIPALITIES\s*=\s*(\[.*?\]);", _BALADIYA_BACKEND_APP_JS, _baladiya_re.S)
if not _BALADIYA_BACKEND_MATCH:
    raise RuntimeError("Existing customer municipality list is missing.")
_BALADIYA_BACKEND_ITEMS = json.loads(_BALADIYA_BACKEND_MATCH.group(1))
_BALADIYA_BACKEND_MAP = {str(item["value"]): item for item in _BALADIYA_BACKEND_ITEMS}


def _barberdz_read_municipality_settings(conn):
    keys = list(_BALADIYA_BACKEND_MAP)
    placeholders = ",".join("?" for _ in keys)
    rows = conn.execute(
        f"SELECT setting_key, setting_value FROM studio_settings WHERE setting_key IN ({placeholders})",
        [f"baladiya:{key}" for key in keys],
    ).fetchall()
    stored = {}
    for row in rows:
        try:
            stored[str(row["setting_key"])] = json.loads(str(row["setting_value"]))
        except Exception:
            stored[str(row["setting_key"])] = {}
    result = []
    for key, item in _BALADIYA_BACKEND_MAP.items():
        value = stored.get(f"baladiya:{key}", {})
        if not isinstance(value, dict):
            value = {}
        try:
            fee = max(0, min(100000, int(round(float(value.get("fee", 0))))))
        except Exception:
            fee = 0
        result.append({
            "value": key,
            "ar": item.get("ar", key),
            "fr": item.get("fr", key),
            "en": item.get("en", key),
            "enabled": value.get("enabled", True) is not False,
            "fee": fee,
        })
    return result


def _barberdz_write_municipality_setting(conn, value, enabled, fee):
    setting_key = f"baladiya:{value}"
    setting_value = json.dumps({"enabled": bool(enabled), "fee": int(fee)}, ensure_ascii=False)
    now_iso = _visit_modes_datetime.now().isoformat(timespec="seconds")
    if _barber_push_db.is_postgres():
        conn.execute(
            "INSERT INTO studio_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT (setting_key) DO UPDATE SET setting_value = EXCLUDED.setting_value, updated_at = EXCLUDED.updated_at",
            (setting_key, setting_value, now_iso),
        )
    else:
        conn.execute(
            "INSERT OR REPLACE INTO studio_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
            (setting_key, setting_value, now_iso),
        )


@app.get("/api/reservations/municipalities")
async def _barberdz_get_municipalities(request: _BarberRequest):
    with _barber_push_db.get_connection() as conn:
        municipalities = _barberdz_read_municipality_settings(conn)
    return _BarberJSONResponse({"ok": True, "municipalities": municipalities})


@app.post("/api/barber/municipalities")
async def _barberdz_update_municipality(request: _BarberRequest):
    _barberdz_require_reservation_manager(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    if not isinstance(data, dict):
        return _BarberJSONResponse({"ok": False, "error": "Invalid municipality settings."}, status_code=400)
    key = str(data.get("municipality", "")).strip().lower()
    if key not in _BALADIYA_BACKEND_MAP:
        return _BarberJSONResponse({"ok": False, "error": "Unknown municipality."}, status_code=400)
    enabled = data.get("enabled")
    if not isinstance(enabled, bool):
        return _BarberJSONResponse({"ok": False, "error": "A valid availability state is required."}, status_code=400)
    try:
        fee_number = float(data.get("fee", 0))
        if not 0 <= fee_number <= 100000:
            raise ValueError
        fee = int(fee_number + 0.5)
    except (TypeError, ValueError, OverflowError):
        return _BarberJSONResponse({"ok": False, "error": "يجب أن يكون السعر بين 0 و100000 دج."}, status_code=400)
    with _barber_push_db.get_connection() as conn:
        _barberdz_write_municipality_setting(conn, key, enabled, fee)
    return _BarberJSONResponse({"ok": True, "municipality": key, "enabled": enabled, "fee": fee})


_BALADIYA_BOOKING_ROUTE = next(
    (
        route_item for route_item in app.routes
        if getattr(route_item, "path", None) == "/api/bookings"
        and "POST" in (getattr(route_item, "methods", None) or set())
        and hasattr(route_item, "dependant")
    ),
    None,
)
if _BALADIYA_BOOKING_ROUTE is None:
    raise RuntimeError("Customer booking route not found for municipality pricing.")
if not getattr(_BALADIYA_BOOKING_ROUTE, "_barberdz_baladiyat_priced", False):
    _BALADIYA_PREVIOUS_BOOKING_HANDLER = _BALADIYA_BOOKING_ROUTE.dependant.call

    async def _barberdz_apply_municipality_fee_to_booking(request: _BarberRequest):
        try:
            booking_input = await request.json()
        except Exception:
            booking_input = {}
        municipality_key = str((booking_input or {}).get("visit_municipality", "")).strip().lower()
        municipality_fee = 0
        municipality_label = ""
        if str((booking_input or {}).get("visit_type", "salon")).strip().lower() == "domicile":
            if municipality_key not in _BALADIYA_BACKEND_MAP:
                return _BarberJSONResponse({"ok": False, "error": "يرجى اختيار بلدية صحيحة من القائمة."}, status_code=400)
            with _barber_push_db.get_connection() as conn:
                municipality_config = next(
                    (row for row in _barberdz_read_municipality_settings(conn) if row["value"] == municipality_key),
                    None,
                )
            if not municipality_config or not municipality_config["enabled"]:
                return _BarberJSONResponse({"ok": False, "error": "الزيارات المنزلية غير متاحة في هذه البلدية حاليًا. يرجى اختيار بلدية أخرى."}, status_code=409)
            municipality_fee = int(municipality_config["fee"])
            municipality_label = str(_BALADIYA_BACKEND_MAP[municipality_key].get("ar", municipality_key))

        booking_response = await _BALADIYA_PREVIOUS_BOOKING_HANDLER(request)
        if getattr(booking_response, "status_code", 0) != 201:
            return booking_response
        try:
            payload = json.loads(booking_response.body)
            booking_record = payload.get("booking") or {}
            booking_record["municipality_fee"] = municipality_fee
            booking_record["municipality"] = municipality_key
            booking_record["municipality_label"] = municipality_label
            if municipality_fee:
                booking_id = int(booking_record.get("id") or 0)
                if not booking_id:
                    return booking_response
                updated_at = _visit_modes_datetime.now().isoformat(timespec="seconds")
                with _barber_push_db.get_connection() as conn:
                    conn.execute(
                        "UPDATE bookings SET total_price = COALESCE(total_price, 0) + ?, updated_at = ? WHERE id = ?",
                        (municipality_fee, updated_at, booking_id),
                    )
                    saved_total = conn.execute(
                        "SELECT total_price FROM bookings WHERE id = ?",
                        (booking_id,),
                    ).fetchone()
                if not saved_total:
                    return booking_response
                booking_record["total_price"] = float(saved_total["total_price"])
            payload["booking"] = booking_record
            return _BarberJSONResponse(payload, status_code=201)
        except Exception:
            return booking_response

    _barberdz_apply_municipality_fee_to_booking.__name__ = "barberdz_apply_municipality_fee_to_booking"
    _BALADIYA_BOOKING_ROUTE.endpoint = _barberdz_apply_municipality_fee_to_booking
    _BALADIYA_BOOKING_ROUTE.dependant.call = _barberdz_apply_municipality_fee_to_booking
    _BALADIYA_BOOKING_ROUTE._barberdz_baladiyat_priced = True

_barberdz_baladiyat_initialized = True


_BALADIYA_FRONTEND_APP_JS_PATH = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
_BALADIYA_FRONTEND_API_JS_PATH = Path("/tmp/lumiere-barber-runtime/static/js/api.js")
_BALADIYA_FRONTEND_CSS_PATH = Path("/tmp/lumiere-barber-runtime/static/css/styles.css")
if not all(p.is_file() for p in (_BALADIYA_FRONTEND_APP_JS_PATH, _BALADIYA_FRONTEND_API_JS_PATH, _BALADIYA_FRONTEND_CSS_PATH)):
    raise RuntimeError("Baladiyat frontend assets are missing.")

_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS_PATH.read_text(encoding="utf-8")
_BALADIYA_FRONTEND_STATE_ANCHOR = "  reservationModes: { salonEnabled: true, homeEnabled: true },\n  visitStepComplete: false,"
if "municipalitySettings:" not in _BALADIYA_FRONTEND_APP_JS:
    if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_FRONTEND_STATE_ANCHOR) != 1:
        raise RuntimeError("Could not safely add municipality settings to client state.")
    _BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(
        _BALADIYA_FRONTEND_STATE_ANCHOR,
        "  reservationModes: { salonEnabled: true, homeEnabled: true },\n  municipalitySettings: {},\n  visitStepComplete: false,",
        1,
    )

_BALADIYA_API_JS = _BALADIYA_FRONTEND_API_JS_PATH.read_text(encoding="utf-8")
_BALADIYA_API_ANCHOR = "  getReservationModes: () => request('/api/reservations/modes'),"
if "getMunicipalitySettings:" not in _BALADIYA_API_JS:
    if _BALADIYA_API_JS.count(_BALADIYA_API_ANCHOR) != 1:
        raise RuntimeError("Could not safely add municipality API methods.")
    _BALADIYA_API_JS = _BALADIYA_API_JS.replace(
        _BALADIYA_API_ANCHOR,
        _BALADIYA_API_ANCHOR + "\n"
        + "  getMunicipalitySettings: () => request('/api/reservations/municipalities'),\n"
        + "  updateMunicipalitySettings: (payload) => request('/api/barber/municipalities', { method: 'POST', body: JSON.stringify(payload) }),",
        1,
    )
_BALADIYA_FRONTEND_API_JS_PATH.write_text(_BALADIYA_API_JS, encoding="utf-8")


_BALADIYA_REFRESH_ANCHOR = "function buildReservationModesControlsHtml() {"
_BALADIYA_REFRESH_SNIPPET = r"""const _refreshBarberDataBeforeBaladiyat = refreshBarberData;
refreshBarberData = async function() {
  const failures = await _refreshBarberDataBeforeBaladiyat.apply(this, arguments);
  try {
    const result = await api.getMunicipalitySettings();
    state.municipalitySettings = Object.fromEntries(
      (result.municipalities || []).map((item) => [item.value, {
        enabled: item.enabled !== false,
        fee: Number(item.fee || 0),
      }])
    );
  } catch (error) {
    return failures + 1;
  }
  return failures;
};

function buildBarberMunicipalitiesHtml() {
  const rows = ALGIERS_MUNICIPALITIES.map((municipality) => {
    const config = state.municipalitySettings[municipality.value] || { enabled: true, fee: 0 };
    const enabled = config.enabled !== false;
    const fee = Math.max(0, Number(config.fee || 0));
    return '<article class="baladiya-row ' + (enabled ? 'is-on' : 'is-off') + '" data-baladiya-row="' + municipality.value + '">' +
      '<div class="baladiya-name"><strong>' + escapeHtml(municipality.ar) + '</strong><small>' + (enabled ? 'متاحة للزيارات المنزلية' : 'غير متاحة حاليًا') + '</small></div>' +
      '<button type="button" class="baladiya-switch ' + (enabled ? 'is-on' : 'is-off') + '" data-baladiya-toggle="' + municipality.value + '" role="switch" aria-checked="' + enabled + '" aria-label="تفعيل أو إيقاف ' + escapeHtml(municipality.ar) + '">' +
        '<span class="baladiya-switch-track"><span class="baladiya-switch-thumb"></span></span></button>' +
      '<div class="baladiya-fee-control"><label for="baladiya-fee-' + municipality.value + '">رسوم الزيارة</label>' +
        '<div class="baladiya-fee-input"><input id="baladiya-fee-' + municipality.value + '" type="number" min="0" max="100000" step="1" inputmode="numeric" value="' + fee + '" data-baladiya-fee="' + municipality.value + '" aria-label="رسوم الزيارة في ' + escapeHtml(municipality.ar) + '"/><span>دج</span></div>' +
        '<button type="button" class="baladiya-save-btn" data-baladiya-save="' + municipality.value + '">حفظ</button></div>' +
    '</article>';
  }).join('');
  return '<section class="baladiyat-manager" dir="rtl">' +
    '<header class="baladiyat-manager-header"><div><span>إدارة الزيارات المنزلية</span><h3>البلديات ورسوم الزيارة</h3><p>حدد رسومًا إضافية لكل بلدية، أو أوقف استقبال الزيارات المنزلية منها بشكل مستقل.</p></div>' +
    '<strong class="baladiyat-count">' + ALGIERS_MUNICIPALITIES.length + ' بلدية</strong></header>' +
    '<div class="baladiyat-columns"><span>البلدية</span><span>الإتاحة</span><span>السعر الإضافي</span></div>' +
    '<div class="baladiyat-list">' + rows + '</div></section>';
}

""" + _BALADIYA_REFRESH_ANCHOR
if "function buildBarberMunicipalitiesHtml()" not in _BALADIYA_FRONTEND_APP_JS:
    if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_REFRESH_ANCHOR) != 1:
        raise RuntimeError("Could not safely add the municipalities dashboard view.")
    _BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_REFRESH_ANCHOR, _BALADIYA_REFRESH_SNIPPET, 1)


_DOLLAR = chr(36)
_BALADIYA_TAB_ANCHOR = (
    '      <button type="button" class="barber-tab-btn ' + _DOLLAR + "{state.barberTab === 'schedule' ? 'active' : ''}"
    + '" data-btab="schedule">Closed Days</button>'
)
_BALADIYA_TAB_BUTTON = _BALADIYA_TAB_ANCHOR + "\n      " + (
    '<button type="button" class="barber-tab-btn ' + _DOLLAR + "{state.barberTab === 'municipalities' ? 'active' : ''}"
    + '" data-btab="municipalities">البلديات</button>'
)
if 'data-btab="municipalities"' not in _BALADIYA_FRONTEND_APP_JS:
    if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_TAB_ANCHOR) != 1:
        raise RuntimeError("Could not safely add the municipalities dashboard tab.")
    _BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_TAB_ANCHOR, _BALADIYA_TAB_BUTTON, 1)

_BALADIYA_BODY_ANCHOR = """  if (state.barberTab === 'bookings') {
    bodyContent = buildBarberBookingsHtml();
  } else if (state.barberTab === 'services') {
    bodyContent = buildBarberServicesHtml();
  } else if (state.barberTab === 'accounts' && state.user.role === 'admin') {"""
_BALADIYA_BODY_REPLACEMENT = """  if (state.barberTab === 'bookings') {
    bodyContent = buildBarberBookingsHtml();
  } else if (state.barberTab === 'services') {
    bodyContent = buildBarberServicesHtml();
  } else if (state.barberTab === 'municipalities') {
    bodyContent = buildBarberMunicipalitiesHtml();
  } else if (state.barberTab === 'accounts' && state.user.role === 'admin') {"""
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_BODY_ANCHOR) != 1:
    raise RuntimeError("Could not safely register the municipalities tab body.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_BODY_ANCHOR, _BALADIYA_BODY_REPLACEMENT, 1)


_BALADIYA_TAB_LISTENER_ANCHOR = "  els.barberModalBody.querySelectorAll('[data-btab]').forEach((btn) => {"
_BALADIYA_TAB_LISTENERS = r"""  els.barberModalBody.querySelectorAll('[data-baladiya-toggle]').forEach((button) => {
    button.addEventListener('click', async () => {
      const value = button.dataset.baladiyaToggle;
      const row = button.closest('[data-baladiya-row]');
      const feeInput = row ? row.querySelector('[data-baladiya-fee]') : null;
      const current = state.municipalitySettings[value] || { enabled: true, fee: 0 };
      const fee = Math.max(0, Math.min(100000, Math.round(Number(feeInput ? feeInput.value : current.fee) || 0)));
      button.disabled = true;
      try {
        const saved = await api.updateMunicipalitySettings({
          municipality: value,
          enabled: current.enabled === false,
          fee,
        });
        state.municipalitySettings[value] = { enabled: saved.enabled !== false, fee: Number(saved.fee || 0) };
        renderBarberModal();
        showToast(state.municipalitySettings[value].enabled ? 'تم تفعيل الزيارات المنزلية لهذه البلدية.' : 'تم إيقاف الزيارات المنزلية لهذه البلدية.');
      } catch (error) {
        button.disabled = false;
        showToast(error.message || 'تعذر تحديث إعدادات البلدية.', true);
      }
    });
  });

  els.barberModalBody.querySelectorAll('[data-baladiya-save]').forEach((button) => {
    button.addEventListener('click', async () => {
      const value = button.dataset.baladiyaSave;
      const row = button.closest('[data-baladiya-row]');
      const feeInput = row ? row.querySelector('[data-baladiya-fee]') : null;
      const current = state.municipalitySettings[value] || { enabled: true, fee: 0 };
      const enteredFee = Number(feeInput ? feeInput.value : 0);
      if (!Number.isFinite(enteredFee) || enteredFee < 0 || enteredFee > 100000) {
        showToast('أدخل سعرًا صحيحًا بين 0 و100000 دج.', true);
        return;
      }
      const fee = Math.round(enteredFee);
      button.disabled = true;
      let saved;
      try {
        saved = await api.updateMunicipalitySettings({
          municipality: value,
          enabled: current.enabled !== false,
          fee,
        });
      } catch (error) {
        button.disabled = false;
        showToast(error.message || 'تعذر حفظ سعر البلدية.', true);
        return;
      }

      const savedFee = Number.isFinite(Number(saved.fee)) ? Number(saved.fee) : fee;
      state.municipalitySettings[value] = {
        enabled: saved.enabled !== false,
        fee: savedFee,
      };
      if (feeInput) feeInput.value = String(savedFee);
      button.disabled = false;
      const label = (ALGIERS_MUNICIPALITIES.find((item) => item.value === value) || {}).ar || '';
      showToast('تم حفظ رسوم ' + label + '.');
    });
  });

""" + _BALADIYA_TAB_LISTENER_ANCHOR
if "querySelectorAll('[data-baladiya-toggle]')" not in _BALADIYA_FRONTEND_APP_JS:
    if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_TAB_LISTENER_ANCHOR) != 1:
        raise RuntimeError("Could not safely attach municipality controls.")
    _BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_TAB_LISTENER_ANCHOR, _BALADIYA_TAB_LISTENERS, 1)


_BALADIYA_OPEN_ANCHOR = """    state.reservationModes = {
      salonEnabled: visitModes.salon_enabled !== false,
      homeEnabled: visitModes.home_enabled !== false,
    };"""
_BALADIYA_OPEN_REPLACEMENT = _BALADIYA_OPEN_ANCHOR + """
    const municipalityResponse = await api.getMunicipalitySettings();
    state.municipalitySettings = Object.fromEntries(
      (municipalityResponse.municipalities || []).map((item) => [item.value, {
        enabled: item.enabled !== false,
        fee: Number(item.fee || 0),
      }])
    );
    const currentMunicipality = state.municipalitySettings[state.visitMunicipality];
    if (currentMunicipality && currentMunicipality.enabled === false) {
      state.visitMunicipality = '';
      state.visitMunicipalityLabel = '';
    }"""
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_OPEN_ANCHOR) != 1:
    raise RuntimeError("Could not safely load municipality settings for customer booking.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_OPEN_ANCHOR, _BALADIYA_OPEN_REPLACEMENT, 1)


_BALADIYA_OPTION_ANCHOR = (
    "  const options = ALGIERS_MUNICIPALITIES.map((m) => {\n"
    "    const label = isAr ? m.ar : (isFr ? m.fr : m.en);\n"
    "    return " + chr(96) + "<option value=\"" + _DOLLAR + "{m.value}\" data-label=\"" + _DOLLAR + "{escapeHtml(label)}\" "
    + _DOLLAR + "{state.visitMunicipality === m.value ? 'selected' : ''}>" + _DOLLAR + "{escapeHtml(label)}</option>" + chr(96) + ";\n"
    "  }).join('');"
)
_BALADIYA_OPTION_REPLACEMENT = """  if (state.visitMunicipality && state.municipalitySettings[state.visitMunicipality] && state.municipalitySettings[state.visitMunicipality].enabled === false) {
    state.visitMunicipality = '';
    state.visitMunicipalityLabel = '';
  }
  const options = ALGIERS_MUNICIPALITIES.map((m) => {
    const label = isAr ? m.ar : (isFr ? m.fr : m.en);
    const config = state.municipalitySettings[m.value] || { enabled: true, fee: 0 };
    const unavailable = config.enabled === false;
    const suffix = unavailable ? text(' — غير متاحة', ' — Indisponible', ' — Unavailable') : '';
    return '<option value="' + m.value + '" data-label="' + escapeHtml(label) + '" ' +
      (state.visitMunicipality === m.value ? 'selected ' : '') +
      (unavailable ? 'disabled' : '') + '>' + escapeHtml(label + suffix) + '</option>';
  }).join('');"""
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_OPTION_ANCHOR) != 1:
    raise RuntimeError("Could not safely update the customer municipality selector.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_OPTION_ANCHOR, _BALADIYA_OPTION_REPLACEMENT, 1)


_BALADIYA_HINT_INIT_ANCHOR = "  const municipality = document.getElementById('visit-municipality');"
_BALADIYA_HINT_INIT_REPLACEMENT = _BALADIYA_HINT_INIT_ANCHOR + """
  if (municipality) {
    const initialConfig = state.municipalitySettings[state.visitMunicipality] || { fee: 0 };
    const feeHint = document.createElement('small');
    feeHint.className = 'municipality-fee-hint';
    feeHint.id = 'visit-municipality-fee-hint';
    const currentLocale = document.documentElement.lang || 'ar';
    const feeLabel = currentLocale === 'ar' ? 'رسوم الزيارة المنزلية لهذه البلدية: ' : (currentLocale === 'fr' ? 'Frais de visite à domicile pour cette commune : ' : 'Home-visit fee for this municipality: ');
    feeHint.textContent = state.visitMunicipality ? feeLabel + formatPrice(Number(initialConfig.fee || 0)) : 'يتم تحديد رسوم الزيارة المنزلية حسب البلدية المختارة.';
    if (municipality.parentElement) municipality.parentElement.appendChild(feeHint);
  }
"""
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_HINT_INIT_ANCHOR) != 1:
    raise RuntimeError("Could not safely initialize the municipality fee hint.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_HINT_INIT_ANCHOR, _BALADIYA_HINT_INIT_REPLACEMENT, 1)

_BALADIYA_CHANGE_ANCHOR = """    state.visitMunicipalityLabel = municipality.selectedOptions[0]?.dataset.label || '';
    const next = document.getElementById('visit-type-next');"""
_BALADIYA_CHANGE_REPLACEMENT = """    state.visitMunicipalityLabel = municipality.selectedOptions[0]?.dataset.label || '';
    const selectedConfig = state.municipalitySettings[state.visitMunicipality] || { enabled: true, fee: 0 };
    const feeHint = document.getElementById('visit-municipality-fee-hint');
    if (feeHint) {
      const currentLocale = document.documentElement.lang || 'ar';
      const feeLabel = currentLocale === 'ar' ? 'رسوم الزيارة المنزلية لهذه البلدية: ' : (currentLocale === 'fr' ? 'Frais de visite à domicile pour cette commune : ' : 'Home-visit fee for this municipality: ');
      feeHint.textContent = feeLabel + formatPrice(Number(selectedConfig.fee || 0));
    }
    const next = document.getElementById('visit-type-next');"""
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_CHANGE_ANCHOR) != 1:
    raise RuntimeError("Could not safely update municipality selection handling.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_CHANGE_ANCHOR, _BALADIYA_CHANGE_REPLACEMENT, 1)


_BALADIYA_SUMMARY_ANCHOR = """function getSelectedServicesSummary() {
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  const totalPrice = chosen.reduce((acc, s) => acc + getServicePrice(s), 0);
  const totalDuration = chosen.reduce((acc, s) => acc + Number(s.duration_min), 0);
  return { chosen, totalPrice, totalDuration };
}"""
_BALADIYA_SUMMARY_REPLACEMENT = """function getSelectedServicesSummary() {
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  const serviceSubtotal = chosen.reduce((acc, s) => acc + getServicePrice(s), 0);
  const municipalityFee = state.visitType === 'domicile'
    ? Number(state.municipalitySettings[state.visitMunicipality]?.fee || 0)
    : 0;
  const totalPrice = serviceSubtotal + municipalityFee;
  const totalDuration = chosen.reduce((acc, s) => acc + Number(s.duration_min), 0);
  return { chosen, totalPrice, serviceSubtotal, municipalityFee, totalDuration };
}"""
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_SUMMARY_ANCHOR) != 1:
    raise RuntimeError("Could not safely include the municipality fee in the service total.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_SUMMARY_ANCHOR, _BALADIYA_SUMMARY_REPLACEMENT, 1)
_BALADIYA_SERVICES_ANCHOR = "  const { chosen, totalPrice, totalDuration } = getSelectedServicesSummary();"
if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_SERVICES_ANCHOR) != 1:
    raise RuntimeError("Could not safely update the customer service summary.")
_BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(
    _BALADIYA_SERVICES_ANCHOR,
    "  const { chosen, totalPrice, totalDuration, municipalityFee } = getSelectedServicesSummary();",
    1,
)

_BALADIYA_FOOTER_SCRIPT_ANCHOR = "  document.getElementById('change-datetime-btn').addEventListener('click', () => {"
_BALADIYA_FOOTER_SCRIPT = """  if (municipalityFee > 0) {
    const footerTotal = els.sheetFooter.querySelector('.footer-total');
    const footerLabel = footerTotal ? footerTotal.querySelector('.footer-total-label') : null;
    if (footerTotal && footerLabel) {
      const details = document.createElement('div');
      details.className = 'footer-total-detail';
      const feeLine = document.createElement('span');
      feeLine.className = 'footer-municipality-fee';
      feeLine.textContent = 'رسوم الزيارة المنزلية: ' + formatPrice(municipalityFee);
      footerLabel.parentNode.replaceChild(details, footerLabel);
      details.appendChild(footerLabel);
      details.appendChild(feeLine);
    }
  }

""" + _BALADIYA_FOOTER_SCRIPT_ANCHOR
if "feeLine.textContent = 'رسوم الزيارة المنزلية: '" not in _BALADIYA_FRONTEND_APP_JS:
    if _BALADIYA_FRONTEND_APP_JS.count(_BALADIYA_FOOTER_SCRIPT_ANCHOR) != 1:
        raise RuntimeError("Could not safely add the municipality fee breakdown.")
    _BALADIYA_FRONTEND_APP_JS = _BALADIYA_FRONTEND_APP_JS.replace(_BALADIYA_FOOTER_SCRIPT_ANCHOR, _BALADIYA_FOOTER_SCRIPT, 1)

_BALADIYA_FRONTEND_APP_JS_PATH.write_text(_BALADIYA_FRONTEND_APP_JS, encoding="utf-8")


_BALADIYA_FRONTEND_CSS = _BALADIYA_FRONTEND_CSS_PATH.read_text(encoding="utf-8")
if "/* Municipality pricing management */" not in _BALADIYA_FRONTEND_CSS:
    _BALADIYA_FRONTEND_CSS += r"""

/* Municipality pricing management */
.baladiyat-manager { display:flex; min-width:0; width:100%; flex-direction:column; gap:14px; direction:rtl; text-align:right; }
.baladiyat-manager-header { display:flex; align-items:flex-start; justify-content:space-between; gap:14px; padding:16px; border:1px solid rgba(148,170,196,.16); border-radius:16px; background:linear-gradient(145deg,rgba(31,39,54,.76),rgba(13,17,26,.82)); }
.baladiyat-manager-header > div { min-width:0; }
.baladiyat-manager-header span { display:block; margin-bottom:5px; color:var(--gold); font-size:.68rem; font-weight:800; }
.baladiyat-manager-header h3 { margin:0 0 5px; color:var(--text-primary); font-size:1.02rem; line-height:1.55; }
.baladiyat-manager-header p { margin:0; color:var(--text-secondary); font-size:.78rem; line-height:1.8; }
.baladiyat-count { flex:0 0 auto; padding:7px 10px; border:1px solid rgba(214,180,125,.22); border-radius:999px; color:#efd5a7; background:rgba(181,135,72,.12); font-size:.75rem; white-space:nowrap; }
.baladiyat-columns,.baladiya-row { display:grid; grid-template-columns:minmax(0,1.25fr) auto minmax(145px,.8fr); align-items:center; gap:14px; direction:rtl; }
.baladiyat-columns { padding:0 15px 6px; color:var(--text-secondary); font-size:.72rem; font-weight:750; }
.baladiyat-columns span:last-child { text-align:left; }
.baladiyat-list { display:flex; min-width:0; flex-direction:column; gap:8px; }
.baladiya-row { min-width:0; padding:11px 14px; border:1px solid rgba(255,255,255,.08); border-radius:13px; background:rgba(12,16,24,.58); transition:border-color .18s,background .18s; }
.baladiya-row.is-on { border-color:rgba(89,170,131,.23); background:linear-gradient(110deg,rgba(28,79,64,.14),rgba(12,16,24,.58)); }
.baladiya-row.is-off { border-color:rgba(173,121,93,.2); background:rgba(16,16,21,.58); opacity:.83; }
.baladiya-name { display:flex; min-width:0; flex-direction:column; gap:4px; }
.baladiya-name strong { color:var(--text-primary); font-size:.86rem; line-height:1.6; }
.baladiya-name small { color:var(--text-secondary); font-size:.68rem; line-height:1.5; }
.baladiya-switch { display:inline-flex; align-items:center; justify-content:center; width:52px; height:30px; padding:3px; border:1px solid rgba(255,255,255,.12); border-radius:999px; background:#353b47; cursor:pointer; transition:background .2s,border-color .2s; }
.baladiya-switch.is-on { border-color:rgba(111,209,164,.48); background:linear-gradient(110deg,#267eaa,#36a878); box-shadow:0 0 13px rgba(54,168,120,.14); }
.baladiya-switch-track { display:flex; width:100%; align-items:center; justify-content:flex-start; }
.baladiya-switch-thumb { width:22px; height:22px; border-radius:50%; background:linear-gradient(145deg,#fff,#d6e0ea); box-shadow:0 2px 5px rgba(0,0,0,.3); transition:transform .22s; }
.baladiya-switch.is-on .baladiya-switch-track { justify-content:flex-end; }
.baladiya-switch:disabled { opacity:.5; cursor:wait; }
.baladiya-fee-control { display:flex; min-width:0; flex-wrap:wrap; align-items:center; justify-content:flex-start; gap:6px; }
.baladiya-fee-control label { width:100%; color:var(--text-secondary); font-size:.66rem; }
.baladiya-fee-input { display:flex; min-width:0; align-items:center; gap:5px; padding:0 8px; border:1px solid rgba(211,179,128,.23); border-radius:9px; background:#10141d; }
.baladiya-fee-input input { width:82px; min-width:0; height:34px; padding:0; border:0; outline:0; color:var(--text-primary); background:transparent; font:inherit; font-size:.8rem; text-align:left; direction:ltr; }
.baladiya-fee-input span { color:#d8bd91; font-size:.72rem; }
.baladiya-save-btn { min-height:34px; padding:0 10px; border:1px solid rgba(211,179,128,.25); border-radius:9px; color:#f0d6a8; background:rgba(179,132,67,.12); font:inherit; font-size:.7rem; font-weight:750; cursor:pointer; }
.baladiya-save-btn:disabled { opacity:.55; cursor:wait; }
.municipality-fee-hint { display:block; margin-top:6px; color:#d7bd94; font-size:.72rem; line-height:1.7; }
.footer-total-detail { display:flex; min-width:0; flex-direction:column; gap:4px; }
.footer-municipality-fee { color:#c9a875; font-size:.72rem; line-height:1.55; }
@media (max-width:680px) {
  .baladiyat-manager-header { padding:12px; flex-direction:column; }
  .baladiyat-columns { display:none; }
  .baladiya-row { grid-template-columns:minmax(0,1fr) auto; gap:10px; padding:12px; }
  .baladiya-name { grid-column:1; grid-row:1; }
  .baladiya-switch { grid-column:2; grid-row:1; }
  .baladiya-fee-control { grid-column:1 / -1; display:grid; grid-template-columns:minmax(0,1fr) auto auto; align-items:center; gap:8px; }
  .baladiya-fee-control label { grid-column:1 / -1; }
  .baladiya-fee-input { width:100%; }
  .baladiya-fee-input input { width:100%; }
}
"""
    _BALADIYA_FRONTEND_CSS_PATH.write_text(_BALADIYA_FRONTEND_CSS, encoding="utf-8")

_barberdz_baladiya_frontend_initialized = True

# English/French localization polish.
_locale_app_js_path = Path("/tmp/lumiere-barber-runtime/static/js/app.js")
if _locale_app_js_path.is_file():
    _locale_app_js = _locale_app_js_path.read_text(encoding="utf-8")
    _locale_price_old = "function formatPrice(value) { const amount = Number(value) || 0; return new Intl.NumberFormat(localeTag(), { maximumFractionDigits: 0 }).format(amount) + ' دج'; }"
    _locale_price_new = "function formatPrice(value) { const amount = Number(value) || 0; return new Intl.NumberFormat(localeTag(), { maximumFractionDigits: 0 }).format(amount) + (getLocale() === 'ar' ? ' دج' : ' DZD'); }"
    if _locale_price_old in _locale_app_js:
        _locale_app_js = _locale_app_js.replace(_locale_price_old, _locale_price_new, 1)
    elif _locale_price_new not in _locale_app_js:
        raise RuntimeError("Could not safely localize the price currency label.")

    _locale_fee_old = "feeLine.textContent = 'رسوم الزيارة المنزلية: ' + formatPrice(municipalityFee);"
    _locale_fee_new = "feeLine.textContent = (getLocale() === 'ar' ? 'رسوم الزيارة المنزلية: ' : getLocale() === 'fr' ? 'Frais de visite à domicile : ' : 'Home visit fee: ') + formatPrice(municipalityFee);"
    if _locale_fee_old in _locale_app_js:
        _locale_app_js = _locale_app_js.replace(_locale_fee_old, _locale_fee_new, 1)
    elif _locale_fee_new not in _locale_app_js:
        raise RuntimeError("Could not safely localize the home-visit fee label.")
    _locale_app_js_path.write_text(_locale_app_js, encoding="utf-8")


_locale_i18n_path = Path("/tmp/lumiere-barber-runtime/static/js/i18n.js")
if _locale_i18n_path.is_file():
    _locale_i18n = _locale_i18n_path.read_text(encoding="utf-8")
    _locale_sorted_anchor = "const SORTED_PHRASES = Object.entries(PHRASES).sort((a, b) => b[0].length - a[0].length);"
    _locale_sorted_marker = "const SORTED_ARABIC_SOURCE_PHRASES = Object.entries(ARABIC_SOURCE_PHRASES).sort((a, b) => b[0].length - a[0].length);"
    _locale_sorted_insertion = _locale_sorted_anchor + r"""

// Translate legacy Arabic literals only in English and French.
const ARABIC_SOURCE_PHRASES = Object.fromEntries(
  Object.entries(PHRASES).map(([english, translations]) => [
    translations[1],
    [translations[0], english]
  ])
);
Object.assign(ARABIC_SOURCE_PHRASES, {
  'حجوزاتي': ['Mes réservations', 'My reservations'],
  'مغلق مؤقتًا': ['Temporairement fermé', 'Temporarily closed'],
  'يتم تحديد رسوم الزيارة المنزلية حسب البلدية المختارة.': ['Les frais de visite à domicile sont calculés selon la commune choisie.', 'Home-visit fees are based on the selected municipality.'],
  'تسجيل الدخول': ['Se connecter', 'Log in'],
  'الحلاق حسان': ['Barbier Hacen', 'Barber Hacen'],
  'جارٍ التجهيز...': ['Préparation en cours…', 'Preparing your studio…'],
  'جارٍ تحميل موقع الحلاق حسان': ['Chargement du site de Barbier Hacen', 'Loading Barber Hacen website'],
  'تغيير اللغة': ['Changer de langue', 'Change language'],
  'رسوم الزيارة المنزلية:': ['Frais de visite à domicile :', 'Home visit fee:'],
  'دج': ['DZD', 'DZD']
});
const SORTED_ARABIC_SOURCE_PHRASES = Object.entries(ARABIC_SOURCE_PHRASES).sort((a, b) => b[0].length - a[0].length);"""
    if _locale_sorted_marker not in _locale_i18n:
        if _locale_sorted_anchor not in _locale_i18n:
            raise RuntimeError("Could not locate the localization phrase index.")
        _locale_i18n = _locale_i18n.replace(_locale_sorted_anchor, _locale_sorted_insertion, 1)

    _locale_translate_old = r"""function translateString(source) {
  if (activeLocale === 'en') return source;
  let output = source;
  for (const [english, translations] of SORTED_PHRASES) {
    const replacement = activeLocale === 'fr' ? translations[0] : translations[1];
    if (output.includes(english)) output = output.split(english).join(replacement);
  }
  return output;
}"""
    _locale_translate_new = r"""function translateString(source) {
  let output = source;

  // Arabic literals are translated only in English and French.
  if (activeLocale !== 'ar') {
    for (const [arabic, translations] of SORTED_ARABIC_SOURCE_PHRASES) {
      const replacement = activeLocale === 'fr' ? translations[0] : translations[1];
      if (output.includes(arabic)) output = output.split(arabic).join(replacement);
    }
  }

  if (activeLocale === 'en') return output;
  for (const [english, translations] of SORTED_PHRASES) {
    const replacement = activeLocale === 'fr' ? translations[0] : translations[1];
    if (output.includes(english)) output = output.split(english).join(replacement);
  }
  return output;
}"""
    if _locale_translate_old in _locale_i18n:
        _locale_i18n = _locale_i18n.replace(_locale_translate_old, _locale_translate_new, 1)
    elif _locale_translate_new not in _locale_i18n:
        raise RuntimeError("Could not safely update language translation behavior.")

    _locale_set_anchor = "  document.documentElement.dir = locale === 'ar' ? 'rtl' : 'ltr';"
    _locale_set_replacement = _locale_set_anchor + r"""
  document.body.dir = locale === 'ar' ? 'rtl' : 'ltr';
  if (locale === 'fr') document.title = 'Barbier Hacen — Salon de coiffure';
  else if (locale === 'en') document.title = 'Barber Hacen — Barber Studio';
  document.querySelectorAll('.brand-name-ar, #barber-site-loader .barber-loader-wordmark, #barber-site-loader .barber-loader-caption')
    .forEach((element) => {
      element.lang = locale === 'ar' ? 'ar' : locale;
      element.dir = locale === 'ar' ? 'rtl' : 'ltr';
    });"""
    if _locale_set_replacement not in _locale_i18n:
        if _locale_i18n.count(_locale_set_anchor) != 1:
            raise RuntimeError("Could not safely locate document language direction handling.")
        _locale_i18n = _locale_i18n.replace(_locale_set_anchor, _locale_set_replacement, 1)
    # Keep desktop language switching responsive by skipping non-translatable heavy subtrees.
    _locale_translate_page_old = """export function translatePage(root = document) {
  const base = root instanceof Document ? root.documentElement : root;
  if (!base) return;
  if (base.nodeType === Node.TEXT_NODE) {
    translateTextNode(base);
    return;
  }
  if (base instanceof Element) translateElementAttributes(base);
  const walker = document.createTreeWalker(base, NodeFilter.SHOW_TEXT);
  let textNode;
  while ((textNode = walker.nextNode())) translateTextNode(textNode);
  if (base.querySelectorAll) base.querySelectorAll('*').forEach(translateElementAttributes);
}"""
    _locale_translate_page_new = """function translatePageImmediately(root = document) {
  const base = root instanceof Document ? root.documentElement : root;
  if (!base) return;
  if (base.nodeType === Node.TEXT_NODE) {
    translateTextNode(base);
    return;
  }
  if (base instanceof Element) translateElementAttributes(base);
  const skipText = (node) => {
    const parent = node.parentElement;
    return parent && parent.closest('script, style, noscript, code, svg, canvas, [data-no-translate]');
  };
  const walker = document.createTreeWalker(base, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      return skipText(node) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
    }
  });
  let textNode;
  while ((textNode = walker.nextNode())) translateTextNode(textNode);
  if (base.querySelectorAll) {
    base.querySelectorAll('*:not(svg):not(canvas):not(script):not(style):not(noscript):not(code)')
      .forEach(translateElementAttributes);
  }
}

const desktopTranslationJobs = [];
let desktopTranslationFrame = 0;
let desktopTranslationFrameType = 'raf';

function isDesktopTranslationMode() {
  return typeof window.matchMedia === 'function' &&
    window.matchMedia('(min-width: 761px)').matches &&
    window.matchMedia('(pointer: fine)').matches;
}

function createDesktopTranslationWalker(root) {
  const skipTags = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'CODE', 'SVG', 'CANVAS']);
  return document.createTreeWalker(
    root,
    NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
    {
      acceptNode(node) {
        if (node.nodeType === Node.ELEMENT_NODE) {
          return skipTags.has(node.tagName) || node.hasAttribute('data-no-translate')
            ? NodeFilter.FILTER_REJECT
            : NodeFilter.FILTER_ACCEPT;
        }
        const parent = node.parentElement;
        return !parent || skipTags.has(parent.tagName) || parent.closest('[data-no-translate]')
          ? NodeFilter.FILTER_REJECT
          : NodeFilter.FILTER_ACCEPT;
      }
    }
  );
}

function resetDesktopTranslationQueue() {
  desktopTranslationJobs.length = 0;
  if (desktopTranslationFrame) {
    if (desktopTranslationFrameType === 'raf' && typeof window.cancelAnimationFrame === 'function') {
      window.cancelAnimationFrame(desktopTranslationFrame);
    } else {
      window.clearTimeout(desktopTranslationFrame);
    }
  }
  desktopTranslationFrame = 0;
}

function scheduleDesktopTranslation() {
  if (desktopTranslationFrame || !desktopTranslationJobs.length) return;
  if (typeof window.requestAnimationFrame === 'function') {
    desktopTranslationFrameType = 'raf';
    desktopTranslationFrame = window.requestAnimationFrame(processDesktopTranslationBatch);
  } else {
    desktopTranslationFrameType = 'timeout';
    desktopTranslationFrame = window.setTimeout(processDesktopTranslationBatch, 16);
  }
}

function processDesktopTranslationBatch() {
  desktopTranslationFrame = 0;
  const startedAt = performance.now();
  let processed = 0;

  while (desktopTranslationJobs.length && processed < 140 && performance.now() - startedAt < 7) {
    const job = desktopTranslationJobs[0];
    const node = job.walker.nextNode();

    if (!node) {
      if (job.needsRescan && job.root && job.root.isConnected) {
        job.needsRescan = false;
        job.walker = createDesktopTranslationWalker(job.root);
        continue;
      }
      desktopTranslationJobs.shift();
      continue;
    }

    if (node.nodeType === Node.ELEMENT_NODE) {
      translateElementAttributes(node);
    } else if (node.nodeType === Node.TEXT_NODE) {
      translateTextNode(node);
    }
    processed += 1;
  }

  if (desktopTranslationJobs.length) scheduleDesktopTranslation();
}

function queueDesktopTranslation(root = document) {
  const base = root instanceof Document ? root.documentElement : root;
  if (!base) return;
  if (base.nodeType === Node.TEXT_NODE) {
    translateTextNode(base);
    return;
  }

  if (base instanceof Element) translateElementAttributes(base);
  if (base.matches && base.matches('script, style, noscript, code, svg, canvas, [data-no-translate]')) {
    return;
  }

  // Coalesce overlapping MutationObserver additions. If a descendant changes
  // during a scan, schedule one rescan of the already queued ancestor.
  for (const job of desktopTranslationJobs) {
    if (job.root === base || (job.root.contains && job.root.contains(base))) {
      job.needsRescan = true;
      return;
    }
  }

  // A parent scan supersedes pending scans of its descendants.
  for (let index = desktopTranslationJobs.length - 1; index >= 0; index -= 1) {
    const pending = desktopTranslationJobs[index];
    if (base.contains && base.contains(pending.root)) {
      desktopTranslationJobs.splice(index, 1);
    }
  }

  desktopTranslationJobs.push({
    root: base,
    walker: createDesktopTranslationWalker(base),
    needsRescan: false
  });
  scheduleDesktopTranslation();
}

export function translatePage(root = document) {
  // Keep phones/tablets on the established synchronous path. Desktop jobs are
  // cancellable and coalesced so repeated language changes cannot stack scans.
  if (!isDesktopTranslationMode()) return translatePageImmediately(root);
  queueDesktopTranslation(root);
}"""
    if _locale_translate_page_old in _locale_i18n:
        _locale_i18n = _locale_i18n.replace(_locale_translate_page_old, _locale_translate_page_new, 1)
    elif _locale_translate_page_new not in _locale_i18n:
        raise RuntimeError("Could not safely optimize language switching for desktop browsers.")

    # A language switch supersedes any incomplete desktop scan from the prior locale.
    _locale_switch_old = "  translatePage(document);\n  window.dispatchEvent(new CustomEvent('lumiere:localechange', { detail: { locale } }));"
    _locale_switch_new = "  if (isDesktopTranslationMode()) resetDesktopTranslationQueue();\n  translatePage(document);\n  window.dispatchEvent(new CustomEvent('lumiere:localechange', { detail: { locale } }));"
    if _locale_switch_old in _locale_i18n:
        _locale_i18n = _locale_i18n.replace(_locale_switch_old, _locale_switch_new, 1)
    elif _locale_switch_new not in _locale_i18n:
        raise RuntimeError("Could not safely cancel stale desktop language-switch work.")

    _locale_i18n_path.write_text(_locale_i18n, encoding="utf-8")


_locale_css_path = Path("/tmp/lumiere-barber-runtime/static/css/styles.css")
if _locale_css_path.is_file():
    _locale_css = _locale_css_path.read_text(encoding="utf-8")
    _locale_css_marker = "/* BarberDZ explicit EN-FR LTR layout v1 */"
    if _locale_css_marker not in _locale_css:
        _locale_css += r"""

/* BarberDZ explicit EN-FR LTR layout v1 */
html[dir="ltr"] body { direction:ltr !important; }
html[dir="ltr"] #booking-sheet,
html[dir="ltr"] #booking-sheet .sheet-header,
html[dir="ltr"] #booking-sheet .sheet-body,
html[dir="ltr"] #booking-sheet .sheet-footer,
html[dir="ltr"] #client-modal,
html[dir="ltr"] #client-modal .modal-header,
html[dir="ltr"] #client-modal .modal-body {
  direction:ltr !important;
  text-align:left;
}
html[dir="ltr"] #booking-sheet .stepper {
  direction:ltr !important;
  flex-direction:row !important;
  justify-content:flex-start;
}
html[dir="ltr"] #booking-sheet .step-chip {
  direction:ltr !important;
  flex-direction:row !important;
  text-align:left !important;
  unicode-bidi:plaintext;
}
html[dir="ltr"] #booking-sheet .calendar-nav,
html[dir="ltr"] #booking-sheet .calendar-legend,
html[dir="ltr"] #booking-sheet .footer-actions,
html[dir="ltr"] #booking-sheet .selection-summary-bar,
html[dir="ltr"] #booking-sheet .slots-header,
html[dir="ltr"] #booking-sheet .ticket-row {
  direction:ltr !important;
  flex-direction:row !important;
}
html[dir="ltr"] #booking-sheet .calendar-grid,
html[dir="ltr"] #booking-sheet .calendar-weekdays {
  direction:ltr !important;
}
html[dir="ltr"] #booking-sheet .field-group,
html[dir="ltr"] #booking-sheet .field-label,
html[dir="ltr"] #client-modal .modal-title,
html[dir="ltr"] #client-modal .modal-body {
  direction:ltr !important;
  text-align:left !important;
}
html[dir="ltr"] #booking-sheet input,
html[dir="ltr"] #booking-sheet textarea,
html[dir="ltr"] #client-modal input,
html[dir="ltr"] #client-modal textarea {
  direction:ltr !important;
  text-align:left !important;
}
html[dir="ltr"] .brand-name-ar {
  direction:ltr !important;
  font-family:'Alexandria',sans-serif !important;
  letter-spacing:.02em !important;
}
html[dir="ltr"] #barber-site-loader .barber-loader-wordmark,
html[dir="ltr"] #barber-site-loader .barber-loader-caption {
  direction:ltr !important;
  font-family:'Alexandria',sans-serif !important;
  letter-spacing:0 !important;
  text-indent:0 !important;
}
"""


    # EN/FR-only progress circles and mirrored booking actions.
    _locale_finish_marker = "/* BarberDZ EN-FR progress circles and action order v3 */"
    if _locale_finish_marker not in _locale_css:
        _locale_css += r"""
/* BarberDZ EN-FR progress circles and action order v3 */
html[dir="ltr"] #booking-sheet .stepper {
  direction:ltr !important;
  display:flex !important;
  align-items:center !important;
  flex-wrap:nowrap !important;
  min-width:0;
}
html[dir="ltr"] #booking-sheet .step-chip {
  display:inline-flex !important;
  flex-direction:row !important;
  align-items:center !important;
  gap:7px !important;
  min-width:0;
  white-space:normal;
}
html[dir="ltr"] #booking-sheet .step-chip .step-num {
  box-sizing:border-box !important;
  display:inline-flex !important;
  align-items:center !important;
  justify-content:center !important;
  flex:0 0 36px !important;
  width:36px !important;
  min-width:36px !important;
  max-width:36px !important;
  height:36px !important;
  min-height:36px !important;
  max-height:36px !important;
  aspect-ratio:1 / 1 !important;
  padding:0 !important;
  line-height:1 !important;
  border-radius:50% !important;
  text-align:center !important;
}
html[dir="ltr"] #booking-sheet .footer-actions {
  direction:ltr !important;
  display:flex !important;
  flex-direction:row-reverse !important;
  justify-content:flex-start !important;
  align-items:center !important;
  margin-left:auto !important;
  margin-right:0 !important;
}
html[dir="ltr"] #booking-sheet .footer-actions > button {
  direction:ltr !important;
}
@media (min-width:680px) {
  html[dir="ltr"] #booking-sheet .step-chip .step-num {
    flex-basis:38px !important;
    width:38px !important;
    min-width:38px !important;
    max-width:38px !important;
    height:38px !important;
    min-height:38px !important;
    max-height:38px !important;
  }
}
"""

    # Mobile EN/FR progress indicator: use a two-row, two-column layout to prevent collisions.
    _locale_stepper_grid_marker = "/* BarberDZ EN-FR mobile stepper 2x2 layout v4 */"
    if _locale_stepper_grid_marker not in _locale_css:
        _locale_css += r"""
/* BarberDZ EN-FR mobile stepper 2x2 layout v4 */
@media (max-width: 679px) {
  html[dir="ltr"] #booking-sheet #sheet-stepper,
  html[dir="ltr"] #booking-sheet .stepper {
    display:grid !important;
    grid-template-columns:repeat(2,minmax(0,1fr)) !important;
    grid-auto-flow:row !important;
    align-items:center !important;
    justify-content:stretch !important;
    column-gap:14px !important;
    row-gap:12px !important;
    width:100% !important;
    min-width:0 !important;
    padding:4px 0 !important;
    overflow:visible !important;
  }
  html[dir="ltr"] #booking-sheet #sheet-stepper > .step-sep,
  html[dir="ltr"] #booking-sheet .stepper > .step-sep {
    display:none !important;
  }
  html[dir="ltr"] #booking-sheet #sheet-stepper > .step-chip,
  html[dir="ltr"] #booking-sheet .stepper > .step-chip {
    display:flex !important;
    flex-direction:row !important;
    align-items:center !important;
    justify-content:flex-start !important;
    gap:9px !important;
    width:100% !important;
    min-width:0 !important;
    max-width:100% !important;
    margin:0 !important;
    white-space:normal !important;
    overflow:visible !important;
  }
  html[dir="ltr"] #booking-sheet .step-chip .step-num {
    flex:0 0 36px !important;
    width:36px !important;
    min-width:36px !important;
    max-width:36px !important;
    height:36px !important;
    min-height:36px !important;
    max-height:36px !important;
    aspect-ratio:1 / 1 !important;
    border-radius:50% !important;
  }
  html[dir="ltr"] #booking-sheet .step-chip > span:last-child {
    display:block !important;
    flex:1 1 auto !important;
    min-width:0 !important;
    max-width:100% !important;
    overflow-wrap:anywhere !important;
    word-break:normal !important;
    line-height:1.25 !important;
    text-align:left !important;
  }
}
"""

    # Mobile-first LTR booking geometry. Keep all rules scoped to LTR pages.
    _locale_mobile_layout_marker = "/* BarberDZ EN-FR mobile calendar and footer alignment v2 */"
    if _locale_mobile_layout_marker not in _locale_css:
        _locale_css += r"""
/* BarberDZ EN-FR mobile calendar and footer alignment v2 */
html[dir="ltr"] #booking-sheet,
html[dir="ltr"] #booking-sheet * {
  box-sizing: border-box;
}
html[dir="ltr"] #booking-sheet .calendar-card,
html[dir="ltr"] #booking-sheet .calendar-container,
html[dir="ltr"] #booking-sheet .calendar-wrapper {
  width: 100%;
  max-width: 100%;
  min-width: 0;
  overflow: hidden;
}
html[dir="ltr"] #booking-sheet #cal-grid,
html[dir="ltr"] #booking-sheet .calendar-grid {
  display: grid !important;
  grid-template-columns: repeat(7, minmax(0, 1fr)) !important;
  width: 100% !important;
  min-width: 0 !important;
  max-width: 100% !important;
  gap: clamp(4px, 1.2vw, 9px) !important;
  direction: ltr !important;
}
html[dir="ltr"] #booking-sheet .calendar-weekdays {
  display: grid !important;
  grid-template-columns: repeat(7, minmax(0, 1fr)) !important;
  width: 100% !important;
  min-width: 0 !important;
  gap: clamp(4px, 1.2vw, 9px) !important;
  direction: ltr !important;
}
html[dir="ltr"] #booking-sheet #cal-grid > *,
html[dir="ltr"] #booking-sheet .calendar-grid > *,
html[dir="ltr"] #booking-sheet .calendar-weekdays > * {
  min-width: 0 !important;
  max-width: 100% !important;
  width: auto !important;
}
html[dir="ltr"] #booking-sheet .cal-day {
  min-width: 0 !important;
  width: 100% !important;
  padding-inline: 2px !important;
  overflow: hidden;
  text-align: center !important;
}
html[dir="ltr"] #booking-sheet .cal-day > *,
html[dir="ltr"] #booking-sheet .calendar-weekdays > * {
  min-width: 0;
  overflow-wrap: anywhere;
  text-align: center !important;
}
html[dir="ltr"] #booking-sheet .sheet-footer {
  display: flex !important;
  flex-direction: row !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 14px !important;
  width: 100% !important;
  min-width: 0 !important;
}
html[dir="ltr"] #booking-sheet .footer-actions {
  display: flex !important;
  flex-direction: row !important;
  justify-content: flex-end !important;
  align-items: center !important;
  flex-wrap: nowrap !important;
  gap: 10px !important;
  width: auto !important;
  max-width: 100% !important;
  margin-left: auto !important;
  margin-right: 0 !important;
  flex: 0 0 auto !important;
}
html[dir="ltr"] #booking-sheet .footer-actions > button {
  flex: 0 0 auto !important;
  width: auto !important;
  min-width: 112px;
  white-space: nowrap;
}
html[dir="ltr"] #booking-sheet .sheet-footer > *:not(.footer-actions) {
  min-width: 0;
  text-align: left !important;
}
@media (max-width: 600px) {
  html[dir="ltr"] #booking-sheet .calendar-card {
    padding: 12px !important;
  }
  html[dir="ltr"] #booking-sheet #cal-grid,
  html[dir="ltr"] #booking-sheet .calendar-grid,
  html[dir="ltr"] #booking-sheet .calendar-weekdays {
    gap: 4px !important;
  }
  html[dir="ltr"] #booking-sheet .cal-day {
    min-height: 54px !important;
    padding: 6px 1px !important;
    border-radius: 12px !important;
  }
  html[dir="ltr"] #booking-sheet .cal-day .remaining-count,
  html[dir="ltr"] #booking-sheet .cal-day .day-remaining,
  html[dir="ltr"] #booking-sheet .cal-day small {
    font-size: 9px !important;
    line-height: 1.1 !important;
  }
  html[dir="ltr"] #booking-sheet .sheet-footer {
    align-items: flex-end !important;
  }
  html[dir="ltr"] #booking-sheet .footer-actions {
    justify-content: flex-end !important;
    margin-left: auto !important;
  }
  html[dir="ltr"] #booking-sheet .footer-actions > button {
    min-width: 0 !important;
    padding-inline: 16px !important;
  }
}
"""

    _locale_css_path.write_text(_locale_css, encoding="utf-8")

# Run after visit-mode and municipality frontend patches assemble the final booking flow.
_patch_booking_sheet_open_latency()

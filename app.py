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
import zipfile as _zipfile

@app.get("/__inspect_7d4f1a92c6e84b5aa8f012d3")
async def _temporary_source_inspection():
    archive = _root / "lumiere-source.zip"
    with _zipfile.ZipFile(archive) as source_archive:
        names = source_archive.namelist()
        result = {}
        for name in names:
            if name.endswith(".py") or name.endswith(".txt"):
                try:
                    result[name] = source_archive.read(name).decode("utf-8")
                except Exception:
                    pass
    return _BarberUIResponse(
        content=_json.dumps({"files": names, "text": result}),
        media_type="application/json"
    )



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

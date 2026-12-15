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
  image.src = 'data:image/jpeg;base64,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';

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
            html = html.replace("</head>", _BARBER_SCROLL_STYLE + "</head>", 1)
        else:
            html = _BARBER_SCROLL_STYLE + html
        if "</body>" in html:
            html = html.replace("</body>", _BARBER_SCROLL_SCRIPT + "</body>", 1)
        else:
            html += _BARBER_SCROLL_SCRIPT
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

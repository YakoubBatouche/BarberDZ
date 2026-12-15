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
            html = html.replace("</body>", _CUSTOMER_HEADER_SCRIPT + "</body>", 1)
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

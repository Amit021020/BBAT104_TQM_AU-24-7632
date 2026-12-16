/* CareCore HMS Shared Client Helpers (CSRF-aware fetch, escaping, badges, toasts) */
window.HMS = (() => {
  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
  }

  function esc(val) {
    if (val === null || val === undefined) return '';
    return String(val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toast(message, type = 'info') {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      document.body.appendChild(container);
    }
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => { el.remove(); }, 4200);
  }

  async function api(url, options = {}) {
    const opts = {
      method: options.method || 'GET',
      headers: {
        'Accept': 'application/json',
        'X-CSRF-Token': getCsrfToken(),
        ...(options.headers || {}),
      },
      credentials: 'same-origin',
    };
    if (options.body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(options.body);
    }
    const res = await fetch(url, opts);
    let data = {};
    try { data = await res.json(); } catch (_) { data = {}; }
    if (!res.ok) {
      const err = new Error(data.message || `Request failed (${res.status})`);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function badgeClass(status) {
    const s = String(status || '').toUpperCase();
    if (['PAID', 'VERIFIED', 'RELEASED', 'COMPLETED', 'ON_TARGET', 'RESOLVED', 'SUCCESS', 'INTACT', 'WAIVED'].includes(s)) {
      return 'badge-success';
    }
    if (['PENDING', 'BILLING_PENDING', 'WAITING', 'HELD', 'REQUESTED', 'PARTIALLY_PAID', 'MONITORING', 'IN PROGRESS', 'INVESTIGATING', 'HIGH'].includes(s)) {
      return 'badge-warning';
    }
    if (['CANCELLED', 'NO_SHOW', 'BREACH', 'DENIED', 'FAILED', 'CRITICAL', 'REFUNDED', 'OPEN', 'TAMPERED'].includes(s)) {
      return 'badge-danger';
    }
    if (['CONFIRMED', 'CHECKED_IN', 'IN_CONSULTATION', 'IN_PROGRESS', 'PROCESSING', 'COLLECTED', 'ACCEPTED', 'SAMPLE_PENDING', 'ACTIVE'].includes(s)) {
      return 'badge-info';
    }
    return 'badge-neutral';
  }

  function badge(text) {
    return `<span class="badge ${badgeClass(text)}">${esc(text)}</span>`;
  }

  function fmtDateTime(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (isNaN(d.getTime())) return esc(iso);
    return d.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
  }

  function fmtINR(amount) {
    const n = Number(amount || 0);
    return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function bindTabs(root = document) {
    root.querySelectorAll('.tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const group = btn.dataset.tabGroup || 'default';
        const target = btn.dataset.tab;
        root.querySelectorAll(`.tab-btn[data-tab-group="${group}"]`).forEach(b => b.classList.remove('active'));
        root.querySelectorAll(`.tab-panel[data-tab-group="${group}"]`).forEach(p => p.classList.remove('active'));
        btn.classList.add('active');
        const panel = root.querySelector(`#${target}`);
        if (panel) panel.classList.add('active');
      });
    });
  }

  async function logout() {
    try {
      await api('/api/auth/logout', { method: 'POST' });
    } catch (_) {}
    window.location.href = '/login';
  }

  return { api, esc, toast, badge, badgeClass, fmtDateTime, fmtINR, bindTabs, logout };
})();

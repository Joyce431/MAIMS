/* =====================================================================
 * MAIMS — Mobile Agricultural Information & Management System
 * Client application script
 *
 * Responsibilities:
 *   1. CSRF token injection on every mutating fetch
 *   2. Service worker registration + update lifecycle
 *   3. Online/offline detection + banner
 *   4. Offline POST queue (IndexedDB) + Background Sync replay
 *   5. Toast notifications (used by pages + inline forms)
 *   6. Language switcher (ST / EN)
 *   7. Form submit protection (double-click guard + loading state)
 *   8. Irrigation device live polling
 *   9. Weather alert polling
 *  10. Image preview before upload
 *  11. Geolocation helper for weather
 *  12. Keyboard shortcuts
 *
 * Conventions:
 *   - All HTTP goes through `apiFetch()` so CSRF + offline queue are automatic.
 *   - Any <form data-ajax="true"> is submitted via fetch and never double-submits.
 *   - Pages can call window.MAIMS.toast(...) for user feedback.
 * ===================================================================== */

(function () {
  'use strict';

  // ---------------------------------------------------------------------
  // Constants & config
  // ---------------------------------------------------------------------
  const CONFIG = {
    API_TIMEOUT_MS: 15000,
    SW_PATH: '/sw.js',
    QUEUE_DB: 'maims-queue',
    QUEUE_STORE: 'posts',
    QUEUE_TAG: 'replay-posts',
    LANG_STORAGE_KEY: 'maims-lang',
    IRRIGATION_POLL_MS: 10000,
    WEATHER_POLL_MS: 300000, // 5 min
    TOAST_DURATION_MS: 4000,
    CSRF_META_SELECTOR: 'meta[name="csrf-token"]',
    CSRF_INPUT_SELECTOR: 'input[name="csrf_token"]',
  };

  // ---------------------------------------------------------------------
  // Small utility layer
  // ---------------------------------------------------------------------
  const $  = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function getCSRFToken() {
    const meta = document.querySelector(CONFIG.CSRF_META_SELECTOR);
    if (meta?.content) return meta.content;
    const input = document.querySelector(CONFIG.CSRF_INPUT_SELECTOR);
    if (input?.value) return input.value;
    // Some templates include <input name="csrf_token" value="..."> inside forms;
    // pick the first one that exists.
    return '';
  }

  function isOnline() {
    return navigator.onLine !== false;
  }

  function logError(...args) {
    if (typeof console !== 'undefined' && console.error) console.error('[MAIMS]', ...args);
  }

  function logWarn(...args) {
    if (typeof console !== 'undefined' && console.warn) console.warn('[MAIMS]', ...args);
  }

  // ---------------------------------------------------------------------
  // Toast notifications
  // ---------------------------------------------------------------------
  const Toast = (() => {
    let container;

    function ensure() {
      if (!container || !document.body.contains(container)) {
        container = document.createElement('div');
        container.id = 'maims-toast-container';
        container.setAttribute('role', 'status');
        container.setAttribute('aria-live', 'polite');
        container.style.cssText = [
          'position:fixed',
          'top:1rem',
          'right:1rem',
          'z-index:9999',
          'display:flex',
          'flex-direction:column',
          'gap:.5rem',
          'max-width:320px',
          'pointer-events:none',
        ].join(';');
        document.body.appendChild(container);
      }
      return container;
    }

    function show(message, type = 'info', duration = CONFIG.TOAST_DURATION_MS) {
      const c = ensure();
      const el = document.createElement('div');
      const colors = {
        success: { bg: '#e8f5e9', border: '#2e7d32', fg: '#1b5e20' },
        danger:  { bg: '#ffebee', border: '#c62828', fg: '#b71c1c' },
        warning: { bg: '#fff8e1', border: '#f9a825', fg: '#7c5a00' },
        info:    { bg: '#e3f2fd', border: '#1976d2', fg: '#0d47a1' },
      };
      const tone = colors[type] || colors.info;
      el.style.cssText = [
        `background:${tone.bg}`,
        `color:${tone.fg}`,
        `border-left:4px solid ${tone.border}`,
        'padding:.7rem .9rem',
        'border-radius:6px',
        'box-shadow:0 2px 8px rgba(0,0,0,.12)',
        'font-size:.9rem',
        'pointer-events:auto',
        'opacity:0',
        'transform:translateX(20px)',
        'transition:opacity .2s ease, transform .2s ease',
      ].join(';');
      el.textContent = message;
      c.appendChild(el);
      requestAnimationFrame(() => {
        el.style.opacity = '1';
        el.style.transform = 'translateX(0)';
      });
      setTimeout(() => {
        el.style.opacity = '0';
        el.style.transform = 'translateX(20px)';
        setTimeout(() => el.remove(), 250);
      }, duration);
      return el;
    }

    return {
      show,
      success: (m, d) => show(m, 'success', d),
      error:   (m, d) => show(m, 'danger', d),
      warn:    (m, d) => show(m, 'warning', d),
      info:    (m, d) => show(m, 'info', d),
    };
  })();

  // ---------------------------------------------------------------------
  // Offline queue (IndexedDB)
  // ---------------------------------------------------------------------
  const OfflineQueue = (() => {
    let dbPromise = null;

    function openDB() {
      if (dbPromise) return dbPromise;
      dbPromise = new Promise((resolve, reject) => {
        const req = indexedDB.open(CONFIG.QUEUE_DB, 1);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains(CONFIG.QUEUE_STORE)) {
            db.createObjectStore(CONFIG.QUEUE_STORE, {
              keyPath: 'id',
              autoIncrement: true,
            });
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error);
      });
      return dbPromise;
    }

    async function enqueue(entry) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(CONFIG.QUEUE_STORE, 'readwrite');
        tx.objectStore(CONFIG.QUEUE_STORE).add({
          ...entry,
          ts: Date.now(),
        });
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => reject(tx.error);
      });
    }

    async function all() {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(CONFIG.QUEUE_STORE, 'readonly');
        const req = tx.objectStore(CONFIG.QUEUE_STORE).getAll();
        req.onsuccess = () => resolve(req.result || []);
        req.onerror = () => reject(req.error);
      });
    }

    async function remove(id) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(CONFIG.QUEUE_STORE, 'readwrite');
        tx.objectStore(CONFIG.QUEUE_STORE).delete(id);
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => reject(tx.error);
      });
    }

    async function flush() {
      if (!isOnline()) return { sent: 0, failed: 0 };
      const items = await all();
      let sent = 0;
      let failed = 0;

      for (const item of items) {
        try {
          const res = await fetch(item.url, {
            method: item.method || 'POST',
            headers: item.headers || {},
            body: item.body,
            credentials: 'same-origin',
          });
          if (res.ok) {
            await remove(item.id);
            sent++;
          } else {
            failed++;
          }
        } catch (err) {
          logWarn('Replay failed', err);
          failed++;
        }
      }

      if (sent > 0) {
        Toast.success(`${sent} queued action${sent > 1 ? 's' : ''} synced.`);
      }
      if (failed > 0) {
        Toast.warn(`${failed} queued action${failed > 1 ? 's' : ''} could not be sent yet.`);
      }
      return { sent, failed };
    }

    return { enqueue, flush, all };
  })();

  // ---------------------------------------------------------------------
  // Fetch wrapper — CSRF + timeout + offline queue
  // ---------------------------------------------------------------------
  async function apiFetch(url, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const isMutation = method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS';

    const headers = new Headers(options.headers || {});

    if (isMutation) {
      const token = getCSRFToken();
      if (token && !headers.has('X-CSRFToken')) {
        headers.set('X-CSRFToken', token);
      }
    }

    // Auto-stringify JSON objects that aren't FormData / Blob / string
    let body = options.body;
    if (body && typeof body === 'object'
        && !(body instanceof FormData)
        && !(body instanceof Blob)
        && !(body instanceof URLSearchParams)) {
      headers.set('Content-Type', 'application/json');
      body = JSON.stringify(body);
    }

    const controller = new AbortController();
    const timeout = setTimeout(
      () => controller.abort(),
      options.timeout || CONFIG.API_TIMEOUT_MS,
    );

    const finalOptions = {
      ...options,
      method,
      headers,
      body,
      credentials: 'same-origin',
      signal: controller.signal,
    };

    // If we're offline and this is a mutation → queue and return synthetic response
    if (isMutation && !isOnline()) {
      clearTimeout(timeout);
      const serializableBody =
        body instanceof FormData
          ? null // can't serialize FormData; caller should handle
          : body;

      if (serializableBody === null) {
        throw new Error(
          'Cannot queue a file upload while offline. Please reconnect and try again.',
        );
      }

      await OfflineQueue.enqueue({
        url,
        method,
        headers: Object.fromEntries(headers.entries()),
        body: serializableBody,
      });

      return new Response(
        JSON.stringify({ queued: true, offline: true }),
        { status: 202, headers: { 'Content-Type': 'application/json' } },
      );
    }

    try {
      const res = await fetch(url, finalOptions);
      return res;
    } catch (err) {
      if (err.name === 'AbortError') {
        throw new Error('Request timed out. Please try again.');
      }
      throw err;
    } finally {
      clearTimeout(timeout);
    }
  }

  async function fetchJSON(url, options = {}) {
    const res = await apiFetch(url, options);
    const text = await res.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      throw new Error('Invalid server response.');
    }
    if (!res.ok) {
      const msg =
        (data && (data.error || data.message || data.detail)) ||
        `Request failed (${res.status})`;
      const err = new Error(msg);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  // ---------------------------------------------------------------------
  // Service worker registration + update flow
  // ---------------------------------------------------------------------
  function registerServiceWorker() {
    if (!('serviceWorker' in navigator)) return;

    window.addEventListener('load', async () => {
      try {
        const reg = await navigator.serviceWorker.register(CONFIG.SW_PATH);
        console.log('SW registered');

        // If an updated worker is waiting, prompt the user
        reg.addEventListener('updatefound', () => {
          const newWorker = reg.installing;
          newWorker?.addEventListener('statechange', () => {
            if (newWorker.state === 'installed' && navigator.serviceWorker.controller) {
              showUpdateBanner(reg);
            }
          });
        });

        // Periodic update check every 60 min
        setInterval(() => reg.update().catch(() => {}), 60 * 60 * 1000);
      } catch (err) {
        logWarn('SW registration failed', err);
      }
    });

    // When the SW takes over, reload once so cached assets match
    let refreshed = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (refreshed) return;
      refreshed = true;
      window.location.reload();
    });
  }

  function showUpdateBanner(reg) {
    const banner = document.createElement('div');
    banner.style.cssText = [
      'position:fixed',
      'bottom:1rem',
      'left:1rem',
      'right:1rem',
      'max-width:420px',
      'margin:0 auto',
      'background:#1b5e20',
      'color:#fff',
      'padding:.75rem 1rem',
      'border-radius:8px',
      'box-shadow:0 4px 12px rgba(0,0,0,.25)',
      'z-index:9999',
      'display:flex',
      'justify-content:space-between',
      'align-items:center',
      'gap:.75rem',
      'font-size:.9rem',
    ].join(';');
    banner.innerHTML = `
      <span>A new version is available.</span>
      <button type="button" style="
        background:#fff;color:#1b5e20;border:0;padding:.4rem .8rem;
        border-radius:6px;font-weight:600;cursor:pointer;">Reload</button>
    `;
    banner.querySelector('button').addEventListener('click', () => {
      reg.waiting?.postMessage({ type: 'SKIP_WAITING' });
    });
    document.body.appendChild(banner);
  }

  // ---------------------------------------------------------------------
  // Online / offline banner
  // ---------------------------------------------------------------------
  function setupNetworkBanner() {
    let banner = null;

    function ensure() {
      if (!banner) {
        banner = document.createElement('div');
        banner.id = 'maims-net-banner';
        banner.setAttribute('role', 'status');
        banner.setAttribute('aria-live', 'polite');
        banner.style.cssText = [
          'position:fixed',
          'bottom:0',
          'left:0',
          'right:0',
          'padding:.5rem',
          'text-align:center',
          'font-size:.85rem',
          'font-weight:600',
          'z-index:9998',
          'transition:transform .25s ease',
        ].join(';');
        document.body.appendChild(banner);
      }
      return banner;
    }

    function update() {
      const b = ensure();
      if (isOnline()) {
        b.style.background = '#2e7d32';
        b.style.color = '#fff';
        b.textContent = '🟢 Back online — syncing queued actions…';
        b.style.transform = 'translateY(0)';
        // Hide after 2s
        setTimeout(() => { b.style.transform = 'translateY(120%)'; }, 2000);
        OfflineQueue.flush().catch(logWarn);
      } else {
        b.style.background = '#ef6c00';
        b.style.color = '#fff';
        b.textContent = '📴 Offline — actions will queue and send when reconnected';
        b.style.transform = 'translateY(0)';
      }
    }

    window.addEventListener('online', update);
    window.addEventListener('offline', update);

    // Initial state (only show if offline)
    if (!isOnline()) {
      update();
    } else {
      // Attempt to flush any leftover queued items on startup
      OfflineQueue.flush().catch(logWarn);
    }
  }

  // ---------------------------------------------------------------------
  // Language switcher (ST / EN)
  // ---------------------------------------------------------------------
  const I18N = {
    // Minimal label dictionary — extend as needed. Anything not here falls
    // back to whatever is in the HTML.
    st: {
      'nav.dashboard': 'Boto',
      'nav.weather': 'Boemo ba leholimo',
      'nav.disease': 'Mafu a lijalo',
      'nav.irrigation': 'Ho nosetsa',
      'nav.prices': 'Theko',
      'nav.market': 'Mmaraka',
      'nav.calculator': 'Sebali',
      'nav.qa': 'Lipotso',
      'nav.logout': 'Tsoa',
      'nav.login': 'Kena',
      'nav.register': 'Ingolise',
    },
    en: {
      'nav.dashboard': 'Dashboard',
      'nav.weather': 'Weather',
      'nav.disease': 'Disease',
      'nav.irrigation': 'Irrigation',
      'nav.prices': 'Prices',
      'nav.market': 'Market',
      'nav.calculator': 'Calculator',
      'nav.qa': 'Q&A',
      'nav.logout': 'Logout',
      'nav.login': 'Login',
      'nav.register': 'Register',
    },
  };

  function currentLang() {
    return (
      localStorage.getItem(CONFIG.LANG_STORAGE_KEY) ||
      document.documentElement.lang ||
      'st'
    );
  }

  function applyLanguage(lang) {
    document.documentElement.lang = lang;
    localStorage.setItem(CONFIG.LANG_STORAGE_KEY, lang);

    // Replace [data-i18n] labels
    $$('[data-i18n]').forEach((el) => {
      const key = el.getAttribute('data-i18n');
      const dict = I18N[lang] || {};
      if (dict[key]) el.textContent = dict[key];
    });

    // Update toggle button label
    const btn = document.getElementById('langToggle');
    if (btn) {
      btn.textContent = lang === 'st' ? 'EN' : 'ST';
      btn.setAttribute(
        'aria-label',
        lang === 'st' ? 'Switch to English' : 'Fetolela ho Sesotho',
      );
    }

    Toast.info(lang === 'st' ? 'Puo: Sesotho' : 'Language: English', 1500);
  }

    function setupLanguageToggle() {
    const btn = document.getElementById('langToggle');
    if (!btn) return;

    btn.addEventListener('click', async () => {
      const next = currentLang() === 'st' ? 'en' : 'st';
      
      try {
        // Tell the Flask server to save the language
        await fetch('/api/set-language', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCSRFToken(),
          },
          body: JSON.stringify({ language: next }),
        });
      } catch (e) {
        console.warn('Language toggle failed', e);
      }
      
      // Reload the page so the server renders the new language
      window.location.reload();
    });

    // Apply stored preference on load
    applyLanguage(currentLang());
  }

  // ---------------------------------------------------------------------
  // Form helpers — double-submit guard + loading state + AJAX submit
  // ---------------------------------------------------------------------
  function setupForms() {
    $$('form').forEach((form) => {
      form.addEventListener('submit', (e) => {
        if (form.dataset.submitting === 'true') {
          e.preventDefault();
          return;
        }

        form.dataset.submitting = 'true';

        // Disable submit buttons
        const buttons = $$('button[type="submit"], input[type="submit"]', form);
        const original = buttons.map((b) => ({
          el: b,
          text: b.tagName === 'BUTTON' ? b.innerHTML : null,
          value: b.tagName === 'INPUT' ? b.value : null,
        }));
        buttons.forEach((b) => { b.disabled = true; });

        // Visual feedback
        const primary = buttons[0];
        if (primary) {
          if (primary.tagName === 'BUTTON') {
            primary.innerHTML = '<span class="spinner"></span> Please wait…';
          } else {
            primary.value = 'Please wait…';
          }
        }

        // If AJAX form, intercept
        if (form.dataset.ajax === 'true') {
          e.preventDefault();
          handleAjaxForm(form)
            .catch((err) => {
              Toast.error(err.message || 'Submission failed.');
            })
            .finally(() => {
              form.dataset.submitting = 'false';
              original.forEach(({ el, text, value }) => {
                el.disabled = false;
                if (text !== null) el.innerHTML = text;
                if (value !== null) el.value = value;
              });
            });
        } else {
          // Native submit: re-enable after 15s as a safety net in case
          // browser navigation fails.
          setTimeout(() => {
            form.dataset.submitting = 'false';
            original.forEach(({ el, text, value }) => {
              el.disabled = false;
              if (text !== null) el.innerHTML = text;
              if (value !== null) el.value = value;
            });
          }, 15000);
        }
      });
    });
  }

  async function handleAjaxForm(form) {
    const action = form.getAttribute('action') || window.location.pathname;
    const method = (form.getAttribute('method') || 'POST').toUpperCase();
    const hasFile = $$('input[type="file"]', form).some((i) => i.files.length > 0);

    let body;
    const headers = {};

    if (hasFile) {
      body = new FormData(form);
    } else {
      body = new URLSearchParams(new FormData(form));
      headers['Content-Type'] = 'application/x-www-form-urlencoded';
    }

    const res = await apiFetch(action, { method, body, headers });

    if (res.status === 202) {
      Toast.success('Saved offline — will sync when you reconnect.');
      return;
    }

    if (!res.ok) {
      const text = await res.text();
      throw new Error(`Server error (${res.status}): ${text.slice(0, 120)}`);
    }

    // If the response is JSON, show a toast. If HTML, allow caller to redirect.
    const ctype = res.headers.get('content-type') || '';
    if (ctype.includes('application/json')) {
      const data = await res.json();
      Toast.success(data.message || 'Saved.');
      if (data.redirect) window.location.href = data.redirect;
    } else {
      Toast.success('Saved.');
    }
  }

  // ---------------------------------------------------------------------
  // Image preview helper
  //   Usage: <input type="file" data-preview="#myImg">
  // ---------------------------------------------------------------------
  function setupImagePreviews() {
    $$('input[type="file"][data-preview]').forEach((input) => {
      const targetSel = input.getAttribute('data-preview');
      const target = targetSel ? $(targetSel) : null;
      if (!target) return;

      input.addEventListener('change', () => {
        const file = input.files[0];
        if (!file) { target.src = ''; target.style.display = 'none'; return; }
        if (!file.type.startsWith('image/')) return;

        const reader = new FileReader();
        reader.onload = (ev) => {
          target.src = ev.target.result;
          target.style.display = 'block';
        };
        reader.readAsDataURL(file);
      });
    });
  }

  // ---------------------------------------------------------------------
  // Irrigation live polling
  //   Any <div data-irrigation-device="ID"> will be refreshed every 10s.
  // ---------------------------------------------------------------------
  const irrigationPollers = new Map();

  function startIrrigationPolling() {
    const cards = $$('[data-irrigation-device]');
    if (cards.length === 0) return;

    cards.forEach((card) => {
      const id = card.getAttribute('data-irrigation-device');
      if (!id) return;

      const tick = async () => {
        try {
          const data = await fetchJSON(`/irrigation/${id}/status`);
          updateIrrigationCard(card, data);
        } catch (err) {
          // Silent — user will see stale data. Don't spam toasts.
          logWarn('Irrigation poll failed', err.message);
        }
      };

      tick();
      const handle = setInterval(tick, CONFIG.IRRIGATION_POLL_MS);
      irrigationPollers.set(id, handle);
    });

    // Stop polling when the tab is hidden, resume when visible
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        irrigationPollers.forEach((h) => clearInterval(h));
        irrigationPollers.clear();
      } else {
        startIrrigationPolling();
      }
    });
  }

  function updateIrrigationCard(card, data) {
    const moisture = $('.moisture', card);
    if (moisture) {
      moisture.textContent =
        data.last_moisture != null ? `${data.last_moisture}%` : '—';
    }

    const valve = $('.valve-state', card);
    if (valve) {
      valve.textContent = data.valve_open ? 'OPEN 💦' : 'CLOSED';
      valve.style.color = data.valve_open ? '#1976d2' : '';
    }

    const override = $('.override-state', card);
    if (override) {
      override.textContent = data.manual_override ? 'ON' : 'OFF';
    }

    const online = $('.badge.online, .badge.offline', card);
    if (online) {
      if (data.is_offline) {
        online.textContent = 'OFFLINE';
        online.classList.remove('online');
        online.classList.add('offline');
      } else {
        online.textContent = 'ONLINE';
        online.classList.remove('offline');
        online.classList.add('online');
      }
    }

    // Update disabled state of manual valve buttons
    $$('button[data-valve-action]', card).forEach((btn) => {
      const needsOverride = !data.manual_override;
      const needsOnline = data.is_offline;
      btn.disabled = needsOverride || needsOnline;
    });

    // Update moisture color if very low
    if (moisture && data.threshold != null && data.last_moisture != null) {
      if (data.last_moisture < data.threshold) {
        moisture.style.color = '#c62828';
      } else {
        moisture.style.color = '#2e7d32';
      }
    }
  }

  // ---------------------------------------------------------------------
  // Weather alert polling
  // ---------------------------------------------------------------------
  let weatherPollHandle = null;

  async function refreshWeatherAlerts() {
    if (!document.querySelector('[data-weather-alerts]')) return;
    try {
      const alerts = await fetchJSON('/weather/api/alerts');
      const countEl = document.querySelector('[data-weather-count]');
      if (countEl) countEl.textContent = alerts.length;
    } catch (err) {
      logWarn('Weather alert poll failed', err.message);
    }
  }

  function startWeatherPolling() {
    if (!document.querySelector('[data-weather-alerts]')) return;
    refreshWeatherAlerts();
    weatherPollHandle = setInterval(refreshWeatherAlerts, CONFIG.WEATHER_POLL_MS);

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        clearInterval(weatherPollHandle);
      } else {
        startWeatherPolling();
      }
    });
  }

  // ---------------------------------------------------------------------
  // Geolocation (optional helper for pages that want "near me")
  // ---------------------------------------------------------------------
  function getLocation(timeoutMs = 8000) {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('Geolocation not supported'));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => resolve({
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
        }),
        (err) => reject(err),
        { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 300000 },
      );
    });
  }

  // ---------------------------------------------------------------------
  // Flash auto-dismiss
  // ---------------------------------------------------------------------
  function autoDismissFlashes() {
    $$('.flash').forEach((el) => {
      setTimeout(() => {
        el.style.transition = 'opacity .3s ease';
        el.style.opacity = '0';
        setTimeout(() => el.remove(), 350);
      }, 6000);
    });
  }

  // ---------------------------------------------------------------------
  // Keyboard shortcuts (only when not typing)
  // ---------------------------------------------------------------------
  function setupKeyboardShortcuts() {
    document.addEventListener('keydown', (e) => {
      const tag = (e.target.tagName || '').toLowerCase();
      if (['input', 'textarea', 'select'].includes(tag)) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;

      const map = {
        'd': '/dashboard',
        'w': '/weather/',
        'i': '/irrigation/',
        'm': '/market/',
        'c': '/calculator/',
        'q': '/questions/',
        'h': '/',
      };
      const target = map[e.key.toLowerCase()];
      if (target) {
        window.location.href = target;
      }
      if (e.key === '?') {
        Toast.info(
          'Shortcuts: d dashboard • w weather • i irrigation • m market '
          + '• c calculator • q questions • h home',
          8000,
        );
      }
    });
  }

  // ---------------------------------------------------------------------
  // Public namespace
  // ---------------------------------------------------------------------
  window.MAIMS = {
    apiFetch,
    fetchJSON,
    toast: Toast.show,
    toastSuccess: Toast.success,
    toastError: Toast.error,
    toastWarn: Toast.warn,
    getLocation,
    flushQueue: () => OfflineQueue.flush(),
    getQueue: () => OfflineQueue.all(),
    currentLang,
    setLanguage: applyLanguage,
  };

  // ---------------------------------------------------------------------
  // Bootstrap
  // ---------------------------------------------------------------------
  function bootstrap() {
    registerServiceWorker();
    setupNetworkBanner();
    setupLanguageToggle();
    setupForms();
    setupImagePreviews();
    autoDismissFlashes();
    startIrrigationPolling();
    startWeatherPolling();
    setupKeyboardShortcuts();

    // Log a friendly message in the console for support
    console.log(
      '%cMAIMS %cready — press ? for shortcuts',
      'color:#2e7d32;font-weight:bold',
      'color:#666',
    );
  }

  // Wait for DOM if still loading
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrap);
  } else {
    bootstrap();
  }
})();
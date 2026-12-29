// Implement the shared Clavier API over WebView2. No Python runtime.
(() => {
  let serial = 0;
  let shortcut = 'Ctrl+Space';
  const toggle = document.createElement('button');
  toggle.className = 'btn btn-ghost';
  toggle.onclick = () => request('toggle');
  function updateToggle(active) {
    toggle.setAttribute('aria-pressed', String(active));
    toggle.style.color = active ? 'var(--accent-txt)' : 'var(--t2)';
    toggle.textContent = 'Inline ' + (active ? 'on' : 'off') + ' · ' + shortcut;
  }
  const pending = new Map();
  const request = (op, fields = {}) => new Promise((resolve, reject) => {
    const id = ++serial;
    const payload = { id, op, ...fields };
    if (new TextEncoder().encode(JSON.stringify(payload)).length > 2000000) {
      alert('This text is too large. Try a smaller section.');
      reject(new Error('Message too large'));
      return;
    }
    pending.set(id, resolve);
    chrome.webview.postMessage(payload);
  });
  const save = async fields => {
    if (!await request('save', fields)) alert('Could not save these settings for the next launch.');
  };
  const api = {
    get_config: async () => {
      const cfg = await request('get_config');
      shortcut = cfg.toggle_hotkey;
      updateToggle(await request('enabled'));
      return { ...cfg, version: '0.2.0 · Blood' };
    },
    transliterate_text: text => request('transliterate_text', { text }),
    copy_arabic: text => request('copy_arabic', { text }),
    paste_into_app: async text => {
      if (!await request('paste_into_app', { text })) {
        alert('Could not paste into the previous window. Use Copy and paste manually.');
      }
    },
    save_theme: theme => save({ theme }),
    save_font_size: clavier_font_size => save({ clavier_font_size }),
    save_settings: async fields => {
      await save(fields);
      await api.get_config();
      document.getElementById('francoInput').dispatchEvent(new Event('input'));
    },
    minimize: () => request('minimize'),
    toggle_maximize: () => request('toggle_maximize'),
    hide: () => request('hide')
  };
  window.pywebview = { api };
  chrome.webview.addEventListener('message', ({ data: [id, result] }) => {
    if (!id) return updateToggle(result);
    pending.get(id)?.(result);
    pending.delete(id);
  });
  window.addEventListener('DOMContentLoaded', async () => {
    const input = document.getElementById('francoInput');
    document.getElementById('themeToggle').after(toggle);
    document.querySelector('.chrome').addEventListener('mousedown', e => {
      if (!e.button && !e.target.closest('button')) request('drag');
    });
    document.getElementById('btnClear').click();
    input.placeholder = 'Type Arabizi here, e.g. mar7aba, kifak?';
    document.getElementById('arabicOutput').setAttribute('aria-live', 'polite');
    window.dispatchEvent(new Event('pywebviewready'));
    if (location.search === '?smoke') {
      input.value = 'salam 3arab?';
      input.dispatchEvent(new Event('input'));
      const cfg = await api.get_config();
      const timer = setInterval(async () => {
        if (cfg.preferred_provider === 'offline' &&
            document.getElementById('arabicOutput').innerText === 'سلام عرب؟' &&
            document.getElementById('statusOnline').textContent === 'Offline') {
          clearInterval(timer);
          // Exercise the native event queue with fixture responses, never live requests.
          await save({ preferred_provider: 'yamli' });
          const first = await api.transliterate_text('salam salam');
          const cached = await api.transliterate_text('salam');
          if (first === 'سالم سالم' && cached === 'سالم') request('smoke');
        }
      }, 100);
    }
  });
})();

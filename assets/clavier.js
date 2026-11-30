(function () {
  const root = document.documentElement;
  const francoInput = document.getElementById('francoInput');
  const arabicOutput = document.getElementById('arabicOutput');
  const statsLabel = document.getElementById('statsLabel');
  const fontValue = document.getElementById('fontValue');
  const themeToggle = document.getElementById('themeToggle');
  const iconMoon = document.getElementById('iconMoon');
  const iconSun = document.getElementById('iconSun');
  const engineBadge = document.getElementById('engineBadge');
  const engineLabel = document.getElementById('engineLabel');
  const engineDot = document.getElementById('engineDot');
  const statusOnline = document.getElementById('statusOnline');
  const statusDot = document.getElementById('statusDot');
  const btnCopy = document.getElementById('btnCopy');
  const copyLabel = document.getElementById('copyLabel');
  const copyArLabel = document.getElementById('copyArLabel');
  const btnPaste = document.getElementById('btnPaste');

  let currentFontSize = 15;
  let debounceTimer = null;
  let lastConvertedFranco = '';
  let transliterateSeq = 0;
  let copyResetTimer = null;

  // Initial default text
  francoInput.value = "3afak, wach ymken t2akked liya l'ijtima3 dyal ghedda?\nbghit n3ref wach nta mwaf9 wla la,\n7it l'ordre dyal l'equipe mazal ma wselnach";
  arabicOutput.innerText = "عفاك، واش يمكن تأكد لي الاجتماع ديال غدا؟\nبغيت نعرف واش نتا موافق ولا لا،\nحيت الأوردر ديال الفريق مازال ما وصلناش.";
  lastConvertedFranco = francoInput.value;
  updateStats(arabicOutput.innerText);

  function autoResize() {
    francoInput.style.height = 'auto';
    francoInput.style.height = Math.max(84, francoInput.scrollHeight) + 'px';
  }
  autoResize();

  function updateStats(text) {
    const chars = text ? text.length : 0;
    const words = text && text.trim() ? text.trim().split(/\s+/).length : 0;
    statsLabel.textContent = `${chars} characters · ${words} words`;
  }

  function updateEngineBadge(provider, isOnline) {
    const isOfflineMode = provider === 'offline' || isOnline === false;
    if (provider === 'offline') {
      engineLabel.textContent = 'Offline Dict';
      statusOnline.textContent = 'Offline';
    } else if (isOnline === false) {
      engineLabel.textContent = 'Offline Fallback';
      statusOnline.textContent = 'Offline';
    } else if (provider === 'google') {
      engineLabel.textContent = 'Google Engine';
      statusOnline.textContent = 'Online';
    } else {
      engineLabel.textContent = 'Online Engine';
      statusOnline.textContent = 'Online';
    }
    engineBadge.classList.toggle('is-offline', isOfflineMode);
    if (engineDot) engineDot.classList.toggle('is-offline', isOfflineMode);
    if (statusDot) statusDot.classList.toggle('is-offline', isOfflineMode);
  }
  window.updateEngineBadge = updateEngineBadge;

  function runTransliterationNow(text) {
    const seq = ++transliterateSeq;
    if (!text.trim()) {
      lastConvertedFranco = text;
      arabicOutput.innerText = '';
      updateStats('');
      return Promise.resolve('');
    }
    if (window.pywebview && window.pywebview.api && window.pywebview.api.transliterate_text) {
      return window.pywebview.api.transliterate_text(text).then((res) => {
        if (seq === transliterateSeq) {
          lastConvertedFranco = text;
          arabicOutput.innerText = res;
          updateStats(res);
        }
        return arabicOutput.innerText;
      }).catch((err) => {
        console.error(err);
        return arabicOutput.innerText;
      });
    }
    return Promise.resolve(arabicOutput.innerText);
  }

  function triggerTransliterate(isImmediate = false) {
    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    const text = francoInput.value;
    if (!text.trim()) {
      runTransliterationNow(text);
      return;
    }
    if (isImmediate) {
      runTransliterationNow(text);
    } else {
      debounceTimer = setTimeout(() => {
        debounceTimer = null;
        runTransliterationNow(francoInput.value);
      }, 120);
    }
  }

  async function flushAndGetArabicText() {
    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    const currentFranco = francoInput.value;
    if (!currentFranco.trim()) {
      return arabicOutput.innerText || '';
    }
    if (currentFranco !== lastConvertedFranco) {
      return await runTransliterationNow(currentFranco);
    }
    return arabicOutput.innerText || '';
  }

  francoInput.addEventListener('input', () => {
    autoResize();
    triggerTransliterate(false);
  });

  francoInput.addEventListener('keydown', (e) => {
    if (e.key === ' ' || e.key === 'Enter') {
      setTimeout(() => triggerTransliterate(true), 20);
    }
  });

  function insertFrancoChar(char) {
    const start = francoInput.selectionStart;
    const end = francoInput.selectionEnd;
    const val = francoInput.value;
    francoInput.value = val.substring(0, start) + char + val.substring(end);
    francoInput.selectionStart = francoInput.selectionEnd = start + 1;
    francoInput.focus();
    autoResize();
    triggerTransliterate(true);
  }

  document.querySelectorAll('[data-insert-char]').forEach((el) => {
    el.addEventListener('click', () => {
      const ch = el.getAttribute('data-insert-char');
      if (ch) insertFrancoChar(ch);
    });
  });

  function applyFontSize(size, persist = true) {
    currentFontSize = size;
    fontValue.textContent = String(size);
    const scale = size / 15;
    arabicOutput.style.fontSize = (30 * scale).toFixed(2) + 'px';
    francoInput.style.fontSize = (15 * scale).toFixed(2) + 'px';
    if (persist && window.pywebview && window.pywebview.api && window.pywebview.api.save_font_size) {
      window.pywebview.api.save_font_size(size);
    }
  }

  document.getElementById('fontUp').addEventListener('click', () => {
    if (currentFontSize < 24) applyFontSize(currentFontSize + 1, true);
  });
  document.getElementById('fontDown').addEventListener('click', () => {
    if (currentFontSize > 12) applyFontSize(currentFontSize - 1, true);
  });

  function applyThemeUI(theme) {
    const isLight = theme === 'light';
    root.setAttribute('data-theme', theme);
    themeToggle.setAttribute('aria-pressed', String(isLight));
    themeToggle.setAttribute('aria-label', isLight ? 'Switch to dark theme' : 'Switch to light theme');
    iconMoon.classList.toggle('hidden', isLight);
    iconSun.classList.toggle('hidden', !isLight);
  }
  window.applyThemeUI = applyThemeUI;

  themeToggle.addEventListener('click', () => {
    const current = root.getAttribute('data-theme') || 'dark';
    const next = current === 'dark' ? 'light' : 'dark';
    applyThemeUI(next);
    if (window.pywebview && window.pywebview.api && window.pywebview.api.save_theme) {
      window.pywebview.api.save_theme(next);
    }
  });

  btnPaste.addEventListener('click', async () => {
    const text = await flushAndGetArabicText();
    if (!text || !text.trim()) return;
    if (window.pywebview && window.pywebview.api && window.pywebview.api.paste_into_app) {
      await window.pywebview.api.paste_into_app(text);
    }
  });

  function showCopiedFeedback() {
    if (copyResetTimer) clearTimeout(copyResetTimer);
    copyLabel.textContent = 'Copied!';
    if (copyArLabel) copyArLabel.textContent = 'تم النسخ';
    copyResetTimer = setTimeout(() => {
      copyLabel.textContent = 'Copy';
      if (copyArLabel) copyArLabel.textContent = 'نسخ';
    }, 1500);
  }

  btnCopy.addEventListener('click', async () => {
    const text = await flushAndGetArabicText();
    if (!text || !text.trim()) return;

    let copied = false;
    if (window.pywebview && window.pywebview.api && window.pywebview.api.copy_arabic) {
      try {
        copied = !!(await window.pywebview.api.copy_arabic(text));
      } catch (err) {
        console.error(err);
      }
    }
    if (!copied && navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (err) {
        console.error(err);
      }
    }
    if (copied) {
      showCopiedFeedback();
    }
  });

  function clearEditor() {
    if (debounceTimer) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    ++transliterateSeq;
    francoInput.value = '';
    lastConvertedFranco = '';
    arabicOutput.innerText = '';
    autoResize();
    updateStats('');
    francoInput.focus();
  }

  document.getElementById('btnClear').addEventListener('click', clearEditor);

  document.getElementById('winMinimize').addEventListener('click', () => {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.minimize) {
      window.pywebview.api.minimize();
    }
  });
  document.getElementById('winMaximize').addEventListener('click', () => {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.toggle_maximize) {
      window.pywebview.api.toggle_maximize();
    }
  });
  document.getElementById('winClose').addEventListener('click', () => {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.hide) {
      window.pywebview.api.hide();
    }
  });

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove('active');
  }

  document.querySelectorAll('[data-close-modal]').forEach((el) => {
    el.addEventListener('click', () => {
      closeModal(el.getAttribute('data-close-modal'));
    });
  });

  document.getElementById('btnOpenGuide').addEventListener('click', () => {
    document.getElementById('guideModal').classList.add('active');
  });

  function openSettingsModal() {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_config) {
      window.pywebview.api.get_config().then((cfg) => {
        if (cfg.toggle_hotkey) document.getElementById('settingToggleHotkey').value = cfg.toggle_hotkey;
        if (cfg.clavier_hotkey) document.getElementById('settingClavierHotkey').value = cfg.clavier_hotkey;
        if (cfg.preferred_provider) document.getElementById('settingProvider').value = cfg.preferred_provider;
        document.getElementById('settingShowOverlay').checked = cfg.show_overlay !== false;
        document.getElementById('settingSound').checked = !!cfg.sound_feedback;
        document.getElementById('settingsModal').classList.add('active');
      });
    } else {
      document.getElementById('settingsModal').classList.add('active');
    }
  }
  window.openSettingsModal = openSettingsModal;

  document.getElementById('btnOpenSettings').addEventListener('click', openSettingsModal);

  document.getElementById('btnSaveSettings').addEventListener('click', () => {
    const data = {
      toggle_hotkey: document.getElementById('settingToggleHotkey').value,
      clavier_hotkey: document.getElementById('settingClavierHotkey').value,
      preferred_provider: document.getElementById('settingProvider').value,
      show_overlay: document.getElementById('settingShowOverlay').checked,
      sound_feedback: document.getElementById('settingSound').checked,
    };
    updateEngineBadge(data.preferred_provider, data.preferred_provider !== 'offline');
    if (window.pywebview && window.pywebview.api && window.pywebview.api.save_settings) {
      window.pywebview.api.save_settings(data).then(() => {
        closeModal('settingsModal');
      });
    } else {
      closeModal('settingsModal');
    }
  });

  window.addEventListener('keydown', (e) => {
    const guide = document.getElementById('guideModal');
    const settings = document.getElementById('settingsModal');
    const modalOpen = guide.classList.contains('active') || settings.classList.contains('active');

    if (e.key === 'Escape') {
      if (guide.classList.contains('active')) {
        guide.classList.remove('active');
        return;
      }
      if (settings.classList.contains('active')) {
        settings.classList.remove('active');
        return;
      }
      if (francoInput.value.length > 0 || arabicOutput.innerText.length > 0) {
        clearEditor();
        return;
      }
      if (window.pywebview && window.pywebview.api && window.pywebview.api.hide) {
        window.pywebview.api.hide();
      }
      return;
    }

    if (modalOpen) return;

    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      btnPaste.click();
      return;
    }

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') {
      if (document.activeElement !== francoInput) {
        e.preventDefault();
        btnPaste.click();
      }
      return;
    }

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
      const hasDocSelection = !!(window.getSelection && window.getSelection().toString());
      const hasInputSelection =
        document.activeElement === francoInput &&
        francoInput.selectionStart !== francoInput.selectionEnd;
      if (!hasDocSelection && !hasInputSelection) {
        e.preventDefault();
        btnCopy.click();
      }
    }
  });

  window.addEventListener('pywebviewready', function () {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_config) {
      window.pywebview.api.get_config().then((cfg) => {
        if (cfg.theme) applyThemeUI(cfg.theme);
        if (cfg.clavier_font_size) applyFontSize(cfg.clavier_font_size, false);
        if (cfg.preferred_provider !== undefined) {
          updateEngineBadge(cfg.preferred_provider, cfg.is_online);
        }
        if (cfg.version) {
          document.querySelectorAll('.app-version-chip').forEach((el) => {
            el.textContent = 'v' + cfg.version;
          });
        }
      });
    }
  });
})();

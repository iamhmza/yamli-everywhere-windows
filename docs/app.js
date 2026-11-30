(function () {
  // Exact lookup & phonetic rules mirrored from engine.py + ui_clavier.py
  const MULTI_CHAR_RULES = [
    ["3'", "غ"],
    ["7'", "خ"],
    ["6'", "ظ"],
    ["9'", "ض"],
    ["kh", "خ"],
    ["gh", "غ"],
    ["sh", "ش"],
    ["ch", "ش"],
    ["th", "ث"],
    ["dh", "ذ"],
    ["aa", "ا"],
    ["ee", "ي"],
    ["oo", "و"],
    ["ou", "و"],
  ];

  const SINGLE_CHAR_RULES = {
    "2": "ء",
    "3": "ع",
    "5": "خ",
    "6": "ط",
    "7": "ح",
    "8": "ق",
    "9": "ص",
    a: "ا",
    b: "ب",
    t: "ت",
    j: "ج",
    d: "د",
    r: "ر",
    z: "ز",
    s: "س",
    f: "ف",
    q: "ق",
    k: "ك",
    l: "ل",
    m: "م",
    n: "ن",
    h: "ه",
    w: "و",
    y: "ي",
    i: "ي",
    u: "و",
    o: "و",
    e: "ي",
    p: "ب",
    v: "ف",
  };

  const COMMON_ARABIZI = {
    salam: "سلام",
    salaam: "سلام",
    mar7aba: "مرحبا",
    marhaba: "مرحبا",
    mar7aban: "مرحباً",
    marhaban: "مرحباً",
    kifak: "كيفك",
    keefak: "كيفك",
    kifik: "كيفكِ",
    chokran: "شكراً",
    shukran: "شكراً",
    choukran: "شكراً",
    "7abibi": "حبيبي",
    habibi: "حبيبي",
    "7abibti": "حبيبتي",
    "3arab": "عرب",
    arabi: "عربي",
    "3arabi": "عربي",
    yalla: "يلا",
    inshallah: "إن شاء الله",
    inchallah: "إن شاء الله",
    alhamdulillah: "الحمد لله",
    tamam: "تمام",
    "5alas": "خلص",
    khalas: "خلص",
    la: "لا",
    la2: "لأ",
    na3am: "نعم",
    ahlan: "أهلاً",
    "2ahlan": "أهلاً",
    sba7: "صباح",
    sabah: "صباح",
    "5ir": "خير",
    kheir: "خير",
    masa2: "مساء",
    masa: "مساء",
    el: "ال",
    al: "ال",
    ktir: "كتير",
    ktheer: "كثير",
    "3afak": "عفاك",
    "3afwan": "عفواً",
    afwan: "عفواً",
    mabrouk: "مبروك",
    yamli: "يملي",
    ya: "يا",
    enta: "أنت",
    enti: "أنتِ",
    ana: "أنا",
  };

  function transliterateWord(word) {
    const w = word.toLowerCase();
    if (COMMON_ARABIZI[w]) return COMMON_ARABIZI[w];

    let text = w;
    for (const [latin, ar] of MULTI_CHAR_RULES) {
      text = text.split(latin).join(ar);
    }
    let out = "";
    for (const ch of text) {
      out += SINGLE_CHAR_RULES[ch] || ch;
    }
    return out;
  }

  function transliterateBlock(input) {
    if (!input) return "";
    const tokenRe = /(https?:\/\/[^\s<]+|\b\d+\b|[a-zA-Z][a-zA-Z0-9'’]*|[0-9]+[a-zA-Z][a-zA-Z0-9'’]*|\s+|[^\s\w]+)/g;
    const wordRe = /^([a-zA-Z][a-zA-Z0-9'’]*|[0-9]+[a-zA-Z][a-zA-Z0-9'’]*)$/;
    const converted = input.replace(tokenRe, (tok) => (wordRe.test(tok) ? transliterateWord(tok) : tok));
    return converted.replace(/\?/g, "؟").replace(/,/g, "،").replace(/;/g, "؛");
  }

  // Hero interactive demo
  const demoInput = document.getElementById("heroDemoInput");
  const demoOutput = document.getElementById("heroDemoOutput");
  const demoStats = document.getElementById("heroDemoStats");

  function updateDemo() {
    if (!demoInput || !demoOutput || !demoStats) return;
    const raw = demoInput.value;
    const ar = transliterateBlock(raw);
    demoOutput.textContent = ar;
    const chars = ar.length;
    const words = ar.trim() ? ar.trim().split(/\s+/).length : 0;
    demoStats.textContent = `${chars} chars · ${words} words · RTL auto`;
  }

  if (demoInput) {
    demoInput.addEventListener("input", updateDemo);
    updateDemo();
  }

  document.querySelectorAll(".sample-chip[data-sample]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!demoInput) return;
      demoInput.value = btn.getAttribute("data-sample") || "";
      updateDemo();
      demoInput.focus();
    });
  });

  // Theme toggle
  const root = document.documentElement;
  const themeToggle = document.getElementById("themeToggle");
  const iconMoon = document.getElementById("iconMoon");
  const iconSun = document.getElementById("iconSun");

  function setTheme(theme) {
    const isLight = theme === "light";
    root.setAttribute("data-theme", theme);
    if (themeToggle) {
      themeToggle.setAttribute("aria-pressed", String(isLight));
      themeToggle.setAttribute("aria-label", isLight ? "Switch to dark theme" : "Switch to light theme");
    }
    if (iconMoon) iconMoon.classList.toggle("is-hidden", isLight);
    if (iconSun) iconSun.classList.toggle("is-hidden", !isLight);
    try {
      localStorage.setItem("yamli-docs-theme", theme);
    } catch (_) {}
  }

  try {
    const savedTheme = localStorage.getItem("yamli-docs-theme");
    if (savedTheme === "light" || savedTheme === "dark") {
      setTheme(savedTheme);
    }
  } catch (_) {}

  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const cur = root.getAttribute("data-theme") === "light" ? "light" : "dark";
      setTheme(cur === "dark" ? "light" : "dark");
    });
  }

  // Mobile navigation drawer
  const mobileMenuBtn = document.getElementById("mobileMenuBtn");
  const mobileDrawer = document.getElementById("mobileDrawer");
  if (mobileMenuBtn && mobileDrawer) {
    mobileMenuBtn.addEventListener("click", () => {
      const hidden = mobileDrawer.classList.toggle("is-hidden");
      mobileMenuBtn.setAttribute("aria-expanded", String(!hidden));
    });
    mobileDrawer.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        mobileDrawer.classList.add("is-hidden");
        mobileMenuBtn.setAttribute("aria-expanded", "false");
      });
    });
  }

  // UI preview tabs
  const tabBtns = document.querySelectorAll(".tab-btn[role='tab']");
  const tabPanels = document.querySelectorAll(".tab-panel[role='tabpanel']");

  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("aria-controls");
      tabBtns.forEach((b) => {
        const active = b === btn;
        b.classList.toggle("is-active", active);
        b.setAttribute("aria-selected", String(active));
      });
      tabPanels.forEach((panel) => {
        panel.classList.toggle("is-active", panel.id === targetId);
      });
    });
  });

  // Copy source install commands
  const copyCmdBtn = document.getElementById("copyCmdBtn");
  const installCmd = document.getElementById("installCmd");
  if (copyCmdBtn && installCmd) {
    copyCmdBtn.addEventListener("click", async () => {
      const cmdText = installCmd.textContent || "";
      try {
        await navigator.clipboard.writeText(cmdText);
        copyCmdBtn.textContent = "Copied!";
        setTimeout(() => {
          copyCmdBtn.textContent = "Copy";
        }, 1500);
      } catch (_) {
        copyCmdBtn.textContent = "Select & Ctrl+C";
      }
    });
  }
})();

# 🌍 Yamli Everywhere (يملي في كل مكان) `v0.2.0`

> **System-wide Arabic Transliteration & Smart Clavier Arabe for Windows**  
> Bring the magic of [Yamli's Smart Arabic Keyboard](https://www.yamli.com/clavier-arabe/) to **any text box in any Windows app**.

[![Release](https://img.shields.io/badge/release-v0.2.0-emerald.svg)](https://github.com/)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-blue.svg)](https://microsoft.com/windows)
[![Python](https://img.shields.io/badge/python-3.9+-yellow.svg)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## ⚡ Overview

**Yamli Everywhere** enables you to write Arabic phonetically in Franco-Arabic / Arabizi (`mar7aban`, `kifak`, `3arab`, `choukran`, `5alas`, `inshallah`) inside **Notepad, Chrome, Edge, WhatsApp Desktop, Discord, Word, Telegram, VS Code, or Windows Search**, and have it automatically transform into Arabic script in real time.

It runs silently and lightweight in the Windows system tray with zero background lag, zero focus stealing, and no voice interruptions on startup.

---

## ✨ Features

### 1. System-Wide Inline Transliteration
* **Type Naturally Anywhere**: Write Franco-Arabic in any app and hit **Space** — it instantly deletes the Latin letters and inserts the Arabic word.
* **Non-Activating Floating Candidate Overlay**: An acrylic tooltip floats near your text caret showing ranked suggestions without stealing window focus.
* **Full Arabizi Consonants**: Numbers `2, 3, 5, 6, 7, 8, 9` are recognized as phonetic letters (`3arab` ➔ `عرب`, `mar7aba` ➔ `مرحبا`, `5alas` ➔ `خلص`, `7abibi` ➔ `حبيبي`, `2ahlan` ➔ `أهلاً`).
* **Candidate Selection**: Press **Space** for candidate `#1`, or hold **Alt + 1..9** (or click the candidate pill) to pick alternative candidates.

### 2. Full "Clavier Arabe" Pop-up Window (`Alt + Y`)
* **Dedicated Workspace**: Modeled after `yamli.com/clavier-arabe` with a modern Fluent design.
* **Dual-Labeled Virtual Keyboard**: Keycaps show Arabic letters alongside Franco-Arabic number shortcuts.
* **Tashkeel / Harakat Bar**: One-click insertion of Arabic diacritics (`َ  ِ  ُ  ً  ٍ  ٌ  ّ  ْ  ـ`).
* **⚡ One-Click "Paste into App"**: Click **Paste into App** (or press `Ctrl+Enter`) — it automatically copies the Arabic text, restores focus to your previous app, and pastes it.
* **Accessibility**: Scalable font size (`A+` / `A-` buttons up to 40pt) and Dark / Light theme toggle (`🌙 / ☀️`).

### 3. ⚙️ Customizable Shortcuts & Settings
* Configure hotkeys easily via **⚙️ Shortcuts & Settings** in Clavier Arabe or the system tray:
  * **Toggle Yamli Mode**: `Ctrl + Space` (default), `Alt + Shift`, `Ctrl + Shift`, `F8`, `F9`, `F12`, `CapsLock`, or `Ctrl + Alt + Y`.
  * **Open Clavier Arabe**: `Alt + Y` (default), `Ctrl + Alt + A`, `F7`, `Ctrl + Shift + Y`, or `Win + Y`.
  * **Candidate Overlay**: Toggle on/off.
  * **Audio Feedback**: Subtle Windows system chime toggle (silent by default on launch).

### 4. 🚀 Multi-Tier Hybrid Engine
1. **0.001ms Instant Preview**: Instant local phonetics table & common phrases dictionary.
2. **Official Yamli Cloud API**: High-accuracy ranked candidates with automatic server build recovery.
3. **Google Input Tools Fallback**: Secondary cloud provider if Yamli is unreachable.
4. **Offline Resilience**: Built-in Arabizi substitution rules keep the app working even without internet.

---

## ⌨️ Shortcut Cheat-Sheet

| Shortcut | Action |
| :--- | :--- |
| **`Ctrl + Space`** *(Configurable)* | **Toggle Yamli Mode ON / OFF** system-wide |
| **`Alt + Y`** *(Configurable)* | **Open / Hide Clavier Arabe Window** |
| **`Space`** | Commit top candidate (#1) into active app |
| **`Alt + 1` – `Alt + 9`** | Pick specific candidate from candidate overlay |
| **`Esc`** | Cancel candidate overlay & keep typed English |
| **`Ctrl + Enter`** | In Clavier Arabe: Paste text into previously active app |

---

## 📖 Arabizi / Franco-Arabic Number Guide

| Number | Arabic Letter | Example |
| :---: | :---: | :--- |
| **2** | **ء / أ** | `2ahlan` ➔ `أهلاً` |
| **3** | **ع** | `3arab` ➔ `عرب` |
| **3'** or **gh** | **غ** | `3'ourfa` ➔ `غرفة` |
| **5** or **kh** | **خ** | `5alas` ➔ `خلص` |
| **6** | **ط** | `6awla` ➔ `طاولة` |
| **6'** or **z'** | **ظ** | `6'elm` ➔ `ظلم` |
| **7** | **ح** | `7abibi` ➔ `حبيبي` |
| **8** or **q** | **ق** | `8alb` ➔ `قلب` |
| **9** | **ص** | `9aba7` ➔ `صباح` |
| **9'** | **ض** | `9'arab` ➔ `ضرب` |
| **ch / sh** | **ش** | `chokran` ➔ `شكراً` |
| **th** | **ث** | `thawra` ➔ `ثورة` |

---

## 🚀 Installation & Usage

### Option 1: Standalone Portable Distribution (No Python Required)
1. Download `YamliEverywhere-Windows.zip` from the [Releases](https://github.com/) tab (or locate `dist/YamliEverywhere/`).
2. Extract and run `YamliEverywhere.exe`. It sits quietly in your system tray.

### Option 2: Run from Source
```bash
# Clone the repository
git clone https://github.com/your-username/yamli-everywhere.git
cd yamli-everywhere

# Install pinned dependencies
pip install -r requirements.lock

# Run unit tests
python -m unittest discover -s tests -v

# Run the app
python yamli_app.py
```

### Option 3: Build Windows Distribution & Installer
```bash
python build.py
# The compiled distribution will be placed in dist/YamliEverywhere/YamliEverywhere.exe
# Pass --onefile if you prefer a single standalone binary
```

---

## 📂 Project Structure

```
yamli-windows/
├── .github/workflows/   # Automated CI/CD release workflow
├── assets/              # App icon (.ico) & Clavier WebView2 UI (html/css/js)
├── config.py            # Settings manager & version constant (v0.2.0)
├── engine.py            # Multi-tier transliteration engine
├── hook_manager.py      # Global keyboard hook & serialized SendInput
├── ui_clavier.py        # WebView2 Clavier Arabe & unified Settings modal
├── ui_overlay.py        # Non-activating floating candidate tooltip
├── ui_tray.py           # System tray icon & context menu
├── uia_utils.py         # UI Automation password & modern caret detection
├── win32_utils.py       # Centralized 64-bit Win32 API prototypes & helpers
├── yamli_app.py         # Main application coordinator & single-instance IPC
├── tests/               # Unit tests for engine, config, hook, and clipboard
├── build.py             # PyInstaller packaging script (--onedir default)
├── installer.iss        # Inno Setup Windows installer script
├── generate_ico.py      # App icon generator
├── pyproject.toml       # Python packaging configuration
├── requirements.txt     # Dependency specifications
├── requirements.lock    # Pinned runtime dependency lockfile
├── LICENSE              # MIT License
└── README.md            # Documentation
```

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

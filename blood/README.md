# Yamli Everywhere for Windows · Blood edition

Extract the complete ZIP into one folder and run **YamliBlood.exe**. Keep the DLL and Clavier files next to it. The app needs 64-bit Windows 10 or 11 and Microsoft Edge WebView2 Runtime. Python and Blood are only development tools and are not needed to run the ZIP.

Quit the Python edition first. Both editions use the same single-instance lock to avoid replacing a word twice.

## Start typing

The Clavier opens on launch. Type `salam 3arab?` to see **سلام عرب؟**. Copy the result or open the editor from your destination app with **Alt+Y**, then press **Ctrl+Enter** to paste back. Paste replaces the clipboard contents. If Windows refuses to switch focus, use Copy and paste manually.

Inline typing starts **off** each time. Press **Ctrl+Space** or click the Inline button to turn it on. In a regular text field, type `mar7aba` and press Space to insert **مرحبا**.

| Key | Action |
| --- | --- |
| Ctrl+Space | Toggle inline transliteration |
| Alt+Y | Show or hide Clavier Arabe |
| Space | Choose the first spelling and add a space |
| Alt+1 through Alt+9 | Pick an available alternative. You can also click its number in the floating list |
| Esc | Keep the typed Latin word. In Clavier, clear the editor or dismiss a dialog |
| Ctrl+Enter | Paste the Clavier output into the previous app |

Closing the editor leaves Yamli running. Right-click the notification-area icon to reopen it, change settings or quit. The settings file is `%APPDATA%\YamliBlood\config.json`. The Python edition has separate preferences.

## Privacy and compatibility

Inline composition uses the local dictionary and phonetic rules. It checks for password controls and skips common password managers. Custom controls may expose incomplete information. Turn inline mode off for sensitive input. Elevated applications and editors with custom key handling may ignore replacement. When a caret location is unavailable, suggestions appear near the mouse pointer.

The editor defaults to offline. Selecting Yamli or Google in Settings sends individual Latin words from the Clavier to the selected service while typing and tries the other service on failure. The editor uses local results when requests fail or exceed the lookup budget. External APIs may change or be unavailable. Existing Arabic text, numbers and HTTP links are preserved.

## Build from the repository

Use Blood 0.0.24, Clang, Windows SDK and MSVC build tools on Windows x64. Run the following from the repository root in PowerShell.

```powershell
.\blood\build.ps1 -Smoke
```

The script stages the WebView2 SDK from the local NuGet cache or downloads the pinned package, reuses the repository's Clavier assets, runs Blood checks and tests, and writes `blood\dist\YamliBlood-Windows-x64.zip`. Add `-Dev` for a development build. The optional smoke test loads the real editor in a hidden window, verifies Arabic output, checks the native candidate interface and simulates cloud fallback. It skips global hooks, clipboard writes, settings persistence and live provider requests.

If a running copy has locked the default output folder, pass `-OutputRoot dist\next` to build separately. After staging the SDK, use `blood check`, `blood test` and `blood lint` inside this folder. To test the executable without starting the desktop interface, pipe its UTF-8 output in PowerShell.

```powershell
.\dist\YamliBlood\YamliBlood.exe --text "salam 3arab?" | Out-String
```

Blood owns the application loop, editing commands, preferences, phonetic engine, ranked lexicon, shortcut mapping, provider parsing, cache and fallback. The C files bind Windows APIs for input, tray and clipboard operations, WinHTTP and WebView2. The JavaScript bridge connects the existing Clavier to Blood through WebView2 messages.

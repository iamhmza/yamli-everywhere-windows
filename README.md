# Yamli Everywhere for Windows

**English** · [العربية](README.ar.md) · [Windows downloads](https://github.com/iamhmza/yamli-everywhere-windows/releases/tag/windows-0.2.1)

Type Arabic with Latin letters and numbers in Windows apps. Type `mar7aba` and press **Space** to insert **مرحبا**. For a whole sentence, open **Clavier Arabe** and type `salam, kifak?` to get **سلام، كيفك؟**.

![Clavier Arabe showing Moroccan Darija in Latin characters and the resulting Arabic text](assets/clavier-preview.png)

## Choose an edition

| | Python · Original | Blood · Windows x64 |
| --- | --- | --- |
| Portable ZIP | [Download Python edition](https://github.com/iamhmza/yamli-everywhere-windows/releases/download/windows-0.2.1/YamliEverywhere-Windows.zip) | [Download Blood edition](https://github.com/iamhmza/yamli-everywhere-windows/releases/download/windows-0.2.1/YamliBlood-Windows-x64.zip) |
| Run | `YamliEverywhere.exe` | `YamliBlood.exe` |
| Inline typing at startup | On by default | Off until you press `Ctrl + Space` |
| Inline suggestions | Local preview with optional online suggestions | Always local |
| Clavier editor | Offline by default | Offline by default |

Both editions start offline on fresh installs. Upgrading keeps your saved provider. Choose **Blood** for a small download and local inline typing. Choose **Python** for online suggestions as you type in other apps. See the [source size and offline speed comparison](benchmarks/README.md) for measurements and the benchmark method.

## First run

1. Use Windows 10 or 11 x64 with the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). The portable builds run without installing Python or Blood.
2. Download one ZIP, extract the entire folder and run the executable listed above. Keep the other files alongside it.
3. Open a text field in Notepad. Enable inline typing if needed, type `3arab` and press **Space** to insert **عرب**.
4. To compose a paragraph, press **Alt + Y** from the destination app. Review the Arabic preview, then press **Ctrl + Enter** to paste it back. Pasting replaces the clipboard contents.

Closing the editor leaves Yamli in the system tray. Right-click its icon near the clock to change settings or quit. Quit the current edition before opening the other one.

## Default shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl + Space` | Turn inline typing on or off |
| `Alt + Y` | Open Clavier Arabe |
| `Space` | Choose the first suggestion and add a space |
| `Alt + 1` through `Alt + 9` | Choose an available suggestion by number |
| `Esc` | Keep the Latin word while typing inline |
| `Ctrl + Enter` | Paste the editor output into the previous app |

Open **Shortcuts & Settings** to change the two global shortcuts, show or hide suggestions, or choose a provider.

## Arabizi examples

| Input | Output | Input | Output |
| --- | --- | --- | --- |
| `2ahlan` | أهلاً | `7abibi` | حبيبي |
| `3arab` | عرب | `chokran` | شكراً |
| `5alas` | خلص | `inshallah` | إن شاء الله |

## Privacy and offline use

When online lookup is selected, Yamli Everywhere can send individual Latin words to Yamli or Google and try the other provider on failure. Choose **Offline Dictionary** to keep conversions local. In the Blood edition this setting applies only to Clavier. Inline suggestions always stay local.

Turn off inline typing before entering sensitive information. Some custom password fields may escape detection. If an app blocks automatic paste, copy the Arabic text from the editor and paste manually.

## Run from source

Clone the repository and run the commands for your edition from the repository root in PowerShell.

```powershell
git clone https://github.com/iamhmza/yamli-everywhere-windows.git
cd yamli-everywhere-windows
```

### Python

The Windows build uses Python 3.13.

```powershell
python -m pip install -r requirements.lock
python yamli_app.py
```

To build the portable folder, run the following commands. The output is in `dist\YamliEverywhere\`.

```powershell
python -m pip install pyinstaller==6.22.3
python build.py
```

Run the [Python tests](tests/test_core.py) with `python -m unittest discover -s tests -v`. The clipboard test is skipped unless you set `YAMLI_TEST_CLIPBOARD=1` on a disposable desktop.

### Blood

Install Blood 0.0.24, Clang, MSVC build tools and the Windows SDK. Then run the build and hidden editor test.

```powershell
.\blood\build.ps1 -Smoke
```

The ZIP appears in `blood\dist\`. The [Blood guide](blood/README.md) covers the native Windows bindings, the shared editor and the offline command-line interface.

## License

Both editions are released under the [MIT License](LICENSE). Third-party libraries and components retain their own licenses.

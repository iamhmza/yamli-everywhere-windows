# Yamli Everywhere 0.2.0 on Windows x64

The Blood edition reduced the portable download by **99.1%** and the runtime source by **29.7%** including the shared editor. Both offline engines finished even the 160-word benchmark in under 0.4 ms. Most users will notice the smaller download more than the difference in engine time.

## Distribution

| Portable release | Python | Blood edition | Reduction |
| --- | ---: | ---: | ---: |
| ZIP | 36,443,896 bytes | 341,423 bytes | 99.1% |
| Unpacked files | 80,396,418 bytes | 694,098 bytes | 99.1% |
| Files in ZIP | 1,275 | 10 | 99.2% |
| Main EXE inside ZIP | 9,293,600 bytes | 457,216 bytes | 95.1% |

These measurements used the local builds before the project MIT license was added to the [Python download](https://github.com/iamhmza/yamli-everywhere-windows/releases/tag/windows-0.2.0). Each ZIP's total uncompressed bytes matched its release folder. Both require the separately installed WebView2 runtime. The figures exclude that runtime, user data and allocated filesystem overhead.

The Python package includes Python itself and many bundled libraries. Its OpenBLAS DLL alone takes 20,589,056 bytes unpacked. The Blood package uses Windows APIs and a WebView2 loader. Packaging choices account for much of the difference.

## Runtime source

| Scope | Python | Blood edition | Reduction |
| --- | ---: | ---: | ---: |
| Edition-specific lines | 2,818 | 1,468 | 47.9% |
| Including shared editor | 4,543 | 3,193 | 29.7% |
| Including editor, blank lines removed | 4,072 | 3,039 | 25.4% |

Python counts the ten application modules in `pyproject.toml`. The Blood edition uses 601 lines of Blood, 780 lines of C and headers, and 87 lines of JavaScript glue. Each total includes the same 1,725 lines of Clavier HTML, CSS and JavaScript where indicated. Physical lines include comments. Tests, build scripts, manifests, benchmarks, website and third-party files are excluded.

## Offline performance

Median microseconds per call on an AMD Ryzen 5 5600 running Windows x64, CPython 3.13.15 and Blood 0.0.24 in release mode. Lower times are faster.

| Workload | Python µs | Blood µs | Python time / Blood time |
| --- | ---: | ---: | ---: |
| One dictionary lookup across 76 original words | 0.996 | 0.056 | 17.8× |
| One phonetic lookup across six unfamiliar words | 2.677 | 0.132 | 20.3× |
| One prefix while typing `mar7aba` | 2.147 | 0.086 | 25.0× |
| Eight-word sentence | 24.675 | 1.486 | 16.6× |
| 76 distinct dictionary words | 186.123 | 16.022 | 11.6× |
| Eight-word sentence repeated 20 times | 278.895 | 32.096 | 8.7× |

Each run compared complete ranked preview lists or converted strings before timing. All six comparisons matched. The runner discarded two warm-up batches and took the median of 11 timed batches per engine. The table uses the median of three runs for each engine and divides the displayed times. Individual ratios varied, especially for sub-microsecond previews.

Each implementation kept its usual offline behavior, including Python's warm word cache for text blocks and its punctuation cleanup. Timing includes the loop and a result-length check. It excludes process startup, loading modules, keyboard hooks, rendering, the clipboard and network requests. The shared editor normally waits 120 ms after an edit before requesting conversion. Engine ratios alone cannot predict the perceived speed of the desktop app. Memory usage was not measured.

The versions also differ in defaults. Python starts with inline typing enabled and Yamli selected. Blood starts with inline typing off and uses local suggestions for system-wide input. Online lookups are optional in its editor.

## Reproduce

The figures above describe the 0.2.0 builds. Running the script on a later revision measures that revision instead. Use Python 3.11 or later with the project's Python dependencies, Blood and the Windows build tools on PATH. Run from the repository root.

```powershell
python benchmarks/compare.py
```

The script stages copies of the Blood engine and dictionary under `build/comparison/`, compiles a release runner, and imports the original Python engine with isolated preferences. It reports one run and reads existing ZIPs when available. Run it three times to reproduce the table's sampling method. Local build and release files are ignored by Git.

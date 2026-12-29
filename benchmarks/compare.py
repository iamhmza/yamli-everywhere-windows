"""Compare the two Yamli engines and existing Windows releases. Run with Python 3.11+."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
BLOOD = ROOT / "blood"
BUILD = ROOT / "build" / "comparison"
WARMUP = 2
SAMPLES = 11
SENTENCE = "salam mar7aba 3arab 7abibi, kifak? ana tamam inshallah!"


def inventory():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
    modules = project["tool"]["setuptools"]["py-modules"]
    groups = {
        "Python": [ROOT / f"{name}.py" for name in modules],
        "Blood": [
            p for p in BLOOD.glob("*.blood")
            if p.name != "package.blood" and not p.name.endswith("_tests.blood")
        ],
        "C + headers": [*BLOOD.glob("*.c"), *BLOOD.glob("*.h")],
        "Bridge": [BLOOD / "bridge.js"],
        "Shared": [ROOT / "assets" / f"clavier.{ext}" for ext in ("js", "html", "css")],
    }
    native = groups["Blood"] + groups["C + headers"] + groups["Bridge"]
    groups["Blood edition total"] = native
    groups["Python with UI"] = groups["Python"] + groups["Shared"]
    groups["Blood edition with UI"] = native + groups["Shared"]
    print("Runtime source                 lines   nonblank")
    for name, files in groups.items():
        lines = [s for path in files for s in path.read_text(encoding="utf8").splitlines()]
        print(f"{name:28} {len(lines):7} {sum(bool(s.strip()) for s in lines):10}")

    print("\nRelease                 ZIP bytes   unpacked     files    EXE bytes")
    for name, path in [
        ("Python", ROOT / "dist/YamliEverywhere-Windows.zip"),
        ("Blood", BLOOD / "dist/YamliBlood-Windows-x64.zip"),
    ]:
        if not path.exists():
            print(f"Missing {path}, skipping size measurement")
            continue
        with zipfile.ZipFile(path) as archive:
            files = [f for f in archive.infolist() if not f.is_dir()]
            exe = next(f for f in files if f.filename.startswith("Yamli") and f.filename.endswith(".exe"))
            print(f"{name:21} {path.stat().st_size:11} {sum(f.file_size for f in files):10}"
                  f" {len(files):9} {exe.file_size:12}")


def build_runner():
    BUILD.mkdir(parents=True, exist_ok=True)
    for src in (BLOOD / "engine.blood", BLOOD / "lexicon.blood", ROOT / "benchmarks/runner.blood"):
        shutil.copyfile(src, BUILD / src.name)
    (BUILD / "package.blood").write_text('Package { name: "yamli", entry: "yamli.main" }\n')
    exe = BUILD / "runner.exe"
    subprocess.run(["blood", "build", "--release", "-o", exe.name], cwd=BUILD, check=True)
    return exe


def measure(exe, engine, label, mode, inputs, rounds):
    from ui_clavier import refine_arabic_punctuation

    total = WARMUP + SAMPLES
    output = subprocess.check_output(
        [exe, mode, str(rounds), str(total), *inputs], encoding="utf8"
    ).splitlines()
    expected = json.loads(output[0])
    blood_times = [int(t) for t in output[1:]]
    preview = mode == "preview"
    engine.cache.clear()
    if preview:
        convert = engine.instant_transliterate
        actual = ["|".join(convert(s)) for s in inputs]
    else:
        def convert(text):
            raw = engine.transliterate_text_block(text, preferred_provider="offline")
            return refine_arabic_punctuation(raw)
        actual = [convert(s) for s in inputs]
    if expected != actual or len(blood_times) != total:
        raise ValueError(f"Output or sample count mismatch in {label}")
    python_times = []
    for _ in range(total):
        checksum = 0
        start = perf_counter_ns()
        for _ in range(rounds):
            for text in inputs:
                checksum += len(convert(text))
        python_times.append(perf_counter_ns() - start)
        assert checksum > 0
    scale = 1000 * rounds * len(inputs)
    py, bl = [median(values[WARMUP:]) / scale for values in (python_times, blood_times)]
    print(f"{label:26} {py:10.3f} {bl:10.3f} {py / bl:10.2f}")


def main():
    # Isolate Python preferences and logs before importing the app.
    os.environ["APPDATA"] = str(BUILD / "profile")
    sys.path.insert(0, str(ROOT))
    from config import config
    from engine import COMMON_ARABIZI, YamliEngine

    config.data["preferred_provider"] = "offline"
    print(platform.python_version(), subprocess.check_output(["blood", "-V"], text=True).strip())
    inventory()
    exe = build_runner()
    engine = YamliEngine()
    try:
        cases = [
            ("Dictionary preview", "preview", list(COMMON_ARABIZI), 500),
            ("Phonetic preview", "preview", ["3afak", "khbar", "shams", "7roof", "ghali", "ba7r"], 3000),
            ("Per mar7aba prefix", "preview", ["mar7aba"[:i] for i in range(1, 8)], 3000),
            ("8-word sentence", "block", [SENTENCE], 2000),
            (f"{len(COMMON_ARABIZI)} distinct words", "block", [" ".join(COMMON_ARABIZI)], 200),
            ("160 words repeated", "block", ["\n".join([SENTENCE] * 20)], 150),
        ]
        print("\nMedian us per call           Python      Blood   Py/Blood")
        for case in cases:
            measure(exe, engine, *case)
    finally:
        engine.shutdown()


if __name__ == "__main__":
    main()

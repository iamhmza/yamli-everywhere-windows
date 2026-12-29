"""
Build script to package Yamli Everywhere into a Windows distribution.
Defaults to --onedir for fast startup and lower AV false positives; pass --onefile for a single binary.
Pass --installer to compile the Inno Setup installer using config.APP_VERSION.
"""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from config import APP_VERSION

# Keep website assets, design drafts and other local files out of the portable build.
RUNTIME_ASSETS = ("app.ico", "clavier.html", "clavier.css", "clavier.js")


def build(onefile: bool = False, installer: bool = False):
    current_dir = Path(__file__).parent.resolve()
    main_script = current_dir / "yamli_app.py"
    ico_path = current_dir / "assets" / "app.ico"
    mode_flag = "--onefile" if onefile else "--onedir"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconsole",
        "--noconfirm",
        "--name=YamliEverywhere",
        mode_flag,
        f"--icon={ico_path}",
        "--collect-all=pystray",
        "--collect-all=pynput",
        "--collect-all=PIL",
        "--collect-all=webview",
        *(f"--add-data=assets/{name};assets" for name in RUNTIME_ASSETS),
        str(main_script),
    ]

    print(f"Building YamliEverywhere ({mode_flag}) v{APP_VERSION} with PyInstaller...")
    print("Command:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(current_dir))
    if res.returncode != 0:
        print(f"\nBuild failed with exit code {res.returncode}")
        sys.exit(res.returncode)

    if not onefile:
        shutil.copy2(current_dir / "LICENSE", current_dir / "dist" / "YamliEverywhere" / "LICENSE")

    print("\n==========================================")
    print("BUILD SUCCESSFUL!")
    exe_path = (
        current_dir / "dist" / "YamliEverywhere.exe"
        if onefile
        else current_dir / "dist" / "YamliEverywhere" / "YamliEverywhere.exe"
    )
    print(f"Executable location: {exe_path}")
    print("==========================================")

    if installer:
        if onefile:
            print("Installer requires --onedir output; skipping Inno Setup step.")
            return
        iscc = shutil.which("iscc")
        if not iscc:
            print("Inno Setup compiler (iscc) not found in PATH; skipping installer build.")
            return
        iss_cmd = [iscc, f"/DMyAppVersion={APP_VERSION}", str(current_dir / "installer.iss")]
        print("Building Inno Setup installer:", " ".join(iss_cmd))
        iss_res = subprocess.run(iss_cmd, cwd=str(current_dir))
        if iss_res.returncode != 0:
            sys.exit(iss_res.returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Yamli Everywhere for Windows")
    parser.add_argument("--onefile", action="store_true", help="Bundle into a single executable")
    parser.add_argument("--installer", action="store_true", help="Compile Inno Setup installer after --onedir build")
    args = parser.parse_args()
    build(onefile=args.onefile, installer=args.installer)

"""
Build script to package Yamli Everywhere into a Windows distribution.
Defaults to --onedir for fast startup and lower AV false positives; pass --onefile for a single binary.
"""

import argparse
from pathlib import Path
import subprocess
import sys


def build(onefile: bool = False):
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
        "--add-data=assets;assets",
        str(main_script),
    ]

    print(f"Building YamliEverywhere ({mode_flag}) with PyInstaller...")
    print("Command:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(current_dir))
    if res.returncode == 0:
        print("\n==========================================")
        print("BUILD SUCCESSFUL!")
        if onefile:
            exe_path = current_dir / "dist" / "YamliEverywhere.exe"
        else:
            exe_path = current_dir / "dist" / "YamliEverywhere" / "YamliEverywhere.exe"
        print(f"Executable location: {exe_path}")
        print("==========================================")
    else:
        print(f"\nBuild failed with exit code {res.returncode}")
        sys.exit(res.returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Yamli Everywhere for Windows")
    parser.add_argument("--onefile", action="store_true", help="Bundle into a single executable")
    args = parser.parse_args()
    build(onefile=args.onefile)

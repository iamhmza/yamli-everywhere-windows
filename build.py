"""
Build script to package Yamli Everywhere into a standalone Windows executable.
"""

import subprocess
import sys
from pathlib import Path

def build():
    current_dir = Path(__file__).parent.resolve()
    main_script = current_dir / "yamli_app.py"
    ico_path = current_dir / "assets" / "app.ico"
    
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconsole",
        "--name=YamliEverywhere",
        "--onefile",
        f"--icon={ico_path}",
        "--collect-all=pystray",
        "--collect-all=pynput",
        "--collect-all=PIL",
        "--collect-all=webview",
        "--add-data=assets;assets",
        str(main_script)
    ]
    
    print("Building YamliEverywhere.exe with PyInstaller...")
    print("Command:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(current_dir))
    if res.returncode == 0:
        print("\n==========================================")
        print("BUILD SUCCESSFUL!")
        exe_path = current_dir / "dist" / "YamliEverywhere.exe"
        print(f"Executable location: {exe_path}")
        print("==========================================")
    else:
        print(f"\nBuild failed with exit code {res.returncode}")

if __name__ == "__main__":
    build()

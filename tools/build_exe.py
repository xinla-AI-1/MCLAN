"""在 Windows 上把 MCLAN 打成单个 MCLAN.exe。

    python tools/build_exe.py        # 需要 pyinstaller
    build.bat                        # 双击等价入口（会先装 pyinstaller）

构建机需要：Python 3.10+、pyinstaller、以及 assets/vendor/ 下那份 MSI。
产物：dist/MCLAN.exe（单文件，内含 WireGuard MSI 与红石块图标）。

注意：PyInstaller 不支持交叉编译，Windows exe **必须在 Windows 上构建**；
在 Linux/macOS 跑本脚本只会做资源检查与 spec 验证，不会产出 exe。
"""
from __future__ import annotations

import hashlib
import importlib.util
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "MCLAN.spec"
VENDOR = ROOT / "assets" / "vendor"
OUT = ROOT / "dist" / "MCLAN.exe"


def precheck() -> None:
    if not SPEC.is_file():
        raise SystemExit(f"缺少打包配置：{SPEC}")
    msis = sorted(VENDOR.glob("*.msi"))
    if not msis:
        raise SystemExit("assets/vendor/ 下没有 MSI，先跑 tools/adopt_root_msi.py")
    for p in msis:
        print(f"  随包 MSI：{p.name}  {p.stat().st_size/1024/1024:.2f} MB")
        print(f"    sha256={hashlib.sha256(p.read_bytes()).hexdigest()}")
    for name in ("MCLAN.ico", "redstone_block.png"):
        if not (ROOT / "assets" / name).is_file():
            raise SystemExit(f"缺少图标资源：assets/{name}")
    print("  资源检查通过")


def build() -> int:
    if platform.system() != "Windows":
        print("  非 Windows：仅完成资源检查（PyInstaller 不支持交叉编译）")
        return 0
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit("未安装 pyinstaller：python -m pip install pyinstaller")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(SPEC)]
    print("  执行：", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=ROOT)
    if rc != 0:
        return rc
    if not OUT.is_file():
        print(f"  未找到产物 {OUT}")
        return 1
    d = OUT.read_bytes()
    print(f"  产物：{OUT}")
    print(f"  大小：{len(d)/1024/1024:.2f} MB")
    print(f"  sha256={hashlib.sha256(d).hexdigest()}")
    print("  下一步：把 MCLAN.exe 发给两人，各自放到自己的空文件夹里运行；")
    print("          首次运行会弹一次 UAC 提权安装随包 WireGuard，之后自动接管。")
    return 0


if __name__ == "__main__":
    # Windows CI/控制台常是 cp1252，中文 print 会 UnicodeEncodeError；
    # 强制 UTF-8 输出（同时由 workflow 设 PYTHONUTF8/PYTHONIOENCODING 双保险）。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    print(f"MCLAN 打包 → {ROOT}")
    precheck()
    raise SystemExit(build())

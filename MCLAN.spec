# -*- mode: python ; coding: utf-8 -*-
"""MCLAN 单文件打包配置（PyInstaller 6.x）。

用法（在 Windows 上，仓库根目录）：
    pyinstaller --noconfirm --clean MCLAN.spec
或双击 tools\\build.bat / 运行 python tools\\build_exe.py

要点：
- onefile：MSI 与图标作为 datas 带进 _MEIPASS/assets/，
  constants.RES_DIR 在 frozen 时指向该目录，bootstrap 从那里取 MSI。
- 数据（identity/地址簿/wg 配置）不进包，永远写在 exe 所在目录的 data/ 下。
- 不引入开机自启、服务安装脚本或常驻守护：exe 进程即 MCLAN 进程本身。
"""
import sys
from pathlib import Path

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "assets" / "redstone_block.png"), "assets"),
    (str(ROOT / "assets" / "MCLAN.ico"), "assets"),
]
vendor = ROOT / "assets" / "vendor"
msis = sorted(vendor.glob("*.msi"))
if not msis:
    raise SystemExit("assets/vendor/ 下没有 MSI，先跑 tools/adopt_root_msi.py")
for p in msis:
    datas.append((str(p), "assets/vendor"))

# ico 只在 Windows 构建时有意义；其它平台跑本 spec 仅用于验证资源布局
icon = str(ROOT / "assets" / "MCLAN.ico") if sys.platform == "win32" else None

a = Analysis(
    [str(ROOT / "MCLAN.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PyInstaller"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MCLAN",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,               # 不对 MSI 与驱动相关资源做 UPX，避免杀软误报
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,           # GUI 程序，不弹控制台
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon,
    version=None,
)

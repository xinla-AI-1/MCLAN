"""WireGuard 随包内置：首次运行检测与静默安装（方案 A）。

玩家不自己下载 WireGuard。MSI 放在 assets/vendor/ 下由打包脚本带入，
本模块只负责：检测 → 解包 → 提权静默安装 → 校验 wg.exe。

死设定不受影响：装完由 nic.WindowsWgBackend 立刻把隧道服务改为手动启动，
MCLAN 不注册任何开机自启项，也不留常驻后台守护进程。
"""
from __future__ import annotations

import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import constants as C

WG_DIR = Path(r"C:\Program Files\WireGuard")
WG_EXE = WG_DIR / "wg.exe"
WIREGUARD_EXE = WG_DIR / "wireguard.exe"


@dataclass
class BootstrapResult:
    ok: bool
    installed_now: bool
    message: str
    wg_path: str | None = None


def _vendored_msi() -> Path | None:
    """按架构挑随包 MSI；没有就返回 None（降级提示用户）。"""
    arch = platform.machine().lower()
    key = "arm64" if "arm" in arch else ("x86" if arch in ("x86", "i386", "i686") else "amd64")
    d = C.ASSETS_DIR / "vendor"
    if not d.is_dir():
        return None
    hits = sorted(d.glob(f"wireguard-{key}-*.msi"))
    return hits[-1] if hits else None


def _resources_msi() -> Path | None:
    """PyInstaller 单文件模式下资源在 _MEIPASS。"""
    base = Path(getattr(sys, "_MEIPASS", C.ASSETS_DIR))
    d = base / "assets" / "vendor"
    if not d.is_dir():
        return None
    arch = platform.machine().lower()
    key = "arm64" if "arm" in arch else ("x86" if arch in ("x86", "i386", "i686") else "amd64")
    hits = sorted(d.glob(f"wireguard-{key}-*.msi"))
    return hits[-1] if hits else None


def detect() -> str | None:
    """返回可用的 wg 命令路径。"""
    if platform.system() != "Windows":
        p = shutil.which("wg")
        return p
    if WG_EXE.exists():
        return str(WG_EXE)
    p = shutil.which("wg.exe")
    return p


def _silent_install(msi: Path) -> tuple[bool, str]:
    """msiexec /i ... /qn DO_NOT_LAUNCH=1；用 ShellExecuteW runas 提权。"""
    tmp = Path(tempfile.gettempdir()) / "MCLAN_vendor"
    tmp.mkdir(exist_ok=True)
    target = tmp / msi.name
    try:
        if msi.resolve() != target.resolve():
            shutil.copy2(msi, target)
    except OSError as e:
        return False, f"解包 MSI 失败：{e}"

    args = f'/i "{target}" /qn DO_NOT_LAUNCH=1 /norestart'
    try:
        import ctypes
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "msiexec.exe", args, str(tmp), 0
        )
        if int(rc) <= 32:
            return False, f"提权被取消或失败（ShellExecuteW={rc}）"
    except Exception as e:
        return False, f"提权调用失败：{e}"

    # ShellExecuteW 不等待，轮询校验安装结果
    import time
    for _ in range(30):
        if WG_EXE.exists():
            return True, "已静默安装 WireGuard（官方 MSI，MIT）"
        time.sleep(0.5)
    return False, "安装未完成或被取消，未检测到 wg.exe"


def ensure() -> BootstrapResult:
    """GUI 启动时调用一次。已有则直接复用，不重复安装。"""
    found = detect()
    if found:
        return BootstrapResult(True, False, "已检测到 WireGuard，直接复用", found)

    if platform.system() != "Windows":
        return BootstrapResult(False, False,
                              "Linux 请使用发行版内核 WireGuard 模块；本引导仅用于 Windows")

    msi = _resources_msi() or _vendored_msi()
    if msi is None:
        return BootstrapResult(
            False, False,
            "未检测到 WireGuard，且包内没有随附 MSI（assets/vendor/）；"
            "后端将降级为模拟模式，不会假装已连上",
        )
    ok, msg = _silent_install(msi)
    return BootstrapResult(ok, ok, msg, detect())

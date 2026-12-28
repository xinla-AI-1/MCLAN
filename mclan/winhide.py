"""Windows 下隐藏子进程控制台窗口的公共参数。

MCLAN.exe 用 PyInstaller `console=False` 打包，属于 GUI 子系统程序；
GUI 进程启动 console 子系统程序（wg.exe / netsh / sc / clip / msiexec）时，
Windows 会新建一个控制台窗口 → 屏幕上闪一下再消失。

所有 subprocess 调用点统一用 `hidden_window_kwargs()` 展开 kwargs：
  - CREATE_NO_WINDOW：不为 console 子进程创建控制台
  - STARTUPINFO(SW_HIDE)：双保险，即使创建了也不显示

非 Windows 返回空 dict，不影响其它平台。
**例外**：`explorer /select,` 是故意要弹出来的「打开文件夹」按钮，不要加这个。
UAC 同意弹窗是系统安全 UI，不属于本模块范畴，也无法隐藏。
"""
from __future__ import annotations

import platform
import subprocess
from typing import Any


def hidden_window_kwargs() -> dict[str, Any]:
    """返回可直接 `**` 展开进 subprocess.run/Popen 的 kwargs。"""
    if platform.system() != "Windows":
        return {}
    kwargs: dict[str, Any] = {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if flags:
        kwargs["creationflags"] = flags
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 0)
        si.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
        kwargs["startupinfo"] = si
    except (AttributeError, TypeError):
        pass
    return kwargs

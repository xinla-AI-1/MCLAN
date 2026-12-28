"""虚拟网卡管理：同一块、不多建、软件开才启用、软件关就停。

死设定：
  * 按 name == mc-lan0 幂等复用，绝不创建第二块
  * 不写注册表 Run / 不装开机自启服务 / 不留后台守护进程
  * 进程退出（含崩溃走 atexit）立即 down + 清运行时端点
  * 只有用户主动点"删除虚拟网卡"才真正删除接口

前置：系统已装 WireGuard（Windows 提供 wg.exe，Linux 有内核模块）。
本软件只管理接口与配置，不实现加密协议栈；无驱动时降级为 DryRun，
界面会明确标注"模拟"，绝不假装已经连上。
"""
from __future__ import annotations

import json
import platform
import subprocess
from dataclasses import dataclass

from . import constants as C
from . import winhide
from .identity import Identity


def _decode(data: bytes | None) -> str:
    """子进程输出按 UTF-8 → GBK → Windows ANSI(mbcs) → latin-1 依次尝试。

    中文 Windows 的 `netsh` 输出是 cp936(GBK) 字节；硬编码 UTF-8 会把
    「已启用」解成乱码，导致 enabled() 永远判 False。GBK 必须排在 mbcs 前：
    英文版 Windows / CI runner 的 ANSI 是 cp1252，几乎任何字节都不报错，
    抢先解码会把 GBK 中文变成乱码。latin-1 永不失败，作为最后兜底。
    """
    if not data:
        return ""
    for enc in ("utf-8", "gbk", "mbcs", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return ""


def _run(cmd: list[str], *, input_text: str | None = None, timeout: int = 8) -> tuple[bool, str]:
    """跑一次外部命令，永远返回 (ok, 文本)，绝不把异常抛给 GUI。

    Windows 上 `wireguard.exe` 是 GUI 子系统程序，某些环境下
    `subprocess.run` 的 stdout/stderr 会一个是空串、另一个是 None；
    旧写法 `(r.stdout or r.stderr).strip()` 会直接 AttributeError 把整个软件带崩。
    这里统一走 bytes + 兜底解码，输出永远是字符串。
    """
    try:
        r = subprocess.run(
            cmd,
            input=input_text.encode("utf-8") if input_text is not None else None,
            capture_output=True, timeout=timeout,
            **winhide.hidden_window_kwargs(),
        )
        out = (_decode(r.stdout) + "\n" + _decode(r.stderr)).strip()
        return r.returncode == 0, out
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {e}"


@dataclass
class NicStatus:
    name: str
    display: str
    exists: bool
    enabled: bool
    virtual_ip: str
    peer_virtual_ip: str
    mtu: int
    listen_port: int
    fingerprint: str
    key_source: str
    endpoint: str | None
    mode: str          # wireguard | dryrun


class Backend:
    name = "base"

    def exists(self) -> bool: ...
    def enabled(self) -> bool: ...
    def create(self, cfg: str) -> tuple[bool, str]: ...
    def up(self) -> tuple[bool, str]: ...
    def down(self) -> tuple[bool, str]: ...
    def delete(self) -> tuple[bool, str]: ...
    def apply(self, cfg: str) -> tuple[bool, str]: ...
    def endpoint(self) -> str | None: ...
    def clear_endpoint(self) -> tuple[bool, str]: ...


class LinuxWgBackend(Backend):
    name = "wireguard"

    def __init__(self) -> None:
        self.wg = "wg"

    def exists(self) -> bool:
        ok, out = _run([self.wg, "show", "interfaces"])
        return ok and C.NIC_NAME in out.split()

    def enabled(self) -> bool:
        ok, out = _run(["ip", "-o", "link", "show", "dev", C.NIC_NAME])
        return ok and "state UP" in out

    def create(self, cfg: str) -> tuple[bool, str]:
        if self.exists():
            return True, "复用已有网卡"
        return _run(["ip", "link", "add", "dev", C.NIC_NAME, "type", "wireguard"])

    def apply(self, cfg: str) -> tuple[bool, str]:
        conf = C.WG_DIR / f"{C.NIC_NAME}.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(cfg, encoding="utf-8")
        try:
            conf.chmod(0o600)
        except OSError:
            pass
        return _run([self.wg, "setconf", C.NIC_NAME, str(conf)])

    def up(self) -> tuple[bool, str]:
        _run(["ip", "link", "set", "dev", C.NIC_NAME, "mtu", str(C.MTU)])
        return _run(["ip", "link", "set", C.NIC_NAME, "up"])

    def down(self) -> tuple[bool, str]:
        return _run(["ip", "link", "set", C.NIC_NAME, "down"])

    def delete(self) -> tuple[bool, str]:
        return _run(["ip", "link", "del", "dev", C.NIC_NAME])

    def endpoint(self) -> str | None:
        ok, out = _run([self.wg, "show", C.NIC_NAME, "endpoints"])
        if not ok or not out.strip():
            return None
        return out.strip().splitlines()[0].split("\t")[-1]

    def clear_endpoint(self) -> tuple[bool, str]:
        return True, "端点已清（下次由认证包重新学习）"


def is_admin() -> bool:
    """Windows 下判断是否管理员；非 Windows 一律按有权限处理（由后端自行判定）。"""
    if platform.system() != "Windows":
        return True
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class WindowsWgBackend(Backend):
    """Windows：wg.exe 管配置，netsh 管启停，sc 保证隧道服务为手动且不停留。"""
    name = "wireguard"

    def __init__(self) -> None:
        # 用引导模块检测到的绝对路径：MSI 首次静默安装后，本次进程的 PATH
        # 还没刷新，裸 "wg.exe" 会解析失败。
        from . import bootstrap
        self.wg = bootstrap.detect() or "wg.exe"
        self.service = f"WireGuardTunnel${C.NIC_NAME}"

    def exists(self) -> bool:
        ok, out = _run([self.wg, "show", "interfaces"])
        return ok and C.NIC_NAME in out.split()

    def enabled(self) -> bool:
        ok, out = _run(["netsh", "interface", "show", "interface", f"name={C.NIC_NAME}"])
        return ok and (("已启用" in out) or ("Enabled" in out and "Disabled" not in out))

    def create(self, cfg: str) -> tuple[bool, str]:
        if self.exists():
            return True, "复用已有网卡"
        conf = C.WG_DIR / f"{C.NIC_NAME}.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(cfg, encoding="utf-8")
        ok, out = _run([
            "C:\\Program Files\\WireGuard\\wireguard.exe",
            "/installtunnelservice", str(conf),
        ])
        if not ok:
            hint = "" if is_admin() else "（MCLAN 未以管理员身份运行，请右键→以管理员身份运行）"
            return False, out or f"创建隧道服务失败{hint}"
        # 关键：改为手动启动，杜绝开机自启
        _run(["sc", "config", self.service, "start=", "demand"])
        _run(["sc", "stop", self.service])
        return True, out or "已安装为手动服务，由 MCLAN 接管启停"

    def apply(self, cfg: str) -> tuple[bool, str]:
        conf = C.WG_DIR / f"{C.NIC_NAME}.conf"
        conf.write_text(cfg, encoding="utf-8")
        return _run([self.wg, "setconf", C.NIC_NAME, str(conf)])

    def up(self) -> tuple[bool, str]:
        _run(["sc", "start", self.service])
        return _run(["netsh", "interface", "set", "interface",
                     f"name={C.NIC_NAME}", "admin=enabled"])

    def down(self) -> tuple[bool, str]:
        _run(["netsh", "interface", "set", "interface",
              f"name={C.NIC_NAME}", "admin=disabled"])
        return _run(["sc", "stop", self.service])

    def delete(self) -> tuple[bool, str]:
        return _run(["C:\\Program Files\\WireGuard\\wireguard.exe",
                     "/uninstalltunnelservice", C.NIC_NAME])

    def endpoint(self) -> str | None:
        ok, out = _run([self.wg, "show", C.NIC_NAME, "endpoints"])
        return out.strip().splitlines()[0].split("\t")[-1] if ok and out.strip() else None

    def clear_endpoint(self) -> tuple[bool, str]:
        return True, "端点已清（下次由认证包重新学习）"


class DryRunBackend(Backend):
    """无 WireGuard 驱动时的可见降级：状态可看，绝不假装连通。"""
    name = "dryrun"

    def __init__(self) -> None:
        self._exists = False
        self._enabled = False
        self._endpoint = None

    def exists(self): return self._exists
    def enabled(self): return self._enabled
    def create(self, cfg): self._exists = True; return True, "模拟：复用 mc-lan0"
    def apply(self, cfg): return True, "模拟：配置已写入"
    def up(self): self._enabled = True; return True, "模拟：已启用"
    def down(self): self._enabled = False; return True, "模拟：已停用"
    def delete(self): self._exists = self._enabled = False; return True, "模拟：已删除"
    def endpoint(self): return self._endpoint
    def clear_endpoint(self): self._endpoint = None; return True, "模拟：端点已清"


def pick_backend() -> Backend:
    if platform.system() == "Linux":
        b = LinuxWgBackend()
        if _run(["ip", "link", "show"])[0] and _run([b.wg, "show"])[0]:
            return b
    elif platform.system() == "Windows":
        from . import bootstrap
        b = WindowsWgBackend()
        if bootstrap.detect():
            return b
    return DryRunBackend()


class VirtualNIC:
    """对外唯一入口：GUI 只调这里。"""

    def __init__(self, ident: Identity, backend: Backend | None = None) -> None:
        self.ident = ident
        self.backend = backend or pick_backend()

    def config_text(self, peer_pubkey: str | None = None, endpoint: str | None = None) -> str:
        lines = [
            "[Interface]",
            f"PrivateKey = {self.ident.private_key}",
            f"Address = {self.ident.virtual_ip}/{C.VIP_PREFIX}",
            f"ListenPort = {self.ident.wg_listen_port}",
            f"MTU = {C.MTU}",
            "SaveConfig = false",
        ]
        if peer_pubkey:
            lines += [
                "", "[Peer]",
                f"PublicKey = {peer_pubkey}",
                f"PresharedKey = {self.ident.preshared_key}",
                f"AllowedIPs = {self.ident.peer_virtual_ip}/{C.VIP_PREFIX}",
                f"PersistentKeepalive = {C.KEEPALIVE_SEC}",
            ]
            if endpoint:
                lines.append(f"Endpoint = {endpoint}")
        return "\n".join(lines) + "\n"

    def ensure(self) -> tuple[bool, str]:
        """幂等：存在即复用，不存在才创建。"""
        ok, msg = self.backend.create(self.config_text())
        if ok:
            self.backend.apply(self.config_text())
        return ok, msg

    def enable(self) -> tuple[bool, str]:
        ok, msg = self.ensure()
        if not ok:
            return False, f"创建/复用 {C.NIC_NAME} 失败：{msg}"
        return self.backend.up()

    def disable(self) -> tuple[bool, str]:
        """软件关闭时必调：停用 + 清运行时端点，网卡对象保留供下次复用。"""
        self.backend.down()
        return self.backend.clear_endpoint()

    def reset_endpoint(self) -> tuple[bool, str]:
        return self.backend.clear_endpoint()

    def delete(self) -> tuple[bool, str]:
        return self.backend.delete()

    def apply_peer(self, peer_pubkey: str, endpoint: str | None = None) -> tuple[bool, str]:
        return self.backend.apply(self.config_text(peer_pubkey, endpoint))

    def status(self) -> NicStatus:
        return NicStatus(
            name=C.NIC_NAME,
            display=C.NIC_DISPLAY,
            exists=self.backend.exists(),
            enabled=self.backend.enabled(),
            virtual_ip=self.ident.virtual_ip,
            peer_virtual_ip=self.ident.peer_virtual_ip,
            mtu=C.MTU,
            listen_port=self.ident.wg_listen_port,
            fingerprint=self.ident.fingerprint,
            key_source=self.ident.key_source,
            endpoint=self.backend.endpoint(),
            mode=self.backend.name,
        )

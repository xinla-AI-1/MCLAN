"""长期身份：公钥 / 私钥 / 预共享密钥 / 虚拟 IP。

身份只随"删除虚拟网卡"变化，地址簿生成与导入都不碰它。
WireGuard 用公钥标识对端，Endpoint 只是可变的"它目前在哪"。
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path

from . import constants as C
from . import winhide


def _wg_bin() -> str:
    """优先用引导模块检测到的绝对路径。

    MSI 首次静默安装后，本次进程的 PATH 还没刷新，裸 "wg" 会解析失败，
    导致身份退化成占位密钥（WireGuard 配置会直接非法）。
    """
    from . import bootstrap
    return bootstrap.detect() or "wg"


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _wg(*args: str) -> str | None:
    try:
        out = subprocess.run(
            [_wg_bin(), *args], capture_output=True, text=True, timeout=5, check=True,
            **winhide.hidden_window_kwargs(),
        )
        return out.stdout.strip()
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def _gen_keypair() -> tuple[str, str, str]:
    """优先用 wg genkey/pubkey 生成合法 Curve25519 密钥对。"""
    try:
        wg = _wg_bin()
        priv = subprocess.run([wg, "genkey"], capture_output=True,
                              text=True, timeout=5, check=True,
                              **winhide.hidden_window_kwargs()).stdout.strip()
        pub = subprocess.run([wg, "pubkey"], input=priv + "\n",
                             capture_output=True, text=True, timeout=5,
                             check=True,
                             **winhide.hidden_window_kwargs()).stdout.strip()
        if priv and pub:
            return priv, pub, "wg"
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    # 无 WireGuard 时只生成占位标识，界面会明确提示不可直连
    seed = secrets.token_bytes(32)
    return _b64(seed), _b64(hashlib.sha256(seed).digest()), "fallback"


@dataclass
class Identity:
    private_key: str
    public_key: str
    preshared_key: str
    virtual_ip: str
    peer_virtual_ip: str
    wg_listen_port: int
    key_source: str
    created_at: str

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.public_key.encode()).hexdigest()[:8].upper()

    @property
    def usable(self) -> bool:
        return self.key_source == "wg"


def _save(ident: Identity, path: Path) -> None:
    path.write_text(json.dumps(asdict(ident), ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def load_or_create(role: str = "auto") -> Identity:
    """幂等：已有身份直接复用，绝不重新生成第二份。"""
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    path: Path = C.IDENTITY_FILE
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            ident = Identity(**d)
            # 首次运行若早于 WireGuard 引导，会留下占位密钥（key_source=fallback）。
            # 这类密钥不是合法 Curve25519，WireGuard 配置必然失败；装好后就地升级，
            # 保留虚拟 IP / 预共享密钥 / 创建时间，不破坏"只有一份身份"的设定。
            if not ident.usable:
                priv, pub, source = _gen_keypair()
                if source == "wg":
                    ident.private_key, ident.public_key, ident.key_source = priv, pub, source
                    _save(ident, path)
            return ident
        except (json.JSONDecodeError, TypeError):
            pass  # 损坏则重建，仍只保留一份

    from datetime import datetime
    priv, pub, source = _gen_keypair()
    host = role != "guest"
    ident = Identity(
        private_key=priv,
        public_key=pub,
        preshared_key=_b64(secrets.token_bytes(32)),
        virtual_ip=C.HOST_VIP if host else C.GUEST_VIP,
        peer_virtual_ip=C.GUEST_VIP if host else C.HOST_VIP,
        wg_listen_port=C.DEFAULT_WG_PORT,
        key_source=source,
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
    )
    _save(ident, path)
    return ident


def delete_identity() -> None:
    if C.IDENTITY_FILE.exists():
        C.IDENTITY_FILE.unlink()

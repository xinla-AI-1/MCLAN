"""MCLAN 全局常量：名称、路径、默认值、延迟基准。

这里只放"死设定"与可调默认值，不放任何凭据。
"""
from pathlib import Path
import sys

APP_NAME = "MCLAN"
APP_SUBTITLE = "两人专用 · 虚拟局域网联机"
APP_VERSION = "0.1.0"

# —— 虚拟网卡身份（一次创建、终身复用，绝不新建第二块）——
NIC_NAME = "mc-lan0"
NIC_DISPLAY = "MC-LAN P2P (两人联机)"

# —— 地址簿 ——
AB_FORMAT = "MCLAN-AddressBook"
AB_PREFIX = "MCLAN地址簿_v"
AB_SUFFIX = ".mclan"


def _app_home() -> Path:
    """软件自己的文件夹：打包后为 exe 所在目录，源码运行为项目根目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


APP_HOME = _app_home()
DATA_DIR = APP_HOME / "data"


def _resource_home() -> Path:
    """只读资源根：打包后为 PyInstaller 解包目录，源码运行为项目根。

    与 APP_HOME 分开：数据（身份/地址簿/配置）永远写在 exe 旁边，
    而图标与随包 MSI 从解包目录读，避免要求 exe 旁边再放一个 assets 目录。
    """
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", APP_HOME))
    return APP_HOME


RES_DIR = _resource_home() / "assets"
ASSETS_DIR = RES_DIR              # 兼容别名：只读资源目录
AB_DIR = DATA_DIR / "addressbook"
WG_DIR = DATA_DIR / "wg"
STATE_FILE = DATA_DIR / "state.json"
IDENTITY_FILE = DATA_DIR / "identity.json"
ICON_PNG = RES_DIR / "redstone_block.png"
ICON_ICO = RES_DIR / "MCLAN.ico"

# —— 网络默认值 ——
DEFAULT_MC_PORT = 25565          # 模组改端口时同步改这里，并写进地址簿
DEFAULT_WG_PORT = 51820          # 打洞与 WireGuard 复用同一个 UDP socket
HOST_VIP = "10.0.0.1"           # 房主虚拟 IP
GUEST_VIP = "10.0.0.2"          # 朋友虚拟 IP
VIP_PREFIX = 32
MTU = 1450                      # VXLAN 类封装约倒贴 50 字节

STUN_SERVERS = [
    ("stun.l.google.com", 19302),
    ("stun.cloudflare.com", 3478),
]
STUN_TIMEOUT = 2.0
STUN_RETRY = 2

# —— 延迟基准（同城 ~1.3 km、P2P 直连成功时）——
EXPECTED_RTT_MS = 5             # 基准往返，单向约 2.5 ms
NORMAL_BAND_MS = (2, 10)        # 正常带
WARN_RTT_MS = 30                # 超过就查路由 / 跨运营商绕路

# —— 打洞 ——
PUNCH_BUDGET_MS = 3000
PUNCH_INTERVAL = 0.2
KEEPALIVE_SEC = 25              # 保活发给对端，不是发给 STUN

NAT_LABELS = {
    "cone": "锥形（可直连）",
    "symmetric": "对称型（大概率不通）",
    "udp_blocked": "UDP 被阻断",
    "unknown": "未知",
}

"""把 WireGuard 官方 MSI 取到 assets/vendor/，供 MCLAN 随包内置。

用法：
    python3 tools/fetch_vendor.py                      # 尝试官方直链
    python3 tools/fetch_vendor.py --from-file <路径>   # 从本机任意位置导入（国内推荐）

国内常见情况：download.wireguard.com 超时/被墙，官方直链拿不到。
此时可从 winget、国内镜像站或手机热点拿到**同一个** MSI，再用 --from-file 导入。
MSI 带 Authenticode 数字签名，只要 SHA256 与官方一致，从哪拿都等价。

注意：
- 官方 MSI 为 MIT 许可，允许随软件再分发（保留版权声明）。
- 导入后请自行核对版本、大小与数字签名（右键属性→数字签名）。
  本脚本只做 SHA256 比对，不做签名校验，避免给出虚假的安全承诺。
- 不打进 git 时，也可把 MSI 作为 GitHub Release 附件分发。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "vendor"
BASE = "https://download.wireguard.com/windows-client/"

ARCHES = ("amd64", "x86", "arm64")

# 官方 1.1.1 各架构 SHA-256（第三方索引与 winget manifest 一致，最终以官方页为准）
KNOWN_SHA256 = {
    "amd64": "7bfed60ad61b785c914b38b61555a975488e1d3ec472dbfb2fcdf498fca75242",
    "arm64": "8336335c738d4aff040fa9d11b752da65a80b6f41d3262d6ba5e82f97ebd1bd4",
    "x86": "e3ec714fbfce3ba3a416671252e16cd71517a837a7ebd18b8c24b29a441e8724",
}

FALLBACK_HINT = """
官方域名下载失败时，任选一条拿到同一个 MSI：
  1) Win10/11 自带 winget（最省事）：
     winget download --id WireGuard.WireGuard --exact --version 1.1.1 ^
       --download-directory "%USERPROFILE%\\Downloads" ^
       --accept-package-agreements --accept-source-agreements --skip-license
     下载物默认落在 Downloads；也可到 %LOCALAPPDATA%\\Temp\\WinGet 找缓存。
  2) 换网络/换 DNS（223.5.5.5、119.29.29.29）或手机热点再试官方直链。
  3) 国内软件下载站的 1.1.1 x64 MSI 本地镜像（务必核 SHA256 与数字签名）。
拿到文件后：python3 tools/fetch_vendor.py --from-file "<文件路径>"
"""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _classify(name: str, data: bytes) -> tuple[str, str, str]:
    """返回 (规范文件名, 架构, 校验结论)。"""
    m = re.search(r"wireguard-(amd64|arm64|x86)-(\d[\d.]*)\.msi", name, re.I)
    arch = m.group(1).lower() if m else "amd64"
    version = m.group(2) if m else "1.1.1"
    canon = f"wireguard-{arch}-{version}.msi"
    sha = _sha(data)
    if arch in KNOWN_SHA256:
        verdict = "与官方 SHA256 一致 ✓" if sha == KNOWN_SHA256[arch] else "⚠ SHA256 不一致，别用！"
    else:
        verdict = "未知架构，请自行核官方哈希"
    return canon, arch, f"{sha}  {verdict}"


def from_file(src: Path) -> None:
    if not src.is_file():
        raise SystemExit(f"找不到文件：{src}")
    OUT.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    canon, arch, verdict = _classify(src.name, data)
    dst = OUT / canon
    if dst.exists() and dst.read_bytes() == data:
        print(f"  已存在且内容相同，跳过：{canon}")
    else:
        # 同架构旧版本先清掉，保证目录里每个架构只有一份
        for old in OUT.glob(f"wireguard-{arch}-*.msi"):
            old.unlink()
        dst.write_bytes(data)
    print(f"  导入：{canon}  {len(data)/1024/1024:.2f} MB")
    print(f"  sha256={verdict}")
    print(f"  路径：{dst}")
    if "不一致" in verdict:
        raise SystemExit("校验失败，已保留文件但请删除并重新获取官方原件。")


def fetch(version: str) -> bool:
    OUT.mkdir(parents=True, exist_ok=True)
    got = False
    for arch in ARCHES:
        name = f"wireguard-{arch}-{version}.msi"
        url = BASE + name
        dst = OUT / name
        if dst.exists():
            print(f"  已存在，跳过：{name}")
            got = True
            continue
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = r.read()
        except Exception as e:
            print(f"  {arch} 下载失败：{e}")
            continue
        dst.write_bytes(data)
        print(f"  {name}  {len(data)/1024/1024:.2f} MB  sha256={_sha(data)}")
        got = True
    return got


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="1.1.1")
    ap.add_argument("--from-file", type=Path, help="从本机任意位置导入已下载的 MSI")
    a = ap.parse_args()
    print(f"WireGuard Windows MSI → {OUT}")
    if a.from_file:
        from_file(a.from_file)
    else:
        if not fetch(a.version):
            print(FALLBACK_HINT)
    print("下一步：核对官方下载页的版本/大小与数字签名，再打包 MCLAN。")

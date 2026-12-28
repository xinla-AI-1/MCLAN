"""把 WireGuard 官方 MSI 取到 assets/vendor/，供 MCLAN 随包内置。

用法：
    python3 tools/fetch_vendor.py [--version 1.1.1]

注意：
- 官方 MSI 为 MIT 许可，允许随软件再分发（保留版权声明）。
- 下载后请自行核对官方下载页给出的版本、大小与签名（右键属性→数字签名）。
  本脚本只做 SHA256 打印，不做签名校验，避免给出虚假的安全承诺。
- 不打进 git 时，也可把 MSI 作为 GitHub Release 附件分发。
"""
from __future__ import annotations

import argparse
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "vendor"
BASE = "https://download.wireguard.com/windows-client/"

ARCHES = ("amd64", "x86", "arm64")


def fetch(version: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for arch in ARCHES:
        name = f"wireguard-{arch}-{version}.msi"
        url = BASE + name
        dst = OUT / name
        if dst.exists():
            print(f"  已存在，跳过：{name}")
            continue
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = r.read()
        except Exception as e:
            print(f"  {arch} 下载失败：{e}（可手动从官方下载页放到 assets/vendor/）")
            continue
        dst.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        print(f"  {name}  {len(data)/1024/1024:.2f} MB  sha256={sha}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="1.1.1")
    a = ap.parse_args()
    print(f"WireGuard Windows MSI → {OUT}")
    fetch(a.version)
    print("下一步：核对官方下载页的版本/大小与数字签名，再打包 MCLAN。")

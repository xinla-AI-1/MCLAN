"""接手用户丢在仓库根目录的 MSI：校验 → 归位到 assets/vendor/ → 清掉根目录副本。

用户从任意渠道下载 MSI 后，直接放到 MCLAN 仓库根目录（或拖进对话），
跑一次本脚本即可，不必手动改文件名。

    python3 tools/adopt_root_msi.py
    python3 tools/adopt_root_msi.py --path "C:\\Users\\me\\Downloads\\wireguard-amd64-1.1.1.msi"

归位逻辑复用 fetch_vendor.from_file：按 (架构,版本) 比对已知 SHA256、
规范命名、清掉同架构旧版 MSI。校验不通过会直接报错并保留现场。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_vendor as F  # noqa: E402

ROOT = F.ROOT


def adopt(src: Path) -> Path:
    src = Path(src).expanduser().resolve()
    if not src.is_file():
        raise SystemExit(f"找不到 MSI：{src}")
    F.from_file(src)
    canon, _, _ = F._classify(src.name, src.read_bytes())
    dst = F.OUT / canon
    # 归位成功后才清理根目录/外部来源的临时副本（不碰 assets/vendor 里的文件）
    if src != dst and src.is_file():
        src.unlink()
    print(f"  已归位：{dst}")
    return dst


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", type=Path, help="显式指定 MSI 路径；不填则扫仓库根目录")
    a = ap.parse_args()

    if a.path:
        adopt(a.path)
        return

    hits = [p for p in ROOT.glob("*.msi") if p.is_file()]
    if not hits:
        raise SystemExit(
            f"根目录没有 .msi 文件：{ROOT}\n"
            "把下载好的 MSI 放到这里，或用 --path 指定路径。"
        )
    for p in hits:
        print(f"发现根目录 MSI：{p.name}")
        adopt(p)
    print("下一步：git add -A && commit && push，然后打包产物。")


if __name__ == "__main__":
    main()

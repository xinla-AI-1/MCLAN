"""一次性地址簿：生成 → 发给朋友 → 导入 → 旧版立即作废删除。

目录里永远只有一份有效文件：
    data/addressbook/MCLAN地址簿_v3.mclan
地址簿只装候选 / 端口 / 版本号，长期身份留在虚拟网卡里。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import constants as C
from . import winhide
from .identity import Identity


class BookError(Exception):
    pass


def _ensure_dirs() -> None:
    C.AB_DIR.mkdir(parents=True, exist_ok=True)
    C.WG_DIR.mkdir(parents=True, exist_ok=True)


def list_books() -> list[Path]:
    _ensure_dirs()
    return sorted(C.AB_DIR.glob(f"{C.AB_PREFIX}*{C.AB_SUFFIX}"))


def load_state() -> dict:
    if C.STATE_FILE.exists():
        try:
            return json.loads(C.STATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"active_version": 0, "active_book": None, "mc_port": C.DEFAULT_MC_PORT}


def save_state(state: dict) -> None:
    _ensure_dirs()
    C.STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _invalidate_others(keep: Path | None) -> int:
    """作废并删除除 keep 外的所有地址簿文件。"""
    removed = 0
    for f in list_books():
        if keep is not None and f.resolve() == keep.resolve():
            continue
        f.unlink()
        removed += 1
    return removed


def book_path(version: int) -> Path:
    return C.AB_DIR / f"{C.AB_PREFIX}{version}{C.AB_SUFFIX}"


def generate(ident: Identity, mc_port: int, stun_result) -> Path:
    """房主一键生成：版本递增，旧文件立刻删除，返回新文件完整路径。"""
    _ensure_dirs()
    state = load_state()
    version = int(state.get("active_version", 0)) + 1
    book = {
        "format": C.AB_FORMAT,
        "version": version,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "app": C.APP_NAME,
        "host_public_key": ident.public_key,
        "host_virtual_ip": C.HOST_VIP,
        "guest_virtual_ip": C.GUEST_VIP,
        "preshared_key": ident.preshared_key,
        "fingerprint": ident.fingerprint,
        "mc_port": int(mc_port),
        "wg_listen_port": ident.wg_listen_port,
        "mtu": C.MTU,
        "candidates": (stun_result.as_dict()["candidates"]
                       if hasattr(stun_result, "as_dict")
                       else stun_result["candidates"]),
        "nat_type": stun_result.nat_type,
        "expected_rtt_ms": C.EXPECTED_RTT_MS,
        "normal_band_ms": list(C.NORMAL_BAND_MS),
        "warn_rtt_ms": C.WARN_RTT_MS,
    }
    path = book_path(version)
    path.write_text(json.dumps(book, ensure_ascii=False, indent=2), encoding="utf-8")
    _invalidate_others(path)
    state.update({
        "active_version": version,
        "active_book": str(path),
        "mc_port": int(mc_port),
        "role": "host",
    })
    save_state(state)
    return path


def read_book(path: Path) -> dict:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise BookError(f"文件读不出来：{e}") from e
    if d.get("format") != C.AB_FORMAT:
        raise BookError("这不是 MCLAN 地址簿文件")
    return d


def import_book(path: Path) -> dict:
    """朋友导入：版本必须更新；接受后旧地址簿失效删除。"""
    _ensure_dirs()
    book = read_book(path)
    version = int(book.get("version", 0))
    state = load_state()
    if version <= int(state.get("active_version", 0)):
        raise BookError(f"地址簿 v{version} 不是更新的版本，已忽略")
    src = Path(path)
    dst = book_path(version)
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)
    _invalidate_others(dst)
    state.update({
        "active_version": version,
        "active_book": str(dst),
        "mc_port": int(book.get("mc_port", C.DEFAULT_MC_PORT)),
        "role": "guest",
    })
    save_state(state)
    return book


def active_book() -> dict | None:
    state = load_state()
    p = state.get("active_book")
    if p and Path(p).exists():
        try:
            return read_book(Path(p))
        except BookError:
            return None
    books = list_books()
    return read_book(books[-1]) if books else None


def connect_string(book: dict) -> str:
    return f"{book.get('host_virtual_ip', C.HOST_VIP)}:{book.get('mc_port', C.DEFAULT_MC_PORT)}"


def open_folder(path: Path) -> None:
    """直接打开文件夹并选中文件，方便拖给朋友。"""
    p = Path(path).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", str(p)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p.parent)])


def copy_path(path: Path) -> None:
    text = str(Path(path).resolve())
    if sys.platform.startswith("win"):
        # clip.exe 是 console 程序，不加隐藏参数会闪一个黑框
        subprocess.run(["clip"], input=text.encode("utf-16le"), check=False,
                       **winhide.hidden_window_kwargs())
    elif sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
    else:
        try:
            subprocess.run(["xclip", "-selection", "clipboard"],
                           input=text.encode(), check=False)
        except FileNotFoundError:
            pass

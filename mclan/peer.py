"""P2P 数据面：同一个 UDP socket 打洞，无中继、无兜底。

设计取舍（用户明确要求"玄学、不保证通"）：
  * 打洞失败就是连不上，不会偷偷降级到任何服务器
  * 单向地址簿成立的前提是房主有可主动连的锚点；
    两端都在硬 NAT 后需双向候选，本实现不做协调服务器
  * WireGuard 原生漫游：房主收到正确认证包即自动更新 Endpoint
"""
from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass

from . import constants as C

PUNCH = b"\x01MCLAN-PUNCH"
PUNCH_ACK = b"\x02MCLAN-PUNCH-ACK"


@dataclass
class PeerState:
    mode: str = "idle"       # idle | punching | direct | failed
    candidate: str = ""
    rtt_ms: float | None = None
    note: str = ""


class PeerLink:
    def __init__(self, ident, book: dict, nic=None) -> None:
        self.ident = ident
        self.book = book
        self.nic = nic
        self.state = PeerState()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sock: socket.socket | None = None

    def _candidates(self) -> list[tuple[str, int]]:
        out = []
        for c in self.book.get("candidates", []):
            addr, port = c.get("addr"), int(c.get("port", 0))
            if addr and port:
                out.append((addr, port))
        return out

    def punch(self, on_update=None) -> None:
        """朋友侧主动发包；房主侧由 WireGuard 认证包自学端点。"""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(on_update,), daemon=True)
        self._thread.start()

    def _run(self, on_update) -> None:
        self.state.mode = "punching"
        self.state.note = "正在打洞…"
        _notify(on_update, self.state)
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.2)
            sock.bind(("0.0.0.0", self.ident.wg_listen_port))
            self._sock = sock
        except OSError as e:
            self._fail(f"端口 {self.ident.wg_listen_port} 被占用：{e}")
            _notify(on_update, self.state)
            return

        cand = self._candidates()
        if not cand:
            self._fail("地址簿里没有可用候选")
            _notify(on_update, self.state)
            return

        deadline = time.time() + C.PUNCH_BUDGET_MS / 1000
        last = 0.0
        while time.time() < deadline and not self._stop.is_set():
            now = time.time()
            if now - last >= C.PUNCH_INTERVAL:
                last = now
                for addr, port in cand:
                    try:
                        sock.sendto(PUNCH, (addr, port))
                    except OSError:
                        pass
            try:
                data, src = sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            if data == PUNCH:
                try:
                    sock.sendto(PUNCH_ACK, src)
                except OSError:
                    pass
                self._connected(src)
                _notify(on_update, self.state)
                self._keepalive(src)
                return
            if data == PUNCH_ACK:
                self._connected(src)
                _notify(on_update, self.state)
                self._keepalive(src)
                return

        self._fail("打洞超时：NAT 不放行，且本设计没有中继兜底")

    def _connected(self, src: tuple) -> None:
        self.state.mode = "direct"
        self.state.candidate = f"{src[0]}:{src[1]}"
        self.state.note = "P2P 直连成立"
        if self.nic:
            # 记住实际来源地址：公钥是身份，Endpoint 只是"它目前在哪"
            self.nic.apply_peer(self.book.get("host_public_key", ""),
                                f"{src[0]}:{src[1]}")

    def _keepalive(self, src: tuple) -> None:
        """NAT 映射 30~120 秒闲置即回收，保活必须发给对端。"""
        while not self._stop.wait(C.KEEPALIVE_SEC):
            try:
                self._sock.sendto(PUNCH_ACK, src)
            except OSError:
                return

    def _fail(self, msg: str) -> None:
        self.state.mode = "failed"
        self.state.note = msg

    def stop(self) -> None:
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        self.state.mode = "idle"


def _notify(cb, state: PeerState) -> None:
    if cb:
        try:
            cb(state)
        except Exception:
            pass

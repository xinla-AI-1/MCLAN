"""RFC 5389 / 8489 STUN Binding：拿到"外部看见的 IP:端口"。

关键：全程复用同一个 UDP socket。新建 socket 会触发 NAT 分配新的随机
映射端口，之前写进地址簿的 srflx 候选立刻作废。
"""
from __future__ import annotations

import os
import socket
import struct
from dataclasses import dataclass, asdict

from . import constants as C

MAGIC_COOKIE = 0x2112A442
BINDING_REQUEST = 0x0001
BINDING_RESPONSE = 0x0101
ATTR_XOR_MAPPED = 0x0020
ATTR_MAPPED = 0x0001


@dataclass
class Candidate:
    type: str          # host | srflx
    addr: str
    port: int
    family: str        # ipv4 | ipv6
    server: str = ""   # srflx 对应的观测服务器


@dataclass
class StunResult:
    candidates: list[Candidate]
    nat_type: str      # cone | symmetric | udp_blocked | unknown
    local_port: int

    def as_dict(self) -> dict:
        return {
            "candidates": [asdict(c) for c in self.candidates],
            "nat_type": self.nat_type,
            "local_port": self.local_port,
        }


def _request(txid: bytes) -> bytes:
    return struct.pack("!HHI12s", BINDING_REQUEST, 0, MAGIC_COOKIE, txid)


def _parse_xor(data: bytes, txid: bytes) -> tuple[str, int] | None:
    """从 Binding Response 里取 XOR-MAPPED-ADDRESS，兼容旧 MAPPED-ADDRESS。"""
    if len(data) < 20:
        return None
    msg_type, length, cookie = struct.unpack("!HHI", data[:8])
    if msg_type != BINDING_RESPONSE or cookie != MAGIC_COOKIE:
        return None
    body = data[20:20 + length]
    pos = 0
    while pos + 4 <= len(body):
        atype, alen = struct.unpack("!HH", body[pos:pos + 4])
        val = body[pos + 4:pos + 4 + alen]
        pos += 4 + alen
        if len(val) < 8:
            continue
        family = val[1]
        port_raw = struct.unpack("!H", val[2:4])[0]
        if atype == ATTR_XOR_MAPPED:
            port = port_raw ^ (MAGIC_COOKIE >> 16)
            port_raw_x = port
        elif atype == ATTR_MAPPED:
            port_raw_x = port_raw
        else:
            continue
        if family == 0x01:
            mask = struct.pack("!I", MAGIC_COOKIE) if atype == ATTR_XOR_MAPPED else b"\x00" * 4
            raw = bytes(a ^ b for a, b in zip(val[4:8], mask))
            addr = socket.inet_ntop(socket.AF_INET, raw)
        elif family == 0x02:
            mask = struct.pack("!I", MAGIC_COOKIE) + txid if atype == ATTR_XOR_MAPPED else b"\x00" * 16
            raw = bytes(a ^ b for a, b in zip(val[4:20], mask))
            addr = socket.inet_ntop(socket.AF_INET6, raw)
        else:
            continue
        return addr, port_raw_x
    return None


def _binding(sock: socket.socket, server: tuple[str, int]) -> tuple[str, int] | None:
    txid = os.urandom(12)
    req = _request(txid)
    for _ in range(C.STUN_RETRY):
        try:
            sock.sendto(req, server)
            while True:
                data, _ = sock.recvfrom(2048)
                hit = _parse_xor(data, txid)
                if hit:
                    return hit
        except (socket.timeout, OSError):
            continue
    return None


def gather(bind_port: int = C.DEFAULT_WG_PORT) -> StunResult:
    """一次探测：本地网卡 host 候选 + 两台公共 STUN 的 srflx 候选。"""
    candidates: list[Candidate] = []
    for info in socket.getaddrinfo(socket.gethostname(), None):
        addr = info[4][0]
        if addr.startswith("127.") or addr == "::1":
            continue
        fam = "ipv6" if ":" in addr else "ipv4"
        if addr.startswith("fe80:") or addr.startswith("169.254."):
            continue  # 链路本地地址对跨网对端无意义
        candidates.append(Candidate("host", addr, bind_port, fam))

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(C.STUN_TIMEOUT)
    try:
        sock.bind(("0.0.0.0", bind_port))
        local_port = sock.getsockname()[1]
        observed: list[tuple[str, int, str]] = []
        for host, port in C.STUN_SERVERS:
            try:
                infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_DGRAM)
            except socket.gaierror:
                continue
            srv = infos[0][4]
            hit = _binding(sock, srv)
            if hit:
                label = f"{host}:{port}"
                observed.append((hit[0], hit[1], label))
                candidates.append(Candidate("srflx", hit[0], hit[1], "ipv4", label))
    finally:
        sock.close()

    if not observed:
        nat = "udp_blocked"
    elif len(observed) == 1:
        nat = "unknown"
    else:
        ports = {p for _, p, _ in observed}
        addrs = {a for a, _, _ in observed}
        # 两台服务器看到相同公网端口 = 端点无关映射（锥形）
        nat = "cone" if len(ports) == 1 and len(addrs) == 1 else "symmetric"

    return StunResult(candidates=candidates, nat_type=nat, local_port=local_port)

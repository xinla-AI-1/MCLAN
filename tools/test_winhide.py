"""回归测试：Windows 子进程不闪控制台窗口；占位身份在装好 wg 后自动升级。

    python tools/test_winhide.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mclan import addressbook as AB  # noqa: E402
from mclan import constants as C  # noqa: E402
from mclan import identity as ID  # noqa: E402
from mclan import nic  # noqa: E402
from mclan import winhide  # noqa: E402


class FakeStartupInfo:
    def __init__(self):
        self.dwFlags = 0
        self.wShowWindow = None


def fake_windows():
    """给 Linux 测试机的 subprocess 模块补上 Windows 专属常量/类。"""
    return mock.patch.multiple(
        subprocess,
        CREATE_NO_WINDOW=0x08000000,
        STARTUPINFO=FakeStartupInfo,
        STARTF_USESHOWWINDOW=0x00000001,
        SW_HIDE=0,
        create=True,
    )


class HiddenWindow(unittest.TestCase):
    def test_non_windows_returns_empty(self):
        with mock.patch.object(winhide.platform, "system", return_value="Linux"):
            self.assertEqual(winhide.hidden_window_kwargs(), {})

    def test_windows_returns_both_mechanisms(self):
        with fake_windows(), mock.patch.object(winhide.platform, "system", return_value="Windows"):
            kw = winhide.hidden_window_kwargs()
        self.assertEqual(kw["creationflags"], 0x08000000)
        si = kw["startupinfo"]
        self.assertTrue(si.dwFlags & 0x00000001)
        self.assertEqual(si.wShowWindow, 0)

    def test_run_passes_kwargs_through(self):
        stub = SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        with fake_windows(), \
             mock.patch.object(winhide.platform, "system", return_value="Windows"), \
             mock.patch.object(subprocess, "run", return_value=stub) as m:
            ok, out = nic._run(["netsh", "interface", "show", "interface"])
        self.assertTrue(ok)
        self.assertEqual(out, "")
        self.assertIn("creationflags", m.call_args.kwargs)
        self.assertIn("startupinfo", m.call_args.kwargs)

    def test_run_without_create_no_window_still_works(self):
        """CREATE_NO_WINDOW 不可用时退回 STARTUPINFO(SW_HIDE)，且不崩。"""
        stub = SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        with mock.patch.object(winhide.platform, "system", return_value="Windows"), \
             mock.patch.object(winhide.subprocess, "CREATE_NO_WINDOW", 0, create=True), \
             mock.patch.object(subprocess, "run", return_value=stub) as m:
            ok, _ = nic._run(["x"])
        self.assertTrue(ok)
        self.assertNotIn("creationflags", m.call_args.kwargs)

    def test_explorer_not_hidden(self):
        """打开文件夹是用户主动要的窗口，不能被隐藏。"""
        stub = SimpleNamespace(returncode=None)
        with fake_windows(), mock.patch.object(winhide.platform, "system", return_value="Windows"), \
             mock.patch.object(AB.sys, "platform", "win32"), \
             mock.patch.object(subprocess, "Popen", return_value=stub) as m:
            AB.open_folder(Path("/tmp/MCLAN地址簿_v1.mclan"))
        self.assertNotIn("creationflags", m.call_args.kwargs)
        self.assertNotIn("startupinfo", m.call_args.kwargs)

    def test_clip_is_hidden(self):
        stub = SimpleNamespace(returncode=0)
        with fake_windows(), mock.patch.object(winhide.platform, "system", return_value="Windows"), \
             mock.patch.object(subprocess, "run", return_value=stub) as m, \
             mock.patch.object(AB.sys, "platform", "win32"):
            AB.copy_path(Path("C:/tmp/book.mclan"))
        self.assertIn("creationflags", m.call_args.kwargs)


class IdentityUpgrade(unittest.TestCase):
    def test_fallback_upgrades_in_place(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            ident = ID.Identity(
                private_key="PLACEHOLDER", public_key="PLACEHOLDER",
                preshared_key="PSK-KEEP", virtual_ip=C.HOST_VIP,
                peer_virtual_ip=C.GUEST_VIP, wg_listen_port=C.DEFAULT_WG_PORT,
                key_source="fallback", created_at="2026-12-28T17:00:00+08:00",
            )
            with mock.patch.object(C, "DATA_DIR", d), \
                 mock.patch.object(C, "IDENTITY_FILE", d / "identity.json"), \
                 mock.patch.object(ID, "_gen_keypair", return_value=("REALPRIV", "REALPUB", "wg")):
                (d / "identity.json").write_text(
                    json.dumps(ID.asdict(ident), ensure_ascii=False), encoding="utf-8")
                got = ID.load_or_create()
            self.assertTrue(got.usable)
            self.assertEqual((got.private_key, got.public_key), ("REALPRIV", "REALPUB"))
            # 身份仍是同一份：虚拟 IP、PSK、创建时间都不变
            self.assertEqual(got.preshared_key, "PSK-KEEP")
            self.assertEqual(got.virtual_ip, C.HOST_VIP)
            self.assertEqual(got.created_at, ident.created_at)
            files = list(d.glob("identity*"))
            self.assertEqual(len(files), 1)

    def test_usable_identity_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            ident = ID.Identity(
                private_key="REALPRIV", public_key="REALPUB",
                preshared_key="PSK", virtual_ip=C.HOST_VIP,
                peer_virtual_ip=C.GUEST_VIP, wg_listen_port=C.DEFAULT_WG_PORT,
                key_source="wg", created_at="2026-12-28T17:00:00+08:00",
            )
            with mock.patch.object(C, "DATA_DIR", d), \
                 mock.patch.object(C, "IDENTITY_FILE", d / "identity.json"), \
                 mock.patch.object(ID, "_gen_keypair", side_effect=AssertionError("不应重新生成")):
                (d / "identity.json").write_text(
                    json.dumps(ID.asdict(ident), ensure_ascii=False), encoding="utf-8")
                got = ID.load_or_create()
            self.assertEqual(got.private_key, "REALPRIV")


if __name__ == "__main__":
    unittest.main(verbosity=2)

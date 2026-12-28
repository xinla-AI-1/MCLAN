"""回归测试：子进程输出为 None / 中文 ANSI 字节时，_run 不许把异常抛给 GUI。

复现 2026-12-28 真机崩溃：`(r.stdout or r.stderr).strip()` 在
stdout=""、stderr=None 时抛 AttributeError，整个 MCLAN 启动失败。

    python tools/test_nic_robust.py
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mclan import nic  # noqa: E402


class RunRobust(unittest.TestCase):
    def _stub(self, rc=0, stdout=None, stderr=None):
        return SimpleNamespace(returncode=rc, stdout=stdout, stderr=stderr)

    def test_stdout_empty_stderr_none(self):
        """本次真机崩溃的最小复现。"""
        with mock.patch.object(subprocess, "run", return_value=self._stub(stdout="", stderr=None)):
            ok, out = nic._run(["anything.exe", "/installtunnelservice"])
        self.assertTrue(ok)
        self.assertEqual(out, "")

    def test_both_none(self):
        with mock.patch.object(subprocess, "run", return_value=self._stub()):
            ok, out = nic._run(["x"])
        self.assertTrue(ok)
        self.assertEqual(out, "")

    def test_stderr_only_and_nonzero(self):
        with mock.patch.object(subprocess, "run",
                               return_value=self._stub(rc=5, stdout=None, stderr=b"access denied")):
            ok, out = nic._run(["x"])
        self.assertFalse(ok)
        self.assertEqual(out, "access denied")

    def test_utf8_and_gbk_decode(self):
        self.assertEqual(nic._decode("已启用\r\n".encode("utf-8")).strip(), "已启用")
        self.assertEqual(nic._decode("已启用\r\n".encode("gbk")).strip(), "已启用")
        self.assertEqual(nic._decode(None), "")
        self.assertEqual(nic._decode(b""), "")

    def test_subprocess_exception_is_contained(self):
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("wg.exe")):
            ok, out = nic._run(["wg.exe"])
        self.assertFalse(ok)
        self.assertIn("FileNotFoundError", out)

    def test_timeout_is_contained(self):
        with mock.patch.object(subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(["x"], 8)):
            ok, out = nic._run(["x"])
        self.assertFalse(ok)
        self.assertIn("TimeoutExpired", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)

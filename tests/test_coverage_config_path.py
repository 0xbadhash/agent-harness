"""Missing coverage config warning must not print a host absolute path."""
from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_module_coverage  # noqa: E402


class TestMissingCoverageConfigPath(unittest.TestCase):
    def test_warning_uses_repo_relative_path(self) -> None:
        missing = ROOT / "config" / "does_not_exist_coverage_config.json"
        buf = io.StringIO()
        with redirect_stdout(buf):
            cfg = check_module_coverage.load_cfg(missing)
        msg = buf.getvalue()
        self.assertEqual(cfg["default"], 80)
        self.assertIn("config/does_not_exist_coverage_config.json", msg)
        self.assertNotIn("/home/", msg)
        self.assertNotIn(str(ROOT), msg)


if __name__ == "__main__":
    unittest.main()

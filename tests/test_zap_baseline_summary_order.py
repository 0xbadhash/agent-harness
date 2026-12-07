"""zap_baseline.sh must summarize reports before exiting with the ZAP rc."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestZapBaselineSummaryOrder(unittest.TestCase):
    def test_summarize_runs_before_exit_rc(self) -> None:
        text = (ROOT / "scripts" / "zap_baseline.sh").read_text(encoding="utf-8")
        sum_idx = text.index("zap_summarize.py")
        exit_idx = text.rindex('exit "$rc"')
        self.assertGreater(exit_idx, sum_idx)


if __name__ == "__main__":
    unittest.main()

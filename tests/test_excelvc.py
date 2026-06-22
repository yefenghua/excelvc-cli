from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ExcelVCTest(unittest.TestCase):
    def run_cli(self, cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "excelvc.cli", *args],
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={"PYTHONPATH": str(ROOT)},
            check=False,
        )

    def assert_ok(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_init_add_commit_status_log_and_diff_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,name,price\nM001,Copper,10\n", encoding="utf-8")
            (cwd / "other.csv").write_text("sku,name,price\nM002,Iron,8\n", encoding="utf-8")

            result = self.run_cli(cwd, "init")
            self.assert_ok(result)
            self.assertTrue((cwd / ".excelvc" / "HEAD").exists())

            result = self.run_cli(cwd, "init")
            self.assert_ok(result)
            self.assertIn("already exists", result.stdout)

            result = self.run_cli(cwd, "add", "items.csv", "other.csv")
            self.assert_ok(result)
            self.assertIn("added: items.csv", result.stdout)

            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("new file: items.csv", result.stdout)

            result = self.run_cli(cwd, "commit", "-m", "initial")
            self.assert_ok(result)
            self.assertIn("initial", result.stdout)

            (cwd / "items.csv").write_text("sku,name,price\nM001,Copper,12\n", encoding="utf-8")
            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("modified: items.csv", result.stdout)

            result = self.run_cli(cwd, "diff")
            self.assert_ok(result)
            self.assertIn("- row 2 col 3", result.stdout)
            self.assertIn("+ row 2 col 3", result.stdout)
            self.assertNotIn("other.csv", result.stdout)

            result = self.run_cli(cwd, "diff", "--", "items.csv")
            self.assert_ok(result)
            self.assertIn("diff --excelvc a/items.csv b/items.csv", result.stdout)

            self.assert_ok(self.run_cli(cwd, "add", "items.csv"))
            result = self.run_cli(cwd, "diff", "--cached")
            self.assert_ok(result)
            self.assertIn("- row 2 col 3", result.stdout)
            self.assertIn("+ row 2 col 3", result.stdout)

            result = self.run_cli(cwd, "log", "--oneline")
            self.assert_ok(result)
            self.assertIn("initial", result.stdout)

            result = self.run_cli(cwd, "reflog")
            self.assert_ok(result)
            self.assertIn("commit: initial", result.stdout)

    def test_diff_supports_parent_revision_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v1"))

            (cwd / "items.csv").write_text("sku,price\nM001,12\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v2"))

            result = self.run_cli(cwd, "diff", "HEAD~1", "HEAD")
            self.assert_ok(result)
            self.assertIn("- row 2 col 2", result.stdout)
            self.assertIn("+ row 2 col 2", result.stdout)

    def test_deleted_file_can_be_staged_and_committed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            file_path = cwd / "old.csv"
            file_path.write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "old.csv"))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "track old"))

            file_path.unlink()
            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("Changes not staged for commit:", result.stdout)
            self.assertIn("deleted: old.csv", result.stdout)

            self.assert_ok(self.run_cli(cwd, "add", "old.csv"))
            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("Changes to be committed:", result.stdout)
            self.assertIn("deleted: old.csv", result.stdout)

            self.assert_ok(self.run_cli(cwd, "commit", "-m", "remove old"))
            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("working tree clean", result.stdout)

    def test_reset_hard_restores_committed_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v1"))
            commit_id = (cwd / ".excelvc" / "refs" / "heads" / "main").read_text(encoding="utf-8").strip()

            (cwd / "items.csv").write_text("sku,price\nM001,99\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "reset", "--hard", commit_id, "--yes"))
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,10\n")

    def test_xlsx_snapshot_records_formula(self) -> None:
        try:
            from openpyxl import Workbook
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"openpyxl unavailable: {exc}")

        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "报价表"
            sheet["A1"] = "qty"
            sheet["B1"] = "total"
            sheet["A2"] = 2
            sheet["B2"] = "=A2*5"
            workbook.save(cwd / "quote.xlsx")

            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "quote.xlsx"))
            index = json.loads((cwd / ".excelvc" / "index.json").read_text(encoding="utf-8"))
            snapshot_id = index["entries"]["quote.xlsx"]["snapshot_id"].split(":", 1)[1]
            snapshot = json.loads(
                (cwd / ".excelvc" / "objects" / "snapshots" / f"{snapshot_id}.json").read_text(
                    encoding="utf-8"
                )
            )
            cells = {
                cell["address"]: cell
                for cell in snapshot["sheets"][0]["cells"]
            }
            self.assertEqual(cells["B2"]["formula"], "=A2*5")
            self.assertIsNone(cells["B2"]["value"])


if __name__ == "__main__":
    unittest.main()

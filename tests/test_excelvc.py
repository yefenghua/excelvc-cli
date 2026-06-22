from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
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

    def test_local_git_like_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "config", "set", "user.name", "tester"))
            result = self.run_cli(cwd, "config", "get", "user.name")
            self.assert_ok(result)
            self.assertIn("tester", result.stdout)

            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "base"))
            result = self.run_cli(cwd, "ls-files")
            self.assert_ok(result)
            self.assertIn("items.csv", result.stdout)

            result = self.run_cli(cwd, "branch", "feature")
            self.assert_ok(result)
            self.assertIn("Created branch feature", result.stdout)
            result = self.run_cli(cwd, "switch", "feature")
            self.assert_ok(result)
            self.assertIn("Switched to branch feature", result.stdout)
            (cwd / "items.csv").write_text("sku,price\nM001,12\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "feature price"))

            result = self.run_cli(cwd, "tag", "v-feature")
            self.assert_ok(result)
            self.assertIn("Created tag v-feature", result.stdout)
            result = self.run_cli(cwd, "show", "v-feature")
            self.assert_ok(result)
            self.assertIn("feature price", result.stdout)
            self.assertIn("items.csv", result.stdout)

            result = self.run_cli(cwd, "grep", "12")
            self.assert_ok(result)
            self.assertIn("items.csv:row 2 col 2:12", result.stdout)

            archive_path = cwd / "snapshot.zip"
            result = self.run_cli(cwd, "archive", "HEAD", "--output", str(archive_path))
            self.assert_ok(result)
            with zipfile.ZipFile(archive_path) as archive:
                self.assertEqual(archive.read("items.csv").decode("utf-8"), "sku,price\nM001,12\n")

            self.assert_ok(self.run_cli(cwd, "switch", "main"))
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,10\n")
            result = self.run_cli(cwd, "checkout", "feature")
            self.assert_ok(result)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,12\n")

            (cwd / "items.csv").write_text("sku,price\nM001,77\n", encoding="utf-8")
            result = self.run_cli(cwd, "restore", "items.csv")
            self.assert_ok(result)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,12\n")
            (cwd / "items.csv").write_text("sku,price\nM001,88\n", encoding="utf-8")
            result = self.run_cli(cwd, "checkout", "--", "items.csv")
            self.assert_ok(result)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,12\n")

            self.assert_ok(self.run_cli(cwd, "mv", "items.csv", "renamed.csv"))
            self.assertTrue((cwd / "renamed.csv").exists())
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "rename file"))

            result = self.run_cli(cwd, "rm", "renamed.csv")
            self.assert_ok(result)
            self.assertFalse((cwd / "renamed.csv").exists())
            self.assert_ok(self.run_cli(cwd, "restore", "--staged", "renamed.csv"))

            (cwd / "scratch.csv").write_text("tmp\n1\n", encoding="utf-8")
            result = self.run_cli(cwd, "clean", "-n")
            self.assert_ok(result)
            self.assertIn("would remove: scratch.csv", result.stdout)
            self.assertTrue((cwd / "scratch.csv").exists())
            result = self.run_cli(cwd, "clean", "-f")
            self.assert_ok(result)
            self.assertFalse((cwd / "scratch.csv").exists())

            self.assert_ok(self.run_cli(cwd, "tag", "-d", "v-feature"))
            self.assert_ok(self.run_cli(cwd, "branch", "-d", "main"))

    def test_reset_soft_and_mixed_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v1"))
            first = (cwd / ".excelvc" / "refs" / "heads" / "main").read_text(encoding="utf-8").strip()

            (cwd / "items.csv").write_text("sku,price\nM001,12\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v2"))

            self.assert_ok(self.run_cli(cwd, "reset", "--soft", first))
            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("Changes to be committed:", result.stdout)

            self.assert_ok(self.run_cli(cwd, "reset", "--mixed", first))
            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertIn("Changes not staged for commit:", result.stdout)

    def test_stash_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "base"))

            (cwd / "items.csv").write_text("sku,price\nM001,99\n", encoding="utf-8")
            (cwd / "scratch.csv").write_text("tmp\n1\n", encoding="utf-8")
            result = self.run_cli(cwd, "stash", "-m", "work")
            self.assert_ok(result)
            self.assertIn("work", result.stdout)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,10\n")
            self.assertFalse((cwd / "scratch.csv").exists())

            result = self.run_cli(cwd, "stash", "list")
            self.assert_ok(result)
            self.assertIn("stash@{0}: work", result.stdout)
            result = self.run_cli(cwd, "stash", "apply")
            self.assert_ok(result)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,99\n")
            self.assert_ok(self.run_cli(cwd, "restore", "items.csv"))
            (cwd / "scratch.csv").unlink()
            result = self.run_cli(cwd, "stash", "pop")
            self.assert_ok(result)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,99\n")
            self.assertTrue((cwd / "scratch.csv").exists())
            result = self.run_cli(cwd, "stash", "list")
            self.assert_ok(result)
            self.assertNotIn("stash@{0}", result.stdout)

            (cwd / "items.csv").write_text("sku,price\nM001,42\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "stash", "-m", "drop me"))
            result = self.run_cli(cwd, "stash", "drop")
            self.assert_ok(result)
            self.assertIn("Dropped stash", result.stdout)

    def test_checkout_commit_detaches_head(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v1"))
            first = (cwd / ".excelvc" / "refs" / "heads" / "main").read_text(encoding="utf-8").strip()

            (cwd / "items.csv").write_text("sku,price\nM001,12\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "v2"))

            result = self.run_cli(cwd, "checkout", first)
            self.assert_ok(result)
            self.assertEqual((cwd / ".excelvc" / "HEAD").read_text(encoding="utf-8").strip(), first)
            self.assertEqual((cwd / "items.csv").read_text(encoding="utf-8"), "sku,price\nM001,10\n")

    def test_excelvcignore_filters_scan_based_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / ".excelvcignore").write_text("ignored.csv\nscratch-*.csv\n", encoding="utf-8")
            (cwd / "items.csv").write_text("sku,price\nM001,10\n", encoding="utf-8")
            (cwd / "ignored.csv").write_text("ignore\n1\n", encoding="utf-8")
            (cwd / "scratch-temp.csv").write_text("tmp\n1\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            result = self.run_cli(cwd, "add", ".")
            self.assert_ok(result)
            self.assertIn("added: items.csv", result.stdout)
            self.assertNotIn("ignored.csv", result.stdout)
            self.assertNotIn("scratch-temp.csv", result.stdout)

            result = self.run_cli(cwd, "status")
            self.assert_ok(result)
            self.assertNotIn("ignored.csv", result.stdout)
            self.assertNotIn("scratch-temp.csv", result.stdout)

            result = self.run_cli(cwd, "clean", "-n")
            self.assert_ok(result)
            self.assertNotIn("ignored.csv", result.stdout)
            self.assertNotIn("scratch-temp.csv", result.stdout)

    def test_table_mode_diff_uses_configured_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "items.csv").write_text(
                "sku,name,price\nM001,Copper,10\nM002,Iron,8\n",
                encoding="utf-8",
            )
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "config", "table-key", "items.csv", "__csv__", "sku"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "base"))

            (cwd / "items.csv").write_text(
                "sku,name,price\nM001,Copper,12\nM003,Tape,2\n",
                encoding="utf-8",
            )
            result = self.run_cli(cwd, "diff", "--mode", "table")
            self.assert_ok(result)
            self.assertIn("[CSV: items.csv key=sku]", result.stdout)
            self.assertIn("~ M001", result.stdout)
            self.assertIn("- price: 10", result.stdout)
            self.assertIn("+ price: 12", result.stdout)
            self.assertIn("- M002", result.stdout)
            self.assertIn("+ M003", result.stdout)

    def test_cherry_pick_revert_merge_and_rebase(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "base.csv").write_text("name,value\nbase,1\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "base"))

            self.assert_ok(self.run_cli(cwd, "switch", "-c", "feature"))
            (cwd / "feature.csv").write_text("name,value\nfeature,2\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "feature add"))
            feature_commit = (cwd / ".excelvc" / "refs" / "heads" / "feature").read_text(encoding="utf-8").strip()

            self.assert_ok(self.run_cli(cwd, "switch", "main"))
            result = self.run_cli(cwd, "cherry-pick", feature_commit)
            self.assert_ok(result)
            self.assertTrue((cwd / "feature.csv").exists())
            result = self.run_cli(cwd, "revert", "HEAD")
            self.assert_ok(result)
            self.assertFalse((cwd / "feature.csv").exists())

        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "base.csv").write_text("name,value\nbase,1\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "init"))
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "base"))

            self.assert_ok(self.run_cli(cwd, "switch", "-c", "feature"))
            (cwd / "feature.csv").write_text("name,value\nfeature,2\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "feature add"))

            self.assert_ok(self.run_cli(cwd, "switch", "main"))
            (cwd / "main.csv").write_text("name,value\nmain,3\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "main add"))
            result = self.run_cli(cwd, "merge", "feature")
            self.assert_ok(result)
            self.assertTrue((cwd / "feature.csv").exists())
            self.assertTrue((cwd / "main.csv").exists())

            self.assert_ok(self.run_cli(cwd, "switch", "-c", "topic"))
            (cwd / "topic.csv").write_text("name,value\ntopic,4\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "topic add"))

            self.assert_ok(self.run_cli(cwd, "switch", "main"))
            (cwd / "later.csv").write_text("name,value\nlater,5\n", encoding="utf-8")
            self.assert_ok(self.run_cli(cwd, "add", "."))
            self.assert_ok(self.run_cli(cwd, "commit", "-m", "later main"))

            self.assert_ok(self.run_cli(cwd, "switch", "topic"))
            result = self.run_cli(cwd, "rebase", "main")
            self.assert_ok(result)
            self.assertTrue((cwd / "later.csv").exists())
            self.assertTrue((cwd / "topic.csv").exists())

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

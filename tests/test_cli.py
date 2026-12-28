"""CLI contract: subcommands, exit codes 0/1/2, report files,
aliasing refusal, codes listing, budgets fail-closed, read-only
proof, and determinism."""
import hashlib
import json
import os
import shutil
import tempfile
import unittest

import util
from util import run_cli, write_tmp

ROOT = util.ROOT


class TestSubcommands(unittest.TestCase):
    def test_version(self):
        rc, out, _ = run_cli("--version")
        self.assertEqual(rc, 0)
        self.assertIn("tomlproof", out)

    def test_codes_lists_all_26(self):
        rc, out, _ = run_cli("codes")
        self.assertEqual(rc, 0)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 26)
        self.assertIn("TP-001 duplicate-key", out)
        self.assertIn("TP-026 mixed-type-array", out)

    def test_no_subcommand_is_usage_error(self):
        rc, _, err = run_cli()
        self.assertEqual(rc, 2)

    def test_missing_file_is_usage_error(self):
        rc, _, err = run_cli("audit", "/nonexistent/x.toml")
        self.assertEqual(rc, 2)
        self.assertIn("no such file", err)


class TestExitCodes(unittest.TestCase):
    def test_clean_exit_0(self):
        path = write_tmp("a = 1\n")
        self.addCleanup(os.unlink, path)
        rc, out, _ = run_cli("audit", path)
        self.assertEqual(rc, 0)
        self.assertIn("CLEAN", out)

    def test_broken_exit_1(self):
        path = write_tmp("a = 01\n")
        self.addCleanup(os.unlink, path)
        rc, out, _ = run_cli("audit", path)
        self.assertEqual(rc, 1)
        self.assertIn("BROKEN", out)

    def test_caution_exit_1(self):
        path = write_tmp('a = [1, "x"]\n')
        self.addCleanup(os.unlink, path)
        rc, out, _ = run_cli("audit", path)
        self.assertEqual(rc, 1)
        self.assertIn("CAUTION", out)

    def test_quiet_suppresses_summary(self):
        path = write_tmp("a = 1\n")
        self.addCleanup(os.unlink, path)
        rc, out, _ = run_cli("audit", path, "--quiet")
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")


class TestReports(unittest.TestCase):
    def test_md_and_json_written(self):
        path = write_tmp("a = 01\n")
        self.addCleanup(os.unlink, path)
        md = path + ".md"
        js = path + ".json"
        self.addCleanup(os.unlink, md)
        self.addCleanup(os.unlink, js)
        rc, _, _ = run_cli("audit", path, "--report-md", md,
                           "--report-json", js)
        self.assertEqual(rc, 1)
        with open(md, encoding="utf-8") as fh:
            md_text = fh.read()
        self.assertIn("# tomlproof report", md_text)
        self.assertIn("TP-007", md_text)
        with open(js, encoding="utf-8") as fh:
            rep = json.load(fh)
        self.assertEqual(rep["verdict"], "BROKEN")
        self.assertEqual(rep["finding_count"], 1)

    def test_report_aliases_input_refused(self):
        path = write_tmp("a = 1\n")
        self.addCleanup(os.unlink, path)
        before = open(path, encoding="utf-8").read()
        rc, _, err = run_cli("audit", path, "--report-md", path)
        self.assertEqual(rc, 2)
        self.assertIn("aliases", err)
        after = open(path, encoding="utf-8").read()
        self.assertEqual(before, after)

    def test_reports_written_atomically_no_temp_residue(self):
        # atomic writes leave no .tomlproof-* residue in the directory
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir)
        src = write_tmp("a = 01\n")
        self.addCleanup(os.unlink, src)
        md = os.path.join(tmpdir, "r.md")
        run_cli("audit", src, "--report-md", md)
        self.assertEqual(os.listdir(tmpdir), ["r.md"])


class TestBudgets(unittest.TestCase):
    def test_oversize_file_refused(self):
        big = write_tmp("a = 1\n" * 2 + "# " + "x" * (5 * 1024 * 1024))
        self.addCleanup(os.unlink, big)
        rc, _, err = run_cli("audit", big)
        self.assertEqual(rc, 2)
        self.assertIn("refusing", err)

    def test_long_line_refused(self):
        path = write_tmp("a = 1 # " + "x" * 17000 + "\n")
        self.addCleanup(os.unlink, path)
        rc, _, err = run_cli("audit", path)
        self.assertEqual(rc, 2)
        self.assertIn("line", err)

    def test_depth_bomb_fail_closed(self):
        path = write_tmp("a = " + "[" * 200 + "]" * 200 + "\n")
        self.addCleanup(os.unlink, path)
        rc, out, _ = run_cli("audit", path)
        # depth budget is a finding-level refusal, never a hang
        self.assertIn(rc, (1, 2))

    def test_too_many_lines_refused(self):
        path = write_tmp("x\n" * 100001)
        self.addCleanup(os.unlink, path)
        rc, _, err = run_cli("audit", path)
        self.assertEqual(rc, 2)


class TestReadOnlyProof(unittest.TestCase):
    def test_input_untouched_by_audit(self):
        text = 'a = 1\nb = [1, "x"]\nc = "ghp_AAAA1234BBBB5678CCCC9012DDDD3456"\n'  # foundry:ignore
        path = write_tmp(text)
        self.addCleanup(os.unlink, path)
        before = hashlib.sha256(
            open(path, "rb").read()).hexdigest()
        run_cli("audit", path)
        after = hashlib.sha256(
            open(path, "rb").read()).hexdigest()
        self.assertEqual(before, after)

    def test_input_untouched_when_refused(self):
        path = write_tmp("a = 1\r b = 2\n")
        self.addCleanup(os.unlink, path)
        before = open(path, "rb").read()
        run_cli("audit", path)
        after = open(path, "rb").read()
        self.assertEqual(before, after)


class TestDeterminism(unittest.TestCase):
    def _two_reports(self, text):
        path = write_tmp(text)
        self.addCleanup(os.unlink, path)
        out1 = out2 = None
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir)
        m1 = os.path.join(tmpdir, "1.md")
        m2 = os.path.join(tmpdir, "2.md")
        run_cli("audit", path, "--report-md", m1)
        run_cli("audit", path, "--report-md", m2)
        with open(m1, encoding="utf-8") as fh:
            out1 = fh.read()
        with open(m2, encoding="utf-8") as fh:
            out2 = fh.read()
        return out1, out2

    def test_broken_reports_byte_identical(self):
        a, b = self._two_reports("a = 01\nb = True\nc = .5\n")
        self.assertEqual(a, b)

    def test_caution_reports_byte_identical(self):
        a, b = self._two_reports('a = [1, "x"]\nb = 2026-01-01T00:00:00\n')
        self.assertEqual(a, b)

    def test_no_timestamps_in_reports(self):
        a, _ = self._two_reports("a = 1\n")
        self.assertNotIn("2026-", a.replace("1979-", ""))


class TestStdinSafety(unittest.TestCase):
    def test_directory_input_refused(self):
        rc, _, err = run_cli("audit", ROOT)
        self.assertEqual(rc, 2)

    def test_bom_only_at_start_is_tolerated(self):
        path = write_tmp("\ufeffa = 1\n")
        self.addCleanup(os.unlink, path)
        rc, _, _ = run_cli("audit", path)
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()

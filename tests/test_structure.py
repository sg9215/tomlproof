"""TP-021..TP-023: structure family - the TOML 1.1 constructs that
break 1.0 parsers, generic syntax garbage, and encoding refusal."""
import unittest

from util import codes, verdict


class TestInlineTable10(unittest.TestCase):
    def test_tp021_newline_inside(self):
        self.assertIn("TP-021", codes("t = {\n a = 1\n}\n"))

    def test_tp021_trailing_comma(self):
        self.assertIn("TP-021", codes("t = {a = 1,}\n"))

    def test_tp021_newline_and_trailing(self):
        self.assertIn("TP-021", codes("t = {\n a = 1,\n}\n"))

    def test_tp021_empty_inline_legal(self):
        self.assertEqual([], codes("t = {}\n"))

    def test_tp021_flat_inline_legal(self):
        self.assertEqual([], codes("t = {a = 1, b = 2}\n"))

    def test_tp021_nested_inline_legal(self):
        self.assertEqual([], codes("t = {a = {b = 1}}\n"))

    def test_tp021_array_inside_may_span_lines(self):
        self.assertEqual([], codes("t = {a = [1,\n 2]}\n"))

    def test_tp021_detail_mentions_1_1(self):
        from util import audit
        _, rep = audit("t = {a = 1,}\n")
        det = [f for f in rep["findings"]
               if f["code"] == "TP-021"][0]["detail"]
        self.assertIn("1.1", det)


class TestSyntaxError(unittest.TestCase):
    def test_tp022_missing_equals(self):
        self.assertIn("TP-022", codes("a 1\n"))

    def test_tp022_missing_value(self):
        self.assertIn("TP-022", codes("a =\n"))

    def test_tp022_stray_after_value(self):
        self.assertIn("TP-022", codes("a = 1 2\n"))

    def test_tp022_unclosed_array(self):
        self.assertIn("TP-022", codes("a = [1, 2\n"))

    def test_tp022_unclosed_inline(self):
        self.assertIn("TP-022", codes("a = {b = 1\n"))

    def test_tp022_double_comma_inline(self):
        self.assertIn("TP-022", codes("a = {b = 1,, c = 2}\n"))

    def test_tp022_missing_header_bracket(self):
        self.assertIn("TP-022", codes("[a\n"))

    def test_tp022_double_comma_array(self):
        self.assertIn("TP-022", codes("a = [1,, 2]\n"))

    def test_tp022_radix_no_digits(self):
        self.assertIn("TP-022", codes("a = 0x\n"))

    def test_tp022_radix_wrong_digits(self):
        self.assertIn("TP-022", codes("a = 0o8\n"))

    def test_tp022_invalid_value_word(self):
        self.assertIn("TP-022", codes("a = tru\n"))

    def test_tp022_stray_bracket(self):
        self.assertIn("TP-022", codes("]\n"))

    def test_tp022_legal_multi_line_array(self):
        self.assertEqual([], codes(
            "a = [\n 1,\n 2, # comment\n 3,\n]\n"))

    def test_tp022_trailing_comma_array_legal(self):
        self.assertEqual([], codes("a = [1, 2, 3,]\n"))


class TestEncodingRefused(unittest.TestCase):
    def test_tp023_lone_cr(self):
        self.assertIn("TP-023", codes("a = 1\rb = 2\n"))

    def test_tp023_lone_cr_is_refuse(self):
        self.assertEqual(verdict("a = 1\rb\n"), "REFUSE")

    def test_tp023_crlf_is_fine(self):
        self.assertEqual([], codes("a = 1\r\nb = 2\r\n"))

    def test_tp023_bom_midfile(self):
        # U+FEFF mid-file is not whitespace and not a legal token
        self.assertNotEqual([], codes("a = 1\n\ufeffb = 2\n"))


class TestRecovery(unittest.TestCase):
    def test_multiple_errors_reported_not_just_first(self):
        from util import audit
        text = "a = 01\nb = True\nc = .5\n"
        _, rep = audit(text)
        codes_seen = {f["code"] for f in rep["findings"]}
        self.assertEqual(codes_seen, {"TP-007", "TP-012", "TP-010"})

    def test_recovery_continues_after_string_error(self):
        from util import audit
        _, rep = audit('a = "x\\q"\nb = 1\n')
        # the bad escape is reported AND b still materializes
        keys = {e["key"] for e in rep["loads_as"]}
        self.assertIn("b", keys)

    def test_findings_have_line_and_col(self):
        from util import audit
        _, rep = audit("a = 1\nb = 01\n")
        f = rep["findings"][0]
        self.assertEqual(f["line"], 2)
        self.assertGreaterEqual(f["col"], 1)

    def test_findings_carry_evidence(self):
        from util import audit
        _, rep = audit("b = 01\n")
        f = rep["findings"][0]
        self.assertIn("01", f["evidence"])


if __name__ == "__main__":
    unittest.main()

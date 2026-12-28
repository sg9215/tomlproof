"""TP-016..TP-020: strings family - raw control characters,
unterminated strings, invalid escapes, invalid Unicode escapes, the
line-continuation that swallows whitespace, and the quote-run rule."""
import unittest

from util import codes, verdict, manifest


class TestRawControlChar(unittest.TestCase):
    def test_tp016_raw_control_in_basic(self):
        self.assertIn("TP-016", codes('a = "x\x01y"\n'))

    def test_tp016_del_char_in_basic(self):
        self.assertIn("TP-016", codes('a = "x\x7fy"\n'))

    def test_tp016_raw_control_in_literal(self):
        self.assertIn("TP-016", codes("a = 'x\x01y'\n"))

    def test_tp016_raw_control_in_comment(self):
        self.assertIn("TP-016", codes("a = 1  # \x01\n"))

    def test_tp016_tab_allowed_in_basic(self):
        self.assertEqual([], codes('a = "x\ty"\n'))

    def test_tp016_tab_allowed_in_literal(self):
        self.assertEqual([], codes("a = 'x\ty'\n"))

    def test_tp016_tab_allowed_in_comment(self):
        self.assertEqual([], codes("a = 1  # x\ty\n"))

    def test_tp016_newline_legal_in_multiline(self):
        self.assertEqual([], codes('a = """\nx\n"""\n'))


class TestUnterminatedString(unittest.TestCase):
    def test_tp017_basic(self):
        self.assertIn("TP-017", codes('a = "abc\n'))

    def test_tp017_literal(self):
        self.assertIn("TP-017", codes("a = 'abc\n"))

    def test_tp017_multiline_basic(self):
        self.assertIn("TP-017", codes('a = """abc\n'))

    def test_tp017_multiline_literal(self):
        self.assertIn("TP-017", codes("a = '''abc\n"))

    def test_tp017_quoted_key_never_closes(self):
        self.assertIn("TP-017", codes('"key = 1\n'))

    def test_tp017_ok_normal_strings(self):
        self.assertEqual([], codes('a = "x"\nb = \'y\'\nc = """z"""\n'))


class TestInvalidEscape(unittest.TestCase):
    def test_tp018_unknown_escape(self):
        self.assertIn("TP-018", codes('a = "x\\qy"\n'))

    def test_tp018_hex_escape_never_existed(self):
        self.assertIn("TP-018", codes('a = "\\x41"\n'))

    def test_tp018_e_is_1_1_only(self):
        self.assertIn("TP-018", codes('a = "\\e"\n'))

    def test_tp018_short_unicode_escape(self):
        self.assertIn("TP-018", codes('a = "\\u12"\n'))

    def test_tp018_short_big_unicode_escape(self):
        self.assertIn("TP-018", codes('a = "\\U0001"\n'))

    def test_tp018_all_simple_escapes_legal(self):
        self.assertEqual([], codes(
            'a = "\\b\\t\\n\\f\\r\\"\\\\"\n'))

    def test_tp018_trailing_backslash_at_eof(self):
        self.assertIn("TP-018", codes('a = "x\\'))

    def test_tp018_in_ml_basic(self):
        self.assertIn("TP-018", codes('a = """x\\q"""\n'))


class TestInvalidUnicodeEscape(unittest.TestCase):
    def test_tp019_surrogate(self):
        self.assertIn("TP-019", codes('a = "\\uD800"\n'))

    def test_tp019_surrogate_high(self):
        self.assertIn("TP-019", codes('a = "\\uDFFF"\n'))

    def test_tp019_beyond_plane(self):
        self.assertIn("TP-019", codes('a = "\\U00110000"\n'))

    def test_tp019_max_legal(self):
        self.assertEqual([], codes('a = "\\U0010FFFD"\n'))

    def test_tp019_bmp_legal(self):
        self.assertEqual([], codes('a = "\\u00e9"\n'))

    def test_tp019_emoji_legal(self):
        self.assertEqual([], codes('a = "\\U0001F600"\n'))


class TestLineContinuation(unittest.TestCase):
    def test_tp020_fires(self):
        self.assertIn("TP-020", codes('a = """first \\\n   second"""\n'))

    def test_tp020_is_caution(self):
        self.assertEqual(verdict('a = """x \\\n y"""\n'), "CAUTION")

    def test_tp020_not_a_continuation_when_chars_follow(self):
        # a backslash with content after it is an escape, not a
        # continuation; \q itself is TP-018
        self.assertNotIn("TP-020", codes('a = """x\\q"""\n'))

    def test_tp020_eats_newline_and_indent(self):
        m = manifest('a = """first \\\n   second"""\n')
        self.assertEqual(m[0]["value"], '"first second"')

    def test_tp020_without_continuation_keeps_newline(self):
        m = manifest('a = """first\nsecond"""\n')
        self.assertIn("<U+000A>", m[0]["value"])


class TestQuoteRuns(unittest.TestCase):
    def test_six_quotes_empty(self):
        m = manifest('a = """"""\n')
        self.assertEqual(m[0]["value"], '""')

    def test_seven_quotes_one_content(self):
        m = manifest('a = """""""\n')
        # one quote of content, previewed inside quotes: "\"""
        self.assertEqual(m[0]["value"], '"\""')

    def test_eight_quotes_two_content(self):
        m = manifest('a = """"""""\n')
        # two quotes of content: """"
        self.assertEqual(m[0]["value"], '""""')

    def test_four_unterminated(self):
        self.assertIn("TP-017", codes('a = """"\n'))

    def test_literal_six_quotes_empty(self):
        m = manifest("a = ''''''\n")
        self.assertEqual(m[0]["value"], '""')

    def test_literal_seven_quotes_one(self):
        m = manifest("a = '''''''\n")
        self.assertEqual(m[0]["value"], "\"'\"")

    def test_quotes_inside_ml_content(self):
        m = manifest('a = """he said "hi" ok"""\n')
        self.assertIn("hi", m[0]["value"])

    def test_first_newline_after_opener_trimmed(self):
        m = manifest('a = """\nx"""\n')
        self.assertEqual(m[0]["value"], '"x"')


class TestMultilineForms(unittest.TestCase):
    def test_ml_literal_no_escapes(self):
        m = manifest("a = '''c:\\npath'''\n")
        # literal strings keep the backslash verbatim
        self.assertEqual(m[0]["value"], '"c:\\npath"')

    def test_ml_basic_escapes_work(self):
        m = manifest('a = """\\t"""\n')
        # the \\t escape materializes as a real TAB character
        self.assertIn("\t", m[0]["value"])

    def test_crlf_multiline(self):
        self.assertEqual([], codes('a = """x\r\ny"""\r\n'))

    def test_lone_cr_in_ml(self):
        self.assertIn("TP-016", codes('a = """x\ry"""\n'))


if __name__ == "__main__":
    unittest.main()

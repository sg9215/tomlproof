"""TP-001..TP-006: keys family - duplicates, collisions, redefinitions,
array-of-tables mismatches, illegal bare keys, the empty quoted key."""
import unittest

from util import codes, verdict, manifest


class TestDuplicateKey(unittest.TestCase):
    def test_tp001_fires_on_plain_duplicate(self):
        self.assertIn("TP-001", codes("a = 1\na = 2\n"))

    def test_tp001_fires_in_table(self):
        self.assertIn("TP-001", codes("[t]\nx = 1\nx = 2\n"))

    def test_tp001_fires_in_inline_table(self):
        self.assertIn("TP-001", codes("t = {a = 1, a = 2}\n"))

    def test_tp001_silent_when_distinct(self):
        self.assertEqual([], codes("a = 1\nb = 2\n"))

    def test_tp001_dotted_same_leaf_twice(self):
        self.assertIn("TP-001", codes("a.b = 1\na.b = 2\n"))

    def test_tp001_detail_cites_first_line(self):
        from util import audit
        a, rep = audit("a = 1\na = 2\n")
        det = [f for f in rep["findings"] if f["code"] == "TP-001"][0]
        self.assertIn("line 1", det["detail"])


class TestDottedCollision(unittest.TestCase):
    def test_tp002_path_through_value(self):
        self.assertIn("TP-002", codes("a.b = 1\na.b.c = 2\n"))

    def test_tp002_value_where_table_lives(self):
        # a.b = 1 creates table a; a = 2 tries to give it a scalar
        self.assertIn("TP-002", codes("a.b = 1\na = 2\n"))

    def test_tp002_header_through_value(self):
        self.assertIn("TP-002", codes("a = 1\n[a.b]\nx = 2\n"))

    def test_tp002_root_value_then_table(self):
        self.assertIn("TP-002", codes("a = 1\n[a]\n"))

    def test_tp002_ok_when_separate_branches(self):
        self.assertEqual([], codes("a.b = 1\na.c = 2\n"))


class TestTableRedefinition(unittest.TestCase):
    def test_tp003_same_header_twice(self):
        self.assertIn("TP-003", codes("[a]\n[a]\n"))

    def test_tp003_after_subtable(self):
        self.assertIn("TP-003", codes("[a]\n[a.b]\n[a]\n"))

    def test_tp003_header_after_dotted(self):
        self.assertIn("TP-003", codes("a.b = 1\n[a]\n"))

    def test_tp003_super_after_sub_is_legal(self):
        self.assertEqual([], codes("[x.y.z.w]\nq = 1\n[x]\n"))

    def test_tp003_implicit_promotion_legal(self):
        self.assertEqual([], codes("[a.b]\nx = 1\n[a]\ny = 2\n"))

    def test_tp003_inline_table_cannot_be_extended(self):
        self.assertIn("TP-003", codes("a = {b = 1}\n[a.c]\nx = 2\n"))

    def test_tp003_dotted_cannot_extend_inline(self):
        # dotted keys cannot extend an inline-table value
        self.assertIn("TP-003", codes("a = {b = 1}\na.c = 2\n"))


class TestArrayTableMismatch(unittest.TestCase):
    def test_tp004_plain_then_aot(self):
        self.assertIn("TP-004", codes("[a]\nx = 1\n[[a]]\n"))

    def test_tp004_aot_then_plain(self):
        self.assertIn("TP-004", codes("[[a]]\nx = 1\n[a]\ny = 2\n"))

    def test_tp004_repeated_aot_is_legal(self):
        self.assertEqual([], codes("[[a]]\nx = 1\n[[a]]\nx = 2\n"))

    def test_tp004_aot_children_legal(self):
        self.assertEqual([], codes("[[a]]\n[[a.b]]\nx = 1\n"))

    def test_tp004_aot_subheader_attaches_to_last(self):
        self.assertEqual([], codes(
            "[[fruit]]\nname = 'apple'\n[[fruit]]\nname = 'banana'\n"
            "[fruit.variety]\nname = 'red'\n"))


class TestIllegalBareKey(unittest.TestCase):
    def test_tp005_unicode_bare_key(self):
        self.assertIn("TP-005", codes("këy = 1\n"))

    def test_tp005_colon_in_key(self):
        self.assertIn("TP-005", codes("a:b = 1\n"))

    def test_tp005_leading_digit_underscore_dash_legal(self):
        self.assertEqual([], codes("_a-b2 = 1\n"))

    def test_tp005_empty_table_header(self):
        self.assertIn("TP-005", codes("[]\n"))

    def test_tp005_quoted_key_rescues(self):
        self.assertEqual([], codes('"këy" = 1\n'))

    def test_tp005_literal_quoted_key_rescues(self):
        self.assertEqual([], codes("'a:b' = 1\n"))


class TestEmptyQuotedKey(unittest.TestCase):
    def test_tp006_fires(self):
        self.assertIn("TP-006", codes('"" = "blank"\n'))

    def test_tp006_is_caution_not_broken(self):
        self.assertEqual(verdict('"" = "x"\n'), "CAUTION")

    def test_tp006_in_header(self):
        self.assertIn("TP-006", codes('[""]\nx = 1\n'))

    def test_tp006_manifest_still_lists_it(self):
        m = manifest('"" = "x"\n')
        self.assertEqual(m[0]["key"], "")


class TestKeySemantics(unittest.TestCase):
    def test_quoted_dotted_is_one_key(self):
        m = manifest('"a.b" = 1\n')
        self.assertEqual(m[0]["key"], "a.b")

    def test_dotted_creates_parents(self):
        m = manifest("a.b.c.d = 1\n")
        self.assertEqual(m[0]["key"], "a.b.c.d")

    def test_mixed_quoted_dotted(self):
        self.assertEqual([], codes('a."b.c" = 1\n'))

    def test_keys_are_case_sensitive(self):
        self.assertEqual([], codes("a = 1\nA = 2\n"))

    def test_dotted_relative_to_current_table(self):
        m = manifest("[t]\na.b = 1\n")
        self.assertEqual(m[0]["key"], "t.a.b")


if __name__ == "__main__":
    unittest.main()

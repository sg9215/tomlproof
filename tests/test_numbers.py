"""TP-007..TP-012: numbers family - leading zeros, int64 portability,
underscores, float shapes, special-float casings, truthy refugees."""
import unittest

from util import codes, verdict, manifest


class TestLeadingZero(unittest.TestCase):
    def test_tp007_fires(self):
        self.assertIn("TP-007", codes("a = 01\n"))

    def test_tp007_negative(self):
        self.assertIn("TP-007", codes("a = -007\n"))

    def test_tp007_zero_alone_is_legal(self):
        self.assertEqual([], codes("a = 0\n"))

    def test_tp007_minus_zero_legal(self):
        self.assertEqual([], codes("a = -0\n"))

    def test_tp007_float_integer_part(self):
        self.assertIn("TP-007", codes("a = 01.5\n"))

    def test_tp007_radix_leading_zeros_legal(self):
        self.assertEqual([], codes("a = 0x0000001F\n"))


class TestInt64Portability(unittest.TestCase):
    def test_tp008_fires_beyond_signed_64(self):
        self.assertIn("TP-008", codes("a = 9223372036854775808\n"))

    def test_tp008_hex_beyond_64(self):
        self.assertIn("TP-008", codes("a = 0xFFFFFFFFFFFFFFFF\n"))

    def test_tp008_is_caution_not_broken(self):
        self.assertEqual(verdict("a = 9223372036854775808\n"), "CAUTION")

    def test_tp008_value_still_materializes(self):
        m = manifest("a = 9223372036854775808\n")
        self.assertEqual(m[0]["value"], "9223372036854775808")

    def test_tp008_max_legal(self):
        self.assertEqual([], codes("a = 9223372036854775807\n"))

    def test_tp008_min_legal(self):
        self.assertEqual([], codes("a = -9223372036854775808\n"))


class TestMisplacedUnderscore(unittest.TestCase):
    def test_tp009_double(self):
        self.assertIn("TP-009", codes("a = 1__0\n"))

    def test_tp009_leading(self):
        self.assertIn("TP-009", codes("a = _1\n"))

    def test_tp009_trailing(self):
        self.assertIn("TP-009", codes("a = 1_\n"))

    def test_tp009_radix_prefix_underscore(self):
        self.assertIn("TP-009", codes("a = 0x_1\n"))

    def test_tp009_proper_grouping_legal(self):
        self.assertEqual([], codes("a = 1_000_000\n"))

    def test_tp009_underscore_in_frac_and_exp_legal(self):
        self.assertEqual([], codes("a = 1_0.0_1e1_0\n"))


class TestFloatShape(unittest.TestCase):
    def test_tp010_leading_dot(self):
        self.assertIn("TP-010", codes("a = .5\n"))

    def test_tp010_trailing_dot(self):
        self.assertIn("TP-010", codes("a = 5.\n"))

    def test_tp010_bare_exponent(self):
        self.assertIn("TP-010", codes("a = 5e\n"))

    def test_tp010_sign_on_radix(self):
        self.assertIn("TP-010", codes("a = +0x1F\n"))

    def test_tp010_two_dots(self):
        self.assertIn("TP-010", codes("a = 0.1.5\n"))

    def test_tp010_proper_forms_legal(self):
        self.assertEqual([], codes(
            "a = 0.5\nb = 5.0\nc = 1e3\nd = 1E-3\ne = 6.626e-34\n"
            "f = +0.5\ng = -0.0\nh = 0e0\ni = 1e+2\n"))


class TestSpecialFloatCasing(unittest.TestCase):
    def test_tp011_inf(self):
        self.assertIn("TP-011", codes("a = Inf\n"))

    def test_tp011_plus_inf(self):
        self.assertIn("TP-011", codes("a = +Inf\n"))

    def test_tp011_nan(self):
        self.assertIn("TP-011", codes("a = NaN\n"))

    def test_tp011_infinity(self):
        self.assertIn("TP-011", codes("a = Infinity\n"))

    def test_tp011_lowercase_with_sign_legal(self):
        self.assertEqual([], codes("a = +inf\nb = -inf\nc = nan\n"))

    def test_tp011_bare_lowercase_legal(self):
        self.assertEqual([], codes("a = inf\n"))


class TestTruthyRefugee(unittest.TestCase):
    def test_tp012_true_casing(self):
        self.assertIn("TP-012", codes("a = True\n"))

    def test_tp012_yes(self):
        self.assertIn("TP-012", codes("a = yes\n"))

    def test_tp012_on(self):
        self.assertIn("TP-012", codes("a = on\n"))

    def test_tp012_off(self):
        self.assertIn("TP-012", codes("a = OFF\n"))

    def test_tp012_no(self):
        self.assertIn("TP-012", codes("a = no\n"))

    def test_tp012_null_and_nil(self):
        self.assertIn("TP-012", codes("a = null\n"))

    def test_tp012_lowercase_booleans_legal(self):
        self.assertEqual([], codes("a = true\nb = false\n"))

    def test_tp012_quoted_words_are_strings(self):
        m = manifest('a = "True"\n')
        self.assertEqual(m[0]["type"], "string")


class TestManifestNumbers(unittest.TestCase):
    def test_hex_loads_as_decimal(self):
        m = manifest("a = 0x1F\n")
        self.assertEqual(m[0]["value"], "31")

    def test_octal(self):
        m = manifest("a = 0o755\n")
        self.assertEqual(m[0]["value"], "493")

    def test_binary(self):
        m = manifest("a = 0b1010\n")
        self.assertEqual(m[0]["value"], "10")

    def test_underscore_grouping(self):
        m = manifest("a = 1_000\n")
        self.assertEqual(m[0]["value"], "1000")

    def test_exponent_is_float(self):
        m = manifest("a = 1e2\n")
        self.assertEqual(m[0]["type"], "float")
        self.assertEqual(m[0]["value"], "100.0")

    def test_float_precision_loss_visible(self):
        m = manifest("a = 3.10\n")
        self.assertEqual(m[0]["value"], "3.1")


if __name__ == "__main__":
    unittest.main()

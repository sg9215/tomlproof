"""TP-013..TP-015: datetime family - shapes, calendar ranges, and the
naive-datetime reveal (plus the legal-but-surprising separators)."""
import unittest

from util import codes, verdict, manifest


class TestDatetimeMalformed(unittest.TestCase):
    def test_tp013_seconds_required_in_1_0(self):
        self.assertIn("TP-013", codes("t = 07:32\n"))

    def test_tp013_datetime_without_seconds(self):
        self.assertIn("TP-013", codes("dt = 1979-05-27T07:32\n"))

    def test_tp013_two_digit_year(self):
        # 79 parses as an integer; the rest becomes stray content
        self.assertIn("TP-022", codes("d = 79-05-27\n"))

    def test_tp013_one_digit_hour(self):
        self.assertIn("TP-022", codes("t = 7:32:00\n"))

    def test_tp013_offset_on_local_time(self):
        self.assertIn("TP-013", codes("t = 07:32:00Z\n"))

    def test_tp013_empty_frac(self):
        self.assertIn("TP-013", codes("t = 07:32:00.\n"))

    def test_tp013_bad_offset_shape(self):
        self.assertIn("TP-013", codes("dt = 1979-05-27T07:32:00+070\n"))

    def test_tp013_separator_without_time(self):
        self.assertIn("TP-013", codes("dt = 1979-05-27T\n"))


class TestDatetimeOutOfRange(unittest.TestCase):
    def test_tp014_month_13(self):
        self.assertIn("TP-014", codes("d = 1979-13-27\n"))

    def test_tp014_feb_30(self):
        self.assertIn("TP-014", codes("d = 1979-02-30\n"))

    def test_tp014_hour_24(self):
        self.assertIn("TP-014", codes("t = 24:00:00\n"))

    def test_tp014_minute_60(self):
        self.assertIn("TP-014", codes("t = 07:60:00\n"))

    def test_tp014_offset_hours_25(self):
        self.assertIn("TP-014", codes("dt = 1979-05-27T07:32:00+25:00\n"))

    def test_tp014_year_zero(self):
        self.assertIn("TP-014", codes("d = 0000-01-01\n"))

    def test_tp014_in_datetime_context_too(self):
        self.assertIn("TP-014", codes("dt = 2026-13-01T10:00:00Z\n"))

    def test_tp014_real_leap_day_legal(self):
        self.assertEqual([], codes("d = 2024-02-29\n"))


class TestNaiveDatetime(unittest.TestCase):
    def test_tp015_fires_without_offset(self):
        self.assertIn("TP-015", codes("dt = 1979-05-27T07:32:00\n"))

    def test_tp015_space_separator_also_naive(self):
        self.assertIn("TP-015", codes("dt = 1979-05-27 07:32:00\n"))

    def test_tp015_is_caution(self):
        self.assertEqual(verdict("dt = 1979-05-27T07:32:00\n"), "CAUTION")

    def test_tp015_no_finding_with_offset(self):
        self.assertEqual([], codes("dt = 1979-05-27T07:32:00Z\n"))

    def test_tp015_manifest_shows_naive(self):
        m = manifest("dt = 1979-05-27T07:32:00\n")
        self.assertIn("naive", m[0]["value"])

    def test_tp015_manifest_shows_date_and_time(self):
        m = manifest("dt = 1979-05-27 07:32:00\n")
        self.assertIn("1979-05-27T07:32:00", m[0]["value"])


class TestLegalShapes(unittest.TestCase):
    def test_all_four_shapes(self):
        # the local date-time line is a TP-015 reveal; the rest clean
        self.assertEqual(["TP-015"], codes(
            "o = 1979-05-27T07:32:00Z\n"
            "l = 1979-05-27T07:32:00\n"
            "d = 1979-05-27\n"
            "t = 07:32:00\n"))

    def test_space_is_a_legal_t(self):
        self.assertEqual([], codes("dt = 1979-05-27 07:32:00Z\n"))

    def test_lowercase_t_and_z(self):
        self.assertEqual([], codes("dt = 1979-05-27t07:32:00z\n"))

    def test_signed_offsets(self):
        self.assertEqual([], codes(
            "a = 1979-05-27T07:32:00-07:00\n"
            "b = 1979-05-27T07:32:00+07:00\n"))

    def test_fractional_everything(self):
        self.assertEqual([], codes(
            "a = 07:32:00.5\nb = 1979-05-27T07:32:00.999999-07:00\n"))

    def test_datetime_with_micro_seconds(self):
        self.assertEqual([], codes("dt = 1979-05-27T00:32:00.999999-07:00\n"))

    def test_manifest_offset_datetime(self):
        m = manifest("dt = 1979-05-27T07:32:00Z\n")
        self.assertEqual(m[0]["type"], "offset-datetime")

    def test_manifest_local_date(self):
        m = manifest("d = 1979-05-27\n")
        self.assertEqual(m[0]["type"], "local-date")


if __name__ == "__main__":
    unittest.main()

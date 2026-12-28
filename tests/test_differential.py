"""Differential testing against Python's tomllib (TOML 1.0 reference,
available 3.11+; these tests SKIP on 3.10).

The contract under test:
  - every text tomllib PARSES must leave tomlproof with no
    broken-class findings (CLEAN or CAUTION from soft findings only);
  - every text tomllib REJECTS must leave tomlproof with at least one
    broken-class finding.

Documented divergences (tomllib's implementation vs our spec reading,
asserted explicitly, never hidden):
  - leap second 23:59:60 - the TOML 1.0 ABNF allows second 60 for leap
    seconds, but tomllib wraps datetime and rejects it; we accept and
    materialize 23:59:59.
  - integers beyond signed 64-bit: Python is arbitrary precision and
    loads them losslessly (spec-legal); we flag TP-008 as a
    portability CAUTION, not broken.
"""
import os
import sys
import unittest

import util
from util import audit

try:
    import tomllib
    HAVE_TOMLLIB = True
except ImportError:                                     # pragma: no cover
    HAVE_TOMLLIB = False

SKIP_REASON = "tomllib requires Python 3.11+"


def tomllib_rejects(text):
    try:
        tomllib.loads(text)
        return False
    except Exception:
        return True


BROKEN_CLASS = "broken"


def has_broken(rep):
    import tomlproof as tp
    return any(tp.CODES[f["code"]][2] in (BROKEN_CLASS, "refuse")
               for f in rep["findings"])


@unittest.skipUnless(HAVE_TOMLLIB, SKIP_REASON)
class TestValidCorpus(unittest.TestCase):
    """Texts that tomllib parses: no broken-class findings from us."""

    VALID = [
        # numbers
        'a = 0\nb = 1\nc = -1\nd = +1\ne = 1_000\nf = 0x1F\ng = 0o755\nh = 0b101\ni = 1.0\nj = 1e2\nk = +0.5\nl = -0.0\nm = 1E-3\nn = 6.626e-34\no = inf\np = -inf\nq = nan\nr = +inf\ns = 1e+2\nt = 0e0\nu = 1_0.0_1e1_0\nv = 0x0000001F\n',
        # dates and times
        'o1 = 1979-05-27T07:32:00Z\no2 = 1979-05-27T07:32:00-07:00\no3 = 1979-05-27T07:32:00.999999-07:00\no4 = 1979-05-27 07:32:00Z\nl1 = 1979-05-27T07:32:00\nl2 = 1979-05-27 07:32:00\nd1 = 1979-05-27\nt1 = 07:32:00\nt2 = 07:32:00.5\nt3 = 00:00:00.000001\nz1 = 1979-05-27t07:32:00z\n',
        # strings
        's1 = "a\\tb"\ns2 = \'lit\\\\eral\'\ns3 = "é❤"\ns4 = "\\u00e9"\ns5 = "\\U0001F600"\nml1 = """\nline1\nline2"""\nml2 = \'\'\'\nraw\\nhere\'\'\'\nq6 = """"""\nq7 = """""""\nq8 = """"""""\nml3 = """a""""\nml4 = """x"" y"""\n',
        # arrays and inline tables
        'a1 = [1, 2, 3]\na2 = [ "a", "b",]\na3 = [\n 1,\n 2, # c\n]\na4 = [[1,2],[3]]\na5 = []\na6 = [1, "x", 2.0, true]   # heterogeneous, legal\ni1 = {a = 1, b = "x"}\ni2 = {x = {y = 2}}\ni3 = {}\ni4 = { a = [1,\n2] }\n',
        # tables and dotted keys
        '[a]\nx = 1\n[a.b]\ny = 2\n\n[x.y.z.w]\nq = 1\n[x]\nr = 2\n\n[[fruit]]\nname = "apple"\n[[fruit]]\nname = "banana"\n[fruit.variety]\nname = "red"\n\np.q.r = 1\np.q.s = 2\n"quoted" = 1\n\'lit key\' = 2\n"a.b" = 3\n"" = "empty"\na."b.c" = 4\n',
        # comments and whitespace
        '# comment\na = 1  # trailing comment with tab\there\n\n\nb   =   2\n',
        # empty and edge files
        '', '\n\n', '# only a comment\n', 'a = 1',
    ]

    def test_no_broken_findings_on_valid_corpus(self):
        for text in self.VALID:
            with self.subTest(text=text[:40]):
                _, rep = audit(text)
                self.assertFalse(
                    has_broken(rep),
                    f"false broken on valid TOML: {text[:60]!r} "
                    f"codes={[f['code'] for f in rep['findings']]}")


@unittest.skipUnless(HAVE_TOMLLIB, SKIP_REASON)
class TestInvalidCorpus(unittest.TestCase):
    """Texts tomllib rejects: at least one broken-class finding."""

    INVALID = [
        'a = 01\n', 'a = 1__0\n', 'a = .5\n', 'a = 5.\n', 'a = +0x1F\n',
        'a = 0o8\n', 'a = 0x\n', 'a = Inf\n', 'a = True\n', 'a = yes\n',
        'a = 1\na = 2\n', 'a.b = 1\na.b.c = 2\n', 'a = 1\n[a]\n',
        '[a]\n[a]\n', '[a]\n[a.b]\n[a]\n', '[[a]]\n[a]\n', '[a]\n[[a]]\n',
        'a = {b = 1}\n[a.c]\n', 't = {\n a = 1\n}\n', 't = {a = 1,}\n',
        't = 07:32\n', 'dt = 1979-05-27T07:32\n', 'd = 1979-13-27\n',
        'd = 1979-02-30\n', 't = 24:00:00\n', 't = 07:60:00\n',
        'dt = 1979-05-27T07:32:00+25:00\n', 'a = "x\\q"\n',
        'a = "\\uD800"\n', 'a = "\\U00110000"\n', 'a = "x\x01"\n',
        'a = "abc\n', 'a 1\n', 'a =\n', 'a = 1 2\n', 'a = [1, 2\n',
        'a = {b = 1\n', '[]\n', 'këy = 1\n', 'a = 1\rb = 2\n',
        '"key = 1\n', 'a = tru\n', 'a = null\n',
        # strings with garbage tomllib rejects
        'a = """abc\n', "a = '''abc\n", 'a = """"\n',
    ]

    def test_broken_findings_on_invalid_corpus(self):
        for text in self.INVALID:
            with self.subTest(text=text[:40]):
                self.assertTrue(tomllib_rejects(text),
                               f"tomllib unexpectedly parses {text!r}")
                _, rep = audit(text)
                self.assertTrue(
                    has_broken(rep),
                    f"missed defect on invalid TOML: {text[:60]!r}")


@unittest.skipUnless(HAVE_TOMLLIB, SKIP_REASON)
class TestKnownDivergences(unittest.TestCase):
    """Where tomllib and the spec disagree - documented, not hidden."""

    def test_leap_second_60_spec_legal_tomllib_rejects(self):
        text = "t = 23:59:60\n"
        self.assertTrue(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertFalse(has_broken(rep))

    def test_int64_overflow_python_legal_tomllib_parses(self):
        text = "a = 9223372036854775808\n"
        self.assertFalse(tomllib_rejects(text))
        _, rep = audit(text)
        codes = {f["code"] for f in rep["findings"]}
        self.assertEqual(codes, {"TP-008"})
        self.assertEqual(rep["verdict"], "CAUTION")

    def test_hex_overflow_diverges_the_same_way(self):
        text = "a = 0xFFFFFFFFFFFFFFFF\n"
        self.assertFalse(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertFalse(has_broken(rep))


@unittest.skipUnless(HAVE_TOMLLIB, SKIP_REASON)
class TestValidManifestAgreement(unittest.TestCase):
    """For valid files, our loads-as types agree with tomllib's."""

    def test_type_agreement_battery(self):
        text = (
            "i = 1\nf = 1.5\nb = true\ns = 'x'\n"
            "od = 1979-05-27T07:32:00Z\nld = 1979-05-27\nlt = 07:32:00\n"
            "a = [1, 2]\nt = {x = 1}\n"
        )
        want = {"i": "integer", "f": "float", "b": "boolean",
                "s": "string", "od": "offset-datetime",
                "ld": "local-date", "lt": "local-time",
                "a": "array", "t": "table"}
        _, rep = audit(text)
        got = {e["key"]: e["type"] for e in rep["loads_as"]}
        for key, expected in want.items():
            self.assertEqual(got[key], expected, key)
        loaded = tomllib.loads(text)
        self.assertEqual(loaded["i"], 1)
        self.assertEqual(loaded["f"], 1.5)
        self.assertEqual(loaded["b"], True)

    def test_value_agreement_numbers(self):
        text = "h = 0x1F\ng = 1_000\ne = 1e2\n"
        _, rep = audit(text)
        vals = {e["key"]: e["value"] for e in rep["loads_as"]}
        self.assertEqual(vals["h"], "31")
        self.assertEqual(vals["g"], "1000")
        self.assertEqual(vals["e"], "100.0")
        loaded = tomllib.loads(text)
        self.assertEqual(loaded["h"], 31)
        self.assertEqual(loaded["g"], 1000)
        self.assertEqual(loaded["e"], 100.0)

    def test_string_value_agreement(self):
        text = 'esc = "a\\tb"\nuni = "\\u00e9"\n'
        _, rep = audit(text)
        vals = {e["key"]: e["value"] for e in rep["loads_as"]}
        loaded = tomllib.loads(text)
        self.assertIn("\t", vals["esc"])
        self.assertEqual(loaded["esc"], "a\tb")
        self.assertEqual(loaded["uni"], "é")


@unittest.skipUnless(HAVE_TOMLLIB, SKIP_REASON)
class TestExampleFixturesAgreement(unittest.TestCase):
    """The committed fixtures must stay consistent with tomllib."""

    def _fixture(self, name):
        path = os.path.join(util.ROOT, "examples", "fixtures", name)
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def test_clean_fixture_parses_and_is_clean(self):
        text = self._fixture("clean.toml")
        self.assertFalse(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertEqual(rep["verdict"], "CLEAN")
        self.assertEqual(rep["finding_count"], 0)

    def test_loads_as_fixture_parses_and_is_caution(self):
        text = self._fixture("loads-as.toml")
        self.assertFalse(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertEqual(rep["verdict"], "CAUTION")

    def test_hostile_fixture_parses_and_is_caution(self):
        text = self._fixture("hostile.toml")
        self.assertFalse(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertEqual(rep["verdict"], "CAUTION")

    def test_broken_fixture_rejected_by_both(self):
        text = self._fixture("broken.toml")
        self.assertTrue(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertEqual(rep["verdict"], "BROKEN")

    def test_tables_fixture_rejected_by_both(self):
        text = self._fixture("tables.toml")
        self.assertTrue(tomllib_rejects(text))
        _, rep = audit(text)
        self.assertEqual(rep["verdict"], "BROKEN")


if __name__ == "__main__":
    unittest.main()

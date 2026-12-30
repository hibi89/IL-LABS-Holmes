import unittest
from holmes import checks, trials


class Audit(unittest.TestCase):
    def test_pairs(self):
        seen = set()
        for label, before, after in trials():
            delta = tuple(r[0] for r in before if r not in after)
            if label == "control":
                self.assertTrue(all(checks(before, after)))
                continue
            self.assertEqual(len(delta), 2)
            seen.add(delta)
            self.assertEqual(checks(before, after), (True, True, label == "equal", False))
        self.assertEqual(len(seen), 49)

    def test_retained_count_replaced_id(self):
        rows = next(trials())[1]
        changed = rows.copy()
        changed[11] = ("B01", *rows[11][1:])
        self.assertEqual(checks(rows, changed), (True, True, True, False))

    def test_duplicate(self):
        r = ("1", "A", 0)
        self.assertFalse(checks([r], [r, r])[-1])

    def test_shared_wrong_source(self):
        _, truth, wrong = next(trials())
        self.assertTrue(all(checks(wrong, wrong)))
        self.assertFalse(checks(truth, wrong)[-1])

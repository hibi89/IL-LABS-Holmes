import unittest

from replay import history_case, rows_case, run, smallest


class Replay(unittest.TestCase):
    def test_order_pair(self):
        row = rows_case()
        self.assertEqual(smallest(row, 14), (0, 1))
        for i in range(14):
            self.assertFalse(row([i], False)["만장일치 오답"])

    def test_history(self):
        old = run()["H002"]["수정 전"]
        self.assertEqual(old["기대"], [("해결", "A12"), ("추가", "B01")])
        self.assertEqual(old["관찰"], [("추가", "B01")])
        self.assertEqual(len(old["복원 목록"]), 14)
        self.assertNotIn("A12", old["복원 목록"])
        self.assertIn("B01", old["복원 목록"])
        self.assertEqual(smallest(history_case(), 2), (0,))

    def test_normal(self):
        self.assertIsNone(smallest(lambda ids, _: history_case()(ids, True), 2))
        self.assertFalse(history_case()([1], False)["만장일치 오답"])

    def test_repair(self):
        for case in run().values():
            for phase in ("수정 후", "축소 재검사"):
                record = case[phase]
                self.assertTrue(all(record["검사"].values()))
                self.assertEqual(record["기대"], record["관찰"])

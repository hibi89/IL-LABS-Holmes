import unittest
import questions as q


class QuestionTests(unittest.TestCase):
    def test_matched(self):
        rows=q.model()
        plan=q.discover(rows)
        self.assertEqual(q.describe(rows,plan["question"])["units"],24)
        self.assertEqual(q.describe(rows[1:],plan["question"])["units"],23)
        with self.assertRaises(ValueError):
            q.discover(rows+[rows[0]])
        for x in rows:
            x["value"]=int(x["factors"]["layout"]=="list")
        self.assertIsNone(q.discover(rows))

    def test_reversal(self):
        rows=q.model()
        plan=q.discover(rows)
        for x in rows:
            x["value"]=-x["value"]
        self.assertEqual(q.evaluate(rows,plan)["status"],"withhold")
        self.assertEqual(q.evaluate(rows[:8],plan)["status"],"insufficient")

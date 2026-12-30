import unittest
from copy import deepcopy
import crosscheck
import transfer_question as t
import distinguish as d
import unseen


class SecondJudge(unittest.TestCase):
    def test_perturbation(self):
        left=t.reference()
        self.assertTrue(crosscheck.equivalent(left,deepcopy(left)))
        for i in range(len(left["edges"])):
            right=deepcopy(left)
            right["accept"][i]=not right["accept"][i]
            self.assertIsNotNone(d.witness(left,right))
            self.assertFalse(crosscheck.equivalent(left,right))

    def test_orders(self):
        permutations=unseen.orders()
        self.assertEqual(96,len(set(permutations)))
        self.assertNotIn(tuple(range(6)),permutations)

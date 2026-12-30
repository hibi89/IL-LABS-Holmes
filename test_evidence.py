import json
from pathlib import Path
import tempfile
import unittest
from desk import render
from evidence import compare_votes, example


class Recorded(unittest.TestCase):
    def test_counts(self):
        data = json.loads(Path("votes.json").read_text())
        self.assertEqual(len(data["votes"]), 56)
        self.assertEqual([row[2] for row in compare_votes(data)], [
            {"normal":4, "miss":4}, {"normal":4, "miss":4},
            {"normal":6,"miss":6}, {"detected":6,"defer":6}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.html"
            render(path, example(data,0))
            self.assertIn("PASS / FAIL", path.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                render(path, example(data,1))

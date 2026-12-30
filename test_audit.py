import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit
import panel


class External(unittest.TestCase):
    def setUp(self):
        self.case = json.loads(Path("examples/rows.json").read_text())

    def check(self):
        return audit.audit(json.dumps(self.case).encode())

    def test_permission(self):
        self.case["permission"] = "execute"
        with self.assertRaises(ValueError):
            self.check()

    def test_digest(self):
        raw = Path("examples/events.json").read_bytes()
        result = audit.audit(raw)
        self.assertEqual(result["before"]["first"]["position"], 1)
        self.assertEqual(result["after"]["status"], "범위 내 일치")
        with self.assertRaises(ValueError):
            audit.audit(raw+b" ", result["sha256"])

    def test_shared(self):
        self.case["sources"]["after"] = "fixture"
        self.assertEqual(self.check()["after"]["status"], "미확인")

    def test_reordered_events(self):
        self.case["kind"] = "events"
        self.assertTrue(self.check()["after"]["missed_by_all"])

    def test_escape(self):
        self.case["before"][0][1] = "<script>"
        self.assertNotIn("<script>", audit.html(self.check()))

    def test_resume(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            with patch("sys.argv", ["audit", "examples/rows.json", "--out", d]):
                self.assertEqual(audit.main(), 0)
                p = next(Path(d).glob("*/report.html"))
                original = p.read_bytes()
                p.unlink()
                self.assertEqual(audit.main(), 0)
                self.assertEqual(p.read_bytes(), original)
                p.write_bytes(b"conflict")
                with self.assertRaises(ValueError):
                    audit.main()

    def test_cap(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            with patch("panel.ask", return_value={"vote":"UNKNOWN"}) as ask:
                panel.run(Path(d), 42, 2)
                panel.run(Path(d), 42, 32)
                self.assertEqual(ask.call_count, 32)
                with self.assertRaises(ValueError):
                    panel.run(Path(d), 43, 1)

"""격리된 가상 상품. 운영 판정이나 구매자를 만들지 않는다."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from . import gate as g


class ReviewTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.payload, self.ad, self.brief = [self.root / n for n in ("x.zip", "offer.txt", "brief.md")]
        for f in (self.payload, self.ad, self.brief):
            f.write_bytes(f.name.encode())
        self.args = ["DEMO", "2.1", "TestShop", "USD12", str(self.payload), str(self.ad)]
        self.folder = self.root / "판정" / "DEMO"
        self.folder.mkdir(parents=True)
        self.path = self.folder / "0001.json"
        self.report = self.folder / "test.md"
        self.evidence = self.folder / "replay.txt"
        self.report.write_bytes(b"test report")
        self.evidence.write_bytes(b"test cases")
        self.item = g.target(*self.args)
        self.key = g.intake(self.root, self.item, self.payload, self.ad, self.brief)
        self.row = {"상품": "DEMO", "심사자": g.REVIEWER, "직전": None, "검수일": "2026-01-01",
                    "유효일": "2099-01-01", "판정": "A", "대상": self.item, "접수번호": self.key,
                    "미해결차단": [], "보고서": g.fingerprint(self.report), "증거": g.fingerprint(self.evidence),
                    "검수": {a: {"결과": "통과", "보고서위치": f"시험 {a}"} for a in g.AXES}}
        self.write()

    def write(self):
        self.path.write_bytes(g.encode(self.row))
        self.line = "HOLMES A DEMO " + g.digest(self.path.read_bytes())

    def check(self, args=None, line=None):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return g.main(["확인", *(args or self.args), "--원문", self.line if line is None else line], self.root)

    def test_positive_exact(self):
        self.assertEqual(self.check(), 0)

    def test_no_original_or_reused_original(self):
        self.assertEqual(self.check(line=""), 3)
        old = self.line
        self.row["유효일"] = "2098-12-01"
        self.write()
        self.assertEqual(self.check(line=old), 3)

    def test_intake_cannot_pass(self):
        self.path.unlink()
        self.assertEqual(self.check(), 2)
        self.assertEqual(self.key, g.intake(self.root, self.item, self.payload, self.ad, self.brief))
        self.assertEqual(self.check(), 2)

    def test_draft_is_read_only_and_held(self):
        before = set(self.root.rglob("*"))
        draft = g.draft(self.root, "DEMO", self.key)
        self.assertEqual(draft["직전"], g.digest(self.path.read_bytes()))
        self.assertEqual(draft["판정"], "보류")
        self.assertEqual(set(self.root.rglob("*")), before)
        (self.folder / "0002.json").write_bytes(g.encode(draft))
        self.assertEqual(self.check(), 2)

    def test_changed_proposal(self):
        self.brief.write_bytes(b"new")
        with self.assertRaises(ValueError):
            g.draft(self.root, "DEMO", self.key)

    def test_recheck_after_rejection(self):
        first = dict(self.row, 판정="C", 사유="불일치", 재심="다시 검증")
        self.path.write_bytes(g.encode(first))
        self.row["직전"] = g.digest(self.path.read_bytes())
        self.path = self.folder / "0002.json"
        self.write()
        self.assertEqual(self.check(), 0)
        (self.folder / "0001.json").write_bytes(b"{}")
        self.assertEqual(self.check(), 2)

    def test_terms(self):
        for i, value in enumerate(["DEMO2", "2.2", "NewShop", "USD11"]):
            with self.subTest(value=value):
                args = self.args.copy()
                args[i] = value
                self.assertEqual(self.check(args), 2)

    def test_currency(self):
        for val in ("USD0", "0", "USD-1", "원12", "NaN", "USD1e20"):
            with self.assertRaises(ValueError):
                g.target(*self.args[:3], val, *self.args[4:])
        self.assertEqual(self.check(self.args[:3] + ["USD12.00"] + self.args[4:]), 0)

    def test_files(self):
        for f in [self.payload, self.ad, self.report, self.evidence, self.root / "접수" / "DEMO" / (self.key + ".json")]:
            with self.subTest(f=f.name):
                data = f.read_bytes()
                f.write_bytes(data+b"!")
                self.assertEqual(self.check(), 2)
                f.unlink()
                self.assertEqual(self.check(), 2)
                f.write_bytes(data)

    def test_no_self_review(self):
        self.row["심사자"] = "제작자"
        self.write()
        self.assertEqual(self.check(), 2)

    def test_blocker(self):
        self.row["미해결차단"] = ["핵심 결과 오판"]
        self.write()
        self.assertEqual(self.check(), 2)

    def test_each_axis(self):
        for name in g.AXES:
            with self.subTest(name=name):
                test = self.row["검수"].pop(name)
                self.write()
                self.assertEqual(self.check(), 2)
                self.row["검수"][name] = dict(test, 결과="미확인")
                self.write()
                self.assertEqual(self.check(), 2)
                self.row["검수"][name] = test

    def test_expired(self):
        self.row["유효일"] = "2026-01-03"
        self.write()
        self.assertEqual(g.verify(self.root, self.item, self.line, g.date(2026, 1, 3))[0], 0)
        with self.assertRaises(ValueError):
            g.verify(self.root, self.item, self.line, g.date(2026, 1, 4))

    def test_later_hold(self):
        new = dict(self.row, 판정="보류", 직전=g.digest(self.path.read_bytes()), 사유="새 오판", 재심="수정 검증")
        (self.folder / "0002.json").write_bytes(g.encode(new))
        self.assertEqual(self.check(), 2)

    def test_chain(self):
        self.row["직전"] = "broken"
        self.write()
        self.assertEqual(self.check(), 2)

    def test_all_rejections(self):
        for grade in ["B", "C", "D", "E", "보류", "승인예정"]:
            self.row.update(판정=grade, 사유="시험", 재심="재검수")
            self.write()
            self.assertEqual(self.check(), 2)

    def test_ambiguous(self):
        self.path.write_text('{"판정":"A","판정":"C"}', encoding="utf-8")
        self.assertEqual(self.check(), 2)
        self.path.write_bytes(b"")
        self.assertEqual(self.check(), 2)

    def test_bad_id_and_duplicate(self):
        for bad in ["..", "A/B", "CON", "A B"]:
            self.assertEqual(self.check([bad]+self.args[1:]), 2)
        self.assertEqual(self.check(self.args[:-1]+[str(self.payload)]), 2)

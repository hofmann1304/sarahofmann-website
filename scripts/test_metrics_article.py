"""Execute the actual bilingual part-level metric examples."""
from html import unescape
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    "insights/bildverarbeitung-precision-recall-falschausschuss-python.html",
    "en/insights/machine-vision-precision-recall-false-rejection-python.html",
]


def code(page):
    source = (ROOT / page).read_text(encoding="utf-8")
    return unescape(re.search(
        r'<code class="language-python">(.*?)</code>', source, re.S
    )[1])


scope = {"__name__": "article_test"}
exec(compile(code(PAGES[0]), PAGES[0], "exec"), scope)
evaluate = scope["evaluate_parts"]


class MetricsTests(unittest.TestCase):
    def test_translation_code_identical(self):
        self.assertEqual(code(PAGES[0]), code(PAGES[1]))

    def test_worked_example(self):
        result = evaluate([1, 1, 1, 0, 0, 0, 0, 0, 0, 0],
                          [1, 0, 1, 1, 0, 0, 0, 0, 0, 0])
        self.assertEqual([result[k] for k in ("tn", "fp", "fn", "tp")],
                         [6, 1, 1, 2])
        self.assertAlmostEqual(result["precision"], 2 / 3)
        self.assertAlmostEqual(result["recall"], 2 / 3)
        self.assertAlmostEqual(result["false_rejection"], 1 / 7)
        self.assertAlmostEqual(result["accuracy"], 0.8)
        self.assertNotEqual(result["false_rejection"], 1 - result["precision"])

    def test_different_precision_recall_denominators(self):
        result = evaluate([1, 1, 0, 0, 0], [1, 0, 1, 1, 0])
        self.assertAlmostEqual(result["precision"], 1 / 3)
        self.assertAlmostEqual(result["recall"], 1 / 2)
        self.assertAlmostEqual(result["false_rejection"], 2 / 3)

    def test_imbalance_counterexample(self):
        result = evaluate([1] * 10 + [0] * 990, [0] * 1000)
        self.assertEqual(result["accuracy"], 0.99)
        self.assertEqual(result["recall"], 0)
        self.assertIsNone(result["precision"])
        self.assertEqual(result["fn"], 10)
        self.assertEqual(result["false_rejection"], 0)

    def test_undefined_metrics(self):
        good = evaluate([0, 0], [0, 0])
        self.assertIsNone(good["precision"])
        self.assertIsNone(good["recall"])
        self.assertEqual(good["false_rejection"], 0)
        defective = evaluate([1, 1], [1, 1])
        self.assertIsNone(defective["false_rejection"])
        self.assertEqual(defective["recall"], 1)

    def test_all_rejected(self):
        result = evaluate([0, 1, 0], [1, 1, 1])
        self.assertEqual(result["recall"], 1)
        self.assertEqual(result["false_rejection"], 1)
        self.assertAlmostEqual(result["precision"], 1 / 3)

    def test_perfect_and_inverted(self):
        for decisions, counts in [([0, 1], [1, 0, 0, 1]),
                                  ([1, 0], [0, 1, 1, 0])]:
            result = evaluate((0, 1), decisions)
            self.assertEqual([result[k] for k in ("tn", "fp", "fn", "tp")], counts)

    def test_invalid_inputs(self):
        for actual, predicted in [
            ([], []), ([0], []), ([0], [0, 1]), (None, [0]),
            ("01", [0, 1]), ([0], None), ([True], [0]),
            ([0.0], [0]), ([2], [0]), ([0], [-1]), ([None], [0]),
            ([[0]], [0]), ([0], ["0"]), ({0}, [0]),
        ]:
            with self.subTest(actual=actual, predicted=predicted):
                with self.assertRaises(ValueError):
                    evaluate(actual, predicted)

    def test_all_binary_pairs_length_four(self):
        from itertools import product
        for actual in product((0, 1), repeat=4):
            for predicted in product((0, 1), repeat=4):
                result = evaluate(actual, predicted)
                expected = {
                    key: sum(a == truth and p == decision
                             for a, p in zip(actual, predicted))
                    for key, truth, decision in
                    [("tn", 0, 0), ("fp", 0, 1), ("fn", 1, 0), ("tp", 1, 1)]
                }
                for key, value in expected.items():
                    self.assertEqual(result[key], value)
                self.assertEqual(sum(expected.values()), 4)

    def test_actual_cli_has_no_output_files(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "evaluate_parts.py"
            script.write_text(code(PAGES[0]), encoding="utf-8")
            run = subprocess.run([sys.executable, str(script)], cwd=folder,
                                 capture_output=True, text=True, check=True)
            values = dict(line.split(": ", 1) for line in run.stdout.splitlines())
            self.assertEqual(values["tn"], "6")
            self.assertEqual(values["tp"], "2")
            self.assertAlmostEqual(float(values["false_rejection"]), 1 / 7)
            self.assertEqual(run.stderr, "")
            self.assertEqual(list(Path(folder).iterdir()), [script])


if __name__ == "__main__":
    unittest.main()

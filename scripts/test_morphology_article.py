"""Run the actual bilingual morphology example on synthetic masks."""
from html import unescape
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "de": "insights/opencv-morphologie-opening-closing-python",
    "en": "en/insights/opencv-morphology-opening-closing-python",
}


def source(lang):
    return (ROOT / (PAGES[lang] + ".html")).read_text(encoding="utf-8")


def code(lang):
    return unescape(re.search(
        r'<code class="language-python">(.*?)</code>', source(lang), re.S
    )[1])


scope = {"__name__": "article_test"}
exec(compile(code("de"), PAGES["de"], "exec"), scope)
compare = scope["compare_morphology"]
changes = scope["changed_pixels"]


class MorphologyTests(unittest.TestCase):
    def test_translations_match(self):
        self.assertEqual(code("de"), code("en"))

    def test_spot_hole_and_independent_candidates(self):
        mask = np.zeros((40, 50), np.uint8)
        mask[8:24, 8:24] = 255
        mask[14:17, 14:17] = 0
        mask[30:33, 36:39] = 255
        original = mask.copy()
        result = compare(mask)
        expected_open = mask.copy()
        expected_open[30:33, 36:39] = 0
        expected_close = mask.copy()
        expected_close[14:17, 14:17] = 255
        np.testing.assert_array_equal(result["opening"], expected_open)
        np.testing.assert_array_equal(result["closing"], expected_close)
        np.testing.assert_array_equal(mask, original)
        self.assertEqual(changes(mask, result["opening"]), {"removed": 9, "added": 0})
        self.assertEqual(changes(mask, result["closing"]), {"removed": 0, "added": 9})
        for output in result.values():
            self.assertEqual(output.dtype, np.uint8)
            self.assertEqual(output.shape, mask.shape)
            self.assertTrue(np.isin(output, [0, 255]).all())
            self.assertFalse(np.shares_memory(output, mask))

    def test_unit_kernel_identity(self):
        mask = np.zeros((12, 12), np.uint8)
        mask[2:10:2, 3:11] = 255
        for output in compare(mask, 1).values():
            np.testing.assert_array_equal(output, mask)

    def test_empty_foreground(self):
        mask = np.zeros((10, 10), np.uint8)
        for output in compare(mask).values():
            np.testing.assert_array_equal(output, mask)

    def test_explicit_border_zero_changes_closing(self):
        mask = np.full((10, 10), 255, np.uint8)
        result = compare(mask)
        expected_close = np.zeros_like(mask)
        expected_close[2:8, 2:8] = 255
        np.testing.assert_array_equal(result["closing"], expected_close)
        self.assertEqual(changes(mask, result["closing"]), {"removed": 64, "added": 0})

    def test_change_counts_do_not_cancel(self):
        before = np.array([[255, 0]], dtype=np.uint8)
        after = np.array([[0, 255]], dtype=np.uint8)
        self.assertEqual(changes(before, after), {"removed": 1, "added": 1})

    def test_invalid_inputs_and_kernels(self):
        for value in (None, [], np.zeros((2, 2, 3), np.uint8),
                      np.zeros((6, 6), float), np.zeros((0, 0), np.uint8),
                      np.ones((6, 6), np.uint8)):
            with self.subTest(value=str(type(value))):
                with self.assertRaises(ValueError):
                    compare(value)
        for size in (0, -1, 2, 11, 3.0, True):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    compare(np.zeros((10, 10), np.uint8), size)

    def test_metadata(self):
        for lang, path in PAGES.items():
            text = source(lang)
            data = json.loads(re.search(
                r'<script type="application/ld\+json">(.*?)</script>', text, re.S
            )[1])
            self.assertEqual(data["@type"], "Article")
            self.assertEqual(data["inLanguage"], lang)
            self.assertEqual(data["mainEntityOfPage"], "https://sarahofmann.de/" + path)
            self.assertEqual(data["datePublished"], "2026-12-11")
            self.assertEqual(data["dateModified"], "2026-12-11")
            for hreflang, target in {**PAGES, "x-default": PAGES["de"]}.items():
                self.assertIn(f'hreflang="{hreflang}" href="https://sarahofmann.de/{target}"', text)

    def test_actual_runner_has_expected_output(self):
        with tempfile.TemporaryDirectory(prefix="morphology-article-") as directory:
            path = Path(directory) / "morphology_comparison.py"
            path.write_text(code("de"), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, path.name], cwd=directory, capture_output=True,
                text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("opening {'removed': 9, 'added': 0}", result.stdout)
            self.assertIn("closing {'removed': 0, 'added': 9}", result.stdout)
            self.assertEqual(path.read_text(encoding="utf-8"), code("de"))
            self.assertEqual([item.name for item in Path(directory).iterdir()], [path.name])


if __name__ == "__main__":
    unittest.main(verbosity=2)

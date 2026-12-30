"""The shared header (sitenav.py): no record in it, and old pages brought up to date."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sitenav  # noqa: E402

PAGE = "<!DOCTYPE html><html lang=\"en\"><head><title>x</title></head><body><main>hello</main></body></html>"
OLD = (
    '<!DOCTYPE html><html class="hr-p-report" lang="en"><head><title>x</title>'
    '<style id="sitenav-css">.old{}</style><style id="hr-theme">.older{}</style></head><body>'
    '<!--sitenav--><nav class="hr-nav" aria-label="Site"><div class="hr-nav-in">'
    '<a class="hr-brand" href="../index.html"><i></i>Hit Rates</a>'
    '<div class="hr-links"><a href="../index.html" aria-current="page">Today</a></div>'
    '<a class="hr-rec" href="../papertrade.html">Record <b class="neg">-14.2%</b></a></div></nav>'
    "<main>hello</main>"
    '<footer class="hr-foot"><p>Lab</p></footer>'
    "<script>(function(){var a=document.querySelector('.hr-links [aria-current]');})();</script></body></html>")


class Header(unittest.TestCase):
    def test_no_record_above_the_footer(self):
        page = sitenav.wrap(PAGE, "index")
        self.assertNotIn("papertrade", page[:page.index(sitenav.FOOT_MARK)])
        self.assertIn("papertrade.html", page[page.index(sitenav.FOOT_MARK):])

    def test_wrap_once(self):
        page = sitenav.wrap(PAGE, "index")
        self.assertEqual(sitenav.wrap(page, "index"), page)

    def test_refresh_matches_a_new_page(self):
        self.assertEqual(sitenav.refresh(OLD), sitenav.wrap(PAGE, "index", "../", kind="report"))

    def test_refresh_is_stable_and_leaves_others(self):
        new = sitenav.refresh(OLD)
        self.assertEqual(sitenav.refresh(new), new)
        front = sitenav.wrap(PAGE, "index", slot="<nav>tabs</nav>")
        self.assertEqual(sitenav.refresh(front), front)
        self.assertEqual(sitenav.refresh(PAGE), PAGE)


if __name__ == "__main__":
    unittest.main()

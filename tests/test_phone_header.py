import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "annalist" / "site" / "app.css").read_text(encoding="utf-8")


class PhoneHeaderTest(unittest.TestCase):
    def test_the_chapter_controls_wrap_on_a_narrow_screen(self):
        rules = re.findall(r"^  \.spoiler\{([^}]*)\}", CSS, re.M)
        self.assertTrue(any("flex-wrap:wrap" in r for r in rules), rules)


if __name__ == "__main__":
    unittest.main()

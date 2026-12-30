import re
import unittest

from annalist.boundaries import volume_ids
from tests.test_asof_leaks import visible_text
from tests.test_build import build_script, MiniBuild, ran, site_views


VOLUMES = ("--volumes", "Interludes=1-2,The Stair=3-3,Interludes=4-5")
SPANS = [("Interludes", 1, 2), ("The Stair", 3, 3), ("Interludes", 4, 5)]


def script():
    out = build_script()
    named = []
    for name, lo, hi in SPANS:
        named += [{"purpose": "arcs", "contains": f"Ch {lo} (", "reply": {"arcs": [{"name": "Whole", "start": lo}]}},
                  {"purpose": "arc", "contains": f"Arc: chapters {lo} to {hi}", "reply": {"name": f"Arc from {lo}", "summary": f"Summary from {lo}."}},
                  {"purpose": "volume", "contains": f"Arc from {lo} (chapters {lo} to {hi})",
                   "reply": {"overview": f"Overview from {lo}.", "character_development": []}}]
    out["replies"][:0] = named
    return out


class SameNameVolumesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = MiniBuild(script())
        cls.book.build(*VOLUMES)
        cls.wiki = cls.book.json("site/data/wiki.json")
        cls.calls = len(cls.book.calls())
        cls.again = cls.book.build(*VOLUMES)

    @classmethod
    def tearDownClass(cls):
        cls.book.close()

    def test_every_volume_reaches_the_site_with_its_own_page(self):
        volumes = self.wiki["volumes"]
        self.assertEqual([(v["name"], v["from"], v["to"]) for v in volumes], SPANS)
        self.assertEqual([v["overview"] for v in volumes], ["Overview from 1.", "Overview from 3.", "Overview from 4."])
        self.assertEqual([[a["name"] for a in v["arcs"]] for v in volumes], [["Arc from 1"], ["Arc from 3"], ["Arc from 4"]])
        self.assertEqual([v["id"] for v in volumes], ["interludes-ch1", "the-stair", "interludes-ch4"])

    def test_the_site_opens_each_volume_by_its_own_address(self):
        views = [f"volume:{v['id']}@5" for v in self.wiki["volumes"]]
        shown = site_views(self.book.workdir / "site" / "data" / "wiki.json", *views)
        self.assertEqual([re.search(r"Overview from \d\.", visible_text(shown[v])).group(0) for v in views],
                         ["Overview from 1.", "Overview from 3.", "Overview from 4."])

    def test_the_arcs_of_every_volume_are_kept(self):
        stored = self.book.json("arcs.json")["volumes"]
        self.assertEqual([(v["name"], v["from"], [a["name"] for a in v["arcs"]]) for v in stored],
                         [("Interludes", 1, ["Arc from 1"]), ("The Stair", 3, ["Arc from 3"]), ("Interludes", 4, ["Arc from 4"])])

    def test_the_markdown_wiki_links_each_volume_to_its_own_page(self):
        wiki = self.book.workdir / "wiki"
        links = re.findall(r"\]\((volumes/[^)]+)\): chapters (\d)", (wiki / "index.md").read_text(encoding="utf-8"))
        self.assertEqual(links, [("volumes/interludes-ch1.md", "1"), ("volumes/the-stair.md", "3"), ("volumes/interludes-ch4.md", "4")])
        for path, lo in links:
            page = (wiki / path).read_text(encoding="utf-8")
            self.assertIn(f"Overview from {lo}.", page)
            for target in re.findall(r"\]\(([^)/]+\.md)\)", page):
                self.assertTrue((wiki / "volumes" / target).exists(), target)

    def test_a_rebuild_asks_and_reruns_nothing(self):
        self.assertEqual((ran(self.again.stdout), len(self.book.calls())), ([], self.calls))


class VolumeIdsTest(unittest.TestCase):
    def test_a_name_no_other_volume_has_is_its_id(self):
        self.assertEqual(volume_ids([{"name": "Part One: Dawn", "from": 1}, {"name": "Part Two", "from": 9}]), {1: "part-one-dawn", 9: "part-two"})

    def test_names_that_differ_only_in_punctuation_or_have_no_latin_letters_get_ids_of_their_own(self):
        self.assertEqual(volume_ids([{"name": "Interlude", "from": 1}, {"name": "Interlude!", "from": 4}]), {1: "interlude-ch1", 4: "interlude-ch4"})
        self.assertEqual(volume_ids([{"name": "第一卷", "from": 1}, {"name": "第二卷", "from": 7}]), {1: "x-ch1", 7: "x-ch7"})


if __name__ == "__main__":
    unittest.main()

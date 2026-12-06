import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from annalist.state import load_states
from tests.test_backends import stub_claude
from tests.test_build import site_views

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "tests" / "data" / "cache"
NODE = shutil.which("node")

CHAPTERS = {
    1: ("The Parcel",
        "Fog lay on the lane when a grey-cloaked courier left a sealed parcel at the door of Maren Tull's workshop. "
        "Maren Tull watched the grey-cloaked courier walk away without a word. Dovric Hallam, the ferryman, was already "
        "drinking at the inn across the lane. Pell Quarry swept the step and grumbled about the cold.\n\n"
        "A limping beggar sat by the well and asked Pell Quarry for a coin. Pell Quarry gave him nothing.\n\n"
        "That night a veiled singer sang under the bridge, and Maren Tull stopped to listen. Isolde Fane, the innkeeper's "
        "daughter, closed the shutters against the song.\n\n"
        "Maren Tull set her brass compass on the bench beside the parcel.\n"),
    2: ("The Bells",
        "The tide bell rang twice before the harbour gong answered it from the pier. Maren Tull opened the parcel and "
        "found an instrument wrapped in oilcloth. The Wayfinder was Maren Tull's heirloom, a needle in a polished case.\n\n"
        "A hooded watcher crouched on the roof above the inn. Pell Quarry did not look up.\n\n"
        "A drowned sailor lay tangled in kelp beneath the pier, a silver earring in one ear.\n\n"
        "A tarnished key hung on a nail in the boathouse.\n"),
    3: ("The Ferryman",
        "Dovric Hallam hung a grey cloak on the peg by Maren Tull's door. \"I was the grey-cloaked courier who left the "
        "parcel,\" Dovric Hallam told her. \"Your grandmother paid me to carry it.\" The tide bell rang as he spoke, and "
        "the harbour gong answered across the water.\n\n"
        "An ashen clerk copied the ferry ledger in the corner and never looked up.\n"),
    4: ("The Song",
        "Isolde Fane hummed the tune the veiled singer had sung under the bridge, and would not say where she had "
        "learned it. Maren Tull said nothing and turned the Wayfinder in her hands.\n\n"
        "An elderly couple waited at the gate, and Pell Quarry embraced his parents before he went to sweep the step.\n\n"
        "A moor killer had taken two shepherds that winter, and the watchmen would not cross the heath after dark.\n"),
    5: ("The Needle",
        "Maren Tull held the brass compass beside the Wayfinder and saw at last that they were one instrument. "
        "The brass compass was the Wayfinder, its case only polished new. The limping beggar was gone from the well.\n\n"
        "A pale lady stood on the stair and spoke in a voice older than the town. The Night Mother had descended into the pale "
        "lady as a vessel, and the Night Mother looked out through her eyes.\n"),
    6: ("The Notice",
        "Isolde Fane read the harbour notice aloud. The body found tangled in kelp beneath the pier was Corwin Ashby, who wore "
        "a silver earring.\n\n"
        "The tarnished key from the boathouse was the Harbour Key, lost for a generation.\n\n"
        "The moor killer was the Black Shuck, a hound the size of a calf that the shepherds had feared for years.\n\n"
        "A masked patron paid for the lamps along the pier and hoped to win the seat of the Tide Warden. The ferrymen sang "
        "\"The masked patron, the Tide Warden, keeper of the lamps!\"\n"),
}

UNREAD = {7: ("The Tide", "More kelp washed under the pier, and the drowned sailor was Isolde Fane's brother, said the gossip.\n")}


def person(name, summary):
    return {"name": name, "type": "character", "aliases": [], "summary": summary}


def thing(name, summary):
    return {"name": name, "type": "artifact", "aliases": [], "summary": summary}


def title(name, summary):
    return {"name": name, "type": "concept", "aliases": [], "summary": summary}


def beast(name, summary):
    return {"name": name, "type": "creature", "aliases": [], "summary": summary}


def fact(entity, claim, quote):
    return {"entity": entity, "claim": claim, "quotes": [quote], "asserted_by": "narrator", "status": "stated"}


EXTRACTIONS = {
    1: {"entities": [person("Maren Tull", "A workshop keeper on the lane."),
                     person("Dovric Hallam", "The ferryman."),
                     person("Pell Quarry", "A sweeper who grumbles about the cold."),
                     person("Isolde Fane", "The innkeeper's daughter."),
                     person("Grey-cloaked courier", "A courier in a grey cloak who leaves a sealed parcel."),
                     person("Limping beggar", "A beggar by the well."),
                     person("Veiled singer", "A singer under the bridge at night."),
                     thing("Brass compass", "Maren Tull's brass compass, kept on her bench.")],
        "facts": [fact("Maren Tull", "Maren Tull watched the courier walk away.",
                       "Maren Tull watched the grey-cloaked courier walk away without a word."),
                  fact("Grey-cloaked courier", "The grey-cloaked courier left a sealed parcel at Maren Tull's workshop.",
                       "a grey-cloaked courier left a sealed parcel at the door of Maren Tull's workshop"),
                  fact("Limping beggar", "The limping beggar asked Pell Quarry for a coin.",
                       "A limping beggar sat by the well and asked Pell Quarry for a coin."),
                  fact("Veiled singer", "The veiled singer sang under the bridge at night.",
                       "That night a veiled singer sang under the bridge, and Maren Tull stopped to listen.")]},
    2: {"entities": [person("Maren Tull", "A workshop keeper on the lane."),
                     person("Pell Quarry", "A sweeper who grumbles about the cold."),
                     person("Hooded watcher", "A figure crouched on the roof above the inn, probably Pell Quarry."),
                     thing("Wayfinder", "Maren Tull's heirloom instrument, a needle in a polished case."),
                     thing("Tide bell", "A bell that rings with the tide."),
                     thing("Harbour gong", "A gong on the pier."),
                     thing("Tarnished key", "A key hanging in the boathouse."),
                     person("Drowned sailor", "A drowned sailor tangled in kelp beneath the pier, with a silver earring.")],
        "facts": [fact("Hooded watcher", "A hooded watcher crouched on the roof above the inn.",
                       "A hooded watcher crouched on the roof above the inn."),
                  fact("Drowned sailor", "A drowned sailor lay tangled in kelp beneath the pier, wearing a silver earring.",
                       "A drowned sailor lay tangled in kelp beneath the pier, a silver earring in one ear.")]},
    3: {"entities": [person("Dovric Hallam", "The ferryman, who carried the parcel."),
                     person("Maren Tull", "A workshop keeper on the lane."),
                     person("Ashen clerk", "A clerk copying the ferry ledger."),
                     person("Old man", "A man who fed the gulls from the pier."),
                     thing("Tide bell", "A bell that rings with the tide."),
                     thing("Harbour gong", "A gong on the pier.")],
        "facts": [fact("Ashen clerk", "The ashen clerk copied the ferry ledger.",
                       "An ashen clerk copied the ferry ledger in the corner and never looked up."),
                  fact("Old man", "An old man fed the gulls from the pier.", "An old man fed the gulls from the pier at dawn.")]},
    4: {"entities": [person("Isolde Fane", "The innkeeper's daughter, who hums an old tune."),
                     person("Maren Tull", "A workshop keeper on the lane."),
                     person("Pell Quarry", "A sweeper who grumbles about the cold."),
                     thing("Wayfinder", "Maren Tull's heirloom instrument, a needle in a polished case."),
                     person("Moor killer", "A killer on the heath who took two shepherds.")],
        "facts": []},
    5: {"entities": [person("Maren Tull", "A workshop keeper on the lane."),
                     thing("Brass compass", "Maren Tull's brass compass, kept on her bench."),
                     thing("Wayfinder", "Maren Tull's heirloom instrument, a needle in a polished case."),
                     person("Limping beggar", "A beggar by the well."),
                     person("Pale lady on the stair", "A pale lady who speaks in an old voice."),
                     person("Night Mother", "An old power that looks out through the eyes of others.")],
        "facts": []},
    6: {"entities": [person("Isolde Fane", "The innkeeper's daughter, who hums an old tune."),
                     person("Corwin Ashby", "A seaman lost in spring, found beneath the pier tangled in kelp, wearing a silver earring."),
                     thing("Harbour Key", "A key lost for a generation."),
                     beast("Black Shuck", "A hound the size of a calf that the shepherds feared."),
                     person("Masked patron", "A patron who pays for the pier lamps and hopes to become Tide Warden."),
                     title("Tide Warden", "The seat of keeper of the harbour lamps, which the masked patron hopes to win.")],
        "facts": [fact("Corwin Ashby", "Corwin Ashby's body was found beneath the pier, tangled in kelp, with his silver earring.",
                       "The body found tangled in kelp beneath the pier was Corwin Ashby, who wore a silver earring.")]},
}

COURIER_QUOTE = "\"I was the grey-cloaked courier who left the parcel,\" Dovric Hallam told her."
SINGER_QUOTE = "Isolde Fane hummed the tune the veiled singer had sung under the bridge, and would not say where she had learned it."
SAILOR_QUOTE = "The body found tangled in kelp beneath the pier was Corwin Ashby, who wore a silver earring."
COMPASS_QUOTE = "The brass compass was the Wayfinder, its case only polished new."
VESSEL_QUOTE = "The Night Mother had descended into the pale lady as a vessel, and the Night Mother looked out through her eyes."
KEY_QUOTE = "The tarnished key from the boathouse was the Harbour Key, lost for a generation."
SHUCK_QUOTE = "The moor killer was the Black Shuck, a hound the size of a calf that the shepherds had feared for years."
WARDEN_QUOTE = "The ferrymen sang \"The masked patron, the Tide Warden, keeper of the lamps!\""
VESSEL_REASON = "The lady is only the vessel the Night Mother descended into."
SEAT_REASON = "The patron only seeks the seat of Tide Warden."


def found(answer, chapter, quote, basis="explicit"):
    return {"answer": answer, "basis": basis, "chapter": chapter, "quote": quote}


def judged(canonical):
    return {"same": True, "canonical_name": canonical, "reason": "The text names them as one."}


REPLIES = [
    {"purpose": "identity", "contains": "- ch7:", "reply": found("Isolde Fane", 6, SAILOR_QUOTE)},
    {"purpose": "identity", "contains": "SEARCH 1: kelp", "reply": found("Corwin Ashby", 6, SAILOR_QUOTE)},
    {"purpose": "identity", "contains": "Name: Drowned sailor", "reply": {"search": "kelp"}},
    {"purpose": "identity", "contains": "I was the grey-cloaked courier", "reply": found("Dovric Hallam", 3, COURIER_QUOTE)},
    {"purpose": "identity", "contains": "Name: Grey-cloaked courier", "reply": {"search": "\"grey-cloaked courier\""}},
    {"purpose": "identity", "contains": "Name: Veiled singer", "reply": found("Isolde Fane", 4, SINGER_QUOTE, "implied")},
    {"purpose": "identity", "contains": "Name: Ashen clerk",
     "reply": found("Dovric Hallam", 3, "Dovric Hallam admitted that he was the ashen clerk at the ferry.")},
    {"purpose": "identity", "contains": "Name: Limping beggar",
     "reply": found("Limping beggar", 1, "A limping beggar sat by the well and asked Pell Quarry for a coin.")},
    {"purpose": "identity", "contains": "Name: Old man",
     "reply": found("Harbour master", 3, "An ashen clerk copied the ferry ledger in the corner and never looked up.")},
    {"purpose": "identity", "contains": "Name: Hooded watcher", "reply": found("Wayfinder", 2, "A hooded watcher crouched on the roof above the inn.")},
    {"purpose": "identity", "contains": "Name: Pale lady on the stair", "reply": found("Night Mother", 5, VESSEL_QUOTE)},
    {"purpose": "identity", "contains": "Name: Tarnished key", "reply": found("Harbour Key", 6, KEY_QUOTE)},
    {"purpose": "identity", "contains": "Name: Moor killer", "reply": found("Black Shuck", 6, SHUCK_QUOTE)},
    {"purpose": "identity", "contains": "Name: Masked patron", "reply": found("Tide Warden", 6, WARDEN_QUOTE)},
    {"purpose": "identity", "reply": {"answer": None}},
    {"purpose": "resolve", "contains": "Name: Wayfinder",
     "reply": {"same": True, "canonical_name": "Wayfinder", "reason": "Both are Maren Tull's heirloom instrument."}},
    {"purpose": "resolve", "contains": "Name: Grey-cloaked courier", "reply": judged("Dovric Hallam")},
    {"purpose": "resolve", "contains": "Name: Drowned sailor", "reply": judged("Corwin Ashby")},
    {"purpose": "resolve", "contains": "Name: Tarnished key", "reply": judged("Harbour Key")},
    {"purpose": "resolve", "contains": "Name: Moor killer", "reply": judged("Black Shuck")},
    {"purpose": "resolve", "contains": "no one else can hold it.\n\nENTRY A\nName: Masked patron",
     "reply": {"same": False, "canonical_name": "", "reason": SEAT_REASON}},
    {"purpose": "resolve", "contains": "descends into as a vessel", "reply": {"same": False, "canonical_name": "", "reason": VESSEL_REASON}},
    {"purpose": "resolve", "reply": {"same": False, "canonical_name": "", "reason": "Different."}},
    {"purpose": "reveal", "contains": "ENTRY B: Wayfinder", "reply": {"chapter": 5, "quote": COMPASS_QUOTE}},
    {"purpose": "reveal", "reply": {"chapter": None, "quote": ""}},
]


class Town:
    def __init__(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=CACHE)
        self.root = Path(self.tmp.name)
        self.workdir = self.root / "run"
        (self.workdir / "chapters").mkdir(parents=True)
        (self.workdir / "state").mkdir()
        for n, (title, text) in {**CHAPTERS, **UNREAD}.items():
            (self.workdir / "chapters" / f"{n:04d}.txt").write_text(text, encoding="utf-8")
        for n, (title, text) in CHAPTERS.items():
            extraction = {"synopsis": text.split(".")[0] + ".", **EXTRACTIONS[n], "relations": []}
            (self.workdir / "state" / f"{n:04d}.json").write_text(
                json.dumps({"chapter": n, "title": title, "extraction": extraction}), encoding="utf-8")
        (self.workdir / "chapters.json").write_text(json.dumps(
            [{"index": n, "title": title, "words": len(text.split())} for n, (title, text) in {**CHAPTERS, **UNREAD}.items()]), encoding="utf-8")
        (self.workdir / "script.json").write_text(json.dumps({"replies": REPLIES}), encoding="utf-8")
        (self.workdir / "book.json").write_text(json.dumps({"title": "Town", "backend": {"name": "fake", "script": "script.json"}}),
                                                encoding="utf-8")
        (self.workdir / "corrections.json").write_text(json.dumps({"entries": [
            {"name": "Hooded watcher", "not_same_as": ["Wayfinder"], "why": "A watcher is not an instrument."}]}), encoding="utf-8")
        (self.workdir / "build.json").write_text(json.dumps({"stages": {}}), encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("ANNALIST_")}
        self.env.update(stub_claude(self.root, "", 1))

    def run(self, *args):
        proc = subprocess.run([sys.executable, "-m", "annalist", *args], cwd=ROOT, env=self.env, capture_output=True, text=True,
                              timeout=120)
        if proc.returncode:
            raise AssertionError(f"annalist {args[0]} exited {proc.returncode}:\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
        return proc

    def json(self, name):
        return json.loads((self.workdir / name).read_text(encoding="utf-8"))

    def close(self):
        self.tmp.cleanup()


class IdentifyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.town = Town()
        cls.town.run("resolve", str(cls.town.workdir), "--jobs", "1")
        cls.town.run("export", str(cls.town.workdir), str(cls.town.workdir / "site"))
        cls.pairs = cls.town.json("merges.json")["pairs"]
        cls.wiki = cls.town.json("site/data/wiki.json")
        cls.entry = {e["name"]: e for e in cls.wiki["entities"]}
        cls.id = {e["name"]: e["id"] for e in cls.wiki["entities"]}

    @classmethod
    def tearDownClass(cls):
        cls.town.close()

    def pair(self, a, b):
        return [d for d in self.pairs if {d["a"], d["b"]} == {a, b}]

    def entities(self, until):
        return load_states(self.town.workdir, until=until).entities

    def site(self, *views):
        return site_views(self.town.workdir / "site" / "data" / "wiki.json", *views)

    def searched(self, page):
        return [d for d in self.pairs if page in (d["a"], d["b"]) and "identity-search" in d["rules"]]

    def test_a_page_the_search_identifies_merges_from_the_chapter_of_the_quote_that_shows_it(self):
        self.assertIn("Grey-cloaked courier", self.entities(2))
        self.assertNotIn("Grey-cloaked courier", self.entities(3))
        self.assertIn("Grey-cloaked courier", self.entities(3)["Dovric Hallam"]["aliases"])
        self.assertEqual(self.entry["Grey-cloaked courier"]["merged"], {"into": self.id["Dovric Hallam"], "chapter": 3})
        [pair] = self.searched("Grey-cloaked courier")
        self.assertEqual({pair["a"], pair["b"]}, {"Grey-cloaked courier", "Dovric Hallam"})
        self.assertEqual(pair["revealed"], {"chapter": 3, "quote": COURIER_QUOTE, "basis": "quote"})

    def test_the_search_sees_only_the_chapters_read(self):
        [pair] = self.searched("Drowned sailor")
        self.assertEqual({pair["a"], pair["b"]}, {"Drowned sailor", "Corwin Ashby"})
        self.assertEqual(pair["revealed"], {"chapter": 6, "quote": SAILOR_QUOTE, "basis": "quote"})
        self.assertEqual(self.entry["Drowned sailor"]["merged"], {"into": self.id["Corwin Ashby"], "chapter": 6})

    def test_a_thing_known_by_a_description_is_identified_too(self):
        [pair] = self.searched("Tarnished key")
        self.assertTrue(pair["same"])
        self.assertEqual(pair["revealed"], {"chapter": 6, "quote": KEY_QUOTE, "basis": "quote"})
        self.assertIn("Tarnished key", self.entities(5))
        self.assertIn("Tarnished key", self.entities(6)["Harbour Key"]["aliases"])

    def test_an_implied_identity_stays_apart_and_is_offered_as_a_dated_lead(self):
        self.assertIn("Veiled singer", self.entities(5))
        self.assertNotIn("merged", self.entry["Veiled singer"])
        self.assertNotIn("possibly", self.entities(3)["Veiled singer"])
        self.assertEqual(self.entities(4)["Veiled singer"]["possibly"], [{"name": "Isolde Fane", "chapter": 4, "quote": SINGER_QUOTE}])
        self.assertEqual(self.entry["Veiled singer"]["possibly"], [{"id": self.id["Isolde Fane"], "chapter": 4, "quote": SINGER_QUOTE}])

    def test_a_quote_the_chapter_does_not_hold_identifies_no_one(self):
        self.assertNotIn("merged", self.entry["Ashen clerk"])
        self.assertNotIn("possibly", self.entry["Ashen clerk"])
        self.assertEqual(self.searched("Ashen clerk"), [])

    def test_an_answer_naming_the_page_itself_or_no_page_identifies_no_one(self):
        for page in ("Limping beggar", "Old man"):
            self.assertNotIn("merged", self.entry[page], page)
            self.assertEqual(self.searched(page), [], page)

    def test_an_answer_of_another_kind_of_entry_goes_to_the_judge_and_merges_when_it_agrees(self):
        [pair] = self.searched("Moor killer")
        self.assertEqual({pair["a"], pair["b"]}, {"Moor killer", "Black Shuck"})
        self.assertTrue(pair["same"])
        self.assertEqual(pair["revealed"], {"chapter": 6, "quote": SHUCK_QUOTE, "basis": "quote"})
        self.assertIn("Moor killer", self.entities(5))
        self.assertEqual(self.entry["Moor killer"]["merged"], {"into": self.id["Black Shuck"], "chapter": 6})

    def test_an_answer_a_correction_keeps_apart_from_the_page_identifies_no_one(self):
        self.assertNotIn("merged", self.entry["Hooded watcher"])
        self.assertEqual(self.searched("Hooded watcher"), [])

    def test_the_judge_is_told_that_a_vessel_a_being_descends_into_is_not_that_being(self):
        [pair] = self.searched("Pale lady on the stair")
        self.assertEqual((pair["same"], pair["reason"]), (False, VESSEL_REASON))
        self.assertIn("Pale lady on the stair", self.entities(6))
        [other] = self.pair("Harbour gong", "Tide bell")
        self.assertEqual(other["reason"], "Different.")

    def test_the_judge_is_told_that_one_who_seeks_a_rank_is_not_that_rank(self):
        [pair] = self.searched("Masked patron")
        self.assertEqual(({pair["a"], pair["b"]}, pair["same"], pair["reason"]), ({"Masked patron", "Tide Warden"}, False, SEAT_REASON))
        self.assertNotIn("merged", self.entry["Masked patron"])

    def test_descriptors_are_marked_nameless_and_named_entries_are_not(self):
        for name in ("Grey-cloaked courier", "Veiled singer", "Limping beggar", "Ashen clerk", "Hooded watcher"):
            self.assertTrue(self.entry[name].get("nameless"), name)
        for name in ("Maren Tull", "Dovric Hallam", "Isolde Fane", "Wayfinder", "Brass compass"):
            self.assertNotIn("nameless", self.entry[name])

    def test_two_things_one_owner_holds_are_compared_and_merged_from_the_revealing_chapter(self):
        [pair] = self.pair("Brass compass", "Wayfinder")
        self.assertIn("same-holder: Maren Tull", pair["rules"])
        self.assertEqual(pair["revealed"], {"chapter": 5, "quote": COMPASS_QUOTE, "basis": "quote"})
        self.assertEqual(self.entry["Brass compass"]["merged"], {"into": self.id["Wayfinder"], "chapter": 5})
        self.assertIn("Brass compass", self.entities(4))

    def test_two_things_named_in_one_sentence_in_two_chapters_are_compared(self):
        [pair] = self.pair("Harbour gong", "Tide bell")
        self.assertIn("co-mentioned", pair["rules"])
        self.assertFalse(pair["same"])

    def test_an_entry_whose_summary_says_it_is_probably_another_is_compared_with_it(self):
        self.assertTrue(any("hedged-identity" in d["rules"] for d in self.pair("Hooded watcher", "Pell Quarry")))

    @unittest.skipIf(NODE is None, "node is not installed")
    def test_the_site_shows_the_lead_only_from_its_chapter(self):
        singer = self.id["Veiled singer"]
        pages = self.site(f"{singer}@3", f"{singer}@4")
        self.assertNotIn("Possibly", pages[f"{singer}@3"])
        self.assertNotIn("Isolde Fane", pages[f"{singer}@3"])
        later = pages[f"{singer}@4"]
        self.assertIn("Possibly", later)
        self.assertIn(f'data-ent="{self.id["Isolde Fane"]}"', later)
        self.assertIn("implied, ch 4", later)
        self.assertIn("would not say where she had learned it", later)

    @unittest.skipIf(NODE is None, "node is not installed")
    def test_the_category_page_lists_unnamed_figures_after_the_named_entries(self):
        pages = self.site("route:cat:character@2", "route:cat:character@3")
        early, later = pages["route:cat:character@2"]["html"], pages["route:cat:character@3"]["html"]
        head = early.index("Unnamed figures")
        self.assertLess(early.index("Maren Tull"), head)
        self.assertGreater(early.index("Grey-cloaked courier"), head)
        self.assertGreater(early.index("Limping beggar"), head)
        self.assertNotIn("Grey-cloaked courier", later)
        self.assertGreater(later.index("Veiled singer"), later.index("Unnamed figures"))


if __name__ == "__main__":
    unittest.main()

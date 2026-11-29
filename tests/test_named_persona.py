import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from annalist.state import load_states
from tests.test_backends import stub_claude

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "tests" / "data" / "cache"

PAPERS = "Serrin Vale paid the forger in silver. The new papers said his name was Grey Lantern."
BRIDGE = "The Masked Rider stopped Count Orvell on the bridge and took his purse."
MARKET = "Old Fenwick limped through the market, and Serrin Vale watched him from the inn."

CHAPTERS = {
    1: ("The Maps", "Serrin Vale sold maps in the lower town. Serrin Vale drew the coast by hand. Serrin Vale kept a grey horse. "
                    "Count Orvell taxed every stall. Count Orvell owned the bridge. Count Orvell feared the moor.\n"),
    2: ("The Bridge", f"{BRIDGE} Nobody saw his face.\n"),
    3: ("The Papers", f"{PAPERS} Grey Lantern rode out at dusk. {MARKET}\n"),
    4: ("The Coach", "Grey Lantern robbed a coach on the moor road. Old Fenwick sold a mule.\n"),
    5: ("The Return", "Serrin Vale came home with mud on his boots. Count Orvell rode to the abbey.\n"),
}


def entry(name, summary, *aliases):
    return {"name": name, "type": "character", "aliases": [{"name": a, "unique": True} for a in aliases], "summary": summary}


def fact(entity, claim, quote):
    return {"entity": entity, "claim": claim, "quotes": [quote], "asserted_by": "narrator", "status": "stated"}


EXTRACTIONS = {
    1: {"entities": [entry("Serrin Vale", "A map seller."), entry("Count Orvell", "The count who taxes the town.")],
        "facts": [fact("Serrin Vale", "Serrin Vale sells maps.", "Serrin Vale sold maps in the lower town."),
                  fact("Serrin Vale", "Serrin Vale draws the coast.", "Serrin Vale drew the coast by hand."),
                  fact("Serrin Vale", "Serrin Vale keeps a grey horse.", "Serrin Vale kept a grey horse."),
                  fact("Count Orvell", "Count Orvell taxes the stalls.", "Count Orvell taxed every stall."),
                  fact("Count Orvell", "Count Orvell owns the bridge.", "Count Orvell owned the bridge."),
                  fact("Count Orvell", "Count Orvell fears the moor.", "Count Orvell feared the moor.")]},
    2: {"entities": [entry("Masked Rider", "A robber on the bridge.")],
        "facts": [fact("Masked Rider", "The Masked Rider robs Count Orvell.", BRIDGE)]},
    3: {"entities": [entry("Grey Lantern", "A rider at dusk."), entry("Old Fenwick", "A limping man in the market.")],
        "facts": [fact("Grey Lantern", "Grey Lantern rides out at dusk.", "Grey Lantern rode out at dusk."),
                  fact("Old Fenwick", "Old Fenwick limps through the market.", MARKET)]},
    4: {"entities": [entry("Grey Lantern", "A coach robber."), entry("Old Fenwick", "A mule seller.")],
        "facts": [fact("Grey Lantern", "Grey Lantern robs a coach.", "Grey Lantern robbed a coach on the moor road.")]},
    5: {"entities": [entry("Serrin Vale", "A map seller who rides as a robber.", "Grey Lantern", "Old Fenwick"),
                     entry("Count Orvell", "The count.", "Masked Rider")],
        "facts": [fact("Serrin Vale", "Serrin Vale comes home.", "Serrin Vale came home with mud on his boots.")]},
}

REPLIES = [
    {"purpose": "reveal", "contains": "ENTRY A: Grey Lantern", "reply": {"chapter": 3, "quote": PAPERS}},
    {"purpose": "reveal", "contains": "ENTRY A: Old Fenwick", "reply": {"chapter": 1, "quote": "Serrin Vale sold maps in the lower town."}},
    {"purpose": "reveal", "reply": {"chapter": None, "quote": ""}},
    {"purpose": "resolve", "reply": {"same": False, "canonical_name": "", "reason": "Different."}},
    {"purpose": "identify", "reply": {"candidate": "", "basis": "none", "same_individual": False, "chapter": None, "quote": "", "reason": "No."}},
    {"purpose": "suspect", "reply": {"basis": "none", "same_individual": False, "chapter": None, "quote": "", "reason": "No."}},
]


class Moor:
    def __init__(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=CACHE)
        self.root = Path(self.tmp.name)
        self.workdir = self.root / "run"
        (self.workdir / "chapters").mkdir(parents=True)
        (self.workdir / "state").mkdir()
        for n, (title, text) in CHAPTERS.items():
            (self.workdir / "chapters" / f"{n:04d}.txt").write_text(text, encoding="utf-8")
            extraction = {"synopsis": text.split(".")[0] + ".", **EXTRACTIONS[n], "relations": []}
            (self.workdir / "state" / f"{n:04d}.json").write_text(
                json.dumps({"chapter": n, "title": title, "extraction": extraction}), encoding="utf-8")
        for name, data in (("chapters.json", [{"index": n, "title": t, "words": len(x.split())} for n, (t, x) in CHAPTERS.items()]),
                           ("script.json", {"replies": REPLIES}), ("book.json", {"title": "Moor", "backend": {"name": "fake", "script": "script.json"}}),
                           ("build.json", {"stages": {}})):
            (self.workdir / name).write_text(json.dumps(data), encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("ANNALIST_")}
        self.env.update(stub_claude(self.root, "", 1))

    def run(self, *args):
        proc = subprocess.run([sys.executable, "-m", "annalist", *args], cwd=ROOT, env=self.env, capture_output=True, text=True,
                              timeout=120)
        if proc.returncode:
            raise AssertionError(f"annalist {args[0]} exited {proc.returncode}:\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
        return proc

    def close(self):
        self.tmp.cleanup()


class NamedPersonaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.moor = Moor()
        cls.moor.run("resolve", str(cls.moor.workdir), "--jobs", "1")
        cls.joins = json.loads((cls.moor.workdir / "merges.json").read_text(encoding="utf-8")).get("joins", [])

    @classmethod
    def tearDownClass(cls):
        cls.moor.close()

    def at(self, until=None):
        return load_states(self.moor.workdir, until=until)

    def test_a_persona_the_read_joined_late_is_joined_from_the_chapter_whose_quote_shows_it(self):
        self.assertEqual([(j["name"], j["into"], j["chapter"], j["read"]) for j in self.joins], [("Grey Lantern", "Serrin Vale", 3, 5)])
        self.assertIsNone(self.at(2).resolve("Grey Lantern"))
        for n in (3, 4):
            kb = self.at(n)
            self.assertEqual(kb.resolve("Grey Lantern"), "Serrin Vale", n)
            self.assertNotIn("Grey Lantern", kb.entities, n)

    def test_the_whole_book_keeps_no_separate_page_for_a_persona_joined_where_it_is_named(self):
        parts = [a["name"] for a in self.at().entities["Serrin Vale"].get("absorbed", [])]
        self.assertNotIn("Grey Lantern", parts)

    def test_a_join_the_model_cannot_place_earlier_stays_where_the_read_made_it(self):
        self.assertIn("Masked Rider", self.at(4).entities)
        absorbed = {a["name"]: a["chapter"] for a in self.at().entities["Count Orvell"]["absorbed"]}
        self.assertEqual(absorbed, {"Masked Rider": 5})

    def test_a_reply_outside_the_persona_chapters_is_not_used(self):
        self.assertIn("Old Fenwick", self.at(4).entities)
        absorbed = {a["name"]: a["chapter"] for a in self.at().entities["Serrin Vale"]["absorbed"]}
        self.assertEqual(absorbed, {"Old Fenwick": 5})


if __name__ == "__main__":
    unittest.main()

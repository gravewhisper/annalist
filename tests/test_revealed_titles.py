import contextlib
import io
import json
import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

from annalist.export import build
from annalist.render import cmd_render

CHAPTER = ("Ilka met the warden at the gate, and the warden was silent. The lantern bearer spoke with a bodyguard, and the bodyguard "
           "nodded. The word warden is common here, and every warden and bodyguard knows it. The Warden rank is old. Corvin Hale bowed to Sarenne. The harbor slept and the harbor woke while the Harbor waited. "
           "Ysolda rode in grey. Ysolde laughed, and Ysolde sang, and Ysolde slept. "
           "Mirela Danescu read the tide for a reader, and Madam Mirela said the tide reader must rest. Oskar trimmed the lamp "
           "while the lamp warden slept. Brenna Stone sat on a stone, and the stone was cold as any stone. ")


def seed(root):
    named = {1: [{"name": "Lantern bearer in the crypt", "type": "character", "aliases": []},
                 {"name": "Miss Bodyguard", "type": "character", "aliases": []},
                 {"name": "Bodyguard by the door", "type": "character", "aliases": []},
                 {"name": "Mr. Q", "type": "character", "aliases": []},
                 {"name": "Warden", "type": "rank", "aliases": []},
                 {"name": "Tide Reader expert", "type": "character", "aliases": []},
                 {"name": "Lamp warden by the stair", "type": "character", "aliases": []},
                 {"name": "Keeper in the cellar", "type": "character", "aliases": []},
                 {"name": "Rider in grey", "type": "character", "aliases": []}],
             2: [{"name": "Rider in grey", "type": "character", "aliases": ["Ysolda"]},
                 {"name": "Tide Reader expert", "type": "character", "aliases": ["Mirela", "Madam Mirela", "Tide Reader Madam Mirela"]},
                 {"name": "Lamp warden by the stair", "type": "character", "aliases": ["Lamp Warden Oskar", "Oskar"]},
                 {"name": "Keeper in the cellar", "type": "character", "aliases": ["Brenna", "Brenna Stone"]}],
             3: [{"name": "Rider in grey", "type": "character", "aliases": ["Ysolde"]},
                 {"name": "Lantern bearer in the crypt", "type": "character", "aliases": ["Corvin Hale", "Corvin"]},
                 {"name": "Miss Bodyguard", "type": "character", "aliases": ["Sarenne", "Miss Sarenne"]},
                 {"name": "The Harbor", "type": "character", "aliases": ["Mr. Harbor"]}],
             4: [{"name": "Mr. Q", "type": "character", "aliases": ["Warden"]},
                 {"name": "Tide Reader expert", "type": "character", "aliases": ["Mirela Danescu"]}]}
    (root / "state").mkdir()
    (root / "chapters").mkdir()
    for n in range(1, 5):
        (root / "chapters" / f"{n:04d}.txt").write_text(CHAPTER, encoding="utf-8")
        (root / "state" / f"{n:04d}.json").write_text(json.dumps({"chapter": n, "extraction": {"synopsis": "", "entities": named.get(n, [])}}), encoding="utf-8")
    merge = {"a": "Miss Bodyguard", "b": "Bodyguard by the door", "canonical": "Miss Bodyguard", "same": True,
             "revealed": {"basis": "text", "chapter": 2}}
    (root / "merges.json").write_text(json.dumps({"pairs": [merge]}), encoding="utf-8")
    (root / "chapters.json").write_text(json.dumps([{"index": n, "title": str(n)} for n in range(1, 5)]), encoding="utf-8")
    (root / "book.json").write_text(json.dumps({"title": "T"}), encoding="utf-8")


class RevealedTitles(unittest.TestCase):
    def pages(self, corrections=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed(root)
            if corrections:
                (root / "corrections.json").write_text(json.dumps({"entries": corrections}), encoding="utf-8")
            return {(e["name"], e["type"]): e for e in build(root, {})[1]["entities"]}

    def test_descriptor_page_takes_the_real_name_from_its_reveal_chapter(self):
        page = self.pages()[("Corvin Hale", "character")]
        self.assertEqual(page["name_chapter"], 3)
        self.assertEqual(page["aliases"][0]["name"], "Lantern bearer in the crypt")
        self.assertEqual(page["aliases"][0]["chapter"], 1)

    def test_a_described_page_is_unnamed_only_until_its_real_name_is_known(self):
        pages = self.pages()
        self.assertEqual(pages[("Corvin Hale", "character")].get("named_from"), 3)
        self.assertTrue(pages[("Corvin Hale", "character")].get("nameless"))
        self.assertNotIn("named_from", pages[("Keeper in the cellar", "character")] if ("Keeper in the cellar", "character") in pages else {})

    def test_a_revealed_name_is_titled_by_the_spelling_the_book_uses_most_and_the_first_spelling_stands_in_before_it(self):
        page = self.pages()[("Ysolde", "character")]
        self.assertEqual((page["name_chapter"], page["named_from"]), (3, 2))
        self.assertEqual(page["aliases"], [{"name": "Ysolda", "chapter": 2}, {"name": "Rider in grey", "chapter": 1}])

    def test_page_with_absorbed_descriptor_takes_the_real_name(self):
        page = self.pages()[("Sarenne", "character")]
        self.assertEqual(page["name_chapter"], 3)
        self.assertIn("Miss Bodyguard", [a["name"] for a in page["aliases"]])

    def test_an_honorific_on_a_common_word_is_not_a_real_name(self):
        self.assertIn(("The Harbor", "character"), self.pages())

    def test_a_stated_full_name_is_the_title_over_a_form_with_a_role_and_descriptor_before_the_name(self):
        page = self.pages()[("Mirela Danescu", "character")]
        self.assertEqual(page["name_chapter"], 4)
        self.assertEqual({a["name"]: a["chapter"] for a in page["aliases"]},
                         {"Tide Reader expert": 1, "Mirela": 2, "Madam Mirela": 2, "Tide Reader Madam Mirela": 2})

    def test_the_plain_name_is_the_title_over_a_descriptor_before_it_when_no_full_name_is_stated(self):
        page = self.pages()[("Oskar", "character")]
        self.assertEqual(page["name_chapter"], 2)
        self.assertIn("Lamp Warden Oskar", [a["name"] for a in page["aliases"]])

    def test_a_surname_that_is_also_a_common_word_stays_in_the_title(self):
        self.assertIn(("Brenna Stone", "character"), self.pages())

    def test_a_title_row_naming_the_revealed_name_shows_that_name_only_from_its_chapter(self):
        page = self.pages([{"name": "Tide Reader expert", "title": "Mirela Danescu", "title_chapter": 4}])[("Mirela Danescu", "character")]
        self.assertEqual(page["name_chapter"], 4)
        self.assertEqual({a["name"]: a["chapter"] for a in page["aliases"]},
                         {"Tide Reader expert": 1, "Mirela": 2, "Madam Mirela": 2, "Tide Reader Madam Mirela": 2})

    def test_a_title_row_keeps_the_page_s_earlier_name_from_the_chapter_that_name_was_known(self):
        page = self.pages([{"name": "Tide Reader expert", "title": "Mirela of the Tides", "title_chapter": 3}])[("Mirela of the Tides", "character")]
        self.assertEqual(page["name_chapter"], 3)
        self.assertEqual({a["name"]: a["chapter"] for a in page["aliases"]},
                         {"Tide Reader expert": 1, "Mirela": 2, "Madam Mirela": 2, "Tide Reader Madam Mirela": 2, "Mirela Danescu": 4})

    def test_rank_word_alias_is_not_the_title_and_keeps_its_own_chapter(self):
        pages = self.pages()
        page = pages[("Mr. Q", "character")]
        self.assertEqual(page["name_chapter"], 1)
        self.assertEqual({a["name"]: a["chapter"] for a in page["aliases"]}, {"Warden": 4})
        self.assertIn(("Warden", "rank"), pages)


QUOTES = ["The word warden is common here, and every warden and bodyguard knows it.", "The Warden rank is old.",
          "The harbor slept and the harbor woke while the Harbor waited.", "Oskar trimmed the lamp while the lamp warden slept.",
          "Brenna Stone sat on a stone, and the stone was cold as any stone."]
ARCS = [{"name": "Gate", "start": 1, "end": 2}, {"name": "Tide", "start": 3, "end": 4}]
TITLE = {"name": "Tide Reader expert", "title": "Mirela of the Tides", "title_chapter": 3}


def written_about(*subjects):
    return {"replies": [r for s in subjects for r in (
        {"purpose": "summary", "contains": f'page about "{s}"', "reply": {"summary": f"Summary of {s}."}},
        {"purpose": "history", "contains": f'History of "{s}"', "reply": {"paragraph": f"History of {s}."}})]}


def named_by_a_merge(root):
    for n in (3, 4):
        path = root / "state" / f"{n:04d}.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state["extraction"]["entities"] = [e for e in state["extraction"]["entities"] if e["name"] != "Tide Reader expert"]
        state["extraction"]["entities"].append({"name": "Mirela Danescu", "type": "character", "aliases": []})
        path.write_text(json.dumps(state), encoding="utf-8")
    merges = json.loads((root / "merges.json").read_text(encoding="utf-8"))
    merges["pairs"].append({"a": "Tide Reader expert", "b": "Mirela Danescu", "canonical": "Tide Reader expert", "same": True,
                            "revealed": {"basis": "text", "chapter": 4}})
    (root / "merges.json").write_text(json.dumps(merges), encoding="utf-8")


@contextlib.contextmanager
def prose_run(merged=False):
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if not k.startswith("ANNALIST_")}, clear=True):
        root = Path(tmp)
        seed(root)
        if merged:
            named_by_a_merge(root)
        for n, entity in ((1, "Tide Reader expert"), (4, "Tide Reader expert"), (1, "Mr. Q")):
            path = root / "state" / f"{n:04d}.json"
            state = json.loads(path.read_text(encoding="utf-8"))
            state["extraction"].setdefault("facts", []).extend(
                {"entity": entity, "claim": f"{entity} kept watch {k}.", "quotes": [q]} for k, q in enumerate(QUOTES))
            path.write_text(json.dumps(state), encoding="utf-8")
        (root / "arcs.json").write_text(json.dumps({"volumes": [{"arcs": ARCS}]}), encoding="utf-8")
        (root / "book.json").write_text(json.dumps({"title": "T", "backend": {"name": "fake", "script": "script.json"}}), encoding="utf-8")
        (root / "script.json").write_text(json.dumps(written_about("Mirela Danescu", "Tide Reader expert", "Mr. Q")), encoding="utf-8")
        yield root


def render(root):
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_render(Namespace(workdir=str(root), until=None, html=False, jobs=1))
    page = next(e for e in build(root, {})[1]["entities"] if "Tide Reader expert" in [e["name"], *(a["name"] for a in e["aliases"])])
    return {"summary": page["summary"]["text"], "summaries": [(s["chapter"], s["text"]) for s in page["summaries"]],
            "history": [(h["arc"], h["shown"], h["text"]) for h in page["history"]]}


def calls(root):
    path = root / "calls.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


class RevealedProse(unittest.TestCase):
    def test_a_described_page_s_prose_uses_the_description_before_the_reveal_and_the_real_name_from_it(self):
        with prose_run() as root:
            self.assertEqual(render(root), {
                "summary": "Summary of Mirela Danescu.",
                "summaries": [(1, "Summary of Tide Reader expert."), (4, "Summary of Mirela Danescu.")],
                "history": [("Gate", 2, "History of Tide Reader expert."), ("Tide", 4, "History of Mirela Danescu.")]})

    def test_a_described_page_that_absorbs_a_named_page_uses_that_name_in_its_prose_from_the_merge(self):
        with prose_run(merged=True) as root:
            self.assertEqual(render(root), {
                "summary": "Summary of Mirela Danescu.",
                "summaries": [(1, "Summary of Tide Reader expert."), (4, "Summary of Mirela Danescu.")],
                "history": [("Gate", 2, "History of Tide Reader expert."), ("Tide", 4, "History of Mirela Danescu.")]})

    def test_a_described_page_s_markdown_heading_uses_the_name_its_prose_uses_at_each_chapter(self):
        with prose_run() as root:
            for until in (2, None):
                with contextlib.redirect_stdout(io.StringIO()):
                    cmd_render(Namespace(workdir=str(root), until=until, html=False, jobs=1))
            early = (root / "wiki-ch0002" / "character" / "tide-reader-expert.md").read_text(encoding="utf-8")
            late = (root / "wiki" / "character" / "tide-reader-expert.md").read_text(encoding="utf-8")
            index = (root / "wiki" / "index.md").read_text(encoding="utf-8")
        self.assertEqual(early.splitlines()[0], "# Tide Reader expert")
        self.assertNotIn("Mirela Danescu", early)
        self.assertEqual(late.splitlines()[0], "# Mirela Danescu")
        self.assertIn("Tide Reader expert", late.splitlines()[2])
        self.assertIn("[Mirela Danescu](character/tide-reader-expert.md)", index)

    def test_a_title_row_rewrites_its_page_s_prose_from_its_chapter_and_asks_nothing_about_other_paragraphs(self):
        with prose_run() as root:
            render(root)
            asked = len(calls(root))
            (root / "corrections.json").write_text(json.dumps({"entries": [TITLE]}), encoding="utf-8")
            (root / "script.json").write_text(json.dumps(written_about(TITLE["title"])), encoding="utf-8")
            prose = render(root)
            again = calls(root)[asked:]
        self.assertEqual(prose, {
            "summary": "Summary of Mirela of the Tides.",
            "summaries": [(1, "Summary of Tide Reader expert."), (4, "Summary of Mirela of the Tides.")],
            "history": [("Gate", 2, "History of Tide Reader expert."), ("Tide", 4, "History of Mirela of the Tides.")]})
        self.assertEqual(sorted(c["purpose"] for c in again), ["history", "summary", "summary"])


if __name__ == "__main__":
    unittest.main()

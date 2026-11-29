import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from annalist.backends import load_settings
from annalist.book import load_book
from annalist.files import read_jsonl, write_json
from annalist.state import Knowledge
from annalist.survey import book_problems, generate_book

BAD = {"power_system": "Lamplighters keep the harbour lamps.",
       "power_types": [{"type": "lamplighter", "description": "a keeper of the harbour lamps"},
                       {"type": "relic", "description": "an object holding old harbour magic"}],
       "extra_fields": [{"name": "gender", "description": "male or female"}],
       "power_keywords": ["lamp"]}

GOOD = {"power_system": "Lamplighters keep the harbour lamps.",
        "power_types": [{"type": "relic", "parent": "artifact", "description": "an object holding old harbour magic"}],
        "extra_fields": [{"name": "guild rank", "description": "the character's rank in the Lamplighters' Guild",
                          "values": ["Apprentice", "Keeper", "Master"]}],
        "power_keywords": ["lamp"], "timeline_kind": "flashback", "timeline_note": "Chapter two is set nine winters ago."}


def harbour_kb():
    kb = Knowledge()
    for name, etype in (("Tomas Hale", "lamplighter"), ("Odile Marr", "lamplighter"), ("Bram Ostrow", "lamplighter"),
                        ("Salt Ledger", "relic"), ("Ines Varro", "character")):
        kb.upsert_entity({"name": name, "type": etype, "summary": f"{name} of Corvel Quay"}, 1)
    for i, (entity, speaker) in enumerate((("Salt Ledger", "Tomas Hale"), ("Salt Ledger", "Odile Marr"),
                                           ("Ines Varro", "Bram Ostrow")), 1):
        kb.facts.append({"id": f"F{i}", "entity": entity, "chapter": 1, "claim": "a claim", "quotes": [],
                         "asserted_by": speaker, "status": "stated", "timeline": "main"})
    kb.synopses[1] = "The harbour lamp goes dark, and the Lamplighters' Guild meets."
    return kb


class BookGenerationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.workdir = Path(tmp.name)
        (self.workdir / "chapters").mkdir()
        (self.workdir / "chapters" / "0001.txt").write_text("The harbour lamp went dark. The Lamplighters' Guild had an Apprentice, a Keeper "
                                                            "and a Master, and the Harbourmaster kept the Lady of the Quay waiting.\n", encoding="utf-8")
        write_json(self.workdir / "chapters.json", [{"index": 1, "title": "The Missing Page"}])
        write_json(self.workdir / "source.json", {"complete": True, "complete_evidence": "THE END"})
        write_json(self.workdir / "book.json", {"backend": {"name": "fake", "script": "script.json"}})
        patcher = mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if not k.startswith("ANNALIST_")}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def script(self, *replies):
        write_json(self.workdir / "script.json", {"replies": [{"purpose": "book", "reply": r} for r in replies]})

    def calls(self):
        return read_jsonl(self.workdir / "calls.jsonl")

    def test_a_power_type_of_people_is_rejected_and_the_retry_gives_a_valid_book(self):
        self.script(BAD, GOOD)
        kb = harbour_kb()
        generate_book(self.workdir, kb, kb)
        calls = self.calls()
        self.assertEqual([c["mode"] for c in calls], ["original", "revise"])
        self.assertIn('power type "lamplighter" holds people: 3 of its 3 entries so far speak', calls[0]["error"])
        self.assertIn('extra field "gender" repeats the general field "sex"', calls[0]["error"])
        self.assertIn("timeline_kind must be one of loop, flashback, linear", calls[0]["error"])
        self.assertIsNone(calls[1]["error"])
        book = load_book(self.workdir)
        self.assertEqual(book["power_types"], {"relic": {"parent": "artifact", "description": "an object holding old harbour magic"}})
        self.assertEqual(book["field_values"], {"guild_rank": ["Apprentice", "Keeper", "Master"]})
        self.assertEqual((book["timeline_kind"], book["complete"]), ("flashback", True))
        self.assertEqual(load_settings(self.workdir).backend, "fake")

    def test_a_cached_reply_that_fails_validation_is_revised_not_reused(self):
        self.script(GOOD)
        kb = harbour_kb()
        generate_book(self.workdir, kb, kb)
        cached = next((self.workdir / "cache").glob("book-*.json"))
        write_json(cached, {"purpose": "book", "backend": "fake", "model": "fake", "reply": BAD})
        generate_book(self.workdir, kb, kb)
        self.assertEqual([c["mode"] for c in self.calls()], ["original", "revise"])
        self.assertEqual(json.loads(cached.read_text(encoding="utf-8"))["reply"], GOOD)

    def test_a_regenerated_book_keeps_the_extra_fields_the_workdir_already_had(self):
        self.script(GOOD)
        kb = harbour_kb()
        generate_book(self.workdir, kb, kb)
        kb.synopses[2] = "Tomas is buried."
        renamed = {**GOOD, "extra_fields": [
            {"name": "keeper class", "description": "the class of keeper", "values": ["Keeper", "Master"]},
            {"name": "lamp colour", "description": "the colour of the lamp the character keeps"}]}
        self.script(renamed)
        generate_book(self.workdir, kb, kb)
        book = load_book(self.workdir)
        self.assertEqual(book["extra_fields"], {"guild_rank": "the character's rank in the Lamplighters' Guild",
                                                "lamp_colour": "the colour of the lamp the character keeps"})
        self.assertEqual(book["field_values"]["guild_rank"], ["Apprentice", "Keeper", "Master"])

    def test_a_kept_field_that_repeats_a_general_field_is_dropped(self):
        write_json(self.workdir / "book.json", {"backend": {"name": "fake", "script": "script.json"},
                                                "extra_fields": {"gender": "male or female"}})
        self.script(GOOD)
        kb = harbour_kb()
        generate_book(self.workdir, kb, kb)
        self.assertEqual(list(load_book(self.workdir)["extra_fields"]), ["guild_rank"])

    def test_extra_fields_that_track_the_same_thing_are_rejected(self):
        reply = {**GOOD, "extra_fields": GOOD["extra_fields"] + [
            {"name": "rank", "description": "the character's rank, such as Keeper (Lamp)", "values": []}]}
        self.assertIn('extra fields "guild_rank" and "rank" track the same thing', book_problems(reply, Knowledge()))

    def test_a_workdir_book_with_overlapping_fields_keeps_the_first_and_its_class_names(self):
        write_json(self.workdir / "book.json", {"backend": {"name": "fake", "script": "script.json"}, "extra_fields": {
            "guild_rank": "the character's rank and lamp, written as 'Rank, Lamp'",
            "rank": {"description": "the rank", "values": ["Apprentice", "Keeper"]}}})
        loaded = load_book(self.workdir)
        self.assertEqual(list(loaded["extra_fields"]), ["guild_rank"])
        self.assertEqual(loaded["field_values"]["guild_rank"], ["Apprentice", "Keeper"])
        self.script({**GOOD, "extra_fields": [{"name": "rank", "description": "the rank", "values": ["Apprentice", "Keeper"]}]})
        kb = harbour_kb()
        generate_book(self.workdir, kb, kb)
        stored = json.loads((self.workdir / "book.json").read_text(encoding="utf-8"))["extra_fields"]
        self.assertEqual(stored, {"guild_rank": {"description": "the character's rank and lamp, written as 'Rank, Lamp'",
                                                 "values": ["Apprentice", "Keeper"]}})

    def test_a_type_without_a_general_type_as_parent_is_asked_again_and_the_parent_is_kept(self):
        orphan = {**GOOD, "power_types": [{"type": "relic", "description": "an object holding old harbour magic"},
                                          {"type": "tide", "parent": "weather", "description": "a tide the lamps are lit for"},
                                          {"type": "keeper", "parent": "character", "description": "a lamp keeper of the quay"}]}
        self.script(orphan, GOOD)
        kb = harbour_kb()
        generate_book(self.workdir, kb, kb)
        error = self.calls()[0]["error"]
        self.assertIn('power type "relic" needs a parent, the general type it is a kind of: one of place, organization, artifact', error)
        self.assertIn('power type "tide" needs a parent', error)
        self.assertIn('power type "keeper" has the parent "character", so its entries would be people', error)
        self.assertNotIn('"relic"', self.calls()[1]["error"] or "")
        stored = json.loads((self.workdir / "book.json").read_text(encoding="utf-8"))["power_types"]
        self.assertEqual(stored, {"relic": {"parent": "artifact", "description": "an object holding old harbour magic"}})

    def test_a_type_described_as_a_kind_of_person_is_rejected_before_any_entries_exist(self):
        reply = {**GOOD, "power_types": [{"type": "mutant", "description": "A person whose body was warped by an elixir"}]}
        self.assertIn('power type "mutant" is described as a kind of person', book_problems(reply, Knowledge()))
        self.assertIsNone(book_problems(GOOD, Knowledge()))

    def test_a_rank_type_that_says_who_holds_its_ranks_is_not_a_kind_of_person(self):
        def rank(description):
            return {**GOOD, "rank_word": "", "power_types": GOOD["power_types"] + [
                {"type": "wick", "parent": "concept", "description": description}]}
        for description in ("A named rank of the Lamp Order, such as Ember or Warden, given to people and harbour spirits alike",
                            "A named rank of the Lamp Order held by people who passed the tide trial"):
            self.assertIsNone(book_problems(rank(description), Knowledge()), description)
        for description in ("A person who keeps one of the harbour lamps", "One of the people who keep the harbour lamps"):
            self.assertIn('power type "wick" is described as a kind of person', book_problems(rank(description), Knowledge()))

    def test_a_possessive_of_a_name_the_material_writes_is_not_unseen(self):
        reply = {**GOOD, "power_system": "Keepers of the Guild’s lamps and the Quay's relics."}
        self.assertIsNone(book_problems(reply, Knowledge(), "The Lamplighters' Guild meets on the Quay at dusk."))
        self.assertIn("the reply names Quay", book_problems(reply, Knowledge(), "The Lamplighters' Guild meets at dusk."))

    def test_a_type_refused_as_a_kind_of_person_is_told_how_to_keep_named_ranks(self):
        reply = {**GOOD, "power_types": [{"type": "wick", "parent": "concept", "description": "Someone who has reached a named rank"}]}
        self.assertIn("If its entries are the named ranks themselves, keep the type, set rank_word, and describe the ranks",
                      book_problems(reply, Knowledge()))


    def test_a_type_described_as_its_own_kind_or_a_second_kind_is_rejected(self):
        def society(description):
            return {**GOOD, "power_types": [{"type": "secret society", "parent": "organization", "description": description}]}
        widened = society("a society that keeps its members hidden, or a guild that keeps the harbour records")
        catch_all = society("a society that keeps its members hidden, such as the Veiled Hand, or any group of the quay")
        self.assertIn('power type "secret society" is described as more than one kind', book_problems(widened, Knowledge()))
        self.assertIn('power type "secret society" is described as more than one kind', book_problems(catch_all, Knowledge()))
        self.assertIsNone(book_problems(society("a society that keeps its members hidden, such as a cellar club, a dock cabal, "
                                                "or a night choir"), Knowledge()))

    def test_a_type_that_names_a_part_of_an_example_as_an_example_is_rejected(self):
        def order(description):
            return {**GOOD, "power_types": [{"type": "order", "parent": "organization", "description": description}]}
        self.assertIn('power type "order" gives a part of one of its examples as an example',
                      book_problems(order("a sacred order that keeps fires, such as the Kiln Order and its Ember Watch"), Knowledge()))
        self.assertIn('power type "order" gives a part of one of its examples as an example',
                      book_problems(order("a sacred order, such as the Kiln Order with its harbour Ember Watch"), Knowledge()))
        self.assertIsNone(book_problems(order("a sacred order that keeps fires and its own guards, such as the Kiln Order"), Knowledge()))
        self.assertIsNone(book_problems(order("a sacred order, such as the Kiln Order and the Ash Order"), Knowledge()))

    def test_a_novel_without_powers_is_asked_what_its_fan_wiki_tracks_and_keeps_that_field(self):
        ordinary = {"power_system": "Characters are ranked by the titles of the harbour gentry.", "power_types": [],
                    "extra_fields": [{"name": "title", "description": "the character's title as the text gives it",
                                      "values": ["Harbourmaster", "Lady of the Quay"]}],
                    "power_keywords": ["harbourmaster", "lady", "title"], "timeline_kind": "linear", "timeline_note": "In order."}
        write_json(self.workdir / "script.json", {"replies": [
            {"purpose": "book", "contains": "never the only one: a fan wiki may track a character's cultivation stage or power class, "
                                            "but also a noble title or social rank", "reply": ordinary}]})
        generate_book(self.workdir, Knowledge(), Knowledge())
        book = load_book(self.workdir)
        self.assertEqual((book["power_types"], book["field_values"]), ({}, {"title": ["Harbourmaster", "Lady of the Quay"]}))
        self.assertEqual(book["power_keywords"], ["harbourmaster", "lady", "title"])

    def test_an_extra_field_with_no_keywords_to_find_it_is_rejected(self):
        reply = {**GOOD, "power_keywords": []}
        self.assertIn("power_keywords is empty", book_problems(reply, Knowledge()))
        self.assertIsNone(book_problems({**reply, "extra_fields": []}, Knowledge()))

    def test_an_extra_field_that_joins_a_general_field_to_another_fact_is_rejected(self):
        reply = {**GOOD, "extra_fields": [{"name": "guild rank or affiliation", "description": "the rank, or else the guild"}]}
        self.assertIn('extra field "guild rank or affiliation" joins the general field "affiliation"', book_problems(reply, Knowledge()))
    def test_an_extra_field_whose_values_are_forms_of_address_is_rejected(self):
        address = {**GOOD, "extra_fields": [{"name": "social title", "description": "how the character is addressed",
                                             "values": ["Mr.", "Mrs.", "Miss", "Dr.", "Sir"]}]}
        self.assertIn('extra field "social title" lists forms of address', book_problems(address, Knowledge()))
        ranks = {**GOOD, "extra_fields": [{"name": "title", "description": "the noble title", "values": ["Sir", "Baron", "Count"]}]}
        self.assertIsNone(book_problems(ranks, Knowledge()))

    def test_a_name_the_material_never_mentions_is_rejected_as_outside_knowledge(self):
        material = "The Lamplighters' Guild names an Apprentice, a Keeper and a Master. The lamp burns."
        outside = {**GOOD, "power_types": [{"type": "relic", "parent": "artifact", "description": "an object such as the Crown of Zorvath"}]}
        self.assertIn("Zorvath", book_problems(outside, Knowledge(), material))
        self.assertIsNone(book_problems(GOOD, Knowledge(), material))


if __name__ == "__main__":
    unittest.main()

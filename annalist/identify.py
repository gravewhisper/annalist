import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .files import log
from .llm import cached_llm, LLMError
from .names import is_stub, name_pattern, names_of, short_names
from .text import chapter_text, locate_quote


POSSESSION = ("One who takes over, controls, possesses, or inhabits another being (a possessed host, a puppet or marionette) or impersonates "
              "another real person is not that other, and neither is one who meets, resembles, serves, recognizes, or is mistaken for them. "
              "A body that a being possesses, controls, or descends into as a vessel is not that being either. "
              "A rank, title, office, or position, including one that someone can become, take, or inherit, is not a being who holds, "
              "seeks, or once held it, even when the text names the being by it; a title and a being are one only when the title is "
              "just a name for that one being and no one else can hold it.")


SEARCHES = 7
HITS = 8
PASSAGE_CHARS = 800
BASES = ("explicit", "implied")


@dataclass(frozen=True)
class Finding:
    page: str
    answer: str
    basis: str
    chapter: int
    quote: str


SEARCH_PROMPT = """A wiki built from a novel has the page below. A reader wrote it chapter by chapter, so the page may be a description used before the book named someone (such as "the gray-eyed inspector"), a title, a nickname, a persona or false name, or another name of a person, place, or thing that the wiki also has under its real name. Find out from the novel's text who or what this page turns out to be.

PAGE
{card}

You can search the novel's text, chapters 1 to {last}, with SQLite FTS5 queries: words, "exact phrases", AND, OR, NOT, NEAR(word1 word2, 10), and prefix*. Words are stemmed. Each search returns up to {hits} passages with their chapter.

Rules:
- Answer with the name the book gives this person or thing only when the text shows that this page is that one under another name, title, or description. Copy one or two sentences exactly from a search result as the quote that shows it, and give that result's chapter.
- "explicit": the quote states or plainly shows it. "implied": the quote suggests it, but the text you found does not confirm it.
- {possession}
- Answer null when the page is its own person or thing with no other name in the book, or when the text you found does not show who it is.
{history}
This is turn {turn} of {turns}. {ask}"""

ANSWER = """{"answer": "<name as the book gives it>" or null, "basis": "explicit" or "implied", "chapter": <chapter number>, "quote": "<one or two sentences copied exactly>"}"""
ASK_SEARCH = f"""Reply with one JSON object: either {{"search": "<FTS5 query>"}} to search again, or {ANSWER} when you are done."""
ASK_ANSWER = f"""Searching is over. Reply with one JSON object: {ANSWER}."""


def entity_card(kb, name, facts, other):
    e = kb.entities[name]
    mentions = name_pattern(names_of(kb.entities[other]))
    ordered = sorted(facts, key=lambda f: (not mentions.search(f["claim"]), f["chapter"]))
    shown = sorted(ordered[:6], key=lambda f: f["chapter"])
    lines = [f"Name: {e['name']}", f"Aliases: {', '.join(e['aliases']) or 'none'}",
             f"Chapters: {e['first_chapter']} to {e['last_chapter']}", f"Summary: {e['summary'] or 'none'}",
             f"Facts ({len(shown)} of {len(facts)}):"]
    for f in shown:
        lines.append(f"- ch{f['chapter']}: {f['claim']}" + (f' Quote: "{f["quotes"][0]}"' if f["quotes"] else ""))
    return "\n".join(lines)


def has_fts5():
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("create virtual table probe using fts5(text)")
        return True
    except sqlite3.OperationalError:
        return False


def passages(text):
    window = []
    for para in (p.strip() for p in text.split("\n")):
        if para:
            window.append(para)
        if window and sum(map(len, window)) >= PASSAGE_CHARS:
            yield "\n".join(window)
            window = []
    if window:
        yield "\n".join(window)


class Passages:
    def __init__(self, path, texts):
        self.path = Path(path)
        digest = hashlib.sha1(json.dumps({n: hashlib.sha1(t.encode()).hexdigest() for n, t in texts.items()}).encode()).hexdigest()
        if self.digest() != digest:
            self.build(texts, digest)

    def digest(self):
        try:
            with closing(sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)) as db:
                return db.execute("select digest from meta").fetchone()[0]
        except sqlite3.Error:
            return None

    def build(self, texts, digest):
        part = self.path.with_name(self.path.name + ".part")
        part.unlink(missing_ok=True)
        with closing(sqlite3.connect(part)) as db:
            db.execute("create virtual table passages using fts5(chapter unindexed, text, tokenize='porter unicode61')")
            db.executemany("insert into passages values (?, ?)", ((n, p) for n, text in texts.items() for p in passages(text)))
            db.execute("create table meta (digest text)")
            db.execute("insert into meta values (?)", (digest,))
            db.commit()
        os.replace(part, self.path)

    def search(self, query):
        try:
            with closing(sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)) as db:
                rows = db.execute("select chapter, snippet(passages, 1, '', '', '…', 48) from passages where passages match ? "
                                  "order by rank limit ?", (query, HITS)).fetchall()
        except sqlite3.Error as exc:
            return f"(query error: {exc})"
        return "\n".join(f"- ch{c}: \"{' '.join(s.split())}\"" for c, s in rows) or "(no results)"


class Search:
    def __init__(self, workdir, kb, by_entity, index):
        self.workdir, self.kb, self.by_entity, self.index = workdir, kb, by_entity, index
        self.last = max(kb.synopses)

    def problem(self, page, final):
        def check(reply):
            if "answer" not in reply:
                if final:
                    return "searching is over; reply with an answer object"
                return None if isinstance(reply.get("search"), str) and reply["search"].strip() else 'reply with {"search": ...} or {"answer": ...}'
            if reply["answer"] is None:
                return None
            if reply.get("basis") not in BASES:
                return f"basis must be one of {', '.join(BASES)}"
            n = reply.get("chapter")
            if not isinstance(n, int) or n not in self.kb.synopses:
                return f"chapter {n!r} is not a chapter from 1 to {self.last}"
            text = chapter_text(str(self.workdir), n)
            found = locate_quote(text, str(reply.get("quote") or ""))
            if not (found["ok"] and found["span"]):
                return f"the quote is not in chapter {n}; copy one or two adjacent sentences exactly from a search result"
            answer = self.kb.resolve(str(reply["answer"]))
            if answer is None:
                return f"no wiki page is titled or aliased \"{reply['answer']}\""
            if answer == page:
                return f"\"{reply['answer']}\" is this page itself; answer null if it has no other name"
            around = text[max(0, found["span"][0] - 1000):found["span"][1] + 1000]
            if not name_pattern(names_of(self.kb.entities[answer]) + short_names(self.kb, answer)).search(around):
                return f"the text around the quote in chapter {n} does not name {answer}"
            return None
        return check

    def identify(self, page):
        card = entity_card(self.kb, page, self.by_entity.get(page, []), page)
        history, turn = "", 1
        try:
            while True:
                final = turn > SEARCHES
                reply = cached_llm(self.workdir, "identity", SEARCH_PROMPT.format(
                    card=card, last=self.last, hits=HITS, possession=POSSESSION, history=history, turn=turn, turns=SEARCHES + 1,
                    ask=ASK_ANSWER if final else ASK_SEARCH), check=self.problem(page, final))
                if "answer" in reply:
                    break
                history += f"\nSEARCH {turn}: {reply['search']}\n{self.index.search(reply['search'])}\n"
                turn += 1
        except LLMError:
            return None
        if reply["answer"] is None:
            return None
        return Finding(page, self.kb.resolve(reply["answer"]), reply["basis"], reply["chapter"], str(reply["quote"]))


def identify_pages(workdir, kb, by_entity, settled, pool):
    pages = sorted(n for n, e in kb.entities.items() if is_stub(e) and n not in settled)
    if not pages or not kb.synopses:
        return []
    if not has_fts5():
        log(workdir, "  identity search skipped: this Python's sqlite3 has no FTS5")
        return []
    texts = {n: chapter_text(str(workdir), n) for n in sorted(kb.synopses)}
    search = Search(workdir, kb, by_entity, Passages(Path(workdir) / "passages.db", texts))
    kept = []
    for f in filter(None, pool.map(search.identify, pages)):
        if kb.kept_apart(f.page, f.answer):
            print(f"{'DROPPED':<34} {f.page} -> {f.answer}: kept apart")
        else:
            kept.append(f)
    return kept

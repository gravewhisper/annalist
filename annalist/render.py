import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .backends import load_settings
from .book import load_book
from .corrections import correct_profiles, EVERY_CORRECTION, kept_deaths
from .files import read_json, volume_word, write_atomic
from .families import wording_key
from .llm import cached_llm, must_hit, UNLIMITED
from .names import display_names, name_key, plural, slug
from .pages import PageName, read_pages
from .profile import page_profiles
from .state import load_states, timeline_line, timeline_role, timeline_tag, UNRESOLVED
from .status import current_status, kb_appearances, spoken_appearances
from .template import PROFILE_FIELDS, PROFILE_LISTS, SECTIONS
from .text import chapter_text, mention_quote, verified_quotes
from .tiers import tier_at, TIER_HEADINGS, TIER_ORDER


SUMMARY_PROMPT = """Write the opening paragraph of a wiki page about "{name}" ({type}) from a novel, using ONLY the facts below, which come from the chapters read so far. Do not add anything from outside knowledge. Keep what characters merely believe or suspect clearly marked as belief, not fact. Three to six sentences, plain prose, no headings.

Known aliases: {aliases}

Facts (chapter, status, asserted by, claim):
{facts}

Reply with one JSON object: {{"summary": "..."}}
"""


SUMMARY_TIMELINE_RULE = """
Some facts carry a timeline tag in brackets. A fact tagged erased happened only in a timeline that was later undone: mention it only as such, never as the present state. A fact tagged flashback, vision, or alternate holds only for that past or scene, not the present.
"""


def tagged_lines(rows, timelines, until, line):
    tags = [timeline_tag(timelines, r.get("timeline", "main"), until) for r in rows]
    return "\n".join(line(r, f" [{tag}]" if tag else "") for r, tag in zip(rows, tags)), any(tags)


def fact_line(f, tag):
    return f"- ch{f['chapter']}, {f['status']}, {f['asserted_by']}{tag}: {f['claim']}"


def subject(page, chapter, aliases=()):
    name = page.at(chapter)
    if name_key(name) == name_key(page.entry):
        return page.entry, aliases
    known = [page.entry] if page.knows(page.entry, chapter) else []
    return name, [a for a in known + list(aliases) if name_key(a) != name_key(name)]


def summary_prompt(entity, facts, timelines, until, page, aliases=None):
    lines, tagged = tagged_lines(facts, timelines, until, fact_line)
    name, aliases = subject(page, until, entity["aliases"] if aliases is None else aliases)
    prompt = SUMMARY_PROMPT.format(name=name, type=entity["type"], aliases=", ".join(aliases) or "none", facts=lines)
    return prompt + SUMMARY_TIMELINE_RULE if tagged else prompt


def page_facts(entity, facts):
    later = {a["name"]: a["chapter"] for a in entity.get("absorbed", [])}
    return sorted((f for f in facts if not (f.get("filed") in later and f["chapter"] < later[f["filed"]])), key=lambda f: f["chapter"])


def named_aliases(entity, text, until):
    later = {name_key(n) for a in entity.get("absorbed", []) if a["chapter"] > until for n in [a["name"]] + a["aliases"]}
    return [a for a in entity["aliases"] if name_key(a) not in later and re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", text)]


def checkpoint_prompts(entity, facts, timelines, page, first=3):
    own = page_facts(entity, facts)
    prompts, k = {}, first
    while k < len(own):
        c = own[k - 1]["chapter"]
        upto = [f for f in own if f["chapter"] <= c]
        aliases = named_aliases(entity, " ".join(x for f in upto for x in [f["claim"], *f["quotes"]]), c)
        prompts.setdefault(c, summary_prompt(entity, upto, timelines, c, page, aliases))
        k *= 2
    return prompts


HISTORY_PROMPT = """Write one section of the History of "{name}", a character in a novel, for a fan wiki: what this character did and what happened to them during the story arc "{arc}" (chapters {start} to {end}), and what those chapters reveal about their past and their feelings. Use ONLY the facts and relations below, which come from those chapters. One paragraph of two to six sentences of plain past-tense prose, in story order. Keep each fact or relation that tells the character's past before these chapters, such as their family, upbringing, or how they came to their power or role, and each feeling or love for someone that one states: tell it where the chapter that reveals it falls, in the words of the facts. Cite the chapter of each claim inline as (ch N). Keep what characters merely believe or suspect clearly marked as belief. Do not add anything from outside knowledge.

Known aliases: {aliases}

Facts (chapter, status, asserted by, claim):
{facts}

Relations (chapter, source, relation, target):
{relations}

Reply with one JSON object: {{"paragraph": "..."}}
"""


HISTORY_MIN_FACTS = 5


def relation_line(r, tag):
    ends = [(r.get("filed") or {}).get(end, r[end]) for end in ("source", "target")]
    detail = f" {r['detail']}" if r.get("detail") else ""
    return f"- ch{r['chapter']}{tag}: {ends[0]} {r['type']} {ends[1]}{detail}"


def history_prompts(entity, facts, relations, arcs, timelines, page):
    own = [f for f in page_facts(entity, facts) if f.get("quote_ok")]
    later = {a["name"]: a["chapter"] for a in entity.get("absorbed", [])}
    ties = sorted((r for r in relations if r.get("quote_ok") and any(
        r[end] == entity["name"] and not ((r.get("filed") or {}).get(end) in later and r["chapter"] < later[r["filed"][end]])
        for end in ("source", "target"))), key=lambda r: r["chapter"])
    prompts = []
    for arc in arcs:
        inside = [f for f in own if arc["start"] <= f["chapter"] <= arc["end"]]
        if len(inside) < HISTORY_MIN_FACTS:
            continue
        rels = [r for r in ties if arc["start"] <= r["chapter"] <= arc["end"]]
        fact_text, fact_tagged = tagged_lines(inside, timelines, arc["end"], fact_line)
        rel_text, rel_tagged = tagged_lines(rels, timelines, arc["end"], relation_line)
        name, aliases = subject(page, arc["end"], named_aliases(entity, " ".join(x for row in inside + rels for x in [row.get("claim", ""), *row["quotes"]]), arc["end"]))
        prompt = HISTORY_PROMPT.format(name=name, arc=arc["name"], start=arc["start"], end=arc["end"],
                                       aliases=", ".join(aliases) or "none", facts=fact_text, relations=rel_text or "none")
        prompts.append((arc, prompt + SUMMARY_TIMELINE_RULE if fact_tagged or rel_tagged else prompt))
    return prompts


def reader_parts(entity):
    return [a for a in entity.get("absorbed", []) if a.get("by") == "reader"]


def filed_under(name, facts, relations):
    own = [f for f in facts if f.get("filed") == name]
    ties = [{**r, **{end: name for end in ("source", "target") if (r.get("filed") or {}).get(end) == name}} for r in relations
            if name in (r.get("filed") or {}).values()]
    return own, ties


def kept_prompts(part, facts, relations, arcs, timelines, until, page):
    own, ties = filed_under(part["name"], facts, relations)
    entity = {"name": part["name"], "type": part["type"], "aliases": part["aliases"]}
    enough = len(own) >= 3
    return {"summary": summary_prompt(entity, own, timelines, until, page) if enough else None,
            "summaries": {c: p for c, p in checkpoint_prompts(entity, own, timelines, page).items() if c < part["chapter"]} if enough else {},
            "history": [(arc, p) for arc, p in history_prompts(entity, own, ties, arcs, timelines, page) if arc["end"] < part["chapter"]]
            if part["type"] == "character" else []}


ARCS_FILE = "arcs.json"


def closed_arcs(workdir, until):
    volumes = read_json(Path(workdir) / ARCS_FILE, {"volumes": []})["volumes"]
    return [a for v in volumes for a in v["arcs"] if a["end"] <= until]


def chapter_refs(numbers, lo, hi, link):
    valid = sorted({n for n in numbers if isinstance(n, int) and lo <= n <= hi}) if isinstance(numbers, list) else []
    return ", ".join(link(n) for n in valid)


UNCLEAR_NOTE = " *(not answered by the end)*"


def ending_groups(opens):
    verdict = {q["id"]: q.get("ending", {}).get("verdict") for q in opens}
    implied = [q for q in opens if verdict[q["id"]] == "answered-implicitly"]
    loose = [q for q in opens if verdict[q["id"]] == "dropped-thread"]
    mysteries = sorted((q for q in opens if q not in implied and q not in loose), key=lambda q: (verdict[q["id"]] != "left-open", q["id"]))
    return implied, mysteries, loose


def volume_markdown(spec, kb, paths, chapter_link, power_types, word):
    lo, hi, page = spec["from"], spec["to"], spec["page"]

    def link(n):
        return f"[{n}]({chapter_link(n, 1).split('](', 1)[1]}"

    def entity(name):
        for key in dict.fromkeys([name_key(name), name_key(re.sub(r"\s*\(.*?\)", "", name))]):
            people = [k for k, e in kb.entities.items()
                      if e["type"] == "character" and key in map(name_key, [e["name"]] + e["aliases"])]
            canonical = (people or [kb.resolve(key)])[0]
            if canonical in paths:
                return f"[{name}](../{paths[canonical]}.md)"
        return name

    def item_list(rows):
        return [f"- {r}" for r in rows] + [""] if rows else ["None.", ""]

    lines = [f"# {spec['name']}", "", f"*Chapters {lo} to {hi}. Built only from chapters 1 to {hi}.*", "",
             "## Overview", "", str(page.get("overview") or "").strip(), "", "## Plot summary", ""]
    for a in spec["arcs"]:
        lines += [f"### {a['name']}", "", f"*Chapters {link(a['start'])} to {link(a['end'])}.*", "", a["summary"], ""]
    facts = {f["id"]: f for f in kb.facts}
    lines += ["## Key events", ""]
    for e in spec.get("key_events") or []:
        lines.append(f"- {e['event']} (ch {chapter_refs(e['chapters'], lo, hi, link)})")
        quote = next((facts[i]["quotes"][0] for i in e["facts"] if i in facts and facts[i]["quotes"]), "")
        lines += [blockquote(quote), ""] if quote else []
    if not spec.get("key_events"):
        lines += ["None.", ""]
    lines += ["## Deaths", ""]
    deaths = kept_deaths(kb, spec.get("deaths") or [])
    for d in deaths:
        flag = "" if d["quote_ok"] else " **[quote not found in chapter]**"
        revived = f" Revived in ch {link(d['revived'])}." if d.get("revived") else ""
        lines.append(f"- **{entity(d['name'])}** (ch {link(d['chapter'])}): {d['circumstances']}{revived}{flag}")
        lines += [blockquote(d["quotes"][0]), ""] if d["quotes"] else []
    if not deaths:
        lines += ["None.", ""]
    lines += ["## Character development", ""]
    lines += item_list([f"**{entity(c.get('character', ''))}**: {c.get('development', '')} (ch {chapter_refs(c.get('chapters'), lo, hi, link)})"
                        for c in page.get("character_development") or [] if isinstance(c, dict)])
    introduced = sorted((e for e in kb.entities.values() if lo <= e["first_chapter"] <= hi), key=lambda e: (e["first_chapter"], e["name"]))
    lines += ["## Characters introduced", ""]
    lines += item_list([f"{entity(e['name'])} (ch {link(e['first_chapter'])}): {e['summary']}" for e in introduced if e["type"] == "character"])
    world = [f"{entity(e['name'])} *{e['type']}* (ch {link(e['first_chapter'])}): {e['summary']}" for e in introduced if e["type"] in power_types]
    if world:
        lines += ["## World introduced", ""] + item_list(world)
    base = slug(spec["name"])
    resolved = [q for q in kb.questions.values() if q["status"] == "resolved" and lo <= q["resolved_chapter"] <= hi]
    _, threads, loose = ending_groups([q for q in kb.questions.values() if q["status"] in UNRESOLVED])
    lines += ["## Mysteries and open threads", "",
              f"- [Mysteries raised and resolved]({base}-mysteries.md): {len(resolved)} payoffs",
              f"- [Threads left open at {word} end]({base}-threads.md): {len(threads)} questions"
              + (f", {len(loose)} loose ends" if loose else ""), ""]
    mysteries = [f"# {spec['name']}: mysteries raised and resolved", "", f"[Back to {spec['name']}]({base}.md)", ""]
    mysteries += item_list([f"**{q['question']}** Raised in ch {link(q['chapter'])}, resolved in ch {link(q['resolved_chapter'])}: {q['answer']} *Payoff:* {q.get('payoff', '')}"
                            for q in resolved])
    open_lines = [f"# {spec['name']}: threads left open", "", f"[Back to {spec['name']}]({base}.md)", ""]
    for q in threads:
        note = UNCLEAR_NOTE if q.get("ending", {}).get("verdict") == "unclear" else ""
        open_lines.append(f"- {q['question']} (raised in ch {link(q['chapter'])}){note}")
        open_lines += [f"- *Lead from ch {link(l['chapter'])}:* {l['text']}" for l in q["leads"]]
    if not threads:
        open_lines.append("None.")
    if loose:
        open_lines += ["", f"## Loose ends ({len(loose)})", ""]
        open_lines += [f"- {q['question']} (raised in ch {link(q['chapter'])})" for q in loose]
    return {f"volumes/{base}.md": (spec["name"], "\n".join(lines)),
            f"volumes/{base}-mysteries.md": (f"{spec['name']}: mysteries", "\n".join(mysteries)),
            f"volumes/{base}-threads.md": (f"{spec['name']}: open threads", "\n".join(open_lines))}


def blockquote(text):
    return "\n".join("> " + line if line else ">" for line in text.splitlines())


PERSONALITY_PROMPT = """Write the Personality section of a fan-wiki page about "{name}", a character in a novel, using ONLY the evidence below (chapter, trait, quote). One paragraph of three to five sentences in plain prose. Cite the chapter of each claim inline as (ch N). Do not add anything the evidence does not show and nothing from outside the novel.

{evidence}

Reply with one JSON object: {{"paragraph": "..."}}
"""


APPEARANCE_PROMPT = """Write the Appearance section of a fan-wiki page about "{name}", a character in a novel, using ONLY the evidence below (chapter, description, quote). One short paragraph of two to four sentences in plain prose. Lead with the lasting features: build, height, hair, eyes, face, skin, and scars or other marks. Mention clothing, an injury, or a look seen in one scene only as a note dated to that scene, such as "At a banquet she wore a pale dress (ch 12)." Cite the chapter of each claim inline as (ch N). Do not add anything the evidence does not show and nothing from outside the novel.

{evidence}

Reply with one JSON object: {{"paragraph": "..."}}
"""


@dataclass(frozen=True)
class Written:
    purpose: str
    prompt: str
    least: int


WRITTEN = {"appearance": Written("appearance", APPEARANCE_PROMPT, 2),
           "personality_evidence": Written("personality", PERSONALITY_PROMPT, 1)}


def visible(observations, until):
    return [o for o in observations if o.get("shown", o["chapter"]) <= until and o.get("quote_ok")]


def written_prompt(key, page, evidence):
    quoted = [o for o in evidence if o["quotes"]]
    if len(quoted) < WRITTEN[key].least:
        return None
    lines = "\n".join(f"- ch{o['chapter']}: {o['value']} | \"{o['quotes'][0]}\"" for o in quoted)
    name, _ = subject(page, max(o.get("shown", o["chapter"]) for o in evidence))
    return WRITTEN[key].prompt.format(name=name, evidence=lines)


def capitalized(value):
    return value[:1].upper() + value[1:]


def status_cell(status, link):
    if status.basis == "erased_death":
        return f"Alive (died only in an erased timeline, {link(status.chapter)})"
    if status.basis in ("spoke", "appeared"):
        cell = f"Alive (as of {link(status.chapter)}, inferred)"
        if status.erased_death:
            cell += f", died only in an erased timeline ({link(status.erased_death)})"
    else:
        cell = f"{capitalized(status.value)} ({link(status.chapter)})"
    if status.earlier:
        cell += ", previously " + ", ".join(f"{capitalized(o['value'])} ({link(o['chapter'])})" for o in status.earlier)
    return cell


def infobox_rows(profile, until, link, timelines, spoken, appeared=()):
    rows = []
    fields = [(PROFILE_FIELDS[k], k, profile["fields"].get(k, [])) for k in PROFILE_FIELDS]
    fields += [(k.replace("_", " ").capitalize(), k, v) for k, v in profile["extra"].items()]
    for label, key, observations in fields:
        if key == "status":
            status = current_status(observations, spoken, timelines, until, appeared)
            rows += [f"| **{label}** | {status_cell(status, link)} |"] if status else []
            continue
        shown = [o for o in visible(observations, until) if timeline_role(timelines.get(o.get("timeline", "main")), until) == "current"]
        if not shown:
            continue
        latest = shown[-1]
        earlier = []
        for o in reversed(shown[:-1]):
            if name_key(o["value"]) != name_key(latest["value"]) and all(name_key(o["value"]) != name_key(e["value"]) for e in earlier):
                earlier.append(o)
        cell = f"{capitalized(latest['value'])} ({link(latest['chapter'])})"
        if earlier:
            cell += ", previously " + ", ".join(f"{capitalized(o['value'])} ({link(o['chapter'])})" for o in earlier)
        rows.append(f"| **{label}** | {cell} |")
    return rows


def cited_chapters(text, until, link):
    return re.sub(r"\(ch ?(\d+)\)", lambda m: f"({link(int(m.group(1)))})" if int(m.group(1)) <= until else m.group(0), text)


def arc_histories(workdir, kb, by_entity, arcs, page):
    people = [n for n, e in kb.entities.items() if e["type"] == "character" and len(by_entity.get(n, [])) >= HISTORY_MIN_FACTS]
    wanted, ties = set(people), {}
    for r in kb.relations:
        for end in ("source", "target"):
            if r[end] in wanted:
                ties.setdefault(r[end], []).append(r)
    for r in {id(r): r for rows in ties.values() for r in rows}.values():
        r.update(verified_quotes(workdir, r["chapter"], r["quotes"]))
    return [(n, arc, prompt) for n in people
            for arc, prompt in history_prompts(kb.entities[n], by_entity[n], ties.get(n, []), arcs, kb.timelines, page(n))]


def profile_sections(profile, written, until, link, timelines, spoken, appeared=()):
    lines = []
    rows = infobox_rows(profile, until, link, timelines, spoken, appeared)
    if rows:
        lines += ["| | |", "|---|---|"] + rows + [""]
    for key, title in PROFILE_LISTS.items():
        shown = visible(profile["lists"].get(key, []), until)
        if not shown:
            continue
        lines += [f"## {title}", ""]
        if written.get(key):
            lines += [cited_chapters(written[key], until, link), "", f"<details><summary>The evidence ({len(shown)})</summary>", ""]
        for o in shown:
            tag = timeline_tag(timelines, o.get("timeline", "main"), until)
            lines.append(f"- {o['value']} ({link(o['chapter'])})" + (f" *({tag})*" if tag else ""))
            for q in o["quotes"][:1]:
                lines += [blockquote(q), ""]
        if written.get(key):
            lines += ["</details>", ""]
    return lines


def group_relations(rows, role):
    groups = {}
    for r in rows:
        key = (r["source"], wording_key(r["type"]), r["target"], wording_key(r["detail"]),
               "" if role(r) == "current" else r.get("timeline", "main"))
        groups.setdefault(key, []).append(r)
    return list(groups.values())


def md_inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: f'<a href="{re.sub(r"[.]md$", ".html", m.group(2))}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)


def md_to_html(markdown, title):
    body, para, quote, items, table = [], [], [], [], []

    def flush():
        if table:
            cells = [[md_inline(c.strip()) for c in row.strip().strip("|").split("|")] for row in table
                     if not re.fullmatch(r"\|[\s|:-]*\|", row.strip()) and row.strip("| \t")]
            body.append('<table class="infobox">' + "".join(
                f"<tr><th>{r[0]}</th><td>{' | '.join(r[1:])}</td></tr>" for r in cells) + "</table>")
            table.clear()
        if para:
            body.append(f"<p>{md_inline(' '.join(para))}</p>")
            para.clear()
        if quote:
            body.append("<blockquote><p>" + "<br>".join(md_inline(q) for q in quote) + "</p></blockquote>")
            quote.clear()
        if items:
            body.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in markdown.splitlines():
        heading = re.match(r"(#{1,6}) (.*)", line)
        if line.startswith(("<details>", "</details>")):
            flush()
            body.append(line)
        elif heading:
            flush()
            level = len(heading.group(1))
            body.append(f"<h{level}>{md_inline(heading.group(2))}</h{level}>")
        elif line.startswith("|"):
            if para or quote or items:
                flush()
            table.append(line)
        elif line.startswith(">"):
            if para or items:
                q = list(quote)
                quote.clear()
                flush()
                quote.extend(q)
            quote.append(line[1:].strip())
        elif line.startswith("- "):
            if para or quote or table:
                flush()
            items.append(line[2:])
        elif not line.strip():
            flush()
        else:
            if quote or items or table:
                flush()
            para.append(line.strip())
    flush()
    style = ("body{max-width:46rem;margin:2rem auto;padding:0 1rem;font:16px/1.55 Georgia,serif;color:#222;background:#fdfcf8}"
             "blockquote{margin:.3rem 0 1rem 1rem;padding-left:.8rem;border-left:3px solid #ccc;color:#555}"
             "a{color:#2a5d9f}li{margin:.4rem 0}"
             ".infobox{float:right;margin:0 0 1rem 1rem;border:1px solid #ccc;background:#f4f1e8;font-size:14px;max-width:18rem;border-collapse:collapse}"
             ".infobox th,.infobox td{padding:.3rem .5rem;text-align:left;vertical-align:top;border-top:1px solid #ddd}")
    return (f"<!doctype html>\n<html><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title>"
            f"<style>{style}</style></head><body>\n" + "\n".join(body) + "\n</body></html>\n")


def known_names(entities, names, until):
    known = {}
    for k, e in entities.items():
        title = e.get("title") if e.get("title") and e["title"].get("chapter", e["first_chapter"]) <= until else None
        known[k] = names[k].at(until) if k in names else (title or {}).get("name", e.get("written", e["name"]))
    return known


@dataclass(frozen=True)
class Ask:
    purpose: str
    prompt: str
    page: str = field(compare=False)
    until: int | None = field(compare=False)


@dataclass
class View:
    """What a render as of `until` (None for the whole book) needs before it asks the model: the prompts and what the pages are built from."""
    workdir: Path
    until: int | None
    last: int
    kb: object
    names: dict
    profiles: dict
    by_entity: dict
    summaries: dict
    written: list
    histories: list
    unwritten: list
    problems: list

    def asks(self):
        return ([Ask("summary", p, n, self.until) for n, p in self.summaries.items()] + self.unwritten
                + [Ask(WRITTEN[key].purpose, p, n, self.until) for n, key, p in self.written]
                + [Ask("history", p, n, self.until) for n, _, p in self.histories])


def prepare(workdir, until):
    kb = load_states(workdir, until=until, ladders=True, corrections=EVERY_CORRECTION, only_mysteries=True)
    whole = kb if until is None else load_states(workdir, ladders=True, corrections=EVERY_CORRECTION, only_mysteries=True)
    pages = read_pages(workdir, whole)
    names = pages.names

    def page(name):
        return names.get(name) or PageName(name, name, 0, 0, [])

    last = until if until is not None else max(kb.synopses, default=0)
    profiles, missed = correct_profiles(whole, page_profiles(workdir, whole.entities.values(),
                                                             read_json(workdir / "profiles.json", {"characters": {}})["characters"]), whole.corrections)
    for f in kb.facts:
        f.update(verified_quotes(workdir, f["chapter"], f["quotes"]))
    by_entity = {}
    for f in kb.facts:
        by_entity.setdefault(f["entity"], []).append(f)
    arcs = closed_arcs(workdir, last)
    kept = {}
    for n, e in kb.entities.items():
        for part in reader_parts(e):
            ties = [r for r in kb.relations if n in (r["source"], r["target"])]
            for r in ties:
                r.update(verified_quotes(workdir, r["chapter"], r["quotes"]))
            key = pages.absorbed.keys.get((n, part["name"]), part["name"])
            kept[key] = kept_prompts(part, by_entity.get(n, []), ties, arcs, kb.timelines, last, page(key))
    written = [(n, key, prompt) for n, p in profiles.items() if n in kept or (n in kb.entities and kb.entities[n]["type"] == "character")
               for key in WRITTEN if (prompt := written_prompt(key, page(n), visible(p["lists"].get(key, []), last)))]
    needs_summary = [n for n in kb.entities if len(by_entity.get(n, [])) >= 3]
    unwritten = [Ask("summary", p, n, until) for n in needs_summary
                 for p in checkpoint_prompts(kb.entities[n], by_entity[n], kb.timelines, page(n)).values()]
    unwritten += [Ask("summary", p, n, until) for n, k in kept.items() for p in [k["summary"], *k["summaries"].values()] if p]
    unwritten += [Ask("history", p, n, until) for n, k in kept.items() for _, p in k["history"]]
    return View(workdir=workdir, until=until, last=last, kb=kb, names=names, by_entity=by_entity,
                profiles={k: v for k, v in profiles.items() if k in kb.entities},
                summaries={n: summary_prompt(kb.entities[n], by_entity[n], kb.timelines, last, page(n)) for n in needs_summary},
                written=written, histories=arc_histories(workdir, kb, by_entity, arcs, page), unwritten=unwritten,
                problems=(whole.problems + missed) if until is None else [])


def ask_all(workdir, asks, jobs, gate=UNLIMITED):
    settings = load_settings(workdir)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(cached_llm, workdir, a.purpose, a.prompt, settings=settings, gate=gate) for a in asks]
        try:
            for future in futures:
                future.result()
        except BaseException:
            for future in futures:
                future.cancel()
            raise


def render_targets(workdir, targets, jobs, html_pages):
    for until in targets:
        view = prepare(workdir, until)
        ask_all(workdir, view.asks(), jobs)
        write_view(view, must_hit(workdir), html_pages)


def cmd_render(args):
    render_targets(Path(args.workdir).resolve(), [args.until], args.jobs, args.html)


def write_view(view, reply, html_pages):
    workdir, kb, by_entity, profiles, until = view.workdir, view.kb, view.by_entity, view.profiles, view.last
    out_dir = workdir / (f"wiki-ch{view.until:04d}" if view.until is not None else "wiki")
    titles = {c["index"]: c["title"] for c in json.loads((workdir / "chapters.json").read_text(encoding="utf-8"))}
    summaries = {n: str(reply("summary", p).get("summary") or "").strip() for n, p in view.summaries.items()}
    written = {}
    for n, key, prompt in view.written:
        written.setdefault(n, {})[key] = str(reply(WRITTEN[key].purpose, prompt).get("paragraph") or "").strip()
    histories = {}
    for n, arc, prompt in view.histories:
        text = str(reply("history", prompt).get("paragraph") or "").strip()
        if text:
            histories.setdefault(n, []).append((arc, text))
    known = known_names(kb.entities, view.names, until)
    shown = display_names({k: {**e, "written": known[k]} for k, e in kb.entities.items()})
    spoken = spoken_appearances(kb.facts + kb.relations, lambda name, _: kb.resolve(name))
    appeared = kb_appearances(kb)
    bare = set(kb.bare_entities())
    paths, used = {}, set()
    for name, e in kb.entities.items():
        if name in bare:
            continue
        rel = f"{slug(e['type'])}/{slug(name)}"
        while rel in used:
            rel += "-x"
        used.add(rel)
        paths[name] = rel

    def chapter_link(n, depth):
        return f"[Ch {n}: {titles.get(n, n)}]({'../' * depth}../chapters/{n:04d}.txt)"

    def cite(n):
        return f"[ch {n}](../../chapters/{n:04d}.txt)"

    def role(row):
        return timeline_role(kb.timelines.get(row.get("timeline", "main")), until)

    def tag(row):
        text = timeline_tag(kb.timelines, row.get("timeline", "main"), until)
        return f" *({text})*" if text and role(row) != "erased" else ""

    def fact_lines(rows):
        lines = []
        for f in rows:
            flag = " **[quote not found in chapter]**" if not f["quote_ok"] else ""
            source = "narrator" if f["asserted_by"].lower() == "narrator" else f"according to {f['asserted_by']}"
            lines.append(f"- {chapter_link(f['chapter'], 1)}: {f['claim']} *({f['status']}, {source})*{tag(f)}{flag}")
            for q in f["quotes"]:
                lines += [blockquote(q), ""]
        return lines

    def relation_lines(rows, name):
        lines = []
        for group in group_relations(rows, role):
            r = group[0]
            ends = [f"[{shown[x]}](../{paths[x]}.md)" if x != name else shown[x] for x in (r["source"], r["target"])]
            chapters = ", ".join(chapter_link(c, 1) for c in sorted({g["chapter"] for g in group}))
            statuses = ", ".join(dict.fromkeys(g["status"] for g in group))
            detail = f" {r['detail']}" if r["detail"] else ""
            lines.append(f"- {ends[0]} *{r['type']}* {ends[1]}{detail} ({chapters}, {statuses}){tag(r)}")
        return lines

    pages = {}
    for name, e in kb.entities.items():
        if name in bare:
            continue
        facts = sorted(by_entity.get(name, []), key=lambda f: (f["chapter"], f["id"]))
        aka = [a for a in dict.fromkeys([e.get("written", e["name"])] + e["aliases"]) if name_key(a) != name_key(known[name])]
        lines = [f"# {shown[name]}", "",
                 f"*Type: {e['type']}. First seen: chapter {e['first_chapter']}."
                 + (f" Also known as: {', '.join(aka)}.*" if aka else "*"), "",
                 summaries.get(name) or e["summary"] or "No summary yet.", ""]
        if name in profiles:
            lines += profile_sections(profiles[name], written.get(name, {}), until, cite, kb.timelines, spoken.get(name, []), appeared.get(name, []))
        if histories.get(name):
            lines += ["## History", ""]
        for arc, text in histories.get(name, []):
            lines += [f"### {arc['name']}", "", f"*Chapters {arc['start']} to {arc['end']}.*", "", cited_chapters(text, until, cite), ""]
        rels = [r for r in kb.relations if name in (r["source"], r["target"])]
        erased = {}
        for row in facts + rels:
            if role(row) == "erased":
                erased.setdefault(row["timeline"], []).append(row)
        facts = [f for f in facts if role(f) != "erased"]
        rels = [r for r in rels if role(r) != "erased"]
        lines += [f"## {SECTIONS['facts']}", ""]
        if not facts:
            lines += ["No facts recorded yet.", ""]
        lines += fact_lines(facts)
        if rels:
            lines += [f"## {SECTIONS['relations']}", ""]
        lines += relation_lines(rels, name)
        if erased:
            lines += ["", f"## {SECTIONS['erased']}", ""]
        for tid in sorted(erased, key=lambda t: kb.timelines[t]["started"]):
            t = kb.timelines[tid]
            lines += [f"### {t['label'] or tid}", "", f"*Began in ch {t['started']}, undone in ch {t['erased']}.*", ""]
            lines += fact_lines([f for f in erased[tid] if "claim" in f])
            lines += relation_lines([r for r in erased[tid] if "claim" not in r], name)
        pages[paths[name] + ".md"] = (shown[name], "\n".join(lines))

    types = {}
    for name, e in kb.entities.items():
        types.setdefault(e["type"], []).append(name)
    index = [f"# Wiki as of chapter {until}", "",
             f"{len(paths)} entities, {len(kb.facts)} facts, {len(kb.questions)} questions. "
             f"Only chapters 1 to {until} are used, so nothing here spoils later chapters.", "",
             "[Chapter synopses](chapters/index.md) | [Open questions and payoffs](open-questions.md)"
             + (" | [Timelines](timelines.md)" if len(kb.timelines) > 1 else ""), ""]
    volumes = sorted((json.loads(p.read_text(encoding="utf-8")) for p in (workdir / "volumes").glob("*.json")), key=lambda v: (v["from"], v["to"]))
    volumes = [v for v in volumes if v["to"] <= until]
    if volumes:
        index += [f"## {plural(volume_word(workdir)).capitalize()}", ""]
    for v in volumes:
        index.append(f"- [{v['name']}](volumes/{slug(v['name'])}.md): chapters {v['from']} to {v['to']}")
        pages.update(volume_markdown(v, load_states(workdir, until=v["to"], ladders=True, corrections=EVERY_CORRECTION, only_mysteries=True), paths, chapter_link,
                                     load_book(workdir)["power_types"], volume_word(workdir)))
    if volumes:
        index.append("")
    for t in sorted(types, key=lambda t: (-len(types[t]), t)):
        full = [n for n in types[t] if n not in bare]
        index += [f"## {t} ({len(full)})", ""]
        for name in sorted(full, key=lambda n: (-len(by_entity.get(n, [])), n.lower())):
            index.append(f"- [{shown[name]}]({paths[name]}.md): {kb.entities[name]['summary']} ({len(by_entity.get(name, []))} fact{'' if len(by_entity.get(name, [])) == 1 else 's'})")
        minor = sorted((kb.entities[n] for n in types[t] if n in bare), key=lambda e: (e["first_chapter"], e["name"].lower()))
        if minor:
            index += ["", f"### Minor mentions ({len(minor)})", ""]
        for e in minor:
            quote = mention_quote(chapter_text(workdir, e["first_chapter"]), [e["name"]] + e["aliases"])
            index.append(f"- {shown[e['name']]} (ch {e['first_chapter']})" + (f": \"{quote}\"" if quote else ""))
        index.append("")
    pages["index.md"] = (f"Wiki as of chapter {until}", "\n".join(index))

    opens = [q for q in kb.questions.values() if q["status"] in UNRESOLVED]
    resolved = [q for q in kb.questions.values() if q["status"] == "resolved"]
    tiers = read_json(workdir / "tiers.json", {"questions": {}})["questions"]
    oq = [f"# Questions as of chapter {until}", ""]
    end = read_json(workdir / "ending.json", {"last": None})["last"]
    if end is not None and until >= end:
        answered = [q for q in resolved if q.get("found_by") == "ending"]
        implied, mysteries, loose = ending_groups(opens)
        resolved = [q for q in resolved if q not in answered]
        oq += [f"## Answered at the end ({len(answered) + len(implied)})", ""]
        for q in answered:
            oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}", blockquote(q["quote"]), "",
                   f"- *Answered in* {chapter_link(q['resolved_chapter'], 0)}: {q['answer']}", blockquote(q["resolve_quote"]), "",
                   f"- *Payoff:* {q.get('payoff', '')}", ""]
        for q in implied:
            oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}", blockquote(q["quote"]), "",
                   f"- *Answered by the story as a whole:* {q['ending']['answer']}", ""]
            for row in q["ending"]["quotes"]:
                oq += [f"- *From* {chapter_link(row['chapter'], 0)}:", blockquote(row["quote"]), ""]
        oq += [f"## Open mysteries ({len(mysteries)})", ""]
        for q in mysteries:
            note = {"left-open": "", "unclear": UNCLEAR_NOTE}.get(q.get("ending", {}).get("verdict"), " *(not judged)*")
            oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}{tag(q)}{note}", blockquote(q["quote"]), ""]
        oq += [f"## Loose ends ({len(loose)})", "", f"<details><summary>Threads the story never followed up ({len(loose)})</summary>", ""]
        oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}{tag(q)}" for q in loose]
        oq += ["", "</details>", ""]
        opens = []
    else:
        oq += [f"## Open ({len(opens)})", ""]
    for tier in reversed(TIER_ORDER):
        group = [q for q in opens if tier_at(tiers.get(q["id"], {}), until) == tier]
        if group:
            oq += [f"### {TIER_HEADINGS[tier]} ({len(group)})", ""]
        for q in group:
            if tier == "cliffhanger":
                oq.append(f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}{tag(q)}")
                continue
            oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}{tag(q)}", blockquote(q["quote"]), ""]
            if q["leads"]:
                oq += ["*Leads:*", ""]
            for l in q["leads"]:
                oq += [f"- *Lead from* {chapter_link(l['chapter'], 0)}: {l['text']}", blockquote(l["quote"]), ""]
            for r in q.get("rejected", []):
                if not r.get("lead"):
                    oq += [f"- *Rejected resolution from chapter {r['chapter']}:* {r['answer']} *Reread verdict:* {r.get('reason', '')}", ""]
        if group and tier == "cliffhanger":
            oq.append("")
    oq += [f"## Resolved ({len(resolved)})", ""]
    for q in resolved:
        oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}", blockquote(q["quote"]), "",
               f"- *Resolved in* {chapter_link(q['resolved_chapter'], 0)}: {q['answer']}", blockquote(q["resolve_quote"]), "",
               f"- *Payoff:* {q.get('payoff', '')}", ""]
    if not resolved:
        oq += ["None yet.", ""]
    refuted = [q for q in kb.questions.values() if q["status"] == "premise-false"]
    if refuted:
        oq += [f"## Premise does not hold ({len(refuted)})", ""]
    for q in refuted:
        oq += [f"- **{q['id']}** {chapter_link(q['chapter'], 0)}: {q['question']}", blockquote(q["quote"]), "",
               f"- *Shown false by* {chapter_link(q['premise']['chapter'], 0)}: {q['premise']['explanation']}", ""]
        for row in q["premise"]["quotes"]:
            oq += [f"- *From* {chapter_link(row['chapter'], 0)}:", blockquote(row["quote"]), ""]
    pages["open-questions.md"] = (f"Questions as of chapter {until}", "\n".join(oq))

    chap = [f"# Chapters 1 to {until}", ""]
    for n in sorted(kb.synopses):
        chap += [f"## {chapter_link(n, 1)}", "", kb.synopses[n] or "No synopsis recorded.", ""]
    pages["chapters/index.md"] = (f"Chapters 1 to {until}", "\n".join(chap))
    if len(kb.timelines) > 1:
        tl = [f"# Timelines as of chapter {until}", ""]
        for t in kb.timelines.values():
            items = sum(row.get("timeline", "main") == t["id"] for row in kb.facts + kb.relations)
            tl.append(f"- {timeline_line(t)} ({items} facts and relations)")
        pages["timelines.md"] = (f"Timelines as of chapter {until}", "\n".join(tl))

    written = set()
    for rel, (title, text) in pages.items():
        write_atomic(out_dir / rel, text)
        written.add(out_dir / rel)
        if html_pages:
            write_atomic(out_dir / re.sub(r"[.]md$", ".html", rel), md_to_html(text, title))
            written.add(out_dir / re.sub(r"[.]md$", ".html", rel))
    stale = [p for p in out_dir.rglob("*") if p.is_file() and p.suffix in (".md", ".html") and p not in written]
    for p in stale:
        p.unlink()
    for d in sorted((d for d in out_dir.rglob("*") if d.is_dir()), key=lambda d: -len(d.parts)):
        if not any(d.iterdir()):
            d.rmdir()
    print(f"rendered {len(pages)} pages to {out_dir} ({len(summaries)} summaries, {len(stale)} stale files removed)")

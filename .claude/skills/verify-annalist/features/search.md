# Search

The header search box finds entries by name or alias, as of the chapter on the slider. Matching forgives case, accents, punctuation, word order, and small typos. Results are grouped by type, at most five per type, and each row shows the display name, the alias that matched in brackets, and the chapter it first appears. Choosing a result opens the entry page. A name or alias that the book has not yet given is never matched.

## Sub-features

- `search-name`: typing part of a name lists the matching entries.
- `search-alias`: typing an alias lists the entry under its display name, with the matched alias in brackets. The bracket names the alias that matched best, so "wren" shows `Livia Hale (Wren)` and "sister wren" shows `Livia Hale (Sister Wren)`.
- `search-fuzzy`: a typo such as "sabnie" still finds Sabine Oake. The ranking runs exact, prefix, word start, any word order, substring, letters in order, then typos; ties go to the entry with more facts.
- `search-spoiler`: names and aliases from later chapters do not match. A query with nothing to match shows "No matches up to this chapter". Minor entries, with no visible facts or relations, are never listed.
- `search-open`: `Enter` or a click on a result opens that entry and clears the box.
- `search-focus`: pressing `/` outside an input focuses the search box.
- `search-close`: `Escape` clears the query and closes the results; a click outside the search area closes them too.

## How to get to it (user POV)

- Click the "Search names and aliases" box in the header.
- Press `/` anywhere outside an input.

## Driving it with drive.mjs

Preconditions:

- Baseline from `README.md`, with doctor `ok`.

Steps:

- **Spoiler-safe matching.** Run `node $S/drive.mjs --name search-spoiler 'goto|#n=1&p=home' 'fill|#q|livia' 'expect|#results|No matches up to this chapter' 'goto|#n=3&p=home' 'fill|#q|wren' 'expect|#results [data-res]|Sister Wren' 'absent|#results|Livia'`. Livia first appears in chapter 2, and at chapter 3 "wren" finds only Sister Wren.
- **Alias after the reveal, opened with the keyboard.** Run `node $S/drive.mjs --name search-open 'goto|#n=4&p=home' 'press|/' 'fill|#q|wren' 'expect|#results [data-res].sel|Livia Hale (Wren)' 'expect|#results [data-res]|ch 2' 'fill|#q|sister wren' 'expect|#results [data-res].sel|Livia Hale (Sister Wren)' 'aria|search-open-results|#results' 'shot|search-open-results' 'press|Enter' 'expect|#main h1|Livia Hale' 'hash' 'count|#results.open'`. The hash becomes `#n=4&p=e%3Ac7d047a4` and the count is `0`.
- **Typo, alias click, and closing.** Run `node $S/drive.mjs --name search-close 'goto|#n=5&p=home' 'fill|#q|sabnie' 'expect|#results [data-res]|Sabine Oake' 'fill|#q|master oake' 'click|#results [data-res]' 'expect|#main h1|Sabine Oake' 'hash' 'fill|#q|tomas' 'wait|#results [data-res]' 'press|Escape' 'count|#results.open' 'fill|#q|tomas' 'wait|#results [data-res]' 'click|#main h1' 'count|#results.open'`. The hash is `#n=5&p=e%3A061039eb`, and both counts are `0`.

## Gotchas

- `fill` fires the `input` event that runs the search. Typing with `press` key by key also works, but it is slower.
- `Enter` opens the first result, which carries `.sel`. Assert the selected row with `#results [data-res].sel`.
- The group heading's count is `aria-hidden` and styled uppercase, so don't assert on its text. The group is `#results [role=group]`, named after the type.
- The results box closes when you click outside `.searchwrap`. A `text|#results` after such a click still returns the old text, so check `count|#results.open` instead.
- `text|#q` always reads empty, because it records `innerText` and `#q` is an input. Prove the box was cleared through `count|#results.open`.

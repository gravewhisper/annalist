# Graph

The Graph page draws ties between entries as of the chosen chapter. Its tab bar (`role=tablist`) has:

- **Characters** (`graph`): an orbit around one centre entry.
- **Connected?** (`graph:path`): the shortest chains between two entries.
- **Storyline** (`graph:story`): characters against chapters.
- **Matrix** (`graph:matrix`): a grid of ties.
- **Factions**, **Power ladder** (`graph:ladder`), **Family**, **Places** (`graph:places`), and **Disguises** (`graph:masks`): shown only when the book has the data.
- A **Whole book** switch (`graph:all`): rings of steps out from the centre, including entries with no path to it.

A legend with switches filters the entry types and the kinds of tie. Entries and ties appear only from their chapter.

## Sub-features

- `graph-tabs`: each tab opens its view and sets the URL. Views that centre on an entry add its id, as in `graph:<id>`, `graph:all:<id>`, `graph:story:<id>`, or `graph:path:<a>~<b>`.
- `graph-centre`: selecting a node, or typing in "Centre on an entry" and pressing Enter, re-centres the orbit; the card (`#gcard`) then names the centre. The centre is remembered (`localStorage` `graph-focus`) until "× Back to <main character>" clears it. "Open page", `O`, or a double-click opens the entry.
- `graph-filters`: the People, Groups, Places, Things, and Lore type switches, and the line switches Family, Romance, Friends and allies, Work and hierarchy, Conflict, Membership, and Other. Each switch shows a count and appears only when that kind exists at the chapter. "More filters" holds a switch per category.
- `graph-whole-book`: the switch shows every visible entry of the shown types, people only by default, with "Entries with no relations" and "Show all ties" options.
- `graph-spoiler`: nodes and ties for entries that appear later are absent at earlier chapters. A path to an entry not yet introduced reads "One of these entries is not introduced by chapter N".
- `graph-path`: Connected? finds the chains between two chosen entries. It offers "Swap the two entries" and "Link to this", and for a direct tie it shows how that tie changed. Clicking a line elsewhere opens Connected? for that pair.

## How to get to it (user POV)

- Choose "Graph" in the sidebar.
- On an entry page, choose "Open in the graph", "How is X connected to…", or a "since ch N" link under Connections.

## Driving it with drive.mjs

Preconditions:

- Baseline from `README.md`, with doctor `ok`.

Steps:

- **Tabs.** Run `node $S/drive.mjs --name graph-tabs 'goto|#n=5&p=home' 'click|.side >> role=link[name="Graph"]' 'expect|#main h1|Graph' 'text|role=tablist' 'absent|role=tablist|Power ladder' 'expect|role=switch[name="Whole book"][checked=false]|' 'click|role=tablist >> role=link[name="Storyline"]' 'hash' 'expect|role=searchbox[name="Add a character"]|' 'click|role=tablist >> role=link[name="Matrix"]' 'hash' 'expect|#matrix|' 'click|role=tablist >> role=link[name="Factions"]' 'hash' 'click|role=tablist >> role=link[name="Family"]' 'hash' 'shot|graph-family'`. The tablist reads Characters, Connected?, Storyline, Matrix, Factions, Family, Whole book. The hashes are `p=graph%3Astory`, `%3Amatrix`, `%3Afactions`, and `%3Afamily`.
- **Centre, back, and the centre box.** Run `node $S/drive.mjs --name graph-centre 'goto|#n=5&p=graph%3Acd4d650f' 'absent|role=complementary[name="Legend and filters"]|Ines Varro' 'click|role=button[name="Ines Varro, character"]' 'hash' 'expect|#gcard|centre' 'click|role=link[name=/Back to Bram Ostrow/]' 'hash' 'fill|role=searchbox[name="Centre on an entry"]|livia' 'press|Enter' 'hash' 'expect|#gcard|Livia Hale' 'shot|graph-centre-livia'`. The hashes are `p=graph%3A4e4d0079`, then `p=graph`, then `p=graph%3Ac7d047a4`.
- **Type filter.** Centre on Livia, who is tied to a place, then turn on Places. Run `node $S/drive.mjs --name graph-filter 'goto|#n=5&p=graph%3Ac7d047a4' 'absent|role=button[name="Brannoc Abbey, place"]|' 'click|role=switch[name=/^Places/]' 'count|role=switch[name=/^Places/][checked=true]' 'expect|role=button[name="Brannoc Abbey, place"]|' 'text|role=complementary[name="Legend and filters"] >> role=switch' 'aria|graph-filter-places' 'shot|graph-filter-places'`. The node is absent before the click and present after it. The switch list reads People, Groups, Places, Things, then Family, Friends and allies, Work and hierarchy, Conflict, Membership, Other, each with its count.
- **Whole book.** Run `node $S/drive.mjs --name graph-whole-book 'goto|#n=5&p=graph%3Acd4d650f' 'count|#main svg [data-gn]' 'click|role=switch[name="Whole book"]' 'hash' 'count|role=switch[name="Whole book"][checked=true]' 'count|#main svg [data-gn]' 'shot|graph-whole-book'`. The hash becomes `p=graph%3Aall`, the switch reports checked, and the node count rises from 4 to 6.
- **Spoiler.** Run `node $S/drive.mjs --name graph-spoiler 'goto|#n=2&p=graph' 'absent|#main|Captain Fenn' 'goto|#n=2&p=graph%3Apath%3A4e4d0079%7E51177f54' 'expect|#main|One of these entries is not introduced by chapter 2' 'absent|#main|Captain Fenn' 'goto|#n=5&p=graph%3Apath%3A4e4d0079%7E51177f54' 'expect|#main|Captain Fenn'`. Fenn is absent at chapter 2 and named on the same path at chapter 5.
- **Connected? path finder.** Run `node $S/drive.mjs --name graph-path 'goto|#n=5&p=graph' 'click|role=tablist >> role=link[name="Connected?"]' 'fill|role=searchbox[name="From an entry"]|ines' 'press|Enter' 'fill|role=searchbox[name="To another entry"]|livia' 'press|Enter' 'hash' 'expect|#main|Ines Varro and Livia Hale are 2 steps apart by chapter 5' 'count|role=group[name=/^Shortest chains between Ines Varro and Livia Hale/]' 'shot|graph-path'`. The hash becomes `p=graph%3Apath%3A4e4d0079%7Ec7d047a4`, which is shareable, and the count is `1`.

## Gotchas

- The default centre is the main character as of the chapter. At chapter 5 in the mini book it is Bram Ostrow. Once a node is centred, a plain `p=graph` in the same `drive.mjs` call reopens on that node, because the centre is remembered. Pass `graph%3A<id>` to start from a known centre.
- The Characters view keeps up to 20 other entries around the centre, ranked by chapters shared with it. The rest become "+N … show them" bubbles and "Show N more" buttons. Entries without a tie to the centre are not drawn even when they are visible.
- Bram, the default centre at chapter 5, has no place ties, so a type filter shows nothing new around him.
- Graph nodes are SVG `g` elements with `role=button`. Their names carry suffixes such as ", centre", ", new this chapter", ", died ch N", or ", revealed ch N to be X". Match by prefix (`name^="Captain Fenn, character"` or a substring) and never by exact name.
- `#gcard` sits inside the legend and changes on hover alone, and Playwright hovers before it clicks. A legend that names an entry is weak proof of a re-centre. Assert the hash and `expect|#gcard|centre` instead.
- `role=switch[name=/^Places/]` is unique only while "More filters" is closed. That panel holds a second set of per-category switches with the same names.
- Views animate when the chapter changes. Add `wait` on a node, or take the screenshot after a `count`, rather than right after a slider step.

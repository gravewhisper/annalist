# Entry page

Each character, place, organization, and artifact has a page. The page has a lede ("As understood at chapter N"), an infobox with dated fields, a Connections panel grouped by kind of tie, and tabs: Profile (written Appearance, Personality, History, and Trivia, when the build has any), Facts (each fact with a "Show quote" disclosure), Relations, and Mysteries. Every value shows only from the chapter that states it.

## Sub-features

- `entry-infobox`: type, "Also known as" (folded past four names), dated profile fields with "previously X (ch N)", status, first and last seen, and "Facts: N in M chapters", as of the slider.
- `entry-status`: a status that changes in the story, such as alive to dead, shows the value for the current chapter. A status worked out rather than stated reads "Alive (as of ch 1, inferred)".
- `entry-connections`: the Connections panel (`.egobox`, "N connections as of chapter N") groups ties as Family, Romance, Friends and allies, Work and hierarchy, Conflict, Membership, and Other. Each row's "since ch N" links to the path finder for that pair. With four or more ties, "Show drawing" reveals a small ring graph. The panel also links "Open in the graph" and "How is X connected to…".
- `entry-tabs`: the tabs are kept in the URL as `&tab=`. Profile has no count and opens first when present; Facts, Relations, and Mysteries show counts. The Mysteries tab also matches the entry's visible aliases.
- `entry-profile`: Appearance, Personality, History, and Trivia, written as of a chapter. A "Contents" list (`[data-sec]` links) appears with five or more sections and switches to the right tab.
- `entry-quotes`: "Show quote" (or "Show N quotes", or "Show source" when a fact has no quote) expands the source under a fact.
- `entry-links`: names inside text link to their own pages at the same chapter.
- `entry-merged`: opening a merged id from its merge chapter on shows the page it joined, such as Sister Wren becoming Livia Hale at chapter 4.

## How to get to it (user POV)

- Choose a search result.
- Click a linked name anywhere: a synopsis, a fact, a mystery, a graph "Open page" link.
- Open a category page from the sidebar (Characters, Places, and so on) and choose an entry.

## Driving it with drive.mjs

Preconditions:

- Baseline from `README.md`, with doctor `ok`.

Steps:

- **Status and Connections.** Run `node $S/drive.mjs --name entry-page-status 'goto|#n=2&p=e%3A75fbf6e4' 'expect|#main h1|Tomas Hale' 'expect|.infobox|Alive (as of ch 1, inferred)' 'absent|.infobox|Dead' 'click|role=button[name="Next chapter"]' 'expect|#nlab|3' 'expect|.infobox|Dead (ch 3)' 'expect|.egobox|connections as of chapter 3' 'expect|.egobox|Family' 'expect|.egobox|Work and hierarchy' 'click|.egobox >> role=button[name="Show drawing"]' 'count|.egobox svg.ego' 'aria|entry-page-status-ch3' 'shot|entry-page-connections|.egobox' 'click|.egobox a.csince' 'hash'`. Tomas reads alive at chapter 2 and "Dead (ch 3)" at chapter 3. The drawing count is `1`, and the first "since" link opens `#n=3&p=graph%3Apath%3A75fbf6e4%7Ec7d047a4`, the path from Tomas to Livia.
- **Tabs and Profile.** Run `node $S/drive.mjs --name entry-page-tabs 'goto|#n=4&p=e%3A75fbf6e4' 'absent|[data-tab="profile"]|' 'goto|#n=5&p=e%3A75fbf6e4' 'expect|[data-tab="profile"].on|Profile' 'expect|#sec-history|History' 'expect|role=navigation[name="Contents"]|History' 'click|[data-tab="relations"]' 'hash' 'expect|.ebody|daughter' 'click|[data-tab="mysteries"]' 'hash' 'expect|.ebody|No mysteries mention this entry yet' 'click|[data-tab="facts"]' 'expect|[data-tab="facts"]|Facts (12)' 'expect|.ebody|Ch 3' 'click|[data-sec="history"]' 'hash'`. Tomas has no Profile tab at chapter 4. At chapter 5 Profile opens first, the hash gains `&tab=relations` and then `&tab=mysteries`, and the Contents link returns to `&tab=profile`.
- **Merged page and alias mysteries.** Run `node $S/drive.mjs --name entry-page-merged 'goto|#n=3&p=e%3Ac7d047a4' 'absent|.infobox|Also known as' 'goto|#n=4&p=e%3Acecc664a' 'expect|#main h1|Livia Hale' 'expect|.infobox|Sister Wren' 'click|[data-tab="mysteries"]' 'expect|[data-tab="mysteries"]|Mysteries (2)' 'aria|entry-page-merged'`. Livia has no aliases at chapter 3. At chapter 4 the Sister Wren id opens Livia's page, and her Mysteries tab counts the two questions asked about Sister Wren.
- **Quote disclosure.** Run `node $S/drive.mjs --name entry-page-quote 'goto|#n=4&p=e%3Ac7d047a4' 'count|blockquote:visible' 'click|role=button[name="Show quote"][expanded=false]' 'count|blockquote:visible' 'count|role=button[expanded=true]' 'shot|entry-page-quote'`. The visible blockquote count goes from 0 to 1, and one disclosure button reports expanded.
- **Linked names.** Run `node $S/drive.mjs --name entry-page-links 'goto|#n=4&p=e%3Ac7d047a4' 'click|#main a:has-text("Sister Agathe")' 'expect|#main h1|Sister Agathe' 'hash'`. The hash is `#n=4&p=e%3A8b02448a`, so the chapter is kept.
- **Connections links.** Run `node $S/drive.mjs --name entry-page-graph-links 'goto|#n=3&p=e%3A75fbf6e4' 'click|role=link[name="Open in the graph"]' 'hash' 'goto|#n=3&p=e%3A75fbf6e4' 'click|role=link[name=/^How is Tomas Hale connected to/]' 'hash'`. The hashes are `#n=3&p=graph%3A75fbf6e4` and `#n=3&p=graph%3Apath%3A75fbf6e4%7E`, which is the path finder with Tomas as the start.
- **Category to entry.** Run `node $S/drive.mjs --name entry-page-from-category 'goto|#n=5&p=home' 'click|.side a:has-text("Characters")' 'expect|#main h1|Characters' 'click|#main a:has-text("Ines Varro")' 'expect|#main h1|Ines Varro'`. The category hash is `#n=5&p=cat%3Acharacter`.

## Gotchas

- Infobox fields that the book never states for an entry are left out, so don't assert that every row is present. Every profiled character in the mini book reads "Age: Nineteen" because the fake reply is canned; don't assert on Age.
- Every quote is already in the DOM, inside a `hidden` panel. Count `blockquote:visible` or `[aria-expanded=true]`, never plain `blockquote`. The zero baseline holds on the Facts and Relations tabs only: mystery cards and "Possibly…" leads show their quotes without a click.
- Match a quote button of any form with `role=button[name=/Show .*(quote|source)/]`.
- The chapter bars in Connections are `span.cbar`, not SVG. The only SVG is the ring drawing behind "Show drawing", which needs four or more ties. Screenshot the element (`shot|name|.egobox`) when only the panel matters.
- Category pages also use `[data-tab]` (`""` for Table, `"list"` for List). Always select a tab by its value.

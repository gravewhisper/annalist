# Mysteries

The Mysteries page lists the story's own open questions, the ones the book has raised by the chosen chapter. Each card shows its state, "Question · raised in Ch N", and a quote. Once the book answers a question, the card shows "Answer · resolved in Ch N", the answer, a quote, and "Show how it pays off". Filters split the questions into Open, Leads, and Resolved, plus End of book once the ending stage has judged them. An answer never shows before the chapter the build allows it.

## Sub-features

- `mysteries-open`: the questions raised by the current chapter, grouped by tier: Series mysteries, Arc mysteries, and Cliffhangers. The Cliffhangers group starts collapsed; its heading is a button that shows the questions.
- `mysteries-filter`: the Open (N), Leads (N), and Resolved (N) links, each kept in the URL as `&m=open`, `&m=partial`, or `&m=resolved`. With an ending verdict, End of book (N) (`&m=end`) comes first and is the default.
- `mysteries-answer`: a resolved card shows the answer, a quote, and "Show how it pays off". Resolved is one flat list, newest answer first, with "Show more" past 60.
- `mysteries-spoiler`: an answer from chapter 5 is absent at chapter 4, and nothing is answered at chapter 3.
- `mysteries-sidebar`: the sidebar "Mysteries" count equals the open plus leads count.
- `mysteries-entry-tab`: an entry page's Mysteries tab lists the questions that name the entry or one of its visible aliases.
- `mysteries-chapter`: a chapter page lists "Mysteries raised" and "Mysteries resolved" in that chapter.

## How to get to it (user POV)

- Choose "Mysteries" in the sidebar.
- Open the Mysteries tab on an entry page.
- Open a chapter from the Chapters list.

## Driving it with drive.mjs

Preconditions:

- Baseline from `README.md`, with doctor `ok`.

Steps:

- **Open at chapter 3.** Run `node $S/drive.mjs --name mysteries-ch3 'goto|#n=3&p=home' 'expect|.side a:has-text("Mysteries")|8' 'click|.side a:has-text("Mysteries")' 'hash' 'expect|#main h1|Mysteries' 'expect|#main .subtitle|by chapter 3' 'expect|#main .pills|Open (8)' 'expect|#main .pills|Leads (0)' 'expect|#main .pills|Resolved (0)' 'absent|#main .pills|End of book' 'count|#main .myst' 'absent|#main|Who cut the page' 'click|role=button[name="Cliffhangers (8)"]' 'expect|#main|Who cut the page' 'absent|#main|Answer' 'aria|mysteries-ch3'`. The hash is `#n=3&p=mysteries` and the count is `8`. The question text is hidden until the Cliffhangers heading is clicked, so the `absent|#main|Answer` check means something only after that click.
- **Partial at chapter 4.** Run `node $S/drive.mjs --name mysteries-ch4 'goto|#n=4&p=mysteries' 'expect|.side a:has-text("Mysteries")|6' 'expect|#main .pills|Open (6)' 'expect|#main .pills|Resolved (2)' 'click|[data-m="resolved"]' 'hash' 'expect|#main|resolved in Ch 4' 'absent|#main|S. Oake drew the master'`. The hash ends `&m=resolved`. The chapter-5 answer is absent.
- **Resolved at chapter 5.** Run `node $S/drive.mjs --name mysteries-ch5 'goto|#n=5&p=mysteries' 'expect|.side a:has-text("Mysteries")|0' 'expect|#main .pills|Open (0)' 'click|role=link[name="Resolved (8)"]' 'hash' 'expect|#main|S. Oake drew the master' 'click|role=button[name="Show how it pays off"]' 'expect|#main|Hide how it pays off' 'aria|mysteries-ch5-resolved' 'shot|mysteries-ch5-resolved'`. The hash ends `&m=resolved`, and the answer to the cut-page question names S. Oake's key.
- **Entry tab and chapter pages.** Run `node $S/drive.mjs --name mysteries-elsewhere 'goto|#n=3&p=e%3Acecc664a' 'click|[data-tab="mysteries"]' 'expect|#main .ebody|What was Sister Wren about to say' 'absent|#main .ebody|recognised Tomas as her father' 'goto|#n=4&p=e%3Acecc664a' 'click|[data-tab="mysteries"]' 'expect|#main .ebody|recognised Tomas as her father' 'goto|#n=3&p=ch%3A3' 'expect|#main|Mysteries raised' 'absent|#main|Mysteries resolved' 'goto|#n=4&p=ch%3A4' 'expect|#main|Mysteries resolved' 'shot|mysteries-chapter4'`.

## Gotchas

- The scripted mini replies give no leads, no tiers, and no ending verdict. So Leads is always `(0)`, every question is a Cliffhanger, and End of book, Series and Arc groups, "Has leads", "Premise does not hold", "Loose end", "Show more", and the home "Questions with new leads" panel are not reachable here. Report them as not covered; each needs a different fake script.
- The "open mysteries" number on the home page is a plain stat, not a link.
- Cards are in the DOM even while their group is collapsed, so `count|#main .myst` counts them, but `drive.mjs` reads `innerText`, which skips hidden text. Open the group before any `expect` or `absent` on card text.

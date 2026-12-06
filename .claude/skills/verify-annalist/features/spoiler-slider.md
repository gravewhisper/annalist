# Spoiler slider

The reader sets the chapter they have just finished, and every page then shows only what the book has told them by that chapter. Entries from later chapters read "Not yet introduced", and a secret identity appears only from the chapter that reveals it. The chosen chapter lives in the URL and is remembered per book between visits.

## Sub-features

- `slider-step`: the `‹` and `›` buttons move one chapter and update the number, the chapter title, and the URL.
- `slider-keys`: the `[` and `]` keys step the chapter when focus is not in an input or textarea.
- `slider-range`: dragging the range input sets any chapter from 1 to 5.
- `slider-url`: `#n=<chapter>` in a shared link opens the site at that chapter. Values above the last chapter snap to it; 0 and non-numbers become 1. On load the URL is rewritten to the clamped value.
- `slider-memory`: a link without `n=` opens at the chapter last set for this book (`localStorage` key `wiki-chapter:<title>`).
- `slider-hidden`: an entry that first appears after the chosen chapter shows "Not yet introduced" and "This entry first appears after chapter N."
- `slider-reveal`: a page merged by a reveal keeps its old name before the reveal chapter and shows the revealed name from that chapter on.
- `slider-counts`: the home-page stats (entries, facts, open mysteries, with leads, solved) follow the chapter.
- `slider-first-visit`: at chapter 1 the home page shows "Set the slider to the chapter you have just finished…" until the reader first uses the slider, the buttons, or the keys.
- `slider-volume`: in a book with more than one volume, a badge (`#vol`) jumps to the end of the current volume and the range shows a tick at each volume end. The mini book has one volume, so this is not reachable here.

## How to get to it (user POV)

- The header shows "I'm on chapter" with the `‹` button, the number, the `›` button, and a range slider, followed by the chapter title.
- Press `[` or `]` anywhere outside the search box and the slider itself.
- Open a link that carries `#n=…`, or edit the hash by hand; the page follows `hashchange`.

## Driving it with drive.mjs

Preconditions:

- Baseline from `README.md`, with doctor `ok`.

Steps:

- **First visit, hidden entry, step forward.** Run `node $S/drive.mjs --name spoiler-slider-hidden 'goto|#n=1&p=home' 'expect|#main .note|Set the slider' 'text|.stats' 'press|[' 'expect|#nlab|1' 'absent|#main .note|Set the slider' 'goto|#n=2&p=e%3A51177f54' 'expect|#main h1|Not yet introduced' 'expect|#main|first appears after chapter 2' 'absent|#main h1|Captain Fenn' 'click|role=button[name="Next chapter"]' 'expect|#nlab|3' 'expect|#ctitle|The Abbey Stair' 'expect|#main h1|Captain Fenn' 'hash'`. A `[` at chapter 1 changes nothing but still clears the first-visit note. Fenn's page is hidden at chapter 2 and named at chapter 3, and the hash becomes `#n=3&p=e%3A51177f54`.
- **Identity reveal, keys and buttons.** Run `node $S/drive.mjs --name spoiler-slider-reveal 'goto|#n=3&p=e%3Acecc664a' 'expect|#main h1|Sister Wren' 'absent|#main|Livia' 'aria|spoiler-slider-reveal-ch3' 'press|]' 'expect|#nlab|4' 'expect|#ctitle|Two Names' 'expect|#main h1|Livia Hale' 'expect|.infobox|Sister Wren' 'hash' 'aria|spoiler-slider-reveal-ch4' 'shot|spoiler-slider-reveal-ch4' 'click|role=button[name="Previous chapter"]' 'expect|#nlab|3' 'expect|#main h1|Sister Wren'`. At chapter 3 the page is Sister Wren and does not mention Livia. At chapter 4 it is Livia Hale with Sister Wren as an alias, and the hash keeps the Sister Wren id: `#n=4&p=e%3Acecc664a`.
- **Range input and memory.** Run `node $S/drive.mjs --name spoiler-slider-range 'goto|#n=1&p=home' 'fill|#n|5' 'expect|#nlab|5' 'expect|#ctitle|The Salt Ledger' 'text|.stats' 'hash' 'goto|#p=home' 'expect|#nlab|5' 'hash'`. The chapter-5 stats read 16 entries, 68 facts, 0 open mysteries, 8 solved, against 11 entries and 14 facts at chapter 1. The hash-less `goto` reopens at chapter 5, and both hashes are `#n=5&p=home`.
- **Clamp.** Run `node $S/drive.mjs --name spoiler-slider-clamp 'goto|#n=99&p=home' 'expect|#nlab|5' 'hash' 'goto|#n=abc&p=home' 'expect|#nlab|1'`. The first hash is rewritten to `#n=5&p=home`.

## Gotchas

- `[` and `]` do nothing while focus is in any `input` or `textarea`, and that includes the range slider `#n` itself. After `fill|#n|…`, click a button or `goto` before pressing a key.
- Within one `drive.mjs` call, a `goto` without `n=` reuses the last chapter, which is stored in `localStorage`. Pass `n=` unless memory is what you are testing.
- The first-visit note clears only through the slider, the buttons, or the keys. Opening a URL with a different `n=` does not clear it.
- `text|.stats` reads the home page only. Run it right after a `goto` to `p=home`, not on an entry page.
- The ids in this file come from the mini build. If "Not yet introduced" appears at chapter 5, the ids have changed. Read them again as `SKILL.md` describes.

# Reader notes and Needs checking

When `book.json` sets `"review_tools": true` and the site is served by `annalist serve`, each page gets a "Report a problem" button. A note typed there is saved, with its page, title, chapter, and URL, to `reader-notes.jsonl` in the run. The private export also gains a Needs checking page (`p=checks`), which lists the pages the build is least sure of, each with Looks right and Wrong buttons whose answers are saved as notes. A plain static host has no notes endpoint, so the button stays hidden there, and a public export never carries the tools.

## Sub-features

- `notes-button`: the header button reads "Report a problem", or "Report a problem (N)" once N notes are saved. It shows only when `GET api/notes` answers.
- `notes-save`: the dialog ("Report a problem", with the page title and chapter) saves a note with "Save note" or Ctrl+Enter, then shows "Saved. N notes so far." for 1.5 s.
- `notes-close`: Escape, "Cancel", or a second click on the button closes the dialog without saving.
- `notes-api`: `annalist serve` answers `GET /api/notes` with every note, appends a `POST` to `reader-notes.jsonl`, and refuses an empty or malformed note with 400.
- `checks-page`: Needs checking groups rows by kind (names two pages both claim, dead then alive, pages still titled by a description, pages holding many names, unsure merges) up to the slider chapter. An answered row leaves the list. The sidebar shows "Needs checking" only when the build produced checks.
- `checks-static`: served without `annalist serve`, the page says "Start the wiki with `annalist serve` to save answers."

## How to get to it (user POV)

- Set `"review_tools": true` in the run's `book.json`, export, and run `python3 -m annalist serve runs/<book>`. The button sits in the page corner.
- Open Needs checking from the sidebar, or go to `#p=checks`.

## Driving it with drive.mjs

Preconditions:

- A review instance: `$S/launch.sh <RUN_ID> --review`, then `$S/doctor.sh runs/verify-annalist/<RUN_ID>` with every check `ok`, including `review tools on`. Pass `--run runs/verify-annalist/<RUN_ID>` to every `drive.mjs` call below.
- A plain instance from the baseline in `README.md`, for the negative check.

Steps:

- **Save a note.** Run `node $S/drive.mjs --run $RV --name reader-notes-save 'goto|#n=3&p=e%3A75fbf6e4' 'wait|role=button[name="Report a problem"]' 'absent|role=dialog[name="Report a problem"]|' 'click|role=button[name="Report a problem"]' 'expect|role=dialog[name="Report a problem"]|Tomas Hale' 'expect|role=dialog[name="Report a problem"]|chapter 3' 'fill|#reporttext|Status should say how he died.' 'click|role=button[name="Save note"]' 'expect|#reportbox|Saved. 1 note so far.' 'expect|#report|Report a problem (1)' 'shot|reader-notes-saved'`. Then `cat "$RUN/reader-notes.jsonl"` from the review instance's `state.env` shows one line with `"page": "e:75fbf6e4"`, `"title": "Tomas Hale"`, `"chapter": 3`, and `"url": "#n=3&p=e%3A75fbf6e4"`.
- **Keyboard save and closing.** Run `node $S/drive.mjs --run $RV --name reader-notes-close 'goto|#n=5&p=home' 'wait|role=button[name="Report a problem (1)"]' 'click|#report' 'fill|#reporttext|Keyboard save.' 'press|Control+Enter' 'expect|#reportbox|Saved. 2 notes so far.' 'press|Escape' 'absent|role=dialog[name="Report a problem"]|' 'click|#report' 'expect|role=dialog[name="Report a problem"]|chapter 5' 'press|Escape' 'absent|role=dialog[name="Report a problem"]|' 'click|#report' 'click|role=button[name="Cancel"]' 'absent|role=dialog[name="Report a problem"]|' 'expect|#report|Report a problem (2)'`. `reader-notes.jsonl` now has two lines.
- **API.** Run `curl -s "${BASE}api/notes"` and `curl -s -o /dev/null -w '%{http_code}\n' -XPOST -d '{"text":""}' "${BASE}api/notes"` with the review instance's `BASE`. The first lists the notes; the second prints `400`.
- **Needs checking, empty.** Run `node $S/drive.mjs --run $RV --name reader-notes-checks 'goto|#n=5&p=checks' 'expect|#main h1|Needs checking' 'expect|#main|Nothing left to check up to this chapter.' 'absent|#main|Start the wiki with' 'absent|.side|Needs checking' 'aria|reader-notes-checks'`.
- **Static host hides it.** On the plain instance, run `node $S/drive.mjs --name reader-notes-static 'goto|#n=3&p=home' 'count|role=button[name^="Report a problem"]' 'goto|#n=3&p=checks' 'expect|#main|Start the wiki with annalist serve'`. The count is `0`.

## Gotchas

- The mini book's build produces no checks, so the Looks right and Wrong rows, the "N answered so far" subtitle, and the sidebar link can't be reached here. Report them as not covered; they need a fake script whose build trips a check such as dead then alive.
- After a save, the dialog stays open for 1.5 s showing "Saved…". A click on `#report` in that window closes it instead of opening a new one. Press Escape after the `expect` on "Saved", then click.
- Notes persist in the review run for its lifetime, so counts in later calls include earlier notes. Each step above states the count it expects in order.
- `cleanup.sh` deletes `work/`, including `reader-notes.jsonl`. Copy the file into `$EVIDENCE` first if it is part of the proof.

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Annalist turns an epub novel into a spoiler-safe wiki: an LLM reads the book chapter by chapter, every fact is dated to the chapter that first shows it and backed by a quote checked against that chapter, and a static site hides everything past the reader's chapter slider. Python 3.10+, standard library only (no third-party dependencies). Node is used only by tests that render the site.

## Commands

```sh
python3 -m unittest                                   # full suite, ~2 min, no LLM calls
python3 -m unittest tests.test_ladders                # one module
python3 -m unittest tests.test_ladders.LadderBuildTest      # one class (append .test_name for one test)

python3 -m annalist build book.epub --dry-run         # stages, cost and time estimate; no calls
python3 -m annalist build book.epub --yes             # build into runs/book (--to N, --budget $, --jobs N)
python3 -m annalist <stage> runs/book                 # run one stage alone, e.g. relate, resolve, profile
python3 -m annalist apply runs/book --dry-run         # price the re-render after editing corrections.json
python3 -m annalist export runs/book runs/book/site   # write the site (--public drops chapter text)
python3 -m annalist verify runs/book                  # check quotes against chapter text
python3 -m annalist eval runs/book tests/data/hound-gold.json   # score against a gold file, no calls
python3 -m annalist serve runs/book                   # serve the site on :8765, saving reader notes
python3 -m http.server -d runs/book/site 8000         # or serve it statically
```

CI runs `python -m unittest` on Python 3.10, 3.12 and 3.14 with Node 22. Tests that render the site skip without `node`; tests that need a real novel's epub skip when it is missing.

The genre benchmark (`tests/data/bench.py fetch|build|...`) and any real-book build cost money. Ask before running them.

## Architecture

**The run directory is the whole state.** A build of `book.epub` lives in `runs/book/` (git-ignored): `chapters/`, `chapters.json`, `volumes.json`, `book.json` (book settings + backend choice), `state/NNNN.json` (one per chapter read), one JSON output per stage (`merges.json`, `relate.json`, `profiles.json`, `answers.json`, ...), `cache/` (every LLM reply), `calls.jsonl` (spend log), `passages.db` (FTS5 index), `build.json` (stamps), then `wiki/`, `wiki-chNNNN/`, `site/`, `review.md`. Stages communicate only through these files.

**Stages and stamps.** `STAGES` in `annalist/build.py` is the pipeline: each `Stage` names its function, its input files, its outputs, the LLM purposes it uses, and the modules whose code it depends on. `build.json` stamps each finished stage with a digest of its inputs and a digest of its code (the listed modules plus their package imports). A stage reruns only when one changes, so editing a module reruns just the stages that use it and everything downstream. `--dry-run` prints why each stage would run. `docs/pipeline.md` describes every stage in detail; read it before changing one.

**One module per stage** (`read.py`, `resolve.py`, `relate.py`, `profile.py`, `answers.py`, `proofread.py`, `render.py`, `export.py`, ...), each exposing a `cmd_*` function that `cli.py` also wires up as a subcommand. `state.py` loads chapter states and folds in merges, types and corrections; it is the shared view most later stages read from.

**LLM layer.** `backends.py` holds `claude-cli` (default, shells out to `claude -p`), `anthropic`, `openai`, and `fake`. `llm.py` holds the reply cache (keyed by step, backend, model and prompt, so a rerun with the same prompt is free), retries/backoff, JSON repair, the `--budget` check, and the `calls.jsonl` spend log. Every call carries a `purpose` string; the `fake` backend replays scripted replies keyed by purpose and chapter and fails loudly on anything unscripted.

**Model proposes, code verifies.** The recurring pattern across stages: the LLM proposes entries, merges, answers or corrections with quotes and chapters, and code keeps a proposal only if the quote is found in the chapter it names, the names match existing entries, and nothing uses a word the book first uses after that chapter. Look for this check before adding a new LLM step.

**Spoiler safety (the product's core promise).** Every entry, alias, fact, relation, question, answer, merge, type change and rename is dated to a chapter. `export.py` writes everything into `site/data/wiki.json`; `annalist/site/app.js` filters by the slider in the browser. LLM-written prose (summaries, History, Personality, Appearance) is generated *as of* a chapter from facts up to it. `docs/site.md` explains the four enforcement points.

**Corrections.** `corrections.json` (hand-written per book) and `proofread.json` (proposed by the `proofread` stage) are overlays applied at render/export, never edits to stage outputs. See `docs/corrections.md`.

**Read pipeline.** `read.py` overlaps chapter N+1's extract with chapter N's support check and saves states strictly in order. This concurrency is model-checked by the `verify-read-pipeline` skill (TLA+); run it before committing changes to `read.py`, the save path in `files.py`, or `load_states` in `state.py`.

## Tests

Tests build small made-up books in `tests/data/` (`mini`, `circles`, `cultivation`, `ladder`, `weir`) with the `fake` backend. Each book has a source folder of chapter text, a `build_*.py` that generates its epub and gold file, and scripted extractions. `tests/test_pipeline.py` and `tests/test_build.py` show how to set up a run with a fake script; they also put a stub `claude` that exits 1 on `PATH` so an escaped call cannot spend. `tests/data/*-gold.json` are answer keys for `eval`; `check_gold.py` verifies their quotes.

Two tests guard project rules:
- `tests/test_book_words.py` fails if code in `annalist/` contains any word from `tests/data/book-words.txt` (names and terms from test and real books). No rule may be written for one book.
- `tests/test_asof_leaks.py` builds a book with a backend that echoes every prompt word into its reply, renders every view as of every chapter, and fails if any shows a word from a later chapter.

The `verify-annalist` skill builds the mini book, serves the site, and drives it in headless Chromium plus the CLI, at zero LLM cost. Use it after changing `annalist/site/` or a pipeline stage before claiming the change works.

## Rules for changes

- Fix every wiki problem in code, with a test that fails before the fix. Prove the fix on the made-up books in `tests/data/`, not only on a real novel.
- Never hand-edit run data, except `book.json` settings and `corrections.json`. Change the code and rebuild; the stamps rerun only what changed.
- Keep build logs, evidence and experiment output under `runs/`, not `/tmp`. Run one heavy job (real build, benchmark, browser drive) at a time.
- The code has no comments; keep it that way.
- Commit messages: a plain-English subject line (no type prefixes), then a body that explains the problem, what changed, and measured effect on real books. Do not add Co-Authored-By or Claude-Session trailers.

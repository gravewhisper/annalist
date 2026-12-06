# Build and CLI

`python3 -m annalist build` turns an epub into a run directory with a static site. `--dry-run` prints the plan and the cost estimate and touches nothing. `verify` reports how many quotes match their chapter text. `export --public` writes a site with no chapter text, no quotes, and no review tools. `corrections.json` lets a user fix one book's wiki. `annalist apply` is the documented way to use it: it refuses rows that match nothing, prices the re-render, then renders and exports. A plain `export` also reapplies it, but only warns about such rows. `eval` scores a run against a gold file with no LLM calls.

## Sub-features

- `cli-dry-run`: prints chapters, word counts, volumes, and stage costs, and writes no files.
- `cli-build`: runs every stage, prints `annalist build: done, $… spent since this build started; site …, review …` and then the review summary, and writes `site/`, `review.md`, `calls.jsonl`, and `build.json`.
- `cli-resume`: a second `build` on a finished run reuses its stamps and the cache and makes no new calls.
- `cli-verify`: prints a quote-verification percentage for facts, relations, questions, and profiles. It also writes its results back into the run (see Gotchas).
- `cli-export-public`: `site-public/` has no `text/` folder, and `wiki.json` has no `quote`, `quotes`, or `resolve_quote` keys and no `checks`.
- `cli-export-guard`: `export` refuses to replace a folder that is not empty and is not a previous export.
- `cli-corrections`: a type change is applied by `export`, and an unmatched `drop_relations` row prints a warning.
- `cli-apply`: `apply` refuses a corrections file with unmatched rows, prices the re-render with `--dry-run`, and applies with `--yes`.
- `cli-eval`: `eval RUN GOLD --out DIR` prints a pass/fail table per section and writes `eval.md` and `eval.json`.

## How to get to it (user POV)

- From the repo root, run `python3 -m annalist <command> …` in a terminal. The `annalist` console script is the same entry point.

## Driving it with the shell

Preconditions:

- Baseline from `README.md`.
- In the shell: `. runs/verify-annalist/latest/state.env; export PATH="$WORK/bin:$PATH"`.

Steps:

- **Dry run writes nothing.** Run `python3 -m annalist build tests/data/mini.epub "$WORK/dry" --dry-run > "$EVIDENCE/cli-dry-run.txt" 2>&1; echo "exit $?"; head -2 "$EVIDENCE/cli-dry-run.txt"; grep total "$EVIDENCE/cli-dry-run.txt"; ls "$WORK/dry"`. The exit code is `0`. The output starts with `annalist build: mini.epub ->` and `chapters 1-5 of 5, 3,896 words`, and has a `total` line. `ls` fails with "No such file or directory".
- **Build.** `launch.sh` already ran this. Its proof is `grep 'annalist build: done, \$0.00 spent' "$EVIDENCE/build.log"`, together with `ls "$RUN/site/data/wiki.json" "$RUN/review.md"`.
- **Resume makes no calls.** Run `wc -l < "$RUN/calls.jsonl"`, then `python3 -m annalist build tests/data/mini.epub "$RUN" --yes > "$EVIDENCE/cli-resume.txt" 2>&1; echo "exit $?"; grep 'annalist build: done' "$EVIDENCE/cli-resume.txt"`, then `wc -l < "$RUN/calls.jsonl"` again. The exit code is `0`, the grep finds `annalist build: done, $0.00 spent`, and both counts match (95 on the current code).
- **Public export.** Run `python3 -m annalist export --public "$RUN" "$WORK/site-public" > "$EVIDENCE/cli-export-public.txt" 2>&1; echo "exit $?"; tail -1 "$EVIDENCE/cli-export-public.txt"; ls "$WORK/site-public"`, then `python3 -c "import json;w=json.load(open('$WORK/site-public/data/wiki.json'));q=lambda v: sum((k in ('quote','quotes','resolve_quote'))+q(x) for k,x in v.items()) if isinstance(v,dict) else sum(map(q,v)) if isinstance(v,list) else 0;print(w['book']['text'], q(w), 'checks' in w)"`. The output ends with `(public, …)`, the check prints `False 0 False`, and there is no `text` folder.
- **Export guard.** Run `mkdir -p "$WORK/junk" && touch "$WORK/junk/x"; python3 -m annalist export "$RUN" "$WORK/junk"; echo "exit $?"`. It prints `… is not empty and is not a previous export; refusing to replace it` and exits `1`.
- **Corrections through export.** Run `echo '{"entries":[{"name":"Corvel Quay","type":"organization"}],"drop_relations":[{"source":"Nobody","target":"Ghost","type":"haunts","chapter":1}]}' > "$RUN/corrections.json"`, then `python3 -m annalist export "$RUN" "$RUN/site" > "$EVIDENCE/cli-corrections.txt" 2>&1; echo "exit $?"; cat "$EVIDENCE/cli-corrections.txt"`. The output has `warning: corrections.json names 'Nobody -> Ghost: haunts (ch 1)', which matches no entry, skipped`. In `wiki.json`, Corvel Quay has type `organization`. To see it in the site, run `node $S/drive.mjs --name cli-corrections 'goto|#n=1&p=cat%3Aorganization' 'expect|#main|Corvel Quay'`.
- **Corrections through apply.** With the same file in place, run `python3 -m annalist apply "$RUN" --dry-run > "$EVIDENCE/cli-apply-refused.txt" 2>&1; echo "exit $?"`. It exits `1`, lists the `Nobody -> Ghost` row, and ends `nothing was asked or written`. Then run `echo '{"entries":[{"name":"Corvel Quay","type":"organization"}]}' > "$RUN/corrections.json"; python3 -m annalist apply "$RUN" --dry-run > "$EVIDENCE/cli-apply-dry.txt" 2>&1; echo "exit $?"; python3 -m annalist apply "$RUN" --yes --budget 0.01 > "$EVIDENCE/cli-apply.txt" 2>&1; echo "exit $?"; tail -1 "$EVIDENCE/cli-apply.txt"`. The dry run prints `price: $0.0000` and `annalist apply: dry run, nothing asked or written`. The real run ends `annalist apply: done, $0.0000 spent`, and Corvel Quay is an `organization`. `calls.jsonl` gains no lines.
- **Restore.** Run `rm "$RUN/corrections.json"; python3 -m annalist apply "$RUN" --yes --budget 0.01 > /dev/null 2>&1; echo "exit $?"`. Corvel Quay is a `place` again.
- **Eval.** Run `python3 -m annalist eval "$RUN" tests/data/mini-gold.json --out "$EVIDENCE/eval" > "$EVIDENCE/cli-eval.txt" 2>&1; echo "exit $?"; tail -2 "$EVIDENCE/cli-eval.txt"`. The exit code is `0`, the table ends with an `all` row (98.6% on the current code), and `$EVIDENCE/eval/` holds `eval.md` and `eval.json`.
- **Verify, last.** Run `python3 -m annalist verify "$RUN" > "$EVIDENCE/cli-verify.txt" 2>&1; echo "exit $?"; cat "$EVIDENCE/cli-verify.txt"`. The exit code is `0`, and the output has lines starting with `facts:`, `relations:`, `questions:`, and `profiles:`, each with a percentage. Run it after the other steps, because it changes the run.

## Gotchas

- Without the stub `PATH`, a real `claude` on `PATH` could be called if the fake script runs out of replies. With the stub, that fails with `verify-annalist: real claude call blocked`.
- `verify` writes its results back into `facts.jsonl`, `relations.jsonl`, `questions.jsonl`, and `profiles.json`. On a fresh build that leaves `answers`, `volumes`, `proofread`, `render`, `export`, and `review` stale in the next `--dry-run`, and `apply --dry-run` lists some of them. Run `verify` last, or relaunch before anything that compares stamps.
- `apply` reports the stages it leaves stale ("stale until the next annalist build, which apply does not run"). That is expected.
- `export` refuses to run when a stage's code changed since the last build, unless you pass `--allow-stale`. After you edit a stage, relaunch rather than export.
- `build` prints the review summary after its "done" line, so `tail` misses the done line. Grep for it instead.
- `build` without `--yes` and without a TTY stops only when a stale stage has a cost estimate above zero. On the fake backend every estimate is $0, so it runs anyway. Always pass `--yes` or `--dry-run` in scripts.
- `cmd | tee file; echo $?` reports `tee`'s exit code, not the command's. Redirect to the file as above, or use `${PIPESTATUS[0]}`.
- The dry run reports `backend claude-cli`, because a new directory has no `book.json` yet. That is expected, and it still makes no calls.
- The `eval` score reflects the canned fake replies, not extraction quality. It proves the command works, not that the wiki is right.

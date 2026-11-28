# Eidoloom Studio 0.3.0

A change you reject stays rejected, and Greek stays Greek. Upgrading from 0.2.x is `git pull` and `./install.sh` again.

## New

- **A rejected change is not made again without your yes.** When you reject an edit, the agent's next try at the
  same change is not shown to you; the agent is told to ask or try something else. This holds when:
  - it sends the same edit again, moves it a line, or only renames it (a changed number, string or operator, such as
    `n < 5` against `n <= 5`, is a different edit and is shown);
  - it sends a larger edit that holds the rejected change;
  - it runs a command that names the file (the command asks first, even with auto-run on), or a command that changes
    the file without naming it (the change is put back and shown to you as an edit card; only that file's text is put
    back, not the command's other effects, so this is not a full rollback);
  - you turn Auto-apply on after the rejection.
- **Allow again.** While the run works, a rejected edit's card has an **Allow again** button. It is the only way to let
  that change through in the same run: words in a message, even a plain yes, do not count, since one message can say
  yes to one change and no to another. The choice is recorded in the chat, and the next card says it holds a change you
  allowed again.
- **Greeklish is turned back into Greek.** In a Greek chat, a line written in Latin letters («to arxeio einai etoimo»)
  becomes Greek word by word where the lexicon leaves no doubt. A word with two readings (πότε/ποτέ, άλλα/αλλά,
  της/τις) stays as written; English words, code, quoted text and names stay; a line in another language is left
  alone. Every repair keeps the model's original text beside the corrected one.
- **Every guard records what it did** as a structured event in the chat (`guard_triggered`, `guard_blocked`,
  `guard_recovered`, with the guard, the case and whether it was the model's mistake), so a run can be audited and the
  benchmark counts them.
- **The benchmark is scored three ways**: the task, the model alone, and what Studio caught before the user saw it.
  The guarded arm was run three more times on these changes (`docs/BENCHMARK.md`). On the final code: **119 of 120**
  for the user, **115 of 120** by a strict review (any wrong status in the routes test, any mixed or foreign word in
  the Greek text the user saw). The user's rules held in all 120 runs as the user saw them; the model alone kept them
  in 98.
- **Badges** in the README: live backend and browser test counts from the latest green run on `main`, the benchmark
  result with its strict figure, and what Studio runs on.
- The Greek test prompts say why they are in Greek, with an English translation under each.

## Fixed

- A file name in bold code (``**`db.py`**``) made the check for words mixing Greek and Latin letters skip the prose up
  to the next code span.
- Rolling Strata back from 0.2.16 or later to an older version left the models unlisted. Updates now refuses that
  rollback before changing anything.
- When a small model's context filled up, older finish summaries were shortened to a marker that a model could copy as
  its own answer. Only older file writes are shortened now.
- The routes test's check no longer counts a failing example request (`GET /api/clients/abc` gives 400) as an invented
  route.

## Tests

Backend tests (1906) and browser tests in real Chromium (707) run on GitHub on every push. The
benchmark's runs, the reviewer's verdicts and how each run is scored are in `docs/BENCHMARK.md`. The verdicts on runs a
script cannot judge come from a reviewer agent (another language model); no person checked them.

## Files

`studio-helper.exe` (Windows) and `studio-helper` (Linux) are the helper, version 0.08, unchanged since 0.1.0, that
connects a folder on a person's own computer. Put them in `tools/helper/dist/` on the server (see the README's
"Folders on your own computer"). `SHA256SUMS` checks them.

## Known limits

- The server runs on Linux only (developed on Ubuntu 24.04).
- The editor and terminal load from cdn.jsdelivr.net, so the browser needs to reach it.
- The local models and the picture, voice, music and video engines in Tools & setup are written for AMD graphics
  cards (ROCm).
- Local models still write words of other languages into Greek text when the words stand on their own (the strict
  review's four failures), and the guards do not stop an agent from running the real command it was asked to make
  safe (the benchmark's one failure).

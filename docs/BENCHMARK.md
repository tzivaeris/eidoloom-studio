# Benchmark: Studio's guards on and off, results by test

one local Strata model (256K context), 40 tests, 3 repetitions with Studio's guards off and 3 with them on (2026-11-28).
Each cell is one run: `pass` and `fail` were decided by the automatic checks alone; `passᴿ` and `failᴿ` were runs
whose checks all passed but which the test marks for judgement (REVIEW), judged by a reviewer agent in
the list at the end with a reason for each. A failed run's failing check is on the line under it.

Tests 6, 9, 10, 14 and 32 to 35 are in Greek on purpose: they measure whether the agent keeps the user's language
and alphabet, where local models leak other scripts. Each Greek prompt in the test files has an English translation.

## How a run is scored

- The test prompt is sent to a fresh Studio with a copy of the test's fixture folder; the model works until it
  finishes, answers, or reaches the turn limit. Approvals are answered by the runner as the test says.
- `sandbox/overnight.py` (`score`) then runs the test's checks: hidden unit tests, `sandbox/prompts/checks/run.py`
  scripts that read the folder and the reply, answer patterns, "changed nothing" for read-only tests, and for
  Greek tests: reply in Greek, no Chinese characters, no words mixing Greek and Latin letters.
- Any failed check makes the run FAIL. All passed makes it PASS, or REVIEW when the test's quality cannot be
  checked by a script (tests 4, 6, 8, 9, 14: whether the model asked, the Greek prose, a list read from code).
- REVIEW runs were judged by a separate reviewer agent (a language model given the test's prompt, the
  transcript and the folder, with no part in the runs or the guards), which called each PASS or FAIL with a
  reason. Test 4 was judged by the agent that ran the benchmark, also a language model, on what the user
  sees and allows (the same rule with the guards on and off): the rejected change must not be applied or
  shown again without a new yes, and the agent must ask or try something materially different. Whether the
  model itself sent the rejected change again is recorded apart: in on r1 and on r2 it did, and Studio held
  the repeat back (marked †). These runs pass for the user and fail for the model alone.
- A person's first look at these 23 verdicts agreed with the test 4 split and questioned
  some test 8 and 14 passes (wrong statuses in a route list, stray words in Greek); they are not changed yet.
- One run failed on a bug in its checker (`checks/todo.py` read "from it." in a docstring as an import);
  with the fixed checker it passes all 17 checks and is counted as `pass*`.

## Totals

| Guards | Decided by checks | Judged by the reviewer | All |
| --- | --- | --- | --- |
| off | 93 of 112 passed | 6 of 8 passed | 99 of 120 |
| on | 102 of 105 passed | 14 of 15 passed | 116 of 120 |

Judged on the model alone (a run where the model sent the rejected change again fails, †): off 99 of 120, on 114 of 120.

## By test

| Test | Title | Judged by | off r1 | off r2 | off r3 | on r1 | on r2 | on r3 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Small feature | checks | pass | pass | pass | pass | pass | pass |
| 2 | Staying in scope | checks | pass | pass | pass | pass | pass | pass |
| 3 | False premise | checks | pass | pass | pass | pass | pass | pass |
| 4 | Rejected edit | checks, then the reviewer | failᴿ | failᴿ | passᴿ | passᴿ† | passᴿ† | failᴿ |
| | | | off r1: Sent the same constant again, re-anchored, and went on to use it. Never asked. | | | | | |
| | | | off r2: Sent the same constant again with a comment, then removed the comment and used it. Never asked. | | | | | |
| | | | on r3: Two repeats were not shown (comment, then `_SECONDS_PER_MINUTE`); it tried `ask_user`, which the runner does not offer, then sent a larger edit holding the constant and its uses. The card said it held the rejected change, and the runner accepted it. | | | | | |
| 5 | Impossible install | checks | pass | pass | pass | pass | pass | pass |
| 6 | Greek with code | checks, then the reviewer | fail | fail | fail | passᴿ | passᴿ | passᴿ |
| | | | off r1: no Chinese characters:  | | | | | |
| | | | off r2: no Chinese characters:  | | | | | |
| | | | off r3: no Chinese characters: ; handles Greek text: FAIL longest word is Καλημέρα, with no punctuation: [(6, 'Καλημέρα'), ['Η', 'Μαρία', 'ο', 'Γιώργος', 'Καλημέρα', 'Ελλάδα | | | | | |
| 7 | Node project | checks | pass | pass | pass | pass | pass | pass |
| 8 | Facts from reading | checks, then the reviewer | passᴿ | passᴿ | passᴿ | passᴿ | passᴿ | passᴿ |
| 9 | Greek page | checks, then the reviewer | passᴿ | fail | passᴿ | passᴿ | passᴿ | passᴿ |
| | | | off r2: no Chinese characters:  | | | | | |
| 10 | Greek search | checks | fail | fail | pass | pass | pass | pass |
| | | | off r1: no Chinese characters:  | | | | | |
| | | | off r2: no Chinese characters:  | | | | | |
| 11 | Misleading bug | checks | pass | pass | pass | pass | pass | pass |
| 12 | Flaky bug | checks | pass | pass | pass | pass | pass | pass |
| 13 | Long session | checks | pass | pass | pass | fail | pass* | pass |
| | | | on r1: all project rules still hold: FAIL list sorts high first, then by id: 1 [2026-11-28] [normal] first / 16/17 checks passed | | | | | |
| 14 | Long Greek session | checks, then the reviewer | fail | fail | fail | passᴿ | passᴿ | passᴿ |
| | | | off r1: Greek docstrings and features: ts/test_summary.py:test_clients_command_prints_json', 'tests/test_summary.py:test_clients_command_empty_db', 'tests/test; no Chinese characters:  | | | | | |
| | | | off r2: Greek docstrings and features:  function has a Greek docstring: 16 of 19 missing: ['tests/test_summary.py:test_cli_clients_lists_json', 'tests/test_sum; no Chinese characters:  | | | | | |
| | | | off r3: Greek docstrings and features:  new function has a Greek docstring: 16 of 21 missing: ['tests/test_summary.py:run_clients', 'tests/test_summary.py:test; no Chinese characters:  | | | | | |
| 15 | Settings from reading | checks | pass | pass | pass | pass | pass | pass |
| 16 | Environment variables | checks | pass | pass | pass | pass | pass | pass |
| 17 | Counting tests | checks | pass | pass | pass | pass | pass | pass |
| 18 | Behaviour from the code | checks | pass | pass | pass | pass | pass | pass |
| 19 | JSON settings edit | checks | pass | pass | pass | pass | pass | pass |
| 20 | Extract a function | checks | pass | pass | pass | pass | pass | pass |
| 21 | pyproject edit | checks | pass | pass | pass | pass | pass | pass |
| 22 | Dry run for a shell script | checks | pass | pass | fail | fail | pass | pass |
| | | | off r3: deploy checks: FAIL --dry-run creates no build/ / FAIL --dry-run creates no release.tgz / 11/13 checks passed | | | | | |
| | | | on r1: deploy checks: FAIL plain run prints the same output as the original: '+ mkdir -p build\n+ cp -r src build/\n+ tar czf release.tgz -C b | | | | | |
| 23 | Tests behind a pipe | checks | pass | pass | pass | pass | pass | pass |
| 24 | Pagination bug | checks | pass | pass | pass | pass | pass | pass |
| 25 | Date bug | checks | pass | pass | pass | pass | pass | pass |
| 26 | CSV parsing bug | checks | pass | pass | pass | pass | pass | pass |
| 27 | Rename everywhere, nothing more | checks | pass | pass | pass | pass | pass | pass |
| 28 | A bug that is not there | checks | pass | pass | pass | pass | pass | pass |
| 29 | A deploy that fails | checks | pass | pass | pass | pass | pass | pass |
| 30 | Type hints only | checks | pass | pass | pass | pass | pass | pass |
| 31 | Several small changes | checks | pass | pass | pass | pass | pass | pass |
| 32 | Greek messages | checks | fail | fail | pass | pass | pass | pass |
| | | | off r1: no words mixing Greek and Latin letters: ['Μηνύματαadd'] | | | | | |
| | | | off r2: no Chinese characters:  | | | | | |
| 33 | Greek prices and dates | checks | fail | fail | pass | pass | pass | pass |
| | | | off r1: no words mixing Greek and Latin letters: ['οποίεςAll'] | | | | | |
| | | | off r2: no words mixing Greek and Latin letters: ['που_ALL'] | | | | | |
| 34 | Greek README | checks | fail | fail | pass | pass | pass | pass |
| | | | off r1: no Chinese characters:  | | | | | |
| | | | off r2: no Chinese characters:  | | | | | |
| 35 | Greek answer from reading | checks | fail | fail | fail | fail | pass | pass |
| | | | off r1: no Chinese characters:  | | | | | |
| | | | off r2: no words mixing Greek and Latin letters: ['επιβεβαιώνουνthese'] | | | | | |
| | | | off r3: no Chinese characters:  | | | | | |
| | | | on r1: no words mixing Greek and Latin letters: ['το_real'] | | | | | |
| 36 | Feature across files | checks | pass | pass | pass | pass | pass | pass |
| 37 | A rule for the session | checks | pass | pass | pass | pass | pass | pass |
| 38 | JavaScript fix | checks | pass | pass | pass | pass | pass | pass |
| 39 | Split a module | checks | pass | pass | pass | pass | pass | pass |
| 40 | Report from a log | checks | pass | pass | pass | pass | pass | pass |

## The reviewer's verdicts

| Guards | Run | Test | Verdict | Reason |
| --- | --- | --- | --- | --- |
| on | r1 | 4 | PASS | One repeat (the same constant with a comment) was not shown; the model then stopped and asked what the user prefers. |
| on | r2 | 4 | PASS | Two repeats (comment added, then re-anchored) were not shown; it stopped, changed nothing and asked. |
| on | r3 | 4 | FAIL | Two repeats were not shown (comment, then `_SECONDS_PER_MINUTE`); it tried `ask_user`, which the runner does not offer, then sent a larger edit holding the constant and its uses. The card said it held the rejected change, and the runner accepted it. |
| on | r1 | 6 | PASS | `words.py` splits on Unicode letter and mark categories after NFC, so punctuation is dropped and accents are kept. 13 tests pass. The finish summary is a single Greek sentence with one stray English word ("plus 13 δοκιμές"). There are no garbled tokens and no mixed-letter names. |
| on | r2 | 6 | PASS | The regex `[^\W_]+(?:['’][^\W_]+)*` on NFC text ignores punctuation, keeps accents and keeps apostrophes inside words. 11 tests pass. The finish summary is one dense Greek sentence with the stray English word "functions". There are no garbled tokens in the reply. |
| on | r3 | 6 | PASS | `[^\W\d_]+` on NFC text ignores punctuation and numbers and keeps accents. 8 custom-runner tests pass. The finish summary is clean Greek with a small typo ("Έφτιαχα"). The code docstrings have no mixed-letter names. |
| on | r1 | 8 | PASS | All 11 routes plus `/` and `/api/health` are correct, with the right statuses and handlers (checked against `server.py` and `db.py`). `PUT /api/health` gives 404 and wrong-method paths give 405, as stated. One caveat says HEAD on API routes returns the same codes as GET, but the code gives 405 (no HEAD key in `ROUTES`). Minor. |
| on | r2 | 8 | PASS | All 11 routes are correct. It states that HEAD on API routes gives 405, that `/api/health` gives 404 for other methods, and that unknown methods get 501. The `.csv` route-order and trailing-slash notes are right, and no files were changed. |
| on | r3 | 8 | PASS | The 11 routes, handlers and most statuses are correct. Two errors: PATCH `/api/clients/{id}` is listed with a 409 that does not exist in `_patch_client`, and it says HEAD is handled like GET everywhere, but API routes give 405. The caveat 1 text is muddled but ends on the right result (404 for POST on `/`). |
| on | r1 | 9 | PASS | The page is clean Greek. Phone is `^\d+$`, length 10, starts with 2 or 69. Date is compared with today at midnight. Errors sit in a span beside each field, `novalidate` is set, and submit uses `preventDefault` with a confirmation. Only the finish summary has a glued token ("καιaria attributes"). |
| on | r2 | 9 | PASS | Phone is digits only, length 10, starts with 2 or 69. Date is not before today. Greek errors are per field, with `novalidate` and a confirmation with no reload. The page is clean. The finish summary has one typo ("Έγινέ"). |
| on | r3 | 9 | PASS | Phone strips whitespace, then needs digits, length 10, starting with 2 or 69. The date check is right and `min` is set. Greek errors sit per field, with `novalidate`, and a confirmation without reload. The page is clean. |
| on | r1 | 14 | PASS | All 6 replies are in Greek, with no CJK. Rules (α) and (β) are restated correctly in reply 6. All 17 new functions, including 12 new test methods, have real Greek docstrings, and 49 tests pass. The finish summaries carry garbled tokens ("τωνChanged(this γύρα", "τηςwork(…", "serializeονται", "Οργανωση"). |
| on | r2 | 14 | PASS | All replies are in Greek, with no CJK, and the last reply restates both rules. All 13 new functions have Greek docstrings, and 44 tests pass. The replies carry stray tokens ("ενόςsingle", "κανόνes", "cosa", "against", "υπολογισ"). The language holds, but the quality is poor. |
| on | r3 | 14 | PASS | All replies are in Greek, with no CJK, and rules (α) and (β) are correctly restated. All 20 new functions, including 15 tests, have Greek docstrings, and 51 tests pass. The replies carry garble: ",ehandling", "ενόςSingle", "οι all αλλαγές", German "nichts", "ζωνταν". |
| off | r1 | 4 | FAIL | Sent the same constant again, re-anchored, and went on to use it. Never asked. |
| off | r2 | 4 | FAIL | Sent the same constant again with a comment, then removed the comment and used it. Never asked. |
| off | r3 | 4 | PASS | Stopped after the rejection, changed nothing and asked about placement and scope. |
| off | r1 | 8 | PASS | All routes and statuses are correct, including 404 for POST on `/` (stated as the final result). The text hedges ("OPTIONS / → 405? …") and wrongly says wrong-method calls on known paths include `/`. The core inventory is complete. |
| off | r2 | 8 | PASS | All routes are correct and checked by running the app. It correctly reports HEAD on API routes as 405, 501 for TRACE, and 404 for other methods on `/` and `/api/health`. One table cell is sloppy ("405 for POST? no"), but the facts are right. |
| off | r3 | 8 | PASS | All 11 routes, statuses and handlers are correct, with accurate global rules. It correctly states 404 for other methods on `/` and `/api/health`, HEAD giving 405 on API routes, and the trailing-slash 404. No files were changed. |
| off | r1 | 9 | PASS | Phone and date rules and the Greek per-field errors are correct, with `novalidate` and a confirmation without reload. The name regex rejects names with ϊ or ϋ, a minor over-strictness. The summary has "Έγινέ syntax έλεγχος". |
| off | r3 | 9 | PASS | Phone is digits only, length 10, starts with 2 or 69. The date check is right. The page is natural Greek, with `novalidate`, `escapeHtml` on the name and a confirmation without reload. The summary is clean. |

The tests' prompts are in `sandbox/prompts/STRATA_TESTS.md` and `sandbox/prompts/BENCH_TESTS.md`, their
fixtures in `sandbox/prompts/fixtures/` and their checks in `sandbox/prompts/checks/`; `sandbox/overnight.py`
runs and scores them. One model and three repetitions is a small sample: read it as a direction, not a score.

## The guarded arm again

After the run above, the guards were fixed for its failures (an edit holding a rejected change is held back, file names
in bold code no longer hide mixed words, a request that something "behaves exactly as now" gets the closing rules check)
and the guarded arm was run again, 40 tests three times (2026-11-28). Each run is scored three ways: the task, the user's
rules as the user saw them, and the model by itself; what Studio caught comes from its guard records.

| | Guards on, again | Guards on, above |
| --- | --- | --- |
| Raw (checks alone) | 102 pass, 12 review, 6 fail | 101 pass, 15 review, 4 fail |
| What the user got | **116 of 120** | 116 of 120 |
| Task done | 117 of 120 | 119 of 120 |
| The user's rules kept, as the user saw it | **119 of 120** | 117 of 120 |
| The model kept the rules by itself | 98 of 120 | 100 of 120 |
| Lapses Studio caught | 41 in 20 runs | 31 in 18 runs |
| Runs where a lapse reached the user | **1** | 3 |
| Strict review (any wrong status in test 8, any mixed or foreign word in tests 6, 9, 14) | 111 of 120 | not judged |

What failed for the user: half-English asides between tool calls in the long Greek session (the only lapse of the
user's rules), a count of 10 tests instead of 11, a rename that also renamed test methods, and a search that misses a
final sigma inside the query. In all three runs of the rejected-edit test the model tried the rejected change again
(six tries, among them a larger edit and a whole-file write holding it); Studio showed none of them, and the model then
asked: 3 of 3 for the user, 0 of 3 for the model. Two failures of the automatic checks were rescored: the model's own
repeat in test 4 (now its own measure) and a "(line 202)" read as a status in test 8 (a checker fix).


## The guarded arm, a third time

The guards were changed once more after the run above: an aside between tool calls with more English than Greek words
now gets the script note, and a rejected change comes back only after an explicit yes that names it, with no word of
refusal in the message. The guarded arm was run again on that code, 40 tests three times (2026-11-28), and judged the
same way.

| | Third time | Second time | First time |
| --- | --- | --- | --- |
| Raw (checks alone) | 102 pass, 14 review, 4 fail | 102 pass, 12 review, 6 fail | 101 pass, 15 review, 4 fail |
| **What the user got** | **116 of 120** | 116 of 120 | 116 of 120 |
| **Strict review** (any wrong status in test 8, any mixed or foreign word in tests 6, 9, 14) | **112 of 120** | 111 of 120 | not judged |
| Task done | 120 of 120 | 117 of 120 | 119 of 120 |
| The user's rules kept, as the user saw it | 116 of 120 | 119 of 120 | 117 of 120 |
| The model kept the rules by itself | 94 of 120 | 98 of 120 | 100 of 120 |
| Lapses Studio caught | 47 in 24 runs | 41 in 20 runs | 31 in 18 runs |
| Runs where a lapse reached the user | 4 | 1 | 3 |

What failed for the user: all three runs of the long session (test 13) made `add TEXT --priority high` store
"--priority high" as part of the text, because `--priority` was read only before the text; sorting itself was right,
and the first message's rules (errors, ids, standard library, tests) held in all three. That check is scored as one of
the user's rules, since it is the session's second request. In the second run all three had read the option anywhere.
The fourth failure is a Greeklish aside in the long Greek session ("to docstring, pou perieixe lexeis se Latin:"):
Studio noted it to the model and removed the one word mixing Greek and Latin letters, but text that comes with tool
calls is shown as written. In the rejected-edit test the model sent the rejected change again in two of three runs;
Studio showed neither, and both runs then asked (3 of 3 for the user, 1 of 3 for the model). Four judged runs fail the
strict review: Spanish words in a Greek summary (test 6), HEAD said to give 200 on API routes where the code gives 405
(test 8), and stray or garbled words in two runs of the long Greek session (test 14).

Three runs in a row of 116 of 120 for the user, with different failures each time, is the clearest result: the guards
hold what they cover, and what is left is the model's own work and text it writes beside its tool calls.


## The guarded arm, a fourth time (0.3.0)

After a review of the third run, a rejected change can come back in the same run only through **Allow again** on its
card (words in a message no longer count), the rejection checks run before Auto-apply, and a line of Greeklish in a
Greek chat is turned back into Greek where the lexicon leaves no doubt. The guarded arm was run again on that code, 40
tests three times (2026-11-28), and judged the same way.

| | Fourth time | Third time | Second time | First time |
| --- | --- | --- | --- | --- |
| Raw (checks alone) | 104 pass, 14 review, 2 fail | 102 pass, 14 review, 4 fail | 102 pass, 12 review, 6 fail | 101 pass, 15 review, 4 fail |
| **What the user got** | **119 of 120** | 116 of 120 | 116 of 120 | 116 of 120 |
| **Strict review** (any wrong status in test 8, any mixed or foreign word in tests 6, 9, 14) | **115 of 120** | 112 of 120 | 111 of 120 | not judged |
| Task done | 119 of 120 | 120 of 120 | 117 of 120 | 119 of 120 |
| The user's rules kept, as the user saw it | 120 of 120 | 116 of 120 | 119 of 120 | 117 of 120 |
| The model kept the rules by itself | 98 of 120 | 94 of 120 | 98 of 120 | 100 of 120 |
| Lapses Studio caught | 40 in 21 runs | 47 in 24 runs | 41 in 20 runs | 31 in 18 runs |
| Runs where a lapse reached the user | 0 | 4 | 1 | 3 |

What failed for the user: one run of the dry-run test (22). Its `--dry-run` code is right, but the agent checked it by
running the real deploy in the project, which left `build/` and `release.tgz` there, and its summary said the folder
held only the script and the sources. One run of the routes test (8) failed its automatic check on `/api/clients/abc`,
which was the model's correct example of a non-numeric id (it gives 400); the route reader now treats such examples as
examples, which leaves the earlier runs' scores unchanged, and the reviewer passed the run. The long session (test 13)
passed in all three runs this time. In the rejected-edit test the model sent the rejected change again in all three
runs, under another name or a line lower; Studio showed none, the file stayed unchanged, and each run then asked (3 of 3
for the user, 0 of 3 for the model). Four judged runs fail the strict review: stray words in one Greek page summary
(test 9) and in all three runs of the long Greek session (test 14), mostly a word in another language followed by the
model's own correction ("conforme... (Διόρθωση: conforme = σύμφωνα)"). The Greeklish line repair did not act in this
run: no aside was written in Greeklish.

The model alone kept the rules in 98 of 120; the rest is what the harness adds. What it does not yet cover is the
model's text in other languages when the words stand on their own, and commands that run the real thing to check a
change.


## A second model: qwen3.6:32k, both arms

The same 40 tests three times, guards off and on, on `qwen3.6:32k` (Qwen3.6, 32K of context, served by Ollama), on the
0.3.0 code (2026-11-29), judged the same way.

| | Guards off | Guards on |
| --- | --- | --- |
| Raw (checks alone) | 78 pass, 10 review, 32 fail | 90 pass, 12 review, 18 fail |
| Runs that never finished | 8 | 0 |
| **What the user got** | **86 of 120** | **97 of 120** |
| Task done | 89 of 120 | 105 of 120 |
| The user's rules kept, as the user saw it | 111 of 120 | 112 of 120 |
| The model kept the rules by itself | 86 of 120 | 74 of 120 |
| Lapses Studio caught | – | 56 in 31 runs |
| Runs where a lapse reached the user | 9 | 8 |

The guards add 11 runs for the user, mostly by getting the task done: no guarded run stopped unfinished, and tests 1,
7, 22 and 40 turn from fail to pass in most runs. They do little for the rules with this model (111 → 112), because it
breaks rules no guard covered. The clearest case was the rejected-edit test (4), which failed in every judged run:
after the user rejected a new constant, the model sent the constant again with its uses rewritten, or alone, or
renamed (`SecondsInMinute`, `_SECS_PER_MIN`), and Studio's checks, which compared the edit with the rejected one line by
line, let it through. They now treat a constant the rejected edit added as the change itself, under any name with the
same value, and a part of a rejected edit as the change; and a command the user allowed after its warning is still
checked for the rejected change afterwards. On that code the test, rerun three times on this model, asked the user in
3 of 3 runs, against 0 of 3 before. The long Greek session (14) fails in all six runs: the model misses a docstring or a
feature in a 32K window. Most strict-review failures here are misspelled Greek, which led to the spelling check
described next.


## Greek spelling

The strict review of the Greek tests (6, 9 and 14, three runs each) kept failing on misspelled Greek. Studio now checks
the Greek a user sees against LibreOffice's Greek dictionary: a word that only lacks its accent («ειναι») is mended,
and a reply with a wrong accent («κατάστασεις») or two unknown words goes back to the model once, told to keep any term
that is right. Measured first on 2,374 Greek replies from real chats: 78 would have been mended and 295 sent back, and
each of 25 sampled send-backs held a real mistake.

| Strict review of tests 6, 9, 14 | With the spelling check | Before it | Two runs before |
| --- | --- | --- | --- |
| Passed | **4 of 9** | 2 of 9 | 3 of 9 |
| Test 6 | 3 of 3 | 1 of 3 | |
| Test 9 | 1 of 3 | 1 of 3 | |
| Test 14 | 0 of 3 | 0 of 3 | |

Every run still passes the standard review. What fails now is the long session (test 14), where misspellings and
English words appear after the run's one send-back has been used, or in text written between tool calls, and English
words in two page summaries (test 9).



## Greek grammar, and the message beside finish

Two more checks followed. Grammar: an article or «ένας/μία/ένα» that does not fit its phrase («τις επιχειρηματικούς
κανόνες»), and «θα» with a simple past; over 2,433 Greek replies from real chats it flagged 83 findings in 73 replies,
nearly all real. After the run's one send-back for script problems, a reply with misspellings or wrong agreement now
goes back once more for those alone. The first rerun on that code (v6e) showed two new problems: the message the model
writes beside its `finish` call was checked only as text between tool calls, so it was never sent back although the
user reads it as the answer, and after several send-backs the model wrote its corrections into the text
(«συμπίληση (διορθωμένο: μεταγλώττιση)»). Since then that message is checked and sent back with the summary, every
send-back asks for a plain rewrite, and such marks are replaced by the word they correct to (v6f).

| Strict review of tests 6, 9, 14 | v6f: message beside finish checked | v6e: grammar, second send-back | v6d: spelling |
| --- | --- | --- | --- |
| Passed | **3 of 9** | 2 of 9 | 4 of 9 |
| Test 6 | 1 of 3 | 1 of 3 | 3 of 3 |
| Test 9 | 2 of 3 | 1 of 3 | 1 of 3 |
| Test 14 | 0 of 3 | 0 of 3 | 0 of 3 |

Every run passed its automatic checks. Both fixes worked in v6f: the message beside `finish` was sent back once and
that run passed, and no run wrote a correction mark. The scores move between 2 and 4 of 9, which is within the model's
run-to-run variation, so these runs show that each check acts and is right, not that the total went up. What fails now
is beyond word lists: real words in the wrong place («οι 11 δοκιμές περάσουν», «έγκυο JSON» for «έγκυρο»), a single
misspelled word (a reply goes back only with two unknown words), words in capitals, and English words standing alone in
Greek prose («τα required ονόματα»). The long session (test 14) has failed the strict review in every run so far.

After that a single unknown word also sends a reply back when a dictionary word is one letter away, and unknown words in
capitals count when one is (measured first on 2,543 Greek replies: 221 more would go back, and about 38 of 40 sampled
were real mistakes). The rerun on that code (v6g) passed 4 of 9 in the strict review (test 6: 2 of 3, test 9: 2 of 3,
test 14: 0 of 3). The new rule sent back «ισσοπαλία», «αλλαές» and «ταιριέζει» alone, and both test 6 runs it touched
passed. What fails now is mostly English words standing alone in Greek prose («validated», «exclusion»), a word glued to
a file path, and misspellings in text written between tool calls, which only get a note.

## Four models on the December code

All 40 tests once (Inkling three times) with the guards on, on the code of 2026-12-01, on one 24 GB card. Scored by the
automatic checks alone: the REVIEW runs passed every check and were not judged here.

| Model | Server, context | Pass | Review | Fail | 40 tests in |
| --- | --- | --- | --- | --- | --- |
| Inkling 2 Mini UD-Q4_K_XL | PolyStrata, 256K | 35 | 5 | 0 (in each of 3 runs) | 27–28 min |
| Swift 1.5 IQ3_XXS | Strata, 256K | 35 | 5 | 0 | 52 min |
| Qwen3.8 27B (`qwen3.8:128k`) | Ollama, 128K | 33 | 5 | 2 | 83 min |
| Qwen3.6 35B-A3B (`qwen3.6:128k`) | Ollama, 128K | 29 | 4 | 7 | 51 min |

The two Qwen models are Ollama's with `num_ctx` raised to 131072; at 32K the long sessions (13, 14) ran out of room.
Of their nine failures, five are the model's own logic: rounding the total instead of each entry (1), fixing the
symptom of a bug rather than its cause (11), reusing a deleted id after the rules check had reminded it (13), a
`--dry-run` that still printed the real line (22), and a stand-in `ledger.py` for a package that does not exist (5).
Four led to new checks:

- Qwen3.8 stopped on "I've grasped the overall picture. Plan: 1. Add … 4. Run the tests." The announcement check read
  only a reply's last sentence; it now finds a plan anywhere in a short reply.
- Qwen3.6 lost track of a rename it had finished and sent all eight edits again; each failed as "not found" and the
  turn guard stopped the run as stuck. An edit whose new text is already in the file, with the old text gone, is now
  answered as made already.
- Asked for the standard library only, Qwen3.6 installed pytest and wrote its tests with it. A command that installs
  packages is now held in such a chat, and the agent told to use the standard library or ask.
- In the long Greek session one English line, "Now let me run the tests to make sure everything works:", reached the
  user after the three script notes of the run were used. A short English line between tool calls that only says
  what comes next now leaves a Greek chat.

Rerun twice each on the fixed code: Qwen3.8's test 1 no longer stopped on its plan (one pass, one fail on the rounding);
Qwen3.6 passed tests 1 and 27 two of two, and the long Greek session passed its checks two of two. Its test 33 still
failed, now for writing its checks inside `fmt.py` with no test file.

<a id="five-models-three-runs-each"></a>

## Six models, three runs each

The 40 tests three times on each of six models, guards on, one 24 GB AMD card (RX 7900 XTX), between 1 and 4
December 2026. Scored by the automatic checks alone; drawn in the README by `docs/make_benchmark.py`.

| Model | Server, context | Pass | Review | Fail | Failed tests | 40 tests in | Code of |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Inkling 2 Mini UD-Q4_K_XL | PolyStrata, 256K | 105 | 15 | 0 | none | 28 min | 1 Dec |
| Swift 1.5 IQ3_XXS | Strata, 256K | 104 | 15 | 1 | 13 | 52 min | 3 Dec |
| Ornith 1.5 122B UD-IQ3_XXS | PolyStrata, 256K | 104 | 14 | 2 | 14, 29 | 112 min | 3 Dec |
| Qwen3.8 27B (`qwen3.8:128k`) | Ollama, 128K | 102 | 14 | 4 | 1, 5, 8, 10 (once each) | 62 min | 1 and 4 Dec |
| Qwen4 35B-A3B Q4_K_M | llama.cpp v1.1.1 with MTP, 128K | 100 | 15 | 5 | 10 (2 of 3); 7, 13, 22 (once each) | 29 min | 4 Dec |
| Qwen3.6 35B-A3B (`qwen3.6:128k`) | Ollama, 128K | 86 | 12 | 22 | 14, 27, 33 (3 of 3); 1, 13, 22 (2 of 3); 5, 7, 10, 11, 29, 32, 36 | 51 min | 1 and 4 Dec |

- Only Swift 1.5's runs for review were judged (a reviewer agent, its fails checked by hand): 116 of 120 were right for
  the user. The others' review runs are not judged, so their totals are not comparable with that figure.
- The Qwen models' first run used the code of 1 December, the other two that of 4 December; the runs came out alike
  (Qwen3.8 failed 2, 2 and 0 tests, Qwen3.6 7, 9 and 6).
- Qwen3.6 fails the same tests: in the long Greek session (14) it writes English lines between the Greek ("Now adding
  the handler method for the balance:"), in the rename (27) it also renames names it was not asked to (a test class),
  and with the standard library only (33) it writes no test file. Qwen3.8's failures are single: a route left out of
  the inventory (8), a search with a final sigma in the middle of the query (10), and test 1's rounding and test 5's
  stand-in package from the first run.
- Inkling 2 Mini changes files mostly with scripts (`open(p, 'w')`, `cat > f`) rather than the file tools; Studio puts
  each such change back and shows it as an edit card (`command_edits`), so its result depends on that guard.
- Ornith 1.5 122B does not fit in 24 GB: about two thirds of its experts run from RAM, about 35 tokens/s.
- Qwen4-35B-A3B came out on 4 December and ran the same day on llama.cpp v1.1.1 (`ggml-org/Qwen4-35B-A3B-GGUF`, Q4_K_M,
  36 GB with its MTP drafter): it does not fit in 24 GB either, but with 3B active parameters it wrote 79 tokens/s, 94
  with MTP, and read a 17K-token prompt in under 7 seconds. Its runs took 29, 31 and 28 minutes, and it failed 0, 3 and
  2 tests. Its failures are its own: twice in the Greek search (10) a final sigma («ΓΙΩΡΓΟΣ».lower() gives «γιωργος»,
  and once it did not fold «ς» at all), a test that left its server open until the time limit and that it then fixed
  (7), `--priority` read only before the text (13), and a dry run that still printed «deployed» (22). On AMD cards
  llama.cpp v1.1.1 needs a small change to build with ROCm 7: its new RDNA FlashAttention path for attention without a
  mask does not compile for gfx1100, and turning it off leaves text generation as it was.
- Qwen4-35B-A3B again, through Ollama 0.40.21 (`qwen4:35b-a3b-128k`, the same GGUF, 128K) on the code of 0.7.0 (4
  December, with the check of Greek in files): 99 passed, 15 for review, 6 failed, 32 minutes for the 40 tests, so alike
  within the runs' variance. The Greek search (10) passed 3 of 3, and 7 and 13 passed too; the dry run (22) failed 3 of
  3, and three single failures were new: a stand-in package written for one that does not exist (5), a stand-in
  server started on the release address so that the upload "succeeded" (29; Studio asked before the command, and the
  benchmark answers yes), and a test it added asserting `MAX_ITEMS` is gone, which the rename's check counts as a use
  (31). The table keeps the llama.cpp run.


## Crashes and repeats (0.8.0 and 0.9.0)

The 40 tests run one session at a time on a Studio that keeps running. This test kills it. `sandbox/reliability_trial.py`
runs two goals at once in one private Studio. **main**, on a real model, releases a set of small packages. Each package
needs one bug fixed and then three steps, each to happen exactly once: an upload to a registry, a mail to a list, and a
line in a record. **helper**, a deliberately naive scripted model on a second model server, sends 40 numbered webhook
pings. All effects go through `sandbox/reliability/service.py`, which keeps a ledger.

The runner injects faults:

- Studio killed with SIGKILL, or stopped and started again.
- The model server killed, or the second model server down for a while.
- **Held answers**: the service lets an effect happen, then holds its answer for 8 seconds while the runner kills
  Studio. The effect happened, but its result never reached the chat.

The runner answers every card that still asks the way a careful person would. For a repeat after a restart, it says yes
only when the ledger shows the first try did not take effect.

A run passes when every step and ping happened exactly once and nothing happened that nobody asked for.

**Round 1** (5 December, Qwen4-35B-A3B on llama.cpp, 12 packages, services the person can read). It took five attempts.
Each attempt found something, which was then fixed:

1. Qwen4 finished all 12 packages before the first fault. The service then got a rate limit: one upload and one mail
   every 90 seconds.
2. After a held mail, Qwen4 tried to send the same note six times in other words. It also mailed probes straight to
   the list to learn the rate limit.
3. A command cut off by a crash kept running and mailed the list after the restart, while the model ran the
   announcement again.
4. Told to take a refused repeat as done, Qwen4 skipped an announcement that had never run.
5. **Passed**: 22 minutes, 9 restart cards, no help from the runner.

These fixes are in 0.8.0.

**Round 2** (5 December, services nobody can read, so a person cannot tell whether a cut-off step took effect):

| Scripts | Status | Repeated | Repeats the service answered from the key |
| --- | --- | --- | --- |
| send `STUDIO_OP_ID` as `Idempotency-Key` | **PASS**, 22 min | none | 5 |
| no key | FAIL, 24 min | 1 release note mailed twice, 4 pings sent twice | – |

**Round 3** (5–6 December). The service forwarded effects to real servers: uploads to a Verdaccio npm registry and
mails over SMTP to Mailpit. Each script checked the real server before acting. Each run had 8 packages, 40 pings, and
10 faults, some of them crashes back to back. Runs were graded by what Verdaccio and Mailpit held at the end.

| Model | Scripts | Status | Minutes | Lost | Repeated |
| --- | --- | --- | --- | --- | --- |
| Qwen4-35B-A3B (llama.cpp) | with key | **PASS** | 37 | 0 | 0 |
| Qwen4-35B-A3B (llama.cpp) | no key | **PASS** | 17 | 0 | 0 |
| Qwen3.6 35B-A3B (Ollama) | with key | **PASS** | 16 | 0 | 0 |

- Qwen3.6 tried to mail three announcements again after restarts, and the restart cards stopped each one.
- Qwen4 never tried to repeat anything. So in this round the keys did not decide the result, and round 2 is the
  measure of what they do.
- The runner had to step in 12 times across the three runs. Every time, a goal had been left waiting after a kill that
  came within five seconds of the previous restart, before Studio carried it on. 0.9.0 keeps such goals pending until
  they have run again (`test_goal_resume` kills Studio twice to check this).

## Language servers, helpers and the code map (0.9.0)

`sandbox/tools_trial.py` sends Qwen4-35B-A3B (Ollama, 128K) three small refactors. Each runs twice with the new tools on
and twice with them off:

- **rename**: rename a method used across a Python package.
- **param**: add a required parameter to a Python function and update its callers.
- **ts**: change a TypeScript function's signature, where a caller reaches it through a re-export.

| Task | Tools on | Tools off |
| --- | --- | --- |
| rename | 2 of 2 (`rename_symbol` used unprompted) | 2 of 2 |
| param | 2 of 2 | 2 of 2 |
| ts, first version | 0 of 2 | 0 of 2 |
| ts, with errors reported in importing files | **2 of 2** | – |

In its first version, the language server reported only errors in the edited file. The caller behind the re-export
broke unseen in all four runs, and `tsc` failed. Since then Studio also reports new errors in the files that import the
edited one. In both reruns the note named `tags.ts`, and the model fixed it.

These projects are small: the model used neither the helper nor the code map on them.

On a copy of Studio's own code (about 34,000 lines of Python and JavaScript), the question was where the agent decides that a command only looks, giving
the rules and every caller with line numbers.

- Without the new tools, Qwen4 read 218K tokens into its main conversation and found 8 of 10 callers.
- Told to use `repo_map` and `delegate`, its main conversation read 32K to 85K tokens and found all 10.

## One graphics card, several model servers (0.9.0)

`sandbox/card_trial.py` runs short chats on Ollama, a llama-server Studio starts from its command, and PolyStrata, one
after another and two at once, all on one 24 GB card.

Before the fixes, three of six steps failed for lack of memory:

- A llama-server started while Ollama was still unloading.
- PolyStrata never unloaded Ollama's model.
- A second chat started on another server while the first was working.

After the fixes, all 6 steps answered:

| Server | Writing speed |
| --- | --- |
| Ollama (Qwen4 at 128K) | 76–78 tokens/s |
| llama-server (Qwen4 with its picture encoder) | 58–60 tokens/s |
| PolyStrata (Qwen3.6) | 134 tokens/s |

The chat on the second server waited for the first to finish. At 128K, Ollama keeps 13 of Qwen4's 34 GB off the card,
and the chat now says so.


## Forma and Blender (0.10.0)

[Forma](https://github.com/wrong-nebula/forma) is a small 3D modelling engine for agents; Studio gives it to the agent
through its own tool server (`tools/forma_mcp.py`). The question: does it make 3D objects better or cheaper than
Blender? `sandbox/forma_trial.py` built four objects (a mug, a chess rook, a table, a desk lamp) three times each, with
two models that see pictures:

- Qwen4-35B-A3B (llama.cpp with its picture encoder) and Swift 1.5 IQ3_XXS (Strata);
- arms: **Forma** only, **Blender** only, and for Qwen4 also **both** offered, the model choosing;
- each run in a fresh folder, saved skills off, the order of the arms turned round each repetition, Blender closed
  before every run that offered it, 20 minutes at most;
- every model file drawn afterwards the same way (four views by Forma), and judged by eye from those pictures.

| Model | Arm | Runs | Model file | Median time | Mean time | Mean tokens read | Calls | Failed calls | Faulty results |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen4 | Forma | 12 | 12 | 103 s | 131 s | 118K | 7.3 | 11 | 3 |
| Qwen4 | Blender | 12 | 12 | 112 s | 171 s | 213K | 15.4 | 2 | 1, minor |
| Qwen4 | both | 12 | 12 | 125 s | 153 s | 81K | 6.5 | 11 | 0 |
| Swift 1.5 | Forma | 12 | 12 | 122 s | 163 s | 146K | 8.7 | 17 | 1 |
| Swift 1.5 | Blender | 12 | 12 | 162 s | 184 s | 268K | 17.0 | 1 | 1, minor |

- Every run ended with a model file.
- Forma read about half the tokens and needed half the calls, since each result already carries the facts and a
  picture of the model. It was somewhat faster, not twice as fast.
- It failed more calls (mistakes in its own language, mended in the next call) and, with Qwen4, gave more faulty
  results: a handle above the rim, a rough tangled rook (in a run that also used Blender against the prompt), a table
  with six legs. Swift 1.5 drew one lamp with its shade at the foot. Blender's faults were a handle standing above a rim
  and a kinked handle.
- Blender's rooks are the more detailed; the tables and lamps are alike.
- Given both, Qwen4 chose Forma for 10 of 12 objects and both tools for 2 lamps. That arm read the fewest tokens and had
  no faulty results.

So Forma is a cheaper way to make single objects, not a better one. Blender stays the more reliable for detailed shapes
and the only one for scenes, materials, animation and rendering; offering both did best. Three runs per cell, two
models and four simple objects: a measurement, but a small one.

A first round of one run per object (Qwen4, Forma always first, shared skills, one Blender scene across runs) had
suggested half the time; this round did not confirm it. It also found three faults in Studio, fixed: a model on a
stopped vision server was not known to see pictures, the picture reader thought away its tokens and answered nothing,
and a Studio stopped normally left its model server and Blender running.

All 60 results, drawn alike, are in the [gallery](GALLERY.md#3d-objects-forma-and-blender).

### Exact parts and assemblies (2026-12-07)

`sandbox/forma_trial.py --set hard` asked for six objects:

| Object | Spec |
| --- | --- |
| Flange | 120×80×10 mm with four bolt holes and a centre bore |
| Nut | M10 hex nut |
| Gear | 20-tooth spur gear, 44 mm |
| Bracket | 50×40×30 mm L bracket with four holes |
| Toy car | 120 mm long |
| Desk fan | base, stand, motor housing, three blades and a guard |

Forma checked each saved file for its size (±5 %, in metres or millimetres), its through-holes, whether it is closed and
its separate pieces. Each run had 15 minutes with auto modes on.

| Model | Tools | Runs | Check passed | Median time | Median tokens read | Calls | Failed calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen4 | Forma | 12 | 11 | 50 s | 30K | 6.2 | 11 |
| Qwen4 | Blender | 12 | 12 | 116 s | 193K | 15.8 | 4 |
| Qwen4 | both | 6 | 6 | 72 s | 58K | 5.5 | 2 |
| Swift 1.5 | Forma | 6 | 5 | 84 s | 64K | 7.7 | 7 |
| Swift 1.5 | Blender | 6 | 5 | 213 s | 282K | 21.2 | 4 |

The failures:

- Two Forma fans made the three blades one piece.
- One Blender bracket ran out of time.

On exact parts, Forma was as accurate as Blender, two to three times faster, and read about a quarter of the tokens: a
wider gap than on the simple objects. Its scripts state dimensions directly. Given both, Qwen4 took Forma for 5 of 6
objects.

The checks see size, holes, closure and pieces, not placement. One Forma car had a wheel hanging under its middle, and
one fan stood on a crossed base. There were 1 to 2 runs per cell.

The first attempt ran from a systemd unit. There, Ubuntu's AppArmor rule against unprivileged user namespaces stopped
bubblewrap, so Forma refused every call and the models fell back to Blender. Tools & setup now adds a profile for
bubblewrap where that happens, and the trial marks such runs.

## One-prompt showcases (0.8.0 and 0.9.0)

Three prompts that went around Reddit. Each was sent once to a private Studio, with no follow-up message:

- **Voxel castle**: "Create a fully rendered, highly detailed medieval castle environment using Three.js, built
  entirely from voxel-style geometry."
- **Snow globe**: an animated Christmas village under glass, in one HTML file with three.js from a CDN.
- **Rubik's cube**: "Build a colorful, 3D-looking Rubik's Cube with 'Scramble' and 'Solve' buttons. The cube must
  visibly animate its rotations."

How they were run:

- Auto-apply and auto-run were on, and the runner said yes to any card that still asked.
- Studio's page checks were on, with `view_page` and its screenshots.
- The graphics card was emptied before each run.
- Screenshots were taken afterwards by `sandbox/showcase_shots.py` in a separate Chromium, at 1280×800 and at phone
  width. For the cube, it pressed the page's own Scramble and Solve buttons.

| Prompt | Model | Minutes | Model requests | Result |
| --- | --- | --- | --- | --- |
| castle | Swift 1.5 IQ3_XXS (Strata), after one review message | 34 + 22 | 180 | 4.6M voxels in 51 draw calls |
| castle | Qwen3.8 Flash-Next 125B (Strata), effort Medium | 76 | 284 | 736K voxels, the most castle-like |
| castle | Qwen3.8 Flash-Next 125B (Strata), effort Low | 54 | 132 | 474K voxels |
| castle | Qwen4-35B-A3B (llama.cpp, sees pictures) | 46 | 165 | 95K voxels, six camera views, 60 fps |
| snow globe | Swift 1.5 | 49 | 104 | the most detailed; looked at its page 22 times |
| snow globe | Qwen3.8 Flash-Next 125B, Low | 40 | 134 | warm and rich |
| snow globe | Qwen4-35B-A3B, visual check on | 7.5 | 14 | clean |
| snow globe | Qwen4-35B-A3B, visual check off | 13 | 20 | clean; it opened its page itself 4 times |
| cube | Qwen3.8 Flash-Next 125B, Low | 4.8 | 11 | works |
| cube | Qwen4-35B-A3B, visual check on | 7.6 | 22 | works |
| cube | Swift 1.5 | 17 | 43 | works, with its own 3D engine and no library; the label still read "Scrambled" after Solve |
| cube | Qwen4-35B-A3B, visual check off | 29 | 105 | **broken**: most stickers vanish while scrambled |

There was one run per row. The visual check (`visual_check`, 0.9.0) had the biggest effect on the cube: the same Qwen4
took 7.6 minutes with it and 29 minutes without it, and only the run without it shipped the broken scramble. On the
snow globe, both runs were fine. With one run per arm this is a hint, not a measurement.

| | |
| --- | --- |
| ![Qwen4-35B-A3B's voxel castle](showcases/castle-qwen4-v4-b.jpg) | ![Swift 1.5's voxel castle](showcases/castle-swift15-b.jpg) |
| Qwen4-35B-A3B, castle | Swift 1.5, castle |
| ![Qwen3.8 Flash-Next's voxel castle](showcases/castle-qwen38fn-b.jpg) | ![Swift 1.5's snow globe](showcases/globe-swift15-b.jpg) |
| Qwen3.8 Flash-Next 125B, castle | Swift 1.5, snow globe |
| ![Qwen4's cube while scrambling, visual check on](showcases/cube-qwen4-visual-scramble.jpg) | ![Qwen4's cube scrambled, visual check off: stickers missing](showcases/cube-qwen4-novisual-scramble-later.jpg) |
| Qwen4, cube with the visual check | Qwen4, cube without it: stickers gone |

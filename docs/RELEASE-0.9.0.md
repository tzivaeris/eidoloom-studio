# Eidoloom Studio 0.9.0

The agent can now work on large codebases without filling its context. It can hand reading to a helper, ask for a map of
the code, and hear from a real language server which errors an edit brought. Studio now also gets a command line and a
Python SDK, a step-by-step view of each run, and a check that a page looks right before the run calls it done. Several
model servers can now share one graphics card. Upgrading from 0.8.x is `git pull` and `./install.sh` again.

## Large codebases

- **Helper agents.** The `delegate` tool hands a question to a helper. The helper is the same model in a fresh
  conversation, limited to tools that only read: listing, reading, searching, and commands that only look. It has up to
  20 steps and ends with a report, and only that report reaches the main conversation. The chat shows the helper as one
  card with its task, steps, tokens and time, with its calls inside.
- **Code map.** `repo_map` lists the project's code files, most used first, with their classes, functions and line
  numbers. It can rank them for given words or narrow to a folder. `find_symbol` gives a name's definitions and every
  use. Python is read by its own parser and fourteen other languages by their definition lines (`repomap.py`, standard
  library only).
- **Language servers.** Tools & setup → Language servers installs pyright and typescript-language-server, both pinned.
  After each edit of Python, JavaScript or TypeScript, the agent hears which errors the edit brought. That covers the
  edited file and the files that import it, including through a re-export. `find_symbol` then gives the server's real
  references, and the new `rename_symbol` renames a name everywhere through edit cards. The servers run only for folders
  with the Sandbox off, since they may load code the project names.
- **Commands that only read.** `sed -n 'A,Bp'` and quoted patterns such as `grep -n "a\|b"` now count as looking, so
  helpers are no longer refused them.

Tried with Qwen4-35B-A3B on a copy of Studio's own code: with a helper and the code map, the main conversation read 32K
to 85K tokens instead of 218K and found 10 of 10 callers instead of 8. In a TypeScript change reached through a
re-export, the first version of the language-server check missed the broken caller in 4 of 4 runs. Reporting errors in
importing files fixed it in 2 of 2.
[BENCHMARK.md](BENCHMARK.md#language-servers-helpers-and-the-code-map-090) has the numbers.

## Seeing what a run did

- **Step by step.** The gauge button in a chat's header opens the chat's runs as a tab. It shows each model request with
  the tokens read and written, each tool call with its time and result, the split between model time and tool time, and
  every Studio check that acted. Every chat event now carries its time.
- **A look before a page is done.** A run that changed a page served by the project's server must look at it before it
  ends, at a desktop width and a phone width, and fix what does not match. If it has not, Studio asks it to, once
  (`visual_check`). In the one-prompt showcases, the same Qwen4 built a Rubik's cube in 7.6 minutes with the check and in
  29 minutes without it, and only the run without it shipped a broken scramble.
- **Libraries from public CDNs** (jsDelivr, unpkg, cdnjs, esm.sh, Google Fonts and others) now load in the Live tab and
  in `view_page`.

## Command line and SDK

`./eidoloom run --model NAME "what to do"` runs the agent on a folder through a private Studio of its own, or through a
running one with `--url`. It supports `--json` events, `--goal`, `--yes` for cards that ask, and `--no-guards` for
comparisons. `./eidoloom models` lists the models. `eidoloom_sdk.py` does the same from Python with the standard library
only. A private data folder used again signs in again.

## One graphics card, several model servers

A trial of Ollama, a llama-server Studio starts, and PolyStrata on one 24 GB card found three out-of-memory failures.
All three are fixed:

- Studio now waits until Ollama's models are really unloaded before starting another server.
- PolyStrata now unloads Ollama's models too.
- A chat on one program now waits while a chat on another program holds the card, and says so (`card_wait`).

A model that Ollama runs partly on the CPU is named in the chat, with how much of it did not fit. A model server that
Studio started and that an earlier Studio left running after a crash is stopped at the next start.

## Crashes and repeats

0.8.0's reliability test now also runs against real services: a Verdaccio npm registry and a Mailpit mail server, with
crashes back to back. Qwen4 with and without idempotency keys, and Qwen3.6 with them, all passed: nothing lost and
nothing repeated in what the registry and the mailbox held. One gap was fixed. A goal cut off by a second kill within
five seconds of a restart was left waiting. It now stays pending until it has run again.
[BENCHMARK.md](BENCHMARK.md#crashes-and-repeats-080-and-090) has every round.

## Benchmarks

[BENCHMARK.md](BENCHMARK.md) adds four sections:

- the reliability rounds;
- the language-server trial;
- the one-card trial;
- the one-prompt showcases (voxel castle, snow globe, Rubik's cube) on Swift 1.5, Qwen3.8 Flash-Next 125B and
  Qwen4-35B-A3B, with screenshots.

Their runners are in `sandbox/`: `reliability_trial.py` (with `reliability/`), `tools_trial.py`, `card_trial.py`,
`oneshot_trial.py` and `showcase_shots.py`.

## Tests

2224 backend checks and 718 browser checks pass on this release, with none skipped. The new checks cover:

- helper agents: the card, read-only tools, and only the report reaching the main conversation;
- the code map and `find_symbol`;
- language-server errors in the edited file and in the files that import it, and `rename_symbol`;
- quoted patterns and `sed -n` counting as looking;
- the command line, the SDK, and a private data folder used again;
- the step-by-step view;
- the visual check;
- runs on different model servers waiting their turn for the card, and the CPU notice;
- a goal surviving two kills in a row.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

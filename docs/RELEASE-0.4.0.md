# Eidoloom Studio 0.4.0

Changes are asked for even when a script makes them, updates are tested on a real model before they stay, and four
models now pass the benchmark. Upgrading from 0.3.x is `git pull` and `./install.sh` again.

## New

- **Edits made by commands ask like edits.** Some models change files with a script (`cat > f`, `open(p, 'w')`)
  instead of their edit tools, so you saw no change card and could not say no. Now, when a command looks like it
  writes files, Studio keeps their text first, then puts each file it changed or made back and shows the change as an
  edit card, kept only on your yes (or at once with Auto-apply, with an undo point). Only the files' text is put back,
  not anything else the command did.
- **Updates check models.** An update of Strata or PolyStrata runs five quick agent tests from Studio's benchmark on a
  model you choose, before and after. If a test that passed before fails after, or the model stops answering, the
  earlier version goes back. **Check now** runs the same tests on any model, for example after you update Ollama.
- **Cards that must ask wait for you, whatever the auto modes say**: a change you allowed again, a command naming a
  file with a rejected change, and a rejected change a command made.
- **A check runs in a copy of your folder** when you asked for a safe mode of a script (`--dry-run`, "without running
  anything") and a command runs it without the flag. Only files reached by relative paths are protected: the network,
  databases, services and other paths are not; the Sandbox with its internet off is what keeps a command from those.
  Files a run's commands left behind are named to the agent once, to remove or explain.
- **An audit log** (`data/audit/<year-month>.jsonl`, only ever added to): cards and answers, file changes, commands,
  what Studio's checks did, sharing and rights, refused requests, sign-ins. Admins read it with `GET /api/admin/audit`.
- **Greek spelling and grammar on replies.** Replies are checked against LibreOffice's Greek dictionary and a grammar
  checker for articles and adjectives that cannot agree, «θα» with a simple past and similar mistakes. Missing accents
  are mended; other mistakes send the reply back once, naming the words. A slip into another language that the model
  corrects itself is mended, stray foreign words are removed or turned into Greek, and English inside Greek sentences
  is sent back. Each rule was measured on this project's past Greek replies, and the checks on a fixed set of 80 replies
  judged by a person (`sandbox/greek_set.py`).
- **Four checks from the December benchmark.** A short reply that sets out a plan and stops is asked to carry on; an
  edit already in the file is answered as made, not as a failure; package installs are held when you asked for the
  standard library only; and a short English line between tool calls no longer reaches you in a Greek chat.
- **Local models**: each PolyStrata profile gets its own ban on other scripts (they do not share one vocabulary), and
  the docstring rule also covers functions a command adds.
- **Tools for people judging runs**: `sandbox/review_sheet.py` makes a page of the benchmark's judged and failed runs
  for a person's verdicts; tests list the parts a machine could not test instead of counting them as passes.

## Benchmark

The 40 agent tests with the guards on, on one 24 GB card, scored by the checks alone (pass, review, fail):

| Model | Server, context | Pass / review / fail | 40 tests in |
| --- | --- | --- | --- |
| Inkling 2 Mini UD-Q4_K_XL | PolyStrata, 256K | 35 / 5 / 0, in each of 3 runs | 27–28 min |
| Swift 1.5 IQ3_XXS | Strata, 256K | 35 / 5 / 0 | 52 min |
| Qwen3.8 27B | Ollama, 128K | 33 / 5 / 2 | 83 min |
| Qwen3.6 35B-A3B | Ollama, 128K | 29 / 4 / 7 | 51 min |

llama.cpp, LM Studio and vLLM were checked as model servers too: Studio worked with all three. Details in
[BENCHMARK.md](BENCHMARK.md#four-models-on-the-december-code) and the README.

## Fixed

- Updating MCP for Blender left Blender's add-on old, so some tools stopped working; the update and its rollback now
  copy the matching add-on and restart a Blender Studio started.
- Removing a stray word squeezed every double space in the text, which flattened indented lists.
- A stray word in a finish summary was never caught.

## Updated

Monaco 0.58.0.

The full list is in [CHANGELOG.md](../CHANGELOG.md).

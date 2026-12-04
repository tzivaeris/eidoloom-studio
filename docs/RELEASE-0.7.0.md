# Eidoloom Studio 0.7.0

The Greek an agent writes into files is now checked like its replies, Studio can use several model servers at once,
the run journal of 0.6.1 becomes a proper write-ahead log, and the benchmark has a sixth model, Qwen4-35B-A3B,
released the same day. Upgrading from 0.6.x is `git pull` and `./install.sh` again.

## New

- **Greek in files.** Until now Studio checked only the agent's replies in the chat, so misspelled Greek in comments,
  docstrings and README files reached the project unseen: over the December benchmark of six models there were about 50
  such mistakes, among them «αλφάβητρο», «Μετρέπει» and «συνδυασμόροι», and one comment with Chinese inside («τον
  ακολουθεί另一个 γράμμα»). Now, when an edit adds Greek to comments, docstrings or Markdown, the words neither Greek
  dictionary knows, characters of another script and words mixing Greek and Latin letters are named in the edit's
  result, and the agent corrects them in the file. The edit itself is applied. Strings (mostly test data), quoted words,
  names and punctuation are left alone, and other scripts are allowed when the user writes about that language. Measured
  on the benchmark's files, about 9 in 10 of the words it names are real mistakes; on Qwen4's Greek tests the misspelled
  words left in its files fell from 12 to 4.
- **More model servers.** Account & settings → Models → **More model servers** adds servers beside the main one: a
  name, an address and a key if the server asks for one (config `model_servers`). Their models join the picker, named
  with their server, and a chat on one of them talks to that server with its own key; a model the main server also has
  stays the main server's. Any server with the OpenAI API works: llama.cpp's `llama-server`, LM Studio, vLLM, another
  Ollama. Qwen4-35B-A3B ran on llama.cpp the day it came out, before Ollama had it; now both can sit in one picker.
- **Benchmark: six models.** Qwen4-35B-A3B joins the README's bars: 100 passed, 15 for review and 5 failed of 120 runs,
  and with 29 minutes for the 40 tests as fast as the fastest model measured. It ran on llama.cpp v1.1.1 with its MTP
  drafter on one 24 GB AMD card, at 79 tokens/s, 94 with MTP ([docs/BENCHMARK.md](BENCHMARK.md#six-models-three-runs-each)).

## Safer restarts

0.6.1 added a journal of tool calls so that a goal carried on after a restart knows what already ran. In 0.7.0 that
journal is a write-ahead log:

- A call whose journal entry cannot be written (a full disk) does not run unseen: a command asks even with auto-run on
  and says why, and other tools are refused.
- Nothing is removed before what replaces it is on the disk: the journal is cleared only after the chat that holds the
  calls' results is saved with fsync, and a chat records which journals it has noted, so a stop at any moment of a
  restart neither loses the note nor adds it twice. A goal whose journal could not be noted waits for the user instead
  of carrying on blind.
- A command from before the stop also asks again when it repeats one in other words: the same step after a `cd`, the
  same script (`bash deploy.sh` and `./deploy.sh --force`), the same `git` subcommand, the same file appended to, the
  same make or npm target.

These checks read what a command says, not what it does; the Sandbox and the rights of Studio's account remain the
security boundary (SECURITY.md, "Checks that are reminders, not walls").

## Tests

2128 backend checks and 713 browser checks pass on this release. The new checks cover a SIGKILL in the middle of a
reply, a stop between saving the note and removing the journal, a journal that cannot be written, repeats in other
words, the Greek of files (misspellings, other scripts, what is left alone), and a second model server beside the
main one (its models listed, a run sent there with its key and not to the main server).

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

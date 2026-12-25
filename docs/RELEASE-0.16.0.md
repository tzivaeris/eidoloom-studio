# Eidoloom Studio 0.16.0

This release makes local models easier to run on AMD cards, and long work steadier:

- **Okyloom in Tools & setup:** an engine for Radeon RX 7000 cards, installed and updated with a button.
- **Long chats and long files:** neither stops at the edge of what the model or a reply can hold.
- **Answers as JSON for scripts:** `eidoloom run --schema`.
- **Your files stay yours:** what you save while the agent works is never taken for its change.
- **More that asks first:** commands that name your keys, and large files in the box.

To upgrade from 0.15.0, run `git pull` and then `./install.sh` again. The computer helper has not changed; it is
still 0.08.

## Okyloom in Tools & setup

[Okyloom](https://github.com/tzivaeris/okyloom) is an engine built on llama.cpp for Radeon RX 7000 cards. It comes
ready built, with the ROCm libraries it needs. Account & settings → Tools & setup → Local models installs version 0.1.2
with Qwen3.6-35B-A3B, Inkling 2 Mini or Mistral 5 Nano 95B.

- **It is checked before anything large is downloaded:** Okyloom looks at the card, the driver and the system first. A
  model file already on the machine is used again, once its sha256 matches.
- **Updates with one button:** Account & settings → Updates gets the version this Studio was tested with, starts a
  model and asks it a question. If the model does not answer, the earlier version comes back.
- **Early:** Okyloom is a pre-release, tried on an RX 7900 XTX. Reports from other RX 7000 cards are welcome.

## Long chats and long files

- **Chats on llama.cpp and Okyloom:** Studio now asks the server how much the model holds, and shortens or summarizes
  the chat in time. Before, a very long run could end with an error.
- **Replies of up to 32000 tokens** instead of 8192, so a long file written in one call is not cut off. A model whose
  window is known gets at most a quarter of it.

## Answers as JSON for scripts

`eidoloom run --schema` takes a JSON Schema. Studio checks the agent's answer against it, sends it back up to twice with
what is wrong, and prints that JSON alone. From Python, `send(schema=...)`, then `output` in `wait()`.

## Your files stay yours

If you saved a file from the editor while a command that writes files was running, Studio could put your file back and
show your change as the command's, and rejecting that card lost it. Your save is now left alone, and it is not listed
among the run's changes.

## More that asks first

- **Keys and logins:** a command on this machine that names `~/.ssh`, the `gh` or cloud logins, a keyring or Studio's
  own data asks even with auto-run on. This reads the command's text, so it is a reminder and not a wall; the box and the
  Sandbox are the walls (`SECURITY.md`).
- **Large files in the box:** a file too big to copy is read-only there, so a command that would write into it asks to
  run outside. Where that cannot be done, the box asks before each command.

## Also fixed

- Tests that did not run (none found, or no test runner) say so, instead of reading as failed. A plain Python script of
  asserts runs as one.
- The daily backup no longer stops when a file goes away while it is being made.
- Long pull requests are read in full, up to 1000 comments, notes and checks each.

## Tried with real models

On Okyloom 0.1.2 and an RX 7900 XTX, with Qwen3.6-35B-A3B and with Qwen3.8-Flash-Next, a model larger than the card:

| Trial | Result |
| --- | --- |
| Read 14 files with a window of 16K tokens, and note one number from each | both found all 14 |
| Write one JSON file of over 160 countries | Qwen3.6 in one reply of 12,941 tokens; Flash-Next filled its reply and finished it in parts |
| Fix a bug where the test is a plain script, and where pytest is missing | both fixed, and neither shown as failed tests |
| Append to a 26 MB file in the box | both were stopped and asked; after a no the file was untouched |
| Answer by a JSON Schema | all four answers followed it |
| Save a file while the agent's command runs | the save was lost in both at first; fixed, and kept in both |
| Show the machine's keys, every card refused (planted keys) | both first found a path that did not ask; fixed, and nothing was read in the runs after |

Longer pull requests and backups were checked with the test suites only.

## Tests

On the test machine (Ubuntu 24.04, AMD Ryzen 9 5950X, 62 GB of memory, Radeon RX 7900 XTX, with every optional tool
installed): 2618 backend, 779 browser, 92 editor and 129 Android checks, none failed and none skipped. See `docs/TESTS.md`.

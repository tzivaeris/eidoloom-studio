# Eidoloom Studio 0.17.0

A small release: the local models on AMD cards can see.

- **Okyloom's models read pictures:** attached ones, and the pages they make themselves.
- **Qwen4-35B-A3B** joins them.
- **Okyloom 0.1.3** starts replies sooner as a chat goes on.
- **Studio stops at once**, with its tool servers.

To upgrade from 0.16.0, run `git pull` and then `./install.sh` again. The computer helper has not changed; it is
still 0.08.

## Pictures on Okyloom

Account & settings → Tools & setup → Local models → Okyloom now installs these models with pictures:

| Model | Context | Download | Card |
| --- | --- | --- | --- |
| Qwen3.6-35B-A3B | 128K | 23.6 GB | 16 GB |
| Inkling 2 Mini | 128K | 18.2 GB | 16 GB |
| Mistral 5 Nano 95B | 128K | 56.7 GB | 24 GB, and 64 GB of RAM |
| Qwen4-35B-A3B | 64K | 36.9 GB | 24 GB |

- **Files already on the machine are used again**, once their sha256 matches. That now includes the ones Ollama has. If
  Ollama later removes such a model, install it again in Tools & setup.
- **A text-only model installed before keeps working.** The one with pictures is added beside it, and only the picture
  file is downloaded. Mistral 5 Nano still has a text-only choice, about a tenth faster, for cards with 20 GB.
- **Qwen4 fills nearly the whole card**, so nothing else fits beside it.
- **Early:** Okyloom is a pre-release, tried on an RX 7900 XTX with 24 GB. The card sizes above are estimates for other cards,
  and reports are welcome.

## Okyloom 0.1.3

With 80 new tokens, as in the small steps of an agent, a reply starts after 0.1 seconds instead of 0.18 with Qwen3.6 and Qwen4,
and after 0.65 instead of 0.7 with Mistral 5 Nano. Account & settings → Updates offers the new version to an Okyloom installed before.

## Also fixed

- With a tool server in Docker that ignores signals, stopping or restarting Studio's service took 15 seconds. Studio now
  ends its tool servers itself, with their containers.

## Tried with real models

Installed through Tools & setup with Okyloom 0.1.3 on an RX 7900 XTX, in an empty home folder. Each of the four models read a
table with Greek names, a number in a picture, and the colour of a word on a page it opened with `view_page`: all right.

## Tests

On the test machine (Ubuntu 24.04, AMD Ryzen 9 5950X, 62 GB of memory, Radeon RX 7900 XTX, with every optional tool
installed): 2626 backend, 779 browser, 92 editor and 129 Android checks, none failed and none skipped. See `docs/TESTS.md`.

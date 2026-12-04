# Eidoloom Studio 0.6.0

Commands are safer to leave on auto-run, goals survive a restart, and local models keep their chats inside their
context window. Most of it came from an overnight run of Ornith 1.5 122B and a long goal with faults injected on
purpose (the engine killed, Studio killed and restarted). Upgrading from 0.5.0 is `git pull` and `./install.sh` again.

## New

- **Execution safety.** A command's result names what it left running (a server, a worker) with its process number
  and port, and before a run ends the agent is reminded of anything still running that its summary does not mention.
  Commands with effects outside the project ask even with auto-run on, and the card says why: pushing to Git,
  publishing a package, a deploy or publish script without `--dry-run`, sending data to another server, ssh and scp,
  `sudo`, changing system services or scheduled commands, ending processes the run did not start, deleting paths
  outside the project. In a Sandbox without the internet the network ones cannot reach anything and do not ask.
- **A dry-run check stays in its copy.** When a chat asks for a safe mode and a command runs the script without it,
  the command runs in a temporary copy, and now the project's own path in the command (`/work` in the Sandbox, the
  full path on the machine) points at the copy too: a model's `cd /work && bash deploy.sh` had run the real deploy.
- **Goals carry on after a restart.** A goal that was working when Studio stopped (a crash, a restart, a power cut)
  starts again by itself when Studio starts, told that its last step may not have finished. Before, it stayed
  "active" with nothing working until someone pressed Continue.
- **Local models' context windows count.** A Strata or PolyStrata model's window comes from its profile, so long
  chats are shortened and summarized in time, and a prompt the engine refuses as too long is summarized and sent
  again instead of ending the round. A goal had reached 131,720 tokens of a 131,072 window and stopped.

## Fixed

- An edit that uses a name only a rejected edit defined is held: it had left the file raising NameError.
- Words quoted in Studio's own spelling notes were taken as the user's, so the second look accepted the misspelling.
- A model bigger than the graphics card was called short of memory; the warning now needs other programs holding
  the card.
- Asking to keep a function's behaviour ("without changing what it does") sent its tests into the dry-run copy.
- The reminder about files left behind named an install's lock file (`package-lock.json`) and files the project's
  own scripts write (a `test.log` from `run_tests.sh`).

## Benchmark

The README now shows the December benchmark as bars: five local models, the 40 tests three times each
([docs/BENCHMARK.md](BENCHMARK.md#five-models-three-runs-each)). On this release's code Swift 1.5 ran 42 tests
three times: the task was done in 117 of the 120 runs of the 40 shared tests (119 in the previous run), every
failure was the model's answer rather than a Studio fault, and the two new tests ("check a server, leave nothing",
"publish refused") passed 6 of 6. The route-inventory test now also fails a reply that says an API route answers
HEAD when the project answers 405.

## Tests

2096 backend checks and 712 browser checks pass on this release. They run Studio against mock
models.

The full list is in [CHANGELOG.md](../CHANGELOG.md).

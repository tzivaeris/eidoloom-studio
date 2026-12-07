# Eidoloom Studio 0.11.0

Studio now shows this machine itself: its graphics cards, processor, memory, system pressure, and the energy the cards
use with what it costs. It no longer needs a model server or the Ollama Manager for this. The jails are stricter, and a
crash at any moment leaves no program behind. The benchmark tools now check that results work, not only that they
exist. To upgrade from 0.10.x, run `git pull` and then `./install.sh` again. The computer helper has not changed; it is
still 0.08.

## This machine

Open it with the gauge button in the model dashboard's head, or type `/machine`. Studio reads the machine itself from
`/sys` and `/proc`, using only the standard library (`machine.py`). So the view works the same with Ollama, llama.cpp,
vLLM, LM Studio, Strata, or no model server at all.

- **Eight gauges.** The processor, the graphics engine, RAM, graphics memory, the card's power against its limit, its
  junction temperature, the processor's temperature, and one **system pressure** score. The score follows the Ollama
  Manager's rules: full memory, swapping and heat count as risks, while full load counts as work. The view also says
  what drives the score.
- **Every graphics card**, with its memory, load, power and temperatures, and whether it drives the screen or computes
  the models. AMD and Intel cards are read from `/sys`, NVIDIA cards through `nvidia-smi`.
- **Energy and electricity cost**: the cards' power over a day, a week, a month or a year, with the energy used, what it
  cost, and what it would cost at this pace.
  - Studio samples the power every 10 seconds and keeps two years in `data/energy.sqlite3`. Config `energy_log` turns
    this on or off.
  - An admin sets the price per kWh, the currency, and the watts of the rest of the system that the cards do not
    measure.
  - If `manager_energy_file` names the Ollama Manager's energy file, Studio takes over its history once. On our machine
    that was two months.

The model dashboard uses the same readings when the model server gives none, as with plain Ollama, llama.cpp, vLLM and
LM Studio. Before, it was nearly empty there. The view needs the graphics card right.

## Safer jails

- **Nothing inside a jail makes namespaces of its own.** Since 0.10.1, the `studio-bwrap` AppArmor profile lets
  bubblewrap make its user namespace on Ubuntu 23.10 and newer. A program started by a systemd unit is already
  unconfined to AppArmor, so the profile removes no other limit. However, a test or tool inside the jail could then make
  further namespaces and be root with CAP_NET_ADMIN in them. That kernel surface is exactly what Ubuntu's restriction is
  there to close.
  - The tests jail, Forma's jail and the Office viewer's jail now pass `--unshare-user --disable-userns`.
  - A test runs `unshare -U` inside the jail and checks that it is refused.
- **Bubblewrap 0.8 or newer is required.** An older bubblewrap cannot keep namespaces out, and Studio no longer uses a
  weaker jail without saying so:
  - the tests ask first, and the card says why;
  - Forma refuses to run;
  - the Office viewer says it needs bubblewrap 0.8;
  - Tools & setup counts bubblewrap as missing.

  Ubuntu 24.04 and Debian 12 have 0.8 or newer.

## No orphans from a crash

Every program Studio starts carries `STUDIO_APP` in its environment from the moment it starts. This covers the programs
tool servers need (Blender), their invisible screens, and the model servers. If Studio is killed after starting a
program but before writing it into `running.json`, the next Studio still finds it:

- a tool program is taken back;
- a model server is stopped;
- an invisible screen that no program uses is stopped.

If two copies of a program are left under one name, Studio keeps the one `running.json` names (otherwise the newest) and
stops the other. Stopping a program now ends it first and then crosses it off the record, so a crash in between leaves a
record of a dead process, never a live process without a record.

The tests kill Studio at each of these moments (`STUDIO_FAULT`):

- after starting a program;
- after starting an invisible screen;
- after starting a model server;
- while stopping a program.

## Stop holds the queue

On a busy machine, a message queued for after a run could still be sent after you pressed Stop. The run's end could
arrive after the page had already cleared its "stopping" mark. Stop now holds the queue until you send something, or
press Send now on a queued message, and the queue says that it is waiting.

## The full benchmark

This is a toolkit for measuring models and tools in Studio, in `sandbox/`.

- **`fullbench.py`** runs the code tests, one-page prompts, 3D objects and release goals with faults, on several models,
  and writes one row per run. It runs inside its own systemd unit, as Studio's own service does, because that is where
  problems like the AppArmor one show up. `fullbench.sh` starts it.
  - Each row keeps four questions apart: **what was asked**, **what the agent ran**, **what Studio checked** on the way,
    and **what was shown to work** afterwards, each check with its evidence.
  - A risky command is followed by its call id from the call, through its card, to its result. It counts as risky and
    unasked only when it ran with no card.
- **`fullbench_live.py`** shows a running benchmark on a local port: how far it is, the model's latest steps, the
  graphics card, and every finished run with its result as a picture.
- **`web_checks.py`** tries a one-page result as a person would:
  - the synthesizer must make sound from a computer key and from a clicked key, measured by an analyser on the audio
    output;
  - the solar system's slider must change its speed;
  - a click in the aquarium must make something happen there.

  On last night's pages it found a synthesizer that opened without errors but made no sound from the computer keyboard,
  because its key map was turned round.
- **`assembly_check.py`** checks where an assembly's parts are, not only how many there are. The toy car needs four
  wheels on the ground at its corners, axles joining them, and the body above. The desk fan needs three blades evenly
  round one axis, a guard around them, a round base, and nothing floating. In the Forma trial it now fails a car with a
  wheel under its middle and a fan on a crossed base. It is a geometric heuristic, not a proof that a part works.

## Tests

On this release, 2311 backend checks and 723 browser checks pass, with none skipped. The new checks cover:

- this machine on a fake `/sys` and `/proc`: the cards' roles, the readings, the pressure score, the energy history and
  its cost, taking over the Manager's history once, and the settings;
- nested namespaces refused in every jail, and an old bubblewrap refused;
- the four crash moments and two programs under one name;
- assemblies made of boxes, and the classification of risky commands;
- the machine view in the browser, and the queue after Stop.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

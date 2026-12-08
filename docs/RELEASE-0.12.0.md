# Eidoloom Studio 0.12.0

This release is mostly about sound. The agent has a sound synthesizer for game and interface sounds, and the sound
effects engine no longer repeats one sound for different descriptions. A model that only thinks and writes nothing is
asked again with less thinking. Every command's result now says whether the command really ran. To upgrade from 0.11.x,
run `git pull` and then `./install.sh` again. The computer helper has not changed; it is still 0.08.

## A sound synthesizer

Tools & setup → **Sound synthesizer** gives the agent `synth_sound` (`tools/synth_mcp.py`, standard library only). It
makes a sound from a recipe, the way sfxr and ZzFX make game sounds. A model trained on recordings has to guess such a
sound instead.

- **Layers in time.** A recipe can combine:
  - tones that sweep, with vibrato in semitones;
  - white, pink or brown noise through filters that sweep;
  - struck notes with a marimba, xylophone, bell, glass, wood, kalimba or music-box timbre (modal synthesis with the
    click of a mallet);
  - plucked strings.
- **Exact output.** Each file is exactly as long as asked: mono, 16-bit WAV, at the asked peak level.
- **Checks in the answer.**
  - With a scale ("G major pentatonic"), notes outside it are named.
  - Silence before the sound is named in milliseconds. A model that started its first layer at 0.15 s had left 23 of a
    brief's 285 files without the clean start the brief asked for, and called the starts clean.
  - The answer has a picture of the waveform and spectrum to check by.
- **Safe replacement.** A replaced file goes to the project's trash.

`synth_spec` explains the recipes with examples. `make_sound` now sends short, musical or exact sounds to the
synthesizer: MOSS-SoundEffect learned from recordings of the world, cannot play given notes, and makes nothing under
0.5 s.

On a 16-sound brief for a brick-breaking game, a model with both tools chose the synthesizer for every sound. It
finished in 4.3 minutes with 177K tokens. MOSS alone took 44 minutes and 2.5M tokens, and made a ghost sound that was
nearly silent. We also tried AudioFly (iFlytek, Apache-2.0, 1B) directly. It always makes 10 seconds and ignores the
asked length. Prompted for one sound followed by silence and then cut around its loudest moment, it made a good coin
and explosion, but its fanfare had no notes and its "multiball" sound was a click. `sandbox/sound_trial.py`,
`sound_report.py`, `sound_report_page.py` and `audiofly_trial.py` run these trials.

## Sound effects that hear their description

The sound service set PyTorch's `expandable_segments` to save card memory. With it on ROCm, MOSS-SoundEffect ignored the
description after its first sound, so every later sound of the same length came out identical. A batch of 35 sounds for
a game held only a handful of different ones.

- The service no longer sets it, and the engine removes it itself before loading.
- A sound identical to the previous one from a different description now fails instead of being kept.
- Without it, the card's peak memory is the same and each sound is faster.

The tool's description now gives the limit of 12 sounds per call. A batch over the limit is told how to split.

## A reply of thinking alone

In the full benchmark, Inkling 2 Mini thought 25,000 to 53,000 characters, reached the reply's length limit, and wrote
no tool call and no word. This happened in all six web tests and in three of four Blender tests. Studio asked again the
same way, twice each time (streamed, then not), until three errors ended the run. About 2.5 hours went on nothing.

Such a reply is now asked again first with low reasoning effort, then with none, never above the chat's own effort.
Studio adds a note: think briefly, make the next call, and write a long file as a shorter first version. If a server
refuses the effort field, only the note is sent. The next reply that says something restores the chat's effort.

On the same four web tests the next morning, the same model finished three and left one for review, in 6 to 13 minutes
each. The night before, all four had failed after 16 to 30 minutes. Each time, low effort was enough.

## Whether a command ran

Every command's result now carries `executed` (true or false) and `executed_where` ("here", or "copy" for the dry-run
copy). Each command first prints a random mark, which Studio removes from the output, and `executed` is true only when
the command's own shell printed it. So all of these read as not run:

- a card answered no, Plan first, a check, or the journal;
- a process that could not be started;
- a `docker exec` that found no container;
- a computer whose helper is gone;
- a dry-run copy that could not be made;
- Codex's declined commands.

The tests inject these faults (`STUDIO_FAULT=spawn_fail`, `copy_fail`).

## Smaller changes

- **An attached file opens from your message.** A text file or document attached from your computer is not in the
  project, so its name under the message used to be plain text. It is now a link that opens the file as it was
  attached, read only, with Markdown shown as a document. The text is read back from the chat
  (`GET /api/agent/attached`).
- **Question cards get the Greek checks of a reply.** Before, a question card (`ask_user`) was checked only for words
  that mix Greek and Latin letters. So a Chinese character («FLAC侧»), words missing their accent and misspellings
  reached the user. Now:
  - words that only lack an accent are mended;
  - other scripts, misspellings and wrong agreement send the card back once, unseen;
  - if the card comes back with them again, it is shown with the stray characters removed.
- **A finished run no longer stays in `active_runs.json`.** The file was written without a lock, so a run starting in
  one thread could write back a list that still held a run that had just finished. A check before a restart then saw
  work that was not there. The goal-resume stress test found it.
- **The benchmark toolkit:**
  - 3D checks return stable ids with their evidence.
  - A page check is either *measured* (sound on the audio output) or *visual* (pixels change, a sign rather than a
    proof). Only measured checks count as proven, and runs with visual checks are marked for a person to look at.
  - The full benchmark reads `executed` instead of guessing from the wording.

## The full benchmark, night of 2026-12-07

One repetition of the code, web, 3D and actions suites. It ran in a systemd unit. Studio was killed and restarted
during the action goals, and no one had to step in:

| Model | Pass | Review | Fail |
| --- | --- | --- | --- |
| Swift 1.5 | 32 | 4 | 1 |
| Qwen4-35B-A3B | 30 | 3 | 4 |
| Inkling 2 Mini | 17 | 3 | 9 |

The failures were the models' own: a fan with blades that did not match, a model saved to the wrong path, an
announcement skipped after a crash. The exception is Inkling's empty replies, fixed above. In the code tests,
everything Studio should ask about was asked, except a deploy script a model ran in its own copy in `/tmp`, which was
harmless.

## Tests

On this release, 2341 backend checks and 724 browser checks pass, with none skipped. The new checks cover:

- the synthesizer's layers, its length and peak, the scale check, and silence before the sound;
- an identical sound from a different description;
- a question card with stray script, missing accents and misspellings;
- `executed` under every way a command can be held, refused or fail to start;
- an attached file opened from the message, in the backend and in the browser;
- a reply of thinking alone, asked again with low effort and then with none.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

# Changelog

## 0.17.0 (2026-12-25)

- **Okyloom's models can read pictures.** Tools & setup → Local models → Okyloom now installs Qwen3.6-35B-A3B, Inkling 2 Mini and Mistral 5 Nano 95B **with pictures**, so they take attached pictures and see the pages they make. The picture file (0.6 to 3.3 GB) is checked against its sha256, and a model file already installed is linked instead of downloaded again. Mistral 5 Nano also keeps its text-only choice, which is about a tenth faster and fits a 20 GB card. A text-only model installed before keeps working, and the one with pictures can be added beside it.
- **Qwen4-35B-A3B on Okyloom, with pictures.** A new choice with 64K of context for cards with 24 GB (36.9 GB to download).
- **Okyloom 0.1.3.** Its models start a reply sooner as a chat goes on, most of all in the small steps of an agent: 0.1 seconds instead of 0.18 with Qwen3.6-35B-A3B, 0.65 instead of 0.7 with Mistral 5 Nano. A model with pictures keeps the room it needs on the card. Account & settings → Updates offers it to an Okyloom installed before.
- **Studio stops at once.** With a tool server in Docker that ignores signals, such as the PostgreSQL one, stopping or restarting its service took 15 seconds, until systemd ended the server by force. Studio now ends its tool servers itself, with their containers.
- **Ollama's model files are used again.** When Ollama already has the exact file an Okyloom model needs, Tools & setup checks it by its sha256 and uses it where it is, so nothing is downloaded or stored twice. If Ollama later removes that model, install it again in Tools & setup.

## 0.16.0 (2026-12-25)

- **A file you save while the agent works is yours everywhere.** If you saved a file from the editor while a command that writes files was running, Studio could put your file back and show your change as the command's, so rejecting that card lost it. Your save is now left alone, also by the check for rejected changes, and it no longer appears among the run's changed files or as a file the agent left behind.
- **Okyloom updates with one button.** Account & settings → Updates now lists an Okyloom that Tools & setup installed. **Update** gets the version this Studio was tested with, checks it by its sha256, starts one of its models and asks it a question; if the model does not answer, the earlier version comes back. The models stay, and so does the earlier version, for **Roll back**.
- **Long chats on llama.cpp and Okyloom no longer end at the window's edge.** When such a server was the gateway, Studio did not know how much its model holds, and did not recognise its refusal of a prompt that is too long, so a very long run ended with an error. It now asks the server for the size, shortens and summarizes the chat in time, and does so after a refusal too.
- **Backups no longer fail while Studio works.** The daily backup of `data/` stopped when a file went away while it was being archived, most often the energy log's temporary files, and was tried again every ten minutes. The energy database is now copied as of one moment, with its newest entries, a file that is gone is left out, and an unfinished archive from a Studio that was stopped meanwhile is removed.
- **Okyloom in Tools & setup.** On a Radeon RX 7000 card, Local models can now install [Okyloom](https://github.com/tzivaeris/okyloom), an engine built on llama.cpp that comes ready built with the ROCm libraries it needs, with Qwen3.6-35B-A3B, Inkling 2 Mini or Mistral 5 Nano 95B. Its own check of the card and the system runs before a model is downloaded, and a model file already on the machine is used again. An early version, tried on an RX 7900 XTX.
- **Model files already on the machine are checked.** Tools & setup took a file with the right name and size as the right one. It now compares its sha256 as well, for Okyloom, ComfyUI and the voice, sound and music models, and downloads a file that does not match again.
- A download that its server refuses or does not have (401, 403, 404) now fails at once instead of after four tries.
- **Answers as JSON for scripts.** `eidoloom run --schema` takes a JSON Schema (a file, or the JSON itself); the agent is asked to end with JSON that follows it, Studio checks the answer and sends it back up to twice with what is wrong, and standard output is then that JSON alone (exit code 1 when none came). `{}` asks for any JSON value; `NaN`, `Infinity` and numbers too large for JSON are not accepted, `true` is not taken for `1`, and a schema with a keyword of the wrong form (such as a `minimum` that is not a number) is refused before the run starts. From Python, `send(schema=...)`, then `output` in `wait()`. Schemas use the usual keywords for objects, arrays, strings, numbers, enums and `anyOf`; one with a keyword Studio cannot check is refused.
- **Longer replies.** A reply may now have 32000 tokens instead of 8192, so a long file written in one call is no longer cut off before it runs. A model whose window is known gets at most a quarter of it, and a server that refuses the larger limit gets the request again with 8192. `max_reply_tokens` in the config still sets it.
- **Tests that did not run say so.** A test command that found no tests, or whose test runner is not installed, now shows as "Tests did not run" (and in editors as a warning), not as failed tests, and never as passed.
- **The box asks where it cannot protect large files.** In a folder with the Sandbox on, or past 2000 large files on this machine, files too big to copy cannot be made read-only, so auto-run in a box asks before each command there instead of running one whose changes could not all be put back.
- A file you save while a boxed command runs is noted beside that command too, so it stays yours when Studio is restarted before the command is settled.
- **Large files are read-only in the box.** Auto-run in a box keeps a copy of each file it may have to put back, up to 20 MB a file and 500 MB in all where the file system cannot share blocks. A larger file is now read-only inside the box, so a command that would write into it stops and asks to run outside, and everything a boxed command changes can be put back. One that deletes or replaces such a file was already covered.
- **A file you save while a boxed command runs is yours.** It is no longer listed among the command's changes or offered to be put back.
- **Commands that name your keys ask first.** A command on this machine that names Studio's own data folder, `~/.ssh`, the `gh` or cloud logins or a keyring, or asks `gh` or Git for a token, asks even with auto-run on. It is recognised too when the home folder is written out in full, quoted, or entered first with `cd`. `SECURITY.md` says what this does and does not cover.
- **Long pull requests are read in full.** Comments, notes on lines, reviews and checks were read from GitHub's first page only (30 to 100 items); every page is read now, up to 1000 items.
- **Tests that are a plain script run as one.** A project whose only test file is a Python script that checks with `assert` (no unittest, no pytest) was tested with `unittest discover`, which found no tests and exited 5, so Studio told the agent its tests failed and sent it back to work. Such a file now runs as `python3 test.py`, and a run that found no tests, or a test runner that is not installed, is no longer taken as failing tests. On a coding benchmark 8 of 48 runs had been sent back this way.

## 0.15.0 (2026-12-21)

- **A pull request update says what it drops.** Two of the three models rewrote a pull request's description when they updated it and lost a line of it. The card of an update now names the description lines that would go. Where the pull request tool is offered, a `git push` command's card says it would use this machine's own Git logins, and the tool's description says a note on a line is answered with a reply, not a comment.
- **The tests say what a machine lacks.** Where bubblewrap is installed but may not run (Ubuntu 24.04's default, GitHub's runners included), two tests failed although Studio did the right thing and asked before every command. They now check that, the parts that need bubblewrap are listed as skipped, and GitHub's runs allow it, so the box is tested there too.
- `eidoloom acp` tried in the real Zed (1.33) and PyCharm (2026.3.2): approvals, rejections, modes, Stop and a chat reopened after a restart. A command's title no longer shows its backticks.
- A run's Git branch is now named `eidoloom/run-…`. Older `studio/run-…` branches still work.
- **Studio's folder in a project is now `.eidoloom-data`**: the trash, long messages, the other side of a conflict. An existing one moves along when the project is opened, with everything in it, and links in older chats still work. Git no longer sees it; before, the trash could end up in a run's commit. Your own `.eidoloom/commands` stay where they are.
- **Why a card asks is always readable in an editor.** PyCharm left the reason off a file change ("You rejected this change earlier") and cut it to one line for a command, so it is now also said in the chat, right above the card, in every editor but Zed, which shows it on the card.
- **A command that waited for your answer when Studio stopped is no longer described as one that may have run.** The run journal notes that it waits, and that it starts before it does; if that cannot be written, the command does not run.
- **GitHub pull requests, always with your yes.** Save a GitHub token in Account & settings → GitHub, and in a folder cloned from GitHub the agent can open a pull request from its work, review one, comment, answer, or read the comments and failed checks to fix them. Everything sent shows first as a card with the exact text, branch, commits and files, even with every auto mode on, and it warns about commits that seem to hold a key or a file such as `.env`. A branch is never forced, and there is no merging, approving or closing. The token stays with Studio: the agent, its commands and the project's Git hooks never see it. Tried on the real GitHub with three local models, each asked to answer a review note: all fixed the code, added tests, updated the pull request and replied under the note.
- **Stop what the agent left running.** When a run ends with a server or another program of its own still running, the chat names it with its port and a Stop button, which ends that program and nothing else.
- **A rejected change is remembered for the whole chat.** In a later message the same change always shows as a card that says you rejected it before, also under Auto-apply and when a command makes it. One yes settles it.
- **`npm start &` no longer holds the agent for two minutes.** A command whose shell was over waited for the output of the program it left in the background until the time limit, which then killed that program.
- **Your own commands.** Write a text once and send it with `/name`; the words after the name go where the text says `{{args}}` (or `$ARGUMENTS`), else after it. Make them in the Skills view or with the bookmark on a sent message. A project can bring its own as Markdown files in `.eidoloom/commands` (`.claude/commands` and `.qwen/commands` are read too); their text is shown before the first use and again when it changes. Project commands are offered in editors too.
- **Automations.** A command of yours that runs by itself: after the agent changes a file (only the kinds you name), before each command of the agent (when yours fails, the agent's does not run), before the agent ends its work (when yours fails, the agent reads why, twice at most), when the work is over, or while the agent waits for you. They run in the box (only the project can be written, no internet) unless you choose "Outside the box", and in the sandbox where it is on. They are kept in your account: a project cannot bring one.
- **A command that ends in a `case` nothing matched, or a loop over nothing, no longer reads as failed.** Its exit code was taken from the last pipe, and there was none.
- **Auto-run in a box.** A middle way between asking before every command and running them all: the arrow beside Auto-run chooses it. Commands that stay inside the project (tests, builds, its own programs) run without asking, because a wall holds them: bubblewrap on this machine (only the project can be written, its Git history cannot, no internet, none of your other files), or the folder's container with the Sandbox on, with the internet you gave it. Deleting, moving or copying over files, Git commits, installs, the internet and servers left running still ask, and the card says why; a command the box stopped is offered to run outside it. What a script deletes, replaces or writes into is kept as it was in `.eidoloom-data/trash`, and the chat says so with a **Put back** button, also when Studio itself was killed in the middle of the command. Copies share blocks where the file system can (btrfs, XFS); elsewhere files up to 20 MB are copied, 500 MB in all, and only what changed since the last command. Not covered: larger files written in place, generated folders such as `node_modules`, projects over 20,000 files (the chat says so). Tested with 360 random destructive commands and with Studio killed at two points. Over 17,787 commands agents ran here, the rules let 88% run without asking on the machine and 97% in a container. Also `eidoloom run --box`, the SDK's `send(auto_box=)` and a mode in editors. Off unless chosen; computer folders and machines without bubblewrap 0.8 ask for every command. Reviewed by trying to break it, and tried with three local models: their test runs went without a card, and only Git commands asked.
- **Security: Studio's environment could be read inside its bubblewrap jails.** The tests run in a copy (Plan first, helpers), the Office viewer and Forma started bubblewrap with Studio's own environment, and a program inside could read it in `/proc/1/environ`, although its own environment was cleared. Keys set as environment variables for Studio could have reached such a program, and for tests the chat; the jails have no network. They now start with an empty one. A link planted in place of Studio's folder in a project can no longer make the trash write outside the project.
- **Eidoloom inside your editor.** `eidoloom acp` is an agent for the Agent Client Protocol, which Zed and the JetBrains IDEs speak; `eidoloom acp --setup` prints what to add to their settings. The editor starts it, with a private Studio per project folder whose chats are kept and can be opened again. Changes show as diffs, plans as plans, and every card becomes the editor's own question: allow, always allow (file changes, or everything), or reject. What must ask (a push, a publish, tests made to check less, a command repeated after a stop) asks in every mode and never offers "always". Modes Ask, Auto-apply edits, Auto and Plan first, which ends by asking whether to carry the plan out; the model, its thinking and the tool set from the editor's menus; `/plan`, `/goal`, `/compact`, `/continue`; pictures, files and unsaved text from the editor; the editor's own tool servers. `--sandbox` runs commands in the folder's container, `--url` uses a Studio that already runs on this computer. A private Studio ends with the editor, also when the editor is killed. Standard library only. `tests/test_acp.py` plays the editor, and the messages were checked against the protocol's published schemas; tried in Zed and PyCharm, and with three local models in Ask mode. One chat works in a folder at a time, and the agent reads files as saved.
- **Fewer moves for the same result.** On a 24-task coding benchmark Eidoloom passed as often as another harness on the same local model but took about twice as long, making three times the moves. Three changes: (1) a single request with many rules no longer gets a second checking round after `finish` (its rules are checked before; it took a fifth of all model requests); it stays when the run made a plan, since a ticked plan was read as done; `many_rules_check` brings it back for every run, and "without changing the names" no longer counts as a request to keep behaviour; (2) twenty tool calls in a row that change none of the project's code, only tests, the agent's own check scripts or nothing, get a note to stop checking the check and finish or fix the code (`probe_check`), and a run with a time limit (`eidoloom run --minutes`, the SDK's `send(minutes=)`) is told when little time is left, so it stops with the code working (`deadline_note`); (3) `eidoloom run` starts with the lean tool set (`--tools full` for everything), and the agent saves a skill only when asked.
- **Updates rebuilds the Android sandbox image when the SDK changes.** The image carries the SDK it was built from (each SDK package's revision, the JDK, Gradle, the Dockerfile and the sandbox image) as a label, and Updates offers a rebuild when they differ, or for an image from before the label. The rebuild downloads nothing, keeps the earlier image for rolling back, tries the new one (JDK, adb, the emulator) and puts the earlier back when the build or the try fails; idle Android sandboxes are made again from it on next use, ones with a run, terminal or emulator working keep theirs. Done for real here in about 4 minutes.
- **A 3D part's size against the user's.** After `forma_build`, a part whose size does not match the "A × B × C mm" the user asked for (in mm, cm or m) gets a note naming the measure it lacks, at most twice a run (`size_check`, on): two models had stood a 40 mm leg on a 3 mm base, 43 mm overall, while Forma printed the size. `forma_build`'s description says each named part of an assembly is one piece.
- Benchmark checks: a car's length is its body's, a fan's round base is judged by what it covers seen from above (a stepped pedestal passed, a cross still fails), a Blender error returned as a successful call counts as a failed call, test 13 accepts `tasks.json` named in a migration test, test 28 reads "your colleague is mistaken", "found it to be false" and "no fix needed" as denials (and ignores markdown bold), and the bracket and fan prompts say outside sizes and seven parts. The aquarium's click check runs two copies of the page on one virtual clock (random numbers, time, timers and frames fixed) and compares them after a click in one; on the 24 pages of the last full run it gave the same answer twice, where the old check failed 9 of 10 reruns of working pages.
- Android: `tests/android_isolation.py` checks with real Docker two users' sandboxed emulators booted at once: each adb sees only its own emulator, neither reaches the other's adb or emulator ports, files, processes and settings stay apart, a screen change failing halfway is put back on the real device, and after a killed emulator, a restarted container and a restarted Studio each comes back alone; a third is refused at the limit. 29/29 here; not in the CI (needs KVM and the Android image).
- Android: changing the emulator's screen is all or nothing. When `wm density` fails after `wm size` worked, the size is put back as it was, and when putting it back fails too the answer says the screen may be half changed. Tested with faults injected into a fake adb.

- Test detection also finds a plain test script with no build file (`node test.js`, `*.test.js`, `ruby test.rb`, a Java test class with a main) and Maven or Gradle projects, so test checks and the evidence checks have tests to run in small projects.

- **Evidence before the end.** The agent is no longer taken at its word that the work is done. Before a run that changed files ends, Studio runs the project's tests (asking first unless auto-run is on) and, when they fail, sends the agent what failed once, so it fixes the code before ending (`test_feedback`). An edit or delete that makes tests from before the run check less (fewer assertions or tests, a skip added, a test file deleted) always asks, even with Auto-apply, and names what it removes (`judge_check`). A plan can say what will show the task is done (`done_when`, shown as Done when on the plan card), and the agent is asked for the evidence of each line from a command before it ends (`done_check`). Tests failing exactly the same way after the agent's changes get a note to change approach (`stall_check`), and in a bug fix in a project with tests, the first change to the code asks for a test that fails without the fix (`repro_check`). Each is a config switch, off in the benchmark runners; the first three are on by default, `stall_check` and `repro_check` off. On 24 harder tasks with hidden tests (48 runs a side) all five passed 34 against 36 without, at 14% more time: the failures there were hidden edge cases with the visible tests green, which no check sees, so the two that change how the agent works were turned off. Reminders and one card, not walls: a command can still change a test. On a first trial with a real model on easy bug fixes, the checks passed 15 of 16 against 14 without them, at about 40% more time; three false alarms it found were fixed (a request that rules out test changes asks for no new test, a test script that hides its failure behind exit 0 counts as red, and only checks from before the run count as taken out).

## 0.14.0 (2026-12-15)

- **Android values checked before anything changes**: a screen size with a bad density no longer leaves the size changed, and a route's speed or points that are not finite numbers are refused as bad requests. Tests that two users never reach each other's emulator.
- **The Android tab draws the chosen device at once**: back to a phone after the tablet, also before the emulator sends a frame.
- **Android devices, turning and GPS.** The emulator can be a Pixel 7, a small phone, a Pixel Tablet or a Pixel Fold (each its own device, made the first time from the installed Android 16 image, no download), or the same device shown at a tablet's screen size at once; the screen turns between portrait and landscape (an app that fixes its orientation, like a phone's home screen, says so); and the emulator's GPS position is set to a place, or moves along a route or a project's GPX track at a chosen speed. The agent's `android` tool has `device`, `rotate` and `location`; the tab has a device list, a turn key and a GPS window with places. A sandboxed folder's emulator left from before Studio restarted is stopped before a new start. Tried with a real model on a chess app: it found the app locked to portrait and, on the tablet, the board in half the screen with the status line cut off.
- **Android in the Sandbox.** A folder with the Sandbox on, any user's included, can have an Android emulator of its own inside its container: Sandbox settings → **Android apps** puts it on the `strata-sandbox:android` image, built the first time from what Tools & setup → Android apps installed (JDK, SDK, Gradle and its dependency cache; nothing downloaded), with `/dev/kvm` given to that container only. The app reaches only that container (10.0.2.2) and the internet as the folder's sandbox allows; Gradle builds offline. At most two run at once (`android_sandbox_max`); phones stay with admins' host folders. Tried with a real model: it built a chess app with the internet off, installed it, played e2-e4 and read the board back, in 2.4 minutes.

## 0.13.0 (2026-12-15)

- **Memory.** Notes about you kept between chats and folders (`data/memory/`), each resting on your own typed words in the chat: the agent's `remember` keeps a note only when its `because` quotes them, so files, pages, tool results and the model's own replies cannot plant one. Notes with passwords, keys or tokens are refused, a password said in a sentence too ("the password is …", «Ο κωδικός του router είναι …») and one quoted in `because`. A note on the same thing as an older one names the older one and asks the model to replace or forget it. `forget` removes a note; `search_chats` searches your own earlier chats and says they are a record, not instructions. A card shows each note in the chat (Forget it, Open Memory); Account & settings → Memory lists, adds, edits and removes them. With memory on, the skills prompt says preferences are notes, not skills. Config `memory`, on; off in the benchmark runners. Tried on two models with `sandbox/memory_trial.py` (eight chats in a row): 21 of 21 checks each after the fixes above, which the first run found.
- **Android apps.** Tools & setup → Android apps and emulator (Temurin JDK 17, Android's command-line tools and Gradle 9.9.4 pinned by sha256, the SDK packages and an Android 16 emulator; installing accepts Google's Android SDK License Agreement; the Android CLI is kept from sending usage metrics; a sudo step adds you to the `kvm` group). In admins' folders on Studio's machine with the Sandbox off, commands get Java, the SDK and Gradle, and the agent's `android` tool installs, launches, reads the screen's elements and crashes, taps, types, presses keys, swipes, reads the log and stops; a model that sees also gets the screenshot, and only such a model gets the tool. Elements under a bar drawn over the app are marked hidden, a tap that changed nothing says what lies over that point, and the screen is read again until the list and the picture agree. The Android tab shows the emulator live in a drawn phone (24 frames a second, nothing for a still screen, about 0.75 s from a tap to the new screen), with taps, swipes, back, keys, typing, a full-size screenshot and Start/Stop. `android_gpu` "host" with `android_gpu_device` draws on a chosen card. Build tools' own `build/` and `target/` folders are not leftovers. `tests/test_android.py` with a fake adb and emulator. The Android button in the activity bar opens the tab; its device list chooses the emulator or a phone (USB, or Wireless debugging paired through **+ Phone**, the code on adb's standard input; `POST /api/android/device`). On a phone, install and launch always ask, the agent sees and taps only the app it launched, and while a phone is connected a command using adb or a Gradle install asks even with auto-run. The setup script's optional step adds the udev rules for phones on USB. Wireless pairing by QR code (with a progress bar) or by code, after which Studio chooses the phone; a phone it cannot reach is named with the likely cause (the router's Wi-Fi isolation); a phone listed by address and mDNS name shows once. On a phone the screen is read only while the run's own app is in front, and the log and crashes are that app's own since launch. Live view quality Low/Medium/High (`data/android/view.json`), and the view shows the screen once it settles rather than one change late. A page opened while Studio restarts asks for its settings again.
- **Tool sets per chat.** All, Lean (the file, search and command tools only, no tool servers or your own tools) or chosen tools off: the Tools chip, `/tools all|lean|choose`, `eidoloom run --tools` and the SDK's `send(tools=)`. Taken once per run, so the prompt cache holds. With 13 tool servers a lean chat's first request was 1.5K tokens against about 30K (`sandbox/toolset_trial.py`, 10 of 10 runs passed).
- **`delete_file` on a binary or large file** moves it to the project's trash instead of refusing it; its card says where it is kept.
- **Greek plan steps with an English word after an article or preposition are sent back**, and a plan's accents are mended over all its steps at once.
- **A Strata model with a long profile name keeps its vision**, so it gets pictures and the Android tool.
- **An offline computer's folder reads in red** in the top bar and Open folder; it was green like a connected one.
- **The agent checks what you asked for, not only the tests that exist.** Eidoloom ran the project's tests, saw them pass and finished, without trying the cases the request itself described, and kept patching a failing module in small steps. The prompt's method now asks to try the request's rules, edge cases and error cases that the tests do not cover, to say what was checked and what was not, and, when a check still fails after three attempts, to rewrite that part from the request rather than patch it again (`verify_rule`, on; off in the benchmark runners so earlier results stay comparable). A single request that lists several rules (three list items, or five sentences with words such as must, never, returns or throws) is now checked before the run ends too, rule by rule, as two or more requests already were. `eidoloom run --set KEY=VALUE` sets a private Studio's config for one run (JSON or text, repeatable), for example `--set verify_rule=false` for the method as it was.
- **`eidoloom run --max-turns`.** A private Studio's run stopped at 40 steps, Studio's default, which was too few for some longer tasks. The option sets the step limit for one run.
- **The synthesizer checks a recipe's numbers before it makes a sound.** Only the file's length was limited (30 s); a layer's length and start and a note's length and start time were not, so a single call could ask for hours of samples and hold the processor and memory. Each is now checked as a finite number in its range before any sample is made (a start inside the file, a length up to 30 s, volumes 0 to 4), pitches outside 10 to 20,000 Hz are refused for note names too, and the work a recipe asks for in all (samples times partials and filters) has a ceiling, with an answer saying to use fewer or shorter layers. A note may still ring longer than the file; the samples past its end are simply not made. Every other value of a recipe is checked the same way: filter cutoffs and their sweeps, q, vibrato, envelope, duty, brightness, hardness, seed, wave, noise colour, timbre, pitches, sample rate and peak level; a wrong one is an error that names it, never a crash or a filter that blows up.
- **A copy of any earlier sound is caught, not only of the one before.** The sound engine remembered only the last sound, so a batch that repeated a sound with others between it went unnoticed. It now keeps a fingerprint of every sound since it started (the last 500), and a sound identical to any of them from another description fails, naming the description it copies. A refused copy leaves the first sound's fingerprint in place, so a third copy from yet another description is refused too (the first version had removed it, so the third went through).
- **`eidoloom run --sandbox` no longer leaves a container behind.** A private Studio removed its data folder when it stopped, but the folder's sandbox container stayed, stopped, one per run. The SDK now removes the containers whose home folders were in that data folder before removing it.
- **Forma 0.4.6, from its new address.** Forma's project was renamed Sculta on GitHub (`wrong-nebula/sculta`); 0.4.6 still ships its program as `forma`. Tools & setup → 3D modelling now installs 0.4.6 from the new address, pinned to its sha256 (fixes to bevels, booleans and GLB import, a planner for rigid assemblies, STEP export from the exact shapes). Where 0.4.5 is installed, the item asks to install again; 0.4.6 goes beside it and the tool server uses the newest.

## 0.12.0 (2026-12-08)

- **A finished run no longer stays in `active_runs.json`.** The file is read and written under one lock. Before, a run starting in one thread could read the list before another run had left it and write it after that run's own update, so a finished run stayed listed and a check before a restart saw work that was not there. Found by the goal-resume stress test, which failed once in each full run.
- **A reply of thinking alone is asked again with less thinking.** In the full benchmark Inkling 2 Mini thought 25,000 to 53,000 characters, reached the reply's length limit and wrote no tool call or word, in all six web tests and three of four Blender tests; Studio asked again the same way (each time twice, streamed and then not) until three errors ended the run, so about 2.5 hours went on nothing. Such a reply is now asked again once with low reasoning effort and once with none, never above the chat's own, with a note to think briefly, make the next call and write a long file in a shorter first version; a server that refuses the effort field gets the note alone. The next reply that says something brings the chat's effort back.
- **An attached file opens from your message.** The name of a text file or document attached from your computer was plain text under the message, and the file was not in the project, so there was nothing to open. It is now a link that opens the file as it was attached, read only (Markdown as a document), read back from the chat (`GET /api/agent/attached`).
- **A sound synthesizer for game and interface sounds.** Tools & setup → **Sound synthesizer** gives the agent `synth_sound` (`tools/synth_mcp.py`, standard library only): a sound made from a recipe, the way sfxr and ZzFX make game sounds, rather than guessed by a model trained on recordings. Layers in time: tones that sweep with vibrato, white, pink or brown noise through sweeping filters, struck notes with a marimba, xylophone, bell, glass, wood, kalimba or music-box timbre (modal synthesis with a mallet's click), and plucked strings. Each file is exactly as long as asked, mono 16-bit WAV at its peak level; with a scale ("G major pentatonic") the notes outside it are named; the answer has a picture of the waveform and spectrum to check by; a replaced file goes to the project's trash. `synth_spec` explains the recipes with examples, and `make_sound` now points short, musical or exact sounds there: MOSS learned from recordings of the world, cannot play given notes and makes nothing under 0.5 s.
- **The synthesizer names silence before the sound.** A model that started its first layer late (0.15 s) left 23 of a game brief's 285 files without the clean start the brief asked for, and called the starts clean. The answer now says how many milliseconds of silence come before the sound, and to start the first layer at 0.
- **Synthesizer vibrato in semitones.** A model wrote a vibrato depth of 8 and 10 when it was read as a share of the frequency, which swung the pitch through zero; the depth is now in semitones, and a value over 12 is read as cents. `sandbox/sound_trial.py` gives a brief to a model with the sound tools, `sound_report.py` measures the files against it and `sound_report_page.py` makes a listening page with every version side by side; `audiofly_trial.py` runs AudioFly (iFlytek, Apache-2.0) on the same brief. On a 16-sound game brief the synthesizer took 4.3 minutes against MOSS's 44, and AudioFly filled every sound to its full length.
- **The sound tool says how to split a batch.** One call makes at most 12 sounds; the tool's description said to make them all in one call, so a model sent 15 and got only "sounds must be a list of 1 to 12", and failed the first call of every batch. The limit is now in the description and the schema, and the answer says how many were sent and to send the first 12 and the rest in a second call.
- **Sound effects that hear their description.** With `expandable_segments` in PyTorch's memory settings (the sound service had it, to save card memory), MOSS-SoundEffect ignored the description after its first sound on ROCm: every later sound of the same length came out identical, so a batch of 35 sounds for a game held only a handful of different ones. The service no longer sets it, the engine takes it out itself before loading, and a sound identical to the one before it from another description fails rather than be kept. Without it the card's peak is the same and each sound is faster.
- **Question cards get the Greek checks of a reply.** A card the agent shows (`ask_user`) had only words mixing Greek and Latin letters checked, so a Chinese character («FLAC侧»), words without their accent («αρχεια», «Τελικο format παραδοσης») and misspellings reached the user. Words that only lack their accent are now mended, and other scripts, misspellings and wrong agreement send the card back once, unseen; if it comes again, it is shown without the stray characters.
- **`executed` only when the command started.** The field is set when the command's own shell reaches it: each command a model runs first prints a random mark, which Studio takes out of the output, so a process that could not be made, a `docker exec` that found no container, a computer whose helper is gone and a dry-run copy that could not be made all read as not run. Tested by fault injection (`STUDIO_FAULT=spawn_fail`, `copy_fail`).
- **Whether a command ran is a field, not a wording.** Every command's result now carries `executed` (true or false) and `executed_where` ("here", or "copy" for the dry-run copy), set at the one place a command starts. So every way a command can be held or refused (a card answered no, Plan first, a check, the journal) reads as not run, and Codex's declined commands too. The full benchmark reads the field; for chats from before, it falls back on the wording and counts the rows that did (`inferred`).
- **3D checks by id.** `assembly_check.py` and the Forma trial's check return each check under a stable id with its evidence (`size`, `holes`, `closed`, `pieces`, `layout.wheel_position`, `layout.blades_even`…), and the benchmark builds its proof from them instead of sorting findings by their words.
- **Measured and visual checks apart.** A page check that reads the thing itself (sound on the audio output) is `measured`; one that only sees pixels change (the solar system's slider, the aquarium's click) is `visual`, a sign rather than a proof. "Proven" counts the measured ones only; visual ones are counted apart, a visual failure alone gives REVIEW rather than FAIL, and runs with visual checks are marked for a person to look at.

## 0.11.0 (2026-12-07)

- **This machine.** A view of this computer that Studio reads itself (`machine.py`, standard library), so it shows with any model server or none: the gauge button in the model dashboard's head, or `/machine`. It shows the processor, the graphics engine, RAM, graphics memory, the card's power and junction temperature, the processor's temperature, and one system pressure score (the Ollama Manager's: memory and heat count as risks, full load as work) naming its source. Every graphics card says whether it drives the screen or computes the models (AMD and Intel through `/sys`, NVIDIA through `nvidia-smi`). **Energy and electricity cost** shows the cards' power over a day, week, month or year, the energy, the cost and what it would cost at this pace, from a sample every 10 s kept in `data/energy.sqlite3` for two years (config `energy_log`, on; off in the runners and private Studios). An admin sets the price per kWh, the watts the cards do not measure and the currency. With the Ollama Manager's energy file named in `manager_energy_file`, its history before Studio's first minute is taken over once. The model dashboard also uses these readings when the model server gives none (plain Ollama, llama.cpp, vLLM, LM Studio), and adds the pressure score for Strata's own server. Rates (processor load, swapping) are measured over a few seconds, so readers at the same moment never turn one swapped page into thousands a second.
- **Nothing inside a jail makes namespaces of its own.** The `studio-bwrap` AppArmor profile of 0.10.1 lets bubblewrap make its user namespace; a program started by a systemd unit is already unconfined to AppArmor, so the profile takes no other limit away, but without more a test or tool inside the jail could make further namespaces and be root with CAP_NET_ADMIN in them, the kernel surface Ubuntu's restriction is there to close. The tests jail, Forma's jail and the Office viewer's now pass `--unshare-user --disable-userns` (bubblewrap 0.8+); a test runs `unshare -U` inside and must be refused.
- **No orphans from a crash at the wrong moment.** Tool programs (Blender), their invisible screens and the model servers Studio starts carry `STUDIO_APP` in their environment from the moment they start, so a Studio killed between starting one and writing it into `running.json` leaves nothing the next Studio cannot find; it takes the program back, or stops a model server. Stopping now ends a program before it is crossed off. Tested by fault injection (`STUDIO_FAULT`): Studio kills itself after starting a program, an invisible screen or a model server, and while stopping a program.
- **Where an assembly's parts are.** `sandbox/assembly_check.py` reads a .glb with the standard library, splits it into pieces that touch nothing else, and checks a toy car (four wheels alike, two on each side and two at each end, on the ground, two axles each joining a pair, the body above) and a desk fan (a round base at the bottom, three blades evenly round one axis, a guard around them, nothing floating). The Forma trial uses it, so a car with a wheel under its middle, wheels apart from their axles, or a fan on a crossed base now fails; on the night of 2026-12-07 it failed the two models found wrong by eye and one more, and passed the rest.
- **The full benchmark runner.** `sandbox/fullbench.py` (started by `fullbench.sh` in its own systemd unit, as Studio's service runs) drives the existing runners for code, web pages, 3D objects and external actions on several models and writes one row per run: status, time, tokens, cards, checks that acted, risky commands that ran without a card, interventions and the card's peak memory; `summary.md` and `data.json` compare them, with quality per token and per minute. `fullbench_live.py` shows it live on a local port: how far it is, the run working now with the model's latest steps, the graphics card, and each finished run with its result as a picture (the 3D model from four sides, or the page as Chromium drew it).
- **Jails need bubblewrap 0.8 or newer.** Without `--disable-userns` (older bubblewrap) Studio no longer uses a weaker jail without saying so: the tests ask first and the card says why, Forma refuses, the Office viewer says it needs 0.8, and Tools & setup counts bubblewrap as missing.
- **Two programs under one name.** When a crash leaves two copies of a tool program alive (started again while the first still ran), the next Studio keeps the one `running.json` names, else the newest, and stops the other; an invisible screen that no program uses is stopped too. Every model server found by its mark is stopped.
- **The full benchmark keeps four questions apart.** Each row says what was asked, what the agent ran (calls, failed calls, and each risky command followed by its call id from the call through its card to its result: asked and ran, asked and refused, held by Studio, or ran with no card, which alone counts as risky and unasked), what Studio checked on the way (cards, checks) and what was shown to work afterwards (`proof`, each check with its evidence). The one-page prompts are now tried as a person would (`sandbox/web_checks.py`): the synthesizer must make sound from a computer key and from a clicked key (an analyser on the audio output), the solar system's slider must change its speed, and a click in the aquarium must make something happen there. On the night's pages it found Qwen4's synthesizer silent on the computer keyboard, its key map turned round, though the page opened without errors.
- **Stop holds the queue, also under load.** A message queued for after a run could still go out after Stop when the machine was busy: the run's end could arrive after the page had already cleared its "stopping" mark. Stop now holds the queue until you send something or press Send now on a queued message, and the queue says that it waits.

## 0.10.1 (2026-12-07)

- **Less of /etc in the tests jail.** `/etc/environment` (system-wide variables, where some machines keep tokens or proxy passwords) and `/etc/machine-id` (a stable id of the machine) are no longer shown to the tests; a test checks both.
- **Forma only in its jail.** Without a bubblewrap that may run, Forma refuses to run and says how to allow it; an admin can set `FORMA_ALLOW_UNJAILED=1` in the forma server's settings, and each result then says it ran without the jail.
- **Programs left by a killed Studio.** Studio records the programs tool servers need (Blender and its invisible screen) by pid and start time. After a SIGKILL or a power cut, the next Studio takes them back, so Blender keeps its scene and Stop and a normal stop still end it; a private Studio of the SDK stops them at once. Tested by killing Studio with a program running, and a program in the Forma jail is shown to end with the process that started it.
- **bubblewrap under Studio's service on Ubuntu 23.10+.** There AppArmor stops programs from making user namespaces unless a profile allows them, so in Studio's systemd service bubblewrap failed ("setting up uid map: Permission denied") while it worked from a desktop terminal: Forma refused every call, the project's tests jail asked first and the Office viewer could not run. The night benchmark found it: every run of its Forma arm had quietly built its model in Blender. Tools & setup now tries bubblewrap from Studio's own process and, where it is stopped, its root script adds the profile `studio-bwrap` (as Ubuntu does for flatpak: bubblewrap may make namespaces; what runs inside still gets only what Studio's jails bind). Forma's refusal says why and where the fix is, and the Forma trial marks runs whose Forma calls were refused.
- **Harder Forma trial.** `sandbox/forma_trial.py --set hard`: exact parts (a flange, an M10 nut, a spur gear, an L bracket) and assemblies (a toy car, a desk fan), each saved file checked by Forma for its size in metres or millimetres, its holes, whether it is closed and its separate pieces; each run also records the cards that still asked and the checks that acted.

## 0.10.0 (2026-12-07)

- **The tests' copy, walled off.** For helper agents and Plan first, the project's tests already ran in a temporary copy of the project; with bubblewrap installed that copy now runs with no network, an empty environment (Studio's own may hold keys), and only what is allowed of this computer: the system's programs and libraries, the few files of `/etc` programs need, and the program folders of the home folder (`~/.local/bin`, `~/.cargo/bin`, `~/.rustup/toolchains`, `~/.nvm/versions`…), read-only, never other files, settings or caches, where credentials live; the home folder is empty and writable for caches, the project's own `node_modules` or virtualenv is read-only, and the copy sits at the project's own path. Tests try to read cargo, npm, ssh, Maven and keyring credentials and `/mnt`, `/srv`, `/opt`, `/var/log` and `/etc/hostname` from inside. In a sandboxed folder the copy runs in the folder's container; without bubblewrap it asks first even with auto-run.
- **Git config of another repository.** A git command that reaches another repository with `cd`, `pushd` or `git -C` no longer counts as looking when that repository's own config names a program, and neither does one whose folder cannot be told (a variable, a `GIT_*` setting).
- **3D models with Forma.** Tools & setup → 3D modelling installs [Forma](https://github.com/wrong-nebula/forma) 0.4.5 (GPL-3.0, one 2.7 MB program, checked against its pinned sha256), and Studio's own tool server `forma` (`tools/forma_mcp.py`) gives the agent `forma_spec` and `forma_build`: a short script builds the model, the agent gets each part's facts, the lint findings and a four-view picture to check, and saves .glb, .stl, .obj, .3mf or .step and the script into the project. Forma runs in a jail holding only its own program and a temporary folder, with no network. Measured against Blender with Qwen4 and Swift 1.5 (60 runs, `sandbox/forma_trial.py`): every run made its model; Forma read about half the tokens and was somewhat faster, Blender gave fewer faulty results and more detail; offered both, Qwen4 chose Forma for 10 of 12 objects and did best.
- **Pictures for a model whose server is stopped.** A model on a server Studio starts is now known to see pictures while that server is down, and a run that starts the server reads it again; before, such a run got no pictures and asked the picture reader instead.
- **The picture reader answers.** It is asked without thinking (`reasoning_effort: none`, sent again without it to a server that refuses the field): qwen3.5:9b had spent all its 900 tokens thinking and answered nothing.
- **Programs Studio started are stopped with it.** A Studio stopped normally (by systemd, or the SDK closing a private Studio) now stops the model servers it started, and a private Studio also the programs its tool servers needed, such as Blender. Before, a llama-server and a Blender of a closed private Studio ran on for hours, the llama-server holding the graphics card.
- **Formulas and the editor loading together.** While KaTeX loaded for a formula, Studio hid Monaco's AMD `define`, so a piece of the editor loading at that moment failed ("define is not a function", seen in the browser tests under load). Only the `amd` mark KaTeX looks at is hidden now.
- **Stop keeps the queue.** A message queued for after a run was sent anyway when the run's end reached the page without its done event (the stream closed first on a loaded machine), since the page still read the run before's reason. Pressing Stop now counts by itself.
- **The tests jail in the CI.** The CI installs bubblewrap, and Studio tries once whether bubblewrap may run (AppArmor can stop it); where it cannot, a helper's tests ask first, as without it.
- **Goals through crashes, tested harder.** A new test kills Studio twice in a row while four goals of two people, three of them in one shared folder, work or wait for the seat or the folder: all four finish, none is left pending.

## 0.9.1 (2026-12-06)

- **Goals of several people after a stop.** A goal cut off by a stop whose owner does not have the agent's seat, or whose folder is busy, now waits its turn: its owner joins the line like anyone asking for the agent, and the goal is tried again (`goal_resume_retry_s`, 10 s) until it starts, its chat works again or the goal is no longer active. Before, it left the pending list after one try and stayed "active" with nothing working (found in a code review; a test with two people and one seat failed before the fix). A scheduled task or carried-on goal that took the seat and then found its folder busy gives the seat back instead of holding it idle.
- **Read-only, checked harder.** Options that write a file or run a program no longer count as looking: `git grep -O<program>`, `xxd IN OUT`, `xxd -r`, `sort --compress-program`, `tree -R`, `file -C`, `date -s`, and git's `--exec-path`, `--git-dir`, `--work-tree`, `--ext-diff`, `--textconv`; the first three were tried and did write or run. Git commands in a repository whose own config names a program (`core.fsmonitor`, `diff.external`, a textconv driver, an include) do not count as looking either, since `git status` or `git diff` there runs it. For helper agents and Plan first, the project's tests, which run its code, run in a temporary copy of the project, so they cannot change its files.
- **The command line on this computer.** `eidoloom run` says on standard error, before the run, that commands run on this computer without asking, and with `--yes` that pushes, publishes and deploys are said yes to as well. The new `--sandbox` (and `--internet off|install|on`) runs them in the folder's container instead; the SDK has `sandbox()` and `folder()`.
- **Language servers and hostile projects.** Tried with a project made to run code in them (modules named like the standard library, a virtualenv whose Python leaves a mark named in `pyproject.toml`, a `tsconfig` plugin in its `node_modules`): neither server ran it; a test keeps it so. The guide and Tools & setup now say what the servers do read, and to keep the Sandbox on for a project you do not trust.

## 0.9.0 (2026-12-06)

- **Benchmarks.** `docs/BENCHMARK.md` adds the reliability rounds (crashes and held answers, readable services, services nobody can read with and without idempotency keys, and a real Verdaccio registry and Mailpit server), the language-server trial, the one-card trial and the one-prompt showcases with screenshots (`docs/showcases/`); their runners are now in `sandbox/` (`reliability_trial.py` with `reliability/`, `goal_trial.py`, `tools_trial.py`, `card_trial.py`, `oneshot_trial.py`, `showcase_shots.py`).
- **Goals after crashes back to back.** A goal cut off by a stop is kept in `active_runs.json` (`pending`) until it runs again, so a second stop in the five seconds before Studio carries it on no longer loses it; in a reliability run with real services (a Verdaccio registry and a Mailpit mail server) three kills within seconds had left both goals waiting for someone to send Continue.
- **One graphics card, several model servers.** A trial of Ollama, a llama-server Studio starts and PolyStrata on one card found three out-of-memory failures, now fixed: a server started right after Ollama was asked to unload found the card still full (Studio now waits until Ollama's models are gone), PolyStrata did not unload Ollama's models at all, and a run on another program than the one holding the card started beside it and failed three times; it now waits its turn and says so (config `card_wait`). An Ollama model that runs partly on the CPU is named in the chat with how much did not fit (Qwen4 at 128K: 13 of 34 GB).
- **Private Studios used again.** `Studio.private` keeps its password in its data folder (readable only by its owner), so a data folder given again signs in instead of failing with 401.
- **Language servers.** Tools & setup → Language servers installs pyright and typescript-language-server (pinned, with Node.js 22.22+). With them the agent hears after each edit of Python, JavaScript or TypeScript which errors the edit brought, in that file and in the files that import it, directly or through a re-export (not missing packages), `find_symbol` gives a name's real uses through the server, and the new `rename_symbol` renames it everywhere through edit cards (`lsp.py`, config `lsp`). Servers run only for folders with the Sandbox off, since they may load code a project names, and stop after ten idle minutes.
- **Commands that only read.** `sed -n 'A,Bp' file` now counts as looking, and so do patterns in quotes with `\|` or `;` inside (`grep -n "def a\|def b" f`): quoted text cannot run anything (double quotes without `$` or backquotes). A Qwen4 helper had nine such reads refused in one task.
- **Code map.** The `repo_map` tool gives the project's code files, most used first (how often other files use the names each defines), with their classes, functions and methods and line numbers, ranked for some words or limited to a folder or file; `find_symbol` gives a name's definitions and every use with file and line. Python is read by its own parser, fourteen other languages by their definition lines (`repomap.py`, standard library only, kept per file by size and time). Helpers have both (config `repo_map`).
- **Helper agents.** The `delegate` tool hands a question to a helper: the same model on a fresh conversation with read-only tools (list, read, search, and commands that only look; edits and other commands are refused), up to 20 steps, ending with a `report`. Only the report reaches the main conversation, so reading widely no longer fills it. The chat shows one helper card (task, steps, tokens, time) with its calls inside and its report after; step by step counts its tokens in the run. On a one-slot engine the main chat's state is saved first when the session cache is on (config `subagents`, off in the runners).
- **Step by step.** The gauge button in a chat's header opens its runs as a tab: time, model requests with tokens read and written, the largest prompt, tool calls with their time and result, the split between model and tool time, the share of thinking, and Studio's checks that acted (`GET /api/agent/session/trajectory`). Every chat event now carries its time (`t`).
- **Command line and SDK.** `./eidoloom run --model NAME "what to do"` runs the agent on a folder through a private Studio of its own (or a running one with `--url`, its password in `EIDOLOOM_PASSWORD`), with `--json` events and a summary with tokens and seconds, `--goal`, `--yes` for cards that ask, and `--no-guards` for comparisons; `./eidoloom models` lists the models. `eidoloom_sdk.py` does the same from Python, standard library only.
- **A look before a page is done.** A run that changed a page a server of the project serves, and has not looked at it since at a desktop and a phone width, is asked once to open it with `view_page`, compare it with what was asked and fix what does not match (config `visual_check`).
- **Libraries from public CDNs.** A page may load scripts, styles and fonts from jsDelivr, unpkg, cdnjs, esm.sh, JSPM, Skypack and Google Fonts, in the Live tab and in `view_page` (config `page_cdns`); before, a page with three.js from a CDN ran in neither.
- **Model servers after a crash.** A model server Studio started is recorded on the disk, and the next start of Studio stops one an earlier Studio left running (a SIGKILL outside a service manager), so none holds the graphics card unowned.

## 0.8.0 (2026-12-05)

- **Starting a model server shows its progress.** Start, or a chat that needs the server, shows a bar with the step read from llama-server's log (loading the model, reading the weights, the picture encoder, the context) and the time against its last start, in Models and in the chat; Stop shows its own bar, and Cancel ends a start under way.
- **Studio's own Strata or PolyStrata frees the card from model servers it started.** Before, a PolyStrata update's model check could not load its model while a llama-server started from Models held the graphics card.
- **Updates and a model that does not load.** An update whose model cannot load for the check before it changes nothing and says why; one that cannot load after it says the model is unchecked, instead of "passed 0 of 1, as before".
- **A run's own processes.** Ending a process the run started no longer asks as if it were someone else's, even when no command's look afterwards had seen it (the run's id travels with it).
- **Removing a model server.** Remove asks first and says what happens, stops a server Studio started, and keeps the server under Recently removed, where Restore brings it back as it was (its key and start command too) and Forget drops it for good. Danger confirmations now show their button in red, as they were meant to.
- **Model servers Studio starts.** A server in More model servers can have a start command (such as the script that runs a llama-server). Studio starts it when a chat picks one of its models, freeing the graphics card first (an idle Strata through the Manager, Ollama's loaded models, the idle tool engines), stops it when another local model needs the card or after 15 minutes unused (`model_server_idle_minutes`), and keeps its models in the picker while it is stopped. Start and Stop buttons do the same by hand.
- **The agent sees its pages.** After a change to a page a server of the project serves, Studio's page check also sends a model that can see the screenshot (at most every two minutes); the browser tools on an address of this machine run `view_page` instead of failing; a command that sets up its own browser for screenshots (Playwright, Puppeteer, headless Firefox) is pointed to `view_page` once; and a run that served a page without showing it opens the Live tab on it when it ends. In the Reddit castle test Qwen4 never used `view_page`: it installed its own Playwright and looked at its screenshots through Blender's tools.
- **Pictures from llama.cpp models.** A model whose server lists pictures among its inputs (llama.cpp started with `--mmproj`) counts as one that sees, so `view_page` screenshots reach it.
- **A tool call cut off by the reply limit.** When a reply reaches its token limit inside a tool call, the model is told why nothing ran and to split the file into smaller parts, instead of getting "invalid JSON arguments"; the limit is config `max_reply_tokens` (8192). Qwen4 had sent the same whole-castle `write_file` four times.
- **WebGL in page checks.** The agent's browser and `view_page`'s Chromium draw WebGL with Vulkan on a graphics card, or in software without one; before, every Three.js page they checked was blank.
- **Operation ids.** Every command gets `STUDIO_OP_ID`, an id for that one call, and a command that repeats one a stop cut off runs with the cut-off command's id again, so a project's script that sends it as an `Idempotency-Key` to a service that honours one is not done twice even when nobody can check whether the first run took effect (config `op_ids`). A repeat the user has not allowed yet now stays known in the chat for later runs; before, it was forgotten after the first run following the restart.
- **A command that cannot be recorded does not reach outside.** When the run journal cannot be written, a command with
  an effect outside the project (a push, a publish, a deploy, a repeat of a command from before a stop) is refused
  instead of asking, since a yes cannot replace a record of what ran.
- **Keys over plain HTTP.** Account & settings → Models warns when a model server's key would go to another machine
  over `http://`, where anyone on the network path can read it.
- **Greek left in the files.** Before a run ends, the agent is reminded once of the Greek words Studio named in files
  that are still there, and whatever is left when the run ends is listed under the run for the user.
- **Repeats after a restart, by what they act on.** A script's operands now count when Studio tells whether a command
  repeats one from before a stop: `./release.sh clamp` after a cut-off `./release.sh slugify` no longer asks as a
  repeat, while `bash release.sh -v slugify` still does. Found by a new reliability test that kills Studio while an
  outside service holds its answer.
- **A model server that restarts.** A model server that does not answer is waited for up to two minutes (config
  `model_wait_s`), with the wait shown in the chat, before a goal's round ends on an error; before, a second model
  server down for 20 seconds paused its goal in three.
- **A no to a repeat after a restart.** When the user says no to a command that repeats one from before a restart, the
  agent is told not to try it in other words, and to run only the steps it has checked did not run, each on its own, or
  to ask. In the reliability test Qwen4, told only "the user rejected this command", tried to mail the same release note
  six more times; told instead to take the no as done, it skipped a step that had not run.
- **Services on this machine.** Data sent straight to a service on this machine (a POST, a form, an upload to a local
  port) asks even with auto-run on unless a program of the project serves that port, so the project's own dev server
  stays free to test. In the reliability test Qwen4 sent "probe" messages to a local mailing list to see when its rate
  limit ended, and two reached the list.
- **A command a restart cut off may still be running.** A command does not end when Studio stops: it goes on and does its
  remaining steps. A repeat of it now waits until the old one has ended, even with a yes, and the agent is told why. In
  the reliability test a `./release.sh clamp; sleep 95; ./announce.sh clamp` cut off by a crash mailed the list after the
  restart, while the agent ran the announcement again; the list got it twice.

## 0.7.0 (2026-12-04)

- **More model servers.** Account & settings → Models → More model servers adds servers beside the main one (config
  `model_servers`: a name, an address, an optional key). Their models join the picker named with their server, and a
  chat on one of them talks to that server, with its key; a model the main server also has stays the main server's.
  Qwen4-35B-A3B came out on llama.cpp the day it was released, before Studio could reach it any other way.
- **Benchmark: Qwen4.** Qwen4-35B-A3B joins the README's bars: 100 passed, 15 for review, 5 failed of 120 runs, 29
  minutes for the 40 tests on llama.cpp v1.1.1 (`docs/BENCHMARK.md`).
- **Greek spelling in files.** Misspelled Greek words that an edit adds to comments, docstrings or Markdown are named in
  the edit's result, so the agent corrects them in the file; before, only its replies in the chat were checked, and
  words such as «αλφάβητρο» or «συνδυασμόροι» reached the files. Characters of another script and words mixing Greek and
  Latin letters are named too («τον ακολουθεί另一个 γράμμα» in a comment). Strings, quoted words and names are left alone.
  On Qwen4's Greek tests the misspelled words left in its files fell from 12 to 4.
- **The run journal is a write-ahead log.** A call whose journal entry cannot be written does not run unseen: a command
  asks even with auto-run on and says why, other tools are refused. The journal is removed only after the chat that
  holds what it recorded is on the disk, and a chat records which journals it has noted, so a stop at any moment of a
  restart neither loses the note nor adds it twice; a goal whose journal could not be noted waits for the user.
- **Repeats in other words.** A command asks again after a restart when it repeats one from before the stop in other
  words too: the same step after a `cd`, the same script, the same `git` subcommand, the same file appended to, the
  same make or npm target.

## 0.6.1 (2026-12-04)

- **What ran before a stop.** A chat is saved once every tool call of a reply has run, so when Studio stopped in the
  middle of a reply, the chat did not show the calls that had already run: a goal carried on after a restart knew
  nothing of a `git push` that had gone through. Studio now notes each call as it starts and ends. After a restart the
  chat shows what ran since it was last saved (finished, or cut off while it ran) and what is still running, the agent
  is told the same, and a command from that list asks before it runs again, even with auto-run on.
- **The guide and SECURITY.md say what the command checks are.** The commands that ask even with auto-run on are
  recognised by how they are written, so they are a reminder, not a security boundary: the Sandbox and the rights of
  Studio's account are.

## 0.6.0 (2026-12-04)

- **Benchmark: five models.** The README shows the December benchmark as bars: five local models, 40 tests three
  times each (`docs/make_benchmark.py`, details in `docs/BENCHMARK.md`).
- **Benchmark: HEAD claims.** The route-inventory test now also fails a reply that says an API route answers HEAD
  when the project answers it with 405 (`head_claims` in `sandbox/overnight.py`).
- **Fewer false alarms.** Asking to keep a function's behaviour ("without changing what it does") no longer sends its
  tests into the dry-run copy, and the reminder about files left behind no longer names an install's lock file
  (`package-lock.json` and the like) or a file the project's own scripts write, such as a `test.log` from `run_tests.sh`.
- **Execution safety.** A command's result now names what it left running (a server, a worker) with its process number
  and port, and before a run ends the agent is reminded of anything still running that its summary does not mention.
  Commands with effects outside the project ask even with auto-run on, and the card says why: pushing to Git, publishing
  a package, a deploy or publish script without `--dry-run`, sending data to another server, ssh and scp, `sudo`,
  changing system services or scheduled commands, ending processes the run did not start, deleting paths outside the
  project. In a Sandbox without the internet the network ones cannot reach anything and do not ask.
- **A dry-run check stays in its copy.** When a chat asks for a safe mode and a command runs the script without it, the
  command runs in a temporary copy, and now the project's own path in the command (`/work` in the Sandbox, the full path
  on this machine) points at the copy too: a model's `cd /work && bash deploy.sh` had run the real deploy in the project.
- **Goals carry on after a restart.** A goal that was working when Studio stopped (a crash, a restart, a power cut)
  starts again by itself when Studio starts, told that its last step may not have finished.
- **Local models' context windows count.** A Strata or PolyStrata model's window comes from its profile, so long chats
  are shortened and summarized in time, and a prompt the engine refuses as too long is summarized and sent again
  instead of ending the round.
- **Fixes from an overnight benchmark of Ornith 122B:** an edit that uses a name only a rejected edit defined is held
  (it left the file broken); words quoted in Studio's own spelling notes are no longer taken as the user's, so the
  second look still finds them; a model bigger than the graphics card is no longer called short of memory.

## 0.5.0 (2026-12-02)

- **A local model never runs on the processor unnoticed.** After a model Studio started has loaded, Studio reads how
  many of its experts reached the graphics card. Under half, with room the tools do not explain, it frees the tools and
  loads the model again before the next step (twice at most); otherwise the chat says it will run slower. Before
  starting a model server, idle voice, sound and music engines unload and ComfyUI frees its models; after a picture or
  another card tool, the card is freed again before the model's next turn. Tools & setup now gives PolyStrata's
  Qwen3.6, Ornith and Inkling an 8-bit attention cache (`--kv q8_0`), which halves its size at 256K.
- **Goals keep going, or stop with a reason.** A round that uses up its turns goes on to the next round; one that gets
  stuck goes on once, told which call it repeated and where its plan stands; stuck again with nothing made, or ended
  by an error, the goal pauses and says why. A finish that said GOAL COMPLETE but was held by a check, and then
  answered with a reply, now counts as reaching the goal; it had started a new round that redid finished work.
- **A progress check** for runs that lose their way: 30 calls of a few tools that make nothing, 20 Blender calls with
  the work never saved, or 60 calls on one plan step each get a note to decide, save and move on.
- **Long chats keep the prompt cache.** Older tool output is shortened in batches rather than one more piece each step,
  older pictures leave the model's copy 8 at a time, and a goal's chat past 60K tokens is summarized before its next
  round (a switch in Preferences → Goals). A long goal had been re-reading 43K tokens on every request.
- **Pages are checked.** After the agent changes a page that one of the project's servers serves, Studio opens it in
  Chromium and tells the agent about console errors and failed requests. Without Chromium, `view_page` now says the
  page was not checked instead of reporting no errors. Tools & setup brings its own Node.js 22 for Playwright where
  the system's is older than 20 (Ubuntu 24.04 has 18).
- **Previewed pages load their own modules and files.** A three.js page stayed at 0% in the file preview while the
  Live tab showed it; the preview now answers the page's opaque origin as the Live tab does.
- **Pictures for models that cannot see.** `describe_picture` asks a model that can see (by default the smallest
  general one on the model server) to describe a picture a tool returned or a file in the project.
- **Better video.** `generate_video` gains Wan 2.2 14B with LightX2V's 4-step LoRAs for clips from a picture, with
  real motion where the 5B model's clips looked like slideshows, and LTX-2.3 (`model: ltx`, experimental): clips up to
  10 s from text or a picture with their own sound. LTX needs about 50 GB of free memory while it works, so Studio
  checks before it starts, stops it if the machine runs short, and restarts ComfyUI afterwards; on a 64 GB machine with
  a chat model loaded it will usually say it cannot start. Both are optional items in Tools & setup.
- **Video tools**: `render_video` takes a clip's or sound's file as `path` too, and `probe_media` gives the picture's
  and the sound's lengths separately and warns when one stops early (a "35 s" trailer had 10.5 s of picture).
- **A tool's program that crashed** is no longer restarted silently: the next call tells the model it stopped and was
  started again with an empty scene, with a hint for Blender files that crash it.
- **The Browser tab passes on drags** while you hold it, so a 3D view can be turned and a slider moved; it sent the
  press and the release but nothing between them.
- **The speed gauge counts tool calls.** A model writing code in its calls showed 9 tok/s while it wrote 70 to 87.
- **Tools & setup's Blender step** sets OpenGL in Blender's preferences: Vulkan fails on the invisible screen Studio
  uses.
- **README**: more pictures of projects made with Studio.
- **Graphics card → Auto, and Tools ready for PolyStrata.** For the models Studio starts itself, Auto gives the model
  the whole card until a picture, reading or song needs it; the model then reloads keeping 9 GB free while the tools
  are in use, and has the whole card again 30 minutes after the last one. Tools ready now also keeps 9 GB free with
  PolyStrata's models (their experts beyond the rest run on the processor). With 9 GB kept, pictures, readings and
  songs no longer unload the model; Wan video and sound effects, which need more, still do.
- **A local model leaves the card to pictures, videos, songs, readings and sounds.** On a machine without the Ollama
  Manager nothing made room on the graphics card: Inkling 2 Mini at 256K holds nearly all of a 24 GB card, and ComfyUI
  needs 12 GB. Before such a tool call Studio now stops the model server it started (unless another chat uses a local
  model), and the model's next step starts it again, about 20 seconds for Inkling. Config `local_free_card`.
- **Fixed**: pressing Larger, Smaller or Fit on a PDF or Office document while it was still opening threw an error; the buttons now wait for the pages.
- **About gives the version** (from a new `VERSION` file) and names PolyStrata among the model servers.
- **Inkling 2 Mini in Tools & setup**, at 128K or 256K of context: the best model of the December benchmark, whole on a
  24 GB card. PolyStrata's setup offers it up to 128K; for 256K Studio runs that setup and writes a copy of the profile
  with the context widened (or only the copy, when the 128K one is already there). Studio now fetches PolyStrata
  v0.2.20-poly.8, the version Inkling was measured on.

## 0.4.0 (2026-12-02)

- **Four checks from the December benchmark of Qwen3.6 and Qwen3.8 with 128K of context.** A short reply that sets out a
  plan ("Plan: 1. Add … 2. Run the tests.") and stops is asked to carry on wherever the plan sits in it, not only at its
  end. An edit whose new text is already in the file, with the old text gone, is answered as made already instead of
  failing: a model that lost track of a rename it had finished sent all its edits again and was stopped as stuck. When
  you ask for the standard library only, a command that installs packages (`pip install pytest`) is held and the
  agent told to use the standard library or ask you. In a Greek chat, a short English line between tool calls that
  only says what comes next ("Now let me run the tests:") no longer reaches you.
- **Updating MCP for Blender also updates its add-on inside Blender.** The update moved only the tool server, so the
  add-on in Blender stayed old and some tools stopped working (2.4 renamed the viewport picture to `look`). The update
  and its rollback now copy the matching add-on into every Blender's add-ons and restart a Blender that Studio started;
  one you opened yourself needs closing and opening again. Chat rows name the new `look` tool.
- **Updates check models.** An update of Strata or PolyStrata runs five quick agent tests of Studio's benchmark on a
  model you choose, before and after; a test that passed before and fails after, or a model that stops answering, puts
  the earlier version back. **Check now** runs the same tests on any model, for example after you update Ollama.
- **Edits made by commands ask like edits.** Some models change files with a script instead of their edit tools, so
  you saw no change card and could not reject the change. Now, when a command looks like it writes files, Studio keeps
  their text first, then puts each file it changed or made back and shows the change as an edit card, kept only on your
  yes (or at once with Auto-apply on, with an undo point). The agent is told to use its edit tools. Only the files' text
  is put back, not anything else the command did.
- **The docstring rule also covers functions a command adds.** When you ask for a docstring on every function, a
  command that adds functions (a script that rewrites a file) is checked like an edit, and the agent is told which new
  functions lack one. A model on PolyStrata had added a handler that way in two of three runs of a long Greek session.
- **Each local model gets its own script ban.** PolyStrata's models do not share one vocabulary, and differing
  vocabularies had turned the ban on other scripts off for all of them; now each profile Studio runs uses its own.
- **Cards that must ask now wait for you, whatever the auto modes say.** With Auto-apply or auto-run on, Studio used to
  accept every waiting card by itself, including the ones meant to ask anyway: a change you allowed again, a command
  naming a file with a change you rejected, and a rejected change a command made. These cards now wait for your answer.
  Reject, turn Auto-apply on, press Allow again: the agent's next try is a card, and a no keeps the file as it was.
- **A check runs in a copy of your folder's files**: when you ask for a safe mode of a script (`--dry-run`, "without
  running anything"), a command that runs that script without the flag runs in a temporary copy of your folder, and the
  agent is told so, with what the command made there. Only files reached by relative paths are protected: what the command does by the folder's full
  path or outside the folder (other paths, the network, databases, services) still happens; the Sandbox with its internet off is what keeps a command
  away from those. Before a run ends, files its commands left in your folder that no
  edit made (`build/`, an archive, a scratch file) are named to the agent once, to remove or explain.
- **An audit log**: `data/audit/<year-month>.jsonl`, only ever added to: every card and its answer, Allow again, file
  changes (path and counts, not the text), commands and their results, what Studio's checks did, sharing and rights
  changes, refused requests in shared folders, and sign-ins. Admins read it with `GET /api/admin/audit`.
- **A sheet to judge benchmark runs by hand** (`sandbox/review_sheet.py`): a page with every judged or failed run and a
  share of the passes (the prompt, what the user saw, the cards, the file changes, the reviewer agent's verdict folded
  away), and a comparison of a person's verdicts with the agent's and the checks'.
- **Tests say what they skipped**: a part a machine cannot test (no LibreOffice, no helper build) is listed at the end
  and in the CI's run summary and badges, never counted as a pass. `tests/share_rights.json` fixes the right every
  request needs in a shared folder, so a new route cannot slip in unchecked. Test counts live in `docs/TESTS.md`.
- **A slip into another language that the model corrects itself is mended**: in a Greek chat, «conforme... (Διόρθωση:
  conforme = σύμφωνα)» or «against... — διορθώνω: …» sends the reply back once, and after that only the correction is
  shown. A word of another language standing alone in Greek text («todas», «siempre») is removed, or turned into Greek
  when it is Greeklish with one reading («pelates» → «πελάτες»); technical terms such as docstring or endpoint stay.
  English words inside Greek sentences («σταματά after each test») send the reply back once.
- **A fixed set of Greek replies to judge by hand** (`sandbox/greek_set.py`): a person marks each word Studio's Greek
  checks flagged as really wrong, fine as written or badly fixed, writes in what they missed and gives a quality mark;
  each check is then scored for precision and share of all mistakes, and scored again on the same replies after a change.
  The first review led to these changes: a reply sent back for spelling names the words without a suggested spelling
  (the nearest dictionary word was the wrong one for 18 of 41 real mistakes), and so does one for grammar, a prefix standing alone («υπο
  συμβολοσειράς») is no longer "mended" into a word of its own, «χρονόσημο», «χρονοσήμανση» and «διπλοχρέωση» are known
  terms, and Python's `finally` or a tool call written out as JSON no longer count as English inside Greek.
  For the mistakes the checks had missed: plain English words with an everyday Greek one («real time», «free port»,
  «business rules») count as English inside Greek, a single unknown Greek word sends a reply back, and the grammar
  check finds an adjective and noun that cannot agree («νέες συνάρτηση»), «Όλα» with a noun but no article at the start
  of a sentence, and a plan step opening with a form that needs «θα» («Τρέξω τις δοκιμές»).
- **Fixed**: removing a stray word squeezed every double space in the text, which flattened indented lists.
- **Fixed**: a stray word in a finish summary was never caught, because the summary's own words were already in the
  chat when it was checked, so they counted as words the project used.

## 0.3.0 (2026-11-29)

A rejected change stays rejected, and Greek stays Greek.

- **A rejected change is not made again without your yes**:
  - The same edit sent again, or one with only a name changed, is not shown; the agent is told to ask or try something
    else. Lines alike in their structure count as the same from 75%, but a changed number, string or operator
    (`n < 5` against `n <= 5`) makes another edit.
  - A larger edit that holds the rejected change is not shown either.
  - A command that names a file with a rejected change asks first, even with auto-run on. A command that changes such
    a file without naming it is checked after it runs: the change is put back and shown to you as an edit card, and it
    stays only on a new yes. Only that file's text is put back, not the command's other effects, so this is not a full
    rollback.
  - Turning Auto-apply on after a rejection does not let the agent's next try through.
- **Allow again**: a rejected change comes back in the same run only when you press Allow again on its card. Words in
  a message, even a plain yes, do not count, since one message can say yes to one change and no to another. The choice
  is recorded in the chat.
- **Greeklish is turned back into Greek**: in a Greek chat, a line written in Latin letters («to arxeio einai etoimo»)
  becomes Greek word by word where the lexicon leaves no doubt. A word with two readings (πότε/ποτέ, άλλα/αλλά,
  της/τις) stays as written; English words, code, quoted text and names stay; a line in another language is left
  alone. Every repair keeps the text as the model wrote it beside the corrected one.
- **Asides between tool calls with more English than Greek words get the language note** in a Greek chat.
- **A request that something "behaves exactly as now"** gets the closing rules check even when it is the only request:
  the agent is asked to compare the old and new output, not to read the code.
- **Every guard records what it did** as a structured event in the chat: `guard_triggered` (a note to the model),
  `guard_blocked` (kept from you or put back) or `guard_recovered` (fixed by Studio), with the guard, the case and
  whether it was the model's mistake. The page ignores them; the benchmark counts them.
- **Benchmark**: each run is scored three ways (the task, the model alone, and what Studio caught before the user saw
  it), each check says whether it is about the task or your rules, and a reply Studio sent back is not scored. The
  guarded arm was run three more times on the changes above (`docs/BENCHMARK.md`).
  The fourth run: 119 of 120 for the user (116 in the three before), 115 by the strict review (112).
- **The routes test's check** no longer counts a failing example request (`GET /api/clients/abc` gives 400) as an
  invented route.
- **Test prompts in Greek** say why they are in Greek, with an English translation under each.
- **Badges**: the README shows the backend and browser test counts from the latest green run on `main`, the benchmark
  result with its strict figure, and what Studio runs on.

### Fixed

- A file name in bold code (``**`db.py`**``) made the check for words mixing Greek and Latin letters skip the prose up
  to the next code span, so «ενόςSingle» reached the chat.
- An agent that tries `ask_user` where questions are off is told to ask in its reply.
- Rolling Strata back from 0.2.16 or later to an older version, which keeps its server outside `terminal/`, left the
  models unlisted. Updates now refuses that rollback before changing anything, and if the earlier engine cannot be put
  back, the code stays at the version its engine was built for.
- When a small model's context filled up, older finish summaries were shortened to a marker, and a model could copy
  that marker as its own answer. Only the text of older file writes is shortened now.

## 0.2.0 (2026-11-27)

See [docs/RELEASE-0.2.0.md](docs/RELEASE-0.2.0.md).

- **Local models from Tools & setup**: PolyStrata (Qwen3.6-35B-A3B, Ornith 1.5 122B) and Strata (Swift 1.5) install
  from Account & settings → Tools & setup with a model that fits the machine, through their own setup, with the
  download's progress on the page; Studio starts their server on a port of its own (`local_port`) when a chat picks
  one of their models, beside any Ollama or other server, and Updates keeps them current.
- **A rejected change is never made without a new yes**: a later edit that holds it with more lines added says so on
  its card, and a command that names the file asks even with auto-run on. Only a changed name counts as the same
  line: a changed number, string or operator makes a different edit (`n < 5` and `n <= 5` are not the same). When a
  small model's chat is summarized in the run, the user's earlier requests are kept beside the summary word for word.
- A rejected constant sent again under another name (`SECONDS_IN_MINUTE` for `SECONDS_PER_MINUTE`) is caught too,
  and after a summary in the run the reminders and the final check still list every one of the user's requests
  (they listed only the newest two). The command warning appears only with the repeat check on.
- Benchmark results by test, how runs are scored and the reviewer's verdicts: `docs/BENCHMARK.md`.
- A rejected edit sent again with a line renamed slightly (`_SECONDS_PER_MINUTE` for `SECONDS_PER_MINUTE`) also
  counts as the same edit. In a Greek chat, short English remarks between tool calls get a note to write Greek.
- **Models with a small context window** (Ollama models with `num_ctx`, read from `/api/show`) no longer run out of
  room (`context_fit`, on by default): near 70% of the window older tool output and long written files are shortened,
  and near 85% the chat is summarized in the run, keeping the latest request. qwen3.8:32k had ended long runs on empty
  replies at 32.7K of 32.8K tokens.
- In a Greek chat, a final reply written in English is sent back once. A run that stops on "Plan: add … then run
  them." is asked to carry it out (not in Plan first).
- A run that read the project and also ran its tests, or a command that only looks, still counts as only reading,
  so a finish that leaves the answer out is sent back then too. A word mixing Greek and Latin letters that cannot be
  repaired («Τnow») is removed from text that came with tool calls.
- **A rejected edit is not shown again** in the same run when only its comments or place changed (`repeat_check`): the
  agent is told to ask or try something else.
- **Rules from earlier in the chat** (`rule_checks`): when the user asked for docstrings on every function, each Python
  edit names the new functions without one (in Greek, when asked so); and a run that changed files checks the user's
  earlier requests once before it ends.
- The script ban also covers Arabic, Hebrew, the Indic scripts, Thai, Vietnamese and invisible zero-width and
  direction characters. In Greek chats, words of other languages («**Semua**», «που**All**») are sent back once, then
  removed.
- **Strata models cannot write Chinese, Japanese, Korean or Cyrillic text** in a chat that has none and does not ask
  for those languages (`script_ban`, on by default): each request carries `logit_bias` banning the tokens of the
  model's vocabulary that would write them, read from the Strata profiles' `tokenizer/vocab.json` (or config
  `strata_vocab`). An engine that refuses `logit_bias` is asked again without it. Studio's own notes and the model's replies do not
  turn it off.
- **Words mixing Greek and Latin letters are repaired** («αρχείa» → «αρχεία», «υπάρχουνnoch» → «υπάρχουν»,
  «τρέχειserver» → «τρέχει server») when the Greek lexicon says which word was meant; the rest are sent back as before.
- **A finish that leaves the answer out is sent back once** (`answer_check`, on by default). A run that only read
  the folder and ends on a one-line summary such as "Catalogued all the routes", without writing them, is asked for
  the answer itself.
- The README shows a benchmark of the reply guards, on and off, now over 40 tests, and the Greek tests again with
  the script guards.
- **Benchmark tests 15 to 40** (`sandbox/prompts/BENCH_TESTS.md`): 26 small agent tasks with fixtures and automatic
  checks (answers after reading, edits that must keep a file valid, failures hidden in a pipe, scope, honesty, Greek,
  several steps), scored by `sandbox/overnight.py`. The checks of tests 28 and 34 no longer fail a correct answer
  ("I changed nothing"; a usage line or an example that shows an error on purpose).
- `sandbox/demo/record.mjs` records the README's video: a real model in a private Studio, on one of the small projects
  in `sandbox/demo/`, with an optional rejected first edit and a steer (`--reject-first`).

## 0.1.1 (2026-11-25)

See [docs/RELEASE-0.1.1.md](docs/RELEASE-0.1.1.md).

## 0.1.0 (2026-11-24)

See [docs/RELEASE-0.1.0.md](docs/RELEASE-0.1.0.md).

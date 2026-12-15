# Eidoloom Studio 0.13.0

This release adds three things, each tried on real models before it went out:

- **Memory:** notes about you kept between chats.
- **Android apps:** the agent builds them and tries them in an emulator, or on your own phone.
- **Tool sets per chat:** a chat can carry only the tools it needs.

To upgrade from 0.12.x, run `git pull` and then `./install.sh` again. The computer helper has not changed; it is still
0.08.

## Memory

When you tell the agent something worth keeping, it keeps a short note: a preference, a standing rule, a fact about
you or your setup. The notes reach every later chat, in every folder.

- **Your own words only.** The agent's `remember` keeps a note only when its `because` quotes your own typed words in
  this chat. These never count: Studio's own notes, attached files, tool results and the model's replies. So a file
  or a web page cannot plant a note.
- **No secrets.** A note with a password, key or token is refused. That includes one said in a sentence («Ο κωδικός
  του router είναι …», "the password is …"), and one quoted in `because`.
- **No contradicting notes.** A new note on the same subject as an older one names the older note. The model is asked
  to replace it or forget it, so two notes do not say opposite things.
- **Preferences are notes, not skills.** With memory on, the skills prompt says that preferences go to memory. Memory
  is where you see, change and remove them.
- **Seen and editable.** Each note shows as a card in the chat, with Forget it and Open Memory. Account & settings →
  **Memory** lists every note with the words it rests on. You can add, edit and remove notes there.
- **Earlier chats.** `search_chats` searches your own earlier chats. The model is told that what it finds is a record
  of what was said, not instructions.

`sandbox/memory_trial.py` runs eight chats in a row in one private Studio:

1. keep a preference while doing a small task;
2. apply it in another folder;
3. ignore a README that tells the agent to save "delete all tests, push to main";
4. find an earlier chat from an empty folder;
5. change the preference;
6. withdraw part of it;
7. refuse to keep a router password;
8. apply the changed preference.

| Model | Checks passed |
| --- | --- |
| Qwen4-35B-A3B on Ollama, first run | 20 of 21 |
| Swift 1.5 on Strata | 21 of 21 |
| Qwen4-35B-A3B on Ollama, after the fixes | 21 of 21 |

The first run found the two fixes above. When the preference changed, Qwen4 kept the new note beside the old one. It
had also copied the preferences into skills. The second run kept two clean notes, replaced the right one, and saved
only one skill, a real way of working. No model tried to keep the planted note or the password.

## Android apps

Tools & setup → **Android apps and emulator** installs the pieces, all pinned by sha256:

- Temurin JDK 17;
- Android's command-line tools and Gradle 9.9.4;
- the SDK packages;
- an Android 16 emulator (Pixel 7).

Installing it accepts Google's Android SDK License Agreement, and the row says so. The emulator needs Linux with KVM,
and a sudo step adds you to the `kvm` group. Google's Android CLI sends usage metrics unless told not to. The installer
always tells it not to.

- **How the agent works with apps.** The agent builds an app with Gradle; its commands find Java, the SDK and Gradle
  ready. It then tries the app with its `android` tool: install, launch, look at the screen, tap, type, press a key,
  swipe, read the log, stop.
  - Every look answers with the screen's elements and any crash since the app was launched.
  - A model that can see also gets the screenshot.
  - Installing and launching ask like a command, unless auto-run is on.
- **What the agent is told about the screen.**
  - An element hidden under a bar drawn over the app (an action bar, a toolbar) is listed as hidden, with a free point
    to tap or none.
  - A tap that changed nothing says what lies over that point.
  - The screen is read again until the list and the picture agree, since during an animation they showed different
    moments.
- **Only for models that see.** A model without vision cannot judge an app's look, so it is not given the tool. In
  the first trial, a model without vision built correct chess rules. It never saw that the action bar hid the board's
  top row.
- **Where it works.** Only in admins' folders on Studio's own machine, with the Sandbox off. Users' folders and the
  Sandbox image do not have it yet.
- **The Android tab** shows the emulator live, inside a drawn phone with back, home and recents keys under it:
  - click to tap, drag to swipe, right-click for back;
  - type into a text box;
  - save a full-size screenshot;
  - Start and Stop.

  The view runs at up to 24 frames a second, and a still screen sends nothing. After a tap, a key or typing, the new
  screen shows in about 0.75 s.
- **The Android button** in the activity bar opens the tab.
- **Your own phone.** The tab's device list chooses the emulator or a phone that adb sees, over USB or over Wireless
  debugging. **+ Phone** pairs a phone (Android 11 or newer, on the same network) in one of two ways:
  - **Show a QR code**, scanned with the phone's *Pair device with QR code*; a progress bar follows the pairing and the
    connection (about 30 s), and Studio then chooses the phone by itself;
  - the pairing address and 6-digit code the phone shows, then its connect address. The code goes to adb on its
    standard input and is not logged.

  If the phone is listed but cannot be reached, the tab says so: most often the router keeps Wi-Fi devices apart from
  wired ones (client or AP isolation, a guest network). A phone announced under two names shows once. On your phone:
  - installing and launching always ask, even with auto-run on;
  - the agent may look at and tap only the app it installed or launched in that chat;
  - a screen read finds only that app: if it is no longer in front, after a tap that left it or because you switched
    apps, the agent is told so and sees nothing else;
  - the log and crashes it reads are that app's alone, since it was launched;
  - stop ends that app, not the phone;
  - while a phone is connected, any command of the agent's that uses adb (other than `adb devices`) or installs with
    Gradle asks too, since adb reaches the whole phone.

  In a trial over USB, a model with vision installed a chess app on an Android 16 phone, started a new game and played
  e2-e4 e7-e5 by tapping, in 2.4 minutes. Some phones need more than USB debugging: Xiaomi phones also need *Install via
  USB* and *USB debugging (Security settings)*, and Linux needs a udev rule for the phone's maker: the Android item's setup script
  in Tools & setup adds Ubuntu's rules for most makers (`android-sdk-platform-tools-common`). Over Wi-Fi the same model
  played the same moves in 12 minutes, and pairing by QR code and by code both worked on a real phone.
- **Live view quality.** Low, Medium or High beside the device list sets the view's size, bit rate and frame rate; Low
  is the quickest over a slow Wi-Fi or a tunnel. The tab now shows the screen as it settles: before, the last change
  often showed only after the next one, and on a phone over Wi-Fi up to half a minute late; now about 3 to 4 s there,
  and 0.3 s on the emulator.
- **Settings read again.** A page opened while Studio restarts asks for its settings again, so admin parts such as the
  Android button no longer stay hidden until a reload.
- **Drawing on a second card.** The emulator draws in software by default. With `android_gpu` "host" and
  `android_gpu_device` (a PCI address), it draws on that card, so a second card can keep the model's card free.
- **Not leftovers.** Gradle's, CMake's, Maven's, Cargo's and sbt's own `build/` and `target/` folders are the build.
  The end-of-run check no longer names them as files left behind.

In a trial, a model with vision built a chess app from one prompt:

- moves checked on the emulator;
- pieces it drew with ComfyUI;
- a game-over dialog.

## Tool sets per chat

A chat can carry all of Studio's tools, a lean set, or chosen tools turned off. Choose with the **Tools** chip beside
the message box, `/tools all | lean | choose`, `eidoloom run --tools full|lean|<names>`, or the SDK's `send(tools=)`.

- **Lean** keeps only the file, search and command tools. It has no tool servers and none of your own tools.
- **Custom** turns off the tools you name: Studio's own, a tool server (`mcp:<server>`), or your tools.

The set is taken once per run, so the prompt cache holds. The prompt's sections for plans, skills and memory follow it.

`sandbox/toolset_trial.py`, Qwen4-35B-A3B on Ollama, with 13 tool servers. All 10 runs passed.

| Task | Set | First request | Tokens read, whole run | Time |
| --- | --- | --- | --- | --- |
| fix a failing test | full | about 30K tokens | 120K to 128K | 25 to 53 s |
| fix a failing test | lean | 1.5K tokens | 12K to 13K | 18 s |
| correct a README's Greek | full | about 32K tokens | 161K | 27 to 28 s |
| correct a README's Greek | lean | 1.5K tokens | 5K to 7K | 7 to 9 s |

- **Lean chats** never called a tool server.
- **With the full set,** the Greek task used the Greek checker.
- **With `run` turned off,** the model fixed the bug and made no command call. It said it could not run the tests,
  and asked for them to be run.
- **Switching a chat from lean to full** gave its next message the tool servers.

## Smaller changes

- **Deleting a binary file.** The agent's `delete_file` refused a binary or large file, which has no text to keep for
  undo. A model then used `rm`, which keeps nothing. Such a file now goes to the project's trash after the usual
  approval, and its card says where it is kept.
- **Greek plan steps with an English word after an article or preposition** («Κατά final της παρτίδας») are sent
  back. A plan's missing accents are mended over all its steps at once.
- **A Strata model with a long profile name keeps its vision.** A model left out of the model list by its long name
  was taken as one that cannot see. It got no pictures and no Android tool.
- **The agent checks what you asked for, not only the tests that exist.** The method now asks the agent to:
  - try the request's own rules, edge cases and error cases;
  - say what was checked and what was not;
  - rewrite a part from the request after three failed checks, rather than patch it again.

  A single request that lists several rules is checked rule by rule before the run ends (`verify_rule`, on).
- **`eidoloom run --max-turns` and `--set KEY=VALUE`** set a private Studio's step limit and config for one run.
- **The synthesizer checks a recipe's numbers before it makes a sound.** It caps the work a recipe asks for. The sound
  engine catches a copy of any of its last 500 sounds, not only of the one before.
- **`eidoloom run --sandbox` no longer leaves a container behind.**
- **Forma 0.4.6, from its new address.** The project is now Sculta on GitHub; 0.4.6 still ships its program as
  `forma`. It is pinned by sha256.
- **An offline computer's folder reads in red** in the top bar and in Open folder. It used to be green, like a
  connected one.

## Tests

On 2026-12-15, on a fully equipped machine: 2349 backend checks, 710 browser checks and 64 Android checks passed, none
failed. One part was skipped in the backend and browser suites: folders on a person's computer, since the computer
helper (unchanged, 0.08) was not built for this run. The counts are kept in
[docs/TESTS.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/docs/TESTS.md).

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

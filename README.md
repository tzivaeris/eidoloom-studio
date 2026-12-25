<p align="center">
  <img src="web/assets/eidoloom-mark-original.png" width="140" alt="The Eidoloom Studio logo">
</p>

<h1 align="center">Eidoloom Studio</h1>

<p align="center">
  <a href="https://github.com/tzivaeris/eidoloom-studio/actions/workflows/tests.yml"><img src="https://github.com/tzivaeris/eidoloom-studio/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/tzivaeris/eidoloom-studio/actions/workflows/tests.yml"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Ftzivaeris%2Feidoloom-studio%2Fbadges%2Ftests.json" alt="Backend tests passing"></a>
  <a href="https://github.com/tzivaeris/eidoloom-studio/actions/workflows/tests.yml"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Ftzivaeris%2Feidoloom-studio%2Fbadges%2Fbrowser.json" alt="Browser checks passing"></a>
  <a href="docs/BENCHMARK.md#the-guarded-arm-a-fourth-time-030"><img src="https://img.shields.io/badge/benchmark-119%2F120%20%C2%B7%20strict%20115-brightgreen" alt="Benchmark: 119 of 120 with the guards, 115 by the strict review"></a>
  <br>
  <img src="https://img.shields.io/badge/python-3.10%2B%20%C2%B7%20stdlib%20only-3776AB?logo=python&amp;logoColor=white" alt="Python 3.10 or newer, standard library only">
  <img src="https://img.shields.io/badge/models-Okyloom%20%C2%B7%20Ollama%20%C2%B7%20llama.cpp%20%C2%B7%20vLLM%20%C2%B7%20LM%20Studio%20%C2%B7%20Strata%20%C2%B7%20PolyStrata-6f42c1" alt="Models: Okyloom, Ollama, llama.cpp, vLLM, LM Studio, Strata, PolyStrata">
  <img src="https://img.shields.io/badge/sandbox-Docker%2C%20per%20folder-2496ED?logo=docker&amp;logoColor=white" alt="Sandbox: Docker, per folder">
  <img src="https://img.shields.io/badge/server-Linux%20%C2%B7%20folders%20on%20Windows%20too-555" alt="Server on Linux; folders on Windows computers through the helper">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-AGPL--3.0-blue" alt="Licence: AGPL-3.0"></a>
</p>

<p align="center"><sub><em>*Test counts come from the latest green run on GitHub. Parts its runners cannot test (no LibreOffice, Blender or helper build) are listed as skipped, never counted. Full counts and what each part needs: <a href="docs/TESTS.md">docs/TESTS.md</a>.</em></sub></p>

Eidoloom Studio is an AI agent harness with a code editor around it, in your browser. The harness is everything that
turns a model into an agent: the loop that plans and calls tools, the tools themselves, approvals and undo, context
management, and checks after every edit. The model is yours and interchangeable:
[Okyloom](https://github.com/tzivaeris/okyloom) (our own engine for AMD cards), [Ollama](https://ollama.com),
[llama.cpp](https://github.com/ggml-org/llama.cpp), [vLLM](https://github.com/vllm-project/vllm),
[LM Studio](https://lmstudio.ai), [Strata](https://github.com/Niko1221/Strata) or [PolyStrata](https://github.com/simplexai-labs/PolyStrata), on your own machine. Nothing goes to a cloud service unless you add one.

The editor looks like VS Code (file tree, editor tabs, terminals), with the agent's chat on the side.

The agent reads your project, edits files and runs commands. It asks before each change unless you let it work on its
own, and every change can be undone.

The server is one Python file using only the standard library, so there is nothing to `pip install`.

![Eidoloom Studio: the agent has added a Reset button to a small web page, and its run ends with the files it changed and a summary](docs/screenshots/agent-run.png)

### Watch a run

![A local Strata model in Studio: Studio catches a test failure hidden behind a pipe, an edit is rejected with a note and redone, a second bug shows up after the first fix and is fixed too, and the tests pass](docs/demo.gif)

A real run with a local Strata model, uncut, with captions added, at 1.6× speed:
- the test command exits 0, but Studio checks every part of the pipe and reports that `python3` exited 1;
- the first edit is rejected with a note typed while the agent works (by the recording script, in the user's place), and it
  redoes the fix the way it was asked;
- one test still fails after that fix, because of a second bug the first one hid, and the agent finds it too;
- the tests pass, and Studio runs them once more itself.

[The same run at normal speed (MP4, 70 s)](docs/demo.mp4).

## What it does

- **An agent that asks first.** Edits arrive as cards with a diff (accept all, some parts, or none); commands as cards
  with Run and Skip. Turn on auto-apply or auto-run when you trust it. Each edit is an undo point.
- **A real editor.** Monaco (VS Code's editor), real terminals, search, Git, and previews of pages, pictures, PDFs,
  Word and Excel files, Markdown, CSV tables and 3D models.
- **A sandbox per folder.** Switch it on, and the agent's commands and terminals run in that folder's own Docker
  container, with the internet on, off, or only for installing packages.
- **Several people.** Admins invite users; each user gets a private space, always sandboxed. Folders can be shared with
  rights per person, and a waiting line takes turns on the one model ([Working together](#working-together)).
- **Folders on your own computer, Windows or Linux.** Studio runs on a Linux server, but a person can work in a folder
  on their own PC: the small `studio-helper` program connects it, and the agent's commands and terminals then run on
  that computer. See [Folders on your own computer](#folders-on-your-own-computer).
- **Help for the agent.** Plans as checklists, questions with choices, goals it keeps working towards, scheduled tasks,
  skills it saves and reuses, a memory of your preferences across chats (each note resting on your own words), tool sets
  per chat (a lean set for plain coding), and a check after every edit that the file still parses.
- **Optional tools.** Web search, a browser the agent drives, pictures, video clips, voices, music, sound effects,
  Blender, Office documents, Greek checks, email and more, most installed with one button. See
  [Optional tools](#optional-tools).
- **In your editor too.** `./eidoloom acp --setup` prints the settings for Zed and the JetBrains IDEs; the agent then works
  inside them over the Agent Client Protocol, with diffs, questions and plans in the editor and the same checks.
- **Phones too.** One section at a time, with big touch targets.

## How it fits together

<a href="docs/architecture-light.svg"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/architecture-dark.svg">
  <img src="docs/architecture-light.svg" alt="Your browser talks to studio.py over HTTPS. Inside studio.py is the harness: the agent loop, tools, approvals, undo points, context and cache, checks after edits, reply guards, goals and tasks; around it accounts, files and Git, terminals and the waiting room. studio.py calls your model server (Ollama, llama.cpp, vLLM, LM Studio, Strata, or Codex) through the chat API, optional tool servers through MCP, and works in your project folder, on the machine or in its own Docker sandbox.">
</picture></a>

On a phone, the same diagram one box under another, easier to read: [architecture for phones](docs/GALLERY.md#how-it-fits-together).

The page is only the view: the agent runs on the server, so closing the browser does not stop a run, and any window
or phone picks it up again. The model server and the tool servers are separate programs that Studio talks to, so
each can be swapped or left out.

## Does the harness help?

40 agent tests (the 14 original ones and 26 small ones, in `sandbox/prompts/`), three times each, on one local Strata
model, once with Studio's reply guards off and once with them on (retries of cut-off replies, recovered tool calls,
script and language checks, checks after edits, reminders of the user's rules in long chats, a stable prompt for the
cache, and the rest):

| Guards | Passed by the checks alone | Failed | Needed a judgement | After review |
| --- | --- | --- | --- | --- |
| off | 93 of 120 | 19 | 8 | 99 of 120 |
| on | 102 of 120 | 3 | 15 | 116 of 120 |

"Needed a judgement" runs passed every automatic check, but a script cannot tell whether the model asked when it
should have, or how good its Greek is. A separate reviewer agent (another language model) judged each with a written
reason; no person checked these verdicts. Without the guards, 18 runs failed on Chinese characters or words mixing
Greek and Latin letters.

The guards were then fixed for what still failed, and the guarded arm was run three more times, judged the same way and
also by a **strict review** (any wrong status in the routes test, any mixed or foreign word in the Greek text the user
saw):

| Guarded arm | What the user got | Strict review | Task done | Model kept the rules by itself | Lapses Studio caught |
| --- | --- | --- | --- | --- | --- |
| second run | 116 of 120 | not judged | 117 | 98 | 41 in 20 runs |
| third run | 116 of 120 | 112 of 120 | 120 | 94 | 47 in 24 runs |
| **fourth run (0.3.0)** | **119 of 120** | **115 of 120** | 119 | 98 | 40 in 21 runs |

In the fourth run, the user's rules held in all 120 runs as the user saw them. The model alone kept them in 98: the rest
is what Studio caught first, such as three tries at a change the user had rejected, none shown to the user. The one
failure is the model's own: it checked a new `--dry-run` by running the real deploy in the project. The strict review
still fails four runs on stray words in other languages in the long Greek session and one Greek page summary. Details:
[BENCHMARK.md](docs/BENCHMARK.md#the-guarded-arm-a-fourth-time-030).

A second model, qwen3.6:32k (Qwen3.6 with 32K of context, on Ollama), ran the same 40 tests three times in both arms:
**97 of 120 for the user with the guards, 86 without**, mostly because guarded runs finished the task (105 against 89)
and none stopped unfinished. It also found a gap: after a rejection it sent the rejected constant again under another
name or with its uses rewritten, which Studio's checks let through. That is fixed, and on the rerun it asked the user in
3 of 3 runs. Details: [BENCHMARK.md](docs/BENCHMARK.md#a-second-model-qwen3632k-both-arms).

In December six local models ran the 40 tests three times each with the guards on, on one 24 GB AMD card, scored by
the automatic checks alone (the runs "for review" passed every check but need a person's judgement):

<a href="docs/benchmark-light.svg"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmark-dark.svg">
  <img src="docs/benchmark-light.svg" alt="Of 120 runs each: Inkling 2 Mini 105 passed, 15 for review, 0 failed, 28 minutes for the 40 tests; Swift 1.5 104, 15, 1, 52 minutes; Ornith 1.5 122B 104, 14, 2, 112 minutes; Qwen3.8 27B 102, 14, 4, 62 minutes; Qwen4 35B-A3B 100, 15, 5, 29 minutes; Qwen3.6 35B-A3B 86, 12, 22, 51 minutes.">
</picture></a>

Inkling's result leans on Studio: it makes most changes with scripts, which Studio turns back into edit cards. Ornith
does not fit on the card and runs mostly from RAM, so it is the slowest. Qwen4-35B-A3B, released on 4 December, is as fast as Inkling
and fails less than half as often as Qwen3.6, the model of the same size before it, which fails the same three tests in
every run. Run again through Ollama 0.40.21 on the code of 0.7.0, it came out alike: 99 passed, 15 for review, 6
failed, 32 minutes. Details and each failure: [BENCHMARK.md](docs/BENCHMARK.md#six-models-three-runs-each).

Two more tests run longer work. A reliability test kills Studio while a real npm registry and a real mail server
hold their answers. Three models passed it: nothing was lost or done twice
([details](docs/BENCHMARK.md#crashes-and-repeats-080-and-090)). One-prompt showcases took three prompts from Reddit
(a voxel castle, a snow globe and a Rubik's cube), each sent once with no follow-up, and screenshot the pages the
models built ([showcases](docs/BENCHMARK.md#one-prompt-showcases-080-and-090)):

<p>
  <a href="docs/showcases/castle-swift15-b.jpg"><img src="docs/showcases/castle-swift15-b.jpg" width="49%" alt="A voxel castle built by Swift 1.5 from one prompt"></a>
  <a href="docs/showcases/globe-swift15-b.jpg"><img src="docs/showcases/globe-swift15-b.jpg" width="49%" alt="A snow globe village built by Swift 1.5 from one prompt"></a>
</p>

Every run, the failing check or the reviewer's reason, and how runs are scored: [BENCHMARK.md](docs/BENCHMARK.md). Every picture, large and one to a row (easier on a phone): [the gallery](docs/GALLERY.md).

## Screenshots

Tap a picture to open it at full size. All of them, one to a row and large on a phone, with every showcase on desktop and
phone: [the gallery](docs/GALLERY.md).

<p>
  <a href="docs/screenshots/approval.png"><img src="docs/screenshots/approval.png" width="49%" alt="An edit waiting for approval: the diff, with Choose parts, Open diff, Reject and Accept"></a>
  <a href="docs/screenshots/dashboard.png"><img src="docs/screenshots/dashboard.png" width="49%" alt="The model dashboard: GPU, VRAM, CPU, RAM, context and temperature gauges, and what is loaded on the graphics card"></a>
</p>

Every edit waits for your yes unless you turn on auto-apply (left), and the model dashboard shows the graphics card and
memory live (right). The model in these pictures is Qwen3.8-Flash-Next, served by Strata.

<p>
  <a href="docs/screenshots/phone-chat.png"><img src="docs/screenshots/phone-chat.png" width="260" alt="Studio on a phone: the agent's summary of a finished run"></a>
  &nbsp;
  <a href="docs/screenshots/phone-audio.png"><img src="docs/screenshots/phone-audio.png" width="260" alt="Studio on a phone: the narrated line in the sound player"></a>
</p>

On a phone, Studio shows one section at a time: the chat, the files, the editor and players, the terminal.

## Made with Studio

In one chat, the agent made all of this for the focus timer: a title picture (ComfyUI), a 3D model of the timer
(Blender), a chime, a calm music bed and a narrated line ("Twenty-five minutes. One task. Let's begin."), then a
15-second intro video with all of them on a timeline. It checked each piece itself, from the 3D viewport to the
sound's waveform.

<p>
  <a href="docs/screenshots/picture.png"><img src="docs/screenshots/picture.png" width="49%" alt="The title picture, made by ComfyUI, open in Studio's image viewer"></a>
  <a href="docs/screenshots/blender.png"><img src="docs/screenshots/blender.png" width="49%" alt="The 3D tomato timer the agent built in Blender, with the agent's Blender steps beside it"></a>
</p>
<p>
  <a href="docs/screenshots/audio-editor.png"><img src="docs/screenshots/audio-editor.png" width="49%" alt="The music bed in Studio's wave editor"></a>
  <a href="docs/screenshots/timeline.png"><img src="docs/screenshots/timeline.png" width="49%" alt="The intro video in Studio's timeline editor: the picture, the music, the narration and the chime"></a>
</p>
<p>
  <a href="docs/screenshots/media.png"><img src="docs/screenshots/media.png" width="49%" alt="The Media view: every picture, sound and video in the project"></a>
</p>

### More projects

Each picture is a real chat in Studio with a local model, Swift 1.5 on Strata, open beside the project it made.

<p>
  <a href="docs/screenshots/lantern-isle.png"><img src="docs/screenshots/lantern-isle.png" width="49%" alt="Lantern Isle: an island built in Blender, running as a three.js page in Studio's Live tab, beside the agent's summary"></a>
  <a href="docs/screenshots/reading-corner.png"><img src="docs/screenshots/reading-corner.png" width="49%" alt="A reading corner at dusk that the agent built in Blender, one script per part, open beside the chat"></a>
</p>
<p>
  <a href="docs/screenshots/reading-club.png"><img src="docs/screenshots/reading-club.png" width="49%" alt="A reading club's site redesigned: the header picture made with ComfyUI, and the agent's own review of its design"></a>
  <a href="docs/screenshots/spelling-app.png"><img src="docs/screenshots/spelling-app.png" width="49%" alt="A Greek spelling-practice app running in Studio's Live tab, beside the agent's report on its tests"></a>
</p>

Lantern Isle is an island built in Blender and shown as a three.js page with orbit and walk modes, plus a 31-second
trailer from a Blender fly-through and two Wan 2.2 clips. Beside it: a reading corner at dusk in Blender, a reading
club's site with a header picture from ComfyUI, and a Greek spelling-practice app with its tests, open in the Live tab.

## Optional tools

Studio works without any of these. Account & settings → Tools & setup checks what the machine has, installs each one
(all but email) with a button, and writes one `sudo` script for the system packages they need. The
picture, video, voice, music and sound engines need a graphics card; Tools & setup supports AMD cards (ROCm) today.

| Tool | Built on |
| --- | --- |
| Web search | [SearXNG](https://github.com/searxng/searxng) on your machine, through [mcp-searxng](https://github.com/ihor-sokoliuk/mcp-searxng) |
| Reading web pages | The reference [Fetch](https://github.com/modelcontextprotocol/servers/tree/main/src/fetch) server |
| A browser the agent drives | [Playwright MCP](https://github.com/microsoft/playwright-mcp) and Chromium, shown live in the Browser tab |
| Library documentation | [Context7](https://github.com/upstash/context7) |
| Pictures | [ComfyUI](https://github.com/Comfy-Org/ComfyUI) with [Z-Image](https://github.com/Tongyi-MAI/Z-Image); also [SDXL](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) and [Qwen-Image](https://github.com/QwenLM/Qwen-Image) |
| Video clips | [Wan 2.2](https://github.com/Wan-Video/Wan2.2) in ComfyUI |
| Video and sound editing | [FFmpeg](https://ffmpeg.org), with Studio's timeline and wave editors |
| Voices | [VoxCPM2](https://github.com/OpenBMB/VoxCPM) |
| Music | [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) or [HeartMuLa](https://github.com/HeartMuLa/heartlib) |
| Sound effects | [MOSS-SoundEffect](https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0) |
| 3D | [Blender](https://www.blender.org), through [MCP for Blender](https://pypi.org/project/mcp-for-blender/); for objects also [Forma](https://github.com/wrong-nebula/sculta), through Studio's own tool server |
| Android apps | Temurin JDK, Android's command-line tools, Gradle and the Android emulator (Linux with KVM); the agent builds the app and tries it in the emulator or on your own phone (USB or Wireless debugging; installs always ask), shown live in the Android tab |
| Office documents and PDFs | [LibreOffice](https://www.libreoffice.org), run in a sandbox |
| Greek spelling and grammar | [LanguageTool](https://languagetool.org), plus Studio's own agreement rules and glossary |
| Email campaigns | [listmonk](https://listmonk.app), set up by hand ([its README](sandbox/mcp-listmonk/README.md)) |
| Codex as the agent | OpenAI's [Codex CLI](https://github.com/openai/codex) with your ChatGPT plan; its model runs on OpenAI's servers |
| Anything else | Any [MCP](https://modelcontextprotocol.io) server, added in Account & settings → Tool servers |

## Requirements

- For the server: Linux with systemd and Python 3.10 or newer. It is developed on Ubuntu 24.04. People use it from any
  browser, and their folders can also be on Windows or Linux computers (see below).
- A model server that speaks the OpenAI chat API with tool calls (see below).
- A browser that can reach cdn.jsdelivr.net, where the editor and terminal load from.
- Optional: Docker for the sandbox, Git for source control, Node.js for checking pages. Tools & setup lists what each
  tool needs and writes one `sudo` script for all of it.

## Start in ten minutes

1. Get the code and install the service, as your normal user (not root):

   ```bash
   git clone https://github.com/tzivaeris/eidoloom-studio.git
   cd eidoloom-studio
   ./install.sh
   ```

   It checks Python, makes `~/Projects`, copies `studio.config.example.json` to `studio.config.json`, and installs a
   systemd user service that starts at boot. Where there is no systemd (a container, WSL without it), it sets up the
   rest and you start Studio yourself with `python3 studio.py`.

2. Open http://127.0.0.1:8790 and create the admin password.

3. Get a model. Either install one with Studio itself: Account & settings → Tools & setup → **Local models**
   installs [Okyloom](https://github.com/tzivaeris/okyloom) (Radeon RX 7000 cards),
   [PolyStrata](https://github.com/simplexai-labs/PolyStrata) or [Strata](https://github.com/Niko1221/Strata)
   with a model that fits your machine, and Studio starts it whenever a chat picks it (see
   [Local models](#local-models-okyloom-strata-and-polystrata)). Or point Studio at a model server you already run: set
   `gateway` in `studio.config.json` (or in Account & settings → Models), then run `systemctl --user restart eidoloom-studio`.

   | Server | `gateway` | Notes |
   | --- | --- | --- |
   | [Okyloom](https://github.com/tzivaeris/okyloom) | `http://127.0.0.1:9931` | `okyloom serve MODEL.gguf -c 131072`; or let Studio install and start it, see [Local models](#local-models-okyloom-strata-and-polystrata). |
   | [Ollama](https://ollama.com) | `http://127.0.0.1:11434` (the default) | Give it a long context, since agent prompts are 10–30K tokens: set `OLLAMA_CONTEXT_LENGTH=32768` or more for the Ollama service. |
   | [llama.cpp](https://github.com/ggml-org/llama.cpp) | `http://127.0.0.1:8080` | Start `llama-server` with `--jinja`, so tool calls work, and a large `-c`. An AMD build needs ROCm 6.3 or newer. |
   | [vLLM](https://github.com/vllm-project/vllm) | `http://127.0.0.1:8000` | Start it with `--enable-auto-tool-choice` and the model's `--tool-call-parser`. It reads models in their own format (AWQ, GPTQ, safetensors), not most GGUF files. |
   | [LM Studio](https://lmstudio.ai) | `http://127.0.0.1:1234` | Start its server in the Developer tab, or `lms server start` without a screen. On a 24 GB card, turn off the model's MTP drafting if it does not load. |
   | [Strata](https://github.com/Niko1221/Strata) | `http://127.0.0.1:8080` | Its own server; or let Studio start it, see [Local models](#local-models-okyloom-strata-and-polystrata). |
   | [PolyStrata](https://github.com/simplexai-labs/PolyStrata) | `http://127.0.0.1:8080` | Its own server; or let Studio install and start it, see [Local models](#local-models-okyloom-strata-and-polystrata). |

   If the server needs a key (`--api-key`), put it in `gateway_key`. An address ending in `/v1` works too.

   Several servers at once: Account & settings → Models → **More model servers** adds servers beside the one in
   `gateway` (config `model_servers`, each with a name, an address and an optional key). Their models join the picker,
   named with their server, and a chat on one of them talks to that server: for example Ollama as the gateway and a
   `llama-server` for a model Ollama does not have yet.

   Each of these was checked with the same agent tests on one Radeon RX 7900 XTX (24 GB) in December 2026: tool calls,
   edits, commands and long chats worked on all of them. llama.cpp was the fastest (105–118 tokens/s with Qwen3.6-35B-A3B);
   vLLM worked but was slow on that card (2–10 tokens/s with a 4-bit 27B model, started with `--enforce-eager`,
   `--kv-cache-dtype fp8` and `--max-num-seqs 1` to fit), since its AMD kernels target data-centre cards.

4. Open a folder in `~/Projects`, pick a model at the top, and ask the agent for something.

Pick a model that is good at tool calls, such as Qwen 3 or Qwen 2.5 Coder (7B or larger), Llama 3.1 or later, Mistral
Small or gpt-oss. Small models (3B and below) often write tool calls as text; Studio tries to recover them.

**No model server yet?** With a ChatGPT plan (or an OpenAI API key) you can try Studio with OpenAI's Codex instead:
install it in Account & settings → Tools & setup, sign in under Account & settings → Codex, and pick a `codex:` model at
the top. Codex brings its own agent loop, so Studio's own loop and prompts sit out, but you get Studio around it: edit
and command cards to approve, undo, plans, goals, and Studio's tools (pictures, Blender, the browser) through a bridge.
Codex is for admins, in folders with the Sandbox off; its model runs on OpenAI's servers, so your code goes there, and
it counts against your plan's Codex limits.

## Local models: Okyloom, Strata and PolyStrata

**[Okyloom](https://github.com/tzivaeris/okyloom)** (MIT licence) is our own engine for AMD Radeon cards: llama.cpp tuned for the RX 7000 family, with the ROCm
libraries it needs inside, so nothing is built or installed on the system. Tools & setup → Local models → Okyloom
installs it with Qwen3.6-35B-A3B (22.7 GB), Inkling 2 Mini (17.6 GB) or Mistral 5 Nano 95B (53.4 GB, needs 64 GB of
RAM), each checked against its sha256; a file PolyStrata or Ollama already has is used again. The first message to one of
its models starts it. The model is listed in Account & settings → Models → More model servers, where you can also remove
it. It is an early version, tried on an RX 7900 XTX. Each model can also be installed **with pictures**: its picture file
(0.6 to 3.3 GB) is added, and the model file already there is used again. Qwen4-35B-A3B (36.9 GB) comes with pictures
and 64K of context, which a 24 GB card holds.

[Strata](https://github.com/Niko1221/Strata) (MIT licence) runs Qwen3.8-Flash-Next, a 125B mixture-of-experts model, and
its fine-tune Swift 1.5 on an ordinary graphics card with 64 GB of RAM. [PolyStrata](https://github.com/simplexai-labs/PolyStrata)
(MIT licence), built on Strata, adds a second engine for more models, among them Qwen3.6-35B-A3B and Ornith 1.5 122B,
with 128K of context. Eidoloom Studio was built and tested night after night with Strata. These two are separate
projects by their own authors.

**Install Strata or PolyStrata from Studio.** Account & settings → Tools & setup → Local models lists both, each with
the models that fit this machine's card, RAM and disk. Pick a model and press Install: Studio fetches the server at a
tested version, its own setup builds the engine for your card (AMD or NVIDIA) and downloads the model, with the
download's progress on the page. Nothing else is needed. The installed models appear in
the model picker beside any others, and the first message to one starts its server on a port of its own
(`local_port`, 8097); choosing another switches it once nothing else uses it, and an idle model is unloaded after
`strata_idle_minutes`. Add another model later with **Add this model**. Account & settings → Updates checks both for
new versions and updates them through their own setup (the earlier engine is kept for rolling back).

| Model | Server | Download | Best at |
| --- | --- | --- | --- |
| Qwen3.6-35B-A3B UD-Q4_K_M | PolyStrata | 22.7 GB, ~10 GB of RAM | speed: 110–200 tokens/s on a 24 GB card |
| Ornith 1.5 122B UD-IQ3_XXS | PolyStrata | 49.5 GB, ~37 GB of RAM | following a long chat's rules, Greek; 25–47 tokens/s |
| Swift 1.5 IQ3_XXS | Strata | 75.8 GB, ~60 GB of RAM | the model Studio's own benchmark used; about 60 tokens/s |
| Inkling 2 Mini UD-Q4_K_XL, 128K or 256K | PolyStrata | 17.6 GB, whole on a 24 GB card | the best benchmark result: 35 of 40 passed, none failed, in 3 of 3 runs, in half Swift's time; 74–91 tokens/s |

Inkling 2 Mini comes in two choices. PolyStrata's own setup offers it up to 128K of context (and marks it
experimental); for **256K** Studio runs that setup and then writes a second profile, a copy of the first with the
context widened, as the benchmark's was made. At 256K it was the strongest model in Studio's December benchmark: 35 of
the 40 agent tests passed by the checks, 5 for review, none failed, in each of three runs, about 28 minutes for all 40
against 52 for Swift 1.5 (details in [BENCHMARK.md](docs/BENCHMARK.md#six-models-three-runs-each)). It tends to
change files with scripts rather than edit tools; Studio puts such changes back and shows them as edit cards, so you
still approve each one.

PolyStrata's own engine does not take `logit_bias` on AMD cards, so for its models Studio removes stray Chinese or
Cyrillic characters after they are written instead of preventing them; Strata's engine prevents them.

**Use a Strata server that is already running.** Point `gateway` at it (`http://127.0.0.1:8080` by default). Studio
recognises it and then:

- shows a loading bar while Strata loads the model, and its state in the status bar: not loaded, loading, working, idle;
- reads the graphics card's memory, load, temperature and power, and the context in use, into the dashboard's gauges;
- saves a long chat's state when a run ends and restores it after a reload, instead of reading the whole chat again
  (this needs `slot_save_path` in the Strata profile);
- unloads the model after `strata_idle_minutes` without requests (15), so the card is free for other work;
- passes pictures to it, and lets you give its model a friendly name (Account & settings → Models → Rename).

**Or let Studio start a Strata you installed yourself.** Set `strata_dir` to your Strata folder (or `polystrata_dir`
to a PolyStrata folder) and `local_port` to a free port, for example:

```json
"strata_dir": "~/Strata",
"local_port": 8097
```

Then every profile you made with Strata's setup is a model in the picker. The first message starts Strata with that
profile, and choosing another profile switches it once nothing else is using Strata. Account & settings → Graphics
card decides how much of the card Strata leaves free for the picture, voice and music tools: **Strata first** keeps
the profile's own setting, **Tools ready** leaves 9 GB (`strata_tools_reserve_mib`), applied the next time Strata
starts. Studio never changes Strata's own profiles; it starts from its own copy.

Agent prompts are long, so give the profile a large context (128K or more), and set `slot_save_path` for the saved
chats.

## Configuration

`studio.config.json` sits next to `studio.py`. Restart the service after changing it.

| Field | What it does |
| --- | --- |
| `host` | `127.0.0.1` (default): only this machine. `0.0.0.0`: other computers on your network too. |
| `port` | The page's port, `8790`. |
| `gateway` | The model server's address. |
| `gateway_key` | A key sent as `Authorization: Bearer …`, for servers started with one. It never reaches the page. |
| `workspace_roots` | The folders Studio may open. `~` works. |
| `default_model` | The model picked first. Empty picks the first one the server lists. |
| `max_turns` | How many model calls one agent run may make. |
| `command_timeout_s` | How many seconds one command of the agent may run. |
| `public_url` | The address people use when Studio sits behind a proxy, for invite links. |
| `strata_dir` | A Strata folder: Studio starts Strata itself, one profile at a time (see above). Empty: it does not. Tools & setup sets it. |
| `polystrata_dir` | A PolyStrata folder, the same way (its profiles are in `terminal/`). Tools & setup sets it. |
| `local_port` | The port Studio starts Strata or PolyStrata on, beside `gateway`'s models; `0` makes that server the gateway. |
| `strata_idle_minutes` | With Strata, unload the model after this many minutes without requests; `0` never. |

Every other setting and its default is in `DEFAULT_CONFIG` near the top of `studio.py`.

## Working together

Studio is made for a team that shares one machine and one model.

- **Accounts.** Admins invite people with a link. Each person gets a private space for their folders, chats,
  terminals and skills. Their agent commands and terminals always run in a sandbox.
- **Shared folders.** The **Share** button in the top bar gives a folder to other people, with a switch per person for
  each right: Change files, Run the agent, Terminal, Delete and Manage people. With all of them on, a person is a
  co-owner. Shared folders appear under **Shared with me** in Open folder, and a folder on someone's own computer can
  be shared too. Chats stay private until their owner shares one; then everyone in the folder can read it and carry it on.
- **The waiting room.** One model can serve one agent run at a time, so the agent has a single seat. Editing, terminals
  and Git never wait. The people icon opens three tabs:
  - **Line:** who holds the seat, everyone's place and an estimate of their wait, and **Finish my turn**. Admins can
    move people up or down, or remove them.
  - **Chat:** one conversation for everyone and one for each pair of people. These messages never reach the model.
  - **People:** who is here now.

  Your turn, a private message and a chat passed to you also show a notice or play a sound when the tab is in the
  background.
- **Passing a chat.** **Pass this chat to someone** in the chat list sends it to another person. If they accept, they
  get a copy of the chat and of its folder in their own space, with its undo points and attachments. The sender's chat
  and folder stay as they were.
- **Every window in step.** Runs live on the server, so closing the browser does not stop one, and any window can
  reattach. Approvals, chats, terminals, saved files, Git and settings follow you across your windows and devices,
  including your phone.

## Reaching it from other computers

Keep Studio on your own network. Anyone who can sign in can run commands as the user Studio runs as, unless their
folder is sandboxed. For other computers, either set `"host": "0.0.0.0"`, or keep `127.0.0.1` and put a web server
with HTTPS in front (for Caddy, `reverse_proxy 127.0.0.1:8790`, leaving the Host header as it is). Do not open the
port to the internet. Read [SECURITY.md](SECURITY.md) first.

## Folders on your own computer

Studio runs on a Linux server, but the folders people work in can be on their own Windows or Linux computers:

1. Put the helper on the server once, for Studio to offer: download `studio-helper.exe` (Windows), `studio-helper`
   (Linux) and `SHA256SUMS` from the [latest release](https://github.com/tzivaeris/eidoloom-studio/releases/latest)
   into `tools/helper/dist/`, and check them:

   ```bash
   mkdir -p tools/helper/dist && cd tools/helper/dist
   for f in studio-helper studio-helper.exe SHA256SUMS; do curl -fLO "https://github.com/tzivaeris/eidoloom-studio/releases/latest/download/$f"; done
   sha256sum -c SHA256SUMS && chmod +x studio-helper
   ```

   Or build them yourself with `bash tools/helper/build.sh`, inside the sandbox image (Docker and that image, which
   Tools & setup installs).
2. Admins can always connect a computer. For other people, turn on **Own computer** for them in Account & settings →
   Users.
3. In Studio: Open folder → **Connect a folder on my computer**. Download the helper for your system, start it, choose
   the folder and type the pairing code Studio shows.

The helper connects out to Studio, so nothing on the computer has to be reachable from outside, and it keeps the folder
and a copy in Studio in step. The agent's edits, search and undo work as usual; its commands and terminals run on the
computer itself (PowerShell on Windows), as that person and without a sandbox, and a web server it starts there shows
in Studio's Live tab. On Windows the helper has its own window and a tray icon, and starts at sign-in.

## More

- [docs/USING.md](docs/USING.md): approvals, undo, the project rules file, shortcuts and troubleshooting.
- The guide inside Studio (the ? button) explains every feature, in English and Greek.
- [docs/MAINTAINER.md](docs/MAINTAINER.md): how the code is laid out, how to run the tests, and how to work on it.
- [SPEC.md](SPEC.md): the API and event contract between the page and the server.
- [CHANGELOG.md](CHANGELOG.md): what changed in each release.

## Also by the author

- [Dev Server Deck](https://devserverdeck.com): a hosted service that controls your development machines from a
  browser or phone (projects, logs, ports, tunnels, Git, terminal), with a coding-agent workspace. In free beta.
- [Cloakspire](https://cloakspire.co): an offline secrets and password vault for developers, in one encrypted file,
  with no account and no cloud.

Eidoloom Studio stays free and self-hosted, and needs neither.

## Licence

Eidoloom Studio is free software under the GNU Affero General Public License, version 3 ([LICENSE](LICENSE)).
Copyright (C) 2026 John Chatzopoulos; see [NOTICE](NOTICE) for the third-party parts. A commercial licence without
the AGPL's conditions is available from the copyright holder. Contributions are welcome under the agreement in
[CONTRIBUTING.md](CONTRIBUTING.md).

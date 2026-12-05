# Eidoloom Studio 0.8.0

An agent now sees the pages it builds, Studio starts and stops llama.cpp servers by itself, and commands carry an
operation id, so a step cut off by a crash is not done twice by a service that honours idempotency keys. Upgrading from
0.7.x is `git pull` and `./install.sh` again.

## The agent sees its pages

A test from a Reddit post, one sentence and no follow-ups: *"Create a fully rendered, highly detailed medieval castle
environment using Three.js, built entirely from voxel-style geometry."* With Qwen4-35B-A3B the first run built a castle
but never saw it: Studio's page check had no WebGL, so every Three.js page was blank to it, and the model installed its
own Playwright and looked at screenshots through Blender's tools. In 0.8.0:

- **WebGL in page checks.** The agent's browser and `view_page` draw WebGL with Vulkan on a graphics card, or in
  software without one.
- **The page check shows the page.** After a change to a page a server of the project serves, a model that can see gets
  the screenshot with the check's result (at most every two minutes), not only "no errors".
- **The browser tools on this machine run `view_page`.** The agent's browser cannot reach local addresses; a
  `browser_navigate` to one now runs `view_page` and tells the model to call it directly next time, which it then did.
- **Its own browser.** A command that installs Playwright or Puppeteer or runs a headless Firefox or Chromium for a
  screenshot is pointed to `view_page` once.
- **The page opens at the end.** A run that served a page and never showed it opens the Live tab on it when it ends.
- **llama.cpp models that see.** A model whose server lists pictures among its inputs (llama-server with `--mmproj`)
  counts as one that sees, so the screenshots reach it.
- **A tool call cut off by the reply limit.** When a reply reaches its token limit inside a tool call, the model is told
  why nothing ran and to split the file, instead of "invalid JSON arguments"; the limit is `max_reply_tokens` (8192).

With these, the same prompt on the same Qwen4 (128K of context on llama.cpp, against 262K in the post) built a castle
alike to the post's: 95K voxels in 34 draw calls, six camera views, 60 fps, no errors. Swift 1.5 built a 4.6 million
voxel scene in 51 draw calls and fixed its scale, camera and phone speed in one review round; Qwen3.8 Flash-Next 125B
built the most realistic one, and also generated its own fallback picture with ComfyUI for browsers without WebGL.

## Model servers Studio starts

- **A start command.** A server under Account & settings → Models → More model servers can carry a start command, such
  as the script that runs a llama-server. Studio starts it when a chat picks one of its models, freeing the graphics
  card first (an idle Strata, Ollama's loaded models, the idle tool engines), stops it when another local model needs
  the card or after 15 minutes unused, and keeps its models in the picker while it is stopped.
- **Progress.** Start shows a bar with the step read from llama-server's log and the time against its last start, in
  Models and in the chat; Stop shows its own, and Cancel ends a start under way.
- **Recently removed.** Remove asks first, stops a server Studio started, and keeps it under Recently removed, where
  Restore brings it back as it was (key and start command too) and Forget drops it for good.
- Studio's own Strata or PolyStrata now frees the card from these servers before it loads, and an update whose model
  cannot load for its check changes nothing and says why.

## Crashes and repeats

A new reliability test runs two goals at once on two model servers and kills Studio while an outside service holds its
answer, so an effect happens and its result never reaches the chat. It found and 0.8.0 fixes:

- **Operation ids.** Every command gets `STUDIO_OP_ID`, and a command that repeats one a stop cut off runs with the old
  id again. A project's script that sends it as an `Idempotency-Key` is not done twice even when nobody can check whether
  the first run took effect. With services nobody could read and a person allowing every repeat, the scripts with the key
  had nothing done twice; the same run without the key mailed a release note twice and sent four webhooks twice.
- **A repeat not yet allowed stays known** in the chat for later runs; it was forgotten after the first run.
- **A cut-off command may still be running.** A repeat waits until the old one has ended.
- **A no to a repeat** tells the agent not to try it in other words and to run only the steps it has checked did not
  run.
- **Data sent to a service on this machine** the project did not start asks, even with auto-run on.
- **A script's operands count** when telling a repeat: `./release.sh clamp` is not a repeat of `./release.sh slugify`.
- **A model server that restarts** is waited for up to two minutes before a goal's round ends.
- **A run's own processes**, which carry its id, are its own: ending one no longer asks as if it were someone else's.
- When the run journal cannot be written, a command with an effect outside the project is refused instead of asking.

## Also

- A warning when a model server's key would go to another machine over plain `http://`.
- Greek words Studio named in files are looked for again before a run ends, and what is left is listed for the user.
- Danger confirmations show a red button, as they were meant to.

## Tests

2171 backend checks and 714 browser checks pass on this release. The new checks cover a server started from its
command (by Start and by a chat that needs it, stopped by a chat on another local model, its models kept while it is
down, its progress), Recently removed (restore with its key, forget), the run's own processes, operation ids reused for a
repeat after a restart, a tool call cut off by the reply limit, the page check's screenshot for a model that sees, the
browser tools on a local address, and an update whose model cannot load.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

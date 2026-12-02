# Eidoloom Studio 0.5.0

Local models stay on the graphics card, long goals keep going and keep the prompt cache, pages are checked after the
agent changes them, and video clips have real motion. Most of it came from watching long goals run on Inkling 2 Mini
and Swift 1.5: a 3D island in Blender with a three.js page and a trailer. Upgrading from 0.4.0 is `git pull` and
`./install.sh` again.

## New

- **A local model never runs on the processor unnoticed.** After a model Studio started has loaded, Studio reads how
  many of its experts reached the graphics card. When fewer than half did and the tools do not explain it, it frees
  the tools and loads the model again; otherwise the chat says the model will run slower. A goal had run at 16 tokens a
  second instead of about 55 because the model had started beside ComfyUI. The tools also give the card back before a
  model starts and after a picture, and **Graphics card → Auto** keeps 9 GB for them only while they are in use.
- **Goals keep going, or stop with a reason.** A round that uses up its turns goes on to the next; one that gets stuck
  goes on once, told what it repeated and where its plan stands; after that, or on an error, the goal pauses and says
  why, never showing "working" with nothing running. A progress check notes runs that circle a few tools without
  making anything, Blender work that is never saved, and plan steps that take too long.
- **Long chats keep the prompt cache.** Older tool output and pictures leave the model's copy in batches, and a goal's
  chat is summarized between rounds past 60K tokens (Preferences → Goals). A long goal had re-read 43K tokens, about
  two minutes, on every request; now it reads only what is new.
- **Pages are checked.** After the agent changes a page one of the project's servers serves, Studio opens it in
  Chromium and tells the agent about console errors and failed requests. Without Chromium the page is reported as not
  checked rather than as having no errors, and Tools & setup brings Node.js 22 for Playwright where the system's is
  too old.
- **Video with real motion.** `generate_video` gains Wan 2.2 14B with LightX2V's 4-step LoRAs for clips from a picture,
  about 10 minutes for a 3-second clip at 1280×704 on a 7900 XTX. `probe_media` now warns when a video's picture stops
  before its sound.
- **LTX-2.3, experimental.** `generate_video` with `model: ltx` makes clips up to 10 seconds from text or a picture,
  with their own sound: 5 seconds took 255 seconds. It needs about 50 GB of free memory while it works, so Studio
  checks before it starts, stops it if the machine runs short, and restarts ComfyUI afterwards. On a 64 GB machine
  with a chat model loaded it will usually say it cannot start. Its LTX-2 Community License asks larger companies for
  a paid licence. Optional in Tools & setup.
- **Pictures for models that cannot see**: `describe_picture` has a model that can see describe a picture for one that
  cannot.

## Fixed

- The file preview left a three.js page at 0%: a page's modules and files are now allowed, as in the Live tab.
- The Browser tab's Take over lost drags, so a 3D view could not be turned.
- The speed gauge counted only chat text and showed 9 tok/s for a model writing code at 70 to 87.
- A goal whose GOAL COMPLETE was held by a check started a new round that redid finished work.
- A tool's program that crashed was restarted silently; the agent is now told.
- Blender on Studio's invisible screen failed with Vulkan; Tools & setup now sets OpenGL.

## Tests

2073 backend checks and 712 browser checks pass on this release. They run Studio against mock models; no new
benchmark was run for it.

The full list is in [CHANGELOG.md](../CHANGELOG.md).

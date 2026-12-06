# Gallery

Every picture from our tests and from work done in Eidoloom Studio, one to a row so they are large on a phone. Tap a
picture to open it at full size. The runs behind them are in [BENCHMARK.md](BENCHMARK.md).

- [How it fits together](#how-it-fits-together): the diagram, sized for a phone
- [One-prompt showcases](#one-prompt-showcases): a voxel castle, a snow globe, a Rubik's cube
- [3D objects: Forma and Blender](#3d-objects-forma-and-blender): 60 models from one trial, drawn alike
- [Built in Studio](#built-in-studio): 3D scenes, sites and apps the agent made
- [Studio itself](#studio-itself)

## How it fits together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="architecture-phone-dark.svg">
  <img src="architecture-phone-light.svg" width="600" alt="Your browser talks to studio.py over HTTPS; inside it the harness (agent loop, tools, approvals, undo points, context and cache, checks after edits, reply guards, goals and tasks), with accounts, files and Git, terminals and the waiting room; studio.py calls your model server through the chat API, optional tool servers through MCP, and works in your project folder, on the machine or in its own Docker sandbox.">
</picture>

## One-prompt showcases

Three prompts that went around Reddit, each sent once with no follow-up. Screenshots were taken afterwards in a
separate Chromium, at 1280×800 and at phone width; for the cube, the page's own Scramble and Solve buttons were
pressed. [How they were run](BENCHMARK.md#one-prompt-showcases-080-and-090).

### Voxel castle

"Create a fully rendered, highly detailed medieval castle environment using Three.js, built entirely from voxel-style
geometry."

**Swift 1.5** (Strata), 34 + 22 minutes, 4.6 million voxels in 51 draw calls:

<a href="showcases/castle-swift15--desktop-b.jpg"><img src="showcases/castle-swift15--desktop-b.jpg" width="100%" alt="Swift 1.5's voxel castle on a desktop"></a>
<a href="showcases/castle-swift15--phone-a.jpg"><img src="showcases/castle-swift15--phone-a.jpg" width="390" alt="Swift 1.5's voxel castle on a phone"></a>

**Qwen3.8 Flash-Next 125B** (Strata), effort Medium, 76 minutes, 736K voxels, the most castle-like:

<a href="showcases/castle-qwen38fn--desktop-b.jpg"><img src="showcases/castle-qwen38fn--desktop-b.jpg" width="100%" alt="Qwen3.8 Flash-Next's voxel castle on a desktop"></a>
<a href="showcases/castle-qwen38fn--phone-a.jpg"><img src="showcases/castle-qwen38fn--phone-a.jpg" width="390" alt="Qwen3.8 Flash-Next's voxel castle on a phone"></a>

**Qwen3.8 Flash-Next 125B**, effort Low, 54 minutes, 474K voxels:

<a href="showcases/castle-qwen38fn-low--desktop-b.jpg"><img src="showcases/castle-qwen38fn-low--desktop-b.jpg" width="100%" alt="Qwen3.8 Flash-Next's castle at effort Low, on a desktop"></a>
<a href="showcases/castle-qwen38fn-low--phone-a.jpg"><img src="showcases/castle-qwen38fn-low--phone-a.jpg" width="390" alt="Qwen3.8 Flash-Next's castle at effort Low, on a phone"></a>

**Qwen4-35B-A3B** (llama.cpp, sees pictures), 46 minutes, 95K voxels, six camera views, 60 fps:

<a href="showcases/castle-qwen4-v4--desktop-b.jpg"><img src="showcases/castle-qwen4-v4--desktop-b.jpg" width="100%" alt="Qwen4-35B-A3B's voxel castle on a desktop"></a>
<a href="showcases/castle-qwen4-v4--phone-a.jpg"><img src="showcases/castle-qwen4-v4--phone-a.jpg" width="390" alt="Qwen4-35B-A3B's voxel castle on a phone"></a>

### Snow globe

An animated Christmas village under glass, in one HTML file with three.js from a CDN.

**Swift 1.5**, 49 minutes, the most detailed; it looked at its own page 22 times:

<a href="showcases/globe-swift15--desktop-b.jpg"><img src="showcases/globe-swift15--desktop-b.jpg" width="100%" alt="Swift 1.5's snow globe on a desktop"></a>
<a href="showcases/globe-swift15--phone-a.jpg"><img src="showcases/globe-swift15--phone-a.jpg" width="390" alt="Swift 1.5's snow globe on a phone"></a>

**Qwen3.8 Flash-Next 125B**, effort Low, 40 minutes, warm and rich:

<a href="showcases/globe-qwen38fn-low--desktop-b.jpg"><img src="showcases/globe-qwen38fn-low--desktop-b.jpg" width="100%" alt="Qwen3.8 Flash-Next's snow globe on a desktop"></a>
<a href="showcases/globe-qwen38fn-low--phone-a.jpg"><img src="showcases/globe-qwen38fn-low--phone-a.jpg" width="390" alt="Qwen3.8 Flash-Next's snow globe on a phone"></a>

**Qwen4-35B-A3B** with the visual check, 7.5 minutes:

<a href="showcases/globe-qwen4-visual--desktop-b.jpg"><img src="showcases/globe-qwen4-visual--desktop-b.jpg" width="100%" alt="Qwen4's snow globe, visual check on, on a desktop"></a>
<a href="showcases/globe-qwen4-visual--phone-a.jpg"><img src="showcases/globe-qwen4-visual--phone-a.jpg" width="390" alt="Qwen4's snow globe, visual check on, on a phone"></a>

**Qwen4-35B-A3B** without the visual check, 13 minutes:

<a href="showcases/globe-qwen4-novisual--desktop-b.jpg"><img src="showcases/globe-qwen4-novisual--desktop-b.jpg" width="100%" alt="Qwen4's snow globe, visual check off, on a desktop"></a>
<a href="showcases/globe-qwen4-novisual--phone-a.jpg"><img src="showcases/globe-qwen4-novisual--phone-a.jpg" width="390" alt="Qwen4's snow globe, visual check off, on a phone"></a>

### Rubik's cube

"Build a colorful, 3D-looking Rubik's Cube with 'Scramble' and 'Solve' buttons. The cube must visibly animate its
rotations."

**Qwen3.8 Flash-Next 125B**, effort Low, 4.8 minutes, works. Scrambled, then solved:

<a href="showcases/cube-qwen38fn-low--desktop-scramble.jpg"><img src="showcases/cube-qwen38fn-low--desktop-scramble.jpg" width="100%" alt="Qwen3.8 Flash-Next's cube while scrambling"></a>
<a href="showcases/cube-qwen38fn-low--desktop-solved.jpg"><img src="showcases/cube-qwen38fn-low--desktop-solved.jpg" width="100%" alt="Qwen3.8 Flash-Next's cube solved"></a>
<a href="showcases/cube-qwen38fn-low--phone-a.jpg"><img src="showcases/cube-qwen38fn-low--phone-a.jpg" width="390" alt="Qwen3.8 Flash-Next's cube on a phone"></a>

**Qwen4-35B-A3B** with the visual check, 7.6 minutes, works:

<a href="showcases/cube-qwen4-visual--desktop-scramble.jpg"><img src="showcases/cube-qwen4-visual--desktop-scramble.jpg" width="100%" alt="Qwen4's cube while scrambling, visual check on"></a>
<a href="showcases/cube-qwen4-visual--desktop-solved.jpg"><img src="showcases/cube-qwen4-visual--desktop-solved.jpg" width="100%" alt="Qwen4's cube solved, visual check on"></a>
<a href="showcases/cube-qwen4-visual--phone-a.jpg"><img src="showcases/cube-qwen4-visual--phone-a.jpg" width="390" alt="Qwen4's cube on a phone, visual check on"></a>

**Swift 1.5**, 17 minutes, works, with its own 3D engine and no library (the label still read "Scrambled" after Solve):

<a href="showcases/cube-swift15--desktop-scramble-later.jpg"><img src="showcases/cube-swift15--desktop-scramble-later.jpg" width="100%" alt="Swift 1.5's cube scrambled"></a>
<a href="showcases/cube-swift15--desktop-solved.jpg"><img src="showcases/cube-swift15--desktop-solved.jpg" width="100%" alt="Swift 1.5's cube solved"></a>
<a href="showcases/cube-swift15--phone-a.jpg"><img src="showcases/cube-swift15--phone-a.jpg" width="390" alt="Swift 1.5's cube on a phone"></a>

**Qwen4-35B-A3B** without the visual check, 29 minutes, **broken**: most stickers vanish while scrambled:

<a href="showcases/cube-qwen4-novisual--desktop-b.jpg"><img src="showcases/cube-qwen4-novisual--desktop-b.jpg" width="100%" alt="Qwen4's cube, visual check off, before scrambling"></a>
<a href="showcases/cube-qwen4-novisual--desktop-scramble-later.jpg"><img src="showcases/cube-qwen4-novisual--desktop-scramble-later.jpg" width="100%" alt="Qwen4's cube scrambled, visual check off: stickers missing"></a>
<a href="showcases/cube-qwen4-novisual--phone-a.jpg"><img src="showcases/cube-qwen4-novisual--phone-a.jpg" width="390" alt="Qwen4's cube on a phone, visual check off"></a>

## 3D objects: Forma and Blender

Four objects, three runs each, by Qwen4-35B-A3B and Swift 1.5, with Forma, with Blender, and (Qwen4) with both
offered. Every model file is drawn the same way, front, side, top and three-quarter views, so they can be compared.
[The trial](BENCHMARK.md#forma-and-blender-0100).

**A coffee mug with a handle:**

<a href="showcases/forma-blender-mug.jpg"><img src="showcases/forma-blender-mug.jpg" width="100%" alt="A coffee mug with a handle, made 15 times: Qwen4 with Forma, with Blender and with both; Swift 1.5 with Forma and with Blender"></a>

**A chess rook with a notched crown:**

<a href="showcases/forma-blender-rook.jpg"><img src="showcases/forma-blender-rook.jpg" width="100%" alt="A chess rook with a notched crown, made 15 times: Qwen4 with Forma, with Blender and with both; Swift 1.5 with Forma and with Blender"></a>

**A square table with four legs:**

<a href="showcases/forma-blender-table.jpg"><img src="showcases/forma-blender-table.jpg" width="100%" alt="A square table with four legs, made 15 times: Qwen4 with Forma, with Blender and with both; Swift 1.5 with Forma and with Blender"></a>

**A desk lamp: a round base, a two-part arm, a cone shade:**

<a href="showcases/forma-blender-lamp.jpg"><img src="showcases/forma-blender-lamp.jpg" width="100%" alt="A desk lamp: a round base, a two-part arm, a cone shade, made 15 times: Qwen4 with Forma, with Blender and with both; Swift 1.5 with Forma and with Blender"></a>

## Built in Studio

**Lantern Isle**: an island built in Blender, running as a three.js page in Studio's Live tab, beside the agent's
summary:

<a href="screenshots/lantern-isle.png"><img src="screenshots/lantern-isle.png" width="100%" alt="Lantern Isle in Studio's Live tab"></a>

**A reading corner at dusk**, built in Blender one script per part, open beside the chat:

<a href="screenshots/reading-corner.png"><img src="screenshots/reading-corner.png" width="100%" alt="A reading corner at dusk built in Blender"></a>

**A 3D tomato timer** built in Blender, with the agent's Blender steps beside it:

<a href="screenshots/blender.png"><img src="screenshots/blender.png" width="100%" alt="The 3D tomato timer built in Blender"></a>

**A reading club's site, redesigned**: the header picture made with ComfyUI, and the agent's own review of its design:

<a href="screenshots/reading-club.png"><img src="screenshots/reading-club.png" width="100%" alt="A reading club's site redesigned"></a>

**A Greek spelling-practice app** in Studio's Live tab, beside the agent's report on its tests:

<a href="screenshots/spelling-app.png"><img src="screenshots/spelling-app.png" width="100%" alt="A Greek spelling-practice app"></a>

**A title picture** made by ComfyUI, open in Studio's image viewer:

<a href="screenshots/picture.png"><img src="screenshots/picture.png" width="100%" alt="A picture made by ComfyUI in Studio's image viewer"></a>

**An intro video** in Studio's timeline editor: the picture, the music, the narration and the chime:

<a href="screenshots/timeline.png"><img src="screenshots/timeline.png" width="100%" alt="The intro video in Studio's timeline editor"></a>

**The music bed** in Studio's wave editor:

<a href="screenshots/audio-editor.png"><img src="screenshots/audio-editor.png" width="100%" alt="The music bed in Studio's wave editor"></a>

## Studio itself

**An agent run**:

<a href="screenshots/agent-run.png"><img src="screenshots/agent-run.png" width="100%" alt="An agent run in Studio"></a>

**An edit waiting for approval**: the diff, with Choose parts, Open diff, Reject and Accept:

<a href="screenshots/approval.png"><img src="screenshots/approval.png" width="100%" alt="An edit waiting for approval"></a>

**The model dashboard**: GPU, VRAM, CPU, RAM, context and temperature gauges, and what is loaded on the graphics card:

<a href="screenshots/dashboard.png"><img src="screenshots/dashboard.png" width="100%" alt="The model dashboard"></a>

**The Media view**: every picture, sound and video in the project:

<a href="screenshots/media.png"><img src="screenshots/media.png" width="100%" alt="The Media view"></a>

**On a phone**: the agent's summary of a finished run, and a narrated line in the sound player:

<a href="screenshots/phone-chat.png"><img src="screenshots/phone-chat.png" width="390" alt="Studio on a phone: the agent's summary of a finished run"></a>
<a href="screenshots/phone-audio.png"><img src="screenshots/phone-audio.png" width="390" alt="Studio on a phone: the narrated line in the sound player"></a>

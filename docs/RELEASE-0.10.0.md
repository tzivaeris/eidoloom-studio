# Eidoloom Studio 0.10.0

The agent can now build 3D objects with Forma, a small modelling engine for agents, beside Blender. The project's
tests, which helper agents and Plan first run, now run walled off from this computer. Studio stops the programs it
started when it stops. Upgrading from 0.9.x is `git pull` and `./install.sh` again. The computer helper has not changed;
it is still 0.08.

## 3D objects with Forma

Tools & setup → **3D modelling (Forma)** installs [Forma](https://github.com/wrong-nebula/forma) 0.4.5: one 2.7 MB
program (GPL-3.0, run as a separate process), checked against its pinned sha256. Studio's own tool server `forma` gives
the agent two tools:

- `forma_spec`: the modelling language in brief, about 400 tokens.
- `forma_build`: runs a short script. The agent gets back each part's facts (size, volume, whether it is closed), the
  lint findings (floating pieces, parts that cut into each other) and a four-view picture to check its work. It can save
  the model as .glb, .stl, .obj, .3mf or .step, and the script as .forma, into the project.

Forma runs in a temporary folder, in a jail that holds only its own program, with no network. It writes only inside
the project, and a file it replaces goes to the project's trash.

**Measured against Blender** (`sandbox/forma_trial.py`): Qwen4-35B-A3B and Swift 1.5 built a mug, a chess rook, a table
and a desk lamp three times each, with Forma, with Blender, and (Qwen4) with both offered. That makes 60 runs, each in a
fresh folder, with skills off and the order turned round. Every run made its model. Forma read about half the tokens and
was somewhat faster. Blender gave fewer faulty results and more detailed rooks. Offered both, Qwen4 chose Forma for 10 of
12 objects, and that arm read the fewest tokens and had no faulty results. So Forma is a cheaper way to make single
objects, not a better one, and Blender stays the tool for scenes, materials, animation and rendering.
[BENCHMARK.md](BENCHMARK.md#forma-and-blender-0100) has the numbers, and the
[gallery](GALLERY.md#3d-objects-forma-and-blender) has all 60 models, drawn alike.

## The tests, walled off

When a helper agent or Plan first runs the project's tests, they run in a temporary copy of the project. With
bubblewrap installed, that copy now sees only what is allowed of this computer:

- the system's programs and libraries, and the few files of `/etc` that programs need;
- the program folders of your home folder (`~/.local/bin`, `~/.cargo/bin`, `~/.rustup/toolchains`, `~/.nvm/versions`
  and the like), read-only;
- the project's own `node_modules` or virtualenv, read-only;
- an empty home folder for caches, and an empty environment.

The tests have no network. They cannot see your other files, settings or caches, where credentials live, nor `/mnt`,
`/srv`, `/opt` or Studio's environment. Tests try to read cargo, npm, ssh, Maven and keyring credentials from inside and
must fail. In a sandboxed folder the copy runs in the folder's container. Where bubblewrap is missing or may not run
(AppArmor can stop it), the tests ask first, even with auto-run.

A git command that reaches another repository with `cd`, `pushd` or `git -C` no longer counts as looking when that
repository's own config names a program. Neither does one whose folder cannot be told, such as through a variable or a
`GIT_*` setting.

## Fixes

- **Programs Studio started are stopped with it.** A Studio stopped normally now stops the model servers it started.
  When the SDK closes a private Studio, it also stops the programs its tool servers needed, such as Blender. Before, a
  llama-server and a Blender of a closed private Studio ran on for hours, and the llama-server held the graphics card.
- **Pictures for a model on a stopped server.** A model on a server Studio starts is now known to see pictures while that
  server is down. Before, such a run got no pictures and asked the picture reader instead.
- **The picture reader answers.** It is asked without thinking. qwen3.5:9b had spent all its 900 tokens thinking and
  answered nothing.
- **Formulas and the editor loading together.** While KaTeX loaded, a piece of the editor loading at the same moment could
  fail with "define is not a function".
- **Stop keeps the queue.** On a loaded machine, a message queued for after a run could be sent even though you had pressed Stop. It now waits for you.
- **Goals through crashes.** A new test kills Studio twice in a row while four goals of two people, three of them in one
  shared folder, work or wait for the seat or the folder. All four finish, and none is left pending.

## Pictures

The README's diagrams open full size when tapped. The benchmark chart is redrawn to read on a phone, and a tall version
of the architecture diagram is in the gallery. The new [gallery](GALLERY.md) has every picture one to a row, large on a
phone: all the one-prompt showcases on desktop and phone, the Forma and Blender models, the work built in Studio, and
Studio itself.

## Tests

2267 backend checks and 718 browser checks pass on this release, with none skipped. The new checks cover:

- the Forma tool server: a model built, its facts and picture, saving only inside the project, a broken script;
- the tests jail: no network, no credentials of the home folder, no folders outside the allowlist, programs still run;
- git config of a repository reached by `cd` or `git -C`;
- a stopped vision server's models still seeing, and a Studio stopped normally stopping its model server;
- goals of two people through two kills in a row;
- a helper's tests asking first where bubblewrap cannot run.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

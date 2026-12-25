# Tests

This page is the one place for Eidoloom Studio's test counts. Other pages link here rather than repeat a number.

## The suites

| Suite | Run it with | What it covers |
| --- | --- | --- |
| Backend | `python3 tests/test_backend.py` | Studio's API end to end, against a private Studio and a fake model server (`mock_gateway.py`): accounts and rights, files, the agent's tools and every guard, approvals, the audit log, sandboxes (with a stand-in Docker), tool servers, media tools, the benchmark's scoring |
| Browser | `cd tests/browser && npm install && npx playwright install chromium && node run.mjs` | The web app in real Chromium against a private Studio and the same fake model server: the editor, chat, cards, terminals, settings, phones and tablets |
| Editors | `python3 tests/test_acp.py` | `eidoloom acp` with a small editor of the test's own over the Agent Client Protocol: questions before every change and command, rejections, Stop at awkward moments, Plan first, files and unsaved text, chats opened again, two windows on one folder, an editor or Studio killed, the editor's tool servers, a Studio that runs already, and the container where Docker and the image are there |
| Android | `python3 tests/test_android.py` | The Android hub, the agent's `android` tool and the `/api/android` routes against a fake adb and emulator (`tests/fake_android`): the emulator, a phone paired over Wireless debugging, installs that always ask on a phone, and looks and taps only at the run's own app; a sandboxed folder's own emulator through a fake Docker, with users kept apart; devices, turning and the GPS position |
| Isolation | `python3 tests/sandbox_isolation.py` | With real Docker, what a command can reach: a project's Sandbox container is started the way Studio starts it and tries to get out (see below), and the temporary copy that runs a `--dry-run` check is checked for what it does and does not protect |

`ONLY=test_sharing python3 tests/test_backend.py` runs one group after the shared setup.

## Counts

On a fully equipped machine (Ubuntu 24.04 with an English word list, Docker, LibreOffice and bubblewrap, ffmpeg with rubberband, Blender,
Xvfb, Node with Playwright, the computer helper built, and the Android SDK), on 2026-12-25 (release 0.16.0):

| Suite | Passed | Failed | Skipped |
| --- | --- | --- | --- |
| Backend | 2618 | 0 | none |
| Browser | 779 | 0 | none |
| Editors | 92 | 0 | none |
| Android | 129 | 0 | none |

## What the Sandbox keeps a command from

`tests/sandbox_isolation.py` checks these with real Docker (27 checks, all passing here on 2026-11-30):

- **Internet off**: commands run as the machine's user, never root, with no capabilities and no new privileges (sudo and su
  give nothing); only the project is mounted (at `/work`), plus a private home under Studio's data; other files of the
  machine, its `/tmp` and the system folders are out of reach; there is no Docker socket; only the container's own
  processes are visible; process and memory limits are set; the only network interface is loopback, so no internet, no
  DNS, and neither the machine nor the LAN can be reached.
- **Internet on**: the internet and DNS work; the machine's own services (at its LAN address and through the bridge) and
  the LAN cannot be reached, and containers on the bridge cannot reach each other. This part needs
  `sudo bash sandbox/firewall.sh apply` (and `install-boot` to keep it after a reboot): without it, those checks fail.
- **The `--dry-run` copy is not a sandbox**: a change by a relative path lands in the copy, but a command that writes
  outside the folder, or into the project by its full path, changes the real files, and the network, databases and
  services are reached as usual. The test checks both, so this stays documented rather than assumed.

Not covered: the Sandbox off (commands then run on the host as the user, with no isolation at all), the "install" network
mode, filling the disk through the mounted folder, and flaws in Docker or the kernel themselves. The CI does not run this
suite, since it needs the 3 GB sandbox image.

## What is skipped, and why

A part that needs something the machine lacks is **skipped, never counted as a pass**. Each suite's last lines say
`N passed, 0 failed, K parts skipped here` and name every skipped part with the reason, and
`STUDIO_TEST_REPORT=report.json` writes the same as JSON. The parts that can be skipped:

| Part | Needs |
| --- | --- |
| Office documents in the editor (backend), Word, Page view and PDF pages (browser) | LibreOffice and bubblewrap |
| Folders on a person's computer (both) | the helper built (`tools/helper/build.sh`) |
| `view_page` phone and form steps (backend) | Node and Playwright (`tests/browser`: `npm install`) |
| A program on an invisible screen (backend; only its error message is checked) | Xvfb |
| `.blend` export (backend) | Blender |
| A foreign word in a finish summary (backend) | an English word list (`wamerican`, `/usr/share/dict/words`) |

ffmpeg is required: without it the sound and video checks fail rather than skip.

## On GitHub

The `Tests` workflow runs both suites on every push and pull request. GitHub's runners lack LibreOffice, Blender, Xvfb
and the helper build, so their counts are lower; each run's summary page lists the parts it skipped, and the README's
badges read `N passing · K parts skipped`. A green badge therefore means every check that ran passed, not that every
part was tested; the counts above are the full ones.

The tests use a fake model server and fake tools, so they check Studio's behaviour, not a model's. How real models do
with Studio is measured separately by the benchmark (`docs/BENCHMARK.md`).

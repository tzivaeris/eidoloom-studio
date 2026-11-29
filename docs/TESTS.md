# Tests

This page is the one place for Eidoloom Studio's test counts. Other pages link here rather than repeat a number.

## The two suites

| Suite | Run it with | What it covers |
| --- | --- | --- |
| Backend | `python3 tests/test_backend.py` | Studio's API end to end, against a private Studio and a fake model server (`mock_gateway.py`): accounts and rights, files, the agent's tools and every guard, approvals, the audit log, sandboxes (with a stand-in Docker), tool servers, media tools, the benchmark's scoring |
| Browser | `cd tests/browser && npm install && npx playwright install chromium && node run.mjs` | The web app in real Chromium against a private Studio and the same fake model server: the editor, chat, cards, terminals, settings, phones and tablets |

`ONLY=test_sharing python3 tests/test_backend.py` runs one group after the shared setup.

## Counts

On a fully equipped machine (Ubuntu 24.04 with an English word list, Docker, LibreOffice and bubblewrap, ffmpeg with rubberband, Blender,
Xvfb, Node with Playwright, and the computer helper built), on 2026-11-29:

| Suite | Passed | Failed | Skipped |
| --- | --- | --- | --- |
| Backend | 1934 | 0 | none |
| Browser | 707 | 0 | none |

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

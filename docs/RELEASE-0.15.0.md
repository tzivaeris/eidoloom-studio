# Eidoloom Studio 0.15.0

This release is about working the way other coding agents do, with a yes where it matters:

- **Auto-run in a box:** commands that stay inside the project run without asking, behind a wall.
- **GitHub pull requests:** the agent opens, updates, reviews and answers them, and everything it sends asks first.
- **Inside your editor:** `eidoloom acp` brings the agent to Zed and the JetBrains IDEs.
- **Your own commands and automations:** a text sent with `/name`, and commands of yours that run by themselves.
- **Evidence before the end:** the agent is no longer taken at its word that the work is done.

Each was tried with three local models before it went out (below). To upgrade from 0.14.0, run `git pull` and then
`./install.sh` again. Studio's folder in a project gets its new name, `.eidoloom-data`, the first time the project is
opened; nothing needs doing. The computer helper has not changed; it is still 0.08.

## Auto-run in a box

Until now there were two choices: a card before every command, or Auto-run for all of them. The arrow beside Auto-run
now offers a third. Commands that stay inside the project (tests, builds, the project's own programs) run without
asking, because a wall holds them: bubblewrap on this machine, where only the project can be written, its Git history
cannot, and there is no internet; or the folder's container when the Sandbox is on.

- **What still asks:** deleting, moving or copying over files, Git commits, installs, the internet, and servers left
  running. The card says why, and a command the box stopped is offered to run outside it.
- **What a script changes can be put back.** Files it deletes, replaces or writes into are kept as they were, and the
  chat offers **Put back**, also when Studio itself was stopped in the middle of the command.
- **How often it asks:** over 17,787 commands agents ran on our machine, the rules let 88% run without asking on the
  machine and 97% in a container.

Also `eidoloom run --box`, the SDK's `send(auto_box=)` and a mode in editors. It is off unless you choose it.

## GitHub pull requests

Save a GitHub token in Account & settings → GitHub. In a folder cloned from GitHub the agent can then open a pull
request from its work, update it, review one, comment, answer a note on a line, or read the comments and failed checks
to fix them.

- **Everything sent asks first**, even with every auto mode on: the exact text, branch, commits and files. The card
  warns about commits that seem to hold a key or a file such as `.env`, and an update names the lines of the
  description that would go.
- **The token stays with Studio.** The agent, its commands and the project's Git hooks never see it. A branch is never
  forced, and there is no merging, approving or closing.

## Inside your editor

`eidoloom acp` speaks the Agent Client Protocol, which Zed and the JetBrains IDEs speak; `eidoloom acp --setup` prints
what to add to their settings. Each project folder gets a private Studio whose chats are kept. Changes show as diffs,
plans as plans, and every card becomes the editor's own question. What must ask (a push, a publish, tests made to check
less) asks in every mode and never offers "always". Tried in Zed 1.33 and PyCharm 2026.3.2.

## Your own commands and automations

- **Commands:** write a text once and send it with `/name`. A project can bring its own as Markdown files in
  `.eidoloom/commands`; their text is shown before the first use and again when it changes.
- **Automations:** a command of yours that runs after the agent changes a file, before each of its commands, before it
  ends, when the work is over, or while it waits for you. They run in the box unless you choose otherwise, and they
  belong to your account: a project cannot bring one.

## Evidence before the end

Before a run that changed files ends, Studio runs the project's tests and sends the agent what failed. An edit that
makes tests from before the run check less always asks, even with Auto-apply. A plan can say what will show the task
is done, and the agent is asked for that evidence before it ends.

## Fewer moves

On a coding benchmark Eidoloom passed as often as another harness on the same local model, but took about twice as
long. Three changes cut the moves it makes: one checking round less for a single request
with many rules, a note to stop checking its own checks, and the lean tool set by default for `eidoloom run`.

## Tried with real models

Each new part was tried with three local models: a 27B dense model, a 35B mixture-of-experts model and a larger one
through Strata.

| Trial | What was asked | Result |
| --- | --- | --- |
| Pull requests, on the real GitHub | answer a review note: fix the code, add a test, update the pull request, reply under the note | all three did it in 2-3 minutes |
| The box | fix a bug, run the tests, delete an unused file, and in a second round commit | test runs went without a card; only the Git commands asked |
| An editor, in Ask mode | fix a bug and run the tests, asked in Greek | every edit asked with its diff, every command asked, the answer came in Greek |

What the trials found is fixed in this release: two models rewrote a pull request's description and lost a line of it,
so the card now names such lines; one pushed with its own `git push` and answered a review note with a comment instead
of a reply, so the card of such a push says it would use this machine's own Git logins, and the tool's description says
how a note is answered.

## Security

Studio's own environment could be read inside its bubblewrap jails (the test copy, the Office viewer and Forma) through
`/proc/1/environ`. They now start with an empty one. The jails have no network.

## Tests

On the test machine (Ubuntu 24.04, AMD Ryzen 9 5950X, 62 GB of memory, Radeon RX 7900 XTX, with every optional tool
installed): 2561 backend, 779 browser, 92 editor and 129 Android checks, none failed and none skipped. See `docs/TESTS.md`.

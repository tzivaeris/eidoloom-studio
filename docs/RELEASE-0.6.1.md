# Eidoloom Studio 0.6.1

A safety fix for 0.6.0's goals that carry on after a restart: a command that had already run before Studio stopped
could run a second time. Upgrading from 0.6.0 is `git pull` and `./install.sh` again; nothing else changes.

## Fixed

- **What ran before a stop.** A chat is saved once every tool call of a reply has run, so when Studio stopped in the
  middle of a reply (a crash, a restart, a power cut), the chat did not show the calls that had already run. A goal
  carried on after the restart knew nothing of a `git push` that had gone through, and could push, deploy or send
  again. Studio now notes each call as it starts and ends, on disk before the call runs. After a restart:
  - the chat shows what ran since it was last saved (finished, or cut off while it ran) and what is still running,
    with its process number and port;
  - the agent is told the same, and asked to check whether a command already took effect before running it again;
  - a command from that list asks you before it runs again, even with auto-run on. This covers commands no other check
    recognises, such as a script that appends to a file or sends a message.

  A chat whose run was cut off without a goal gets the same note, for when you press Continue.

## Documentation

- The guide and SECURITY.md ("Checks that are reminders, not walls") now say what the command checks are. The
  commands that ask even with auto-run on (push, publish, deploy, ssh, `sudo` and the like) and the `--dry-run` copy
  are recognised by how the command is written, so a script that does the same inside itself is not. They are a second
  look, not a security boundary: the Sandbox, with its internet off for what must stay local, and the rights of the
  account Studio runs as are.

## Tests

2107 backend checks and 713 browser checks pass on this release. The new test kills Studio with SIGKILL in the middle
of a reply of five calls (a file written, a line appended, a real `git push`, a server, a long `sleep`), starts it
again, and checks the note, the card and that nothing ran twice.

The full list is in [CHANGELOG.md](../CHANGELOG.md).

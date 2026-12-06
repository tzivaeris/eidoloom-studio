# Eidoloom Studio 0.9.1

A fix release after a code review of 0.9.0. Several commands that Studio took as "only looking" could write a file or
run a program. A goal could also be left stuck after a restart when several people share one Studio. Both are fixed.
Upgrading from 0.9.0 is `git pull` and `./install.sh` again. The computer helper has not changed; it is still 0.08.

## Commands that only read, checked harder

Helper agents, Plan first and a few safety checks let a command through without asking when it only looks. The review
found ways around that. Each one was tried in a scratch repository, and each one did write or run:

- `git grep -O<program>` runs the program it is given, in any repository.
- `xxd IN OUT` writes a file, and `xxd -r` turns a dump back into one.
- `sort --compress-program=<program>` runs a program.
- In a repository whose own `.git/config` names a program (`core.fsmonitor`, `diff.external`, a textconv driver), a
  plain `git status` or `git diff` runs it.

None of these counts as looking any more. Nor do `tree -R`, `file -C`, `date -s`, or git's `--exec-path`,
`--git-dir`, `--work-tree`, `--ext-diff` and `--textconv`. A git command in a repository whose config names a program,
or includes another config file, asks like any other command.

The project's tests run the project's code, so for helper agents and Plan first they now run in a temporary copy of the
project. They can no longer change its files.

Not covered: a command that only looks can still read any file your account can read. Your own global git config is
trusted.

## Goals of several people after a stop

When Studio restarts, it carries on the goals a stop cut off. A goal whose owner did not have the agent's seat, or whose
folder was busy, was tried once and then dropped. It stayed "active" with nothing working until someone sent Continue.
Now such a goal waits its turn. Its owner joins the line like anyone asking for the agent, and the goal is tried again
every 10 seconds (`goal_resume_retry_s`). It stops waiting when it starts, when its chat works again, or when the goal
is no longer active. A test with two people and one seat failed before the fix and passes now.

A scheduled task or carried-on goal that took the seat and then found its folder busy now gives the seat back instead of
holding it idle.

## The command line on this computer

`eidoloom run` now says on standard error, before the run, that commands run on this computer, as your account, without
asking. With `--yes` it adds that pushes, publishes and deploys get a yes as well. The new `--sandbox` runs them in the
folder's container instead, and `--internet off|install|on` sets that container's network. The SDK gains `sandbox()`
and `folder()`.

## Language servers and hostile projects

pyright and typescript-language-server were tried with a project made to run code in them: modules named like the
standard library, a virtualenv whose Python leaves a mark, named in `pyproject.toml`, and a `tsconfig` plugin in its
`node_modules`. Neither server ran any of it, and a test now keeps it so. The guide and Tools & setup say what the
servers read, and that for a project you do not trust the Sandbox should stay on.

## Tests

2249 backend checks and 718 browser checks pass on this release, with none skipped. The new checks cover:

- two people's goals after a stop, with one seat;
- each option above that writes or runs, and git config that names a program;
- a helper's tests running in a copy, against a hostile `.git/config`;
- the command line's warnings and `--sandbox`;
- the language servers with a hostile project.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

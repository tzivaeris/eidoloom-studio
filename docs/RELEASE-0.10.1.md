# Eidoloom Studio 0.10.1

A fix release. Its main fix is for anyone running Studio as a systemd service on Ubuntu 23.10 or newer (24.04 included).
On those systems bubblewrap could not start, so Forma, the tests jail and the Office viewer did not work. Upgrading from
0.10.0 is `git pull` and `./install.sh` again. The computer helper has not changed; it is still 0.08.

## bubblewrap under Studio's service

Ubuntu 23.10 and newer set `kernel.apparmor_restrict_unprivileged_userns=1`. A program then needs an AppArmor profile to
make user namespaces, and bubblewrap has none. A desktop terminal's own profile allows them, so bubblewrap worked when
Studio was started from a terminal. It failed in Studio's systemd service, which `install.sh` sets up, with "setting up
uid map: Permission denied". With that error:

- Forma refused every call.
- The project's tests, run for helper agents and Plan first, were not walled off and asked first.
- The Office and PDF viewer could not convert documents.

The night benchmark found it: every run in the trial's Forma arm had built its model in Blender instead, without saying
so.

Tools & setup now tries bubblewrap from Studio's own process. Where AppArmor stops it, the root script of
**3D modelling (Forma)** adds the profile `studio-bwrap`, the same pattern Ubuntu ships for flatpak. The profile lets
bubblewrap make namespaces, and what runs inside still gets only what Studio's jails bind. To add it by hand:

```bash
printf 'abi <abi/4.0>,\ninclude <tunables/global>\n\nprofile studio-bwrap /usr/bin/bwrap flags=(unconfined) {\n  userns,\n  include if exists <local/studio-bwrap>\n}\n' | sudo tee /etc/apparmor.d/studio-bwrap && sudo apparmor_parser -r /etc/apparmor.d/studio-bwrap
```

Then restart Studio (`systemctl --user restart strata-studio`), since it checks bubblewrap once. Forma's refusal now
says why it refused and where the fix is.

## Safer by default

- **Forma only in its jail.** Where bubblewrap cannot run, Forma refuses to run rather than running unwalled. An admin
  can allow it anyway with `FORMA_ALLOW_UNJAILED=1` in the forma server's settings, and each result then says it ran
  without the jail.
- **Less of /etc in the tests jail.** The tests no longer see two files:
  - `/etc/environment`, which holds system-wide variables, where some machines keep tokens or proxy passwords;
  - `/etc/machine-id`, a stable id of the machine.
- **No programs left behind by a killed Studio.** Studio records the programs its tool servers need, such as Blender and
  its invisible screen, by pid and start time. After a SIGKILL or a power cut, the next Studio takes them back, so
  Blender keeps its scene, and Stop or a normal stop still ends it. A private Studio of the SDK stops them at once.
  Tested by killing Studio while such a program runs. A program in Forma's jail ends with the process that started it.

## Forma on exact parts

A harder trial, `sandbox/forma_trial.py --set hard`, built six objects:

- four exact parts: a flange, an M10 nut, a spur gear and an L bracket;
- two assemblies: a toy car and a desk fan.

Forma checked each saved file for its size, holes, whether it is closed, and its separate pieces.

The results:

- **Qwen4-35B-A3B:** 11 of 12 with Forma (median 50 s, 30K tokens read) and 12 of 12 with Blender (116 s, 193K).
- **Swift 1.5:** 5 of 6 with each tool (Forma 84 s and 64K, Blender 213 s and 282K).
- **Offered both:** Qwen4 took Forma for 5 of 6 objects.

On exact parts, Forma was as accurate as Blender, 2 to 3 times faster, and read about a quarter of the tokens. Blender
still gave more detail. [BENCHMARK.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/docs/BENCHMARK.md#exact-parts-and-assemblies-2026-12-07) has the table.

## Tests

2277 backend checks and 718 browser checks pass on this release, with none skipped. The page's files have not changed
since 0.10.0. The new checks cover:

- the tests jail without `/etc/environment` and `/etc/machine-id`;
- Forma refusing without its jail, and its message when AppArmor stops bubblewrap;
- Tools & setup's root script with the AppArmor profile;
- programs taken back after Studio is killed.

The full list is in [CHANGELOG.md](https://github.com/tzivaeris/eidoloom-studio/blob/main/CHANGELOG.md).

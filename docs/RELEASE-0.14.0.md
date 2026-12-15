# Eidoloom Studio 0.14.0

This release is about Android, and both parts were tried with a real model before they went out:

- **Android in the Sandbox:** every folder with the Sandbox on, any user's, can have an emulator of its own.
- **Devices, turning and GPS:** the emulator can be a phone, a small phone, a tablet or a foldable, its screen turns,
  and its GPS position can be set or moved along a route.

To upgrade from 0.13.0, run `git pull` and then `./install.sh` again. The computer helper has not changed; it is still
0.08.

## Android in the Sandbox

In 0.13.0 only an admin's folder with the Sandbox off had the emulator, because an app in it could reach the machine's
own services. Now a sandboxed folder can have its own:

- **One switch.** Sandbox settings → **Android apps** puts the folder on the `strata-sandbox:android` image. The Android
  button and tab then work in that folder, and the agent's `android` tool is offered there to a model that can see.
- **Nothing downloaded.** The image is built the first time from what Tools & setup → Android apps installed: the JDK,
  the SDK, Gradle and Gradle's dependency cache. It takes several minutes and about 10 GB beside the universal image.
  Gradle finds the usual dependencies already there, so apps build with the folder's internet off.
- **Kept in the folder's container.** The emulator runs inside the folder's own container, and only that container gets
  `/dev/kvm`. There, 10.0.2.2 is the container, not the machine, and the internet is whatever the folder's sandbox
  settings allow.
- **Limits.** At most two sandboxed emulators run at once (config `android_sandbox_max`), each stops after 30 minutes
  unused, and phones stay with admins' folders with the Sandbox off. In a shared folder the Android routes need the
  agent right.
- **After a restart.** An emulator left running in a container when Studio restarted is stopped before a new one
  starts; before, the new one refused to start on the same device.

Tried on a real model, in a sandboxed folder with the internet off: it built a chess app with Gradle, installed it,
played e2-e4 by tapping and read the board back, in 2.4 minutes.

## Devices, turning and GPS

- **Devices.** The tab's device list offers a Pixel 7, a small phone, a Pixel Tablet and a Pixel Fold. Each is its own
  emulator device with its own apps, made the first time it is chosen from the installed Android 16 image, so the
  emulator restarts (about half a minute) and the app must be installed again. **Tablet screen** instead shows the same
  device at a tablet's size and density at once (`wm size`), which is enough to see whether a layout adapts.
- **Turning.** A key under the device switches portrait and landscape, with automatic rotation off so it stays. An app
  that fixes its orientation, such as a phone's home screen, does not turn, and the agent is told so rather than
  shown an unchanged screen as turned.
- **GPS.** The pin opens a window with a list of places, or takes latitude, longitude. The agent can also move the
  position along a route of points or a GPX file of the project, at a speed it chooses (5 km/h walking by default),
  one step a second. This is for the emulator only: a phone of yours keeps its own position and device.
- **For the agent.** The `android` tool has `device` (`profile`, or `size` and `density`, or `reset_size`), `rotate`
  (`portrait`, `landscape`, `turn`) and `location` (`lat` and `lon`, or `route`, or `gpx`, with `speed_kmh`).
- **The drawn device follows.** The device drawn around the screen takes the chosen device's shape at once, also
  before the emulator sends a frame.

Tried on a real model with the chess app, without changing its code, in 4.9 minutes. It turned the screen and found the
app locked to portrait (in the manifest), with the position kept. It set the position to Thessaloniki and found no
crash. On the tablet it installed the app again and reported that the board filled only half the screen and that the
status line and the New game button were cut off below it: Android 16 ignores an app's orientation lock on large
screens.

## Checked before release

A review of the code before release found two places where a bad value was not caught early enough. Both are fixed:

- **A screen size with a bad density** changed the size before the density was refused. Now every value is checked
  before anything changes on the device.
- **A route's speed** such as "fast", NaN or infinity raised an unexpected error. Now it is refused as a bad request,
  like a point that is not a pair, a NaN latitude or a route of more than 5000 points.

Users are kept apart. A second user is refused, by every route, another user's emulator (its status, screen, input,
power and settings), an admin's folder and the machine's own emulator. With real Docker, the emulator, adb and Gradle
in a folder's container listen only on that container's own 127.0.0.1, so no other container reaches them.

## Tests

On this machine, everything installed: 2400 backend, 754 browser and 114 Android checks, none failed and none skipped.
See `docs/TESTS.md`. The Android checks use a fake adb, emulator and Docker. The real emulator in a sandboxed folder
was checked by the trials above.

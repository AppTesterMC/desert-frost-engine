# Patches to ScummVM

Changes to ScummVM outside `engines/dune/`. `build_dune_scummvm_ios.sh` applies
each `*.patch` once to the staged source tree (`-p1`, marker file
`.applied-<name>` in the tree). Keep them small, explain the reason in the
patch's own comments, and offer them upstream when they are generally useful.

| Patch | Why |
| --- | --- |
| `0001-ios7-audio-session-playback.patch` | iOS: ask for the Playback audio session so the ring/silent switch does not mute the game (the default SoloAmbient session is muted by it, which looked like "the build lost its audio"), and retry `AudioQueueStart`, whose single transient failure used to silence the whole session. |
| `0002-ios7-dune-touch-mode.patch` | iOS: read `touch_mode_2d_games` again when the game's picture is set up and when it changes while the game runs. The app read it only at its start, in the launcher, so the engine's request for "a tap clicks under the finger" came too late: on a fresh install the first taps went to an unseen pointer. `<default>` in the game's options now removes the key instead of storing `touchpad`. |
| `0003-android-dune-touch-mode.patch` | Android: the same as 0002. The app read `touch_mode_2d_games` before the engine could ask for "a tap clicks under the finger" (Android's word is `mouse`); it now reads it again when the game's picture is set up and when it changes while the game runs. Compiled against stand-ins for the Android headers only; not yet run on a device. |

The repository does not yet have an Android build script that applies patch
0003. When preparing a matching, clean ScummVM source checkout for Android,
check and apply it explicitly from that checkout:

```sh
git apply --check /path/to/desert-frost-engine/scripts/patches/0003-android-dune-touch-mode.patch
git apply /path/to/desert-frost-engine/scripts/patches/0003-android-dune-touch-mode.patch
```

The Android change has not been tested on a device.

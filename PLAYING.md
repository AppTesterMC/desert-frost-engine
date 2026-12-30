# Playing your own copy of *Dune*

For people who own Cryo's *Dune* (1992) and want to play it on a device it was
never made for. To build the program yourself, see [BUILDING.md](BUILDING.md).

**This app contains no game.** It plays the files of the copy you bought. We
cannot send you those files or tell you where to download them. If you don't
have a copy yet, look for a second-hand one with its disks or its disc.

This is still a development version. Our automatic runs reach the ending of both
PC editions, but nobody has yet reported playing one through by hand. Keep more
than one save.

## 1. Find the files on your copy

You need one of these editions, in English:

| Your copy | Files to copy | How far it is |
| --- | --- | --- |
| **PC, compact disc** | `DUNE.DAT` (about 398 MB) and `DNCDPRG.EXE` | the story to its end, with voices |
| **PC, floppy disks** | the **whole folder** the game was installed to, with `DUNES.HSQ` and `DUNEPRG.EXE` in it | the story to its end; this edition has no voices |
| **Amiga**, three disks | the folder made from your disk images: [how](BUILDING.md#game-data) | playable, but without the opening and the sound effects |
| **Sega CD** (USA) | the folder with the disc's image (`.bin` and `.cue`) | rooms, talks and the map only; it cannot be finished yet |

- **CD:** search the disc, or the folder the game was installed to, for the two
  names. Both files must end up in the same folder.
- **Floppy disks:** install the game first, on an old PC or in DOSBox, then take
  the installed folder.
- **Don't leave out the `.EXE` file**, even on a phone or a Mac. Nothing runs it,
  but the places, the people and the story are stored inside.
- Copy the files; don't move them. Your original stays as it is.

## 2. iPhone and iPad

1. **Install the app** from the `.ipa` file on the
   [releases page](https://github.com/AppTesterMC/desert-frost-engine/releases).
   It is not in the App Store: it has to be signed for your device with an
   installer of your choice.
2. **Open the app once** and close it. This makes its folder.
3. **Copy your game folder to the device**, for example with AirDrop. If it
   arrives as a `.zip`, tap it once in the **Files** app to unpack it.
4. In **Files**, move the folder to **On My iPhone** (or **On My iPad**), into
   the app's folder.
5. In the app, tap **Add Game…**, tap your folder once, then tap **Choose**.
   The app recognises the edition. Tap **OK**.
6. Tap the game in the list, then **Start**. Turn the device on its side.

| To do this | Do this |
| --- | --- |
| Choose or answer | tap it |
| Skip the opening | tap twice with **two fingers** |
| Open ScummVM's own menu (volume, return to the list) | drag **two fingers down** |
| Save, load or leave the game | tap the mirror in Paul's room, or the globe |

Tested on an iPhone 14 Pro with iOS 16.4. Not yet tested on an iPad.

## 3. Mac

1. Download the Mac `.zip` from the
   [releases page](https://github.com/AppTesterMC/desert-frost-engine/releases)
   and unpack it. Its page says which Macs and which macOS version it needs.
2. Open the app. If macOS refuses because the maker is unknown, allow it in
   **System Settings → Privacy & Security**.
3. Click **Add Game…**, open the folder with your files, click **Choose**, then
   **OK** and **Start**. **Escape** skips the opening.

## 4. Windows, Linux and Android

There is no ready download yet. Windows and Linux users can
[build it](BUILDING.md). The Android version has not been tried on a real
device. The ordinary ScummVM app from a store does not include this engine.

## 5. Where the story can go

> [!WARNING]
> **Spoiler alert!** The map behind this link gives away the whole story and its
> endings. If you haven't finished the game, play it first.

[Map of the routes through the game (⚠️ full spoilers)](doc/dune-story-map.svg):
the steps, the shortcuts, the endings and the ways to lose on the PC editions.
[Read the story map as text](doc/dune-story-map.md).

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "ScummVM could not find any game in the specified directory!" | You chose the wrong folder: choose the one that has `DUNE.DAT` or `DUNES.HSQ` directly in it. If it is right, your copy may be another edition or language: please [tell us](https://github.com/AppTesterMC/desert-frost-engine/issues). |
| "`DUNEPRG.EXE` (or `DNCDPRG.EXE`) is missing or is another version" | Copy that file from your original into the same folder. |
| The opening plays, then the game is empty | An older version of the app, with the same missing file. |
| A tap lands somewhere else on the screen | **Game Options → Backend**: choose "Direct mouse" for 2D games. |
| The people speak but there is no text (CD) | That is how the English CD starts. Turn the text on in **Mixer Panel**, in the game. |

When you report a problem, say which edition and which device you have, and what
you did last. The app writes a log, `dune-ios.log`, in its **Savegames** folder;
please attach it. **Never attach the game's own files.**

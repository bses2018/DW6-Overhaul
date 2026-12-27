# DW6 Overhaul launcher

One window for everything around the overhaul: play, your games, content, saves with the save editor, and help with the log and uninstall.
It is a program of its own (64-bit, `DW6Launcher.exe`). No source file is compiled into both this and the overhaul's DLL.

## Licence and origin

This folder is under the **GNU General Public License, version 2 or later** (`LICENSE`), unlike the rest of the
project, which is MIT.

Copyright (C) 2026 DW6 Overhaul for what was made here; what comes from the launchers named below stays the copyright of
their authors. It comes without any warranty; you may pass it on and change it under the terms of that licence.

- Window, frame, command line, screenshot mode and page layout are adapted from the launcher of the author's
  Dynasty Warriors 8 port (`dw8_launcher.cpp`, GPL-2.0-or-later).
- That one is modelled on the launcher of OCTR-NitroFueled-PC by Ryu7w7
  (<https://github.com/Ryu7w7/OCTR-NitroFueled-PC>, `launcher/windows/launcher.cpp`, GPL-2.0-or-later).
- [Dear ImGui](https://github.com/ocornut/imgui) is MIT. It is downloaded when building from the repository; the
  release has the files that are used in `launcher/imgui/`, unchanged, and is built from them.

Changed for this project (December 2026): the look is that of Dynasty Warriors 6, adapted from this project's
in-game menu (`src/gfx/menu_draw.cpp`, MIT, same author) and extended (`src/look.cpp`);
the pages, the saves, the ini writer and the catalogue are new; installing goes through `tools/manager`.

## Pictures and fonts

Nothing in here comes from a game. The banner, seals and covers are drawn by the program. Icons of games are read from
the player's own files while the launcher runs. The fonts are the ones of Windows; without them Varela Round is used
(`tools/fonts`, SIL Open Font License).

## Build

```
cmake -S launcher -B <build folder> -A x64
cmake --build <build folder> --config Release
```

How it works, its files and its command line: `docs/launcher.md`.

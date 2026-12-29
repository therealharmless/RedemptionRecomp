# RedemptionRecomp

Boot test for translating the Xbox 360 release of Red Dead Redemption with ReXGlue 0.16.1. The goal is to check that the game executable translates to C++, builds, and starts on a PC. This is a boot test, not a playable port.

The TU9 test reaches the main menu, plays the intro, and runs in town. See `boot-test/RESULTS.md` for the full results and `boot-test/INPUTS.md` for input records.

## Game files are not included

This repository contains source code, project files, and documentation only. It does not include the disc dump, extracted game files, title updates, generated C++, build output, or logs. You must supply your own legally obtained Xbox 360 disc and title update.

Prepare these files before building:

- Put the extracted base game files in `boot-test/assets/`, with `default.xex` at its root.
- For TU9 (Title ID `5454082B`, Media ID `2AAB34E2`), copy `default.xexp` from `tu00000001_00000000` to `boot-test/assets/default.xexp`.
- Create `boot-test/title-update/tu9-altpatch/` with:
  - `default.xexp` from the `2AAB34E2` package.
  - `dlcpatch0_xenon.rpf` from the `2AAB34E2` package.
  - `patch0_xenon.rpf` from the sister `2EA6AF6D` TU9 package.

The `patch0_xenon.rpf` in the published `2AAB34E2` package is defective. See `boot-test/RESULTS.md` and `boot-test/INPUTS.md` for details. If you do not use TU9, omit `assets/default.xexp` and the `--title.update_root` option.

## Requirements

- Windows x64 PC with a Direct3D 12 GPU.
- Visual Studio 2026 C++ build tools with the Windows SDK.
- CMake 3.25 or newer, Ninja Multi-Config, Clang 22 or newer (tested with Clang 23.1.7), and Git.
- ReXGlue SDK 0.16.1.

`tools/README.md` records the tested portable tool layout. The large tool downloads are not in the repository. The helper scripts in `tools/` expect Clang in `tools/llvm`, Ninja in `tools/ninja`, and the SDK in `tools/rexglue-sdk/win-amd64`.

## Build

From the repository root, load the tool path, translate the executable, configure, and build:

```bash
source tools/env.sh
cd boot-test
rexglue codegen
cmake --preset win-amd64
cmake --build --preset win-amd64-debug -j 6
```

On PowerShell, use `. .\tools\env.ps1` instead of `source tools/env.sh`. On Command Prompt, use `call tools\env.cmd`.

## Run

From `boot-test/`:

```bash
out/build/win-amd64/Debug/RedemptionRecomp.exe \
  --title.game_root=assets \
  --runtime.title_memory_mb=0 \
  --title.update_root=title-update/tu9-altpatch \
  --hid.mnk_mode=true
```

`--runtime.title_memory_mb=0` removes the default 480 MiB title memory cap. `--hid.mnk_mode=true` makes the keyboard act as an Xbox controller. Remove `--title.update_root=title-update/tu9-altpatch` when running without TU9.

# RedemptionRecomp

Boot test for translating the Xbox 360 release of Red Dead Redemption with ReXGlue 0.16.1. The goal is to check that the game executable translates to C++, builds, and starts on a PC. This is a boot test, not a playable port.

The TU9 test reaches the main menu, plays the intro, and runs in town. See `boot-test/RESULTS.md` for the full results and `boot-test/INPUTS.md` for input records. The project is under the BSD 3-Clause License; see `LICENSE` and `PROVENANCE.md` for scope and clean-room notes.

## Game files are not included

This repository contains source code, project files, and documentation only. It does not include the disc dump, extracted game files, title updates, generated C++, build output, or logs. You must supply your own legally obtained Xbox 360 disc and title update.

Prepare these files before building:

- Put the extracted base game files in `boot-test/assets/`, with `default.xex` at its root.
- For TU9 (Title ID `5454082B`, Media ID `2AAB34E2`), copy `default.xexp` from `tu00000001_00000000` to `boot-test/assets/default.xexp`.
- Create `boot-test/title-update/tu9-altpatch/` with:
  - `default.xexp` from the `2AAB34E2` package.
  - `dlcpatch0_xenon.rpf` from the `2AAB34E2` package.
  - `patch0_xenon.rpf` from the sister `2EA6AF6D` TU9 package.

The `patch0_xenon.rpf` in the published `2AAB34E2` package is defective. See `boot-test/RESULTS.md` and `boot-test/INPUTS.md` for details. If you do not use TU9, omit `assets/default.xexp` and the `--title.update_root` option; ReXGlue also requires generated code from that unpatched executable. `tools/build_base_test.ps1` builds a separate base-test executable under the ignored `boot-test/logs/base-project` folder so the main TU9 build stays intact.

## Requirements

- Windows x64 PC with a Direct3D 12 GPU.
- Visual Studio 2026 C++ build tools with the Windows SDK.
- CMake 3.25 or newer, Ninja Multi-Config, Clang 22 or newer (tested with Clang 23.1.7), and Git.
- ReXGlue SDK 0.16.1.
- Python 3.10 or newer for the optional `tools/prepare_tu9.py` and `tools/make_report.py` helpers.

`tools/README.md` records the tested portable tool layout. The large tool downloads are not in the repository. The helper scripts in `tools/` expect Clang in `tools/llvm`, Ninja in `tools/ninja`, and the SDK in `tools/rexglue-sdk/win-amd64`. To download and verify the pinned tools on a clean machine:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_tools.ps1
```

Use `-VerifyOnly` to check an existing tool folder. The script checks each download against the pinned SHA-256 values.

## Prepare TU9 files

After putting the two TU9 packages in `boot-test/title-update/tu00000001_00000000` and `boot-test/title-update/tu00000005_00000000`, run from the repository root:

```bash
python tools/prepare_tu9.py
```

The helper verifies both package hashes, checks the 365-block match between the defective main `patch0_xenon.rpf` tail and the sister package, writes `boot-test/title-update/tu9` and `boot-test/title-update/tu9-altpatch`, and copies `default.xexp` into `boot-test/assets/`. Add `--check-only` to verify without writing files. The manual steps above remain valid.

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

`--runtime.title_memory_mb=0` removes the default 480 MiB title memory cap. `--hid.mnk_mode=true` makes the keyboard act as an Xbox controller. Hold keys for about 0.5 to 0.7 seconds: `Return` is Start, `Space` is A, and `Backspace` is B. Remove `--title.update_root=title-update/tu9-altpatch` when running without TU9.

For the tested launcher and input preset:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\play.ps1
```

Use `-MousePad` for LMB=Start, RMB=A, MMB=B, or `-Mode base` to start the separate base build (run `tools\build_base_test.ps1` first). Add `-DryRun` to print the command without starting the game.

## Checks and diagnostics

- `tools/run_smoke_test.ps1` runs the title-to-town desktop smoke test for TU9 or the base build and saves screenshots plus a JSON/Markdown summary under `boot-test/logs/`. Both modes ran end to end on December 30, 2026 (see `boot-test/RESULTS.md` section 6.10). Use `-DryRun` to check files without starting the game.
- `tools/make_report.py` turns a runtime log (and optional smoke JSON) into a privacy-safe diagnostic report. Host paths, user IDs, adapter names, emails, and IP addresses are removed.

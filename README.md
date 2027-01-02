# RedemptionRecomp

RedemptionRecomp is an early recompilation project and boot-and-play test for the Xbox 360 release of Red Dead Redemption. It requires your own legally obtained game files and Title Update 9. It is not a complete game port.

It uses ReXGlue 0.16.1 to translate the game executable to C++, build a Windows executable, and run the game on a PC. The current TU9 build reaches the title screen, main menu, intro, and Armadillo Station town at 60 FPS with keyboard and mouse input.

See `boot-test/RESULTS.md` for the full results, `RELEASE_NOTES.md` for the v1.1.2 stable release notes, and `boot-test/INPUTS.md` for input records. The project is under the BSD 3-Clause License; see `LICENSE` and `PROVENANCE.md` for scope and clean-room notes.

## Use a release package (no Visual Studio needed)

Download `RedemptionRecomp-GUI-win-amd64.zip` from the [Releases page](https://github.com/therealharmless/RedemptionRecomp/releases).

1. Extract the ZIP to a writable folder.
2. Run `RedemptionRecomp-GUI.exe`.
3. Select your game source: an extracted game folder that contains `default.xex`, or your Xbox 360 game `.iso` file. The GUI reads `default.xex` from the ISO.
4. For Title Update 9, select a `default.xexp` file or the raw `tu00000001_00000000` title update package. The GUI reads `default.xexp` from the package. Leave this field empty to use `default.xexp` from a game folder or to compile without a title update.
5. Pick **Release** (default) or **RelWithDebInfo**, then click **Test compilation**. The window shows the full codegen and build log.

The launcher window has a Red Dead themed side bar and five pages: **Build**, **Game Files**, **Build Options**, **Log**, and **Help**. Use the mouse, or the keyboard: **Up**/**Down** change page, **Enter** starts the build, **Esc** goes back or closes the window, and **Ctrl+Enter** starts a build from any page. The **Log** page can copy or save the build log, and the **Help** page checks the bundled tools.

The package includes CMake, Clang, Ninja, the ReXGlue SDK, the needed C++ and Windows SDK headers and libraries, and runtime DLLs. It also includes the patched Release and RelWithDebInfo Xenos graphics modules. The build copies the matching patched module beside the compiled executable, so the Xenos performance fixes, HD textures, and texture dump work without an extra step. It does not include game files. The build goes into the `work` folder beside the executable, and the GUI copies the needed Microsoft runtime DLLs beside the compiled executable. The first build can take a few minutes.

If you prefer to build from source, see [Build from source](#build-from-source) below.

## Release or RelWithDebInfo?

Both choices build the same source code, optimizations, 60 FPS hook, and Xenos fixes. They differ in debug information and ReXGlue performance counters.

- **Release** is for normal use and play. It is the default choice in the release GUI and `tools\play.ps1`. It writes smaller files without debug information. ReXGlue leaves out performance counters in this build, so `--perf.counters_csv` and `--perf.exit_after_seconds` do not work.
- **RelWithDebInfo** is for performance tests and troubleshooting. It is an optimized build that keeps debug information, which helps debugging tools show function names and source lines. ReXGlue keeps its performance counters, so `--perf.counters_csv` and `--perf.exit_after_seconds` work. The output files are larger. The town performance test uses this build by default.

The release ZIP bundles the patched modules for both choices. For source builds, when you apply the optional Xenos patch, use the matching module name: `rexgpu-xenos-d3d12.dll` for Release and `rexgpu-xenos-d3d12rd.dll` for RelWithDebInfo.

The repository also has a Debug build option for development. It runs slower and needs the Visual Studio setup. The release GUI does not offer it.

## Game files are not included

This repository contains source code, project files, and documentation only. It does not include the disc dump, extracted game files, title updates, generated C++, build output, or logs. You must supply your own legally obtained Xbox 360 disc (PAL/World region) and title update (TU9 version 2AAB34E2).

The release GUI and the repository GUI accept an Xbox 360 game `.iso` directly, or an extracted game folder that contains `default.xex`. For Title Update 9, they accept an extracted `default.xexp` file or the raw `tu00000001_00000000` package and read `default.xexp` from it. The GUI extracts only the files it needs into its work folder and does not change the selected source files.

For a manual command-line build, prepare these files:

- Put the extracted base game files in `boot-test/assets/`, with `default.xex` at its root.
- For TU9 (Title ID `5454082B`, Media ID `2AAB34E2`), copy `default.xexp` from `tu00000001_00000000` to `boot-test/assets/default.xexp`.
- Create `boot-test/title-update/tu9/` and the compatibility copy `boot-test/title-update/tu9-altpatch/` with:
  - `default.xexp` from the `2AAB34E2` package.
  - `dlcpatch0_xenon.rpf` from the `2AAB34E2` package.
  - `patch0_xenon.rpf` from the sister `2EA6AF6D` TU9 package.

The `patch0_xenon.rpf` in the published `2AAB34E2` package is defective. Do not use that 26,200-byte file. Both update folders need the valid RPF6 archive from the `2EA6AF6D` package. See `boot-test/RESULTS.md` and `boot-test/INPUTS.md` for details. If you do not use TU9, omit `assets/default.xexp` and the `--title.update_root` option; ReXGlue also requires generated code from that unpatched executable. `tools/build_base_test.ps1` builds a separate base-test executable under the ignored `boot-test/logs/base-project` folder so the main TU9 build stays intact.

## Requirements for source builds

- Windows x64 PC with a Direct3D 12 GPU.
- Visual Studio 2026 C++ build tools with the Windows SDK for source builds. The packaged GUI release ZIP bundles the needed C++ headers, Windows SDK headers and libraries, and runtime DLLs, so users of that ZIP do not need Visual Studio installed.
- CMake 3.25 or newer, Ninja Multi-Config, Clang 22 or newer (tested with Clang 23.1.7), and Git.
- ReXGlue SDK 0.16.1.
- Python 3.10 or newer for the optional `tools/recomp_gui.py`, `tools/prepare_tu9.py`, and `tools/make_report.py` helpers.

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

The helper verifies both package hashes, checks the 365-block match between the defective main `patch0_xenon.rpf` tail and the sister package, writes the repaired update files to `boot-test/title-update/tu9` and the compatibility copy `boot-test/title-update/tu9-altpatch`, and copies `default.xexp` into `boot-test/assets/`. Both update folders receive the valid RPF6 `patch0_xenon.rpf` from the sister package. The helper verifies every written file and rejects an output `patch0_xenon.rpf` without an RPF6 header. Add `--check-only` to verify without writing files. The manual steps above remain valid. The release GUI and repository GUI can read `default.xexp` directly from the raw `tu00000001_00000000` package; this helper is for the manual command-line setup and for the repaired `title-update/tu9` and `title-update/tu9-altpatch` folders used to run the game with TU9.

## Build from source

You can build from source with the GUI or from the command line.

### Build from source with the GUI

Run the GUI after the tool setup:

```powershell
python tools\recomp_gui.py
```

Select your extracted game folder (with `default.xex`) or your Xbox 360 game ISO. For Title Update 9, select a `default.xexp` file or the raw `tu00000001_00000000` package. Leave the title update field empty to use `default.xexp` from a game folder or to compile without a title update. On the **Game Files** page, you can also select an optional DLC folder that holds RDR1 DLC STFS packages, or one package file. Pick Release or RelWithDebInfo (see [Release or RelWithDebInfo?](#release-or-relwithdebinfo)), then click **Test compilation**.

The GUI reads `default.xex` from the ISO and `default.xexp` from the raw package. It runs codegen and the CMake build in a separate work folder (`boot-test\logs\gui-build` by default), shows the log, and reports the result. If a DLC folder is selected, the build also adds headers, manifests, and thumbnails for the DLC packages to the compiled game's `user` folder; the original STFS files stay where they are. It does not change `boot-test\assets` or the selected game, update, and DLC files.

### Build from source from the command line

The command-line build expects the extracted game files in `boot-test/assets/` (see [Game files are not included](#game-files-are-not-included)). From the repository root, load the tool path, translate the executable, configure, and build:

```bash
source tools/env.sh
cd boot-test
rexglue codegen
cmake --preset win-amd64
cmake --build --preset win-amd64-debug -j 6
```

For the Release build, use `cmake --build --preset win-amd64-release -j 6` after the same codegen and configure steps. The Release output is `boot-test/out/build/win-amd64/Release/RedemptionRecomp.exe`; the Debug output is under `out/build/win-amd64/Debug/`. ReXGlue SDK 0.16.1 compiles its performance counters out of Release builds, so `--perf.counters_csv` and `--perf.exit_after_seconds` work only in Debug and RelWithDebInfo builds.

On PowerShell, use `. .\tools\env.ps1` instead of `source tools/env.sh`. On Command Prompt, use `call tools\env.cmd`.

## Build the release ZIP

To build the release package yourself, run `python tools\build_gui_release.py`. It builds `dist/RedemptionRecomp-GUI-win-amd64.zip` with the frozen `RedemptionRecomp-GUI.exe`, the minimal Clang, Ninja, CMake, and ReXGlue SDK files, the project template, and a short usage README. It also bundles a small subset of the Microsoft C++ headers, Windows SDK headers and libraries, and redistributable runtime DLLs from the build machine, so the EXE can compile without Visual Studio installed. Users extract the ZIP, run the EXE, select their game folder or game ISO, optional `default.xexp` or raw `tu00000001_00000000` package, and optional DLC folder, choose Release or RelWithDebInfo, and click **Test compilation**; the build goes into a `work` folder beside the EXE, the runtime DLLs are copied beside the compiled executable, and any selected DLC metadata is added to its `user` folder. The build script stages the patched Release and RelWithDebInfo Xenos modules (`rexgpu-xenos-d3d12.dll` and `rexgpu-xenos-d3d12rd.dll`) over the stock SDK modules. It looks for them in `boot-test\out\build\win-amd64\<Config>` and the `boot-test\logs\rexglue-src` SDK build output, rejects stock modules or modules without the HD textures option, and stops if a module is missing; pass `--xenos-release-dll` or `--xenos-relwithdebinfo-dll` to use another copy. Build the modules first with `tools\build_xenos_patch.ps1`. The build script needs Visual Studio Build Tools and the Windows SDK on the packaging machine to collect the Microsoft files. Debug builds still need the developer Visual Studio setup. The ZIP is not tracked by Git.

## Xenos performance patch (optional)

`patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` changes 27 files under ReXGlue 0.16.1 `src/gpu/xenos` (1,846 insertions, 78 deletions), including 5 new host-shader wrappers for direct full resolve. It adds render-target update, pipeline state and shader constant fast paths, state-register change tracking, vertex fetch and texture cache work reduction, shared memory upload improvements, direct host full resolve for converting render-target resolves, and the optional HD textures option with texture dump (see below). It keeps CPU-written shared memory pages valid across frames (`gpu.xenos.clear_memory_page_state=false`, as in Xenia) and invalidates only the pages a CPU write touches (`gpu.xenos.exact_write_invalidation=true`). The GUI release ZIP includes the patched modules for both build choices. Source builds use the stock ReXGlue 0.16.1 runtime DLLs without the patch; the stock DLLs still work, and only `rexgpu-xenos-d3d12.dll` (or `rexgpu-xenos-d3d12rd.dll` for RelWithDebInfo) needs replacement.

To build the patched DLL from a full ReXGlue v0.16.1 source checkout:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\build_xenos_patch.ps1 -SdkSource C:\src\rexglue-sdk
```

The SDK checkout must have all Git submodules initialized (`git -C <sdk> submodule update --init --recursive`). The helper applies the patch when needed, configures the SDK `win-amd64` preset, builds the `rexgpu-xenos-d3d12` target, and copies the DLL into `boot-test\out\build\win-amd64\Release\`. Add `-Config RelWithDebInfo` for the RelWithDebInfo build, `-TargetDir` for another output folder, or `-CheckOnly` to check the source, patch, submodules, and tools without building. It does not modify `tools\rexglue-sdk`. The helper was verified end to end against a full ReXGlue v0.16.1 checkout with all submodules for Release and RelWithDebInfo. The helper-built RelWithDebInfo DLL passed the 300 s town test with the same scene check and identical normalized log output as the earlier patched DLL; mean FPS varied with the town view (section 6.14 of `boot-test/RESULTS.md`).

## HD textures (optional)

The patched Xenos module has an optional HD texture option. It is off by default. With the option off, the game does not read any HD texture files and runs as before. The option needs a patched Xenos module; the stock DLL ignores it. The GUI release ZIP bundles the patched Release and RelWithDebInfo modules, so ZIP builds have this option.

To turn it on for one run, use `--gpu.xenos.hd_textures=true` on the command line, or set `gpu.xenos.hd_textures` in the F4 settings overlay, or tick **HD textures (optional)** in the **Textures** tab of the F5 mod menu.

Replacement files are `<16 hex digits>.dds` files in the `textures/hd` folder beside the game EXE. Change the folder with `--gpu.xenos.hd_textures_path=<folder>`. A replacement is used only when all of these are true:

- The file format is the same as the title texture format: `R8G8B8A8_UNORM`, `BC1_UNORM`, `BC2_UNORM`, or `BC3_UNORM`.
- The DDS is 2D with power-of-two width and height, and at least one side is larger than the title texture.
- The file name is the texture hash (see the texture dump below).

Other textures keep the title texture.

To find texture hashes and the original images, turn on the texture dump: start the game with `--gpu.xenos.hd_textures_dump=true` (or set `gpu.xenos.hd_textures_dump` in the F4 overlay, or tick **Dump title textures (optional)** in the F5 mod menu **Textures** tab). The game then writes each replaceable title texture it loads as `<16 hex digits>.dds` in the `textures/dump` folder beside the EXE (`--gpu.xenos.hd_textures_dump_path=<folder>` changes it). The file name is the hash the HD option looks for. A dump file holds the top level image only, in the same format as the title texture, so an image editor can open it. The dump does not change how the game draws. A texture is dumped once per run, and existing files are not overwritten. To make a replacement, edit or upscale a dumped image and save it as a DDS with power-of-two size, larger at least in one side, in the same format as the dump. Then put it in `textures/hd` with the same file name. Textures that the GPU writes each frame, such as the two title screen resolve textures `2a8b6669df0cad12` and `18a9b5605816abab`, are skipped by both the dump and the HD loader. They are not dumped and cannot be replaced, so a static HD file cannot recreate the title-art overlay in town (sections 6.30 and 6.31 of `boot-test/RESULTS.md`).

The F5 mod menu toggles and the F4 settings overlay apply to textures that load after the change. Boot and title screen textures are loaded at boot, so restart the game to replace or dump them. The F5 mod menu **Textures** tab shows both states, both folder paths, and whether the folders exist.

The option was tested on the boot screen, loading screens and in town gameplay (see `boot-test/RESULTS.md` sections 6.21 to 6.26 and 6.30). BC2 files and replacement files with mip chains work; town visual checks showed a replaced BC2 HUD blip and a 12-mip BC1 ground texture change from magenta at the top level to teal in the lower mips on screen. Section 6.26 adds 24 loading screen artworks at 2048x1024 with 12 mips. Section 6.28 adds 12 Undead Nightmare DLC loading screen artworks in the same 2048x1024, 12-mip BC1 layout; they keep their yellow-green color. Undead Nightmare rotates a larger set of loading artworks, so more DLC artworks remain to be added. The title screen keeps its original resolution: the two title screen textures `2a8b6669df0cad12` and `18a9b5605816abab` are rendered by the game each frame, so the HD loader and dump skip them and the HD set does not include them (sections 6.30 and 6.31).

## Downloadable content

ReXGlue loads RDR1 marketplace content from the `user` folder beside the game EXE. Each package is a folder under `user/0000000000000000/5454082B/00000002/<package id>/` that holds the STFS package file and `__thumbnail.png`. The headers and `.package.toml` manifests are under `user/0000000000000000/5454082B/Headers/00000002/`.

The Release build has all nine RDR1 packages installed this way: Golden Guns Weapon Pack, Hunting & Trading Outfit Pack, Legends and Killers Pack, Liars and Cheats Pack, Myths and Mavericks Bonus Pack, Outlaws To The End Co-Op Pack, The Deadly Assassin Outfit, The War Horse, and Undead Nightmare. Start the game with TU9, open Single Player, move down to Undead Nightmare on the game select screen, and press A. See `boot-test/RESULTS.md` section 6.27 and section 6.29 for DLC selection and checks of the other packages.

The launcher GUI on its **Game Files** page has a DLC folder field and a checklist of the found packages. Tick only the packages you want and click **Test compilation**. The build writes the headers, manifests, and thumbnails for the ticked packages to the compiled game's `user` folder and removes old DLC entries there. Unticked packages are not installed. The manifests point to the original STFS files in the folder you selected, so keep those files where they are. For the CLI, pass one or more `--dlc-select NAME_OR_ID` options to `tools/recomp_gui.py --cli`; repeat the option or separate names with commas. Use a package display name, a unique part of a name, or a package ID. If you omit `--dlc-select`, all found packages are installed. `--dlc-select` needs `--dlc-dir`. The DLC folder and selection are checked before the build starts, so a missing or ambiguous selection fails before the compile runs.

## Mod menu

Press **F5** to open or close the mod menu. It has tabs for Money, Stats, Weapons, Horses, Textures, Display, and System. The Money tab reads the player's current money, sets preset amounts ($1,000, $10,000, $100,000), and sets a custom amount from $0 to $999,999. The game must have the player actor loaded before an action can run. The Textures tab controls the HD textures and texture dump options described above. The Display tab controls VSync, the optional experimental Unlock FPS limit toggle, and a host FPS cap (`gpu.frame_limit`, 0 means no cap).

## Run

From `boot-test/`, use the Release build for play:

```bash
out/build/win-amd64/Release/RedemptionRecomp.exe \
  --title.game_root=assets \
  --runtime.title_memory_mb=0 \
  --title.update_root=title-update/tu9-altpatch \
  --hid.mnk_mode=true \
  --hid.mnk_mouse=true
```

`--runtime.title_memory_mb=0` removes the default 480 MiB title memory cap. `--hid.mnk_mode=true` makes the keyboard act as an Xbox controller. Hold keys for about 0.5 to 0.7 seconds: `Return` is Start, `Space` is A, and `Backspace` is B. `W` or `Up` moves forward. `--hid.mnk_mouse=true` makes mouse motion turn the camera. Remove `--title.update_root=title-update/tu9-altpatch` when running without TU9. For a source build, to use the latest patched graphics module with the Release build, run `tools\build_xenos_patch.ps1` with `-Config Release` first. The release ZIP already includes the patched module.

For the tested launcher and input preset:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\play.ps1
```

The launcher uses the Release build for TU9 by default, enables mouse-look, and shows the selected build in its output. Add `-Config Debug` or `-Config RelWithDebInfo` to select another TU9 build, `-MousePad` for LMB=Start, RMB=A, MMB=B, or `-Mode base` to start the separate base build (run `tools\build_base_test.ps1` first). Base mode always uses its own Debug build. Add `-DryRun` to print the command without starting the game.

## 60 FPS mode

The host hook `SetSwapTarget60` in `boot-test/src/RedemptionRecomp_hooks.cpp` changes the game's swap target selection at guest address `0x82C1F5BC`. The original TU9 instruction is `li r11,2` (30 FPS target); the hook sets `r11` to `1` after that instruction when the value is `2`. This is the same value as the community Xenia Unlock FPS patch (byte `0x82C1F5BF`). The hook is always on and needs no extra command-line flag; the game keeps its normal 60 Hz time step and presents with the default vsync setting (`sync_interval=1`, `tearing=0`).

The base executable has a different instruction at this address, so the `r11 == 2` guard leaves the base build unchanged. 60 FPS was tested on TU9 only. The default target stays 60 FPS; the optional Display unlock toggle can go above 60 FPS when VSync is off. To return to 30 FPS, remove the `SetSwapTarget60` hook block and rebuild.

The F5 Display tab adds an optional **Unlock FPS limit (experimental)** toggle, off by default. When on, `FpsUnlockSkipFrameWait` jumps from `0x823C5784` to `0x823C57CC`, the branch target of the second change in the community Xenia Unlock FPS patch (`0x48000048`). The jump is taken only for the game's 15 ms frame-limiter sleep call in `sub_823569C8` (return address `0x82356C04`). Skipping the wait in `sub_823C5768` for every guest thread also removed the input polling thread's `Sleep(0)` yields; that thread then flooded the ReXGlue UI thread with `SDL_PumpEvents` tasks, so mouse and keyboard input and F5 stopped working while the overlay was open. With VSync off, this option on, the host cap at 0, and the F5 menu closed, an earlier Release TU9 town run with the initial all-thread skip measured a mean of 96.0 FPS over 120 one-second samples (median 96.5, range 89.6-101.4, every sample above 89 FPS; final 1,024-frame ring p99 frame time 14.0 ms). A saved host cap of 75 held a mean of 75.0 FPS over 20 one-second samples (range 74.8-75.8). After narrowing the skip to the frame-limiter call, a fresh Release rebuild was tested in town with VSync off and unlock on: clicking the FPS cap field, typing `90`, and clicking `Apply FPS cap` worked and logged `FPS cap set to 90`; the cap held a mean of 89.97 FPS over 11 one-second RTSS samples (ring position deltas 90 frames/s; frame times 9.5-12.4 ms). A live unlock-off/on toggle followed by typing `80` and applying also worked (`FPS cap set to 80`, mean 80.05 FPS over 10 samples, position deltas 80 frames/s; frame times 10.9-13.2 ms), and F5 closed and reopened normally. The same build then ran in town with VSync off, unlock on, host cap 0, and F5 closed: 120 one-second RTSS samples had mean 99.30 FPS, median 98.43, range 95.47-107.28, and every sample above 95 FPS; the final 1,024-frame ring mean was 97.55 FPS with p99 frame time 11.45 ms. On that build F5 opened the overlay, the Display tab showed VSync Off, FPS unlock On, and Host FPS cap 0, and F5 closed it again. VSync, the FPS unlock toggle, and `gpu.frame_limit` save automatically in `RedemptionRecomp.toml` beside the executable and load on the next launch. These input checks used synthetic mouse and `keybd_event` input; a physical keyboard was not checked.

In the final 300 s TU9 town run, the 60 FPS mode gave a mean of 59.373 FPS and a median of 60 FPS, with mean frame time 16.75 ms; frames that take longer than 16.7 ms drop to the next vsync step (about 30 FPS, minimum 29 FPS in that run), so the mean is lower when the town is busy. The Release build reached town with HUD readings of 60 and 58 FPS. A second 300 s run with the helper-built RelWithDebInfo Xenos DLL passed the scene check with mean 56.852 FPS, median 59, min 29, max 64, and identical normalized log output; see `boot-test/RESULTS.md` sections 6.11 to 6.14.

## Checks and diagnostics

- `tools/run_smoke_test.ps1` runs the title-to-town desktop smoke test for TU9 or the base build and saves screenshots plus a JSON/Markdown summary under `boot-test/logs/`. Both modes ran end to end on December 30, 2026 (see `boot-test/RESULTS.md` section 6.10). Use `-DryRun` to check files without starting the game.
- `tools/run_town_test.ps1` runs the 300 s town performance test. The default target is the RelWithDebInfo build; use `-Exe` and `-RunDir` for another Debug or RelWithDebInfo build folder. Release builds omit ReXGlue performance counters, so the test cannot collect counters or use its exit limit with Release. After accepting the saved game, the script always sends A (RMB) taps during `IntroSkipSeconds` (default 16 s), waits `TownWaitSeconds` (default 175 s) in town, takes two CPU/thread samples `CpuSampleSeconds` (default 20 s) apart, and writes a JSON/Markdown summary under `boot-test/logs/town-perf/`. The summary fails if the last 600 frames do not match the town workload. Add `-ExtraArgs` to pass extra game options. Use `-DryRun` to check files without starting the game.
- `tools/make_report.py` turns a runtime log (and optional smoke JSON) into a privacy-safe diagnostic report. Host paths, user IDs, adapter names, emails, and IP addresses are removed.

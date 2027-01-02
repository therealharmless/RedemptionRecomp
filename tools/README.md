# RedemptionRecomp Tools

Set up on December 29, 2026. Tools live in this folder and were not added to the system PATH.

## Installed tools found

**Visual Studio Build Tools 2026** is installed at `C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools` (version 18.12.1).

- MSVC compiler: version 14.52.37025 (`cl.exe` 19.52.37029, x64).
- Windows SDK: 10.0.26100.0 and 10.0.28000.0.
- `fxc.exe` and `rc.exe`: found in Windows SDK 10.0.28000.0.
- `vcvars64.bat`: works and sets up `cl.exe`, `link.exe`, and `fxc.exe`.
- Visual Studio CMake and Ninja: found.
- Visual Studio Clang component: **not installed**. We use the portable LLVM build below instead.

## Portable tools added

| Tool | Version | Location |
| :--- | :--- | :--- |
| LLVM / Clang | 23.1.7 | `tools/llvm/` |
| Ninja | 1.13.2 | `tools/ninja/ninja.exe` |
| ReXGlue SDK | 0.16.1 | `tools/rexglue-sdk/win-amd64/` |

Clang 23.1.7 is the newest LLVM release that had a Windows x64 download. LLVM 23.1.8 had no Windows x64 file at download time.

SHA-256 checksums of the downloaded files:

```text
525654af41500b4ead89a02f1657d23fc1351ffb3950a936155fd19bf77c5322  clang+llvm-23.1.7-x86_64-pc-windows-msvc.tar.zst
07fc8261b42b20e71d1720b39068c2e14ffcee6396b76fb7a795fb460b78dc65  ninja-win.zip
f836f889e7d566bf5930a5902f7a863b820a2bba1e056a3199c490fda673cd38  rexglue-sdk-0.16.1-win-amd64.zip
```

The ReXGlue checksum matches the GitHub release value. The downloaded archives and temporary test files were removed after setup.

## Checks that passed

```text
clang-cl --version  -> clang version 23.1.7, target x86_64-pc-windows-msvc
lld-link --version  -> LLD 23.1.7
ninja --version     -> 1.13.2
rexglue --version   -> 0.16.1
rexglue --help      -> lists codegen, init, recompile-tests, vfs, list, shadergen
```

A small CMake test with Ninja and `clang-cl` found ReXGlue SDK 0.16.1 and generated build files. The test folder was removed.

## Load the tools in a shell

PowerShell:

```powershell
. .\RDR1Recomp\tools\env.ps1
```

Command Prompt:

```bat
call RDR1Recomp\tools\env.cmd
```

Git Bash:

```bash
source RDR1Recomp/tools/env.sh
```

Each helper adds `tools/llvm/bin`, `tools/ninja`, and `tools/rexglue-sdk/win-amd64/bin` to `PATH` for that shell only. It also sets `CMAKE_PREFIX_PATH` to the ReXGlue SDK folder.

## Helper scripts

| Script | Purpose |
| :--- | :--- |
| `setup_tools.ps1` | Download, SHA-256 check, and extract pinned LLVM 23.1.7, Ninja 1.13.2, and ReXGlue SDK 0.16.1. `-VerifyOnly` checks existing tools. Tested for all three installed tools and for a fresh Ninja + SDK install into a temp folder. |
| `prepare_tu9.py` | Verify the two STFS TU9 packages, check the 365-block `patch0_xenon.rpf` tail match, write the repaired update files to `tu9` and the compatibility copy `tu9-altpatch` (using the sister package's valid RPF6 `patch0_xenon.rpf`), verify the written files, and install `assets/default.xexp`. Use `--check-only` for a read-only check and `--no-install-assets` to leave the game root alone. Tested against both packages and known SHA-256 values. |
| `build_base_test.ps1` | Build a separate base-game boot test under `boot-test/logs/base-project` with unpatched codegen and hardlinked base assets (no `default.xexp`). Needed because ReXGlue rejects base `default.xex` with TU9 generated code. Copies saves and shader cache from the main Debug build. |
| `play.ps1` | Launch with the tested keyboard pad preset (`Return`=Start, `Space`=A, `Backspace`=B; hold 0.5 to 0.7 s; `W`/`Up` moves forward) or `-MousePad` for LMB/RMB/MMB. Mouse motion turns the camera (`hid.mnk_mouse=true`). Auto mode uses TU9 when ready and selects the Release build by default; use `-Config Debug` or `-Config RelWithDebInfo` for another TU9 build. Base mode uses the separate base Debug build. `-DryRun` prints the command without launching. |
| `run_smoke_test.ps1` | Repeatable desktop boot test for TU9 or base. Sends held mouse inputs, captures stage screenshots, checks the runtime log for fatal/error lines, and writes JSON and Markdown summaries under `boot-test/logs/`. Requires an existing single-player save. Base mode needs `build_base_test.ps1` first. Ran end-to-end on December 30, 2026 for TU9 (551.7 s, 9 stages) and base (542.4 s, 8 stages), both exit 0. `-DryRun` validates files without starting the game. |
| `run_town_test.ps1` | Repeatable 300 s town performance test for TU9. Reaches Armadillo Station with held mouse inputs, always sends A (RMB) taps for `IntroSkipSeconds` (default 16 s) after accepting the saved game, waits `TownWaitSeconds` (default 175 s) in town, takes two CPU/thread samples 20 s apart, saves the perf counter CSV, thread lists, and screenshots, and writes a JSON/Markdown summary under `boot-test/logs/town-perf/`. The default target is the RelWithDebInfo build; use `-Exe` and `-RunDir` to test another Debug or RelWithDebInfo build folder (Release builds omit ReXGlue performance counters, so the CSV and exit limit do not work there). The summary fails if the last 600 frames do not match the town workload. Use `-RunSeconds`, `-IntroSkipSeconds`, `-TownWaitSeconds`, `-CpuSampleSeconds`, or `-ExtraArgs` to change the schedule or options. `-DryRun` validates files without starting the game. |
| `build_xenos_patch.ps1` | Apply `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` to a full ReXGlue v0.16.1 source checkout and build the patched `rexgpu-xenos-d3d12` DLL. Configures the SDK `win-amd64` preset, builds the Release or RelWithDebInfo target, and copies the DLL into the RedemptionRecomp build folder. Requires all SDK Git submodules; use `-CheckOnly` to verify the checkout, patch, and tools without building. Finds `fxc.exe` in the installed Windows SDK when it is not on PATH. Tested end to end on December 30, 2026 against a full ReXGlue v0.16.1 checkout with all submodules: Release and RelWithDebInfo builds and DLL copies passed. The helper-built RelWithDebInfo DLL was used for the 300 s town test (RESULTS 6.14). The patch also adds the optional HD textures option (`gpu.xenos.hd_textures`); see the main README. |
| `make_report.py` | Build a privacy-safe Markdown or JSON diagnostic report from a ReXGlue runtime log and optional smoke summary. Removes host paths, user IDs, adapter names, emails, and IP addresses. Tested against a debug log. |
| `revolver.ico` | Multi-size revolver icon used for the GUI window and the `RedemptionRecomp-GUI.exe` file icon. |
| `recomp_gui.py` | Tkinter GUI to select a game folder with `default.xex` or an Xbox 360 game ISO, and an optional title update `default.xexp` or raw `tu00000001_00000000` STFS package, then run codegen, CMake configure, and the selected build in a separate work folder (default `boot-test/logs/gui-build`). It extracts `default.xex` from the ISO and `default.xexp` from the package without changing the source files. Shows the full log and the result. The window has a Red Dead themed side bar with five pages (**Build**, **Game Files**, **Build Options**, **Log**, **Help**), keyboard navigation (**Up**/**Down** change page, **Enter** starts a build, **Esc** goes back or closes, **Ctrl+Enter** starts a build from any page), a progress bar, status dialogs, and **Copy** and **Save...** buttons on the **Log** page. In the repository layout it uses the portable tools in `tools/` and the system compiler setup, and offers Debug, Release, and RelWithDebInfo. Run with `python tools/recomp_gui.py`. In a release package it runs as `RedemptionRecomp-GUI.exe`, finds the bundled tools, project template, and portable MSVC/Windows SDK sysroot beside the EXE, offers Release and RelWithDebInfo, copies runtime DLLs beside the built executable, and shows the revolver icon in the window. The **Game Files** page also takes an optional DLC folder or package path and shows a checklist of the found packages, with **All** and **None** buttons. All found packages are ticked by default. After a successful build, the GUI adds the DLC headers, manifests, and thumbnails for the ticked packages to the compiled game's `user` folder, removes old DLC entries there, and leaves the original STFS files in place. A build stops with a message if no package is ticked. Use `--check` to verify the layout, or `--cli --game-dir DIR_OR_ISO --xexp XEXP_OR_TU_PACKAGE --work-dir DIR [--dlc-dir DLC_FOLDER] [--dlc-select NAME_OR_ID]... [--config CONFIG] --log FILE` for a non-interactive build. `--dlc-select` takes a package display name, a unique part of a name, or a package ID; repeat it or separate names with commas. If you omit `--dlc-select`, all found packages are installed. `--dlc-select` needs `--dlc-dir`. The DLC folder and selection are checked before the build starts. |
| `build_gui_release.py` | Build the release ZIP `dist/RedemptionRecomp-GUI-win-amd64.zip`. Uses PyInstaller to make the frozen GUI EXE with the revolver file and window icon, stages the minimal Clang, Ninja, CMake, and ReXGlue SDK files, the MSVC/Windows SDK headers, libraries, and redistributable runtime DLLs from the installed Visual Studio Build Tools and Windows SDK, plus the project template and README. Stages the patched Release and RelWithDebInfo Xenos modules over the stock SDK modules, rejects stock modules or modules without the HD textures option, and accepts `--xenos-release-dll` and `--xenos-relwithdebinfo-dll`. Installs PyInstaller into the ignored build folder when it is missing. Tested on January 2, 2027 with the patched modules bundled: the extracted ZIP ran `--check` and compiled Release and RelWithDebInfo builds with only its bundled files; a direct `lld-link` test also linked the Release objects using only the bundled libraries. |

Examples:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_tools.ps1 -VerifyOnly
powershell -NoProfile -ExecutionPolicy Bypass -File tools\build_base_test.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File tools\play.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_smoke_test.ps1 -Mode tu9 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_town_test.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_town_test.ps1
```

```bash
python tools/prepare_tu9.py --check-only
python tools/make_report.py --out report.md
python tools/recomp_gui.py
python tools/build_gui_release.py
```

`make_report.py` uses the newest `boot-test/out/build/win-amd64/Debug/logs/RedemptionRecomp_*.log` by default. Pass `--log` for another log and `--smoke` for a smoke-test JSON summary.

The smoke-test input path needs an interactive Windows desktop and moves the pointer. It ran end-to-end in this workspace on December 30, 2026 for TU9 and base; review the screenshots and summaries under `boot-test/logs/`. The `setup_tools.ps1` LLVM download path uses Windows `tar.exe` (bsdtar with zstd) and was not downloaded again during the helper test.

## Notes for Step 1 and Step 2

- For CMake with Ninja, pass `-DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl` if the preset does not select Clang itself.
- Reference clone: `RDR1Recomp/reference/gtav-recomp` is a clone of `andrewnakas/gtav-recomp` at commit `2a76184f563e4b604a88bea8eeed1334e77f3220` (November 3, 2026). Use it for reading only. Step 0 of `BOOT_TEST_PLAN.md` is now complete.
- Do not commit `tools/llvm`, `tools/ninja`, or `tools/rexglue-sdk`. They are large downloaded tools.

# RedemptionRecomp v1.1.2

Release date: January 2, 2027

This is a stable release of RedemptionRecomp with the portable Windows GUI
compilation package. It is a boot and play test for ReXGlue 0.16.1 with Title
Update 9 (TU9), not a complete game port. No game files are included. You must
supply your own legally obtained Xbox 360 disc and TU9 package.

## Download

- `RedemptionRecomp-GUI-win-amd64.zip`
- Size: 180,762,168 bytes (172.4 MB), 8,512 files
- SHA-256: `9d06ad9979e921447894abfbdb56c6551ee18c4b727dc796aa13d8af559f36b8`

Extract the ZIP to a writable folder and run `RedemptionRecomp-GUI.exe`.
No Visual Studio installation is needed.

## What's new in v1.1.2

- **Patched Xenos modules in the GUI ZIP.** The rebuilt package includes the
  patched Release and RelWithDebInfo Xenos graphics modules
  (`rexgpu-xenos-d3d12.dll` and `rexgpu-xenos-d3d12rd.dll`). Every Release or
  RelWithDebInfo build from the ZIP copies the matching patched module beside
  the compiled executable, so the Xenos performance fixes, optional HD
  textures, texture dump, and dynamic texture skip work without an extra
  patch step. The package `README.txt` now covers the HD texture steps.

## Inherited v1.1.1 features

- **F5 Display tab.** The mod menu now has a **Display** tab with `VSync`, an
  experimental **Unlock FPS limit** toggle (off by default), and a host
  **FPS cap** (`gpu.frame_limit`, 0 means no host cap). The tab shows the
  current values and saves changes automatically to `RedemptionRecomp.toml`
  beside the executable (`gpu.vsync`, `gpu.frame_limit`, and
  `mod_menu.fps_unlock`). The default 60 FPS target stays on; the unlock
  option can exceed 60 FPS only when VSync is off.
- **FPS unlock fix.** The unlock toggle still uses the community patch branch
  target `0x823C57CC`, but now skips the game wait loop only for the 15 ms
  frame-limiter sleep call in `sub_823569C8` (return address `0x82356C04`).
  The earlier all-thread skip removed the input polling thread's `Sleep(0)`
  yields and flooded the UI thread, so typing, clicks, and F5 stopped working
  while unlocked. Other `Sleep(0)` yields remain, so the overlay keeps
  working.
- **Fresh measurements on the fresh Release build.** With VSync off, unlock
  on, host cap 0, and F5 closed in town, 120 one-second RTSS samples gave
  mean 99.30 FPS (median 98.43, range 95.47-107.28; every sample above
  95 FPS); the final 1,024-frame ring mean was 97.55 FPS with p99 frame time
  11.45 ms. Typing `90` into the cap field and clicking Apply logged
  `FPS cap set to 90`, saved `frame_limit = 90.0`, and held mean 89.97 FPS
  over 11 samples (position deltas 90 frames/s). Toggling unlock off and on
  updated the status, log, and config; typing `80` and applying logged
  `FPS cap set to 80`, saved `frame_limit = 80.0`, and held mean 80.05 FPS
  over 10 samples (position deltas 80 frames/s). F5 closed and reopened
  normally; WM_CLOSE exited with code 0 and no error lines. Checks used
  synthetic mouse and key input; a physical keyboard was not checked. See
  `boot-test/RESULTS.md` sections 6.35-6.37.
- **Updated docs.** `README.md`, `PROVENANCE.md`, and `boot-test/RESULTS.md`
  describe the Display tab, the narrowed unlock hook, the rebuild hashes,
  and the new measurements.

## Inherited v1.1.0 features

- **HD textures and texture dump.** The optional Xenos patch now has an HD
  texture option and a texture dump. Replacement `<hash>.dds` files in
  `textures/hd` replace matching title textures when the format matches, the
  size is power-of-two, and at least one side is larger. The dump writes the
  top level of each replaceable title texture it loads to `textures/dump`.
  Both options are off by default and work with the patched
  `rexgpu-xenos-d3d12.dll`; the stock DLL ignores them. The F5 mod menu
  **Textures** tab and the F4 settings overlay can toggle both options and
  show the folder paths.
- **Dynamic texture skip.** The HD loader and texture dump now skip textures
  whose guest memory pages the GPU writes each frame. `2a8b6669df0cad12` and
  `18a9b5605816abab` are title screen textures of this kind. A static HD file
  for either one broke the title screen and put a translucent title-art overlay
  over the town view. The patched Xenos module now ignores those textures, so
  dumps do not write them and HD files for them are not loaded. The Release HD
  set has 36 loading screen artworks (24 base-game and 12 Undead Nightmare);
  the two title files are removed.
- **DLC package selection.** The launcher **Game Files** page has an optional
  DLC folder or package field and a checklist of the found RDR1 STFS packages,
  with **All** and **None** buttons. A build stops if no package is ticked.
  After a successful build, the GUI writes the headers, manifests, and
  thumbnails for the ticked packages to the compiled game's `user` folder,
  removes old DLC entries there, and leaves the original STFS files and saves
  in place. The CLI adds `--dlc-select NAME_OR_ID` (repeat it or use commas;
  omit it for all packages). A review found that `--dlc-select` without
  `--dlc-dir` was silently ignored and that a bad selector failed only after a
  full build. The build now resolves the DLC folder and selection before it
  starts, and `--dlc-select` without `--dlc-dir` is an error.
- **F5 mod menu.** Press **F5** to open or close the mod menu overlay. It has
  tabs for Money, Stats, Weapons, Horses, Textures, and System. The Money tab
  reads the player's current money and sets a preset ($1,000, $10,000,
  $100,000) or a custom amount from $0 to $999,999. Other tabs heal the
  player, fill Dead Eye, set honor and fame, give weapons, heal or spawn a
  horse, and toggle the HD texture and dump options. The v1.1.1 Display tab
  is described above.
- **Updated docs.** `README.md`, `tools/README.md`, and `boot-test/RESULTS.md`
  describe the HD options, the dynamic texture skip, the mod menu, and the DLC
  checklist and CLI selection.

## Inherited v1.0.2 features

- **Game ISO support.** The GUI accepts an Xbox 360 game `.iso` file directly,
  as well as an extracted game folder that contains `default.xex`.
- **Raw TU9 package support.** The title update field accepts the raw
  `tu00000001_00000000` STFS package as well as an extracted `default.xexp`
  file.
- **Safe extraction.** The GUI writes only the files it needs and replaces
  work-folder files safely. It does not change the selected game, update, or
  DLC files.
- **Release play default.** For source users, `tools\play.ps1` starts the
  Release build for TU9 by default and enables mouse-look. Older build
  configurations stay available with `-Config`.

## Inherited v1.0.1 and v1.0.0 features

- The GUI ZIP bundles Clang 23.1.7, Ninja 1.13.2, CMake 4.5.1, and ReXGlue
  SDK 0.16.1, plus the MSVC C++ headers, Windows SDK headers and libraries,
  and Microsoft runtime DLLs needed to compile the project without Visual
  Studio.
- `RedemptionRecomp-GUI.exe` has a five-page Red Dead themed window with
  keyboard navigation, a build log with copy and save buttons, and a setup
  check page.
- 60 FPS mode on TU9, the optional Xenos performance patch and its build
  helper, and the smoke and town test scripts are included. See the v1.0.0
  pre-release and v1.0.2 release for the original performance results.

## Validation

The v1.1.2 rows cover the rebuilt GUI package and its packaged compiles.
The v1.1.1 rows cover the fresh source Release build and the earlier
v1.1.1 package checks. The remaining rows are inherited v1.1.0 checks and
package results.

| Check | Result |
| :--- | :--- |
| FPS unlock hook review and rebuild (v1.1.1) | Confirmed `sub_823ACEB8` and `sub_82C34E40` tail-call `sub_823C5768` and keep `ctx.lr = 0x82356C04`; only the frame-limiter sleep call is skipped. Fresh Release build exited 0 (`RedemptionRecomp.exe` 61,669,376 bytes, SHA-256 `19de49589ba4844afc70d989efcc54cc9d013c7fe828d3a5c08ed2fc612cf853`); patched Xenos DLL restored (3,343,872 bytes, SHA-256 `f56509a929f00b4f5fef0d971f5bf11c2c4bbf8f3b2a0a76f351cd742d6f6ffc`) |
| Cap-0 town run (v1.1.1) | Release TU9 town, VSync off, FPS unlock on, cap 0, F5 closed: 120 one-second RTSS samples mean 99.30 FPS (median 98.43, min 95.47, max 107.28); final 1,024-frame ring mean 97.55 FPS, p99 frame time 11.45 ms, max 14.02 ms; 0 error lines; WM_CLOSE exit code 0 |
| Cap entry and live toggle (v1.1.1) | Typed `90` and applied: field/host cap 90, log and config saved 90.0, 11 samples mean 89.97 FPS (range 89.57-90.64; 90 frames/s). Toggled unlock off/on: status, log, and config updated each way. Typed `80` and applied: field/host cap 80, log and config saved 80.0, 10 samples mean 80.05 FPS (range 79.72-80.79; 80 frames/s). F5 closed and reopened cleanly; 0 error lines; synthetic mouse and key input, physical keyboard not checked |
| Release ZIP integrity (v1.1.2 package) | `testzip()` returned no error; 8,512 files; 180,762,168 bytes; SHA-256 `9d06ad9979e921447894abfbdb56c6551ee18c4b727dc796aa13d8af559f36b8` |
| Bundled Xenos modules (v1.1.2 package) | ZIP entries `tools/rexglue-sdk/win-amd64/bin/rexgpu-xenos-d3d12.dll` (3,343,872 bytes, SHA-256 `f56509a929f00b4f5fef0d971f5bf11c2c4bbf8f3b2a0a76f351cd742d6f6ffc`) and `rexgpu-xenos-d3d12rd.dll` (3,685,376 bytes, SHA-256 `91731f87072acc1b5a0e98dc23fe5e74aa44b69cbfa2baf1e543e2f1c24f41db`) matched the patched modules and contain the HD textures option; the RelWithDebInfo module was rebuilt with `tools/build_xenos_patch.ps1` from the patched ReXGlue source tree |
| Extracted package check (v1.1.2 package) | Frozen `RedemptionRecomp-GUI.exe --check` exited 0 and found the bundled tools, template, CMake, and portable sysroot; extracted `template/src/mod_menu.cpp`, `mod_menu.h`, `RedemptionRecomp_hooks.cpp`, and `main.cpp` matched the source hashes; `README.txt` described the Display tab, Unlock FPS limit, bundled patched Xenos modules, and HD texture steps |
| Packaged GUI Release compile (v1.1.2 package) | Extracted frozen GUI `--cli` compiled the template in Release from the extracted game folder and TU9 `default.xexp`: exit 0; built `RedemptionRecomp.exe` (61,669,888 bytes, SHA-256 `32a5cf88df345529195f308f321e3b75d05c01acb171f5f3ad31f0e5576347ab`); the Runtime folder held the patched `rexgpu-xenos-d3d12.dll` (SHA-256 `f56509a929f00b4f5fef0d971f5bf11c2c4bbf8f3b2a0a76f351cd742d6f6ffc`) |
| Packaged GUI RelWithDebInfo compile (v1.1.2 package) | Extracted frozen GUI `--cli` compiled the template in RelWithDebInfo from the extracted game folder and TU9 `default.xexp`: exit 0; built `RedemptionRecomp.exe` (70,582,784 bytes, SHA-256 `e365fe9ed6975d9bf144d0e45793ed90b1a18f0e1238a5a34c693b654b0044a3`); the RelWithDebInfo folder held the patched `rexgpu-xenos-d3d12rd.dll` (SHA-256 `91731f87072acc1b5a0e98dc23fe5e74aa44b69cbfa2baf1e543e2f1c24f41db`) |
| Packaged GUI DLC compile (earlier v1.1.1 package) | Extracted frozen GUI `--cli` compiled in Release from the extracted game folder and TU9 `default.xexp` with `--dlc-dir D:/RDR1 DLCs --dlc-select "Golden Guns, The War Horse"`: exit 0; compiled `mod_menu.cpp`; built `user` folder held 2 selected DLC package folders, 2 headers, 2 manifests, and 2 thumbnails; manifests pointed to the original STFS paths in `D:/RDR1 DLCs` |
| Packaged fail-fast check (v1.1.1 package) | Frozen GUI exited 1 for `--dlc-select "War Horse"` without `--dlc-dir`, printed `Compilation test failed: DLC selection needs a DLC folder or package.`, and did not create the work folder |
| Not checked for v1.1.2 package | The packaged compiled executable was not launched in town, and the GUI window was not viewed on screen; the runtime measurements in this file used the source Release build with the patched Release Xenos DLL |
| Release ZIP integrity (v1.1.0 package) | `testzip()` returned no error; 8,505 files |
| Extracted package check (v1.1.0 package) | Frozen `RedemptionRecomp-GUI.exe --check` exited 0 and found the bundled tools, template, CMake, and portable sysroot |
| Dynamic texture dump check (v1.1.0) | Release TU9 run with HD and dump on and dummy HD files for `2a8b6669df0cad12` and `18a9b5605816abab`: 174 DDS files dumped; neither title hash dumped or replaced; 0 HD warnings and 0 error lines |
| Dynamic texture town check (v1.1.0) | Release TU9 run with the two dummy title HD files plus the 36 Release loading-art HD files: title sharp, town view clean with no title-art overlay; 2 loading-art replacements (`1024x512` to `2048x1024`, 12 mips); 0 HD warnings and 0 error lines |
| DLC selection review (v1.1.0) | Scanned 9 packages; exact name, package ID, partial name, comma, repeated, missing, and ambiguous selectors checked; temporary install of 2 packages replaced stale entries and kept a save; withdrawn-root Tk check passed |
| DLC fail-fast check (v1.1.0) | Source CLI and packaged CLI both exited 1 for `--dlc-select` without `--dlc-dir` with a clear message and did not create the work folder; a nonexistent selector failed before the build; `py_compile` and `--check` passed |
| Packaged GUI DLC compile (v1.1.0) | Extracted the ZIP; ran the frozen `RedemptionRecomp-GUI.exe --cli` with the extracted game folder, TU9 `default.xexp`, `--dlc-dir`, and `--dlc-select "Golden Guns, The War Horse"` in Release; exit 0; compiled `mod_menu.cpp`; built `RedemptionRecomp.exe` (61,651,968 bytes, SHA-256 `62fca2f795e618f953c9537bbf0dd4e420821415416c47e5e52a0d9a3c275fd0`); installed only those 2 DLC entries with manifests pointing to `D:/RDR1 DLCs` |
| Modified GUI view (v1.1.0) | The GUI window was not viewed on screen in this session; the checklist was checked with a withdrawn Tk root |
| Packaged executable launch (v1.1.0) | The executable compiled by the packaged GUI was not launched in town; the dynamic texture town check used the source Release build with the rebuilt Release Xenos DLL |

## Notes and limits

- The v1.1.2 GUI ZIP includes the Display tab, narrowed FPS unlock hook, and
  patched Release and RelWithDebInfo Xenos modules in its project template and
  updated `README.txt`. The packaged compile was not launched in town; the
  fresh runtime measurements used the source Release build with the patched
  Release Xenos DLL.
- The FPS unlock toggle is experimental and off by default. It can go above
  60 FPS only with VSync off. The host FPS cap applies on top of the game's
  rate; 0 means no host cap.
- The v1.1.1 checks used synthetic mouse and key input. A physical keyboard
  was not tested.
- The GUI package tests compilation and does not change the files in the
  package. The first build can take a few minutes.
- The GUI ZIP includes the patched Release and RelWithDebInfo Xenos modules.
  Builds from the ZIP get the HD texture options, texture dump, dynamic
  texture skip, and Xenos performance fixes without an extra patch step.
  Source builds need the module built with `tools\build_xenos_patch.ps1` or
  `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch`; the stock ReXGlue 0.16.1
  DLLs do not have these options.
- DLC manifests point to the original STFS files in the folder selected in the
  launcher. Keep those files where they are after the build.
- The F5 mod menu changes guest game state (money, health, honor, fame,
  weapons, horses). Back up save files before use. The Money tab needs the
  player actor to be loaded.
- The published `2AAB34E2` TU9 package has a defective `patch0_xenon.rpf`.
  That file is needed only to run the game, not to compile it. To run the game
  with TU9, replace `patch0_xenon.rpf` with the repaired copy from the sister
  `2EA6AF6D` TU9 package.
- The package includes Microsoft headers, libraries, and redistributable
  runtime DLLs from the build machine. Review the Microsoft license terms
  before redistribution.
- Game files, generated recompiled code, and the compiled executable are not
  included. See `PROVENANCE.md` for clean-room and licensing notes.

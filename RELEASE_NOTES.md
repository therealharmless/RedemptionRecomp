# RedemptionRecomp v1.1.0

Release date: January 1, 2027

This is a stable release of RedemptionRecomp with the portable Windows GUI
compilation package. It is a boot and play test for ReXGlue 0.16.1 with Title
Update 9 (TU9), not a complete game port. No game files are included. You must
supply your own legally obtained Xbox 360 disc and TU9 package.

## Download

- `RedemptionRecomp-GUI-win-amd64.zip`
- Size: 180,681,627 bytes (172.3 MB), 8,505 files
- SHA-256: `2cb5be8c35af00df7c754eb3b3568cb843bbc7fe585873a83e777230d773c473`

Extract the ZIP to a writable folder and run `RedemptionRecomp-GUI.exe`.
No Visual Studio installation is needed.

## What's new in v1.1.0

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
  horse, and toggle the HD texture and dump options.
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

- The ZIP bundles Clang 23.1.7, Ninja 1.13.2, CMake 4.5.1, and ReXGlue SDK
  0.16.1, plus the MSVC C++ headers, Windows SDK headers and libraries, and
  Microsoft runtime DLLs needed to compile the project without Visual Studio.
- `RedemptionRecomp-GUI.exe` has a five-page Red Dead themed window with
  keyboard navigation, a build log with copy and save buttons, and a setup
  check page.
- 60 FPS mode on TU9, the optional Xenos performance patch and its build
  helper, and the smoke and town test scripts are included. See the v1.0.0
  pre-release and v1.0.2 release for the original performance results.

## Validation

| Check | Result |
| :--- | :--- |
| Release ZIP integrity | `testzip()` returned no error; 8,505 files |
| Extracted package check | Frozen `RedemptionRecomp-GUI.exe --check` exited 0 and found the bundled tools, template, CMake, and portable sysroot |
| Dynamic texture dump check | Release TU9 run with HD and dump on and dummy HD files for `2a8b6669df0cad12` and `18a9b5605816abab`: 174 DDS files dumped; neither title hash dumped or replaced; 0 HD warnings and 0 error lines |
| Dynamic texture town check | Release TU9 run with the two dummy title HD files plus the 36 Release loading-art HD files: title sharp, town view clean with no title-art overlay; 2 loading-art replacements (`1024x512` to `2048x1024`, 12 mips); 0 HD warnings and 0 error lines |
| DLC selection review | Scanned 9 packages; exact name, package ID, partial name, comma, repeated, missing, and ambiguous selectors checked; temporary install of 2 packages replaced stale entries and kept a save; withdrawn-root Tk check passed |
| DLC fail-fast check | Source CLI and packaged CLI both exited 1 for `--dlc-select` without `--dlc-dir` with a clear message and did not create the work folder; a nonexistent selector failed before the build; `py_compile` and `--check` passed |
| Packaged GUI DLC compile | Extracted the ZIP; ran the frozen `RedemptionRecomp-GUI.exe --cli` with the extracted game folder, TU9 `default.xexp`, `--dlc-dir`, and `--dlc-select "Golden Guns, The War Horse"` in Release; exit 0; compiled `mod_menu.cpp`; built `RedemptionRecomp.exe` (61,651,968 bytes, SHA-256 `62fca2f795e618f953c9537bbf0dd4e420821415416c47e5e52a0d9a3c275fd0`); installed only those 2 DLC entries with manifests pointing to `D:/RDR1 DLCs` |
| Modified GUI view | The GUI window was not viewed on screen in this session; the checklist was checked with a withdrawn Tk root |
| Packaged executable launch | The executable compiled by the packaged GUI was not launched in town; the dynamic texture town check used the source Release build with the rebuilt Release Xenos DLL |

## Notes and limits

- The GUI package tests compilation and does not change the files in the
  package. The first build can take a few minutes.
- The HD texture options, texture dump, and dynamic texture skip need the
  patched `rexgpu-xenos-d3d12.dll` built with
  `tools\build_xenos_patch.ps1` or
  `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch`. The stock ReXGlue 0.16.1
  DLLs in the GUI package do not have these options.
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

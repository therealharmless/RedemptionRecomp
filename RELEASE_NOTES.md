# RedemptionRecomp v1.0.2

Release date: December 31, 2026

This is a stable release of RedemptionRecomp with the portable Windows GUI
compilation package. It is a boot and play test for ReXGlue 0.16.1 with Title
Update 9 (TU9), not a complete game port. No game files are included. You must
supply your own legally obtained Xbox 360 disc and TU9 package.

## Download

- `RedemptionRecomp-GUI-win-amd64.zip`
- Size: 180,634,734 bytes (172.3 MB), 8,483 files
- SHA-256: `d83e8ff77c42ebe14f8ba26d2f95aa15586fdece14c832a4fc460d68b9cb2024`

Extract the ZIP to a writable folder and run `RedemptionRecomp-GUI.exe`.
No Visual Studio installation is needed.

## What's new in v1.0.2

- **Game ISO support.** The GUI accepts an Xbox 360 game `.iso` file directly,
  as well as an extracted game folder that contains `default.xex`. For an ISO,
  it reads `default.xex` from the ISO into the work folder.
- **Raw TU9 package support.** The title update field accepts the raw
  `tu00000001_00000000` STFS package as well as an extracted `default.xexp`
  file. The GUI reads `default.xexp` from the package into the work folder.
  Existing extracted-folder and `default.xexp` inputs still work.
- **Safe extraction.** The GUI writes only the files it needs and replaces
  work-folder files safely. It does not change the selected game or update
  files.
- **Updated READMEs.** The main README now has a release-package quick start,
  ISO and raw TU9 steps, options to build from source with the GUI or from the
  command line, instructions to build the release ZIP, and a comparison of
  Release and RelWithDebInfo. The `README.txt` inside the ZIP has the updated
  input steps and build-choice guidance. The README also names the PAL/World
  disc and TU9 version `2AAB34E2`.
- **Release play default.** For source users, `tools\play.ps1` now starts the
  Release build for TU9 by default. It enables mouse-look and prints movement
  and camera hints. Older build configurations stay available with `-Config`.

## Inherited v1.0.1 features

- **No Visual Studio needed.** The ZIP bundles a minimal Clang 23.1.7,
  Ninja 1.13.2, CMake 4.5.1, and ReXGlue SDK 0.16.1 tool set, plus the MSVC
  C++ headers, Windows SDK headers and libraries, and redistributable
  Microsoft runtime DLLs needed to compile the project.
- **Portable GUI launcher.** `RedemptionRecomp-GUI.exe` has a revolver icon and
  a small form for the game source, optional title update, work folder, and
  Release or RelWithDebInfo configuration. It shows the full codegen and build
  log, copies the runtime DLLs beside the built executable, and gives clear
  messages for invalid paths and missing files.
- **Inherited v1.0.0 features.** 60 FPS mode on TU9, the optional Xenos
  performance patch and build helper, the repeatable smoke and town tests, and
  Release build support. See the v1.0.0 pre-release for the original test
  results and background.

## Validation

| Check | Result |
| :--- | :--- |
| Release ZIP integrity | `testzip()` returned no error; 8,483 files |
| Extracted package check | `--check` exited 0 and found the bundled tools, template, CMake, and portable sysroot |
| ISO and raw TU9 inputs | Real game ISO and raw `tu00000001_00000000` package extracted `default.xex` and `default.xexp` with the expected SHA-256 hashes |
| Existing inputs | Extracted game folder and `default.xexp` inputs still resolve |
| Work-folder safety | Extracted files replace earlier hard-linked files without changing the source files; build setup reached codegen with the extracted assets |
| GUI and packaged README | GUI layout builds; packaged `README.txt` contains the ISO steps and Release or RelWithDebInfo section |

A full compile from the ISO through the GUI was not run for this package.
The real ISO and raw TU9 package were checked through extraction, hash
verification, and build setup to codegen.

## Notes and limits

- The GUI package tests compilation and does not change the files in the
  package. The first build can take a few minutes.
- The published `2AAB34E2` TU9 package has a defective `patch0_xenon.rpf`.
  That file is needed only to run the game, not to compile it. To run the
  game with TU9, replace `patch0_xenon.rpf` with the repaired copy from the
  sister `2EA6AF6D` TU9 package.
- The package includes Microsoft headers, libraries, and redistributable
  runtime DLLs from the build machine. Microsoft's license terms apply to
  those files. See `PROVENANCE.md`.
- Source builds need Visual Studio 2026 C++ build tools with the Windows SDK
  to collect the Microsoft files for the release ZIP. Debug builds still need
  the developer Visual Studio setup.

## License and provenance

Project code and documentation are under the BSD 3-Clause License in
`LICENSE`. The ReXGlue SDK is under the BSD 3-Clause License and includes
portions derived from Xenia; builds of the patched Xenos module keep those
notices. See `PROVENANCE.md` for clean-room notes and third-party details.
The previous v1.0.1 and v1.0.0 release notes are on their GitHub releases.

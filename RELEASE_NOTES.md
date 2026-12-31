# RedemptionRecomp v1.0.1

Release date: December 31, 2026

This is the first stable release of RedemptionRecomp with a ready-to-use
Windows GUI compilation package. It is a boot test for ReXGlue 0.16.1 with
Title Update 9 (TU9), not a complete game port. No game files are included.
You must supply your own legally obtained Xbox 360 disc and TU9 package.

## Download

- `RedemptionRecomp-GUI-win-amd64.zip`
- Size: 180,616,309 bytes (172.2 MB), 8,483 files
- SHA-256: `4edfb5626ea222128e28946cee0eb4815f710871b5b260bd0f9cb0a29d6f21f6`

Extract the ZIP to a writable folder and run `RedemptionRecomp-GUI.exe`.
No Visual Studio installation is needed.

## Highlights

- **No Visual Studio needed.** The ZIP bundles a minimal Clang 23.1.7,
  Ninja 1.13.2, CMake 4.5.1, and ReXGlue SDK 0.16.1 tool set, plus the MSVC
  C++ headers, Windows SDK headers and libraries, and redistributable
  Microsoft runtime DLLs needed to compile the project.
- **Portable GUI launcher.** `RedemptionRecomp-GUI.exe` has a revolver icon
  and a small form for the game folder, optional `default.xexp` title update
  patch, work folder, and Release or RelWithDebInfo configuration. It shows
  the full codegen and build log, copies the runtime DLLs beside the built
  executable, and gives clear messages for invalid paths and missing files.
- **Build checks.** Cancel stops the running build. Closing the window during
  a build asks for confirmation first. The release package includes a
  self-contained `README.txt` with TU9 patch notes.
- **Inherited v1.0.0 features.** 60 FPS mode on TU9, the optional Xenos
  performance patch and build helper, the repeatable smoke and town tests,
  and Release build support. See the v1.0.0 pre-release for the original
  test results and background.

## Validation

| Check | Result |
| :--- | :--- |
| Release ZIP integrity | `testzip()` returned no error; 8,483 files |
| Extracted package check | `--check` exited 0 and found the bundled tools, template, CMake, and portable sysroot |
| GUI Release build | Passed from the extracted package; produced `RedemptionRecomp.exe` and copied 11 runtime DLLs |
| Frozen CLI RelWithDebInfo build | Passed from an extracted package in a folder path with spaces; copied 11 runtime DLLs |
| Archive and GUI checks | Final ZIP checksum matched; the repository GUI and extracted GUI showed the revolver icon |

The Release and RelWithDebInfo builds used the bundled compiler with explicit
bundled include and library paths, and copied the bundled runtime DLLs. A
clean PC with Visual Studio removed was not available for testing, so the
no-Visual-Studio claim was checked with those explicit paths and a direct
`lld-link` test using only the bundled libraries.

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
The previous v1.0.0 pre-release notes are on the v1.0.0 GitHub release.

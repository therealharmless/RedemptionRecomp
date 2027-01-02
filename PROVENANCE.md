# Provenance and Clean-Room Notes

RedemptionRecomp is a clean-room ReXGlue boot test. It uses only source code and
documentation written for this project, the public ReXGlue SDK, and the user's
own game files. No leaked source code, extracted game data, or third-party
recompilation output is included.

## What is in this repository

- Build files, host hooks, PowerShell helpers, and documentation.
- Verification hashes and small text notes about the tested disc and title update.
- No disc image, Xbox 360 executable, RPF archive, title update package, generated
  C++, build output, or game logs.

`boot-test/RESULTS.md` and `boot-test/INPUTS.md` record the test inputs. The
SHA-256 values identify the user's own legally obtained files; they are not a
license to download or share those files.

## Generated code and game data

ReXGlue reads `boot-test/assets/default.xex` (and the optional `default.xexp`
patch) on the user's machine and writes C++ to `boot-test/generated/`. That
output is ignored by Git and is not covered by this repository's license. It
comes from the user's game executable, so treat it as private.

Xbox 360, Red Dead Redemption, Undead Nightmare, and related names and assets
belong to their respective owners. This project does not grant rights to them.

## Third-party tools and references

- ReXGlue SDK 0.16.1 is an external build dependency. Its SDK libraries and
  runtime use the BSD 3-Clause License (with portions derived from Xenia). The
  `rexglue` command-line tool as a whole is GPL-2.0-or-later because it includes
  the GNU binutils PowerPC disassembler; titles built with the SDK do not link
  that tool code. The SDK is downloaded into `tools/rexglue-sdk/` and is not
  committed.
- LLVM/Clang, Ninja, SDL3, and the other runtime DLLs are external tools or
  dependencies. They are not committed here. Their own licenses apply.
- The GUI release ZIP also bundles a minimal set of Microsoft C++ headers,
  Windows SDK headers and libraries, and distributable Microsoft runtime DLLs.
  Those files come from the build machine's Visual Studio Build Tools and
  Windows SDK and are not committed to this repository. Microsoft's license
  terms apply to them.
- `reference/gtav-recomp` was cloned for reading only and is ignored by Git. No
  code from it was copied into this repository.
- `tools/rexglue-sdk/win-amd64/include/rex/` is the public SDK header tree used
  to build the host hook. It is not part of this repository.

## Xenos performance patch

`patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` contains original changes for
this project to the ReXGlue 0.16.1 Xenos GPU source under `src/gpu/xenos`. It
adds no new third-party code. ReXGlue SDK 0.16.1 is under the BSD 3-Clause
License and contains portions derived from Xenia; a DLL built from the patched
SDK source is a BSD 3-Clause derivative and keeps the ReXGlue and Xenia notices.
The patch and the patched DLL are not game data. The DLL is not committed here;
`tools/build_xenos_patch.ps1` builds it from a user-supplied full SDK source
checkout and copies it beside the local build.

## 60 FPS hook

The swap-target value used by the `SetSwapTarget60` host hook is the same
one-byte change published in the community Xenia RDR1 "Unlock FPS" patch
(`0x82C1F5BF`: `2` to `1`). The hook code in
`boot-test/src/RedemptionRecomp_hooks.cpp` is original project code; no Xenia
source code is copied. The optional F5 Display tab `FpsUnlockSkipFrameWait`
hook uses the same branch target as the patch's second change (`0x823C5784` to a
branch to `0x823C57CC`, bytes `0x48000048`), but applies it only to the game's
15 ms frame-limiter sleep call at `0x82356C04`. Other `Sleep(0)` yields stay in
place so the input thread does not starve the UI thread. The option is off by
default. The Display tab saves its options
through the existing ReXGlue settings config (`mod_menu.fps_unlock` plus the
existing `gpu.vsync` and `gpu.frame_limit` keys); no new third-party code is
used. The hooks are compiled into the user's private generated build and are not
game assets.

## License scope

Unless a file says otherwise, the source code and documentation in this
repository are licensed under the BSD 3-Clause License in `LICENSE`. That
license does not cover game files, title updates, generated code, external SDKs,
or tools.

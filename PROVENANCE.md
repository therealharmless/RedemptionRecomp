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
- `reference/gtav-recomp` was cloned for reading only and is ignored by Git. No
  code from it was copied into this repository.
- `tools/rexglue-sdk/win-amd64/include/rex/` is the public SDK header tree used
  to build the host hook. It is not part of this repository.

## License scope

Unless a file says otherwise, the source code and documentation in this
repository are licensed under the BSD 3-Clause License in `LICENSE`. That
license does not cover game files, title updates, generated code, external SDKs,
or tools.

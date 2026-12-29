# RedemptionRecomp Tools — Step 0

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

## Notes for Step 1 and Step 2

- For CMake with Ninja, pass `-DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl` if the preset does not select Clang itself.
- Reference clone: `RDR1Recomp/reference/gtav-recomp` is a clone of `andrewnakas/gtav-recomp` at commit `2a76184f563e4b604a88bea8eeed1334e77f3220` (November 3, 2026). Use it for reading only. Step 0 of `BOOT_TEST_PLAN.md` is now complete.
- Do not commit `tools/llvm`, `tools/ninja`, or `tools/rexglue-sdk`. They are large downloaded tools.

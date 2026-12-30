# RedemptionRecomp v1.0.0 (pre-release)

Pre-release date: December 30, 2026

This is the first source-only pre-release of RedemptionRecomp. It is a boot
test for ReXGlue 0.16.1 with Title Update 9 (TU9), not a complete game port.
No game files, generated C++, executables, DLLs, logs, or build output are in
this release.

## Highlights

- **60 FPS mode on TU9.** The `SetSwapTarget60` host hook changes the game's
  swap target at guest address `0x82C1F5BC` from `2` to `1` (the same value as
  the community Xenia Unlock FPS patch, byte `0x82C1F5BF`). It uses the game's
  normal 60 Hz time step and default vsync. No extra flag or toggle is needed.
  The guard leaves the base executable unchanged.
- **Optional Xenos performance patch.**
  `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` changes 11 files under
  ReXGlue 0.16.1 `src/gpu/xenos` (536 insertions, 46 deletions). It adds
  render-target update fast paths, vertex fetch and texture cache work
  reduction, and shared-memory copy changes. `tools/build_xenos_patch.ps1`
  applies the patch to a full SDK source checkout and builds the D3D12 module.
- **Repeatable town test.** `tools/run_town_test.ps1` now always sends A taps
  for the fixed intro-skip window (default 16 s), supports `-ExtraArgs`, and
  keeps the 300 s schedule with CPU samples and the town workload check.
- **Release build.** The `win-amd64-release` preset builds
  `boot-test/out/build/win-amd64/Release/RedemptionRecomp.exe`.

## Validation

| Check | Result |
| :--- | :--- |
| TU9 30 FPS town baseline (`town300-20261230-205029`) | Scene check pass; last 600 frames mean 29.458 FPS, median 29, frame time mean 33.33 ms |
| 60 FPS final town run (`final60-20261230-214747`) | **Completed**, exit 0, 303.3 s; scene check pass (8,385.3 draw calls, 8,271,656 vertices); last 600 frames mean **59.373 FPS**, median **60**, mean frame time **16.75 ms**, min 29, max 64 |
| 60 FPS final town CPU samples | Working set 1,366.5 MB; 60 threads; about 222% process CPU; top thread delta 16.219 s over 20.4 s |
| Helper Xenos builds (`build_xenos_patch.ps1`) | Pass end to end on full ReXGlue v0.16.1 with all submodules: Release (265 steps, 3,014,144-byte DLL) and RelWithDebInfo (265 steps, 3,353,088-byte `rexgpu-xenos-d3d12rd.dll`); DLL copies matched build output |
| Helper-built RelWithDebInfo town run (`officialrd-20261230-222726`) | **Completed**, exit 0, 303.4 s; scene check pass (8,791.8 draw calls, 8,224,749 vertices); last 600 frames mean **56.852 FPS**, median **59**, mean frame time **18.11 ms**, min 29, max 64; log identical to `final60` after normalization; lower mean matches 52 slow frames vs 3 and +4.8% draw calls |
| 60 FPS title check | Last 600 frames mean 59.52 FPS, median 60; `sync_interval=1`, `tearing=0` |
| Release 243-step build | Pass; output 61,568,000 bytes |
| Patched Release Xenos DLL | Pass; 2,938,880 bytes; imports and exports match the stock module |
| Release town run (`release60-20261230-214130`) | Reached Armadillo Station; title HUD 60 FPS / 16.5 ms; town HUD 60 FPS / 16.8 ms and 58 FPS / 16.1 ms; 0 log errors. The script summary is marked failed only because Release builds omit ReXGlue performance counters, so no CSV or exit limit was available. |
| Town script default dry run | Pass; default 16 s intro skip and 175 s town wait |

Full numbers and test logs are recorded in `boot-test/RESULTS.md` sections 6.11
to 6.14. The 60 FPS town run used the RelWithDebInfo build with the 60 FPS hook
and patched Xenos module. The helper-built RelWithDebInfo Xenos DLL passed the
same scene check and had identical normalized log output; its mean FPS varied
with the town workload (56.852 vs 59.373; section 6.14). The Release build has
the same hook and patched module, but ReXGlue SDK 0.16.1 compiles performance
counters out of Release, so only RelWithDebInfo and Debug builds can collect the
town counters.

## Known limits

- You must supply your own legally obtained Xbox 360 disc and TU9 package. The
  repository has no game data.
- The published `2AAB34E2` TU9 package has a defective `patch0_xenon.rpf`. Use
  `tools/prepare_tu9.py` or `boot-test/title-update/tu9-altpatch` to pair the
  `2AAB34E2` executable patch with the `2EA6AF6D` RPF6 archive. See
  `boot-test/RESULTS.md` section 5.3.
- DLC and Undead Nightmare do not work with this setup; the game tolerates the
  missing DLC files.
- The Vulkan backend fails before the title screen with a mip-linear assertion.
  Direct3D 12 is the working backend.
- The 60 FPS mode was tested on TU9 only. There is no >60 FPS target; the Xenia
  patch's extra sleep-skip change is not included. Frames over 16.7 ms fall to
  the next vsync step (about 30 FPS), so the mean is below 60 on busy frames.
- Audio output was confirmed by loopback capture only; listening with human ears
  was not checked.
- `tools/build_xenos_patch.ps1` needs a full ReXGlue v0.16.1 checkout with all
  submodules and a Windows 10/11 SDK (the script finds `fxc.exe` itself when it
  is not on PATH). A follow-up check on `main` ran the helper end to end against
  ReXGlue v0.16.1 with all submodules: patch apply, SDK configure, the Release
  and RelWithDebInfo builds, and the DLL copies all passed. The helper-built
  RelWithDebInfo DLL also passed the 300 s town test with the same scene check
  and identical normalized log output (section 6.14). The `v1.0.0` tag source
  archive keeps the earlier script revision; use `main` for the fixed helper.

## Build and run

Follow `README.md` to prepare TU9 files, run `rexglue codegen`, build Debug,
RelWithDebInfo, or Release, and start the game. The optional Xenos patch build
command is:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\build_xenos_patch.ps1 -SdkSource C:\src\rexglue-sdk
```

The SDK source must be a full ReXGlue v0.16.1 checkout with all submodules
initialized. Add `-Config RelWithDebInfo` to build and copy
`rexgpu-xenos-d3d12rd.dll`. The helper copies only the built Xenos module into
the local build folder; it does not change `tools/rexglue-sdk`.

## Checksums

```text
f2d7605b48a911f7638a3c733e49601c07b655124a1a394b403712f367bd55cd  patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch
656948fbae97f939914da6d6b68496fda40b6f26bb0dbc02fab3efe454ee3a58  built Release rexgpu-xenos-d3d12.dll (not shipped)
bcc454146a5d1ecb50109840393a479c7569a0a0cb9d7e3a1b4ac0f813bb6b09  built Release RedemptionRecomp.exe (not shipped; contains game-derived code)
a13bca64ca96d962b7067ae7f717412ccf505c1bf8cfc1502b959a6dd082c5de  helper-built RelWithDebInfo rexgpu-xenos-d3d12rd.dll used in officialrd town test (not shipped; build stamp changes the hash)
```

## License and provenance

Project code and documentation are under the BSD 3-Clause License in `LICENSE`.
The ReXGlue SDK is under the BSD 3-Clause License and includes portions derived
from Xenia; builds of the patched Xenos module keep those notices. See
`PROVENANCE.md` for clean-room notes and third-party details.

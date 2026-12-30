# Boot Test Results

**Project:** RedemptionRecomp
**Base input:** original Xbox 360 release, Title ID `5454082B`, Media ID `2AAB34E2`
**Title update:** Title Update 9, Media ID `2AAB34E2`, file `tu00000001_00000000`
**SDK:** ReXGlue 0.16.1
**Compiler:** Clang 23.1.7
**Date:** December 29, 2026

## Status: TU9 boot test PASS with a confirmed packaging-defect workaround; base D3D12 hang not seen under TU9

| Gate | Result | Notes |
| :--- | :--- | :--- |
| CMake configure | PASS | Clang 23.1.7, Ninja Multi-Config, ReXGlue 0.16.1 |
| TU9 executable hash check | PASS | `1A284CDE0A9F0CF8` matches the Xenia patch DB TU9 entry; see section 5.2 |
| TU9 translation | PASS | Version `0.0.9.1`; 475 files written in 12.8 s; see section 5.4 |
| TU9 build | PASS | Exit code 0; linked `out/build/win-amd64/Debug/RedemptionRecomp.exe` (84,202,496 bytes) |
| TU9 runtime | PASS | Uses working update folder `title-update/tu9-altpatch` because of the defective `patch0_xenon.rpf` in the published package |
| TU9 menu, intro, town | PASS | Main menu, save load, ferry/dock intro, Armadillo Station town gameplay, pause menu, and gameplay resume; no GPU hang |
| Xenia package check | CONFIRMED DEFECT | Unmodified `2AAB34E2` package stops at "Disc Read Error"; control package with its `default.xexp` and the `2EA6AF6D` RPF6 archive reaches the TU9 title screen; see section 5.6 |
| Base boot test (no TU9) | PASS | Sections 1–4 record the earlier base-only run and its D3D12 `DEVICE_HUNG` blocker |

## Base run (no title update)

### 1. Translation

- Input: `assets/default.xex`, 17,678,336 bytes.
- ReXGlue read: Title ID `5454082B`, Media ID `2AAB34E2`, version `0.0.0.1`, file time `2010-04-21 20:56:18 UTC`.
- Output: 475 written files, 0 unchanged, 0 deleted.
- Generated tree: 478 files total (235 `.cpp`, 237 `.h`, plus list/stamp files), 248 MB.
- Time: 12.9 seconds.
- Log: `logs/codegen.log`.
- Result: no errors, warnings, missing functions, or unresolved branches in the log.

### 2. Build

- Command: `cmake --build --preset win-amd64-debug -j 6`.
- Time: 95 seconds.
- Result: exit code 0. Linked `out/build/win-amd64/Debug/RedemptionRecomp.exe` (84,047,360 bytes) and copied the runtime DLLs.
- Warnings: 1,079 Clang `-Wpass-failed` loop-vectorization warnings from `simde/x86/avx.h`. No build errors.
- Log: `logs/build.log`.

### 3. First launch

#### Default run (no override)

- Command: `out/build/win-amd64/Debug/RedemptionRecomp.exe --title.game_root=assets`.
- Process stayed alive for 20 seconds until the test timeout, but no frame was confirmed.
- The runtime and GPU initialized, but the title loop hit:
  - `BaseHeap::AllocFixed over the title memory budget` (70 times)
  - `Thread creation failed: C0000017` (70 times)
- Log: `logs/first-run.log`.

#### Run with `--runtime.title_memory_mb=0`

- Default title memory cap is 480 MiB. Setting `runtime.title_memory_mb=0` removes the cap.
- Command: `out/build/win-amd64/Debug/RedemptionRecomp.exe --title.game_root=assets --runtime.title_memory_mb=0`.
- Memory and thread errors did not appear.
- GPU log: translated 234 shaders and created 176 graphics pipelines.
- The window opened at 1920x1080 and showed the Rockstar Games logo, then the Red Dead Redemption title screen with `Press START` at 30 FPS (33.0–33.3 ms) on Direct3D 12 with an AMD Radeon RX 7800 XT.
- The process stayed alive until stopped after the screenshot. No fatal errors appeared, and no game process was left running.
- Screenshot: `logs/first-frame.png` (title screen).
- Log: `logs/first-run-visible.log`.

### 4. Menu and intro follow-up test (base run)

#### Launch and keyboard setup

- Command: `out/build/win-amd64/Debug/RedemptionRecomp.exe --title.game_root=assets --runtime.title_memory_mb=0 --hid.mnk_mode=true`.
- `hid.mnk_mode=true` makes the keyboard act as an Xbox controller. It is off by default.
- Keys used: `Return` = Start, `Space` (or `Semicolon`) = A, `Backspace` (or `Quote`) = B.
- Short synthetic key presses were often missed. Holding keys for 500–700 ms worked.
- Log: `logs/menu-run.log` (69 MB, 437,853 lines; most lines are repeated errors after the GPU hang).

#### What loaded

1. The title screen showed `Press START`. `Return` opened the main menu: Xbox LIVE Multiplayer (X), Downloadable Content (Y), Single Player (A).
2. `Space` (A) on Single Player showed the alert: "A Red Dead Redemption single player save could not be found. What would you like to do?" with Continue Without Saving (X), Create A New Save Game (A), and Retry (B).
3. `Space` (A) on Create A New Save Game succeeded. Save files were created under `out/build/win-amd64/Debug/user/B13EBABEBABEBABE/5454082B/00000001/` (`RDR2SAVE0.SAV`, `RDR2MPSAVE.SAV`, and headers).
4. The intro loaded and played: first the riverboat scene (`logs/intro-ferry.png`, 14 FPS / 66.3 ms), then John Marston and two men walking on the dock (`logs/intro-dock.png`, 12 FPS / 101.3 ms).
5. After the intro, the town gameplay scene was visible behind an open in-game pause menu (MAP, WEAPONS, OUTFITS, JOURNAL, OPTIONS, STATS, MULTIPLAYER, SOCIAL CLUB, LEADERBOARDS, GAME). Screenshot: `logs/gameplay-pause.png` (12 FPS / 98.9 ms).

#### Next blocker in the base run: D3D12 device hang (TDR) when town gameplay resumes

- At 20:31:55, the paused town scene was visible and stable. `Backspace` (B) was pressed to close the pause menu. The GPU then hung.
- At `20:32:02.824`, ReXGlue logged:
  - `C gpu t22092 Graphics device lost (probably due to an internal error)`
  - `E gpu t22124 D3D12 device removed: HRESULT 0x887A0006, DEVICE_HUNG (TDR, GPU command took too long)`
- Then `152` lines of `IssueSwap: BeginSubmission failed` and many repeated draw errors followed. The most frequent error was `PM4_DRAW_INDX_2(1, 1, 2) failed in the driver (major_mode=0, explicit_major=0, path_select=0, tess_mode=1, edram_mode=4)` (61,896 times), with other `PM4_DRAW_INDX` variants and `edram_mode=4/5/6`.
- At `20:32:12.053`, the crash handler logged `==== RedemptionRecomp crash report, rexglue 0.16.1 ====` with exception `BREAKPOINT (0x80000003)` at `ucrtbased.dll+0x00084ce5` on thread `t22092`. Stack frames include `rexgpu-xenos-d3d12d.dll+0x001af690`, `+0x001b01ed`, `+0x001bac59`, `+0x001b713d`, `+0x00180da1`, `+0x0022150a`, and `+0x001aeade`. The window closed and the process exited.
- Earlier non-fatal GPU warning at `20:29:40.309`: `TextureCache: a draw binds a 2D texture (fetch constant 0) to a 1D fetch instruction, and the console takes the dimension of the fetch constant`. It did not stop the intro, but may relate to rendering problems.
- Frame rate during the intro and town pause scene was 12–14 FPS (66–101 ms).
- No title update was used. `game:\patch0_xenon.rpf` was missing. Audio was not checked.

## 5. Title Update 9

### 5.1 Source package and extracted files

- Copied `D:\RedDeadRedemption_TU9\Title Update 9 - Media ID 2AAB34E2\5454082B\000B0000\tu00000001_00000000` to `title-update/tu00000001_00000000`.
- Package: STFS title update, 7,081,984 bytes, SHA-256 `498ac52d10a64ba4bbdd99246301bc0037240fd98c19265de0e32bf54bbb7105`.
- It contains:
  - `default.xexp`: 4,376,576 bytes, SHA-256 `5db35c28cb85990f3679bc5cda93955cc1253b8d90beb6e3cdae9ea68f92ce9f`
  - `dlcpatch0_xenon.rpf`: 1,079,296 bytes, SHA-256 `dbd1c594ad4b930719338750a8ec5c98e9a968c04e1800d2c964204de19837fe`
  - `patch0_xenon.rpf`: 26,200 bytes, SHA-256 `d05a997b372a9a83f6f85974394d81dd95b6e48c24d42cb5dfe4b7c6797323e3`
- Extracted the package to `title-update/tu9/` and installed its `default.xexp` at `assets/default.xexp` (SHA-256 matches above). ReXGlue 0.16.1 applies `default.xexp` beside `default.xex` automatically.
- The D: copy matches the Digiex TU9 download (`RedDeadRedemption_TU9.zip`) byte-for-byte.
- Also copied the sister TU9 package for Media ID `2EA6AF6D`, `tu00000005_00000000`, to `title-update/tu00000005_00000000` (7,081,984 bytes, SHA-256 `2983173dfb35c662493cc891b280cdead42438fd28d75de10389b85eef7be8ee`). It also matches the Digiex download.

### 5.2 TU9 executable hash verification

- Applying `default.xexp` logs `XEX patch applied successfully, base version 0.0.0.1, new version 0.0.9.1`.
- Codegen reads Title ID `5454082B`, Media ID `2AAB34E2`, Version `0.0.9.1`, file time `2014-05-10 03:21:02 UTC`.
- Xenia patch DB hash method used: `XXH3_64bits` over guest pages `0x82210000..0x82F40000` (64 KB pages 33..243) after rewriting in-code kernel import thunks to 16 bytes `44 00 00 42 4E 80 00 20 60 00 00 00 60 00 00 00` (`sc 2; blr; nop; nop`).
- TU9 result: `1A284CDE0A9F0CF8`, matching `5454082B - Red Dead Redemption (Original, NTSC, TU9).patch.toml` (Media ID `2AAB34E2`).
- Base `default.xex` result: `94A999EAFF6AB07B`, matching the original NTSC patch DB entry.
- Dumped code-page digests: TU9 `D0EBF7C6B4A968D9619B9A6557B561112B924320` (`logs/tu9-dump-run.log`); base `80A4C9CA137D8A0B8C98F691BD23814678B75936` (`logs/base-dump-run.log`).

### 5.3 `patch0_xenon.rpf` anomaly and working update folder

- The official `2AAB34E2` package's `patch0_xenon.rpf` is only 26,200 bytes and starts with `85 43 53 52 00 00 00 02 80 00 00 00 80 00 00 15`. It is RSC-style, not `RPF6`.
- Its STFS chain is blocks 1334..1340 (7 blocks), and the STFS block SHA-1 hashes match the block data. The STFS container is valid and authentic as published.
- The same package also has allocated STFS chain blocks 1341..1705 (365 blocks) that are byte-identical to blocks 1341..1705 of the `2EA6AF6D` package's `patch0_xenon.rpf`. In the `2AAB34E2` directory entry, `patch0_xenon.rpf` lists only 7 valid/allocated blocks, start 1334, length 26,200, so those 365 blocks are orphaned.
- The `2EA6AF6D` package's `patch0_xenon.rpf` is 1,523,712 bytes and starts with `52 50 46 36 00 00 01 17 00 00 00 00 ff ff ff fd` (`RPF6`). Its STFS chain is blocks 1334..1705 (372 blocks). SHA-256: `238f252f7ca10f0b998fcaa393cf4dacfb22ee87a29dcdab29967cbbdcb2426d`.
- Running the TU9 executable with the unmodified `2AAB34E2` package or its extracted folder: the game reads 16 bytes of `UPDATE:\patch0_xenon.rpf`, closes the file, then calls `XamShowDirtyDiscErrorUI`. Evidence: `logs/menu-tu9-stfs-trace.log`, `logs/menu-tu9-folder.log`, `logs/menu-tu9-run.log`.
- Running without `patch0_xenon.rpf` fails with `NtCreateFile failed path='UPDATE:\patch0_xenon.rpf'` and dirty disc (`logs/tu9-test-nopatch0.log`).
- Working boot-test update folder `title-update/tu9-altpatch/`:
  - `default.xexp` from the main `2AAB34E2` TU9 package (SHA-256 `5db35c28...`).
  - `dlcpatch0_xenon.rpf` from the main `2AAB34E2` TU9 package (SHA-256 `dbd1c594...`; identical in both TU9 packages).
  - `patch0_xenon.rpf` from the `2EA6AF6D` TU9 package, the valid 1,523,712-byte RPF6 archive (SHA-256 `238f252f...`).
- With this folder, ReXGlue applies the TU9 executable patch, tolerates the missing `UPDATE:\patch1_xenon.rpf`, and reaches the title screen (`logs/tu9-test-altpatch.log`).
- Independent Xenia testing in section 5.6 confirms that the `2AAB34E2` `patch0_xenon.rpf` is a packaging defect, and that the `2EA6AF6D` RPF6 archive is the correct replacement.

### 5.4 TU9 codegen and build

- Codegen log: `logs/codegen-tu9.log`.
  - ReXGlue applied the TU9 patch: base version `0.0.0.1`, new version `0.0.9.1`.
  - Input reported as Title ID `5454082B`, Media ID `2AAB34E2`, Version `0.0.9.1`, file time `2014-05-10 03:21:02 UTC`.
  - Result: 475 written, 0 unchanged, 0 deleted; `Done in 12.8s`.
- Build log: `logs/build-tu9.log`.
  - ReXGlue confirmed the generated module was up to date.
  - Final build compiled `src/main.cpp` and linked/copied runtime files with exit code 0.
  - Executable: `out/build/win-amd64/Debug/RedemptionRecomp.exe`, 84,202,496 bytes (81 MB).
  - `src/main.cpp` is the original six-line `TitleApp` wrapper for the boot test.

### 5.5 TU9 menu, intro, and town retest

- Launch command:

```text
out/build/win-amd64/Debug/RedemptionRecomp.exe --title.game_root=assets --runtime.title_memory_mb=0 --hid.mnk_mode=true --hid.background_input=true --hid.keybind_start=LMB --hid.keybind_a=RMB --hid.keybind_b=MMB --title.update_root=title-update/tu9-altpatch --log.level=debug > logs/tu9-menu-run.log 2>&1
```

- The base-run save in `out/build/win-amd64/Debug/user/B13EBABEBABEBABE/5454082B/00000001/` was present and reused.
- Short keyboard taps were missed under ReXGlue, so the keyboard/mouse pad was configured with `Start=LMB`, `A=RMB`, `B=MMB` and held mouse presses (~650 ms) were sent through the desktop control tools.
- Steps and results:
  1. Title screen showed `Press START` at 25 FPS (34.5 ms), with the TU9 patch active (`0.0.9.1`). Screenshot: `logs/tu9-title.png`.
  2. Start opened the main menu: Xbox LIVE Multiplayer (X), Downloadable Content (Y), Single Player (A). Screenshot: `logs/tu9-menu.png`.
  3. A on Single Player opened a game selection screen: Red Dead Redemption and Undead Nightmare, Back (B) and Accept (A). This screen did not appear in the base run and appears with the TU9 DLC patch file present. Screenshot: `logs/tu9-game-select.png`.
  4. Accept loaded the existing save. The intro played: ferry (`logs/tu9-intro-ferry.png`), dock (`logs/tu9-intro-dock.png`), then credits/train, and reached Armadillo Station gameplay with the minimap and objective tip visible (`logs/tu9-town-gameplay.png`). Observed frame rate in town/pause was 12–15 FPS (83.7–96.8 ms); the ferry screenshot showed 12 FPS (89.7 ms).
  5. Start in town opened the in-game pause menu: MAP, WEAPONS, OUTFITS, JOURNAL, OPTIONS, STATS, MULTIPLAYER, SOCIAL CLUB, LEADERBOARDS, GAME. Screenshot: `logs/tu9-town-pause.png` (13 FPS / 83.9 ms).
  6. B closed the pause menu. Town gameplay resumed and kept running/rendering for more than one minute (`logs/tu9-town-resumed.png`).
- No `Graphics device lost`, no `HRESULT 0x887A0006` / `DEVICE_HUNG`, no crash report, and no error-level lines appeared in `logs/tu9-menu-run.log` (1,301 lines). The base run's D3D12 hang did not reproduce under TU9 in this test.
- Remaining non-fatal messages in the TU9 run:
  - `SDL GameControllerDB: file '...gamecontrollerdb.txt' does not exist.`
  - `unimplemented: XFileSectorInformation`
  - `NtCreateFile failed path='UPDATE:\patch1_xenon.rpf'` — tolerated; that archive is not in the update folder.
  - `NtCreateFile failed path='game:\dlcpatch0_xenon.rpf'` and `UPDATE:\dlcpatch1_xenon.rpf` — tolerated; the DLC patch file is loaded from `UPDATE:`.
  - `XMA: Write to unknown register (0601) value 00000002` (audio was not checked).
  - `TextureCache: a draw binds a 2D texture (fetch constant 0) to a 1D fetch instruction, and the console takes the dimension of the fetch constant` (once at 22:06:35).

### 5.6 Independent Xenia check of the unmodified package

- Emulator: Xenia Canary `canary_experimental@9f27f985e` (Dec 24 2026), Direct3D 12.
- Installed the unmodified `2AAB34E2` package (SHA-256 `498ac52d10a64ba4bbdd99246301bc0037240fd98c19265de0e32bf54bbb7105`) at Xenia content path `content/0000000000000000/5454082B/000B0000/tu00000001_00000000`.
- Xenia loaded `GAME:\default.xex`, applied the TU9 executable patch (`base version 0.0.0.1, new version 0.0.9.1`), and reported module hash `1A284CDE0A9F0CF8`.
- The game resolved `patch0_xenon.rpf` inside the STFS package, then stopped on an in-game "Disc Read Error" dialog at 0.00 FPS. Screenshot: `logs/xenia-tu9-2aab34e2-disc-error.png`. Log: `logs/xenia-tu9-2aab34e2-disc-error.log`.
- Base control: with the `2EA6AF6D` package installed, Xenia skipped it for signature mismatch and reached the base title screen (`0.0.0.1`) at 30.06 FPS. Screenshot: `logs/xenia-base-title-no-tu.png`. Log: `logs/xenia-base-skip-alt-update.log`.
- Fixed control: an emulator-only, unsigned repack of the `2AAB34E2` package kept its `default.xexp` and `dlcpatch0_xenon.rpf` and used the full 372-block `2EA6AF6D` RPF6 archive for `patch0_xenon.rpf`. Xenia applied the TU9 patch (`1A284CDE0A9F0CF8`), read `patch0_xenon.rpf` without error, and reached the TU9 title screen (`0.0.9.1`) at 29.98 FPS. Screenshot: `logs/xenia-tu9-control-title.png`. Log: `logs/xenia-tu9-control-title.log`.
- STFS comparison: both packages have 1,706 total blocks and all blocks 2..1705 allocated. The `2AAB34E2` file table records `patch0_xenon.rpf` as 7 blocks (26,200 bytes) starting at block 1334, with all block hashes valid. Those 7 blocks contain an RSC-style file (`85 43 53 52...`), while the other 365 allocated blocks (1341..1705) and their hash entries are byte-identical to blocks 1341..1705 of the `2EA6AF6D` RPF6 archive. The missing first 7 blocks (1334..1340) are the RPF6 header and directory.
- Result: the failure is caused by the `2AAB34E2` package's `patch0_xenon.rpf` payload, not by Xenia or by ReXGlue. The `2EA6AF6D` `patch0_xenon.rpf` supplies the correct RPF6 header plus the same archive tail already allocated in the `2AAB34E2` package. Using it in `title-update/tu9-altpatch` is safe for the boot test.

## 6. Follow-up checks (repeatable tests, tools, audio, DLC, hooks)

### 6.1 Repeatable test, project hook, and long session

- Added the first host hook in `boot-test/src/RedemptionRecomp_hooks.cpp`. It wraps the guest entry `0x823D97F0` (`xstart`) with `REX_HOOK_RAW`, logs `RedemptionRecomp: xstart hook entered`, and calls `__imp__xstart(ctx, base)`. The line appeared once in each run (line 319 of both TU9 logs).
- Added `tools/run_smoke_test.ps1`. Dry runs passed for both `tu9` and `base`; they validated files, printed the exact arguments, and did not launch a process. The script was later run end to end for TU9 and base; see section 6.10.
- TU9 D3D12 run A (launched 23:41:19): TU9 patch applied (`0.0.9.1`), title, main menu, game selection, save mount at 23:43:30, intro, Armadillo Station town, pause, and resume. The game ran more than 6 minutes after resume. Working set was 1,491.0 MB at 23:51:00 and 1,498.3 MB at 23:54:55. Log: 1,308 lines, 0 error/critical lines, 0 fatal patterns, 7 warnings. Town ran at 12 FPS (83 ms); the title screen ran at 20 FPS (50 ms). CPU was 69-77% in town and 100% at the title; GPU was 34-38% in town and 32% at the title.
- TU9 D3D12 run B (launched 00:00:01): same path, with save mount at 00:02:41. Credits ran at 27-30 FPS, then Armadillo Station town showed the autosave indicator and objective tip. Pause and resume passed. Log: 1,308 lines, 0 error/critical lines, 0 fatal patterns; working set 1,474.7 MB after resume. Town ran at 12 FPS (82-84 ms), CPU 71-77%, GPU 31-39%.
- Save compatibility: the base-run save `RDR2SAVE0.SAV` (74,951 bytes, 20:29) loaded in both TU9 runs. TU9 run B rewrote `RDR2OPTIONS.SAV` (347 bytes) at 00:08:36 with no save error.

### 6.2 Graphics stability and frame rate

- D3D12 TU9 was stable in both runs; the earlier base-run `DEVICE_HUNG` after closing the pause menu did not occur. Town stayed at 12 FPS (82-84 ms) on an RX 7800 XT at 1920x1080, with CPU at 69-77% (4725-4900 MHz) and GPU at 31-39%. The current Debug build is CPU-bound in town.
- Vulkan backend test (`--gpu.driver=vulkan`): `rexgpu-xenos-vulkan` loaded and enumerated the AMD devices, but startup aborted before the title with `Assertion failed: !parameters.mip_linear` at `texture_cache.cpp:518` and a Visual C++ runtime dialog (`logs/vulkan-title.log`). D3D12 remains the working backend.
- Existing warnings were unchanged: one `XMA: Write to unknown register (0601)`, one 1D-fetch/2D-texture warning, and missing optional file warnings.

### 6.3 Audio pass

- Captured the default WASAPI loopback device for 8.0 seconds during TU9 town gameplay at 23:53:32 (48 kHz stereo). Result: peak 0.032585, RMS 0.002818, and 80/80 100 ms windows above 1e-4. This confirms that game audio reaches the system output; the 0601 XMA warning did not stop output. No audio error lines appeared. Human listening was not possible here.
- The capture used a temporary `pyaudiowpatch` install outside the repository; it was removed after the test.

### 6.4 DLC and save checks

- The TU9 working folder has `default.xexp`, `dlcpatch0_xenon.rpf`, and the repaired `patch0_xenon.rpf` (`tools/prepare_tu9.py` installs them from the supplied package). Both TU9 logs report missing `game:\dlcpatch0_xenon.rpf`, `UPDATE:\patch1_xenon.rpf`, and `UPDATE:\dlcpatch1_xenon.rpf`; the game tolerates these warnings.
- On the TU9 game selection screen, Red Dead Redemption is active and Undead Nightmare is greyed out and disabled. Selecting Red Dead Redemption works normally. DLC content is not available with this setup, and no crash came from the missing DLC or title-update files. Real DLC playback was not tested.

### 6.5 TU9 setup helper and second-source check

- `tools/prepare_tu9.py --check-only` exited 0, and a full write to a temporary folder exited 0. It verified both STFS package hashes, the STFS hash tables and file hashes, non-contiguous block chains, the `2EA6AF6D` `patch0_xenon.rpf` RPF6 archive, and the 365-block tail match. All six output hashes matched the expected values.
- No second independent TU9 package copy or real Xbox 360 hardware was available in this session. The web search tool was unavailable, and a lookup for the Xenia patch database path failed. Evidence remains the supplied package hashes, the structural match of the tail blocks, the Xenia reproduction and title-screen control, and the ReXGlue boot runs above.

### 6.6 Clean build and pinned tools

- A clean copy containing only project files (tracked plus new files, no ignored folders or private game data) built with existing local tools: codegen wrote 475 files in 13.8 s, configure exited 0, Debug build exited 0 with 0 errors (1,079 SIMDe warnings) and produced an 84,214,272-byte executable using TU9 `default.xex` and `default.xexp`. Logs were kept outside the repository in a temporary folder.
- `tools/setup_tools.ps1 -VerifyOnly` passed on the existing LLVM/Clang 23.1.7, Ninja 1.13.2, and ReXGlue SDK 0.16.1 folders. A fresh install of Ninja and the SDK into a temporary folder passed. The LLVM download URL returned HTTP 200 (275,136,225 bytes) and its pinned SHA-256 matched the script; the full LLVM download/extract branch was not repeated during this test. Windows `System32\tar.exe` is bsdtar 3.8.9 with libzstd, so `.tar.zst` extraction works.

### 6.7 Diagnostic report and privacy

- `tools/make_report.py` ran on TU9 run A's log: 1,308 lines, 7 warnings, 0 errors; it reported SDK 0.16.1, D3D12, GPU vendor/device IDs without names, audio format, TU9 `0.0.0.9.1`, startup hook seen, and warning signatures. Checks against host paths, user IDs, adapter names, and email/IP patterns found no private data in the output.

### 6.8 Input preset and provenance

- `tools/play.ps1` documents the tested keyboard pad (`Return`=Start, `Space`=A, `Backspace`=B, hold 0.5-0.7 s) and the `-MousePad` preset (LMB/RMB/MMB). Dry runs passed for TU9, base, and `-MousePad`; the script itself was not used to launch these runs.
- Added `LICENSE` (BSD 3-Clause for project code) and `PROVENANCE.md` (clean-room scope, game-data ownership, third-party components, ReXGlue SDK and GPL CLI note). The root `.gitignore` keeps game files, title updates, builds, logs, and tool folders out of git.

### 6.9 Base build and base stability run

- ReXGlue rejected the unpatched base `default.xex` when launched with the TU9 build at 00:12:08: `section digest ... 80A4C9CA...` did not match the generated code from `D0EBF7C6...`. This confirms that a base run needs code generated from the base executable.
- Added `tools/build_base_test.ps1`. It builds the base executable in the ignored `boot-test/logs/base-project` folder from the base `default.xex` with no `default.xexp`, and copies saves and shader cache from the main Debug build. The helper exited 0 and produced an 84,062,720-byte executable. The main TU9 build was not changed. `play.ps1 -Mode base -DryRun` and `run_smoke_test.ps1 -Mode base -DryRun` passed after this.
- Base D3D12 run (launched 00:17:17): title at 23 FPS (50 ms), CPU 41%, GPU 34%; Start, main menu (Single Player / Xbox LIVE Multiplayer / Downloadable Content), A, main-menu `patch0_xenon.rpf` lookup warning, save loaded directly, intro cutscene and credits, then Armadillo Station town gameplay at 00:26:33. Town: 12 FPS (82-83 ms), CPU 68-77%, GPU 36-41%, peak working set 1,474.6 MB. The title screen had no TU9 patch, as expected.
- Pause and resume: Start during the intro cutscene paused with the `Continue` prompt; Start resumed rendering. In town, Start opened the pause menu with MAP selected; B closed it and returned to gameplay. The game stayed responsive for more than 2 minutes after closing the pause menu, and gameplay visibly advanced (character turned and camera moved). The earlier `DEVICE_HUNG` after closing the pause menu did **not** reproduce in this run. Log: 36 lines, 0 error/critical lines, 0 fatal patterns, 5 warnings (missing `gamecontrollerdb.txt`, unimplemented `XFileSectorInformation`, missing `game:\patch0_xenon.rpf` lookup, XMA 0601, and one 1D-fetch/2D-texture warning). The log had no debug-level lines, so it had fewer lines than the TU9 logs.

### 6.10 Smoke-test script end-to-end runs (December 30, 2026)

- Ran `powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_smoke_test.ps1 -Mode tu9` and `... -Mode base` once each with the default waits (`TitleWaitSeconds` 38, `IntroWaitSeconds` 405, `PostResumeSeconds` 45) and 700 ms mouse holds. Both runs exited 0 with result `pass`, and no `RedemptionRecomp` process was left running. Summaries: `boot-test/logs/smoke-tu9-r1-20261230-080130.json` (`.md`) and `boot-test/logs/smoke-base-r1-20261230-081244.json` (`.md`).
- TU9 run: 551.7 s, 9 stages. ReXGlue log `RedemptionRecomp_027.log` (44 lines at info level): 0 error/critical lines, 0 fatal matches, 9 warnings, startup hook seen once. Working set was 1,046 MB at title and 1,434.2 MB at after-resume. Stage times in seconds: title 38.7, menu 54.1, game-select 63.4, intro 89.8, town 470.2, town-stable 490.5, pause 496.9, resumed 503.3, after-resume 548.6.
- Base run: 542.4 s, 8 stages (base loads the save directly, so there is no game-select stage). ReXGlue log `RedemptionRecomp_002.log` (42 lines at info level): 0 error/critical lines, 0 fatal matches, 7 warnings, startup hook seen once. Working set was 1,175.3 MB at title and 1,469.2 MB at after-resume. Stage times in seconds: title 38.6, menu 54.0, intro 80.4, town 460.8, town-stable 481.1, pause 487.5, resumed 493.9, after-resume 539.2.
- Visual review of all 17 screenshots (9 TU9, 8 base) matched every stage label: full title screens, main menus, intro cutscenes, Armadillo Station town gameplay, pause menu with MAP selected, resumed gameplay, and gameplay 45 s after resume. The TU9 game-select screen showed Undead Nightmare greyed out. Title screenshots ran at 30 FPS (33.5 ms) for TU9 and 20 FPS (49.5 ms) for base. Town HUD readings were 12 FPS (82.8-83.8 ms), CPU 74-75%, GPU 34-38%, RAM 12,990-13,008 MB for TU9, and 12 FPS (82.9-83.5 ms), CPU 74-75%, GPU 33-37%, RAM 13,006-13,029 MB for base.
- Warnings: TU9 had the 7 usual warnings (missing `gamecontrollerdb.txt`, unimplemented `XFileSectorInformation`, missing `UPDATE:\patch1_xenon.rpf`, XMA 0601, missing `game:\dlcpatch0_xenon.rpf`, missing `UPDATE:\dlcpatch1_xenon.rpf`, and one 1D-fetch/2D-texture warning). Base had 5 usual warnings (missing `gamecontrollerdb.txt`, unimplemented `XFileSectorInformation`, missing `game:\patch0_xenon.rpf`, XMA 0601, and one 1D-fetch/2D-texture warning). Both logs added 2 shutdown warnings after `CloseMainWindow` (`Guest thread ... still running after 2000 ms` and `Recovered stale physical page protection ...`). These are not error or fatal lines.
- Timing and detection passed without script changes: every default wait landed on the expected screen, including pause and resume with 700 ms holds. Base mode correctly skipped game-select, and TU9 paused and resumed town gameplay.
- `python tools/make_report.py --smoke <summary.json>` exited 0 for both runs. The report smoke section listed the result, hook state, and all stages; a privacy grep found no host, user, adapter, or email data.

## Decision

The boot test now runs on Title Update 9 (`0.0.9.1`) with the verified TU9 executable hash `1A284CDE0A9F0CF8`. TU9 menu, intro, and town gameplay pass, and the earlier base-run D3D12 `DEVICE_HUNG` hang did not reproduce after closing the town pause menu under TU9 or in the repeat base run.

The published `2AAB34E2` TU9 package's 26,200-byte `patch0_xenon.rpf` is a confirmed packaging defect. Its file table records only 7 blocks containing an RSC-style file, while the remaining 365 allocated blocks are byte-identical to the tail of the valid `2EA6AF6D` RPF6 archive. Xenia fails on the unmodified package with "Disc Read Error" and boots the TU9 title screen when the `2AAB34E2` executable patch is paired with the `2EA6AF6D` RPF6 archive. The boot-test update folder `title-update/tu9-altpatch` uses that archive and is safe for this boot test. WASAPI loopback confirmed nonzero audio output; listening with human ears was not checked.

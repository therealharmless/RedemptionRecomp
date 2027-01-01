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
| TU9 60 FPS mode | PASS | `SetSwapTarget60` hook; final 300 s town run: mean 59.373 FPS, median 60, frame time mean 16.75 ms; sections 6.11 and 6.13 |
| Release build | PASS | 243/243 steps; patched Release Xenos DLL; reached Armadillo Station at 60/58 FPS HUD; section 6.12 |
| RelWithDebInfo Xenos helper test | PASS | Full SDK helper build and copy passed; helper-built RD DLL town run passed the scene check with identical normalized log output; mean 56.852 FPS, median 59; section 6.14 |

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
- On the TU9 game selection screen, Red Dead Redemption is active and Undead Nightmare is dim and unselected. Selecting Red Dead Redemption works normally. DLC content was not available with this setup, and no crash came from the missing DLC or title-update files. Real DLC playback was not tested here; section 6.27 corrects the dim-entry reading and shows Undead Nightmare loading with the DLC installed.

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

### 6.11 60 FPS mode and Xenos performance patch (December 30, 2026)

- Added the `SetSwapTarget60` hook to `boot-test/src/RedemptionRecomp_hooks.cpp` with `REX_MIDASM_AT(SetSwapTarget60, 0x82C1F5BC, after, r11)`. The TU9 instruction at `0x82C1F5BC` is `li r11,2` (the 30 FPS swap target). The hook sets `r11` to `1` when it is `2`. This is the same value as the community Xenia Unlock FPS patch (byte `0x82C1F5BF`). The guard leaves the base executable unchanged because its instruction at this address is different.
- Title check with the hook and default vsync: 45 s run, 2,632 frames; last 600 frames mean 59.52 FPS, median 60 FPS, median frame time 16,516 us. Counter info: `sync_interval=1`, `tearing=0`. A run without the hook at the default setting gave the 30 FPS target.
- 30 FPS town baseline `town300-20261230-205029`: 302.7 s, scene check pass (draw calls mean 8,157.4, vertices mean 7,898,604). Last 600 frames of 8,969: FPS mean 29.458, median 29, min 28, max 31; frame time mean 33,333.150 us (min 32,210, max 34,532). Process CPU 266.812 s to 292.469 s over 20.3 s; working set 1,333.5 MB; top thread delta 8.438 s. The fast-path counters were active: render target update repeats and fast paths were both 7,464.445 per frame.
- Short 60 FPS town run `fps60skip-20261230-212918` (130 s limit, 16 s intro skip, 24 s town wait, 10 s CPU sample): scene check pass (draw calls mean 8,251.3, vertices mean 7,982,424). Last 600 frames of 7,445: FPS mean 56.135, median 59, min 29, max 64; frame time mean 18,526.473 us (median 16,712, min 15,525, max 34,406). Process CPU 120.734 s to 143.031 s over 10.4 s; top thread delta 7.719 s; working set 1,359.2 MB to 1,360.9 MB; 65 threads. The screenshot showed Armadillo Station gameplay with HUD 60 FPS / 17.5 ms, CPU 62%, GPU 40%, RAM 14,162 MB.
- The first 60 FPS town attempt `town60-20261230-212138` failed its scene check because the old brightness-based intro skip stopped in the intro credits. `tools/run_town_test.ps1` now always sends A taps during `IntroSkipSeconds` (default 16 s), waits in town, and accepts `-ExtraArgs`. The short 60 FPS run used a temporary always-tap switch for 16 s; the final default script is tested in section 6.13.
- Xenos optimization patch: `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` (11 files under `src/gpu/xenos`, 536 insertions, 46 deletions, SHA-256 `f2d7605b48a911f7638a3c733e49601c07b655124a1a394b403712f367bd55cd`). It adds a render-target update fast path, vertex fetch and texture cache work reduction, and shared-memory copy changes. Both town runs used a RelWithDebInfo Xenos module built from the patched ReXGlue 0.16.1 source. The 60 FPS hook is always on; no user toggle was added.

### 6.12 Release build and Release town run (December 30, 2026)

- The main Release build (`cmake --build --preset win-amd64-release -j 6`) completed 243/243 steps. Output: `boot-test/out/build/win-amd64/Release/RedemptionRecomp.exe`, 61,568,000 bytes, SHA-256 `bcc454146a5d1ecb50109840393a479c7569a0a0cb9d7e3a1b4ac0f813bb6b09`. The generated code includes the `SetSwapTarget60` call.
- Built the patched Release Xenos module from the patched ReXGlue 0.16.1 source with Clang 23.1.7, Windows SDK `fxc.exe`, and the SDK 0.16.1 `rexbase.lib` and `rexxenos.lib` libraries. Output `rexgpu-xenos-d3d12.dll`: 2,938,880 bytes, SHA-256 `656948fbae97f939914da6d6b68496fda40b6f26bb0dbc02fab3efe454ee3a58`. Its imported DLL list matches the stock module (rexbase, dxgi, and system DLLs); exports are `ReXBuildIdentity`, `ReXCreateInterface`, and `ReXEnumerateInterfaces`. Copied into the Release output folder for the Release run.
- Added `tools/build_xenos_patch.ps1` for full SDK-source builds. Follow-up check (December 30, 2026): ran it end to end against a full ReXGlue v0.16.1 checkout (tag `v0.16.1`, commit `62ca06cdb403dcd7c3b87407d8295d6ec90d5e60`) with all submodules initialized. The script applied the patch, configured the SDK `win-amd64` preset, built the `rexgpu-xenos-d3d12` target (265 build steps), and copied the DLL from `out/win-amd64/Release/rexgpu-xenos-d3d12.dll` (3,014,144 bytes) into the target folder; exit 0. A second run from an unpatched checkout also passed. Three script fixes were needed: keep expected native stderr from terminating Windows PowerShell, find `fxc.exe` in the installed Windows SDK when it is not on PATH, and use the SDK `out\win-amd64\<Config>` output folder. The helper's official SDK build is now the verified path for this module. The `-Config RelWithDebInfo` build, copy, and town test are in section 6.14.
- Release town run `release60-20261230-214130` with the default script schedule (16 s intro skip, 175 s town wait, 300 s exit limit): reached title, main menu, game select, and Armadillo Station town. Screenshots: title HUD 60 FPS / 16.5 ms; town1 HUD 60 FPS / 16.8 ms (GPU 52 C, 94%; CPU 40%, 4,975 MHz; RAM 13,753 MB); town2 HUD 58 FPS / 16.1 ms (GPU 49 C, 100%; CPU 37%, 5,025 MHz; RAM 13,762 MB). Log: 0 error lines, `xstart` hook entered once; no crash.
- The Release town script summary is marked failed with `Missing counters CSV`. ReXGlue SDK 0.16.1 compiles performance counters out of Release builds (`REXGLUE_ENABLE_PERF_COUNTERS` is excluded for Release), so `--perf.counters_csv` and `--perf.exit_after_seconds` did nothing in Release. The script closed the window after its exit-limit wait expired (322.9 s). CPU samples before exit: working set 1,320.8 MB and 1,317.7 MB, 60 and 59 threads, process CPU 414.484 s to 456.719 s, top thread delta 15.500 s. The town test script needs a Debug or RelWithDebInfo build for counters; section 6.13 gives the final measured 60 FPS result.

### 6.13 Final default-script 60 FPS town run (December 30, 2026)

- Ran the town test with the final script defaults (always A-tap intro skip for 16 s, no temporary switches) against the RelWithDebInfo build with the 60 FPS hook and the patched Xenos module: `tools/run_town_test.ps1 -Tag final60 -Exe boot-test/logs/relwithdebinfo-project/boot-test/out/build/win-amd64/RelWithDebInfo/RedemptionRecomp.exe -RunDir boot-test/logs/relwithdebinfo-project/boot-test`. Output: `boot-test/logs/town-perf/final60-20261230-214747/`. Result: **completed**, exit 0, 303.3 s, town scene check pass.
- Schedule: title 38 s, menu 14 s, game select 8 s, intro skip 16.1 s with 16 A taps, town wait 175 s, CPU sample 20 s. The A taps stopped on schedule and both town screenshots show Armadillo Station gameplay.
- Last 600 frames of 17,197: FPS mean 59.373, median 60, min 29, max 64; frame time mean 16,748.592 us, median 16,538 us, min 15,445 us, max 33,500 us. Draw calls mean 8,385.275; vertices mean 8,271,655.743. Counter info: `sync_interval=1`, `tearing=0`. Compare with the 30 FPS baseline mean 29.458 in section 6.11.
- CPU samples: process CPU 450.609 s at town1 and 495.953 s at town2 (20.4 s apart, about 222% CPU); working set 1,366.5 MB; 60 threads at both samples. Top thread CPU deltas: 16.219 s, 6.016 s, 5.234 s, 3.047 s, 2.984 s. Log: 44 lines, 0 error/critical lines, `xstart` hook entered once. Screenshot HUD readings were 57 FPS / 33.2 ms at town1 (a dip frame) and 58 FPS / 15.8 ms at town2; the 600-frame mean is 59.373 with median 60.
- Files in the ignored run folder: `counters.csv`, `counters.csv.info`, `summary.json`, `summary.md`, `stdout.log`, `stderr.log`, thread lists, and 5 screenshots. The Release build reaches the same town at 60/58 FPS HUD (section 6.12); Release omits performance counters, so this RelWithDebInfo run is the final measured 60 FPS result. The script defaults work end to end without temporary switches.

### 6.14 Helper-built RelWithDebInfo Xenos DLL build, copy, and town test (December 30, 2026)

- Ran `tools/build_xenos_patch.ps1 -Config RelWithDebInfo` against a fresh full ReXGlue v0.16.1 checkout (tag `v0.16.1`, commit `62ca06cdb403dcd7c3b87407d8295d6ec90d5e60`) with all submodules initialized. Result: exit 0; the script applied the patch, configured the `win-amd64` preset, built the 265-step `rexgpu-xenos-d3d12` target, and copied `out/win-amd64/RelWithDebInfo/rexgpu-xenos-d3d12rd.dll` to the target folder.
- Build and copy check: the SDK output and copied DLL were 3,353,088 bytes with matching SHA-256 `c371ab064b6b87217ecc29af702702bc72e8d3c86691455b5d8c5e4c006a71b1` in the first run. A second helper build for the town test, same size, produced SHA-256 `a13bca64ca96d962b7067ae7f717412ccf505c1bf8cfc1502b959a6dd082c5de`; the SDK embeds a build stamp, so the hash changes between builds. Imports of the tested DLL include `rexbaserd.dll`, `TracyClientrd.dll`, and `dxgi.dll`. The build log had no CMake or compile errors.
- For the town test, the `a13bca...` DLL was copied into the RelWithDebInfo runtime folder `boot-test/logs/relwithdebinfo-project/boot-test/out/build/win-amd64/RelWithDebInfo/rexgpu-xenos-d3d12rd.dll`, replacing the earlier local patched DLL (`b49770f1b570078b6cf7329172d296486821b4191ea4024ab27efd8248b14e70`, backed up first). Ran the default town test: `tools/run_town_test.ps1 -Tag officialrd -Exe boot-test/logs/relwithdebinfo-project/boot-test/out/build/win-amd64/RelWithDebInfo/RedemptionRecomp.exe -RunDir boot-test/logs/relwithdebinfo-project/boot-test`. Output: `boot-test/logs/town-perf/officialrd-20261230-222726/`. Result: **completed**, exit 0, 303.4 s; town scene check pass (draw calls mean 8,791.808, vertices mean 8,224,748.503).
- Last 600 frames of 16,945: FPS mean 56.852, median 59, min 29, max 64; frame time mean 18,110.293 us, median 16,701 us, min 15,525 us, max 33,827 us. Town1 screenshot HUD showed 60 FPS / 17.5 ms. Counter info: `sync_interval=1`, `tearing=0`.
- FPS comparison with `final60`: mean 59.373 vs 56.852 (2.521 lower in `officialrd`), median 60 vs 59, min/max 29/64 in both, 90th-percentile FPS 62 in both, 10th-percentile FPS 57 vs 56; frames under 45 FPS were 3 vs 52; mean frame time 16,748.592 vs 18,110.293 us (+1,361.701 us, +8.1%), median 16,538 vs 16,701 us (+163 us, +1.0%). The `officialrd` run had 8,791.808 draw calls and 8,224,748.503 vertices vs 8,385.275 and 8,271,655.743 (+4.8% draw calls, -0.6% vertices) and a slightly different town view. CPU samples: process CPU 447.672 s to 491.203 s with top thread delta 16.094 s, working set 1,367.6 MB, 60 threads, vs 450.609 s to 495.953 s with delta 16.219 s, working set 1,366.5 MB, 60 threads. The result stays in the same 60 FPS range and sits between the earlier patched-DLL runs (`fps60skip`: mean 56.135, median 59, min 29, max 64; `final60`: mean 59.373, median 60, min 29, max 64); the lower mean matches more slow vsync frames and the higher draw-call workload in this run.
- Log comparison: `officialrd` and `final60` both produced 44-line `stdout.log` files with 27 info-prefixed lines, 7 warnings, 10 detail lines, 0 error/critical lines, one `xstart` hook line, and one perf run-limit line. Both `stderr.log` files are 0 bytes. After removing timestamps, thread IDs, and timing/address values, all 44 lines are identical between the two runs.
- The earlier local RelWithDebInfo DLL (`b49770...`) was restored after the test. The `officialrd-20261230-222726` output folder remains in ignored `boot-test/logs/town-perf/`.

### 6.15 Freebuff comparison and GPU memory clock microbenchmark (December 31, 2026)

- Freebuff comparison during the standard town test with `--perf.gpu_timing=true`: with Freebuff minimized, early town ran at 59.48 FPS, 16.69 ms frame time, 15.64 ms game GPU busy time, and 0.2% 33 ms frames. Later town with Freebuff still minimized ran at 58.12 FPS, 17.42 ms frame time, 17.20 ms GPU busy time (+10%), and 4.5% 33 ms frames. With Freebuff in its normal window, slow town ran at 55.43 FPS, 18.93 ms frame time, 18.73 ms GPU busy time, and 13.6% 33 ms frames. The slow state continued with Freebuff minimized, so the Freebuff window itself was not the root cause.
- AMD ADL clock monitoring during slow town showed memory clock mostly at 909 MHz (with short 1.0-1.5 GHz excursions), core clock unchanged at about 2700 MHz (2695-2710 MHz), board power 95-103 W, graphics activity 100%, and memory activity 12-13%. The slow state came from the low memory clock, not from a core clock drop or memory bandwidth saturation.
- GPU microbenchmark: pre-warming the D3D12 device and queue alone did not raise memory clock; it stayed at 909 MHz while the process waited. A continuous ALU compute dispatch of about 1.7 ms every 200 ms removed the FPS dip and kept town at 59.5 FPS with 13.5-14.4 ms GPU busy time. A 15 s compute burst started during the slow state raised memory clock from 909 to 2425 MHz, raised board power from about 100 to 118-123 W, lowered core clock from 2705 to about 2530-2570 MHz, and cut game GPU busy time from about 17.5 to 13.5 ms. Memory clock and the slow state returned within seconds after the burst.
- A pre-warmed 512 MB memory-read probe showed the reduced memory throughput at low memory clock: throughput fell from about 553 GB/s at 2425 MHz to about 199 GB/s at 909 MHz. The first dispatch took 2.702 ms while memory clock was 909 MHz and ramping up; later dispatches took 0.971 ms median after memory clock reached 2425 MHz. Memory activity fell from 13% to 5%; core clock was about 2696 MHz before the probe and about 2550-2600 MHz at the full memory clock.
- A lightweight trigger on a D3D12 compute queue (1 group x 1 iteration x 256 threads, 5 dispatches per second, 0.11 ms median submit wait) held memory clock at 2425 MHz for 98.7% of ADL samples. A full town run with this trigger averaged 59.49 FPS, 16.68 ms frame time, 13.55 ms GPU busy time, and 0.1% 33 ms frames; the 909 MHz slow state and FPS dip returned when it stopped. No system or GPU settings were changed.

### 6.16 Per-zone GPU comparison at 909 MHz and 2425 MHz (December 31, 2026)

- Follow-up to section 6.15: captured two 10.17 s windows in the same town run with Tracy 0.13.1 GPU zones. The slow window had memory clock at 909 MHz (70% of ADL samples at or below 930 MHz, 0% at 2425 MHz, 556 frames). The fast window had 2425 MHz for 100% of ADL samples (611 frames). Workload matched at about 8,220 draw calls and 116.9 texture loads per frame in both windows. Frame rate was 56.31 FPS (18.42 ms) in the slow window and 59.49 FPS (16.69 ms) in the fast window; core clock was 2707 vs 2555 MHz, board power 99 vs 118 W, and memory activity 12% vs 5%.
- ReXGlue reports driver work zones, not game scene pass names such as shadow or opaque. These zones are the closest pass-level groups available without code changes. Values below are self time per game frame after nested zones are removed; `Draws` includes the remaining draw work.

| Zone | 909 MHz (ms/frame) | 2425 MHz (ms/frame) | Added time (ms/frame) | Slowdown |
| :--- | ---: | ---: | ---: | ---: |
| Draws | 12.50 | 10.20 | +2.30 | 1.23x |
| Shared memory upload | 3.54 | 2.62 | +0.92 | 1.35x |
| Texture load | 0.770 | 0.405 | +0.365 | 1.90x |
| Render target transfers | 0.664 | 0.387 | +0.277 | 1.72x |
| Direct resolve | 0.211 | 0.126 | +0.085 | 1.68x |
| EDRAM dump | 0.195 | 0.147 | +0.048 | 1.33x |
| Resolve | 0.152 | 0.113 | +0.039 | 1.34x |
| Gamma and FXAA | 0.019 | 0.008 | +0.010 | 2.34x |
| **Total self time** | **18.09** | **14.03** | **+4.06** | **1.29x** |

- Top zones by relative slowdown: Gamma and FXAA 2.34x, Texture load 1.90x, Render target transfers 1.72x, Direct resolve 1.68x, and Shared memory upload 1.35x. Gamma and FXAA costs little total time (+0.010 ms/frame). Texture load (+0.365 ms/frame), Render target transfers (+0.277 ms/frame), and Direct resolve (+0.085 ms/frame) are the larger memory-sensitive passes.
- Top zones by added GPU time: Draws (+2.30 ms/frame), Shared memory upload (+0.92 ms/frame), Texture load (+0.365 ms/frame), and Render target transfers (+0.277 ms/frame). These four zones account for about 95% of the +4.06 ms/frame added time at 909 MHz.

### 6.17 Shared memory upload and texture load optimization (December 31, 2026)

- Follow-up to section 6.16: changed two defaults in the Xenos patch and tested each at 909 MHz and 2425 MHz with the compute trigger from section 6.15. All runs used the standard 180 s town schedule with `--perf.gpu_timing=true`, passed the town scene check, and had 0% 33 ms frames in the last 600 frames. Values below are means of the last 600 frames unless noted.
- Shared memory upload: ReXGlue 0.16.1 defaults `gpu.xenos.clear_memory_page_state` to `true`. At frame end, `D3D12CommandProcessor` called `D3D12SharedMemory::SetSystemPageFlagsValidWithGPUDataWritten()`, which discarded the valid state of every CPU-uploaded shared memory page. The next frame uploaded those pages again even when the game had not changed them: about 27.6 MB in 1,739 ranges per frame. The patch changes the default to `false`, as in Xenia; the write watches still invalidate pages the CPU writes. The patch also changes `gpu.xenos.exact_write_invalidation` from `false` to `true`, so a CPU write invalidates only the pages it touches instead of a 64-page block. The old behaviors remain available with `--gpu.xenos.clear_memory_page_state=true` and `--gpu.xenos.exact_write_invalidation=false`.
- With the frame-end reset off, uploads fell to 4.7-4.8 MB in 388-390 ranges per frame. GPU busy time fell from 17.76 ms to 11.34 ms at 909 MHz; with the trigger it was 7.89 ms at 2425 MHz, compared with 13.55 ms in section 6.15. With exact invalidation also on, uploads fell to 2.35-2.37 MB in 186-193 ranges and texture loads fell from 141-151 to 63-67 per frame. GPU busy time fell to 10.64-10.96 ms at 909 MHz and 7.17 ms at 2425 MHz. Write faults rose from 63-66 to about 571-573 per frame, but the top CPU thread delta was 6.5 s over 10 s, not higher than before.

| Run | Settings | MCLK | Draws | Vertices | FPS | Frame (ms) | GPU busy (ms) | Upload (MB / ranges) | Textures/frame | 33 ms |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gputime-20261230-225339` | before patch | 909 | 8,232 | 8,035,161 | 57.17 | 17.973 | 17.758 | 27.57 / 1,739 | 112 | 5.83% |
| `nopagereset-20261231-104107` | reset off, exact off | 909 | 7,845 | 7,711,135 | 59.34 | 16.777 | 11.336 | 4.74 / 388 | 151 | 0.33% |
| `exactinv2-20261231-105406` | reset off, exact on | 909 | 8,267 | 8,166,835 | 59.51 | 16.666 | 10.960 | 2.37 / 193 | 67 | 0% |
| `sharedmemfinal-20261231-110121` | final default build | 909 | 8,257 | 8,099,558 | 59.55 | 16.666 | 10.639 | 2.37 / 192 | 67 | 0% |
| `sharedmemopt-fast-20261231-105043` | reset off, exact off, trigger | 2425 | 8,291 | 8,152,239 | 59.51 | 16.666 | 7.894 | 4.83 / 390 | 141 | 0% |
| `exactinv2-fast-20261231-105735` | reset off, exact on, trigger | 2425 | 8,271 | 8,083,467 | 59.53 | 16.665 | 7.174 | 2.35 / 186 | 63 | 0% |

- In the trigger runs, ADL sampled 2425 MHz as the median memory clock over the last 60 s (90.5% and 90.2% of samples at 2 GHz or more). Trigger submit wait was 0.16-0.25 ms median. The two 909 MHz runs with the same Armadillo Station view had 8,232-8,267 draws; the 2425 MHz runs had 8,271-8,291 draws. Input timing put `nopagereset` at a slightly different view with fewer draws.
- Screenshots reviewed from the before, clear-off, exact-on and final default runs showed normal Armadillo Station geometry, lighting, shadows, textures and HUD, with no missing models or textures. The final default `sharedmemfinal` run had empty `stderr.log`, no error/critical lines, and passed the town scene check.
- Patch/build check: `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` now changes 12 files under `src/gpu/xenos` (545 insertions, 50 deletions), SHA-256 `d2464bea9a1b4e8b7b4c6a396762095f25daa8936bacaecd54163e24f216d81d`, and applies cleanly to a clean ReXGlue v0.16.1 checkout. The RelWithDebInfo DLL built by `tools/build_xenos_patch.ps1` is SHA-256 `f2bf6f4223841ddb6fa9596c59ef51cd20ff7d07c99723344699c8ff676e8bd4` in the runtime folder.
- The remaining texture-load traffic is about 73.8 MB per frame and is mostly textures marked outdated by GPU writes, so the next target in the order is render target transfers and direct resolve.

### 6.18 Render target transfers and direct resolve optimization (December 31, 2026)

- Follow-up to section 6.17: added direct host full resolve for converting resolves whose source render target format is `8_8_8_8`. The direct compute shader reads the host render target as a texture, converts linear UNORM16 gamma storage to PWL gamma bytes where needed, and writes the resolve destination directly to shared memory. This removes the separate EDRAM dump dispatch, the EDRAM buffer write and read, and its barrier. Diagnostic logging in RDR1 town showed five shader combinations in use: full 8bpp with 1x and 4x MSAA, full 16bpp with 4x MSAA, and full 32bpp with 2x and 4x MSAA. Only these five host shader variants are kept; unused 8bpp 2x, 16bpp 1x/2x and 32bpp 1x variants were removed, and 2x direct host resolve requires native 2x MSAA. The path falls back to the stock EDRAM path for depth, scaled, multi-rectangle, 2x emulation and unsupported cases. Both 909 MHz and 2425 MHz runs passed the town scene check, had empty stderr logs, and showed normal Armadillo Station rendering in screenshots.
- Controlled check at 909 MHz (`rt-blk909-20261231-131252`, 160 s): direct full resolve was enabled on alternating 64-frame blocks in one run, with 80 complete town blocks and matched draw counts (8,254.8 vs 8,254.3 per frame). Blocks with direct full resolve had 10.7399 ms GPU busy time against 10.7920 ms with it off, a saving of 0.0522 ms per frame (standard error 0.0125 ms across 40 adjacent block pairs). CPU samples were 206-214% of one core in the other test runs, so this change did not add CPU cost.
- Final standard 180 s town runs with the clean build:

| Run | MCLK | Draws | FPS | Frame (ms) | GPU busy (ms) | Process CPU (% of one core) | CPU on 8 threads |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `rt-simp909-20261231-141450` | 909 | 8,785.9 | 59.54 | 16.667 | 10.894 | 210.0 | 26.3% |
| `rt-simp2425-20261231-141756` | 2425 | 8,280.7 | 59.52 | 16.666 | 7.161 | 208.7 | 26.1% |

- These runs use the simplified build with the five kept host shader variants and the dedicated direct host full resolve path. The 909 MHz run measured 10.894 ms GPU busy time against the earlier same-view `rtprof-909base` baseline of 11.154 ms (draw counts 8,785.9 and 8,791.9), and earlier same-view pre-change runs were 10.639-10.960 ms, so the within-run block check above gives the controlled effect. At 2425 MHz the final run measured 7.161 ms against `rtprof-base3` 7.358 ms and the same-view pre-change `exactinv2-fast` 7.174 ms, so the change does not hurt the high memory clock case.
- CPU samples in the final runs used about 209-210% of one core, or about 26% of this 8-thread test PC. On 12-thread CPUs this is about 17-18% total CPU usage. The change does not increase CPU usage, so it stays in line with the roughly 20% CPU target reported by testers with different specifications.
- Patch/build check: `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` now changes 22 files under `src/gpu/xenos` (916 insertions, 56 deletions), including 5 new host-shader wrapper files, SHA-256 `58e958a173e949ec73629bda5cb287584121fdf0d36eb5dd0f050805b6057c14`, and applies cleanly to a clean ReXGlue v0.16.1 checkout. The RelWithDebInfo DLL built by `tools/build_xenos_patch.ps1` is SHA-256 `20d8e8d7d3940ccbb5a44988421d0438788fd683138d09310f74882ae471d927` in the runtime folder.

### 6.19 Xenos CPU fast paths (December 31, 2026)

- Follow-up to section 6.18: profiled the top CPU threads in the 909 MHz town run and reduced Xenos CPU work. Added state-register generation tracking, input-key early-outs in `UpdateSystemConstantValues`, `UpdateFixedFunctionState`, `RenderTargetCache::Update` and `PipelineCache::ConfigurePipeline`, and skipped texture binding and fetch work when inputs are unchanged. Added a register copy-and-swap helper for state range writes and moved the large slow bodies of texture and render-target requests out of their fast paths.
- A final review removed code that was not needed: the register snapshot fallback used only when state-register tracking is off (the Vulkan backend, which now skips the fast path), four shader fields in the pipeline state key that the shader pointer already determines, and a texture binding reload path that hit about 6 times per second (0.07% of draws).
- The profile showed the GPU command thread used about 67% of one core and the game threads about 108% across seven threads. Most remaining GPU-thread time is in AMD driver submission callbacks, draw/binding setup, upload buffer requests and memory-watch `VirtualProtect` calls. Game threads run emulated title code and hit memory-watch exceptions. A bindless `UpdateBindings` whole-call fast path was tried and removed because profiles showed it almost never hit: the title changes constants and textures on nearly every draw. Most of the remaining CPU cost is outside the Xenos patch.
- Final standard 180 s town runs with the clean build:

| Run | MCLK | Draws | FPS | Frame (ms) | GPU busy (ms) | Process CPU (% of one core) | CPU on 8 threads |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `rt-opt4-909-20261231-164147` | 909 | 8,246.6 | 59.49 | 16.667 | 11.136 | 200.0 | 25.0% |
| `rt-opt4-2425-20261231-164446` | 2425 | 8,331.5 | 59.49 | 16.668 | 7.169 | 207.0 | 25.9% |
| `rt-review-909-20261231-172520` | 909 | 8,226.6 | 59.53 | 16.666 | 11.058 | 207.5 | 25.9% |

- All three runs passed the town scene check. The 2425 MHz trigger run had a median memory clock of 2425 MHz and median submit wait 0.245 ms. Compared with `rt-simp909` (210.0% of one core, 26.3% on 8 threads), the best 909 MHz sample was 200.0% of one core (25.0% on 8 threads), about 5% less total CPU, and the final reviewed build measured 207.5% of one core (25.9% on 8 threads). Intermediate runs `rt-opt1-909` to `rt-opt3-909` gave 192.4-209.6% of one core with draw counts of 8,280-8,375, so sample and town-view variance is large. FPS stayed at the 59.5 mean in all runs. At 2425 MHz GPU busy time was 7.169 ms against 7.161 ms in `rt-simp2425`, so the high-clock GPU result was not hurt. The CPU-only changes do not alter GPU work; the 909 MHz GPU busy time varies with the town view and draw content.
- Patch/build check: `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` changes 26 files under `src/gpu/xenos` (1,017 insertions, 68 deletions), including 5 new host-shader wrapper files, SHA-256 `ce77e79dc09503431978fc9b6b6e699b9043096e6584e47bee3b5c3c264b8cf8`. The RelWithDebInfo DLL built by `tools/build_xenos_patch.ps1` without `-SkipPatch` is SHA-256 `45d7bb6fa2e7b3ba64865e05d230b52d4e4967d4d31e3c394f065e2887fccec6` in the runtime folder.

### 6.20 Release boot-to-town check and play launcher (December 31, 2026)

- `tools/play.ps1` now launches the Release build for TU9 by default (with `-Config Debug` or `-Config RelWithDebInfo` as alternatives), turns on `--hid.mnk_mouse=true` so mouse motion turns the camera, and prints movement and camera hints. Base mode still uses its separate Debug build.
- Rebuilt `rexgpu-xenos-d3d12.dll` for Release from the full patched ReXGlue checkout with `tools/build_xenos_patch.ps1 -Config Release` and installed it in `boot-test/out/build/win-amd64/Release/` (SHA-256 `194c8131b51582065570f2637464ec6efe42d97adc8c98c06f631e11b6b39d05`, 3,307,520 bytes).
- Release boot-to-town run `release-play-20261231-195700` (180 s limit, 162.3 s): title, main menu, game selection, intro and Armadillo Station town all loaded. Screenshots `title.png`, `menu.png`, `select.png`, `town1.png` and `town2.png` show normal rendering; the town HUD showed 60 FPS and 16.4-17.0 ms frames. `stderr.log` was empty and the runtime log had no error or crash lines. The town test summary reports `failed` only because Release builds write no `counters.csv` (the expected Release limitation in the README); town screenshots and CPU samples were captured and the game closed cleanly.
- A temporary Release input probe reached town with the mouse-pad preset and `--hid.mnk_mouse=true`. Screenshots showed forward movement with `W` and `Up` and camera turning with mouse motion. The probe exited 0 and closed the game.

### 6.21 HD textures option, first slice (January 1, 2027)

- Added an optional HD texture option to the patched Xenos module (`gpu.xenos.hd_textures`, default `false`; `gpu.xenos.hd_textures_path`, default `textures/hd` beside the EXE) and a **Textures** tab with an **HD textures (optional)** checkbox to the F5 mod menu. The option replaces a title texture with a `<16 hex hash>.dds` file when the DDS format matches the title texture host format, the DDS is 2D with power-of-two size, and at least one side is larger. The hash is an XXH3 hash of the texture description and the guest bytes of the base level.
- `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` now changes 27 files under `src/gpu/xenos` (1,509 insertions, 74 deletions). The Release `rexgpu-xenos-d3d12.dll` and host Release EXE built with exit 0. `git apply --reverse --check` passed on the regenerated patch.
- Test 1 (flag on, no HD folder): title screen reached at 60 FPS, no error lines.
- Test 2 (flag on, three test DDS files in `textures/hd`): the log showed `HD textures: replaced a 1280x720 texture with 2048x1024 (12 mips), 1 HD texture(s) loaded` (and a second loaded file). The 1280x720 title image turned solid magenta, which matches the test file content, so the replacement upload works for RGBA8. The game kept 60 FPS with no error lines. The two BC1/BC3 test files (512x512) did not match a logged texture in that run, so the BC upload path is not yet checked in the game.
- Default-off check (no flag, same magenta test files present): title screen showed the normal title image and the log had 0 HD texture lines. The option does not touch the game when off.
- F5 mod menu **Textures** tab showed the checkbox, `HD textures: Off (default)`, the folder path, and `HD texture folder: found`. Ticking the checkbox changed the status to `HD textures on for textures loaded from now on`, logged `ModMenu: HD textures on for textures loaded from now on`, and showed `HD textures: On`.
- Final clean DLL (test diagnostic removed, test DDS files deleted) with the flag on and no HD folder: title screen rendered normally at 60 FPS.
- Not done yet: no option to dump title texture hashes, so users cannot name replacement files. BC1/BC2/BC3 loading and gameplay with HD textures are not yet tested.

### 6.22 HD texture dump and BC replacement check (January 1, 2027)

- Added an optional texture dump: `gpu.xenos.hd_textures_dump` (default `false`) and `gpu.xenos.hd_textures_dump_path` (default `textures/dump` beside the EXE), and a **Dump title textures (optional)** checkbox in the F5 mod menu **Textures** tab. While the dump is on, each replaceable title texture loaded is copied from the host texture to a readback buffer at the end of the frame and written as `<hash>.dds` (top level only) in the dump folder. The hash is the same one the HD loader uses. The dump uses its own short submission after the frame submission.
- `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` now changes 27 files under `src/gpu/xenos` (1,846 insertions, 78 deletions). The Release `rexgpu-xenos-d3d12.dll` and host Release EXE built with exit 0; `git apply --reverse --check` passed on the regenerated patch.
- Dump run (dump flag on, HD off): the log showed `HD textures: 181 title texture(s) dumped`. `textures/dump` got 181 files (9 RGBA8, 81 BC1, 91 BC3), 24.4 MB total. A separate header and size check of all 181 files passed (magic, header fields, exact size of the top level). The title screen rendered normally at 60 FPS with no error lines.
- Replacement run (HD flag on, three test files in `textures/hd` made from the dump): an RGBA8 file (dump of the 1280x720 legal-screen texture, upscaled to 2048x1024), a BC1 file (256x256 to 512x512 solid magenta), and a BC3 file (256x256 to 512x512 solid magenta). The log showed 4 replacements: `replaced a 256x256 texture with 512x512 (1 mips)` for the BC1 and BC3 files, and twice `replaced a 1280x720 texture with 2048x1024 (1 mips)` for the RGBA8 file (two textures had that hash). No HD warnings and no error lines at 60 FPS. The screen showed the upscaled 1280x720 content (the dark legal screen with the same text), so the dump readback and the RGBA8 upload from a dump file are correct. The BC1 and BC3 uploads completed without errors and the game kept rendering; the two magenta textures were not on the visible boot screen, so their pixels were not compared on screen.
- F5 mod menu **Textures** tab showed both checkboxes, both states, both folder paths with the **found** lines, and the help text. Ticking **Dump title textures (optional)** logged `ModMenu: Texture dump on for textures loaded from now on` and changed the status line.
- Not yet tested: gameplay with HD textures or the dump, BC2 files, replacement files with mips, and dump while HD replacement is on for the same texture (a replaced texture uses its HD data, so the title data is not loaded or dumped).

### 6.24 Launcher GUI redesign and final HD checks (January 1, 2027)

- Launcher GUI (`tools/recomp_gui.py`, frozen `RedemptionRecomp-GUI.exe`): the Tkinter window now uses a Red Dead themed layout with a side bar and five pages: **Build**, **Game Files**, **Build Options**, **Log**, and **Help**. It uses custom Canvas widgets for the page pills, segmented buttons, progress bar, and dialogs, and keeps the existing build helpers, CLI mode, and `--check` behavior without new dependencies. Keyboard navigation: **Up**/**Down** change page, **Enter** starts the build, **Esc** goes back or closes the window, **Ctrl+Enter** starts a build from any page. The **Log** page has **Copy**, **Save...**, and **Clear**; the **Help** page checks the bundled tools.
- GUI checks: `python -m py_compile tools/recomp_gui.py` and `python tools/recomp_gui.py --check` passed. In the repository layout, all five pages rendered, page switching worked by side bar, mouse, and keyboard, game source and option changes updated the page, the start validation dialog appeared for an empty game source, a real build started with live log output and the progress bar, **Cancel** showed the cancelled dialog and restored the idle state, **Copy** put the log on the clipboard (checked with PowerShell `Get-Clipboard`), and **Copy** with an empty log showed the hint. A small script confirmed `Segmented` Left/Right selection. The rebuilt `dist/RedemptionRecomp-GUI-win-amd64.zip` (172.3 MB, 8,502 files) contains the new frozen EXE; the extracted EXE showed the new window and the empty-log hint. Not tested: a full successful compile through the new window, hover states, and the frozen EXE with a real game source.
- HD follow-up title checks: a 2048x1024 RGBA8 replacement from `7a8e78fcf37e6a22` with 12 mips (magenta top level) gave two `replaced a 1280x720 texture with 2048x1024 (12 mips)` lines and a solid magenta title screen at 60 FPS (16.4 to 16.6 ms) with no errors or warnings. With the dump also on, the log showed 260 dumped textures (3 at boot, 256 at title load, 1 after) and no error lines. Single-mip RGBA8 replacement of the same hash behaved the same way.
- HD follow-up town checks: a BC2 file (`2921b6d97c7c1f49`, 512x512 to 1024x1024 solid magenta, 1 mip) and a BC1 file (`fc75f66b4d71779f`, 1024x1024 to 2048x2048, 12 mips, magenta top level) gave `replaced a 512x512 texture with 1024x1024 (1 mips)` and `replaced a 1024x1024 texture with 2048x2048 (12 mips)` after input from title to menu and intro. The log had 0 warnings and no error lines, and the town view at Armadillo Station rendered normally at 60 FPS (16.6 ms). The two replaced textures were not on visible surfaces in that view, so their pixels were not compared on screen.
- Not yet tested: mip chains on BC2 and BC3 files, and visible pixel checks for BC2 and mipmapped replacements in gameplay.

### 6.23 HD textures in town gameplay and HD code review (January 1, 2027)

- Town dump run (Release, `--gpu.xenos.hd_textures_dump=true`, driven from title to Armadillo Station with the town-test mouse input schedule): the log showed 3,220 dumped textures and no error lines. `textures/dump` held 3,220 files (122 MB), BC1 and BC3 sizes from 4x4 to 1024x1024 plus the 1280x720 RGBA8 boot slides. The town screenshot showed 60 FPS (17.3 ms).
- Town HD run with 7 test files made from town dump hashes (BC1 512x512 to 1024x1024, BC1 1024x1024 to 2048x2048, BC3 512x512 to 1024x1024, BC3 1024x1024 to 2048x2048, BC3 1024x512 to 2048x1024, all solid magenta): 4 of the 7 loaded in the town area. The log showed 4 `HD textures: replaced ...` lines, 0 warnings, and no error lines. The three town screenshots showed 60 FPS (16.1, 17.1, 16.5 ms) with normal views; the four replaced textures were not on the visible surfaces of those views.
- Follow-up town HD run with 330 magenta test files (all dumped BC1 and BC3 textures of 512 or larger, doubled size): the log showed 343 `HD textures: replaced ...` lines, 0 warnings, and no error lines. All three town screenshots showed the magenta replacements on visible surfaces (wooden posts and beams, floor, the player and other characters, distant buildings) and 60 FPS (16.5, 16.6, 15.5 ms). This confirms the BC1 and BC3 replacement upload and display path. This run used the build just before the last upload plan refactor; the final build passed the title checks below.
- Code review changes: one shared path resolver and one file name helper replace the two cached directory getters; the HD upload level plan uses one struct list instead of six arrays; the dump code no longer logs a cumulative count on every flush; `DrawTextures` in the F5 mod menu uses shared checkbox and folder helpers; replacement files whose upload does not fit the 64 MiB upload page are rejected at load with `HD textures: <name> is too large to upload` instead of failing after the texture was created with HD size.
- Final build checks: Release `rexgpu-xenos-d3d12.dll` and host Release EXE built with exit 0. `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` now changes 27 files under `src/gpu/xenos` (1,838 insertions, 78 deletions); `git apply --reverse --check` passed.
- Final DLL title checks: an 8192x4096 RGBA8 (128 MB) file for the 1280x720 boot texture `7a8e78fcf37e6a22` was rejected with the warning `HD textures: 7a8e78fcf37e6a22.dds is too large to upload`, the title screen rendered normally at 60 FPS, and no error lines appeared. A valid 2048x1024 RGBA8 file for the same hash gave two `replaced a 1280x720 texture with 2048x1024 (1 mips)` lines with no errors or warnings; with the dump on in the same run, the log showed 198 dumped textures and no warnings.
- Not yet tested: BC2 replacement files, replacement files with mips, and gameplay away from the Armadillo Station interior and station views.

### 6.25 HD texture visual checks in town and mip upload fix (January 1, 2027)

- Town dump run (Release, real game folder `boot-test/assets`, driven from title to Armadillo Station): the log showed 2,068 dumped textures and no error lines. `textures/dump` held 1 BC2 file, `2921b6d97c7c1f49` (512x512 HUD blip/icon atlas), plus BC1 and BC3 town textures. World surfaces use BC1/BC3; no BC2 texture is used on a world surface in town.
- BC2 visual check: `2921b6d97c7c1f49.dds` (512x512 to 1024x1024, 1 mip, solid magenta) loaded with `HD textures: replaced a 512x512 texture with 1024x1024 (1 mips)`. In town at Armadillo Station the HUD minimap blip became a solid magenta square (the normal marker is yellow), so BC2 replacement pixels are confirmed on screen.
- Mip visual check found an upload bug. With 1024x1024 BC1 town textures doubled to 2048x2048 with 12 mips (magenta top level, teal lower levels), replaced surfaces were solid magenta at every distance (player, station trim and wall panels, street, title vista rock) with no teal. Diagnostic logging showed the resource and SRV had 12 mips and the sampler used linear mip filtering with base-map mode off. The upload plan set `footprint.Offset = 0` for every level, while the copy source added only `upload_buffer_offset`; the write destination already included `upload_buffer_offset`, so every mip level copied from the start of the mip 0 data.
- Fix: set `footprint.Offset = upload_size` while planning each upload level in `UploadHdTexture`, so each `CopyTextureRegion` reads the bytes written for that level. Rebuilt the Release Xenos DLL with `tools/build_xenos_patch.ps1` (SHA-256 `8b317f379dcfe0e4a0328e2eff1b97525bb64a0aba7d0fcaf048d693b36743c1`, 3,343,872 bytes); `git diff --stat` for the patch is unchanged and `git apply --reverse --check` passed.
- After the fix: the town run with the BC2 file and eight 1024x1024 BC1 terrain/rock dump textures doubled to 2048x2048 with 12 mips (magenta top level, teal lower levels) loaded 11 BC1 replacements and 1 BC2 replacement with 0 HD warnings and no error lines. At Armadillo Station the ground under and ahead of the player changed from bright magenta nearby through purple/blue to teal in the distance, and the BC2 minimap blip was a magenta square. The run showed 60 FPS (16.2 ms). This confirms the mip pixel path on a visible town surface.
- Not tested: mip chains on BC2 and BC3 replacement files. BC2 is visible only on HUD elements in town because the only BC2 title texture is the blip/icon atlas.

### 6.26 HD loading screen artwork and title art upscaling (January 1, 2027)

- Loading screen artwork: texture dump runs found 24 distinct loading screen artworks (`e1beafd4b2933f84`, `e1ee9056873bfd89`, `08f0a5271c1183fd`, `1e686696b6b63c02`, `c8ad59b5fd741560`, `f86b71eec41d7dcd`, `0d7ff16d08d68b79`, `53979ab459a34a31`, `59c92e013db4e4f1`, `20c632aed26246df`, `814dee9f8241a081`, `185f98c2b2703aae`, `24c1d21a8cfd565b`, `ca38666cf6d8c4c3`, `1ad1cd7144a37ff6`, `c0c240183f0b4640`, `6d95cf2cdaa31200`, `a06ce09908eea8c9`, `43d9a99ed06944ee`, `68f64275e0a542a1`, `d6cfaad7ed2b11b9`, `f7e7595fd816c58a`, `a876839fbd2f11c4`, `d4d9018344193d8a`). Each is a grayscale 1024x512 BC1 (DXT1) texture with black top and bottom borders. The loading screen applies the red tint and the `Loading...` and chapter text over the artwork.
- Upscale method (Pillow 13.0.0 only): each artwork was decoded to grayscale, resized with Lanczos from 1024x512 to 2048x1024, sharpened with an unsharp mask (radius 1.0, 70 percent, threshold 2), and saved as a BC1/DXT1 DDS with a 12-level mip chain (1,398,248 bytes per file). Pillow has no DXT1 writer, so a temporary 4-colour block encoder made the BC1 blocks. Title screen layers: `2a8b6669df0cad12` (1280x720 RGBA8) was resized to 2048x1024 with 12 mips (11,184,940 bytes) and `18a9b5605816abab` (160x90 RGBA8) to 512x256 with 10 mips (699,180 bytes), both with Lanczos and a light unsharp mask; the game replaces two title textures that share hash `18a9b5605816abab`.
- All 26 replacement files in `boot-test/out/build/win-amd64/Release/textures/hd` passed a local DDS check: same format as the dump source, power-of-two dimensions, larger in at least one side, exact size for the declared mips, and upload layout under the 64 MiB page limit (largest upload plan: 10,944 KiB for the 2048x1024 RGBA8 title file).
- HD run (Release, `--gpu.xenos.hd_textures=true`, also with dump on, driven from title through loading): the log showed the title replacements (`1280x720` to `2048x1024` with 12 mips, and two `160x90` to `512x256` with 10 mips) and two loading artwork replacements (`1024x512` to `2048x1024` with 12 mips each). There were 0 HD warnings and 0 error lines. The title screen settled normally at 60 FPS (17.0 ms). Both loading screens in the final run used HD artwork and rendered normally at 60 FPS (16.0 and 16.9 ms), with crisp red-tinted art and the normal `Loading...` and chapter text. In an earlier HD run, the cemetery artwork `1ad1cd7144a37ff6` rendered in HD at 60 FPS (15.8 ms), while a non-HD loading artwork frame in the same run had softer edges. Repeated loading runs with the full set logged one or two `replaced a 1024x512 texture with 2048x1024 (12 mips)` lines with no HD warnings.
- Limits: this is Lanczos resampling plus edge sharpening, not an AI upscaler, so it sharpens the source art without adding new detail. The boot copyright slide `7a8e78fcf37e6a22` and the UI text and logo were not changed. Not every one of the 24 loading artworks was checked on screen in HD; two loading artworks in the final run and the cemetery artwork in an earlier run were checked on screen in HD, and the other files used the same generator and passed the parser check.

### 6.27 DLC packages and Undead Nightmare check (January 1, 2027)

- Installed all nine RDR1 DLC STFS packages from the supplied dump (title `5454082B`, content type `00000002`): Golden Guns Weapon Pack, Hunting & Trading Outfit Pack, Legends and Killers Pack, Liars and Cheats Pack, Myths and Mavericks Bonus Pack, Outlaws To The End Co-Op Pack, The Deadly Assassin Outfit, The War Horse, and Undead Nightmare. Each is a `LIVE` STFS package. The Release `user` tree holds an in-place copy under `user/0000000000000000/5454082B/00000002/<package id>/<package id>`, with `__thumbnail.png`, a 332-byte content header, and a `.package.toml` manifest that points to the copy. Headers and manifests are under `user/0000000000000000/5454082B/Headers/00000002/`. The STFS metadata reports license mask 1 for eight packages; the Hunting & Trading package reports 0, so its local header uses license mask 1.
- Release TU9 debug run with the HD flag: the log showed `XamContentCreateEnumerator: added 9 items to enumerator` and mounts of `dlc0:` through `dlc8:` to the nine STFS packages, with no manifest or mount warnings. `dlc1:` is the Undead Nightmare package.
- Game select screen: the lower `Undead Nightmare` entry is dim while unselected. Moving down selects it, and A opens the Undead Nightmare title screen. This corrects the earlier section 6.4 reading of the dim entry as disabled.
- Undead Nightmare check: with no Undead Nightmare save present, the game offered Continue Without Saving (X), Create A New Save Game (A), and Retry (B). A created `RDR2ZOMBIESAVE0.SAV`, showed the saving-content screen and the `Love in the Time of Plague` chapter loading screen in Undead Nightmare artwork, and reached the opening gameplay scene with HUD and minimap at 60 FPS (16.5 to 16.9 ms). The gameplay scene showed the `Warhorse Unlocked` and `Golden Guns Unlocked` notices, which confirms those two DLC packages reached the game. The log had 0 error lines and only the usual warning lines (missing TU patch files, `XFileSectorInformation`, XMA register, and controller database). The test save `RDR2ZOMBIESAVE0.SAV` and its header were removed after the check; the existing saves were kept.
- Limits: the other seven DLC packages were enumerated and mounted, but their items and modes were not played or checked individually. At this point the HD set had base-game art only, so the Undead Nightmare loading screen used its own artwork; section 6.28 adds the first DLC loading artworks.

### 6.28 Undead Nightmare HD loading artwork and GUI DLC option (January 1, 2027)

- Undead Nightmare loading artwork: dump runs with Undead Nightmare selected found that the DLC uses its own rotating loading artwork set. These are 1024x512 BC1 (DXT1) textures with black borders and yellow-green color; unlike the base-game loading art, the source is colored and was kept in RGB. Twelve distinct artworks were captured and upscaled: `5bac7f0840f7bd2b`, `3117ccb5ff623ae7`, `9961660ae0df54a2`, `9579621dbb15231a`, `9b647103349ad643`, `59fd56728f30f1f1`, `420a8b1bec02f7f3`, `bf996687ae4aa769`, `6fd2d2cd6f0cf358`, `6e23b595b0839956`, `e613d05eaaadfd05`, and `e4bf01db5688cbbb`. Each was resized from 1024x512 to 2048x1024 with Pillow Lanczos, sharpened with an unsharp mask (radius 1.0, 70 percent, threshold 2), and saved as BC1/DXT1 with a 12-level mip chain (1,398,248 bytes per file) using the same 4-colour encoder as the base loading art. All 12 files in `Release/textures/hd` passed a local magic, header, format, size, and mip-layout check. The folder now has 38 HD files: 26 base-game files and 12 DLC files.
- In-game HD check (Release TU9, `--gpu.xenos.hd_textures=true`, dump on, Undead Nightmare selected): the log showed `HD textures: replaced a 1024x512 texture with 2048x1024 (12 mips), 4 HD texture(s) loaded` for a DLC loading artwork, and that artwork was not dumped again. There were no HD warnings and no error lines. Undead Nightmare rotates through more than 12 artworks: 13 distinct DLC loading artworks appeared across separate title-screen probes, and the 13th (`362a1d1216fd6c92`, not upscaled) is still missing from the HD set. The remaining DLC artworks are not upscaled yet.
- GUI DLC option: `tools/recomp_gui.py` now has an optional DLC folder field with Browse and Clear buttons on the Game Files page and a matching `--dlc-dir` CLI option. After a successful build, it writes the DLC headers, `.package.toml` manifests, package folders, and `__thumbnail.png` files into the compiled EXE's `user` folder; it does not copy the original STFS files. Checks: `py_compile` passed; `python tools/recomp_gui.py --check` exited 0; a Tk check with a withdrawn root showed `9 RDR1 DLC package(s) found in this folder.` for `D:\RDR1 DLCs`, the missing-folder message, and the empty-field hint; a helper test in a temporary directory wrote 9 headers, 9 manifests, and 9 package folders with thumbnails. The modified GUI window was not viewed on screen.
- Docs updated: `README.md`, `tools/README.md`, and `tools/build_gui_release.py` describe the optional DLC folder and `--dlc-dir`. Temporary dump files, probe scripts, logs, and the `RDR2ZOMBIESAVE0.SAV` test save and header were removed; existing saves and installed DLCs were kept.

### 6.29 DLC selection and other DLC checks (January 1, 2027)

- DLC choice in the launcher: the **Game Files** page now builds a checklist from the selected DLC folder or package. Every found package is ticked by default. The checklist shows each package display name, has **All** and **None** buttons, and the note below the field reports how many packages are selected. Unticking a package keeps the others ticked; if the field is scanned again, existing tick choices are kept. A build stops with a dialog if no package is ticked (`No DLC packages are selected. Tick at least one package, or clear the DLC folder.`).
- Build behavior: `build_project` accepts the package selection; `install_dlc_packages(..., replace=True)` clears old entries under `user/0000000000000000/5454082B/00000002/` and `Headers/00000002/` before it writes the headers, manifests, and thumbnails for the selected packages. It leaves `00000001` saves and other content types untouched. The manifests point to the original STFS files in the dump folder, and the package folders in the compiled game's `user` folder hold only the thumbnail. CLI: `--dlc-select NAME_OR_ID` can be repeated or comma-separated; it accepts a package display name, a unique part of a name, or the 40/42-character package ID, rejects missing or ambiguous selectors, and installs all found packages when omitted.
- GUI and helper checks: `py_compile` passed; `python tools/recomp_gui.py --check` exited 0; `--help` shows `--dlc-select`. With a withdrawn Tk root and `D:\RDR1 DLCs`, the page built 9 checkbuttons with all 9 ticked and showed `9 RDR1 DLC package(s) found; all selected.` Unticking two changed the note to `7 selected` and the selected list to 7 packages. **All** and **None** set every tickbox and showed `none are selected` when off; a refresh kept an unticked package unticked; clearing the field removed the checklist. A build click with none ticked showed the rejection dialog without starting a build. At the 1020x700 minimum window size the Game Files page fit the content area. The modified GUI window was not viewed on screen. In a temporary folder, installing all 9 packages wrote 9 headers, 9 manifests, and 9 package folders; a second call with only Undead Nightmare and The Deadly Assassin Outfit (after adding a stale entry and a fake save) left only those 2 headers, manifests, and package folders, removed the stale entry, kept the save tree, and wrote manifests that point to the original STFS paths.
- Single-player DLC check with all 9 packages installed (Release TU9, `--gpu.xenos.hd_textures=true`): the RDR campaign save reached town; Start -> pause -> **OUTFITS** opened at `1 of 16`. Cycling the outfit list showed **Savvy Merchant** (16 of 16), **Expert Hunter** (15 of 16), and **Deadly Assassin** (2 of 16), with their scrap lists. These are the outfits added by the Hunting & Trading Outfit Pack and The Deadly Assassin Outfit. The run log had 0 error lines.
- Selective GUI DLC install check in game: the Release DLC entries were temporarily backed up, and `install_dlc_packages` installed only The War Horse and Undead Nightmare from the dump folder. The package folders held only `__thumbnail.png`, and the manifests pointed to the `D:\RDR1 DLCs\...` STFS files. A debug Release TU9 run logged `XamContentCreateEnumerator: added 2 items to enumerator`, mounted those two original dump paths, and linked only `dlc0:` and `dlc1:` (no `dlc2:`). Selecting Undead Nightmare and creating a new save reached the saving-content screen, the `LOVE IN THE TIME OF PLAGUE` loading screen, and the opening Undead Nightmare scene. The log had 0 error lines. The folders were then restored: all 9 package folders, 9 headers, and 9 manifests are back, with no backup folders left, and the test `RDR2ZOMBIESAVE0.SAV` and its header were removed.
- Scope and limits: section 6.27 already recorded all 9 packages enumerated and mounted, the War Horse and Golden Guns notices, and Undead Nightmare opening gameplay with all 9 packages. The current checks add the outfit-pack content and confirm that the GUI installer's original-path manifests work and that a selected subset mounts without the other packages. Legends and Killers Pack, Liars and Cheats Pack, Myths and Mavericks Bonus Pack, and Outlaws To The End Co-Op Pack are multiplayer content; their packages are mounted, but their maps, modes, and missions were not played offline.
- Docs updated: `README.md`, `tools/README.md`, and the `tools/build_gui_release.py` README text now describe the checklist, **All**/**None**, and `--dlc-select`. Temporary scripts, screenshots, logs `RedemptionRecomp_040.log` through `RedemptionRecomp_054.log`, and `tools/__pycache__` were removed. The 9 installed DLC entries and 38 HD texture files were kept. `RDR2SAVE0.SAV` and `RDR2MPSAVE.SAV` were unchanged; the game rewrote `RDR2OPTIONS.SAV` during the launches.

### 6.30 Fix for title art overlay in gameplay (January 1, 2027)

- Problem: with HD textures on, the Armadillo Station town view had a translucent, blurry copy of a title screen landscape over the whole 3D view under the HUD. The title screen also showed a blurry title landscape instead of its normal sharp artwork.
- Cause: the two title screen RGBA8 textures `2a8b6669df0cad12` (1280x720) and `18a9b5605816abab` (160x90) are rendered by the game each frame, not loaded as fixed source images. Two dump runs gave different title artworks, alpha values and pixel content for these textures under the same hash file names. Their HD files were upscaled static snapshots from an earlier frame. With HD on, the game sampled the stale snapshot, and the 160x90 snapshot stayed on screen as a full-screen alpha overlay in town.
- Fix: removed `2a8b6669df0cad12.dds` and `18a9b5605816abab.dds` from `Release/textures/hd`. The HD folder now has 36 files: the 24 base-game and 12 Undead Nightmare loading screen artworks. `README.md` now notes that these two dumped textures are dynamic and must not be replaced.
- Check: a Release TU9 run with HD on and the 36 files reached the title screen, main menu, loading and Armadillo Station town. The title screen had its sharp artwork, the town screenshots matched the HD-off view with no title art overlay, the log showed 2 loading artwork replacements (`1024x512` to `2048x1024`, 12 mips), 0 HD warnings and 0 error lines. The overlay with the two old title HD files and the clean HD-off view were also captured for comparison.
- Cleanup: removed temporary scripts, screenshots, dump folder and logs `RedemptionRecomp_040.log` through `RedemptionRecomp_043.log`; the 9 installed DLC entries, 36 HD files, and existing campaign saves were kept (`RDR2OPTIONS.SAV` was rewritten by the launches).

### 6.31 Engine skip for dynamic HD textures and DLC selection review (January 1, 2027)

- Engine fix: `D3D12TextureCache::GetHdTextureContentHash` in the patched `texture_cache.cpp` now returns false when the base or mip memory range `MayRangeDifferFromGuestMemory` is true, or the base size is zero. `TryLoadHdTexture` and `QueueHdTextureDump` both use this hash, so the HD loader and the dump now skip textures that the GPU writes each frame. The regenerated `patches/rexglue-sdk-0.16.1-rdr1-xenos-opt.patch` changes 27 files (1,846 insertions, 78 deletions); `build_xenos_patch.ps1 -CheckOnly` passed and the Release `rexgpu-xenos-d3d12.dll` was rebuilt (SHA-256 `fc6ea753240ee70c6445fd1d393e59decbdd1c107aabb32bc8dea90e885da10f`).
- Title dump and skip check (Release TU9, HD on, dump on, dummy magenta 2048x1024 HD file for `2a8b6669df0cad12` and dummy cyan 512x256 HD file for `18a9b5605816abab`): 174 DDS files were dumped, and neither title hash was among them. The log had 0 title replacements, 0 HD warnings, and 0 error lines. The 1920x1080 title screenshot showed the normal sharp artwork (a different sunset landscape than the earlier run, as expected for a texture drawn each frame).
- Town check with the same two dummy title HD files plus the 36 Release loading-art HD files: the title stayed sharp and the 1920x1080 Armadillo Station town screenshot had no title-art overlay. The log showed 2 loading-art replacements (`1024x512` to `2048x1024`, 12 mips), 0 HD warnings, and 0 error lines. The dummy title files were skipped as intended.
- DLC selection code review: read the DLC parser, scanner, selector, installer, GUI checklist code, build flow, and CLI. Checks scanned `D:\RDR1 DLCs` (9 packages), selected by exact display name, package ID, case-insensitive partial display name, comma-separated names, and repeated names; omitted selectors selected all 9; missing and ambiguous selectors returned errors. A temporary install with **Golden Guns** and **The War Horse** replaced stale entries, kept a fake save under `00000001`, wrote only the selected headers, manifests, and package folders, and kept the original STFS paths in the manifests. A withdrawn-root Tk check showed 9 ticked checkbuttons, 8 selected after one untick, the none-selected note after **None**, all 9 after **All**, and removal of the checklist after clearing the field. The GUI window was not viewed on screen.
- Review fix: `--dlc-select` without `--dlc-dir` was silently ignored, and a bad selector failed only after a full build. `build_project` now resolves the DLC folder and selection before it prepares the work folder or builds, and reports `DLC selection needs a DLC folder or package.` for a missing folder. Checks: `py_compile` passed; `python tools/recomp_gui.py --check` exited 0; CLI `--dlc-select` without `--dlc-dir` exited 1 with the new message and did not create the work folder; a nonexistent selector failed before the build with the available package list. The 9 DLC entries in the Release `user` folder were not changed by these checks.
- Cleanup: removed the temporary dummy HD folder, dump folder, verification script, screenshots, `tools/__pycache__`, temp selectors/work folder, and new logs `RedemptionRecomp_039.log` through `RedemptionRecomp_041.log`; the 9 installed DLC entries, 36 HD files, and existing campaign saves were kept.

### 6.32 v1.1.0 release package and packaged compile check (January 1, 2027)

- Release package: `tools/build_gui_release.py` built `dist/RedemptionRecomp-GUI-win-amd64.zip` (180,681,627 bytes, 8,505 files, SHA-256 `2cb5be8c35af00df7c754eb3b3568cb843bbc7fe585873a83e777230d773c473`). `zipfile.testzip()` returned no error. The extracted package holds `RedemptionRecomp-GUI.exe`, `README.txt` with the DLC checklist steps, and `template/src/mod_menu.cpp`.
- Extracted package check: the frozen `RedemptionRecomp-GUI.exe --check` exited 0 and found the bundled tools, template, CMake, and portable sysroot.
- Packaged CLI compile with DLC selection: the extracted frozen GUI compiled the template in Release from the extracted game folder and TU9 `default.xexp`, with `--dlc-dir D:/RDR1 DLCs` and `--dlc-select "Golden Guns, The War Horse"`. The compile exited 0, included `mod_menu.cpp`, and built `RedemptionRecomp.exe` (61,651,968 bytes, SHA-256 `62fca2f795e618f953c9537bbf0dd4e420821415416c47e5e52a0d9a3c275fd0`). The built `user` folder held only the 2 selected DLC package folders, 2 headers, and 2 manifests; the manifests pointed to the original STFS files in `D:/RDR1 DLCs`.
- Packaged fail-fast check: the frozen GUI exited 1 for `--dlc-select "War Horse"` without `--dlc-dir`, printed `Compilation test failed: DLC selection needs a DLC folder or package.`, and did not create the work folder.
- Not checked for this package: the newly compiled executable was not launched in town, and the GUI window was not viewed on screen. The engine skip and town checks in section 6.31 used the source Release build with the rebuilt Release Xenos DLL.
- Cleanup: removed the extracted package folder, packaged work folder, logs, and temporary files after the checks; the 9 Release DLC entries, 36 HD files, and existing saves were kept.

## Decision

The boot test now runs on Title Update 9 (`0.0.9.1`) with the verified TU9 executable hash `1A284CDE0A9F0CF8`. TU9 menu, intro, and town gameplay pass, and the earlier base-run D3D12 `DEVICE_HUNG` hang did not reproduce after closing the town pause menu under TU9 or in the repeat base run.

The published `2AAB34E2` TU9 package's 26,200-byte `patch0_xenon.rpf` is a confirmed packaging defect. Its file table records only 7 blocks containing an RSC-style file, while the remaining 365 allocated blocks are byte-identical to the tail of the valid `2EA6AF6D` RPF6 archive. Xenia fails on the unmodified package with "Disc Read Error" and boots the TU9 title screen when the `2AAB34E2` executable patch is paired with the `2EA6AF6D` RPF6 archive. The boot-test update folder `title-update/tu9-altpatch` uses that archive and is safe for this boot test. WASAPI loopback confirmed nonzero audio output; listening with human ears was not checked.

The 60 FPS goal is complete on TU9. The hook selects the game's own 60 FPS swap target at default vsync; the final 300 s town run measured mean 59.373 FPS and median 60 FPS, with occasional 30 FPS frames when a frame exceeds 16.7 ms. The project also adds an optional BSD-3-Clause Xenos performance patch and a town test script. Release v1.0.0 is prepared as a source-only pre-release because the executable contains game-derived generated code. The helper-built RelWithDebInfo Xenos DLL also passed the town scene check with identical normalized log output; its 300 s run had mean 56.852 FPS and median 59 FPS, with more slow frames and a higher draw-call count than `final60` (section 6.14). The later profile-driven CPU pass (section 6.19) measured about 200-208% of one core, or 25-26% of this 8-thread PC, with the same 59.5 FPS mean and the same 2425 MHz GPU busy time.

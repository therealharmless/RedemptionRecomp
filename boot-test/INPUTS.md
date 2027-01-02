# Boot Test Inputs

Status: **base dump extracted into `boot-test/assets`; Title Update 9 (Media ID `2AAB34E2`) added under `boot-test/title-update/`.**

## What you provided

- [x] Full disc dump in `RDR1Recomp/private/disc/red dead.iso`.
- [x] Raw `.iso` file, kept unchanged.
- [x] Base disc only for the initial test.
- [x] Working copy extracted to `boot-test/assets/` with `default.xex` at its root.
- [x] Title Update 9 for Media ID `2AAB34E2`, copied from `D:\RedDeadRedemption_TU9\Title Update 9 - Media ID 2AAB34E2\5454082B\000B0000\tu00000001_00000000` to `title-update/tu00000001_00000000`.
- [x] Sister Title Update 9 package for Media ID `2EA6AF6D`, copied from `D:\RedDeadRedemption_TU9\Title Update 9 - Media ID 2EA6AF6D\5454082B\000B0000\tu00000005_00000000` to `title-update/tu00000005_00000000` for comparison and the working `patch0_xenon.rpf`.

## Recorded facts

- Disc edition: Original release (not Game of the Year), based on Media ID `2AAB34E2`.
- Region: World / NTSC, region-free according to public title records. Confirm the disc label if possible.
- Disc ID / serial: Title ID `5454082B`; Media ID `2AAB34E2`.
- XEX build string found in the base file: `rdr2_xenon_final.exe`.
- Dump file name: `red dead.iso`.
- Dump format: raw Xbox 360 ISO, XDVDFS partition at `0xFD90000` (XGD2 layout).
- Dump size: 7,838,695,424 bytes.
- Dump SHA-256: `67652fa867c1cef5fb92cc8c5ee70d374adb0019455e91cc90835cc30bcdcd01`.
- Root file count: 10 files (including 2 files in `$SystemUpdate/`); extracted size 6.70 GiB.
- `default.xex` size: 17,678,336 bytes.
- `default.xex` SHA-256: `9b4eb8f1fd63e7ead4d282a3a8ae1deecdf44111c5ec48edf037ef8c48730b01`.
- Title update: Title Update 9 added for Media ID `2AAB34E2`; the unmodified original package is stored in `title-update/tu00000001_00000000`.

## Root files in the ISO

```text
$SystemUpdate/su20076000_00000000
$SystemUpdate/system.manifest
AvatarAssetPack
AvatarAwards
arm00.bik
blk00.bik
default.xex
nxeart
rdr2_layer0.rpf
rdr2_layer1.rpf
```

## Title Update 9

### Main package (Media ID `2AAB34E2`)

- File: `title-update/tu00000001_00000000`
- Source: `D:\RedDeadRedemption_TU9\Title Update 9 - Media ID 2AAB34E2\5454082B\000B0000\tu00000001_00000000`
- Format: STFS title update package.
- Title ID: `5454082B`; Media ID: `2AAB34E2`.
- Size: 7,081,984 bytes.
- SHA-256: `498ac52d10a64ba4bbdd99246301bc0037240fd98c19265de0e32bf54bbb7105`.
- Matches the official Digiex TU9 download (`RedDeadRedemption_TU9.zip`) byte-for-byte.
- Published package contents:
  - `default.xexp`: 4,376,576 bytes, SHA-256 `5db35c28cb85990f3679bc5cda93955cc1253b8d90beb6e3cdae9ea68f92ce9f`. Installed at `assets/default.xexp`.
  - `dlcpatch0_xenon.rpf`: 1,079,296 bytes, SHA-256 `dbd1c594ad4b930719338750a8ec5c98e9a968c04e1800d2c964204de19837fe`.
  - `patch0_xenon.rpf`: 26,200 bytes, SHA-256 `d05a997b372a9a83f6f85974394d81dd95b6e48c24d42cb5dfe4b7c6797323e3` (defective; see the anomaly below).
- Repaired `title-update/tu9/` folder:
  - `default.xexp` and `dlcpatch0_xenon.rpf` from the main package.
  - `patch0_xenon.rpf` from the sister `2EA6AF6D` package: 1,523,712 bytes, valid RPF6, SHA-256 `238f252f7ca10f0b998fcaa393cf4dacfb22ee87a29dcdab29967cbbdcb2426d`.
- `patch0_xenon.rpf` anomaly:
  - The file starts `85 43 53 52 00 00 00 02 80 00 00 00 80 00 00 15` (RSC-style, not `RPF6`).
  - Its STFS chain is blocks 1334..1340 (7 blocks), and its STFS block SHA-1 hashes match the block data.
  - Blocks 1341..1705 (365 blocks) are still allocated in the package and are byte-identical to blocks 1341..1705 of the `2EA6AF6D` package's `patch0_xenon.rpf`, but the `2AAB34E2` directory entry for `patch0_xenon.rpf` lists only 7 blocks / 26,200 bytes.
  - The TU9 executable reads 16 bytes, closes the file, and calls `XamShowDirtyDiscErrorUI` when this package or its extracted folder is used as `UPDATE:`.
  - Independent Xenia check (section 5.6 of `RESULTS.md`): the unmodified package applies TU9 (`1A284CDE0A9F0CF8`) and then shows an in-game "Disc Read Error" dialog at `patch0_xenon.rpf`. An emulator-only control with the same `default.xexp` and the full `2EA6AF6D` RPF6 archive reaches the TU9 title screen. The anomaly is a packaging defect in the published package.

### Sister package (Media ID `2EA6AF6D`)

- File: `title-update/tu00000005_00000000`
- Source: `D:\RedDeadRedemption_TU9\Title Update 9 - Media ID 2EA6AF6D\5454082B\000B0000\tu00000005_00000000`
- Size: 7,081,984 bytes.
- SHA-256: `2983173dfb35c662493cc891b280cdead42438fd28d75de10389b85eef7be8ee`.
- Matches the official Digiex TU9 download byte-for-byte.
- Its `patch0_xenon.rpf` is 1,523,712 bytes, valid `RPF6` (`52 50 46 36 ...`), STFS chain blocks 1334..1705 (372 blocks), SHA-256 `238f252f7ca10f0b998fcaa393cf4dacfb22ee87a29dcdab29967cbbdcb2426d`.
- Its blocks 1341..1705 (365 blocks) are byte-identical to the orphan allocated blocks 1341..1705 of the `2AAB34E2` package. Its first 7 blocks (1334..1340) hold the RPF6 header and directory, which are missing from the `2AAB34E2` payload.

### Repaired update folders (`title-update/tu9/` and `title-update/tu9-altpatch/`)

Used because the main package's `patch0_xenon.rpf` fails the TU9 RPF6 check. Both folders now hold the same repaired files:

- `default.xexp` from the main `2AAB34E2` package (SHA-256 `5db35c28...`).
- `dlcpatch0_xenon.rpf` from the main `2AAB34E2` package (SHA-256 `dbd1c594...`; identical in both TU9 packages).
- `patch0_xenon.rpf` from the `2EA6AF6D` package (1,523,712 bytes, SHA-256 `238f252f...`).

`tools/prepare_tu9.py` writes the same repaired files to both folders. `tu9-altpatch/` is the compatibility path used by `tools/play.ps1` and the test scripts. ReXGlue mounts either folder as `update:` when launched with `--title.update_root=title-update/tu9` or `--title.update_root=title-update/tu9-altpatch`. Xenia testing confirmed that the published `2AAB34E2` `patch0_xenon.rpf` is a packaging defect and that this `2EA6AF6D` RPF6 archive is the correct replacement: it supplies the missing RPF6 header and the same archive tail already allocated in the `2AAB34E2` package. Using these folders is safe for the boot test.

## Project settings

- Project: `RedemptionRecomp` in `boot-test/`.
- Manifest: `RedemptionRecomp_manifest.toml`.
- Entry point: `assets/default.xex`.
- Game root: `assets`.
- Title update executable patch: `assets/default.xexp` (TU9; ReXGlue 0.16.1 applies it automatically beside `assets/default.xex`).
- Title update data root for boot tests: `title-update/tu9-altpatch`.
- `assets/`, `generated/`, `out/`, `logs/`, `title-update/`, and common game file types are blocked by `boot-test/.gitignore`.

#!/usr/bin/env python3
"""Verify and unpack the Red Dead Redemption TU9 files for the boot test.

This script reads the two STFS title update packages that the user supplies.
It does not download game data. It checks the known hashes, extracts the
files, and builds the repaired update folders:

  default.xexp and dlcpatch0_xenon.rpf from the main 2AAB34E2 package
  patch0_xenon.rpf from the sister 2EA6AF6D package

The published main patch0_xenon.rpf is defective, so both output folders use
the valid RPF6 archive from the sister package. Use --check-only to print the
result without writing files.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

MAIN_PACKAGE_SHA256 = "498ac52d10a64ba4bbdd99246301bc0037240fd98c19265de0e32bf54bbb7105"
ALT_PACKAGE_SHA256 = "2983173dfb35c662493cc891b280cdead42438fd28d75de10389b85eef7be8ee"

MAIN_FILES = {
    "default.xexp": (4_376_576, "5db35c28cb85990f3679bc5cda93955cc1253b8d90beb6e3cdae9ea68f92ce9f"),
    "dlcpatch0_xenon.rpf": (1_079_296, "dbd1c594ad4b930719338750a8ec5c98e9a968c04e1800d2c964204de19837fe"),
    "patch0_xenon.rpf": (26_200, "d05a997b372a9a83f6f85974394d81dd95b6e48c24d42cb5dfe4b7c6797323e3"),
}
REPAIRED_PATCH0_SHA256 = "238f252f7ca10f0b998fcaa393cf4dacfb22ee87a29dcdab29967cbbdcb2426d"
REPAIRED_PATCH0_SIZE = 1_523_712
PATCH0_START_BLOCK = 1334
PATCH0_TAIL_START_BLOCK = 1341
PATCH0_TAIL_BLOCK_COUNT = 365
STFS_BLOCK_SIZE = 0x1000
STFS_BLOCKS_PER_HASH_TABLE = 170


class Tu9Error(Exception):
    """A verification or package error."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_uint24_le(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16)


@dataclass(frozen=True)
class DirectoryEntry:
    name: str
    directory: bool
    contiguous: bool
    valid_blocks: int
    allocated_blocks: int
    start_block: int
    length: int


@dataclass
class StfsPackage:
    path: Path
    data: bytes
    block_base: int
    read_only: bool
    file_table_block: int
    file_table_count: int
    total_blocks: int
    free_blocks: int
    entries: list[DirectoryEntry]

    @classmethod
    def load(cls, path: Path) -> "StfsPackage":
        data = path.read_bytes()
        if len(data) < 0x1000 or data[:4] not in (b"CON ", b"LIVE", b"PIRS"):
            raise Tu9Error(f"{path} is not an STFS package")

        descriptor = cls._find_volume_descriptor(data)
        if descriptor is None:
            raise Tu9Error(f"{path}: STFS volume descriptor not found")
        file_table_count, file_table_block, total_blocks, free_blocks, read_only = descriptor

        block_base = cls._find_block_base(data, file_table_block, file_table_count)
        if block_base is None:
            raise Tu9Error(f"{path}: cannot find the STFS data block base")

        package = cls(
            path=path,
            data=data,
            block_base=block_base,
            read_only=read_only,
            file_table_block=file_table_block,
            file_table_count=file_table_count,
            total_blocks=total_blocks,
            free_blocks=free_blocks,
            entries=[],
        )
        package.entries = package._read_directory()
        return package

    @staticmethod
    def _find_volume_descriptor(data: bytes) -> tuple[int, int, int, int, bool] | None:
        # STFSVolumeDescriptor is 0x24 bytes. In these packages it sits at 0x379,
        # but search the header to avoid a hard-coded metadata offset.
        for offset in range(0, 0x1000 - 0x24):
            if data[offset] != 0x24 or data[offset + 1] != 0x00:
                continue
            flags = data[offset + 2]
            if flags & ~0x0F:
                continue
            file_table_count = struct.unpack_from("<H", data, offset + 3)[0]
            file_table_block = read_uint24_le(data, offset + 5)
            total_blocks = struct.unpack_from(">I", data, offset + 28)[0]
            free_blocks = struct.unpack_from(">I", data, offset + 32)[0]
            if not (1 <= file_table_count <= 64):
                continue
            if not (1 <= total_blocks <= 4_913_000):
                continue
            if total_blocks * STFS_BLOCK_SIZE > len(data):
                continue
            if free_blocks > total_blocks:
                continue
            if offset != 0x379:
                continue
            read_only = bool(flags & 0x01)
            return file_table_count, file_table_block, total_blocks, free_blocks, read_only
        return None

    @staticmethod
    def _parse_directory_block(block: bytes) -> list[DirectoryEntry]:
        entries: list[DirectoryEntry] = []
        for index in range(0x40):
            entry = block[index * 0x40 : (index + 1) * 0x40]
            flags = entry[40]
            name_length = flags & 0x3F
            directory = bool(flags & 0x80)
            contiguous = bool(flags & 0x40)
            if name_length == 0:
                continue
            if name_length > 40:
                raise Tu9Error("Invalid STFS directory entry name length")
            name = entry[:name_length].decode("utf-8", errors="replace")
            valid_blocks = read_uint24_le(entry, 41)
            allocated_blocks = read_uint24_le(entry, 44)
            start_block = read_uint24_le(entry, 47)
            length = struct.unpack_from(">I", entry, 52)[0]
            entries.append(
                DirectoryEntry(
                    name=name,
                    directory=directory,
                    contiguous=contiguous,
                    valid_blocks=valid_blocks,
                    allocated_blocks=allocated_blocks,
                    start_block=start_block,
                    length=length,
                )
            )
        return entries

    @classmethod
    def _find_block_base(
        cls, data: bytes, file_table_block: int, file_table_count: int
    ) -> int | None:
        # The first directory block must hold a valid entry table. Try 4 KB
        # aligned bases in the first 0x20000 bytes.
        for base in range(0, 0x20000, STFS_BLOCK_SIZE):
            directory_offset = base + file_table_block * STFS_BLOCK_SIZE
            if directory_offset + STFS_BLOCK_SIZE > len(data):
                continue
            try:
                entries = cls._parse_directory_block(
                    data[directory_offset : directory_offset + STFS_BLOCK_SIZE]
                )
            except Tu9Error:
                continue
            if not entries:
                continue
            if file_table_count > 1 and len(entries) < 1:
                continue
            # Prefer a directory that names a known TU9 file.
            names = {entry.name for entry in entries}
            if names & {"default.xexp", "dlcpatch0_xenon.rpf", "patch0_xenon.rpf"}:
                return base
        return None

    def _read_directory(self) -> list[DirectoryEntry]:
        entries: list[DirectoryEntry] = []
        for table_index in range(self.file_table_count):
            block = self.block_data(self.file_table_block + table_index)
            entries.extend(self._parse_directory_block(block))
        return entries

    def block_offset(self, block: int) -> int:
        if not self.read_only:
            raise Tu9Error(f"{self.path}: only read-only STFS packages are supported")
        # Read-only STFS layout: group 0 (blocks 0..169) follows the header.
        # Then come one level-1 block, and for each later group a level-0
        # hash table block followed by its 170 data blocks.
        base_block = self.block_base // STFS_BLOCK_SIZE
        if block < STFS_BLOCKS_PER_HASH_TABLE:
            physical_block = base_block + block
        else:
            physical_block = base_block + block + block // STFS_BLOCKS_PER_HASH_TABLE + 1
        return physical_block * STFS_BLOCK_SIZE

    def block_data(self, block: int) -> bytes:
        offset = self.block_offset(block)
        if offset + STFS_BLOCK_SIZE > len(self.data):
            raise Tu9Error(f"{self.path}: block {block} is outside the package")
        return self.data[offset : offset + STFS_BLOCK_SIZE]

    def _hash_entry_info(self, block: int) -> tuple[int, int]:
        group = block // STFS_BLOCKS_PER_HASH_TABLE
        index = block % STFS_BLOCKS_PER_HASH_TABLE
        base_block = self.block_base // STFS_BLOCK_SIZE
        if group == 0:
            table_block = base_block - 1
        else:
            table_block = base_block + group * (STFS_BLOCKS_PER_HASH_TABLE + 1)
        offset = table_block * STFS_BLOCK_SIZE + index * 0x18
        raw = struct.unpack_from(">I", self.data, offset + 20)[0]
        return raw >> 30, raw & 0xFFFFFF

    def _entry_blocks(self, entry: DirectoryEntry) -> list[int]:
        if entry.valid_blocks == 0:
            return []
        if entry.start_block >= self.total_blocks:
            raise Tu9Error(f"{self.path}: {entry.name} starts past the package block count")
        if entry.valid_blocks > entry.allocated_blocks:
            raise Tu9Error(f"{self.path}: {entry.name} has more valid blocks than allocated blocks")
        if entry.contiguous:
            blocks = [entry.start_block + index for index in range(entry.valid_blocks)]
            if blocks[-1] >= self.total_blocks:
                raise Tu9Error(f"{self.path}: {entry.name} extends past the package block count")
            return blocks

        # Non-contiguous files follow the next-block field in each level-0
        # hash table entry. The sentinel is 0xFFFFFF.
        blocks: list[int] = []
        seen: set[int] = set()
        block = entry.start_block
        for _ in range(entry.valid_blocks):
            if block >= self.total_blocks:
                raise Tu9Error(f"{self.path}: {entry.name} chain leaves the package")
            if block in seen:
                raise Tu9Error(f"{self.path}: {entry.name} chain loops at block {block}")
            blocks.append(block)
            seen.add(block)
            state, next_block = self._hash_entry_info(block)
            if state != 2:
                raise Tu9Error(f"{self.path}: {entry.name} uses free block {block}")
            if next_block == 0xFFFFFF:
                if len(blocks) != entry.valid_blocks:
                    raise Tu9Error(f"{self.path}: {entry.name} chain ends early")
            else:
                block = next_block
        return blocks

    def read_entry(self, entry: DirectoryEntry) -> bytes:
        if entry.directory:
            raise Tu9Error(f"{self.path}: {entry.name} is a directory")
        blocks = self._entry_blocks(entry)
        payload = b"".join(self.block_data(block) for block in blocks)
        if len(payload) < entry.length:
            raise Tu9Error(f"{self.path}: {entry.name} data is shorter than its directory length")
        return payload[: entry.length]

    def entry(self, name: str) -> DirectoryEntry:
        matches = [entry for entry in self.entries if entry.name == name and not entry.directory]
        if len(matches) != 1:
            raise Tu9Error(f"{self.path}: expected one file named {name}, found {len(matches)}")
        return matches[0]


def verify_checksum(label: str, data: bytes, expected_size: int, expected_sha256: str) -> None:
    if len(data) != expected_size:
        raise Tu9Error(f"{label}: size is {len(data)}, expected {expected_size}")
    actual = sha256(data)
    if actual != expected_sha256:
        raise Tu9Error(f"{label}: SHA-256 is {actual}, expected {expected_sha256}")


def check_package_file(path: Path, expected_sha256: str) -> str:
    if not path.is_file():
        raise Tu9Error(f"Missing package: {path}")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise Tu9Error(
            f"{path}: SHA-256 is {actual}, expected {expected_sha256}. "
            "Use the unmodified title update packages."
        )
    return actual


def prepare(
    main_path: Path,
    alt_path: Path,
    output_root: Path,
    assets_dir: Path | None,
    check_only: bool,
) -> None:
    main_sha = check_package_file(main_path, MAIN_PACKAGE_SHA256)
    alt_sha = check_package_file(alt_path, ALT_PACKAGE_SHA256)
    print(f"Main package: {main_path} ({main_path.stat().st_size} bytes)")
    print(f"  SHA-256 OK: {main_sha}")
    print(f"Alt package:  {alt_path} ({alt_path.stat().st_size} bytes)")
    print(f"  SHA-256 OK: {alt_sha}")

    main_pkg = StfsPackage.load(main_path)
    alt_pkg = StfsPackage.load(alt_path)
    print(
        "Main STFS: "
        f"blocks={main_pkg.total_blocks}, free={main_pkg.free_blocks}, "
        f"files={len(main_pkg.entries)}, data_base=0x{main_pkg.block_base:X}"
    )
    print(
        "Alt STFS:  "
        f"blocks={alt_pkg.total_blocks}, free={alt_pkg.free_blocks}, "
        f"files={len(alt_pkg.entries)}, data_base=0x{alt_pkg.block_base:X}"
    )

    main_data: dict[str, bytes] = {}
    for name, (expected_size, expected_hash) in MAIN_FILES.items():
        entry = main_pkg.entry(name)
        data = main_pkg.read_entry(entry)
        verify_checksum(f"Main {name}", data, expected_size, expected_hash)
        main_data[name] = data
        print(f"  {name}: {expected_size} bytes, SHA-256 OK")

    main_patch = main_data["patch0_xenon.rpf"]
    if not main_patch.startswith(bytes.fromhex("85 43 53 52")):
        raise Tu9Error("Main patch0_xenon.rpf does not have the expected broken RSC header")
    if main_patch.startswith(b"RPF6"):
        raise Tu9Error("Main patch0_xenon.rpf is RPF6; this does not match the known 2AAB34E2 package")

    alt_patch_entry = alt_pkg.entry("patch0_xenon.rpf")
    alt_patch = alt_pkg.read_entry(alt_patch_entry)
    verify_checksum(
        "Sister patch0_xenon.rpf",
        alt_patch,
        REPAIRED_PATCH0_SIZE,
        REPAIRED_PATCH0_SHA256,
    )
    if not alt_patch.startswith(b"RPF6"):
        raise Tu9Error("Sister patch0_xenon.rpf does not have an RPF6 header")
    print(
        f"  Sister patch0_xenon.rpf: {REPAIRED_PATCH0_SIZE} bytes, "
        "RPF6 header, SHA-256 OK"
    )

    main_patch_entry = main_pkg.entry("patch0_xenon.rpf")
    if main_patch_entry.start_block != PATCH0_START_BLOCK or main_patch_entry.valid_blocks != 7:
        raise Tu9Error(
            "Main patch0_xenon.rpf directory entry changed: "
            f"start={main_patch_entry.start_block}, valid={main_patch_entry.valid_blocks}"
        )
    if alt_patch_entry.start_block != PATCH0_START_BLOCK or alt_patch_entry.valid_blocks != 372:
        raise Tu9Error(
            "Alt patch0_xenon.rpf directory entry changed: "
            f"start={alt_patch_entry.start_block}, valid={alt_patch_entry.valid_blocks}"
        )

    # The broken main package still allocates blocks 1341..1705. They must
    # match the tail of the full alt archive block for block.
    if main_pkg.block_base != alt_pkg.block_base:
        raise Tu9Error("The two packages use different STFS data block bases")
    for index in range(PATCH0_TAIL_BLOCK_COUNT):
        block = PATCH0_TAIL_START_BLOCK + index
        if main_pkg.block_data(block) != alt_pkg.block_data(block):
            raise Tu9Error(f"Package tail mismatch at STFS block {block}")
    print(
        f"Tail check OK: {PATCH0_TAIL_BLOCK_COUNT} allocated blocks "
        f"({PATCH0_TAIL_START_BLOCK}..{PATCH0_TAIL_START_BLOCK + PATCH0_TAIL_BLOCK_COUNT - 1}) "
        "match between packages"
    )
    print("Conclusion: main patch0_xenon.rpf is the known packaging defect; the sister RPF6 replaces it.")

    if check_only:
        print("Check only: no files were written.")
        return

    tu9_dir = output_root / "tu9"
    alt_dir = output_root / "tu9-altpatch"
    tu9_dir.mkdir(parents=True, exist_ok=True)
    alt_dir.mkdir(parents=True, exist_ok=True)

    repaired_files = {
        "default.xexp": main_data["default.xexp"],
        "dlcpatch0_xenon.rpf": main_data["dlcpatch0_xenon.rpf"],
        "patch0_xenon.rpf": alt_patch,
    }
    for name, data in repaired_files.items():
        (tu9_dir / name).write_bytes(data)
        (alt_dir / name).write_bytes(data)

    print(f"Wrote {tu9_dir} (repaired update folder with the sister RPF6 patch0)")
    print(f"Wrote {alt_dir} (compatibility copy of the repaired update folder)")

    if assets_dir is not None:
        assets_dir.mkdir(parents=True, exist_ok=True)
        target = assets_dir / "default.xexp"
        target.write_bytes(main_data["default.xexp"])
        print(f"Installed {target} (SHA-256 {sha256(main_data['default.xexp'])})")

    # Verify both written folders.
    for out_dir in (tu9_dir, alt_dir):
        for name, expected in repaired_files.items():
            path = out_dir / name
            written = path.read_bytes()
            if written != expected:
                raise Tu9Error(f"Written file verification failed: {path}")
        if not (out_dir / "patch0_xenon.rpf").read_bytes().startswith(b"RPF6"):
            raise Tu9Error(f"Repaired patch0_xenon.rpf lacks an RPF6 header: {out_dir}")
    print(
        "Written update folders verified: both have the repaired "
        f"{REPAIRED_PATCH0_SIZE}-byte RPF6 patch0_xenon.rpf "
        f"(SHA-256 {REPAIRED_PATCH0_SHA256})."
    )


def default_paths() -> tuple[Path, Path, Path, Path]:
    repo_root = Path(__file__).resolve().parent.parent
    boot_test = repo_root / "boot-test"
    update_root = boot_test / "title-update"
    return (
        update_root / "tu00000001_00000000",
        update_root / "tu00000005_00000000",
        update_root,
        boot_test / "assets",
    )


def main() -> int:
    main_default, alt_default, output_default, assets_default = default_paths()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--main-package", type=Path, default=main_default, help="2AAB34E2 TU9 STFS package")
    parser.add_argument("--alt-package", type=Path, default=alt_default, help="2EA6AF6D TU9 STFS package")
    parser.add_argument("--output-root", type=Path, default=output_default, help="folder for tu9 and tu9-altpatch")
    parser.add_argument("--assets-dir", type=Path, default=assets_default, help="game root that receives default.xexp")
    parser.add_argument("--no-install-assets", action="store_true", help="do not copy default.xexp into the game root")
    parser.add_argument("--check-only", action="store_true", help="verify packages and print results only")
    args = parser.parse_args()

    assets_dir = None if args.no_install_assets else args.assets_dir
    try:
        prepare(
            args.main_package.resolve(),
            args.alt_package.resolve(),
            args.output_root.resolve(),
            assets_dir.resolve() if assets_dir is not None else None,
            args.check_only,
        )
    except (OSError, Tu9Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

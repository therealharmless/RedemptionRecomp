"""Regression tests for tools/prepare_tu9.py."""

from __future__ import annotations

import contextlib
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import prepare_tu9


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_entry(
    name: str,
    data: bytes,
    *,
    start_block: int = 1,
    valid_blocks: int = 1,
) -> prepare_tu9.DirectoryEntry:
    return prepare_tu9.DirectoryEntry(
        name=name,
        directory=False,
        contiguous=True,
        valid_blocks=valid_blocks,
        allocated_blocks=valid_blocks,
        start_block=start_block,
        length=len(data),
    )


class FakePackage:
    def __init__(
        self,
        files: dict[str, tuple[prepare_tu9.DirectoryEntry, bytes]],
        blocks: dict[int, bytes] | None = None,
    ) -> None:
        self._files = files
        self._blocks = blocks or {}
        self.entries = [entry for entry, _ in files.values()]
        self.total_blocks = 1706
        self.free_blocks = 0
        self.block_base = 0xC000

    def entry(self, name: str) -> prepare_tu9.DirectoryEntry:
        return self._files[name][0]

    def read_entry(self, entry: prepare_tu9.DirectoryEntry) -> bytes:
        return self._files[entry.name][1]

    def block_data(self, block: int) -> bytes:
        return self._blocks.get(block, b"tail")


DEFAULT_XEXP = b"default.xexp-main"
DLC_PATCH = b"dlcpatch0_xenon.rpf-main"
BROKEN_PATCH = bytes.fromhex("85435352") + b"-broken-patch0"
REPAIRED_PATCH = b"RPF6" + b"-repaired-patch0"


class PrepareTu9Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.main_package = self.root / "tu00000001_00000000"
        self.alt_package = self.root / "tu00000005_00000000"
        self.output_root = self.root / "out"
        self.assets_dir = self.root / "assets"

    def run_prepare(
        self,
        *,
        main_patch: bytes = BROKEN_PATCH,
        alt_patch: bytes = REPAIRED_PATCH,
        main_blocks: dict[int, bytes] | None = None,
        alt_blocks: dict[int, bytes] | None = None,
        check_only: bool = False,
        install_assets: bool = True,
        expected_main_sha: str | None = None,
        expected_alt_sha: str | None = None,
    ) -> str:
        main_package_data = b"main-package"
        alt_package_data = b"alt-package"
        self.main_package.write_bytes(main_package_data)
        self.alt_package.write_bytes(alt_package_data)

        main_files = {
            "default.xexp": (len(DEFAULT_XEXP), sha256(DEFAULT_XEXP)),
            "dlcpatch0_xenon.rpf": (len(DLC_PATCH), sha256(DLC_PATCH)),
            "patch0_xenon.rpf": (len(main_patch), sha256(main_patch)),
        }
        main_entries = {
            "default.xexp": (make_entry("default.xexp", DEFAULT_XEXP), DEFAULT_XEXP),
            "dlcpatch0_xenon.rpf": (
                make_entry("dlcpatch0_xenon.rpf", DLC_PATCH),
                DLC_PATCH,
            ),
            "patch0_xenon.rpf": (
                make_entry(
                    "patch0_xenon.rpf",
                    main_patch,
                    start_block=prepare_tu9.PATCH0_START_BLOCK,
                    valid_blocks=7,
                ),
                main_patch,
            ),
        }
        alt_entries = {
            "patch0_xenon.rpf": (
                make_entry(
                    "patch0_xenon.rpf",
                    alt_patch,
                    start_block=prepare_tu9.PATCH0_START_BLOCK,
                    valid_blocks=372,
                ),
                alt_patch,
            ),
        }
        main_pkg = FakePackage(main_entries, main_blocks)
        alt_pkg = FakePackage(alt_entries, alt_blocks)

        output = io.StringIO()
        with mock.patch.multiple(
            prepare_tu9,
            MAIN_PACKAGE_SHA256=(
                expected_main_sha
                if expected_main_sha is not None
                else sha256(main_package_data)
            ),
            ALT_PACKAGE_SHA256=(
                expected_alt_sha
                if expected_alt_sha is not None
                else sha256(alt_package_data)
            ),
            MAIN_FILES=main_files,
            REPAIRED_PATCH0_SIZE=len(alt_patch),
            REPAIRED_PATCH0_SHA256=sha256(alt_patch),
        ), mock.patch.object(
            prepare_tu9.StfsPackage,
            "load",
            side_effect=[main_pkg, alt_pkg],
        ):
            with contextlib.redirect_stdout(output):
                prepare_tu9.prepare(
                    self.main_package,
                    self.alt_package,
                    self.output_root,
                    self.assets_dir if install_assets else None,
                    check_only,
                )
        return output.getvalue()

    def test_writes_repaired_files_to_both_update_folders(self) -> None:
        stdout = self.run_prepare()

        for folder in ("tu9", "tu9-altpatch"):
            base = self.output_root / folder
            self.assertEqual((base / "default.xexp").read_bytes(), DEFAULT_XEXP)
            self.assertEqual(
                (base / "dlcpatch0_xenon.rpf").read_bytes(),
                DLC_PATCH,
            )
            repaired = (base / "patch0_xenon.rpf").read_bytes()
            self.assertEqual(repaired, REPAIRED_PATCH)
            self.assertTrue(repaired.startswith(b"RPF6"))
            self.assertNotEqual(repaired, BROKEN_PATCH)

        self.assertEqual((self.assets_dir / "default.xexp").read_bytes(), DEFAULT_XEXP)
        self.assertIn("Written update folders verified", stdout)

    def test_check_only_writes_no_files(self) -> None:
        stdout = self.run_prepare(check_only=True)

        self.assertFalse(self.output_root.exists())
        self.assertFalse(self.assets_dir.exists())
        self.assertIn("Check only: no files were written.", stdout)

    def test_no_install_assets_leaves_assets_folder_alone(self) -> None:
        self.run_prepare(install_assets=False)

        repaired = self.output_root / "tu9" / "patch0_xenon.rpf"
        self.assertEqual(repaired.read_bytes(), REPAIRED_PATCH)
        self.assertFalse(self.assets_dir.exists())

    def test_rejects_tampered_main_package_hash(self) -> None:
        with self.assertRaisesRegex(
            prepare_tu9.Tu9Error,
            "Use the unmodified title update packages",
        ):
            self.run_prepare(expected_main_sha="0" * 64)

    def test_rejects_unexpected_main_patch_header(self) -> None:
        with self.assertRaisesRegex(
            prepare_tu9.Tu9Error,
            "expected broken RSC header",
        ):
            self.run_prepare(main_patch=b"RPF6-not-the-published-main-patch")

    def test_rejects_sister_patch_without_rpf6_header(self) -> None:
        with self.assertRaisesRegex(
            prepare_tu9.Tu9Error,
            "does not have an RPF6 header",
        ):
            self.run_prepare(alt_patch=b"BAD!-not-rpf6")

    def test_rejects_tail_block_mismatch(self) -> None:
        with self.assertRaisesRegex(
            prepare_tu9.Tu9Error,
            "Package tail mismatch at STFS block 1341",
        ):
            self.run_prepare(
                main_blocks={1341: b"main-tail"},
                alt_blocks={1341: b"alt-tail"},
            )

    def test_cli_rejects_bad_package_and_reports_error(self) -> None:
        paths = (
            self.main_package,
            self.alt_package,
            self.output_root,
            self.assets_dir,
        )
        stderr = io.StringIO()
        with mock.patch.object(
            prepare_tu9,
            "default_paths",
            return_value=paths,
        ), mock.patch.object(
            prepare_tu9,
            "prepare",
            side_effect=prepare_tu9.Tu9Error("bad package"),
        ), mock.patch.object(
            sys,
            "argv",
            ["prepare_tu9.py", "--no-install-assets", "--check-only"],
        ), contextlib.redirect_stderr(stderr):
            result = prepare_tu9.main()

        self.assertEqual(result, 1)
        self.assertIn("ERROR: bad package", stderr.getvalue())

    def test_cli_no_install_assets_passes_none_and_check_only(self) -> None:
        paths = (
            self.main_package,
            self.alt_package,
            self.output_root,
            self.assets_dir,
        )
        with mock.patch.object(
            prepare_tu9,
            "default_paths",
            return_value=paths,
        ), mock.patch.object(
            prepare_tu9,
            "prepare",
        ) as prepare_mock, mock.patch.object(
            sys,
            "argv",
            ["prepare_tu9.py", "--no-install-assets", "--check-only"],
        ):
            result = prepare_tu9.main()

        self.assertEqual(result, 0)
        prepare_mock.assert_called_once()
        args = prepare_mock.call_args.args
        self.assertIsNone(args[3])
        self.assertTrue(args[4])


if __name__ == "__main__":
    unittest.main()

"""Regression tests for tools/build_gui_release.py."""

from __future__ import annotations

import argparse
import contextlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import build_gui_release

RELEASE_NAME = build_gui_release.XENOS_MODULES["Release"]
RD_NAME = build_gui_release.XENOS_MODULES["RelWithDebInfo"]


class BuildGuiReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.tools = self.root / "tools"
        self.stock_bin = self.tools / "rexglue-sdk" / "win-amd64" / "bin"
        self.stock_bin.mkdir(parents=True)
        self.output_dirs = (
            self.root / "boot/out/build/win-amd64",
            self.root / "boot/logs/rexglue-src/out/win-amd64",
        )
        for output_dir in self.output_dirs:
            output_dir.mkdir(parents=True)
        self.stage = self.root / "stage"
        self.dist = self.root / "dist"

        patcher = mock.patch.multiple(
            build_gui_release,
            TOOLS=self.tools,
            XENOS_OUTPUT_DIRS=self.output_dirs,
            STAGE=self.stage,
            DIST=self.dist,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, path: Path, data: bytes) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_find_xenos_module_accepts_patched_defaults_for_both_configs(self) -> None:
        self.write(self.stock_bin / RELEASE_NAME, b"stock-release")
        self.write(self.stock_bin / RD_NAME, b"stock-rd")
        release = self.write(
            self.output_dirs[0] / "Release" / RELEASE_NAME,
            b"patched-release-hd_textures",
        )
        relwithdebinfo = self.write(
            self.output_dirs[1] / "RelWithDebInfo" / RD_NAME,
            b"patched-rd-hd_textures",
        )

        self.assertEqual(
            build_gui_release.find_xenos_module("Release", ""),
            release,
        )
        self.assertEqual(
            build_gui_release.find_xenos_module("RelWithDebInfo", ""),
            relwithdebinfo,
        )

    def test_find_xenos_module_skips_stock_copy_in_first_output_dir(self) -> None:
        stock = b"stock-release"
        self.write(self.stock_bin / RELEASE_NAME, stock)
        self.write(self.output_dirs[0] / "Release" / RELEASE_NAME, stock)
        patched = self.write(
            self.output_dirs[1] / "Release" / RELEASE_NAME,
            b"patched-release-hd_textures",
        )

        self.assertEqual(
            build_gui_release.find_xenos_module("Release", ""),
            patched,
        )

    def test_find_xenos_module_rejects_stock_override(self) -> None:
        stock = b"stock-release"
        self.write(self.stock_bin / RELEASE_NAME, stock)
        override = self.write(self.root / "stock-copy.dll", stock)

        with self.assertRaisesRegex(RuntimeError, "is the stock Xenos module"):
            build_gui_release.find_xenos_module("Release", str(override))

    def test_find_xenos_module_rejects_override_without_hd_textures(self) -> None:
        self.write(self.stock_bin / RELEASE_NAME, b"stock-release")
        override = self.write(self.root / "old-module.dll", b"old-patched-module")

        with self.assertRaisesRegex(RuntimeError, "no HD textures option"):
            build_gui_release.find_xenos_module("Release", str(override))

    def test_find_xenos_module_rejects_default_copy_without_hd_textures(self) -> None:
        self.write(self.stock_bin / RELEASE_NAME, b"stock-release")
        self.write(
            self.output_dirs[0] / "Release" / RELEASE_NAME,
            b"old-patched-module",
        )

        with self.assertRaisesRegex(RuntimeError, "no HD textures option"):
            build_gui_release.find_xenos_module("Release", "")

    def test_find_xenos_module_rejects_missing_override(self) -> None:
        with self.assertRaisesRegex(
            FileNotFoundError,
            "Missing patched Release Xenos module",
        ):
            build_gui_release.find_xenos_module(
                "Release",
                str(self.root / "missing.dll"),
            )

    def test_find_xenos_module_rejects_only_stock_defaults(self) -> None:
        stock = b"stock-rd"
        self.write(self.stock_bin / RD_NAME, stock)
        self.write(self.output_dirs[0] / "RelWithDebInfo" / RD_NAME, stock)

        with self.assertRaisesRegex(
            RuntimeError,
            "Only stock RelWithDebInfo Xenos modules were found",
        ):
            build_gui_release.find_xenos_module("RelWithDebInfo", "")

    def test_stage_xenos_modules_copies_release_and_relwithdebinfo(self) -> None:
        release = self.write(
            self.root / "release-source.dll",
            b"patched-release-hd_textures",
        )
        relwithdebinfo = self.write(
            self.root / "rd-source.dll",
            b"patched-rd-hd_textures",
        )
        args = argparse.Namespace(
            xenos_release_dll=str(release),
            xenos_relwithdebinfo_dll=str(relwithdebinfo),
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            build_gui_release.stage_xenos_modules(args)

        destination_bin = self.stage / "tools" / "rexglue-sdk" / "win-amd64" / "bin"
        self.assertEqual(
            (destination_bin / RELEASE_NAME).read_bytes(),
            release.read_bytes(),
        )
        self.assertEqual(
            (destination_bin / RD_NAME).read_bytes(),
            relwithdebinfo.read_bytes(),
        )
        self.assertIn("Staged patched Release Xenos module", stdout.getvalue())
        self.assertIn(
            "Staged patched RelWithDebInfo Xenos module",
            stdout.getvalue(),
        )

    def test_write_zip_uses_relative_stage_paths(self) -> None:
        self.write(self.stage / "README.txt", b"readme")
        self.write(
            self.stage / "tools" / "rexglue-sdk" / "sample.dll",
            b"dll",
        )

        zip_path = build_gui_release.write_zip()

        self.assertEqual(zip_path, self.dist / build_gui_release.ZIP_NAME)
        with zipfile.ZipFile(zip_path) as archive:
            self.assertEqual(
                set(archive.namelist()),
                {"README.txt", "tools/rexglue-sdk/sample.dll"},
            )
            self.assertEqual(archive.read("README.txt"), b"readme")
            self.assertIsNone(archive.testzip())

    def test_package_readme_documents_patched_modules_and_tu9_repair(self) -> None:
        text = build_gui_release.README_TEXT

        self.assertIn("patched Xenos graphics modules", text)
        self.assertIn("HD textures", text)
        self.assertIn("defective patch0_xenon.rpf", text)
        self.assertIn("2EA6AF6D", text)

    def test_parse_args_accepts_xenos_overrides(self) -> None:
        args = build_gui_release.parse_args(
            [
                "--xenos-release-dll",
                "release.dll",
                "--xenos-relwithdebinfo-dll",
                "rd.dll",
            ]
        )

        self.assertEqual(args.xenos_release_dll, "release.dll")
        self.assertEqual(args.xenos_relwithdebinfo_dll, "rd.dll")


if __name__ == "__main__":
    unittest.main()

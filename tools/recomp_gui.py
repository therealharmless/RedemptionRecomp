"""RedemptionRecomp compilation test GUI.

Lets users pick an extracted game folder or an Xbox 360 game ISO and an
optional default.xexp file or raw tu00000001_00000000 title update package,
then run ReXGlue codegen plus the CMake build in a separate work folder. The
log and the result are shown in the window.

Run with: python tools\\recomp_gui.py
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time
import random
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog

from prepare_tu9 import StfsPackage, Tu9Error


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_app_icon() -> Path | None:
    bundle_dir = getattr(sys, "_MEIPASS", None)
    directories = [Path(bundle_dir)] if bundle_dir else []
    directories.append(Path(__file__).resolve().parent)
    for directory in directories:
        icon = directory / "revolver.ico"
        if icon.is_file():
            return icon
    return None


APP_DIR = get_app_dir()
TOOLS_DIR = APP_DIR / "tools"
if (APP_DIR / "boot-test" / "CMakeLists.txt").is_file():
    IS_RELEASE_LAYOUT = False
    TEMPLATE_DIR = APP_DIR / "boot-test"
    DEFAULT_WORK_DIR = TEMPLATE_DIR / "logs" / "gui-build"
else:
    IS_RELEASE_LAYOUT = True
    TEMPLATE_DIR = APP_DIR / "template"
    DEFAULT_WORK_DIR = APP_DIR / "work"
CONFIGS = {
    "Debug": "win-amd64-debug",
    "Release": "win-amd64-release",
    "RelWithDebInfo": "win-amd64-relwithdebinfo",
}
if IS_RELEASE_LAYOUT:
    # The release package has the release runtime, not the debug runtime.
    CONFIGS.pop("Debug")
    DEFAULT_CONFIG = "Release"
else:
    DEFAULT_CONFIG = "Debug"
PROJECT_FILES = ("CMakeLists.txt", "CMakePresets.json", "RedemptionRecomp_manifest.toml")
TOOL_CHECKS = (
    Path("llvm/bin/clang++.exe"),
    Path("llvm/bin/lld-link.exe"),
    Path("llvm/bin/llvm-rc.exe"),
    Path("ninja/ninja.exe"),
    Path("rexglue-sdk/win-amd64/bin/rexglue.exe"),
)
SYSROOT_DIR = TOOLS_DIR / "sysroot"
SYSROOT_CHECKS = (
    Path("msvc/include/vector"),
    Path("msvc/lib/x64/msvcrt.lib"),
    Path("msvc/lib/x64/msvcprt.lib"),
    Path("winsdk/include/ucrt/corecrt.h"),
    Path("winsdk/include/shared/winapifamily.h"),
    Path("winsdk/include/um/windows.h"),
    Path("winsdk/lib/ucrt/x64/ucrt.lib"),
    Path("winsdk/lib/um/x64/kernel32.lib"),
    Path("runtime/msvcp140.dll"),
    Path("runtime/msvcp140_atomic_wait.dll"),
    Path("runtime/vcruntime140.dll"),
    Path("runtime/vcruntime140_1.dll"),
    Path("runtime/ucrtbase.dll"),
)
MSVC_COMPAT_VERSION = "19.52.37029"
ISO_MAGIC = b"MICROSOFT*XBOX*MEDIA"
ISO_SECTOR_SIZE = 2048
ISO_VOLUME_OFFSETS = (0x10000, 0xFD90000, 0xFDA0000, 0x2080000, 0x2180000)
ISO_MAX_DIRECTORY_SIZE = 16 * 1024 * 1024
STFS_MAGIC = (b"CON ", b"LIVE", b"PIRS")
RDR1_TITLE_ID = 0x5454082B
RDR1_MARKETPLACE_CONTENT_TYPE = 2
RDR1_DLC_PACKAGE_DIR = Path("user") / "0000000000000000" / "5454082B" / "00000002"
RDR1_DLC_HEADER_DIR = (
    Path("user") / "0000000000000000" / "5454082B" / "Headers" / "00000002"
)


class BuildError(Exception):
    pass


class Cancelled(Exception):
    pass


def clean_path_text(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    return text


def dialog_initial_dir(value: str, use_parent: bool = False) -> str:
    text = clean_path_text(value)
    if text:
        path = Path(text).expanduser()
        try:
            if path.is_dir():
                return str(path)
            if use_parent and path.parent.is_dir():
                return str(path.parent)
        except OSError:
            pass
    return str(APP_DIR)


def find_cmake() -> str | None:
    bundled = TOOLS_DIR / "cmake" / "bin" / "cmake.exe"
    if bundled.is_file():
        return str(bundled)
    return shutil.which("cmake")


def find_clang_resource_dir() -> Path | None:
    root = TOOLS_DIR / "llvm" / "lib" / "clang"
    if not root.is_dir():
        return None
    candidates = sorted(
        path
        for path in root.iterdir()
        if path.is_dir()
        and (path / "include").is_dir()
        and (path / "lib" / "windows").is_dir()
    )
    return candidates[-1] if candidates else None


def portable_toolchain_available() -> bool:
    return all((SYSROOT_DIR / relative).is_file() for relative in SYSROOT_CHECKS)


def make_tool_env() -> dict[str, str]:
    env = os.environ.copy()
    path_entries = [
        str(TOOLS_DIR / "llvm" / "bin"),
        str(TOOLS_DIR / "ninja"),
        str(TOOLS_DIR / "rexglue-sdk" / "win-amd64" / "bin"),
    ]
    cmake_bin = TOOLS_DIR / "cmake" / "bin"
    if (cmake_bin / "cmake.exe").is_file():
        path_entries.append(str(cmake_bin))
    env["PATH"] = os.pathsep.join(path_entries + [env.get("PATH", "")])
    sdk_path = str(TOOLS_DIR / "rexglue-sdk" / "win-amd64")
    env["CMAKE_PREFIX_PATH"] = os.pathsep.join(
        [sdk_path, env.get("CMAKE_PREFIX_PATH", "")]
    )
    return env


def find_missing_tools() -> list[str]:
    missing = []
    for relative in TOOL_CHECKS:
        if not (TOOLS_DIR / relative).is_file():
            missing.append("tools/" + relative.as_posix())
    if find_cmake() is None:
        missing.append("CMake (tools/cmake or PATH)")
    if find_clang_resource_dir() is None:
        missing.append("Clang resource files (tools/llvm/lib/clang)")
    for name in PROJECT_FILES:
        if not (TEMPLATE_DIR / name).is_file():
            missing.append(f"project template file {name}")
    if not (TEMPLATE_DIR / "src").is_dir():
        missing.append("project template folder src")
    if IS_RELEASE_LAYOUT or SYSROOT_DIR.exists():
        for relative in SYSROOT_CHECKS:
            if not (SYSROOT_DIR / relative).is_file():
                missing.append("tools/sysroot/" + relative.as_posix())
    return missing


def missing_tools_error(missing: list[str]) -> str:
    if IS_RELEASE_LAYOUT:
        return (
            "The release package is incomplete or damaged.\n\nMissing: "
            + ", ".join(missing)
            + "\n\nExtract the release ZIP again into a new folder."
        )
    return (
        "Missing tools: "
        + ", ".join(missing)
        + ".\n\nRun tools/setup_tools.ps1 first."
    )


def portable_configure_args() -> list[str]:
    if not portable_toolchain_available():
        return []
    resource = find_clang_resource_dir()
    if resource is None:
        raise BuildError("Clang resource files are missing from tools/llvm/lib/clang.")
    include_dirs = [
        resource / "include",
        SYSROOT_DIR / "msvc" / "include",
        SYSROOT_DIR / "winsdk" / "include" / "ucrt",
        SYSROOT_DIR / "winsdk" / "include" / "shared",
        SYSROOT_DIR / "winsdk" / "include" / "um",
    ]

    def quoted(path: Path | str) -> str:
        return '"' + str(path) + '"'

    cxx_flags = " ".join(
        [
            "-nostdinc",
            f"-fms-compatibility-version={MSVC_COMPAT_VERSION}",
            *[f"-isystem {quoted(path)}" for path in include_dirs],
        ]
    )
    library_dirs = [
        SYSROOT_DIR / "msvc" / "lib" / "x64",
        SYSROOT_DIR / "winsdk" / "lib" / "ucrt" / "x64",
        SYSROOT_DIR / "winsdk" / "lib" / "um" / "x64",
        resource / "lib" / "windows",
    ]
    linker_flags = " ".join(
        f"-Xlinker {quoted('/libpath:' + path.as_posix())}" for path in library_dirs
    )
    return [
        f"-DCMAKE_CXX_FLAGS={cxx_flags}",
        f"-DCMAKE_EXE_LINKER_FLAGS={linker_flags}",
    ]


@dataclass(frozen=True)
class GameSource:
    path: Path
    xex: Path | None = None
    iso: Path | None = None
    xexp: Path | None = None
    xexp_package: Path | None = None

    @property
    def game_root(self) -> Path:
        return self.xex.parent if self.xex is not None else self.path.parent


@dataclass(frozen=True)
class DlcPackage:
    path: Path
    name: str
    display_name: str
    description: str
    publisher: str
    content_id: str
    license_mask: int
    thumbnail: bytes


def find_iso_entry(iso_path: Path, target_name: str) -> tuple[int, int] | None:
    """Return the file offset and size of a root file in an Xbox 360 ISO."""
    target = target_name.lower()
    try:
        file_size = iso_path.stat().st_size
        with iso_path.open("rb") as handle:
            for volume_offset in ISO_VOLUME_OFFSETS:
                if volume_offset + 40 > file_size:
                    continue
                handle.seek(volume_offset)
                header = handle.read(40)
                if header[:20] != ISO_MAGIC:
                    continue
                root_sector, root_size = struct.unpack_from("<II", header, 20)
                if not (0 < root_size <= ISO_MAX_DIRECTORY_SIZE):
                    continue
                for base in (volume_offset - 0x10000, volume_offset):
                    if base < 0:
                        continue
                    root_offset = base + root_sector * ISO_SECTOR_SIZE
                    if root_offset + root_size > file_size:
                        continue
                    handle.seek(root_offset)
                    directory = handle.read(root_size)
                    stack = [0]
                    visited: set[int] = set()
                    while stack:
                        offset = stack.pop()
                        if offset in visited or offset < 0 or offset + 14 > len(directory):
                            continue
                        visited.add(offset)
                        if len(visited) > 4096:
                            break
                        left, right, sector, length, attrs, name_len = struct.unpack_from(
                            "<HHIIBB", directory, offset
                        )
                        if right:
                            stack.append(right * 4)
                        if 0 < name_len <= 255 and offset + 14 + name_len <= len(directory):
                            name = directory[
                                offset + 14 : offset + 14 + name_len
                            ].decode("ascii", errors="replace")
                            if not (attrs & 0x10) and name.lower() == target and length > 0:
                                data_offset = base + sector * ISO_SECTOR_SIZE
                                if data_offset + length <= file_size:
                                    return data_offset, length
                        if left:
                            stack.append(left * 4)
    except OSError:
        return None
    return None


def extract_iso_file(iso_path: Path, target_name: str, destination: Path, emit) -> None:
    entry = find_iso_entry(iso_path, target_name)
    if entry is None:
        raise BuildError(f"{iso_path} is not a supported Xbox 360 game ISO with {target_name}.")
    data_offset, length = entry
    temp = destination.with_name(destination.name + ".tmp")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with iso_path.open("rb") as source, temp.open("wb") as output:
            source.seek(data_offset)
            remaining = length
            while remaining > 0:
                chunk = source.read(min(1 << 20, remaining))
                if not chunk:
                    raise BuildError(f"Could not read {target_name} from {iso_path}.")
                output.write(chunk)
                remaining -= len(chunk)
        os.replace(temp, destination)
    except OSError as error:
        raise BuildError(f"Could not extract {target_name} from {iso_path}: {error}") from error
    finally:
        if temp.exists():
            temp.unlink(missing_ok=True)
    emit(f"Extracted {destination.name} from {iso_path}")


def extract_stfs_file(package_path: Path, entry_name: str, destination: Path, emit) -> None:
    try:
        package = StfsPackage.load(package_path)
        data = package.read_entry(package.entry(entry_name))
    except (Tu9Error, OSError) as error:
        raise BuildError(f"Could not read {entry_name} from {package_path}: {error}") from error
    if not data:
        raise BuildError(f"{entry_name} in {package_path} is empty.")
    temp = destination.with_name(destination.name + ".tmp")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(data)
        os.replace(temp, destination)
    except OSError as error:
        raise BuildError(f"Could not write {destination}: {error}") from error
    finally:
        if temp.exists():
            temp.unlink(missing_ok=True)
    emit(f"Extracted {entry_name} from {package_path}")


def read_utf16be(raw: bytes) -> str:
    text = raw.decode("utf-16-be", errors="replace")
    return text.split("\x00", 1)[0]


def inspect_dlc_package(path: Path) -> DlcPackage | None:
    try:
        with path.open("rb") as handle:
            head = handle.read(0x9800)
    except OSError as error:
        raise BuildError(f"Could not read DLC package {path}: {error}") from error
    if len(head) < 0x971A or head[:4] not in STFS_MAGIC:
        return None
    if struct.unpack_from(">I", head, 0x360)[0] != RDR1_TITLE_ID:
        return None
    if struct.unpack_from(">I", head, 0x344)[0] != RDR1_MARKETPLACE_CONTENT_TYPE:
        return None
    name = path.name
    if len(name) not in (40, 42) or any(c not in "0123456789abcdefABCDEF" for c in name):
        raise BuildError(
            "DLC package file name must be the 40 or 42 character package ID: "
            f"{name}"
        )
    display_name = read_utf16be(head[0x411:0x411 + 256]) or name
    description = read_utf16be(head[0xD11:0xD11 + 256])
    publisher = read_utf16be(head[0x1611:0x1611 + 128])
    license_mask = 0
    for index in range(16):
        _, bits, flags = struct.unpack_from(">QII", head, 0x22C + index * 16)
        if flags:
            license_mask |= bits
    license_mask = license_mask or 1
    content_id = head[0x32C:0x340].hex().upper()
    thumb_size = struct.unpack_from(">I", head, 0x1712)[0]
    thumbnail = b""
    if 0 < thumb_size <= 0x3D00:
        candidate = head[0x171A:0x171A + thumb_size]
        if candidate[:8] == b"\x89PNG\r\n\x1a\n":
            thumbnail = candidate
    return DlcPackage(
        path=path.resolve(),
        name=name,
        display_name=display_name,
        description=description,
        publisher=publisher,
        content_id=content_id,
        license_mask=license_mask,
        thumbnail=thumbnail,
    )


def find_dlc_packages(dlc_path: str) -> list[DlcPackage]:
    text = clean_path_text(dlc_path)
    if not text:
        return []
    path = Path(text).expanduser()
    try:
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = sorted(
                candidate
                for candidate in path.rglob("*")
                if candidate.is_file() and candidate.stat().st_size >= 0x9800
            )
        else:
            raise BuildError(f"DLC folder or package not found: {path}.")
    except OSError as error:
        raise BuildError(f"Could not scan the DLC folder {path}: {error}") from error
    packages: list[DlcPackage] = []
    seen: set[str] = set()
    for candidate in candidates:
        try:
            with candidate.open("rb") as handle:
                magic = handle.read(4)
        except OSError as error:
            if path.is_file():
                raise BuildError(f"Could not read DLC package {candidate}: {error}") from error
            continue
        if magic not in STFS_MAGIC:
            continue
        package = inspect_dlc_package(candidate)
        if package is not None and package.name not in seen:
            seen.add(package.name)
            packages.append(package)
    return packages


def select_dlc_packages(
    packages: list[DlcPackage], selectors: list[str] | None = None
) -> list[DlcPackage]:
    terms: list[str] = []
    for selector in selectors or []:
        for part in str(selector).split(","):
            part = part.strip()
            if part:
                terms.append(part)
    if not terms:
        return list(packages)
    selected_names: set[str] = set()
    for term in terms:
        folded = term.casefold()
        matches = [
            package
            for package in packages
            if folded
            in (
                package.name.casefold(),
                package.content_id.casefold(),
                package.display_name.casefold(),
            )
        ]
        if not matches:
            matches = [
                package
                for package in packages
                if folded in package.name.casefold()
                or folded in package.content_id.casefold()
                or folded in package.display_name.casefold()
            ]
        if not matches:
            available = ", ".join(package.display_name for package in packages)
            raise BuildError(
                f"DLC package not found: {term}. Available packages: {available}"
            )
        if len(matches) > 1:
            names = ", ".join(package.display_name for package in matches)
            raise BuildError(
                f"DLC selector matches more than one package: {term}. Matches: {names}"
            )
        for package in matches:
            selected_names.add(package.name)
    return [package for package in packages if package.name in selected_names]


def install_dlc_packages(
    executable: Path, packages: list[DlcPackage], emit, replace: bool = False
) -> int:
    if not packages:
        return 0
    user_root = executable.parent
    package_root = user_root / RDR1_DLC_PACKAGE_DIR
    header_root = user_root / RDR1_DLC_HEADER_DIR
    try:
        package_root.mkdir(parents=True, exist_ok=True)
        header_root.mkdir(parents=True, exist_ok=True)
        if replace:
            for root in (package_root, header_root):
                for child in list(root.iterdir()):
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
        for package in packages:
            package_dir = package_root / package.name
            package_dir.mkdir(parents=True, exist_ok=True)
            if package.thumbnail:
                (package_dir / "__thumbnail.png").write_bytes(package.thumbnail)
            display_raw = package.display_name.encode("utf-16-be")[:256].ljust(256, b"\x00")
            file_raw = package.name.encode("ascii").ljust(42, b"\x00")
            header = (
                struct.pack(">II", 1, RDR1_MARKETPLACE_CONTENT_TYPE)
                + display_raw
                + file_raw
                + b"\x00\x00"
                + b"\x00\x00\x00\x00"
                + struct.pack(">QI", 0, RDR1_TITLE_ID)
                + b"\x00\x00\x00\x00"
                + struct.pack("<I", package.license_mask)
            )
            (header_root / (package.name + ".header")).write_bytes(header)
            manifest = "\n".join(
                [
                    f"title_id = {RDR1_TITLE_ID}",
                    f"content_type = {RDR1_MARKETPLACE_CONTENT_TYPE}",
                    f"license_mask = {package.license_mask}",
                    f"content_id = {json.dumps(package.content_id)}",
                    f"source = {json.dumps(package.path.as_posix())}",
                    f"description = {json.dumps(package.description)}",
                    f"publisher = {json.dumps(package.publisher)}",
                    f'display_names = {{ "1" = {json.dumps(package.display_name)} }}',
                    "",
                ]
            )
            (header_root / (package.name + ".package.toml")).write_text(
                manifest, encoding="utf-8", newline="\n"
            )
            emit(f"DLC installed for the built game: {package.display_name} ({package.name})")
    except OSError as error:
        raise BuildError(
            f"The build finished, but DLC packages could not be installed in {user_root}: {error}"
        ) from error
    emit(f"Installed {len(packages)} DLC package(s) in {package_root}")
    return len(packages)


def resolve_game_files(game_path_text: str, xexp_path: str) -> GameSource:
    text = clean_path_text(game_path_text)
    if not text:
        raise BuildError("Select the game folder or game ISO.")
    game_path = Path(text).expanduser()
    try:
        if game_path.is_dir():
            source_path = game_path.resolve()
            xex = source_path / "default.xex"
            if not xex.is_file():
                raise BuildError(f"default.xex was not found in {game_path}.")
            iso = None
        elif game_path.is_file():
            source_path = game_path.resolve()
            iso = source_path
            xex = None
            if find_iso_entry(iso, "default.xex") is None:
                raise BuildError(f"{game_path} is not a supported Xbox 360 game ISO.")
        else:
            raise BuildError(f"Game folder or ISO was not found: {game_path}.")
        patch_text = clean_path_text(xexp_path)
        xexp = None
        package = None
        if patch_text:
            patch_path = Path(patch_text).expanduser()
            if not patch_path.is_file():
                raise BuildError(f"Title update file was not found: {patch_path}.")
            patch = patch_path.resolve()
            with patch.open("rb") as handle:
                header = handle.read(4)
            if header in STFS_MAGIC:
                package = patch
            elif header == b"XEX2" or patch.suffix.lower() == ".xexp":
                xexp = patch
            else:
                raise BuildError(
                    "Title update must be a default.xexp file or an STFS package "
                    "such as tu00000001_00000000."
                )
        elif xex is not None:
            auto_xexp = xex.parent / "default.xexp"
            xexp = auto_xexp.resolve() if auto_xexp.is_file() else None
    except OSError as error:
        raise BuildError(f"Could not read the game or title update files: {error}") from error
    return GameSource(
        path=source_path,
        xex=xex,
        iso=iso,
        xexp=xexp,
        xexp_package=package,
    )


def validate_work_dir(work_dir: str, game_dir: Path | None = None) -> Path:
    text = clean_path_text(work_dir)
    if not text:
        raise BuildError("Select a work folder.")
    try:
        folder = Path(text).expanduser().resolve()
    except OSError as error:
        raise BuildError(f"Could not resolve the work folder: {error}") from error
    if folder == folder.parent:
        raise BuildError("Choose a separate work folder, not a drive root.")
    app_root = APP_DIR.resolve()
    template_root = TEMPLATE_DIR.resolve()
    protected_roots = (
        TOOLS_DIR.resolve(),
        template_root / "src",
        template_root / "assets",
        app_root / "game",
    )
    if folder in (app_root, template_root) or any(
        folder == root or root in folder.parents for root in protected_roots
    ):
        raise BuildError(
            "Choose a separate work folder, not the app, template, tools, or game folder."
        )
    if game_dir is not None:
        try:
            game_root = game_dir.resolve()
        except OSError:
            game_root = None
        if game_root is not None and (
            folder == game_root
            or folder in game_root.parents
            or game_root in folder.parents
        ):
            raise BuildError("Choose a work folder outside the game folder.")
    if folder.exists() and not folder.is_dir():
        raise BuildError(f"The work folder path is a file, not a folder: {folder}")
    return folder


def link_or_copy(source: Path, destination: Path, emit) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    try:
        os.link(source, destination)
        emit(f"Linked {destination.name} from {source}")
    except OSError:
        shutil.copy2(source, destination)
        emit(f"Copied {destination.name} from {source}")


def prepare_work_folder(
    work_dir: Path,
    source: GameSource,
    clean: bool,
    emit,
) -> None:
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        for name in PROJECT_FILES:
            shutil.copy2(TEMPLATE_DIR / name, work_dir / name)
        src_source = TEMPLATE_DIR / "src"
        src_destination = work_dir / "src"
        if src_destination.exists():
            shutil.rmtree(src_destination)
        shutil.copytree(src_source, src_destination)

        assets_dir = work_dir / "assets"
        assets_dir.mkdir(exist_ok=True)
        xex_target = assets_dir / "default.xex"
        xexp_target = assets_dir / "default.xexp"
        origins = [
            path
            for path in (source.xex, source.iso, source.xexp, source.xexp_package)
            if path is not None
        ]
        for target in (xex_target, xexp_target):
            if any(origin.resolve() == target.resolve() for origin in origins):
                raise BuildError(
                    "The game files and the work folder must be different folders."
                )
        if source.iso is not None:
            extract_iso_file(source.iso, "default.xex", xex_target, emit)
            with xex_target.open("rb") as handle:
                if handle.read(4) != b"XEX2":
                    raise BuildError(f"default.xex in {source.iso} is not an Xbox 360 executable.")
        elif source.xex is not None:
            link_or_copy(source.xex, xex_target, emit)
        else:
            raise BuildError("No game executable or ISO was selected.")
        if source.xexp is not None:
            link_or_copy(source.xexp, xexp_target, emit)
        elif source.xexp_package is not None:
            extract_stfs_file(source.xexp_package, "default.xexp", xexp_target, emit)
        else:
            if xexp_target.exists():
                xexp_target.unlink()
            emit("No default.xexp selected or found: building without a title update.")

        if clean:
            for name in ("generated", "out"):
                path = work_dir / name
                if path.exists():
                    shutil.rmtree(path)
            emit("Removed old generated code and build output.")
    except OSError as error:
        raise BuildError(
            f"Could not prepare the work folder {work_dir}: {error}.\n\n"
            "Choose a writable work folder and close any running game executable."
        ) from error


def kill_process_tree(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    else:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


def run_command(
    command: list[str],
    cwd: Path,
    env: dict[str, str],
    emit,
    cancel_event: threading.Event,
    process_holder: dict,
    step_name: str,
) -> None:
    if cancel_event.is_set():
        raise Cancelled()
    emit("> " + " ".join(command))
    creation_flags = (
        getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    )
    try:
        process = subprocess.Popen(
            command,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creation_flags,
        )
    except OSError as error:
        raise BuildError(f"Could not start {step_name}: {error}") from error
    process_holder["process"] = process

    def read_output() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            emit(line.rstrip("\r\n"))

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    while process.poll() is None:
        if cancel_event.is_set():
            kill_process_tree(process)
            break
        time.sleep(0.1)
    process.wait()
    reader.join(timeout=2)
    process_holder["process"] = None
    if cancel_event.is_set():
        raise Cancelled()
    if process.returncode != 0:
        raise BuildError(
            f"{step_name} failed with exit code {process.returncode}.\n"
            "See the log in the window for details."
        )


def runtime_dlls() -> list[Path]:
    runtime_dir = SYSROOT_DIR / "runtime"
    if not runtime_dir.is_dir():
        return []
    return sorted(runtime_dir.glob("*.dll"))


def copy_runtime_files(destination_dir: Path, emit) -> None:
    dlls = runtime_dlls()
    if not dlls:
        return
    try:
        for dll in dlls:
            shutil.copy2(dll, destination_dir / dll.name)
    except OSError as error:
        raise BuildError(
            f"The build finished, but runtime DLLs could not be copied to "
            f"{destination_dir}: {error}"
        ) from error
    emit(f"Copied {len(dlls)} runtime DLLs to {destination_dir}")


def build_project(
    game_dir: str,
    xexp_path: str,
    work_dir: str,
    config_name: str,
    clean: bool,
    emit,
    cancel_event: threading.Event,
    process_holder: dict,
    dlc_dir: str = "",
    dlc_select: list[str] | None = None,
) -> Path:
    missing = find_missing_tools()
    if missing:
        raise BuildError(missing_tools_error(missing))
    if config_name not in CONFIGS:
        raise BuildError(f"Unsupported configuration: {config_name}.")
    source = resolve_game_files(game_dir, xexp_path)
    work = validate_work_dir(work_dir, source.game_root)
    dlc_text = clean_path_text(dlc_dir)
    found_dlc_count = 0
    selected_dlc: list[DlcPackage] = []
    if dlc_text:
        packages = find_dlc_packages(dlc_text)
        if not packages:
            raise BuildError(f"No RDR1 DLC packages were found in {dlc_text}.")
        found_dlc_count = len(packages)
        selected_dlc = select_dlc_packages(packages, dlc_select)
        if not selected_dlc:
            raise BuildError("No RDR1 DLC packages were selected.")
    elif dlc_select:
        raise BuildError("DLC selection needs a DLC folder or package.")
    if source.iso is not None:
        emit(f"Game ISO: {source.iso}")
    else:
        emit(f"Game executable: {source.xex}")
    if source.xexp is not None:
        emit(f"Title update patch: {source.xexp}")
    elif source.xexp_package is not None:
        emit(f"Title update package: {source.xexp_package}")
    emit(f"Work folder: {work}")
    prepare_work_folder(work, source, clean, emit)

    env = make_tool_env()
    cmake = find_cmake()
    if cmake is None:
        raise BuildError("CMake was not found in tools/cmake or on PATH.")
    rexglue = str(TOOLS_DIR / "rexglue-sdk" / "win-amd64" / "bin" / "rexglue.exe")
    run_command(
        [rexglue, "codegen"],
        work,
        env,
        emit,
        cancel_event,
        process_holder,
        "Codegen",
    )
    configure_command = [cmake, "--preset", "win-amd64", *portable_configure_args()]
    run_command(
        configure_command,
        work,
        env,
        emit,
        cancel_event,
        process_holder,
        "CMake configure",
    )
    preset = CONFIGS[config_name]
    jobs = str(min(6, os.cpu_count() or 1))
    run_command(
        [cmake, "--build", "--preset", preset, "-j", jobs],
        work,
        env,
        emit,
        cancel_event,
        process_holder,
        "Build",
    )
    executable = work / "out" / "build" / "win-amd64" / config_name / "RedemptionRecomp.exe"
    if not executable.is_file():
        raise BuildError(f"The build finished without producing {executable}.")
    if cancel_event.is_set():
        raise Cancelled()
    copy_runtime_files(executable.parent, emit)
    if selected_dlc:
        if len(selected_dlc) == found_dlc_count:
            emit(f"Using all {found_dlc_count} DLC package(s) found in {dlc_text}")
        else:
            emit(
                f"Using {len(selected_dlc)} of {found_dlc_count} DLC package(s) "
                f"found in {dlc_text}"
            )
        install_dlc_packages(executable, selected_dlc, emit, replace=True)
    return executable


COLORS = {
    "bg": "#120d0b",
    "paper": "#f1e6cf",
    "paper_edge": "#c9b58e",
    "ink": "#2a1b12",
    "ink_soft": "#7a654d",
    "crimson": "#a6261c",
    "crimson_hover": "#c23627",
    "crimson_dark": "#7b1c15",
    "gold": "#d9a441",
    "gold_soft": "#b68a3e",
    "leather": "#2c1d15",
    "leather_light": "#443021",
    "green": "#3f7d3a",
    "amber": "#b06b1a",
    "log_bg": "#17110e",
    "log_fg": "#eadbbd",
    "cream": "#f7ecd4",
}


def lerp_color(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i : i + 2], 16) for i in (1, 3, 5)]
    r = [round(x + (y - x) * t) for x, y in zip(a, b)]
    return "#%02x%02x%02x" % tuple(r)


def canvas_round_rect(canvas: tk.Canvas, x1, y1, x2, y2, radius, **kwargs):
    radius = max(0.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=10, **kwargs)


def shorten_text(text: str, limit: int = 54) -> str:
    if len(text) <= limit:
        return text
    head = max(8, limit // 2 - 2)
    tail = max(8, limit - head - 3)
    return text[:head] + "..." + text[-tail:]


def pick_font_family(root: tk.Misc, names: tuple[str, ...], fallback: str = "Segoe UI") -> str:
    available = set(tkfont.families(root))
    for name in names:
        if name in available:
            return name
    return fallback


class _CanvasControl(tk.Canvas):
    """Canvas control with size tracking, focus hints, and an enabled state."""

    def __init__(self, parent, width, height, parent_bg, font=None, hint=None, on_hint=None):
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self._font = font or ("Segoe UI", -13, "bold")
        self._hint = hint
        self._on_hint = on_hint
        self._enabled = True
        self._focused = False
        self._cw = width
        self._h = height
        self.bind("<Configure>", self._on_configure)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _draw(self):
        raise NotImplementedError

    def _show_hint(self, active: bool) -> None:
        if self._on_hint and self._hint:
            self._on_hint(self._hint if active else None)

    def _on_configure(self, event):
        if event.width != self._cw or event.height != self._h:
            self._cw = event.width
            self._h = event.height
            self._draw()

    def _on_focus_in(self, _event):
        self._focused = True
        self._draw()
        self._show_hint(True)

    def _on_focus_out(self, _event):
        self._focused = False
        self._draw()
        self._show_hint(False)

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if enabled else "", takefocus=1 if enabled else 0)
        self._draw()


class CanvasButton(_CanvasControl):
    STYLES = {
        "primary": {
            "fill": COLORS["crimson"],
            "hover": COLORS["crimson_hover"],
            "press": COLORS["crimson_dark"],
            "fg": COLORS["cream"],
            "outline": COLORS["crimson_dark"],
            "off_fill": "#b89c86",
            "off_fg": "#f1e4cf",
        },
        "secondary": {
            "fill": "#e7d8ba",
            "hover": "#dccaa6",
            "press": "#cdb990",
            "fg": COLORS["ink"],
            "outline": "#b9a37b",
            "off_fill": "#e0d2b6",
            "off_fg": "#9d8c72",
        },
        "ghost": {
            "fill": COLORS["paper"],
            "hover": "#e7d8ba",
            "press": "#d9c7a3",
            "fg": COLORS["crimson_dark"],
            "outline": "",
            "off_fill": "#e0d2b6",
            "off_fg": "#9d8c72",
        },
        "gold": {
            "fill": COLORS["gold"],
            "hover": "#e8b95a",
            "press": "#c08f37",
            "fg": COLORS["ink"],
            "outline": "#a3792e",
            "off_fill": "#d9c9a8",
            "off_fg": "#9d8c72",
        },
    }

    def __init__(
        self,
        parent,
        text,
        command=None,
        style="primary",
        width=120,
        height=34,
        font=None,
        parent_bg=COLORS["paper"],
        radius=9,
        hint=None,
        on_hint=None,
    ):
        super().__init__(parent, width, height, parent_bg, font, hint, on_hint)
        self._text = text
        self._command = command
        self._style = style
        self._radius = radius
        self._hover = False
        self._pressed = False
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Return>", lambda e: self._key_invoke())
        self.bind("<space>", lambda e: self._key_invoke())
        self._draw()

    def _draw(self):
        self.delete("all")
        w = max(1, self._cw)
        h = max(1, self._h)
        colors = self.STYLES[self._style]
        if not self._enabled:
            fill, fg, outline = colors["off_fill"], colors["off_fg"], ""
        else:
            fill = colors["press"] if self._pressed else colors["hover"] if self._hover else colors["fill"]
            fg, outline = colors["fg"], colors["outline"]
        canvas_round_rect(
            self, 1, 1, w - 1, h - 1, self._radius, fill=fill, outline=outline, width=1
        )
        if self._focused and self._enabled:
            canvas_round_rect(
                self, 1, 1, w - 1, h - 1, self._radius, fill="", outline=COLORS["gold"], width=2
            )
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)

    def _on_enter(self, _event):
        self._hover = True
        self._draw()
        self._show_hint(True)

    def _on_leave(self, _event):
        self._hover = False
        self._pressed = False
        self._draw()
        self._show_hint(False)

    def _on_press(self, _event):
        if self._enabled:
            self.focus_set()
            self._pressed = True
            self._draw()

    def _on_release(self, event):
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and self._enabled and 0 <= event.x <= self._cw and 0 <= event.y <= self._h:
            self.invoke()

    def _key_invoke(self):
        if self._enabled:
            self.invoke()
        return "break"

    def invoke(self):
        if self._enabled and self._command is not None:
            self._command()

    def set_enabled(self, enabled: bool):
        self._hover = False
        self._pressed = False
        super().set_enabled(enabled)


class Segmented(_CanvasControl):
    """Segmented option control with mouse, hover and keyboard support."""

    def __init__(
        self,
        parent,
        options,
        selected=0,
        on_select=None,
        width=260,
        height=34,
        font=None,
        parent_bg=COLORS["paper"],
        hint=None,
        on_hint=None,
        icons=None,
    ):
        super().__init__(parent, width, height, parent_bg, font, hint, on_hint)
        self._choices = list(options)
        self._selected = max(0, min(int(selected), len(self._choices) - 1))
        self._on_select = on_select
        self._measure = tkfont.Font(root=self, font=self._font)
        self._icons = icons
        self._hover_index = -1
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Left>", lambda e: self._step(-1))
        self.bind("<Right>", lambda e: self._step(1))
        self.bind("<space>", lambda e: self._step(1))
        self._draw()

    def _index_at(self, x: float) -> int:
        seg_w = max(1.0, (self._cw - 6.0) / max(1, len(self._choices)))
        return max(0, min(int((x - 3.0) / seg_w), len(self._choices) - 1))

    def _draw(self):
        self.delete("all")
        w = max(1, self._cw)
        h = max(1, self._h)
        canvas_round_rect(
            self, 1, 1, w - 1, h - 1, 9, fill="#e6d7ba", outline="#c2ad88", width=1
        )
        count = len(self._choices)
        pad = 3.0
        seg_w = (w - 2 * pad) / max(1, count)
        for i, label in enumerate(self._choices):
            x1 = pad + i * seg_w
            x2 = x1 + seg_w
            if i == self._selected:
                fill = COLORS["crimson"] if self._enabled else "#b99580"
                fg = COLORS["cream"] if self._enabled else "#f1e4cf"
                canvas_round_rect(self, x1, pad, x2, h - pad, 7, fill=fill, outline="")
            else:
                if self._enabled and i == self._hover_index:
                    canvas_round_rect(self, x1 + 1, pad, x2 - 1, h - pad, 7, fill="#d8c5a1", outline="")
                fg = COLORS["ink_soft"] if self._enabled else "#a8967c"
            cx = (x1 + x2) / 2.0
            cy = h / 2.0
            icon = self._icons[i] if self._icons and i < len(self._icons) else None
            if icon:
                text_w = self._measure.measure(label)
                total = 20 + text_w
                start = cx - total / 2.0
                if icon == "check":
                    self.create_line(
                        start + 1, cy + 1, start + 5, cy + 5, start + 13, cy - 5,
                        fill=fg, width=2, capstyle="round", joinstyle="round",
                    )
                else:
                    self.create_line(
                        start + 2, cy - 5, start + 12, cy + 5,
                        fill=fg, width=2, capstyle="round",
                    )
                    self.create_line(
                        start + 12, cy - 5, start + 2, cy + 5,
                        fill=fg, width=2, capstyle="round",
                    )
                self.create_text(start + 20, cy, text=label, anchor="w", fill=fg, font=self._font)
            else:
                self.create_text(cx, cy, text=label, fill=fg, font=self._font)
        if self._focused and self._enabled:
            canvas_round_rect(self, 1, 1, w - 1, h - 1, 9, fill="", outline=COLORS["gold"], width=2)

    def _on_click(self, event):
        if not self._enabled:
            return
        self.focus_set()
        self._select(self._index_at(event.x))

    def _on_motion(self, event):
        if not self._enabled:
            return
        index = self._index_at(event.x)
        if index != self._hover_index:
            self._hover_index = index
            self._draw()

    def _on_enter(self, _event):
        self._show_hint(True)

    def _on_leave(self, _event):
        self._hover_index = -1
        self._draw()
        self._show_hint(False)

    def _step(self, delta: int):
        if self._enabled:
            self._select(self._selected + delta)
        return "break"

    def _select(self, index: int):
        index = max(0, min(int(index), len(self._choices) - 1))
        if index != self._selected:
            self._selected = index
            self._draw()
            if self._on_select is not None:
                self._on_select(index)

    def set_enabled(self, enabled: bool):
        self._hover_index = -1
        super().set_enabled(enabled)


class ProgressBar(tk.Canvas):
    def __init__(self, parent, height=10, parent_bg=COLORS["paper"]):
        super().__init__(parent, height=height, bg=parent_bg, highlightthickness=0, bd=0)
        self._h = height
        self._mode = "idle"
        self._phase = 0.0
        self._job = None
        self.bind("<Configure>", lambda e: self._draw())

    def _draw(self):
        self.delete("all")
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height() if self.winfo_height() > 1 else self._h)
        canvas_round_rect(self, 0, 0, w, h, h / 2, fill="#dccbaa", outline="")
        if self._mode == "running":
            span = max(60.0, w * 0.28)
            travel = w + span
            start = self._phase * travel - span
            x1 = max(0.0, start)
            x2 = min(float(w), start + span)
            if x2 > x1:
                canvas_round_rect(self, x1, 1, x2, h - 1, (h - 2) / 2, fill=COLORS["crimson"], outline="")
        elif self._mode in ("done", "failed", "cancelled"):
            color = {
                "done": COLORS["green"],
                "failed": COLORS["crimson"],
                "cancelled": COLORS["gold_soft"],
            }[self._mode]
            canvas_round_rect(self, 1, 1, w - 1, h - 1, (h - 2) / 2, fill=color, outline="")

    def _cancel_job(self) -> None:
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None

    def _tick(self):
        if self._mode != "running":
            self._job = None
            return
        self._phase = (self._phase + 0.025) % 1.0
        self._draw()
        self._job = self.after(35, self._tick)

    def start(self):
        self._cancel_job()
        self._mode = "running"
        self._phase = 0.0
        self._draw()
        self._job = self.after(35, self._tick)

    def stop(self, result: str = "done"):
        self._cancel_job()
        self._mode = result if result in ("done", "failed", "cancelled") else "done"
        self._draw()


class ThemedDialog(tk.Toplevel):
    def __init__(self, parent, title, body, kind="info", buttons=("OK",)):
        super().__init__(parent)
        self._closed = False
        self.result = len(buttons) - 1
        self.title("RedemptionRecomp")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(parent)
        except tk.TclError:
            pass
        accent = {"warning": COLORS["amber"], "success": COLORS["green"]}.get(
            kind, COLORS["crimson"]
        )
        card = tk.Frame(self, bg=COLORS["paper"], padx=26, pady=20)
        card.pack(padx=14, pady=14, fill="both", expand=True)
        tk.Frame(card, bg=accent, height=4, width=400).pack(fill="x", pady=(0, 12))
        tk.Label(
            card,
            text=title,
            bg=COLORS["paper"],
            fg=COLORS["crimson_dark"],
            font=("Georgia", -20, "bold"),
            anchor="w",
            justify="left",
        ).pack(fill="x")
        tk.Label(
            card,
            text=body,
            bg=COLORS["paper"],
            fg=COLORS["ink"],
            font=("Segoe UI", -13),
            anchor="w",
            justify="left",
            wraplength=460,
        ).pack(fill="x", pady=(10, 18))
        row = tk.Frame(card, bg=COLORS["paper"])
        row.pack(fill="x")
        for index in reversed(range(len(buttons))):
            CanvasButton(
                row,
                buttons[index],
                command=lambda i=index: self._choose(i),
                style="primary" if index == 0 else "secondary",
                width=130,
                height=34,
                font=("Segoe UI", -13, "bold"),
                parent_bg=COLORS["paper"],
                radius=8,
            ).pack(side="right", padx=(8, 0))
        self.bind("<Return>", lambda e: self._choose(0))
        self.bind("<Escape>", lambda e: self._choose(len(buttons) - 1))
        self.protocol("WM_DELETE_WINDOW", lambda: self._choose(len(buttons) - 1))
        self.update_idletasks()
        try:
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            w = self.winfo_reqwidth()
            h = self.winfo_reqheight()
            self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")
        except tk.TclError:
            pass
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_set()

    def _choose(self, index: int):
        if self._closed:
            return
        self._closed = True
        self.result = index
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def ask_dialog(parent, title, body, kind="info", buttons=("OK",)) -> int:
    dialog = ThemedDialog(parent, title, body, kind, buttons)
    parent.wait_window(dialog)
    return dialog.result


class RecompGui:
    """Red Dead themed launcher window for ReXGlue codegen and the CMake build."""

    PAGES = ("Build", "Game Files", "Build Options", "Log", "Help")
    PAGE_HINTS = (
        "Select your game files, then click Test compilation. Hover over a control for details.",
        "Choose the game folder or ISO, and the optional title update file.",
        "Choose the build type, work folder, and clean option.",
        "Live codegen and build output. Copy or save the log to share a problem report.",
        "Setup check and build notes. Use Refresh to check the tools again.",
    )

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.process_holder: dict = {"process": None}
        self.running = False
        self.page_index = 0
        self.log_text = ""
        self.last_executable: Path | None = None
        self._note_job = None
        self._notice_text = ""
        self._notice_job = None
        self._menu_hover = -1
        self.entries: list[tk.Entry] = []
        self.input_buttons: list[CanvasButton] = []
        self.start_buttons: list[CanvasButton] = []
        self.cancel_buttons: list[CanvasButton] = []
        self.segments: list[Segmented] = []
        self.wrap_labels: list[tk.Label] = []
        self._xexp_note_labels: list[tk.Label] = []
        self._dlc_note_labels: list[tk.Label] = []
        self._dlc_scanned_text: str | None = None
        self._dlc_packages: list[DlcPackage] = []
        self._dlc_scan_error: str | None = None
        self.dlc_choice_vars: dict[str, tk.BooleanVar] = {}
        self.dlc_checkbuttons: list[tk.Checkbutton] = []
        self.dlc_choice_buttons: list[tk.Button] = []

        ui_family = pick_font_family(root, ("Segoe UI", "Arial"), "Segoe UI")
        self.ui_family = ui_family
        self.heading_family = pick_font_family(
            root, ("Rockwell Extra Bold", "Rockwell", "Georgia", "Cambria"), "Georgia"
        )
        self.mono_family = pick_font_family(root, ("Consolas", "Courier New"), "Consolas")
        self.font_body = (ui_family, -13)
        self.font_body_bold = (ui_family, -13, "bold")
        self.font_small = (ui_family, -11)
        self.font_small_bold = (ui_family, -11, "bold")
        self.font_button = (ui_family, -13, "bold")
        self.font_heading = (self.heading_family, -21, "bold")
        self.font_section = (ui_family, -10, "bold")
        self.font_log = (self.mono_family, -12)
        self.font_menu = (ui_family, -16, "bold")

        root.title("RedemptionRecomp Launcher")
        icon = get_app_icon()
        if icon is not None:
            try:
                root.iconbitmap(default=str(icon))
            except tk.TclError:
                pass
        root.geometry("1200x780")
        root.minsize(1020, 700)
        root.configure(bg=COLORS["bg"])
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(1, weight=1)

        self._init_state_vars()

        self.sidebar = tk.Canvas(
            root, width=300, bg=COLORS["bg"], highlightthickness=0, bd=0
        )
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.bind("<Configure>", lambda e: self.redraw_sidebar())
        for index in range(len(self.PAGES)):
            tag = f"menu{index}"
            self.sidebar.tag_bind(
                tag, "<Button-1>", lambda e, i=index: self.show_page(i)
            )
            self.sidebar.tag_bind(
                tag, "<Enter>", lambda e, i=index: self._on_menu_hover(i)
            )
            self.sidebar.tag_bind(
                tag, "<Leave>", lambda e, i=index: self._on_menu_hover(-1)
            )

        self.main_area = tk.Frame(root, bg=COLORS["bg"])
        self.main_area.grid(row=0, column=1, sticky="nsew")
        self.main_area.rowconfigure(0, weight=1)
        self.main_area.columnconfigure(0, weight=1)

        self.card = tk.Canvas(self.main_area, bg=COLORS["bg"], highlightthickness=0, bd=0)
        self.card.grid(row=0, column=0, sticky="nsew")
        self.card.bind("<Configure>", lambda e: self.redraw_card())

        self.content = tk.Frame(self.card, bg=COLORS["paper"])
        self.content_window = self.card.create_window(
            40, 92, anchor="nw", window=self.content
        )
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        self.content.bind("<Configure>", lambda e: self._update_wraps())

        self.page_host = tk.Frame(self.content, bg=COLORS["paper"])
        self.page_host.grid(row=0, column=0, sticky="nsew")
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.grid_columnconfigure(0, weight=1)

        self.build_pages()
        self.build_footer()
        self.build_bottom_bar()

        for var in (self.game_var, self.xexp_var, self.dlc_var, self.work_var, self.config_var):
            var.trace_add("write", lambda *_: self._schedule_notes())
        self.root.bind("<KeyPress>", self._on_key)

        self.show_page(0)
        self.refresh_source_notes()
        self.refresh_help()
        self._set_busy(False)
        self.output_btn.set_enabled(False)
        self.root.after(100, self.poll_queue)
        self.root.update_idletasks()
        self._center_window()

    def _center_window(self) -> None:
        try:
            width = 1200
            height = 780
            x = max(0, (self.root.winfo_screenwidth() - width) // 2)
            y = max(0, (self.root.winfo_screenheight() - height) // 2 - 20)
            self.root.geometry(f"{width}x{height}+{x}+{y}")
        except tk.TclError:
            pass

    def _init_state_vars(self) -> None:
        default_game = TEMPLATE_DIR / "assets"
        if not (default_game / "default.xex").is_file():
            default_game = APP_DIR / "game"
        self.game_var = tk.StringVar(
            value=str(default_game) if (default_game / "default.xex").is_file() else ""
        )
        self.xexp_var = tk.StringVar(value="")
        self.dlc_var = tk.StringVar(value="")
        self.work_var = tk.StringVar(value=str(DEFAULT_WORK_DIR))
        self.config_var = tk.StringVar(value=DEFAULT_CONFIG)
        self.clean_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(
            value="Ready. Select your game files, then click Test compilation."
        )
        self.hint_var = tk.StringVar(value="")
        self.game_summary_var = tk.StringVar(value="")
        self.game_note_var = tk.StringVar(value="")
        self.xexp_note_var = tk.StringVar(value="")
        self.dlc_note_var = tk.StringVar(value="")
        self.config_note_var = tk.StringVar(value="")
        self.build_summary_var = tk.StringVar(value="")
        self.result_var = tk.StringVar(value="")

    # ----- small widget factories ------------------------------------------------

    def _section(self, parent: tk.Misc, title: str, pady=(12, 4)) -> tk.Frame:
        row = tk.Frame(parent, bg=COLORS["paper"])
        row.pack(fill="x", pady=pady)
        bar = tk.Frame(row, width=18, height=2, bg=COLORS["gold"])
        bar.pack(side="left", padx=(2, 8))
        bar.pack_propagate(False)
        tk.Label(
            row,
            text=title.upper(),
            bg=COLORS["paper"],
            fg=COLORS["crimson"],
            font=self.font_section,
        ).pack(side="left")
        return row

    def _labeled_row(self, parent: tk.Misc, label: str) -> tk.Frame:
        row = tk.Frame(parent, bg=COLORS["paper"])
        row.pack(fill="x", pady=2)
        row.columnconfigure(1, weight=1)
        tk.Label(
            row,
            text=label,
            bg=COLORS["paper"],
            fg=COLORS["ink"],
            font=self.font_body_bold,
            width=21,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        return row

    def _value_label(self, parent: tk.Misc, var: tk.StringVar) -> tk.Label:
        return tk.Label(
            parent,
            textvariable=var,
            bg=COLORS["paper"],
            fg=COLORS["ink_soft"],
            font=self.font_body,
            anchor="w",
        )

    def _entry(self, parent: tk.Misc, var: tk.StringVar, hint: str) -> tk.Entry:
        entry = tk.Entry(
            parent,
            textvariable=var,
            font=self.font_body,
            bg="#fbf5e6",
            fg=COLORS["ink"],
            disabledbackground="#eadcc0",
            disabledforeground="#8d7a61",
            insertbackground=COLORS["ink"],
            selectbackground="#e3c69e",
            selectforeground=COLORS["ink"],
            relief="flat",
            highlightthickness=1,
            highlightbackground="#c9b58e",
            highlightcolor=COLORS["crimson"],
            bd=0,
        )
        entry.bind("<FocusIn>", lambda e: self.set_hint(hint))
        entry.bind("<FocusOut>", lambda e: self.set_hint(None))
        self.entries.append(entry)
        return entry

    def _button(
        self,
        parent: tk.Misc,
        text: str,
        command,
        style: str = "secondary",
        width: int = 100,
        height: int = 34,
        hint: str | None = None,
        lock: bool = False,
        start: bool = False,
        cancel: bool = False,
        font=None,
        radius: int = 9,
    ) -> CanvasButton:
        button = CanvasButton(
            parent,
            text,
            command=command,
            style=style,
            width=width,
            height=height,
            font=font or self.font_button,
            parent_bg=COLORS["paper"],
            radius=radius,
            hint=hint,
            on_hint=self.set_hint,
        )
        if lock:
            self.input_buttons.append(button)
        if start:
            self.start_buttons.append(button)
        if cancel:
            self.cancel_buttons.append(button)
        return button

    def _hint_label(
        self, parent: tk.Misc, text: str | None = None, var: tk.StringVar | None = None
    ) -> tk.Label:
        label = tk.Label(
            parent,
            text=text if var is None else "",
            textvariable=var,
            bg=COLORS["paper"],
            fg=COLORS["ink_soft"],
            font=self.font_small,
            anchor="w",
            justify="left",
        )
        label.pack(fill="x", padx=(2, 2), pady=(0, 2))
        self.wrap_labels.append(label)
        return label

    # ----- pages ---------------------------------------------------------------

    def build_pages(self) -> None:
        self.page_frames: list[tk.Frame] = []
        for _ in self.PAGES:
            page = tk.Frame(self.page_host, bg=COLORS["paper"], padx=2, pady=2)
            page.grid(row=0, column=0, sticky="nsew")
            page.columnconfigure(0, weight=1)
            self.page_frames.append(page)
        self._build_build_page(self.page_frames[0])
        self._build_files_page(self.page_frames[1])
        self._build_options_page(self.page_frames[2])
        self._build_log_page(self.page_frames[3])
        self._build_help_page(self.page_frames[4])

    def _game_row_buttons(self, row: tk.Frame) -> None:
        buttons = tk.Frame(row, bg=COLORS["paper"])
        buttons.grid(row=0, column=2, sticky="e")
        self._button(
            buttons,
            "Folder...",
            self.browse_game,
            width=86,
            hint="Pick the extracted game folder that contains default.xex.",
            lock=True,
        ).pack(side="left", padx=(0, 6))
        self._button(
            buttons,
            "ISO...",
            self.browse_game_iso,
            width=68,
            hint="Pick the Xbox 360 game disc image (.iso).",
            lock=True,
        ).pack(side="left")

    def _xexp_row_buttons(self, row: tk.Frame) -> None:
        self._button(
            row,
            "Browse...",
            self.browse_xexp,
            width=90,
            hint="Pick a default.xexp file or an STFS title update package.",
            lock=True,
        ).grid(row=0, column=2, padx=(0, 6))
        self._button(
            row,
            "Clear",
            self.clear_xexp,
            style="ghost",
            width=60,
            hint="Clear the title update field.",
            lock=True,
        ).grid(row=0, column=3)

    def _build_build_page(self, page: tk.Frame) -> None:
        self._section(page, "Game source")
        row = self._labeled_row(page, "Game folder or ISO")
        self._value_label(row, self.game_summary_var).grid(
            row=0, column=1, sticky="w", padx=(6, 8)
        )
        self._game_row_buttons(row)
        self._hint_label(
            page,
            "Pick the extracted game folder that contains default.xex, or an Xbox 360 game .iso.",
        )

        self._section(page, "Title update")
        row = self._labeled_row(page, "Title update (optional)")
        self._entry(
            row,
            self.xexp_var,
            "Leave empty to use default.xexp from the game folder, or to build without a title update.",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 8), ipady=4)
        self._xexp_row_buttons(row)
        self._xexp_note_labels.append(self._hint_label(page, var=self.xexp_note_var))

        self._section(page, "Build")
        row = self._labeled_row(page, "Build setup")
        self._value_label(row, self.build_summary_var).grid(
            row=0, column=1, sticky="w", padx=(6, 8)
        )
        self._button(
            row,
            "Change...",
            lambda: self.show_page(2),
            style="ghost",
            width=82,
            hint="Open Build Options to change the build type or work folder.",
        ).grid(row=0, column=2, sticky="e")

        actions = tk.Frame(page, bg=COLORS["paper"])
        actions.pack(fill="x", pady=(8, 2))
        self._button(
            actions,
            "Test compilation",
            self.start_build,
            style="primary",
            width=210,
            height=44,
            hint="Run codegen and the CMake build. Ctrl+Enter also starts a build.",
            start=True,
        ).pack(side="left")
        self._button(
            actions,
            "Cancel",
            self.cancel_build,
            width=96,
            height=44,
            hint="Stop the running build.",
            cancel=True,
        ).pack(side="left", padx=(10, 0))
        self.output_btn = self._button(
            actions,
            "Open output folder",
            self.open_output_folder,
            style="gold",
            width=164,
            height=44,
            hint="Open the folder that holds the compiled executable.",
        )
        self.output_btn.pack(side="left", padx=(10, 0))

        self.progress = ProgressBar(page, height=10, parent_bg=COLORS["paper"])
        self.progress.pack(fill="x", pady=(8, 4))
        self._hint_label(page, var=self.result_var)
        self._hint_label(
            page,
            "Test compilation runs ReXGlue codegen and the CMake build in the work folder. The Log page shows all output.",
        )

    def _build_files_page(self, page: tk.Frame) -> None:
        self._section(page, "Game source")
        row = self._labeled_row(page, "Game folder or ISO")
        self._entry(
            row,
            self.game_var,
            "Pick the extracted game folder with default.xex, or an Xbox 360 game ISO.",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 8), ipady=4)
        self._game_row_buttons(row)
        self.game_note_label = self._hint_label(page, var=self.game_note_var)
        self._hint_label(
            page,
            "The folder must contain default.xex. The ISO must be an Xbox 360 game disc image.",
        )

        self._section(page, "Title update (optional)")
        row = self._labeled_row(page, "Title update")
        self._entry(
            row,
            self.xexp_var,
            "Use default.xexp or tu00000001_00000000. Leave empty to use default.xexp from a game folder.",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 8), ipady=4)
        self._xexp_row_buttons(row)
        self._xexp_note_labels.append(self._hint_label(page, var=self.xexp_note_var))
        self._hint_label(
            page,
            "Use default.xexp or tu00000001_00000000. Leave empty to use default.xexp from the game folder, or to build without a title update.",
        )

        self._section(page, "DLC packages (optional)")
        row = self._labeled_row(page, "DLC folder")
        self._entry(
            row,
            self.dlc_var,
            "Pick a folder with RDR1 DLC STFS packages, or one package file. The compiled game reads them from the original path.",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 8), ipady=4)
        self._button(
            row,
            "Browse...",
            self.browse_dlc,
            width=90,
            hint="Pick the folder with RDR1 DLC STFS packages.",
            lock=True,
        ).grid(row=0, column=2, padx=(0, 6))
        self._button(
            row,
            "Clear",
            self.clear_dlc,
            style="ghost",
            width=60,
            hint="Clear the DLC field.",
            lock=True,
        ).grid(row=0, column=3)
        self._dlc_note_labels.append(self._hint_label(page, var=self.dlc_note_var))
        self.dlc_choices_frame = tk.Frame(page, bg=COLORS["paper"])
        self.dlc_choices_frame.pack(fill="x", pady=(2, 2))
        self._hint_label(
            page,
            "Tick the packages to use. The build adds headers, manifests, and thumbnails to the compiled game's user folder for the ticked packages and removes old DLC entries there. The original STFS files stay where they are.",
        )

    def _build_options_page(self, page: tk.Frame) -> None:
        self._section(page, "Configuration")
        row = self._labeled_row(page, "Build type")
        options = list(CONFIGS)
        segment = Segmented(
            row,
            options,
            selected=options.index(DEFAULT_CONFIG),
            on_select=self._on_config_select,
            width=360,
            height=36,
            font=self.font_button,
            hint="Choose Release for play, or RelWithDebInfo for tests and debugging.",
            on_hint=self.set_hint,
        )
        segment.grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.segments.append(segment)
        self._hint_label(page, var=self.config_note_var)

        self._section(page, "Work folder")
        row = self._labeled_row(page, "Work folder")
        self._entry(
            row,
            self.work_var,
            "The project template and build output are written to this folder.",
        ).grid(row=0, column=1, sticky="ew", padx=(6, 8), ipady=4)
        self._button(
            row,
            "Browse...",
            self.browse_work,
            width=90,
            hint="Pick the compilation work folder.",
            lock=True,
        ).grid(row=0, column=2)
        self._hint_label(
            page,
            "The project template and build output are written here. It must be outside the app, template, tools, and game folders.",
        )

        self._section(page, "Clean")
        row = self._labeled_row(page, "Clean before build")
        segment = Segmented(
            row,
            ["Off", "On"],
            selected=1 if self.clean_var.get() else 0,
            on_select=self._on_clean_select,
            icons=["cross", "check"],
            width=190,
            height=36,
            font=self.font_button,
            hint="On removes old generated code and build output first.",
            on_hint=self.set_hint,
        )
        segment.grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.segments.append(segment)
        self._hint_label(
            page,
            "On removes old generated code and build output first. Recommended when the template or source changed.",
        )

        self._section(page, "Run")
        actions = tk.Frame(page, bg=COLORS["paper"])
        actions.pack(fill="x", pady=(4, 2))
        self._button(
            actions,
            "Test compilation",
            self.start_build,
            style="primary",
            width=210,
            height=42,
            hint="Run codegen and the CMake build. Ctrl+Enter also starts a build.",
            start=True,
        ).pack(side="left")
        self._button(
            actions,
            "Cancel",
            self.cancel_build,
            width=96,
            height=42,
            hint="Stop the running build.",
            cancel=True,
        ).pack(side="left", padx=(10, 0))
        self._hint_label(page, "Ctrl+Enter starts a build from any page. Esc returns to the Build page.")

    def _on_config_select(self, index: int) -> None:
        options = list(CONFIGS)
        if 0 <= index < len(options):
            self.config_var.set(options[index])

    def _on_clean_select(self, index: int) -> None:
        self.clean_var.set(bool(index))

    def clear_xexp(self) -> None:
        if not self.running:
            self.xexp_var.set("")

    def browse_game(self) -> None:
        folder = filedialog.askdirectory(
            parent=self.root,
            title="Select the extracted game folder that contains default.xex",
            initialdir=dialog_initial_dir(self.game_var.get()),
        )
        if folder:
            self.game_var.set(folder)

    def browse_game_iso(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Select the game ISO",
            initialdir=dialog_initial_dir(self.game_var.get(), use_parent=True),
            filetypes=[("Xbox 360 ISO", "*.iso"), ("All files", "*.*")],
        )
        if path:
            self.game_var.set(path)

    def browse_xexp(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Select the title update file (optional)",
            initialdir=dialog_initial_dir(self.game_var.get(), use_parent=True),
            filetypes=[
                ("Title update", "*.xexp tu*"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self.xexp_var.set(path)

    def browse_dlc(self) -> None:
        folder = filedialog.askdirectory(
            parent=self.root,
            title="Select the folder with RDR1 DLC STFS packages",
            initialdir=dialog_initial_dir(self.dlc_var.get(), use_parent=True),
        )
        if folder:
            self.dlc_var.set(folder)

    def clear_dlc(self) -> None:
        if not self.running:
            self.dlc_var.set("")

    def _selected_dlc_packages(self, packages: list[DlcPackage]) -> list[DlcPackage]:
        if not self.dlc_choice_vars:
            return list(packages)
        selected: list[DlcPackage] = []
        for package in packages:
            variable = self.dlc_choice_vars.get(package.name)
            if variable is None or variable.get():
                selected.append(package)
        return selected

    def _rebuild_dlc_choices(self, packages: list[DlcPackage]) -> None:
        previous = {name: bool(var.get()) for name, var in self.dlc_choice_vars.items()}
        for child in self.dlc_choices_frame.winfo_children():
            child.destroy()
        self.dlc_choice_vars = {}
        self.dlc_checkbuttons = []
        self.dlc_choice_buttons = []
        if not packages:
            return
        header = tk.Frame(self.dlc_choices_frame, bg=COLORS["paper"])
        header.pack(fill="x", pady=(0, 2))
        tk.Label(
            header,
            text="DLC packages to use:",
            bg=COLORS["paper"],
            fg=COLORS["crimson_dark"],
            font=self.font_section,
        ).pack(side="left")
        for label, value in (("None", False), ("All", True)):
            button = tk.Button(
                header,
                text=label,
                command=lambda enabled=value: self._set_all_dlc_choices(enabled),
                bg=COLORS["paper"],
                fg=COLORS["crimson"],
                activebackground=COLORS["paper"],
                activeforeground=COLORS["crimson_hover"],
                font=self.font_small_bold,
                relief="flat",
                bd=0,
                highlightthickness=0,
                padx=6,
                pady=0,
                cursor="hand2",
            )
            button.pack(side="right")
            self.dlc_choice_buttons.append(button)
        grid = tk.Frame(self.dlc_choices_frame, bg=COLORS["paper"])
        grid.pack(fill="x")
        columns = 3 if len(packages) >= 7 else 2 if len(packages) > 1 else 1
        for index, package in enumerate(packages):
            variable = tk.BooleanVar(value=previous.get(package.name, True))
            checkbutton = tk.Checkbutton(
                grid,
                text=package.display_name,
                variable=variable,
                command=self._on_dlc_choice_change,
                bg=COLORS["paper"],
                fg=COLORS["ink"],
                activebackground=COLORS["paper"],
                activeforeground=COLORS["ink"],
                selectcolor=COLORS["paper"],
                font=self.font_small,
                anchor="w",
                justify="left",
                highlightthickness=0,
                bd=0,
                padx=0,
                pady=0,
            )
            checkbutton.grid(
                row=index // columns,
                column=index % columns,
                sticky="w",
                padx=(0, 14),
                pady=1,
            )
            self.dlc_choice_vars[package.name] = variable
            self.dlc_checkbuttons.append(checkbutton)
        for column in range(columns):
            grid.grid_columnconfigure(column, weight=1)

    def _on_dlc_choice_change(self) -> None:
        self.refresh_source_notes()

    def _set_all_dlc_choices(self, value: bool) -> None:
        if self.running:
            return
        for variable in self.dlc_choice_vars.values():
            variable.set(value)
        self._on_dlc_choice_change()

    def browse_work(self) -> None:
        folder = filedialog.askdirectory(
            parent=self.root,
            title="Select the compilation work folder",
            initialdir=dialog_initial_dir(self.work_var.get(), use_parent=True),
        )
        if folder:
            self.work_var.set(folder)

    def _build_log_page(self, page: tk.Frame) -> None:
        toolbar = tk.Frame(page, bg=COLORS["paper"])
        toolbar.pack(fill="x", pady=(2, 6))
        tk.Label(
            toolbar,
            text="Build log",
            bg=COLORS["paper"],
            fg=COLORS["ink"],
            font=self.font_body_bold,
        ).pack(side="left")
        self._button(
            toolbar,
            "Save...",
            self.save_log,
            width=82,
            height=30,
            hint="Save the log to a text file.",
        ).pack(side="right", padx=(6, 0))
        self._button(
            toolbar,
            "Copy",
            self.copy_log,
            width=72,
            height=30,
            hint="Copy the whole log to the clipboard.",
        ).pack(side="right", padx=(6, 0))
        self.clear_log_btn = self._button(
            toolbar,
            "Clear",
            self.clear_log,
            style="ghost",
            width=64,
            height=30,
            hint="Clear the log when no build is running.",
        )
        self.clear_log_btn.pack(side="right", padx=(6, 0))

        console = tk.Frame(
            page, bg=COLORS["log_bg"], highlightthickness=1, highlightbackground="#3d2a1e"
        )
        console.pack(fill="both", expand=True)
        console.rowconfigure(0, weight=1)
        console.columnconfigure(0, weight=1)
        self.log_widget = tk.Text(
            console,
            bg=COLORS["log_bg"],
            fg=COLORS["log_fg"],
            insertbackground=COLORS["log_fg"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            wrap="word",
            font=self.font_log,
            state="disabled",
            padx=10,
            pady=8,
        )
        self.log_widget.grid(row=0, column=0, sticky="nsew")
        scroll = tk.Scrollbar(
            console,
            orient="vertical",
            command=self.log_widget.yview,
            bg=COLORS["leather_light"],
            troughcolor=COLORS["log_bg"],
            activebackground=COLORS["gold"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            width=12,
        )
        scroll.grid(row=0, column=1, sticky="ns")
        self.log_widget.configure(yscrollcommand=scroll.set)
        self._hint_label(
            page,
            "Codegen and build output appears here while the build runs. Copy or save it to share a problem report.",
        )

    def _build_help_page(self, page: tk.Frame) -> None:
        row = self._section(page, "Setup check", pady=(2, 4))
        self._button(
            row,
            "Refresh",
            self.refresh_help,
            style="ghost",
            width=74,
            height=26,
            hint="Check the tools and project template again.",
        ).pack(side="right")
        self.help_rows = tk.Frame(page, bg=COLORS["paper"])
        self.help_rows.pack(fill="x")

        self._section(page, "Build notes")
        self._hint_label(
            page,
            "Release is for normal play: smaller files with no debug info. RelWithDebInfo keeps debug info and the ReXGlue performance counters for tests and troubleshooting; its files are larger.",
        )
        self._hint_label(
            page,
            "The compiled executable is written to <work folder>/out/build/win-amd64/<Configuration>/RedemptionRecomp.exe, with the Microsoft runtime DLLs copied beside it.",
        )
        self._hint_label(
            page,
            "The launcher only compiles the project and does not include game files. The published TU9 package has a defective patch0_xenon.rpf; to run TU9, use the repaired copy from the 2EA6AF6D package.",
        )
        self._hint_label(page, "Project: github.com/therealharmless/RedemptionRecomp")

    def refresh_help(self) -> None:
        for child in self.help_rows.winfo_children():
            child.destroy()
        missing = find_missing_tools()
        cmake = find_cmake()
        template_ok = all((TEMPLATE_DIR / name).is_file() for name in PROJECT_FILES) and (
            TEMPLATE_DIR / "src"
        ).is_dir()
        tool_missing = [
            item
            for item in missing
            if item.startswith("tools/") and not item.startswith("tools/sysroot/")
            or item.startswith("Clang resource")
        ]
        entries: list[tuple[bool, str]] = [
            (
                not tool_missing,
                "Build tools (Clang, Ninja, ReXGlue SDK)"
                + (" - missing: " + ", ".join(tool_missing) if tool_missing else ""),
            ),
            (cmake is not None, f"CMake: {cmake or 'not found'}"),
            (template_ok, f"Project template: {TEMPLATE_DIR}"),
        ]
        if portable_toolchain_available():
            entries.append((True, "Portable MSVC/Windows SDK toolchain: bundled"))
        elif IS_RELEASE_LAYOUT:
            entries.append((False, "Portable MSVC/Windows SDK toolchain: missing"))
        else:
            entries.append((True, "Portable toolchain: not bundled (system compiler setup)"))
        for ok, text in entries:
            row = tk.Frame(self.help_rows, bg=COLORS["paper"])
            row.pack(fill="x", pady=1)
            dot = tk.Canvas(
                row, width=12, height=12, bg=COLORS["paper"], highlightthickness=0
            )
            dot.pack(side="left", padx=(2, 6))
            dot.create_oval(
                2,
                2,
                10,
                10,
                fill=COLORS["green"] if ok else COLORS["crimson"],
                outline="",
            )
            label = tk.Label(
                row,
                text=text,
                bg=COLORS["paper"],
                fg=COLORS["ink"] if ok else COLORS["crimson_dark"],
                font=self.font_small,
                anchor="w",
                justify="left",
            )
            label.pack(side="left", fill="x", expand=True)
            self.wrap_labels.append(label)
        if missing:
            label = tk.Label(
                self.help_rows,
                text="Missing: " + ", ".join(missing),
                bg=COLORS["paper"],
                fg=COLORS["crimson_dark"],
                font=self.font_small,
                anchor="w",
                justify="left",
                wraplength=560,
            )
            label.pack(fill="x", pady=(2, 0))
            self.wrap_labels.append(label)
        self._update_wraps()

    def build_footer(self) -> None:
        self.footer = tk.Frame(self.content, bg=COLORS["paper"])
        self.footer.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.footer.columnconfigure(0, weight=1)

        top = tk.Frame(self.footer, bg=COLORS["paper"])
        top.grid(row=0, column=0, sticky="ew")
        self.status_dot = tk.Canvas(
            top, width=12, height=12, bg=COLORS["paper"], highlightthickness=0
        )
        self.status_dot.pack(side="left", padx=(2, 6))
        self.status_dot_id = self.status_dot.create_oval(
            2, 2, 10, 10, fill=COLORS["gold_soft"], outline=""
        )
        tk.Label(
            top,
            textvariable=self.status_var,
            bg=COLORS["paper"],
            fg=COLORS["ink"],
            font=self.font_small_bold,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        bottom = tk.Frame(self.footer, bg=COLORS["paper"])
        bottom.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.hint_label_footer = tk.Label(
            bottom,
            textvariable=self.hint_var,
            bg=COLORS["paper"],
            fg=COLORS["ink_soft"],
            font=self.font_small,
            anchor="w",
            justify="left",
        )
        self.hint_label_footer.pack(side="left", fill="x", expand=True)
        self.wrap_labels.append(self.hint_label_footer)

        nav = tk.Frame(bottom, bg=COLORS["paper"])
        nav.pack(side="right", padx=(10, 0))
        self._button(
            nav,
            "<",
            lambda: self.show_page(self.page_index - 1),
            style="ghost",
            width=26,
            height=26,
            radius=13,
            hint="Previous page",
        ).pack(side="left")
        self.page_chip = tk.Canvas(
            nav,
            width=64,
            height=26,
            bg=COLORS["paper"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.page_chip.pack(side="left", padx=4)
        self.page_chip.bind(
            "<Button-1>", lambda e: self.show_page((self.page_index + 1) % len(self.PAGES))
        )
        self._button(
            nav,
            ">",
            lambda: self.show_page(self.page_index + 1),
            style="ghost",
            width=26,
            height=26,
            radius=13,
            hint="Next page",
        ).pack(side="left")

    def build_bottom_bar(self) -> None:
        bar = tk.Frame(self.main_area, bg=COLORS["bg"], height=34)
        bar.grid(row=1, column=0, sticky="ew")
        bar.grid_propagate(False)
        tk.Label(
            bar,
            text="Up/Down  Move      Enter  Select      Esc  Back      Ctrl+Enter  Build",
            bg=COLORS["bg"],
            fg="#b9a382",
            font=self.font_small,
        ).pack(side="left", padx=24)
        tk.Label(
            bar,
            text="Launcher v1.0",
            bg=COLORS["bg"],
            fg="#8a775f",
            font=self.font_small,
        ).pack(side="right", padx=24)

    # ----- sidebar, card, navigation -------------------------------------------

    def show_page(self, index: int) -> None:
        count = len(self.PAGES)
        self.page_index = index % count
        for i, frame in enumerate(self.page_frames):
            if i == self.page_index:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_remove()
        self._clear_notice()
        self.set_hint(None)
        self.redraw_sidebar()
        self.redraw_card()
        chip = self.page_chip
        chip.delete("all")
        canvas_round_rect(
            chip, 1, 1, 63, 25, 12, fill=COLORS["crimson"], outline=COLORS["crimson_dark"]
        )
        chip.create_text(
            32,
            13,
            text=f"{self.page_index + 1} / {len(self.PAGES)}",
            fill=COLORS["cream"],
            font=self.font_small_bold,
        )
        try:
            self.root.focus_set()
        except tk.TclError:
            pass

    def set_hint(self, text: str | None) -> None:
        if text:
            self._clear_notice()
            self.hint_var.set(text)
        elif self._notice_text:
            self.hint_var.set(self._notice_text)
        else:
            self.hint_var.set(self.PAGE_HINTS[self.page_index])

    def _clear_notice(self) -> None:
        self._notice_text = ""
        if self._notice_job is not None:
            try:
                self.root.after_cancel(self._notice_job)
            except tk.TclError:
                pass
            self._notice_job = None

    def flash_hint(self, text: str, duration: int = 2600) -> None:
        self._clear_notice()
        self._notice_text = text
        self.hint_var.set(text)
        self._notice_job = self.root.after(duration, self._notice_timeout)

    def _notice_timeout(self) -> None:
        self._notice_text = ""
        self._notice_job = None
        self.hint_var.set(self.PAGE_HINTS[self.page_index])

    def _on_menu_hover(self, index: int) -> None:
        if self._menu_hover != index:
            self._menu_hover = index
            self.redraw_sidebar()
            self.sidebar.configure(cursor="hand2" if index >= 0 else "")

    def redraw_sidebar(self) -> None:
        c = self.sidebar
        c.delete("all")
        width = max(c.winfo_width(), 240)
        height = max(c.winfo_height(), 420)
        horizon = int(height * 0.56)

        stops = (
            (0.0, "#171019"),
            (0.35, "#451417"),
            (0.68, "#8f2316"),
            (0.88, "#cd5c22"),
            (1.0, "#e9a24b"),
        )

        def sky_color(t: float) -> str:
            for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
                if t <= p1:
                    local = (t - p0) / (p1 - p0) if p1 > p0 else 0.0
                    return lerp_color(c0, c1, local)
            return stops[-1][1]

        steps = max(1, horizon // 3)
        for i in range(steps):
            y0 = int(i * horizon / steps)
            y1 = int((i + 1) * horizon / steps) + 1
            c.create_rectangle(
                0, y0, width, y1, fill=sky_color((i + 0.5) / steps), outline=""
            )

        rnd = random.Random(1836)
        for _ in range(44):
            sx = rnd.randint(10, width - 10)
            sy = rnd.randint(8, int(horizon * 0.55))
            r = rnd.choice((1, 1, 1, 2))
            c.create_oval(
                sx - r,
                sy - r,
                sx + r,
                sy + r,
                fill=rnd.choice(("#e9d7ae", "#cdb48b", "#f4e6c4")),
                outline="",
            )

        cx, cy, radius = int(width * 0.30), int(horizon * 0.88), int(width * 0.20)
        for scale, color in (
            (1.50, "#dd9447"),
            (1.32, "#e8aa55"),
            (1.15, "#f1bd68"),
            (1.0, "#f8d78a"),
        ):
            rr = int(radius * scale)
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=color, outline="")

        mesa = (
            (0, horizon - int(height * 0.02)),
            (int(width * 0.08), horizon - int(height * 0.075)),
            (int(width * 0.20), horizon - int(height * 0.07)),
            (int(width * 0.24), horizon - int(height * 0.03)),
            (int(width * 0.46), horizon - int(height * 0.055)),
            (int(width * 0.56), horizon - int(height * 0.02)),
            (int(width * 0.70), horizon - int(height * 0.06)),
            (int(width * 0.82), horizon - int(height * 0.05)),
            (width, horizon - int(height * 0.03)),
            (width, horizon + 6),
            (0, horizon + 6),
        )
        c.create_polygon(mesa, fill="#3a1813", outline="")
        c.create_rectangle(0, horizon, width, height, fill="#1d100c", outline="")
        c.create_rectangle(0, horizon, width, horizon + 4, fill="#6e2c18", outline="")

        def cactus(x: int, base_y: int, size: int) -> None:
            color = "#120b09"
            trunk = max(7, size // 9)
            c.create_line(x, base_y, x, base_y - size, fill=color, width=trunk, capstyle="round")
            arms = ((-1, 0.28, 0.55, 0.30), (1, 0.25, 0.42, 0.26))
            for side, dx, up, tip in arms:
                arm_y = base_y - int(size * up)
                arm_x = x + side * int(size * dx)
                c.create_line(x, arm_y, arm_x, arm_y, fill=color, width=trunk, capstyle="round")
                c.create_line(
                    arm_x,
                    arm_y,
                    arm_x,
                    arm_y - int(size * tip),
                    fill=color,
                    width=trunk,
                    capstyle="round",
                )

        cactus(int(width * 0.86), height - 26, int(min(170, height * 0.24)))
        cactus(int(width * 0.12), height - 12, int(min(120, height * 0.18)))

        # Logo.
        mid = width // 2
        c.create_text(
            mid,
            42,
            text="R E D E M P T I O N R E C O M P",
            anchor="center",
            fill="#e9c57f",
            font=(self.ui_family, -9, "bold"),
        )
        for text, y, size, fill, rim in (
            ("RED DEAD", 82, -30, "#f3e4c3", None),
            ("REDEMPTION", 122, -36, "#d23425", "#f3e4c3"),
        ):
            font = (self.heading_family, size, "bold")
            c.create_text(mid + 3, y + 3, text=text, font=font, fill="#1a0b08", anchor="center")
            if rim:
                for dx, dy in (
                    (-2, 0), (2, 0), (0, -2), (0, 2),
                    (-2, -1), (2, -1), (-2, 1), (2, 1),
                    (-1, -2), (1, -2), (-1, 2), (1, 2),
                ):
                    c.create_text(mid + dx, y + dy, text=text, font=font, fill=rim, anchor="center")
            c.create_text(mid, y, text=text, font=font, fill=fill, anchor="center")
        canvas_round_rect(
            c,
            mid - 98,
            148,
            mid + 98,
            174,
            13,
            fill="#1f110c",
            outline=COLORS["gold"],
            width=1,
        )
        c.create_text(
            mid,
            161,
            text="R E C O M P I L E D   L A U N C H E R",
            fill=COLORS["gold"],
            font=(self.ui_family, -9, "bold"),
        )

        # Menu.
        top = 208
        item_h = 42
        gap = 8
        for i, name in enumerate(self.PAGES):
            y1 = top + i * (item_h + gap)
            y2 = y1 + item_h
            x1, x2 = 22, width - 22
            selected = i == self.page_index
            hovered = i == self._menu_hover
            tags = ("menu", f"menu{i}")
            if selected:
                fill, outline, border, fg = COLORS["paper"], COLORS["gold"], 2, COLORS["ink"]
            elif hovered:
                fill, outline, border, fg = "#4d2018", "#7a4a2c", 1, "#f4e4c6"
            else:
                fill, outline, border, fg = "#2c1612", "#4a2a1c", 1, "#f4e4c6"
            canvas_round_rect(
                c, x1, y1, x2, y2, 14, fill=fill, outline=outline, width=border, tags=tags
            )
            cy = (y1 + y2) // 2
            c.create_text(
                x1 + 24, cy, text=name, anchor="w", fill=fg, font=self.font_menu, tags=tags
            )
            if selected:
                c.create_oval(
                    x2 - 26, cy - 4, x2 - 18, cy + 4,
                    fill=COLORS["crimson"], outline="", tags=tags,
                )

        c.create_line(24, height - 42, width - 24, height - 42, fill="#6b3a22")
        c.create_text(
            26,
            height - 22,
            text="RedemptionRecomp Launcher",
            anchor="w",
            fill="#cdb48b",
            font=(self.ui_family, -11),
        )

    def redraw_card(self) -> None:
        c = self.card
        width = c.winfo_width()
        height = c.winfo_height()
        if width < 60 or height < 60:
            return
        c.delete("card")
        margin = 12
        radius = 20
        header_h = 74
        canvas_round_rect(
            c,
            margin + 4,
            margin + 6,
            width - margin + 4,
            height - margin + 6,
            radius,
            fill="#080605",
            outline="",
            tags="card",
        )
        canvas_round_rect(
            c,
            margin,
            margin,
            width - margin,
            height - margin,
            radius,
            fill=COLORS["paper"],
            outline="#4a3323",
            width=2,
            tags="card",
        )
        canvas_round_rect(
            c,
            margin + 1,
            margin + 1,
            width - margin - 1,
            header_h,
            radius - 1,
            fill=COLORS["crimson_dark"],
            outline="",
            tags="card",
        )
        c.create_rectangle(
            margin + 1,
            header_h - radius,
            width - margin - 1,
            header_h,
            fill=COLORS["crimson_dark"],
            outline="",
            tags="card",
        )
        c.create_line(
            margin + 2,
            header_h,
            width - margin - 2,
            header_h,
            fill=COLORS["gold"],
            width=2,
            tags="card",
        )
        c.create_text(
            margin + 34,
            (margin + header_h) // 2 + 2,
            text=self.PAGES[self.page_index],
            anchor="w",
            fill=COLORS["cream"],
            font=self.font_heading,
            tags="card",
        )
        c.create_text(
            width - margin - 32,
            (margin + header_h) // 2 + 2,
            text="RED DEAD REDEMPTION",
            anchor="e",
            fill=COLORS["gold"],
            font=(self.ui_family, -10, "bold"),
            tags="card",
        )
        cx = margin + 30
        cy = header_h + 18
        cw = width - 2 * cx
        ch = height - cy - margin - 16
        c.coords(self.content_window, cx, cy)
        c.itemconfigure(self.content_window, width=max(10, cw), height=max(10, ch))
        self._update_wraps()

    def _update_wraps(self) -> None:
        width = max(320, self.content.winfo_width())
        for label in list(self.wrap_labels):
            try:
                if not label.winfo_exists():
                    self.wrap_labels.remove(label)
                    continue
                if label is self.hint_label_footer:
                    label.configure(wraplength=max(220, width - 170))
                else:
                    label.configure(wraplength=max(280, width - 20))
            except tk.TclError:
                try:
                    self.wrap_labels.remove(label)
                except ValueError:
                    pass

    # ----- keyboard -------------------------------------------------------------

    def _on_key(self, event: tk.Event) -> str | None:
        ctrl = bool(event.state & 0x0004)
        keysym = event.keysym
        focus = self.root.focus_get()
        in_text = isinstance(focus, (tk.Entry, tk.Text))
        if keysym == "Return" and ctrl:
            if not self.running:
                self.start_build()
            return "break"
        if keysym == "Escape":
            if in_text:
                self.root.focus_set()
                return "break"
            if self.page_index != 0:
                self.show_page(0)
            else:
                self.on_close()
            return "break"
        if in_text:
            return None
        if keysym == "Up":
            self.show_page(self.page_index - 1)
            return "break"
        if keysym == "Down":
            self.show_page(self.page_index + 1)
            return "break"
        if keysym == "Return":
            if self.page_index in (0, 2) and not self.running:
                self.start_build()
            elif self.page_index == 4:
                self.refresh_help()
            return "break"
        return None

    # ----- live notes ----------------------------------------------------------

    def _schedule_notes(self) -> None:
        if self._note_job is not None:
            try:
                self.root.after_cancel(self._note_job)
            except tk.TclError:
                pass
        self._note_job = self.root.after(200, self.refresh_source_notes)

    @staticmethod
    def _note_color(ok: bool | None) -> str:
        if ok is True:
            return COLORS["green"]
        if ok is False:
            return COLORS["crimson"]
        return COLORS["ink_soft"]

    def refresh_source_notes(self) -> None:
        self._note_job = None
        game_text = clean_path_text(self.game_var.get())
        game_ok: bool | None = None
        if not game_text:
            self.game_summary_var.set("No game selected")
            game_note = "No game selected yet."
        else:
            self.game_summary_var.set(shorten_text(game_text, 42))
            path = Path(game_text).expanduser()
            try:
                if path.is_dir():
                    if (path / "default.xex").is_file():
                        game_note = "default.xex found in this folder."
                        game_ok = True
                    else:
                        game_note = "No default.xex in this folder."
                        game_ok = False
                elif path.is_file():
                    if find_iso_entry(path, "default.xex") is not None:
                        game_note = "Xbox 360 ISO with default.xex."
                        game_ok = True
                    else:
                        game_note = "Not a supported Xbox 360 game ISO."
                        game_ok = False
                else:
                    game_note = "Path not found."
                    game_ok = False
            except OSError as error:
                game_note = f"Could not read the path: {error}"
                game_ok = False
        self.game_note_var.set(game_note)
        self.game_note_label.configure(fg=self._note_color(game_ok))

        patch_text = clean_path_text(self.xexp_var.get())
        xexp_ok: bool | None = None
        if not patch_text:
            auto = ""
            if game_text:
                game_path = Path(game_text).expanduser()
                game_dir = game_path if game_path.is_dir() else game_path.parent
                try:
                    if (game_dir / "default.xexp").is_file():
                        auto = (
                            " default.xexp was found next to the game; it will be "
                            "used automatically."
                        )
                except OSError:
                    pass
            xexp_note = (
                "Leave empty to use default.xexp from the game folder, or build "
                "without a title update." + auto
            )
        else:
            path = Path(patch_text).expanduser()
            if not path.is_file():
                xexp_note = "Title update file not found."
                xexp_ok = False
            else:
                try:
                    with path.open("rb") as handle:
                        header = handle.read(4)
                except OSError as error:
                    xexp_note = f"Could not read the title update file: {error}"
                    xexp_ok = False
                else:
                    if header in STFS_MAGIC:
                        xexp_note = "STFS title update package."
                        xexp_ok = True
                    elif header == b"XEX2" or path.suffix.lower() == ".xexp":
                        xexp_note = "default.xexp title update patch."
                        xexp_ok = True
                    else:
                        xexp_note = "Not a default.xexp patch or STFS package."
                        xexp_ok = False
        self.xexp_note_var.set(xexp_note)
        for label in self._xexp_note_labels:
            label.configure(fg=self._note_color(xexp_ok))

        dlc_text = clean_path_text(self.dlc_var.get())
        if dlc_text != self._dlc_scanned_text:
            self._dlc_scanned_text = dlc_text
            self._dlc_scan_error = None
            self._dlc_packages = []
            if dlc_text:
                try:
                    self._dlc_packages = find_dlc_packages(dlc_text)
                except BuildError as error:
                    self._dlc_scan_error = str(error)
            self._rebuild_dlc_choices(self._dlc_packages)
        dlc_ok: bool | None = None
        if not dlc_text:
            dlc_note = "Optional: choose a folder with RDR1 DLC STFS packages, or one package file."
        elif self._dlc_scan_error is not None:
            dlc_note = self._dlc_scan_error
            dlc_ok = False
        elif not self._dlc_packages:
            dlc_note = "No RDR1 DLC packages found in this path."
            dlc_ok = False
        else:
            selected = self._selected_dlc_packages(self._dlc_packages)
            if not selected:
                dlc_note = (
                    f"{len(self._dlc_packages)} RDR1 DLC package(s) found, but none "
                    "are selected."
                )
                dlc_ok = False
            elif len(selected) == len(self._dlc_packages):
                dlc_note = (
                    f"{len(self._dlc_packages)} RDR1 DLC package(s) found; all selected."
                )
                dlc_ok = True
            else:
                dlc_note = (
                    f"{len(self._dlc_packages)} RDR1 DLC package(s) found; "
                    f"{len(selected)} selected."
                )
                dlc_ok = True
        self.dlc_note_var.set(dlc_note)
        for label in self._dlc_note_labels:
            label.configure(fg=self._note_color(dlc_ok))

        config = self.config_var.get()
        if config == "RelWithDebInfo":
            self.config_note_var.set(
                "RelWithDebInfo keeps debug info and ReXGlue performance counters "
                "for performance tests and troubleshooting. Output files are larger."
            )
        elif config == "Debug":
            self.config_note_var.set(
                "Debug keeps full debug info for debugging tools. Output files are "
                "the largest and slowest."
            )
        else:
            self.config_note_var.set(
                "Release is for normal play. Output files are smaller and ReXGlue "
                "leaves out performance counters."
            )
        work = clean_path_text(self.work_var.get()) or "(no work folder)"
        self.build_summary_var.set(
            f"{config}  |  Work folder: {shorten_text(work, 36)}"
        )

    # ----- log page actions -----------------------------------------------------

    def append_log(self, text: str) -> None:
        self.log_text += text + "\n"
        self.log_widget.configure(state="normal")
        self.log_widget.insert(tk.END, text + "\n")
        self.log_widget.see(tk.END)
        self.log_widget.configure(state="disabled")

    def copy_log(self) -> None:
        if not self.log_text:
            self.flash_hint("The log is empty.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self.log_text)
        self.root.update_idletasks()
        self.flash_hint("Log copied to the clipboard.")

    def save_log(self) -> None:
        if not self.log_text:
            self.flash_hint("The log is empty.")
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save build log",
            initialfile="redemptionrecomp-build.log",
            defaultextension=".log",
            filetypes=[("Log files", "*.log"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            Path(path).write_text(self.log_text, encoding="utf-8")
        except OSError as error:
            ask_dialog(self.root, "Could not save the log", str(error), kind="error")
            return
        self.flash_hint(f"Log saved to {Path(path).name}.")

    def _reset_log(self) -> None:
        self.log_text = ""
        self.log_widget.configure(state="normal")
        self.log_widget.delete("1.0", tk.END)
        self.log_widget.configure(state="disabled")

    def clear_log(self) -> None:
        if self.running:
            self.flash_hint("Cancel the build before clearing the log.")
            return
        self._reset_log()
        self.flash_hint("Log cleared.")

    # ----- build lifecycle ------------------------------------------------------

    def _set_busy(self, busy: bool) -> None:
        for entry in self.entries:
            entry.configure(state="disabled" if busy else "normal")
        for button in self.input_buttons:
            button.set_enabled(not busy)
        for segment in self.segments:
            segment.set_enabled(not busy)
        for button in self.start_buttons:
            button.set_enabled(not busy)
        for button in self.cancel_buttons:
            button.set_enabled(busy)
        self.clear_log_btn.set_enabled(not busy)
        choice_state = "disabled" if busy else "normal"
        for checkbutton in self.dlc_checkbuttons:
            checkbutton.configure(state=choice_state)
        for button in self.dlc_choice_buttons:
            button.configure(state=choice_state)

    def set_status_state(self, state: str) -> None:
        colors = {
            "running": COLORS["amber"],
            "passed": COLORS["green"],
            "failed": COLORS["crimson"],
            "cancelled": COLORS["gold_soft"],
        }
        self.status_dot.itemconfigure(
            self.status_dot_id, fill=colors.get(state, COLORS["gold_soft"])
        )

    def start_build(self) -> None:
        if self.running:
            return
        self.refresh_source_notes()
        game_dir = self.game_var.get()
        xexp_path = self.xexp_var.get()
        dlc_dir = self.dlc_var.get()
        work_dir = self.work_var.get()
        config_name = self.config_var.get()
        clean = bool(self.clean_var.get())
        dlc_select: list[str] | None = None
        try:
            source = resolve_game_files(game_dir, xexp_path)
            validate_work_dir(work_dir, source.game_root)
            dlc_text = clean_path_text(dlc_dir)
            if dlc_text:
                if self._dlc_scan_error is not None:
                    raise BuildError(self._dlc_scan_error)
                if not self._dlc_packages:
                    raise BuildError(
                        f"No RDR1 DLC packages were found in {dlc_text}."
                    )
                selected_dlc = self._selected_dlc_packages(self._dlc_packages)
                if not selected_dlc:
                    raise BuildError(
                        "No DLC packages are selected. Tick at least one package, "
                        "or clear the DLC folder."
                    )
                dlc_select = [package.name for package in selected_dlc]
            if config_name not in CONFIGS:
                raise BuildError("Select a supported configuration.")
            missing = find_missing_tools()
            if missing:
                raise BuildError(missing_tools_error(missing))
        except BuildError as error:
            ask_dialog(self.root, "Cannot start", str(error), kind="error")
            return

        self.cancel_event.clear()
        self.running = True
        self._set_busy(True)
        self.output_btn.set_enabled(False)
        self._reset_log()
        self.result_var.set("")
        self.status_var.set("Running codegen and build...")
        self.set_status_state("running")
        self.progress.start()

        def emit(message: str) -> None:
            self.queue.put(("log", message))

        def worker() -> None:
            try:
                executable = build_project(
                    game_dir,
                    xexp_path,
                    work_dir,
                    config_name,
                    clean,
                    emit,
                    self.cancel_event,
                    self.process_holder,
                    dlc_dir=dlc_dir,
                    dlc_select=dlc_select,
                )
                self.queue.put(("done", True, str(executable), False))
            except Cancelled:
                self.queue.put(("done", False, "Compilation was cancelled.", True))
            except BuildError as error:
                self.queue.put(("done", False, str(error), False))
            except Exception as error:
                self.queue.put(("done", False, f"Unexpected error: {error}", False))

        threading.Thread(target=worker, daemon=True).start()

    def cancel_build(self) -> None:
        if not self.running:
            return
        self.cancel_event.set()
        for button in self.cancel_buttons:
            button.set_enabled(False)
        self.status_var.set("Cancelling...")

    def poll_queue(self) -> None:
        try:
            for _ in range(200):
                kind, *values = self.queue.get_nowait()
                if kind == "log":
                    self.append_log(values[0])
                elif kind == "done":
                    self.finish_build(values[0], values[1], values[2])
        except queue.Empty:
            pass
        self.root.after(100, self.poll_queue)

    def finish_build(self, succeeded: bool, message: str, cancelled: bool) -> None:
        self.running = False
        self._set_busy(False)
        if succeeded:
            self.last_executable = Path(message)
            self.progress.stop("done")
            self.set_status_state("passed")
            self.status_var.set("Compilation test passed.")
            self.append_log("Compilation test passed: " + message)
            self.result_var.set(f"Output: {message}")
            self.output_btn.set_enabled(True)
            details = (
                "The translated project compiled successfully.\n\n"
                "The executable is here:\n" + message
            )
            if runtime_dlls():
                details += "\n\nRuntime DLLs were copied beside it."
            choice = ask_dialog(
                self.root,
                "Compilation test passed",
                details,
                kind="success",
                buttons=("Open output folder", "Close"),
            )
            if choice == 0:
                self.open_output_folder()
        elif cancelled:
            self.progress.stop("cancelled")
            self.set_status_state("cancelled")
            self.status_var.set("Compilation cancelled.")
            self.append_log("Compilation cancelled.")
            self.result_var.set("Build cancelled.")
            ask_dialog(self.root, "Compilation cancelled", message, kind="warning")
        else:
            self.progress.stop("failed")
            self.set_status_state("failed")
            self.status_var.set("Compilation test failed.")
            self.append_log("Compilation test failed: " + message)
            self.result_var.set("Build failed. Open the Log page for details.")
            ask_dialog(self.root, "Compilation test failed", message, kind="error")

    def open_output_folder(self) -> None:
        if self.last_executable is None:
            self.flash_hint("No build output yet.")
            return
        folder = self.last_executable.parent
        if not folder.is_dir():
            ask_dialog(
                self.root,
                "Output folder not found",
                f"The folder does not exist:\n{folder}",
                kind="error",
            )
            return
        startfile = getattr(os, "startfile", None)
        if startfile is None:
            self.flash_hint("Output folder: " + str(folder))
            return
        try:
            startfile(str(folder))
        except OSError as error:
            ask_dialog(self.root, "Could not open the output folder", str(error), kind="error")

    def on_close(self) -> None:
        if self.running:
            if ask_dialog(
                self.root,
                "Close launcher",
                "A compilation is running. Cancel it and close?",
                kind="warning",
                buttons=("Yes", "No"),
            ) != 0:
                return
            self.cancel_event.set()
            process = self.process_holder.get("process")
            if process is not None:
                kill_process_tree(process)
        self.root.destroy()


def check_installation() -> tuple[bool, str]:
    missing = find_missing_tools()
    lines = [
        f"App folder: {APP_DIR}",
        f"Tools folder: {TOOLS_DIR}",
        f"Template folder: {TEMPLATE_DIR}",
        f"CMake: {find_cmake() or 'not found'}",
    ]
    if portable_toolchain_available():
        lines.append(f"Portable toolchain: {SYSROOT_DIR}")
    elif IS_RELEASE_LAYOUT:
        lines.append("Portable toolchain: missing")
    else:
        lines.append("Portable toolchain: not bundled (using the system compiler setup)")
    if missing:
        lines.append("Missing: " + ", ".join(missing))
        return False, "\n".join(lines)
    lines.append("Tools and project template are ready.")
    return True, "\n".join(lines)


def run_cli(args) -> int:
    log_file = open(args.log, "w", encoding="utf-8") if args.log else None

    def emit(message: str) -> None:
        if log_file is not None:
            log_file.write(message + "\n")
            log_file.flush()
        else:
            try:
                print(message, flush=True)
            except Exception:
                pass

    try:
        if args.check:
            ok, text = check_installation()
            emit(text)
            return 0 if ok else 2
        if not args.game_dir or not args.work_dir:
            emit("--cli needs --game-dir (folder or ISO) and --work-dir.")
            return 2
        try:
            executable = build_project(
                args.game_dir,
                args.xexp,
                args.work_dir,
                args.config,
                not args.no_clean,
                emit,
                threading.Event(),
                {"process": None},
                dlc_dir=args.dlc_dir,
                dlc_select=args.dlc_select,
            )
            emit("Compilation test passed: " + str(executable))
            return 0
        except (BuildError, Cancelled) as error:
            emit("Compilation test failed: " + str(error))
            return 1
        except Exception as error:
            emit(f"Unexpected error: {error}")
            return 1
    finally:
        if log_file is not None:
            log_file.close()


def main() -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--game-dir", default="")
    parser.add_argument("--xexp", default="")
    parser.add_argument("--work-dir", default="")
    parser.add_argument("--dlc-dir", default="")
    parser.add_argument(
        "--dlc-select",
        action="append",
        default=[],
        metavar="NAME_OR_ID",
        help=(
            "DLC package display name, unique part of a name, or package ID to "
            "install. Repeat the option or separate names with commas. If "
            "omitted, all packages are installed."
        ),
    )
    parser.add_argument("--config", choices=list(CONFIGS), default=DEFAULT_CONFIG)
    parser.add_argument("--no-clean", action="store_true")
    parser.add_argument("--log", default="")
    args, _ = parser.parse_known_args()
    if args.check or args.cli:
        return run_cli(args)
    root = tk.Tk()
    RecompGui(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

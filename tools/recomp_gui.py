"""RedemptionRecomp compilation test GUI.

Lets users pick an extracted game folder or an Xbox 360 game ISO and an
optional default.xexp file or raw tu00000001_00000000 title update package,
then run ReXGlue codegen plus the CMake build in a separate work folder. The
log and the result are shown in the window.

Run with: python tools\\recomp_gui.py
"""

from __future__ import annotations

import argparse
import os
import queue
import shutil
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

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
) -> Path:
    missing = find_missing_tools()
    if missing:
        raise BuildError(missing_tools_error(missing))
    if config_name not in CONFIGS:
        raise BuildError(f"Unsupported configuration: {config_name}.")
    source = resolve_game_files(game_dir, xexp_path)
    work = validate_work_dir(work_dir, source.game_root)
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
    return executable


class RecompGui:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.process_holder: dict = {"process": None}
        self.running = False

        root.title("RedemptionRecomp compilation test")
        icon = get_app_icon()
        if icon is not None:
            try:
                root.iconbitmap(default=str(icon))
            except tk.TclError:
                pass
        root.geometry("860x640")
        root.minsize(640, 460)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        frame = ttk.Frame(root, padding=12)
        frame.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(6, weight=1)

        default_game = TEMPLATE_DIR / "assets"
        if not (default_game / "default.xex").is_file():
            default_game = APP_DIR / "game"
        self.game_var = tk.StringVar(
            value=str(default_game) if (default_game / "default.xex").is_file() else ""
        )
        self.xexp_var = tk.StringVar(value="")
        self.work_var = tk.StringVar(value=str(DEFAULT_WORK_DIR))
        self.config_var = tk.StringVar(value=DEFAULT_CONFIG)
        self.clean_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(
            value="Select your game files, then click Test compilation."
        )

        ttk.Label(frame, text="Game folder or ISO:").grid(
            row=0, column=0, sticky="w", pady=(0, 4)
        )
        self.game_entry = ttk.Entry(frame, textvariable=self.game_var)
        self.game_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=(0, 4))
        game_buttons = ttk.Frame(frame)
        game_buttons.grid(row=0, column=2, pady=(0, 4))
        self.game_button = ttk.Button(
            game_buttons, text="Folder...", width=9, command=self.browse_game
        )
        self.game_button.pack(side="left")
        self.game_iso_button = ttk.Button(
            game_buttons, text="ISO...", width=7, command=self.browse_game_iso
        )
        self.game_iso_button.pack(side="left", padx=(4, 0))

        ttk.Label(frame, text="Title update (optional):").grid(
            row=1, column=0, sticky="w", pady=4
        )
        self.xexp_entry = ttk.Entry(frame, textvariable=self.xexp_var)
        self.xexp_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=4)
        self.xexp_button = ttk.Button(frame, text="Browse...", command=self.browse_xexp)
        self.xexp_button.grid(row=1, column=2, pady=4)
        ttk.Label(
            frame,
            text="Use default.xexp or tu00000001_00000000. Leave empty to use default.xexp from a game folder.",
            foreground="#555555",
            wraplength=560,
            justify="left",
        ).grid(row=2, column=1, columnspan=2, sticky="w", padx=6, pady=(0, 6))

        ttk.Label(frame, text="Work folder:").grid(row=3, column=0, sticky="w", pady=4)
        self.work_entry = ttk.Entry(frame, textvariable=self.work_var)
        self.work_entry.grid(row=3, column=1, sticky="ew", padx=6, pady=4)
        self.work_button = ttk.Button(frame, text="Browse...", command=self.browse_work)
        self.work_button.grid(row=3, column=2, pady=4)

        options = ttk.Frame(frame)
        options.grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 8))
        ttk.Label(options, text="Configuration:").pack(side="left")
        self.config_box = ttk.Combobox(
            options,
            textvariable=self.config_var,
            values=list(CONFIGS),
            state="readonly",
            width=14,
        )
        self.config_box.pack(side="left", padx=(6, 16))
        self.clean_check = ttk.Checkbutton(
            options,
            text="Clean old generated code and build output first",
            variable=self.clean_var,
        )
        self.clean_check.pack(side="left")
        self.input_widgets = [
            self.game_entry,
            self.game_button,
            self.game_iso_button,
            self.xexp_entry,
            self.xexp_button,
            self.work_entry,
            self.work_button,
        ]

        controls = ttk.Frame(frame)
        controls.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        self.start_button = ttk.Button(
            controls, text="Test compilation", command=self.start_build
        )
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(
            controls, text="Cancel", command=self.cancel_build, state="disabled"
        )
        self.cancel_button.pack(side="left", padx=8)
        ttk.Label(controls, textvariable=self.status_var).pack(side="left", padx=8)

        self.log = scrolledtext.ScrolledText(
            frame, wrap="word", height=20, state="disabled"
        )
        self.log.configure(font=("Consolas", 9))
        self.log.grid(row=6, column=0, columnspan=3, sticky="nsew")

        self.root.after(100, self.poll_queue)

    def set_inputs_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for widget in self.input_widgets:
            widget.configure(state=state)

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

    def browse_work(self) -> None:
        folder = filedialog.askdirectory(
            parent=self.root,
            title="Select the compilation work folder",
            initialdir=dialog_initial_dir(self.work_var.get(), use_parent=True),
        )
        if folder:
            self.work_var.set(folder)

    def append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)
        self.log.configure(state="disabled")

    def start_build(self) -> None:
        if self.running:
            return
        game_dir = self.game_var.get()
        xexp_path = self.xexp_var.get()
        work_dir = self.work_var.get()
        config_name = self.config_var.get()
        clean = bool(self.clean_var.get())
        try:
            source = resolve_game_files(game_dir, xexp_path)
            validate_work_dir(work_dir, source.game_root)
            if config_name not in CONFIGS:
                raise BuildError("Select a supported configuration.")
            missing = find_missing_tools()
            if missing:
                raise BuildError(missing_tools_error(missing))
        except BuildError as error:
            messagebox.showerror("Cannot start", str(error), parent=self.root)
            return

        self.cancel_event.clear()
        self.running = True
        self.set_inputs_enabled(False)
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.config_box.configure(state="disabled")
        self.clean_check.configure(state="disabled")
        self.log.configure(state="normal")
        self.log.delete("1.0", tk.END)
        self.log.configure(state="disabled")
        self.status_var.set("Running codegen and build...")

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
                )
                self.queue.put(("done", True, str(executable), False))
            except Cancelled:
                self.queue.put(("done", False, "Compilation was cancelled.", True))
            except BuildError as error:
                self.queue.put(("done", False, str(error), False))
            except Exception as error:  # Show unexpected errors in the window too.
                self.queue.put(("done", False, f"Unexpected error: {error}", False))

        threading.Thread(target=worker, daemon=True).start()

    def cancel_build(self) -> None:
        if not self.running:
            return
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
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
        self.set_inputs_enabled(True)
        self.start_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")
        self.config_box.configure(state="readonly")
        self.clean_check.configure(state="normal")
        if succeeded:
            self.status_var.set("Compilation test passed.")
            self.append_log("Compilation test passed: " + message)
            details = (
                "The translated project compiled successfully.\n\nThe executable is here:\n"
                + message
            )
            if runtime_dlls():
                details += "\n\nRuntime DLLs were copied beside it."
            messagebox.showinfo(
                "Compilation test passed", details, parent=self.root
            )
        elif cancelled:
            self.status_var.set("Compilation cancelled.")
            self.append_log("Compilation cancelled.")
            messagebox.showinfo(
                "Compilation cancelled", message, parent=self.root
            )
        else:
            self.status_var.set("Compilation test failed.")
            self.append_log("Compilation test failed: " + message)
            messagebox.showerror("Compilation test failed", message, parent=self.root)

    def on_close(self) -> None:
        if self.running:
            if not messagebox.askyesno(
                "Close",
                "A compilation is running. Cancel it and close?",
                parent=self.root,
            ):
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

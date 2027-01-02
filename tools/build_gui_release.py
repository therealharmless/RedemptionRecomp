"""Build the RedemptionRecomp GUI release ZIP.

The ZIP contains the frozen GUI EXE, the minimal tools needed to compile a
project (Clang, Ninja, CMake, ReXGlue SDK), the MSVC/Windows SDK headers,
libraries, and runtime DLLs needed by Clang and the link, and the project
template. Users do not need Visual Studio installed.

It also stages the patched Release and RelWithDebInfo Xenos modules built with
tools\\build_xenos_patch.ps1, so builds from the ZIP get the Xenos performance
fixes and the optional HD textures and texture dump options.

This build script itself reads the Microsoft headers, libraries, and
redistributable runtime DLLs from the Visual Studio Build Tools and Windows SDK
installed on the build machine.

Run from the repository root:
    python tools\\build_gui_release.py
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
BOOT = ROOT / "boot-test"
DIST = ROOT / "dist"
WORK = BOOT / "logs" / "gui-release"
STAGE = WORK / "stage"
ZIP_NAME = "RedemptionRecomp-GUI-win-amd64.zip"
GUI_NAME = "RedemptionRecomp-GUI"
ICON_FILE = TOOLS / "revolver.ico"
XENOS_MODULES = {
    "Release": "rexgpu-xenos-d3d12.dll",
    "RelWithDebInfo": "rexgpu-xenos-d3d12rd.dll",
}
XENOS_OUTPUT_DIRS = (
    BOOT / "out" / "build" / "win-amd64",
    BOOT / "logs" / "rexglue-src" / "out" / "win-amd64",
)
MSVC_VERSION = os.environ.get("MSVC_VERSION", "14.52.37025")
WINSDK_VERSION = os.environ.get("WINSDK_VERSION", "10.0.28000.0")
VS_BUILD_TOOLS = Path(
    os.environ.get(
        "VS_BUILD_TOOLS_DIR",
        r"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools",
    )
)
WINDOWS_KITS = Path(
    os.environ.get("WINDOWS_KITS_DIR", r"C:\Program Files (x86)\Windows Kits\10")
)
MSVC_LIBS = (
    "msvcrt.lib",
    "msvcprt.lib",
    "vcruntime.lib",
    "oldnames.lib",
    "legacy_stdio_definitions.lib",
)
WINSDK_LIBS = (
    "kernel32.lib",
    "user32.lib",
    "gdi32.lib",
    "winspool.lib",
    "shell32.lib",
    "ole32.lib",
    "oleaut32.lib",
    "uuid.lib",
    "comdlg32.lib",
    "advapi32.lib",
    "ws2_32.lib",
    "dbghelp.lib",
)

README_TEXT = """RedemptionRecomp compilation test GUI
=====================================

This package tests compilation of the translated Xbox 360 executable. It does
not include game files. You must supply your own legally obtained game files.

Requirements
------------
- Windows x64 PC.
- No Visual Studio installation is needed. The compiler, C++ headers, Windows
  SDK headers and libraries, runtime DLLs, build tools, and ReXGlue SDK are
  included in this ZIP.

How to use
----------
1. Extract this ZIP to a writable folder.
2. Run RedemptionRecomp-GUI.exe.
3. Select your extracted game folder that contains default.xex, or your game
   .iso file.
4. For Title Update 9, select its default.xexp file or the raw
   tu00000001_00000000 package. Leave the field empty to use default.xexp from
   the game folder, or to compile without a title update.
5. Optional: on the "Game Files" page, select a folder with RDR1 DLC STFS
   packages, or one package file. A checklist shows the found packages; tick
   only the ones you want, or use "All" or "None". The build adds their
   headers, manifests, and thumbnails to the compiled game's user folder and
   removes old DLC entries there. The original files stay where they are.
6. Pick "Release" (default) or "RelWithDebInfo", then click "Test compilation".
   The window shows the full codegen and build log.
7. In the game, press F5 to open the mod menu. The Display tab controls VSync,
   the experimental Unlock FPS limit toggle (off by default), and a host FPS
   cap (0 means no cap). The unlock option can go above 60 FPS only with VSync
   off.    Changes save to RedemptionRecomp.toml beside the executable.

The package includes the patched Xenos graphics modules for Release and
RelWithDebInfo. The build copies the matching patched module beside the
compiled executable, so the Xenos performance fixes, HD textures, and texture
dump are ready without an extra patch step. See "HD textures (optional)"
below.

HD textures (optional)
----------------------
HD textures are off by default. To replace title textures, put
<16 hex digits>.dds files in the textures\\hd folder beside the compiled game
executable, then tick "HD textures (optional)" in the F5 mod menu Textures tab,
or start the game with --gpu.xenos.hd_textures=true. In the same tab, tick
"Dump title textures (optional)" to write each replaceable title texture to
textures\\dump. The dump file name is the texture hash to use for a
replacement. A replacement must use the same DDS format as the title texture,
have power-of-two width and height, and be larger in at least one side. Other
textures keep the title texture.

Release or RelWithDebInfo?
--------------------------
Both choices build the same source code, optimizations, 60 FPS hook, and F5
Display options.

- Release is for normal use and play. It writes smaller files without debug
  information. ReXGlue leaves out performance counters in this build, so the
  performance CSV and automatic exit options do not work. This is the default.
- RelWithDebInfo is for performance tests and troubleshooting. It keeps debug
  information for debugging tools and keeps the ReXGlue performance counters,
  so the performance CSV and automatic exit options work. The output files are
  larger.

The compiled executable is written to:
  work\\out\\build\\win-amd64\\Release\\RedemptionRecomp.exe
  work\\out\\build\\win-amd64\\RelWithDebInfo\\RedemptionRecomp.exe
The GUI copies the needed Microsoft runtime DLLs beside the executable. The build copies the bundled Xenos module beside it too.

The GUI copies the project template to the selected work folder (default:
work) and does not change the files in this package. The first build can take
a few minutes.

Title Update 9 note
-------------------
The published TU9 package has a defective patch0_xenon.rpf. That file is needed
only to run the game, not to compile it. To run the game with TU9, replace
patch0_xenon.rpf with the repaired copy from the sister 2EA6AF6D TU9 package.
For run instructions and details, see the project repository:
https://github.com/therealharmless/RedemptionRecomp
"""


def log(message: str) -> None:
    print(message, flush=True)


def run(command: list[str], env: dict[str, str] | None = None) -> None:
    log("> " + " ".join(command))
    subprocess.run(command, check=True, env=env)


def copy_file(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(f"Missing release input: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_xenos_module(config: str, override: str) -> Path:
    name = XENOS_MODULES[config]
    stock = TOOLS / "rexglue-sdk" / "win-amd64" / "bin" / name
    stock_digest = sha256_file(stock) if stock.is_file() else None
    if override:
        candidates = [Path(override).expanduser().resolve()]
    else:
        candidates = [base / config / name for base in XENOS_OUTPUT_DIRS]
    existing = [path for path in candidates if path.is_file()]
    if not existing:
        searched = ", ".join(str(path) for path in candidates)
        raise FileNotFoundError(
            f"Missing patched {config} Xenos module {name}. Searched: {searched}. "
            f"Run tools\\build_xenos_patch.ps1 -Config {config} first."
        )
    for candidate in existing:
        digest = sha256_file(candidate)
        if stock_digest is not None and digest == stock_digest:
            if override:
                raise RuntimeError(
                    f"{candidate} is the stock Xenos module, not the patched module. "
                    f"Run tools\\build_xenos_patch.ps1 -Config {config} first."
                )
            continue
        if b"hd_textures" not in candidate.read_bytes():
            raise RuntimeError(
                f"{candidate} is not a current patched Xenos module (no HD textures "
                f"option). Run tools\\build_xenos_patch.ps1 -Config {config} first."
            )
        return candidate
    raise RuntimeError(
        f"Only stock {config} Xenos modules were found. "
        f"Run tools\\build_xenos_patch.ps1 -Config {config} first."
    )


def stage_xenos_modules(args: argparse.Namespace) -> None:
    destination_bin = STAGE / "tools" / "rexglue-sdk" / "win-amd64" / "bin"
    overrides = {
        "Release": args.xenos_release_dll,
        "RelWithDebInfo": args.xenos_relwithdebinfo_dll,
    }
    for config, name in XENOS_MODULES.items():
        source = find_xenos_module(config, overrides[config])
        destination = destination_bin / name
        copy_file(source, destination)
        log(
            f"Staged patched {config} Xenos module: {name} "
            f"({destination.stat().st_size} bytes, SHA-256 {sha256_file(destination)})"
        )


def prepare_pyinstaller() -> dict[str, str]:
    env = os.environ.copy()
    try:
        subprocess.run(
            [sys.executable, "-c", "import PyInstaller"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        return env
    except subprocess.CalledProcessError:
        pass
    target = WORK / "pyinstaller"
    log("PyInstaller is not installed; installing it into the ignored build folder...")
    run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--target",
            str(target),
            "pyinstaller",
        ]
    )
    env["PYTHONPATH"] = os.pathsep.join(
        [str(target), env.get("PYTHONPATH", "")]
    )
    return env


def build_gui_exe(env: dict[str, str]) -> None:
    if not ICON_FILE.is_file():
        raise FileNotFoundError(f"Missing release input: {ICON_FILE}")
    spec_dir = WORK / "pyinstaller-spec"
    work_dir = WORK / "pyinstaller-build"
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--name",
            GUI_NAME,
            "--icon",
            str(ICON_FILE),
            "--add-data",
            f"{ICON_FILE}{os.pathsep}.",
            "--distpath",
            str(STAGE),
            "--workpath",
            str(work_dir),
            "--specpath",
            str(spec_dir),
            str(TOOLS / "recomp_gui.py"),
        ],
        env=env,
    )
    if not (STAGE / f"{GUI_NAME}.exe").is_file():
        raise RuntimeError("PyInstaller did not produce the GUI executable.")


def find_cmake() -> Path:
    bundled = TOOLS / "cmake" / "bin" / "cmake.exe"
    if bundled.is_file():
        return bundled
    found = shutil.which("cmake")
    if not found:
        raise RuntimeError("cmake is not on PATH.")
    return Path(found)


def stage_cmake() -> None:
    cmake = find_cmake().resolve()
    version = subprocess.run(
        [str(cmake), "--version"], check=True, capture_output=True, text=True
    ).stdout.splitlines()[0]
    parts = version.split()
    version_number = parts[2] if len(parts) >= 3 else ""
    version_parts = version_number.split(".")
    if len(version_parts) < 2:
        raise RuntimeError(f"Could not read the CMake version: {version}")
    share_name = f"cmake-{version_parts[0]}.{version_parts[1]}"
    share_dir = cmake.parent.parent / "share" / share_name
    if not share_dir.is_dir():
        raise RuntimeError(f"CMake modules not found: {share_dir}")
    destination_cmake = STAGE / "tools" / "cmake"
    copy_file(cmake, destination_cmake / "bin" / "cmake.exe")
    shutil.copytree(share_dir, destination_cmake / "share" / share_name)
    log(f"Staged CMake {version_number}")


def stage_clang() -> None:
    llvm = TOOLS / "llvm"
    for name in ("clang++.exe", "lld-link.exe", "llvm-rc.exe"):
        copy_file(
            llvm / "bin" / name,
            STAGE / "tools" / "llvm" / "bin" / name,
        )
    resource_root = llvm / "lib" / "clang"
    versions = sorted(path for path in resource_root.iterdir() if path.is_dir())
    if not versions:
        raise RuntimeError(f"No Clang resource directory in {resource_root}")
    version_dir = versions[-1]
    shutil.copytree(
        version_dir,
        STAGE / "tools" / "llvm" / "lib" / "clang" / version_dir.name,
    )
    log(f"Staged Clang {version_dir.name} resource files")


def stage_sdk_and_ninja() -> None:
    sdk = TOOLS / "rexglue-sdk" / "win-amd64"
    destination_sdk = STAGE / "tools" / "rexglue-sdk" / "win-amd64"
    shutil.copytree(
        sdk / "bin",
        destination_sdk / "bin",
        ignore=shutil.ignore_patterns("*.pdb"),
    )
    for name in ("cmake", "include", "lib", "licenses"):
        source = sdk / name
        if not source.is_dir():
            raise FileNotFoundError(f"Missing SDK folder: {source}")
        shutil.copytree(source, destination_sdk / name)
    copy_file(
        TOOLS / "ninja" / "ninja.exe",
        STAGE / "tools" / "ninja" / "ninja.exe",
    )
    log("Staged ReXGlue SDK and Ninja")


def copy_library(source_dir: Path, name: str, destination_dir: Path) -> None:
    matches = sorted(
        path
        for path in source_dir.iterdir()
        if path.is_file() and path.name.lower() == name.lower()
    )
    if not matches:
        raise FileNotFoundError(f"Missing library {name} in {source_dir}")
    destination_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(matches[0], destination_dir / name.lower())


def stage_portable_sysroot() -> None:
    msvc_root = VS_BUILD_TOOLS / "VC" / "Tools" / "MSVC" / MSVC_VERSION
    winsdk_include = WINDOWS_KITS / "Include" / WINSDK_VERSION
    winsdk_lib = WINDOWS_KITS / "Lib" / WINSDK_VERSION
    sysroot = STAGE / "tools" / "sysroot"

    shutil.copytree(msvc_root / "include", sysroot / "msvc" / "include")
    for name in MSVC_LIBS:
        copy_library(msvc_root / "lib" / "x64", name, sysroot / "msvc" / "lib" / "x64")

    for name in ("ucrt", "shared", "um"):
        source = winsdk_include / name
        if not source.is_dir():
            raise FileNotFoundError(f"Missing Windows SDK headers: {source}")
        shutil.copytree(source, sysroot / "winsdk" / "include" / name)
    for name in WINSDK_LIBS:
        copy_library(
            winsdk_lib / "um" / "x64",
            name,
            sysroot / "winsdk" / "lib" / "um" / "x64",
        )
    copy_library(
        winsdk_lib / "ucrt" / "x64",
        "ucrt.lib",
        sysroot / "winsdk" / "lib" / "ucrt" / "x64",
    )

    runtime_dir = sysroot / "runtime"
    crt_dirs = sorted(
        (VS_BUILD_TOOLS / "VC" / "Redist" / "MSVC" / MSVC_VERSION / "x64").glob(
            "Microsoft.VC*.CRT"
        )
    )
    if not crt_dirs:
        raise FileNotFoundError("Missing Microsoft Visual C++ runtime DLLs.")
    runtime_dir.mkdir(parents=True, exist_ok=True)
    for dll in sorted(crt_dirs[0].glob("*.dll")):
        copy_file(dll, runtime_dir / dll.name)
    copy_file(
        WINDOWS_KITS / "Redist" / WINSDK_VERSION / "ucrt" / "DLLs" / "x64" / "ucrtbase.dll",
        runtime_dir / "ucrtbase.dll",
    )
    log(
        "Staged portable MSVC/Windows SDK headers, libraries, and runtime DLLs"
    )


def stage_template_and_docs() -> None:
    template = STAGE / "template"
    for name in (
        "CMakeLists.txt",
        "CMakePresets.json",
        "RedemptionRecomp_manifest.toml",
    ):
        copy_file(BOOT / name, template / name)
    shutil.copytree(BOOT / "src", template / "src")
    copy_file(ROOT / "LICENSE", STAGE / "LICENSE")
    copy_file(ROOT / "PROVENANCE.md", STAGE / "PROVENANCE.md")
    (STAGE / "README.txt").write_text(README_TEXT, encoding="utf-8")
    log("Staged project template and documentation")


def write_zip() -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    zip_path = DIST / ZIP_NAME
    files = sorted(path for path in STAGE.rglob("*") if path.is_file())
    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
    ) as archive:
        for path in files:
            archive.write(path, path.relative_to(STAGE).as_posix())
    return zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--xenos-release-dll",
        default="",
        help=(
            "Patched Release rexgpu-xenos-d3d12.dll to bundle. Default: "
            "boot-test/out/build/win-amd64/Release or the rexglue-src build output."
        ),
    )
    parser.add_argument(
        "--xenos-relwithdebinfo-dll",
        default="",
        help=(
            "Patched RelWithDebInfo rexgpu-xenos-d3d12rd.dll to bundle. Default: "
            "boot-test/out/build/win-amd64/RelWithDebInfo or the rexglue-src build output."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True, exist_ok=True)
    env = prepare_pyinstaller()
    build_gui_exe(env)
    stage_cmake()
    stage_clang()
    stage_sdk_and_ninja()
    stage_portable_sysroot()
    stage_xenos_modules(args)
    stage_template_and_docs()

    zip_path = write_zip()
    size = zip_path.stat().st_size
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    file_count = sum(1 for path in STAGE.rglob("*") if path.is_file())
    log(f"ZIP: {zip_path}")
    log(f"Files: {file_count}, size: {size / (1024 * 1024):.1f} MB")
    log(f"SHA-256: {digest}")
    shutil.rmtree(STAGE, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

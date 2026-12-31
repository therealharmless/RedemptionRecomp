"""RedemptionRecomp compilation test GUI.

Lets users pick their extracted game files (default.xex and an optional
default.xexp title update patch) and run ReXGlue codegen plus the CMake build
in a separate work folder. The log and the result are shown in the window.

Run with: python tools\\recomp_gui.py
"""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

REPO_ROOT = Path(__file__).resolve().parent.parent
BOOT_TEMPLATE = REPO_ROOT / "boot-test"
TOOLS_DIR = REPO_ROOT / "tools"
DEFAULT_WORK_DIR = BOOT_TEMPLATE / "logs" / "gui-build"
CONFIGS = {"Debug": "win-amd64-debug", "Release": "win-amd64-release"}
PROJECT_FILES = ("CMakeLists.txt", "CMakePresets.json", "RedemptionRecomp_manifest.toml")
TOOL_CHECKS = (
    Path("llvm/bin/clang++.exe"),
    Path("ninja/ninja.exe"),
    Path("rexglue-sdk/win-amd64/bin/rexglue.exe"),
)


class BuildError(Exception):
    pass


class Cancelled(Exception):
    pass


def make_tool_env() -> dict[str, str]:
    env = os.environ.copy()
    path_entries = [
        str(TOOLS_DIR / "llvm" / "bin"),
        str(TOOLS_DIR / "ninja"),
        str(TOOLS_DIR / "rexglue-sdk" / "win-amd64" / "bin"),
    ]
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
    if shutil.which("cmake") is None:
        missing.append("cmake on PATH")
    return missing


def resolve_game_files(game_dir: str, xexp_path: str) -> tuple[Path, Path | None]:
    folder = Path(game_dir).expanduser()
    if not folder.is_dir():
        raise BuildError("Select a game folder that contains default.xex.")
    xex = folder / "default.xex"
    if not xex.is_file():
        raise BuildError(f"default.xex was not found in {folder}.")
    patch_text = xexp_path.strip()
    if patch_text:
        xexp = Path(patch_text).expanduser()
        if not xexp.is_file():
            raise BuildError(f"Title update patch was not found: {xexp}.")
    else:
        auto_xexp = folder / "default.xexp"
        xexp = auto_xexp if auto_xexp.is_file() else None
    return xex.resolve(), (xexp.resolve() if xexp is not None else None)


def validate_work_dir(work_dir: str) -> Path:
    folder = Path(work_dir).expanduser().resolve()
    protected = {
        REPO_ROOT.resolve(),
        BOOT_TEMPLATE.resolve(),
        TOOLS_DIR.resolve(),
        (BOOT_TEMPLATE / "assets").resolve(),
    }
    if folder in protected or folder == folder.parent:
        raise BuildError("Choose a separate work folder, not the project or game folder.")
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
    xex: Path,
    xexp: Path | None,
    clean: bool,
    emit,
) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    for name in PROJECT_FILES:
        shutil.copy2(BOOT_TEMPLATE / name, work_dir / name)
    src_source = BOOT_TEMPLATE / "src"
    src_destination = work_dir / "src"
    if src_destination.exists():
        shutil.rmtree(src_destination)
    shutil.copytree(src_source, src_destination)

    assets_dir = work_dir / "assets"
    assets_dir.mkdir(exist_ok=True)
    xex_target = assets_dir / "default.xex"
    xexp_target = assets_dir / "default.xexp"
    for target in (xex_target, xexp_target):
        if xex.resolve() == target.resolve() or (xexp and xexp.resolve() == target.resolve()):
            raise BuildError("The game files and the work folder must be different folders.")
    link_or_copy(xex, xex_target, emit)
    if xexp is not None:
        link_or_copy(xexp, xexp_target, emit)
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
) -> None:
    emit("> " + " ".join(command))
    creation_flags = 0
    if os.name == "nt":
        creation_flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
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
        raise BuildError(f"{command[0]} exited with code {process.returncode}.")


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
        raise BuildError("Missing tools: " + ", ".join(missing) + ". Run tools/setup_tools.ps1 first.")
    xex, xexp = resolve_game_files(game_dir, xexp_path)
    work = validate_work_dir(work_dir)
    if cancel_event.is_set():
        raise Cancelled()
    emit(f"Game executable: {xex}")
    if xexp is not None:
        emit(f"Title update patch: {xexp}")
    emit(f"Work folder: {work}")
    prepare_work_folder(work, xex, xexp, clean, emit)
    if cancel_event.is_set():
        raise Cancelled()

    env = make_tool_env()
    rexglue = str(TOOLS_DIR / "rexglue-sdk" / "win-amd64" / "bin" / "rexglue.exe")
    run_command([rexglue, "codegen"], work, env, emit, cancel_event, process_holder)
    if cancel_event.is_set():
        raise Cancelled()
    run_command(["cmake", "--preset", "win-amd64"], work, env, emit, cancel_event, process_holder)
    if cancel_event.is_set():
        raise Cancelled()
    preset = CONFIGS[config_name]
    jobs = str(min(6, os.cpu_count() or 1))
    run_command(
        ["cmake", "--build", "--preset", preset, "-j", jobs],
        work,
        env,
        emit,
        cancel_event,
        process_holder,
    )
    executable = work / "out" / "build" / "win-amd64" / config_name / "RedemptionRecomp.exe"
    if not executable.is_file():
        raise BuildError(f"The build finished without producing {executable}.")
    return executable


class RecompGui:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.process_holder: dict = {"process": None}
        self.running = False

        root.title("RedemptionRecomp compilation test")
        root.geometry("860x640")
        root.minsize(640, 460)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        frame = ttk.Frame(root, padding=12)
        frame.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(6, weight=1)

        default_game = BOOT_TEMPLATE / "assets"
        self.game_var = tk.StringVar(
            value=str(default_game) if (default_game / "default.xex").is_file() else ""
        )
        self.xexp_var = tk.StringVar(value="")
        self.work_var = tk.StringVar(value=str(DEFAULT_WORK_DIR))
        self.config_var = tk.StringVar(value="Debug")
        self.clean_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Select your game files, then click Test compilation.")

        ttk.Label(frame, text="Game folder (contains default.xex):").grid(
            row=0, column=0, sticky="w", pady=(0, 4)
        )
        ttk.Entry(frame, textvariable=self.game_var).grid(
            row=0, column=1, sticky="ew", padx=6, pady=(0, 4)
        )
        ttk.Button(frame, text="Browse...", command=self.browse_game).grid(
            row=0, column=2, pady=(0, 4)
        )

        ttk.Label(frame, text="Title update patch (.xexp, optional):").grid(
            row=1, column=0, sticky="w", pady=4
        )
        ttk.Entry(frame, textvariable=self.xexp_var).grid(
            row=1, column=1, sticky="ew", padx=6, pady=4
        )
        ttk.Button(frame, text="Browse...", command=self.browse_xexp).grid(row=1, column=2, pady=4)
        ttk.Label(
            frame,
            text="Leave empty to use default.xexp from the game folder, if present.",
            foreground="#555555",
        ).grid(row=2, column=1, sticky="w", padx=6, pady=(0, 6))

        ttk.Label(frame, text="Work folder:").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.work_var).grid(
            row=3, column=1, sticky="ew", padx=6, pady=4
        )
        ttk.Button(frame, text="Browse...", command=self.browse_work).grid(row=3, column=2, pady=4)

        options = ttk.Frame(frame)
        options.grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 8))
        ttk.Label(options, text="Configuration:").pack(side="left")
        self.config_box = ttk.Combobox(
            options,
            textvariable=self.config_var,
            values=list(CONFIGS),
            state="readonly",
            width=10,
        )
        self.config_box.pack(side="left", padx=(6, 16))
        self.clean_check = ttk.Checkbutton(
            options,
            text="Clean old generated code and build output first",
            variable=self.clean_var,
        )
        self.clean_check.pack(side="left")

        controls = ttk.Frame(frame)
        controls.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        self.start_button = ttk.Button(controls, text="Test compilation", command=self.start_build)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(
            controls, text="Cancel", command=self.cancel_build, state="disabled"
        )
        self.cancel_button.pack(side="left", padx=8)
        ttk.Label(controls, textvariable=self.status_var).pack(side="left", padx=8)

        self.log = scrolledtext.ScrolledText(frame, wrap="word", height=20, state="disabled")
        self.log.configure(font=("Consolas", 9))
        self.log.grid(row=6, column=0, columnspan=3, sticky="nsew")

        self.root.after(100, self.poll_queue)

    def browse_game(self) -> None:
        folder = filedialog.askdirectory(title="Select the folder that contains default.xex")
        if folder:
            self.game_var.set(folder)

    def browse_xexp(self) -> None:
        path = filedialog.askopenfilename(
            title="Select the title update default.xexp (optional)",
            filetypes=[("XEX patch", "*.xexp"), ("All files", "*.*")],
        )
        if path:
            self.xexp_var.set(path)

    def browse_work(self) -> None:
        folder = filedialog.askdirectory(title="Select the compilation work folder")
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
        try:
            resolve_game_files(self.game_var.get(), self.xexp_var.get())
            validate_work_dir(self.work_var.get())
            missing = find_missing_tools()
            if missing:
                raise BuildError(
                    "Missing tools: " + ", ".join(missing) + ". Run tools/setup_tools.ps1 first."
                )
        except BuildError as error:
            messagebox.showerror("Cannot start", str(error), parent=self.root)
            return

        self.cancel_event.clear()
        self.running = True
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
                    self.game_var.get(),
                    self.xexp_var.get(),
                    self.work_var.get(),
                    self.config_var.get(),
                    self.clean_var.get(),
                    emit,
                    self.cancel_event,
                    self.process_holder,
                )
                self.queue.put(("done", True, str(executable)))
            except Cancelled:
                self.queue.put(("done", False, "Compilation was cancelled."))
            except BuildError as error:
                self.queue.put(("done", False, str(error)))
            except Exception as error:  # Show unexpected errors in the window too.
                self.queue.put(("done", False, f"Unexpected error: {error}"))

        threading.Thread(target=worker, daemon=True).start()

    def cancel_build(self) -> None:
        if not self.running:
            return
        self.cancel_event.set()
        self.status_var.set("Cancelling...")

    def poll_queue(self) -> None:
        try:
            for _ in range(200):
                kind, *values = self.queue.get_nowait()
                if kind == "log":
                    self.append_log(values[0])
                elif kind == "done":
                    self.finish_build(values[0], values[1])
        except queue.Empty:
            pass
        self.root.after(100, self.poll_queue)

    def finish_build(self, succeeded: bool, message: str) -> None:
        self.running = False
        self.start_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")
        self.config_box.configure(state="readonly")
        self.clean_check.configure(state="normal")
        if succeeded:
            self.status_var.set("Compilation test passed.")
            self.append_log("Compilation test passed: " + message)
            messagebox.showinfo(
                "Compilation test passed",
                "The translated project compiled successfully.\n\n" + message,
                parent=self.root,
            )
        else:
            self.status_var.set("Compilation test failed.")
            self.append_log("Compilation test failed: " + message)
            messagebox.showerror("Compilation test failed", message, parent=self.root)

    def on_close(self) -> None:
        if self.running:
            self.cancel_event.set()
            process = self.process_holder.get("process")
            if process is not None:
                kill_process_tree(process)
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    RecompGui(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

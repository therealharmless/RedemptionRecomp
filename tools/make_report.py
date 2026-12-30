#!/usr/bin/env python3
"""Build a privacy-safe diagnostic report from a ReXGlue runtime log.

The report keeps versions, module names, GPU vendor/device IDs, warning
signatures, error counts, and optional smoke-test stage results. It removes
host paths, user IDs, adapter names, email addresses, and IP addresses.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

LINE_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>\d{2}:\d{2}:\d{2}\.\d+) "
    r"(?P<level>[DIWEC]) (?P<category>\S+)\s+t(?P<thread>\d+) (?P<message>.*)$"
)
FATAL_RE = re.compile(
    r"Graphics device lost|D3D12 device removed|HRESULT 0x887A0006|DEVICE_HUNG|"
    r"crash report|BeginSubmission failed|title failed|Unhandled exception|Access violation"
)
HOST_PATH_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\[^'\"\r\n]+")
EXTENDED_PATH_RE = re.compile(r"\\\\\?\\[^'\"\r\n]+")
USER_ID_RE = re.compile(r"(?i)\buser[\\/][0-9a-f]{16}\b")
LONG_HEX_RE = re.compile(r"\b[0-9A-Fa-f]{16,}\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
HEX_RE = re.compile(r"0x[0-9A-Fa-f]+")
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def default_logs_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "boot-test" / "out" / "build" / "win-amd64" / "Debug" / "logs"


def find_latest_log() -> Path | None:
    logs_dir = default_logs_dir()
    if not logs_dir.is_dir():
        return None
    candidates = sorted(logs_dir.glob("RedemptionRecomp_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def sanitize(text: str) -> str:
    text = text.replace("\r", "").strip()
    text = EXTENDED_PATH_RE.sub("<PATH>", text)
    text = HOST_PATH_RE.sub("<PATH>", text)
    text = USER_ID_RE.sub("user/<USER_ID>", text)
    text = LONG_HEX_RE.sub("<ID>", text)
    text = EMAIL_RE.sub("<EMAIL>", text)
    text = IP_RE.sub("<IP>", text)
    username = os.environ.get("USERNAME", "")
    if len(username) >= 3:
        text = re.sub(re.escape(username), "<USER>", text, flags=re.IGNORECASE)
    return text.strip()


def signature(message: str) -> str:
    clean = sanitize(message)
    clean = HEX_RE.sub("0x<HEX>", clean)
    clean = re.sub(r"\b0x[0-9A-Fa-f]{4,}\b", "0x<HEX>", clean)
    clean = re.sub(r"t\d{3,}", "t<THREAD>", clean)
    clean = NUMBER_RE.sub("<N>", clean)
    clean = re.sub(r"\s+", " ", clean)
    return clean[:240]


def read_log(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    modules: list[str] = []
    sdk_build = "unknown"
    graphics_driver = "unknown"
    gpu = {"vendor_id": "unknown", "device_id": "unknown"}
    apu = "unknown"
    patch_base = None
    patch_new = None
    hook_seen = False
    warning_counts: Counter[str] = Counter()
    warning_examples: dict[str, str] = {}
    error_counts: Counter[str] = Counter()
    error_examples: dict[str, str] = {}
    fatal_counts: Counter[str] = Counter()
    warning_total = 0
    error_total = 0
    fatal_total = 0
    error_timestamps: list[str] = []

    for line in lines:
        match = LINE_RE.match(line)
        if not match:
            if FATAL_RE.search(line) and "crash report" not in line.lower():
                fatal_total += 1
                fatal_counts[signature(line)] += 1
            continue
        level = match.group("level")
        message = match.group("message")
        if level == "W":
            warning_total += 1
            sig = signature(message)
            warning_counts[sig] += 1
            warning_examples.setdefault(sig, sanitize(message))
        elif level in ("E", "C"):
            error_total += 1
            sig = signature(message)
            error_counts[sig] += 1
            error_examples.setdefault(sig, sanitize(message))
            error_timestamps.append(f"{match.group('date')} {match.group('time')}")
        if FATAL_RE.search(message):
            fatal_total += 1
            fatal_counts[signature(message)] += 1

        module_match = re.search(r"module '([^']+)' loaded from '.*?'(?:, SDK build ([0-9.]+))?", message)
        if module_match:
            name = module_match.group(1)
            modules.append(name)
            if module_match.group(2):
                sdk_build = module_match.group(2)
            if name.startswith("rexgpu-xenos-"):
                graphics_driver = name[len("rexgpu-xenos-") :]
        adapter = re.search(r"DXGI adapter: .*?\(vendor (0x[0-9A-Fa-f]+), device (0x[0-9A-Fa-f]+)\)", message)
        if adapter:
            gpu = {"vendor_id": adapter.group(1), "device_id": adapter.group(2)}
        apu_match = re.search(r"SDL wasapi device '.*?' plays (\d+ Hz, \d+ channels, \d+ sample frames per buffer)", message)
        if apu_match:
            apu = apu_match.group(1)
        patch_match = re.search(r"XEX patch applied successfully, base version (\S+), new version (\S+)", message)
        if patch_match:
            patch_base = patch_match.group(1)
            patch_new = patch_match.group(2)
        if "RedemptionRecomp: xstart hook entered" in message:
            hook_seen = True

    return {
        "line_count": len(lines),
        "warning_total": warning_total,
        "error_critical_total": error_total,
        "fatal_total": fatal_total,
        "modules": modules,
        "sdk_build": sdk_build,
        "graphics_driver": graphics_driver,
        "gpu_vendor_id": gpu["vendor_id"],
        "gpu_device_id": gpu["device_id"],
        "apu_output": apu,
        "title_patch": {
            "applied": patch_new is not None,
            "base_version": patch_base,
            "new_version": patch_new,
        },
        "startup_hook_seen": hook_seen,
        "warning_signatures": [
            {"count": count, "signature": sig, "example": warning_examples[sig][:240]}
            for sig, count in warning_counts.most_common(30)
        ],
        "error_signatures": [
            {"count": count, "signature": sig, "example": error_examples[sig][:240]}
            for sig, count in error_counts.most_common(20)
        ],
        "fatal_signatures": [
            {"count": count, "signature": sig[:240]} for sig, count in fatal_counts.most_common(20)
        ],
        "first_error_time": error_timestamps[0] if error_timestamps else None,
        "last_error_time": error_timestamps[-1] if error_timestamps else None,
    }


def load_smoke(path: Path | None) -> dict | None:
    if path is None:
        return None
    if not path.is_file():
        raise FileNotFoundError(f"Smoke summary not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    launch = data.get("launch", {})
    stages = []
    for stage in data.get("stages", []):
        stages.append(
            {
                "name": stage.get("name"),
                "label": stage.get("label"),
                "elapsed_s": stage.get("elapsed_s"),
                "process_alive": stage.get("process_alive"),
                "responding": stage.get("responding"),
                "working_set_mb": stage.get("working_set_mb"),
            }
        )
    failures = [sanitize(str(item)) for item in data.get("failure_reasons", [])]
    return {
        "mode": data.get("mode"),
        "run": data.get("run"),
        "result": data.get("result"),
        "duration_s": data.get("duration_s"),
        "manual_review_required": data.get("manual_review_required"),
        "startup_hook_seen": data.get("startup_hook_seen"),
        "game_root": launch.get("game_root"),
        "update_root": launch.get("update_root"),
        "failures": failures,
        "stages": stages,
    }


def build_report(log_path: Path, smoke_path: Path | None) -> dict:
    log = read_log(log_path)
    return {
        "schema": "redemptionrecomp-diagnostic-v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Host paths, user IDs, adapter names, emails, and IP addresses are removed.",
        "runtime": {
            "sdk_build": log["sdk_build"],
            "graphics_driver": log["graphics_driver"],
            "gpu_vendor_id": log["gpu_vendor_id"],
            "gpu_device_id": log["gpu_device_id"],
            "apu_output": log["apu_output"],
            "title_patch": log["title_patch"],
            "modules": log["modules"],
            "startup_hook_seen": log["startup_hook_seen"],
        },
        "log": {
            "source": "ReXGlue runtime log",
            "line_count": log["line_count"],
            "warning_total": log["warning_total"],
            "error_critical_total": log["error_critical_total"],
            "fatal_total": log["fatal_total"],
            "first_error_time": log["first_error_time"],
            "last_error_time": log["last_error_time"],
            "warning_signatures": log["warning_signatures"],
            "error_signatures": log["error_signatures"],
            "fatal_signatures": log["fatal_signatures"],
        },
        "smoke": load_smoke(smoke_path),
    }


def render_markdown(report: dict) -> str:
    runtime = report["runtime"]
    log = report["log"]
    lines = [
        "# RedemptionRecomp Diagnostic Report",
        "",
        f"Generated (UTC): {report['generated_utc']}",
        "",
        f"Note: {report['note']}",
        "",
        "## Runtime",
        "",
        f"- ReXGlue SDK build: {runtime['sdk_build']}",
        f"- Graphics driver: {runtime['graphics_driver']}",
        f"- GPU IDs: vendor {runtime['gpu_vendor_id']}, device {runtime['gpu_device_id']}",
        f"- Audio output: {runtime['apu_output']}",
        f"- Title patch: applied={runtime['title_patch']['applied']}, "
        f"base={runtime['title_patch']['base_version']}, new={runtime['title_patch']['new_version']}",
        f"- Project startup hook seen: {runtime['startup_hook_seen']}",
        f"- Modules: {', '.join(runtime['modules']) if runtime['modules'] else 'none found'}",
        "",
        "## Log Summary",
        "",
        f"- Lines: {log['line_count']}",
        f"- Warnings: {log['warning_total']}",
        f"- Error/critical lines: {log['error_critical_total']}",
        f"- Fatal guard matches: {log['fatal_total']}",
    ]
    if log["first_error_time"]:
        lines.append(f"- First error time: {log['first_error_time']}")
        lines.append(f"- Last error time: {log['last_error_time']}")
    lines += ["", "### Warning Signatures", ""]
    if log["warning_signatures"]:
        for item in log["warning_signatures"]:
            lines.append(f"- ({item['count']}x) {item['signature']}")
    else:
        lines.append("- None")
    lines += ["", "### Error and Fatal Signatures", ""]
    combined = log["error_signatures"] + log["fatal_signatures"]
    if combined:
        for item in combined:
            lines.append(f"- ({item['count']}x) {item['signature']}")
    else:
        lines.append("- None")

    smoke = report.get("smoke")
    if smoke:
        lines += [
            "",
            "## Smoke Test Summary",
            "",
            f"- Mode: {smoke['mode']} run {smoke['run']}",
            f"- Result reported by script: {smoke['result']} (screenshots need visual review)",
            f"- Duration: {smoke['duration_s']} s",
            f"- Game root: {smoke['game_root']}",
            f"- Update root: {smoke['update_root']}",
            f"- Startup hook seen: {smoke['startup_hook_seen']}",
        ]
        if smoke["failures"]:
            lines.append("- Failures:")
            for failure in smoke["failures"]:
                lines.append(f"  - {failure}")
        else:
            lines.append("- Failures: none")
        lines += ["", "### Stages", ""]
        for stage in smoke["stages"]:
            lines.append(
                f"- {stage['name']} ({stage['label']}): {stage['elapsed_s']} s, "
                f"alive={stage['process_alive']}, responding={stage['responding']}, "
                f"working set={stage['working_set_mb']} MB"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--log", type=Path, default=None, help="ReXGlue runtime log (default: newest Debug log)")
    parser.add_argument("--smoke", type=Path, default=None, help="optional smoke-test JSON summary")
    parser.add_argument("--out", type=Path, default=None, help="write report to this file instead of stdout")
    parser.add_argument("--json", action="store_true", help="write JSON instead of Markdown")
    args = parser.parse_args()

    try:
        log_path = args.log.resolve() if args.log else find_latest_log()
        if log_path is None or not log_path.is_file():
            raise FileNotFoundError("No ReXGlue runtime log found. Pass --log with a log file.")
        smoke_path = args.smoke.resolve() if args.smoke else None
        report = build_report(log_path, smoke_path)
        output = json.dumps(report, indent=2) + "\n" if args.json else render_markdown(report)
        if args.out:
            args.out.write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

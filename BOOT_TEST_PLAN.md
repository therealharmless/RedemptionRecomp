# RedemptionRecomp — First Boot Test Plan

> Historical plan from December 29, 2026. The boot test is complete. See `README.md`, `boot-test/RESULTS.md`, and `RELEASE_NOTES.md` for current build, run, and test information.

**Working project name:** RedemptionRecomp
**Date:** December 29, 2026

## Name

Use **RedemptionRecomp** as the working name.

- It tells players which game it is for.
- It follows the naming style of `UnleashedRecomp` and `gtav-recomp`.
- It is a valid ReXGlue project name: letters only.
- No GitHub repository uses this name (check made on December 29, 2026).

Other free names: **FrontierRecomp** (more original) and **RedDeadRecomp** (more literal).
The local folder stays `RDR1Recomp`.

## Goal

Answer one question: **can ReXGlue translate the Xbox 360 Red Dead Redemption executable and start it on this PC?**

This is a small test, not a playable port. Stop after the test and record what happened.
Time limit: about two focused sessions.

## Pass levels

| Level | Result | Meaning |
| :--- | :--- | :--- |
| 1 | Translation succeeds | ReXGlue turns the executable into C++ without unresolved errors. |
| 2 | Build succeeds | The generated code compiles and links into a Windows program. |
| 3 | Runtime starts | The program starts, maps the game, and writes useful log lines. |
| 4 | First frame | A window opens and shows at least a cleared color. This is a full pass. |

A title screen or logo is a bonus, not a requirement.

## Rules

- Use only your own legally obtained disc and files.
- Keep the disc dump, game files, translated C++, builds, shaders, and logs in `RDR1Recomp/private/` or `RDR1Recomp/boot-test/`. Never commit or share them.
- Do not use leaked source code.
- `gtav-recomp` is GPL-3.0-or-later. If we copy its code, our code must use the same license and keep its notices.
- `gtav-recomp` uses ReXGlue v0.10.0. Our test uses ReXGlue v0.16.1, so treat its files as examples, not drop-in code.

## Step 0 — Prepare the tools

Status from a Git Bash check on this PC:

- Found: CMake 4.5.1, Git 2.56.0, Python 3.14.11.
- Not on PATH: Ninja, Clang, `cl`. Check the Visual Studio Installer before installing anything.

Do this:

1. Install the ReXGlue Windows prerequisites from its Getting Started page: Ninja, Clang 22 or newer, and the Visual Studio 2026 C++ workload with the Windows SDK.
2. Download the ReXGlue v0.16.1 Windows package (`rexglue-sdk-0.16.1-win-amd64.zip`) from GitHub Releases, or build the SDK from source. Put it in `RDR1Recomp/tools/`.
3. Run `rexglue --help` from the SDK folder. Do not go on until this works.
4. Clone `andrewnakas/gtav-recomp` into `RDR1Recomp/reference/gtav-recomp` for reading only. Read its README, `build.cmd`, `codegen.cmd`, `NEXT_SESSION_PLAN.md`, and `docs/RELEASE_CLEANROOM.md`.

Done when: `rexglue --help` prints its commands.

## Step 1 — Prepare the game input

1. Dump your disc into `RDR1Recomp/private/disc/`. Keep the original dump unchanged.
2. Write these facts in `boot-test/INPUTS.md`: disc region, edition (original or Game of the Year), disc ID, file list, and SHA-256 hashes.
3. Make a working copy of the game files for the test. Use the base game executable first. Do not add a title update (official game patch) yet.
4. Use the extraction steps in the `gtav-recomp` docs only as a guide for handling the disc image. Do not copy GTA V paths or file names.

Done when: the working copy has a usable Xbox 360 executable (`default.xex`) for ReXGlue.

## Step 2 — Create the test project

From the repository root:

```text
rexglue init --project-name RedemptionRecomp --project-root boot-test
```

Then:

1. Put the working executable at `boot-test/assets/default.xex`, or change `[entrypoint].file_path` in `RedemptionRecomp_manifest.toml` to its path.
2. Set `[project].game_root` to the folder that holds the game files. Start with `assets`.
3. Add a `boot-test/.gitignore` that blocks `assets/`, `generated/`, `out/`, `logs/`, and game files.
4. Do not add hooks or change game logic yet.

Done when: `RedemptionRecomp_manifest.toml` points to the executable and `CMakeLists.txt` exists.

## Step 3 — Translation test

1. Run `rexglue codegen` inside `boot-test`. Save the output to `boot-test/logs/codegen.log`.
2. Record in `boot-test/RESULTS.md`:
   - number of functions found;
   - number of unimplemented instructions;
   - unresolved function or branch errors;
   - generated C++ size and run time.
3. If ReXGlue reports missing function starts, add only those addresses to `[entrypoint.functions]` in the manifest. Run again.
4. If it reports many different blockers or an unsupported instruction, stop. Record the first blocker. Do not patch game code yet.

Done when: codegen finishes with no errors, or the first real blocker is written down.

## Step 4 — Build test

1. Configure and build with ReXGlue's CMake preset:

```text
cmake --preset win-amd64
cmake --build out/build/win-amd64 -j 2
```

2. Save the full build log to `boot-test/logs/build.log`.
3. Fix only build blockers, such as a missing compiler flag or link stub. Do not add game behavior.

Done when: the build makes a Windows program, or the first build blocker is written down.

## Step 5 — First launch

Run from `boot-test`:

```text
out/build/win-amd64/Debug/RedemptionRecomp.exe --title.game_root=assets
```

Use a short run and capture the log. Check these milestones in order:

1. The executable loads and the runtime starts.
2. The game files are found and mounted.
3. The window opens or the first graphics command is sent.
4. A clear color or other first frame appears.

Save the log as `boot-test/logs/first-run.log`. If a frame appears, save a screenshot as evidence. Do not debug gameplay.

Done when: a pass level is reached or the first stopping error is recorded.

## Step 6 — Review

- **Go:** codegen and build pass, and the run reaches runtime start plus a first frame, or one clear fixable blocker. Next work: add the title update, startup hooks, and shader output.
- **Maybe:** codegen and build pass, but startup stops early. Allow one more short session only if the first blocker is concrete and small.
- **Stop:** codegen cannot handle the executable after manifest fixes, or startup fails with no clear path. Write the reason and stop.

Write the result in `boot-test/RESULTS.md` before any more work.

## Files we will make

```text
RDR1Recomp/
  BOOT_TEST_PLAN.md
  tools/                    ReXGlue SDK files
  reference/gtav-recomp/    read-only reference clone
  private/                  disc dump and game files (never shared)
  boot-test/                ReXGlue project, logs, INPUTS.md, RESULTS.md
```

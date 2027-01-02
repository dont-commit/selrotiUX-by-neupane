# Development

`distros.py` builds reviewed PRoot-Distro 5 argument lists. The terminal checks container identity again before spawning. Dashboard refresh reads local container names. Opening Linux distros requests the CLI list and session counts. Use a disposable container with a unique name for device checks. Changing HOME alone does not isolate containers under the Termux prefix.

`file_menu.py` owns selection, context actions and favourites. Test both long-press and the explicit selection button. Use the existing access checks and file operations for writes.

Run from the repository root with Python 3.11 or newer. No Android package is imported by host tests.

```powershell
python -m unittest discover -s tests -v
node --check selrotiux/web/gestures.js
python tools/package.py
```

Node is only needed for the optional host syntax check. The packager uses an explicit file list and fixed ZIP metadata. It outputs a source ZIP and SHA-256 checksum under dist. It excludes local environments, device captures, databases, SSH tools and Git metadata. Update the allowlist when adding source files. Building locally does not publish a release.

## Stable releases

Use a clean public checkout. Publisher tools need Git, GitHub CLI, Node.js and Python with `cryptography` and `detect-secrets`. Add the release notes to the top of CHANGELOG.md. Stage new files and update the package allowlist. Run `python tools/release.py X.Y.Z --wheel PATH` to prepare a stable release. The script scans tracked files, runs tests, builds the source, offline installer, signed manifest and update file, and pins the installer checksum.

Keep the publisher key private. On Windows the default is a current-user DPAPI protected file in the local application data folder under `selrotiUX-publisher`. An authorized publisher may instead supply the path to the matching raw 32-byte key using `SELROTI_SIGNING_KEY`. Keep a secure backup separate from this computer. The builder refuses a mismatched key.

Test on an isolated Termux profile and verify migration, rollback and failed updates. Commit the reviewed changes. Repeat the command with `--publish` to tag the reviewed commit, upload a draft, verify asset hashes, publish as latest and advance main. Use the same toolchain to reproduce the installer checksum.

## Offline distribution

Download the pinned wheel with `python -m pip download --no-deps --only-binary=:all: --require-hashes -r requirements.txt -d .venv`. Run `python tools/distribute.py --wheel PATH/termuxgui-0.1.6-py3-none-any.whl`. The default wheel directory is .venv. Use the unchanged [Termux:GUI Python binding](https://github.com/tareksander/termux-gui-python-bindings) wheel with its included MPL-2.0 license. The builder verifies the pinned digest and embeds the wheel and allowlisted ZIP into a Bash installer. Both artifacts have SHA-256 sidecars. Share the checksum through a trusted channel. Test with a disposable HOME and `--no-command` to avoid installing a command into the shared Termux prefix.

## Layout

- scheduler.py manages one persisted Termux:API registration per profile and runs approved steps without loading the GUI. schedule_ui.py owns review, schedule controls and history. tests/test_scheduler.py uses fake Android registration and temporary stores.

- automation.py validates command plans and stores routines and project pins. automation_ui.py owns their views. routine_exec.py runs the reviewed argument vectors in sequence on the existing terminal PTY. tests/test_automation.py covers command parsing, navigation, persistence, real cancellation and project controls.

- doctor.py runs local environment and project checks. doctor_ui.py owns the reports and review links. tests/test_doctor.py covers diagnostics, port collisions, privacy and navigation.

- git_tools.py validates local repositories, runs bounded Git commands and checks reviewed state. git_ui.py owns Git pages, permissions and review navigation. tests/test_git_live.py uses disposable repositories.
- static_site.py appends web/live.js only on opted-in static HTML requests. android.py owns the separate preview activity and foreground Watch loop. preview.py remains the script-free snapshot renderer.

- selrotiux/__main__.py opens private storage and reports startup failures.
- storage.py owns schema version 1, validated preferences and transactions.
- session.py owns available actions, state transitions and request validation.
- android.py adapts the official binding to the session. Keep event processing short.
- render.py holds English templates, with CSS, SVG and vanilla JS in web/. Extract strings into locale resources before adding another language.
- metrics.py reports live local availability and free storage on demand.
- imports.py stages and detects sources. engine.py owns the workspace and catalogue. runner.py and static_site.py run in separate interpreters.
- projects.py binds current-document actions to background tasks. preview.py builds bounded read-only documents.
- organize.py owns catalogue migration and layout operations. launcher.py renders the drawer, filters, icons and dashboard. dashboard.py samples enabled widgets. web/workspace.css styles those surfaces. tests/test_workspace.py covers migration and UI behaviour.
- tests/test_engine.py covers the host pipeline. tests/test_device.py opts in to actual network and process tests on Termux.
- advanced.py registers the Settings and Manage actions. system_tools.py owns package plans, add-on probes, release checks and leader metrics. transfer.py reads portable metadata and switches active versions. recovery.py copies and checks SQLite databases.
- tests/test_advanced.py uses disposable profiles. Device tests include a 132 MiB allocation to verify a 128 MiB stop rule. Run only when sufficient RAM is available. Package checks use APT simulation.
- tools/probe.py checks transport without app state. tests/test_foundation.py exercises Python and a mock Android adapter.

Use a private development directory on the phone. Copy only application files using SFTP to a verified device. Do not put credentials in repository files. For a disposable profile in the development directory, launch with `HOME="$PWD/qa" .venv/bin/python -m selrotiux`. Use a separate empty HOME for a new onboarding run. Review [TESTING.md](TESTING.md) before advancing milestones.

For a public release, rebuild the archive and installer, update the version and SHA-256 pin in install.sh, and publish both files and their checksums under the matching GitHub release tag. Review the exact release contents for secrets first.

## Performance and regression checks

Run `.venv/bin/python tools/benchmark.py --extended` in Termux to measure the bytes sent across four tabs, scan and sort 3,200 disposable files, and measure retained Python allocations after six folder visits. This measures the folder data held by Python. It excludes the Android WebView and other processes.

Run `python tools/benchmark.py` on the host or `.venv/bin/python tools/benchmark.py` on the phone. The benchmark creates two disposable libraries. It times the Python side of Home through URL encoding and reports the median of 11 renders after two warm-ups. Compare on the same device. WebView paint, permission prompts, SSH and cold start are outside the measurement.

The Phase 5 regression suite is in tests/test_polish.py. Keep fresh per-document navigation tokens, native fallbacks and the previous preference format in the test matrix. Inspect both orientations and restore the original rotation setting after testing.

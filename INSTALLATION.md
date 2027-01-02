# Installation

## Stable 0.35.0

Local Connect is optional and starts off. [Setup, permissions and removal](docs/local-connect-trust.md) cover Windows trust and browser controls. The offline installer needs no network once the prerequisites are present.

Before an upgrade or rollback, stop foreground and background sharing, stop running projects and save open work. From 0.34.1 use **Settings → System updates** or the quick-start installer. No profile conversion is required. Versions through 0.34.0 should use the installer to refresh the launcher. The installer preserves existing profile data and refuses to overwrite unrecognized launcher files.

Restoring an earlier app version keeps your project files, preferences and browser trust data. It cannot reverse file edits or commands. To remove browser trust permanently, revoke profiles and reset trust **before** rolling back, then remove the matching certificate in Windows. If the app fails to open, run `selrotiux --recovery`.

Install [Termux](https://github.com/termux/termux-app#installation) and [Termux:GUI](https://github.com/termux/termux-gui#readme) from the same signing source. For launcher shortcuts add [Termux:Widget](https://github.com/termux/termux-widget) from that source. Keep Android System WebView available. The installer does not install APKs or change Android permissions.

For the one-command installer see [Quick start](https://github.com/dont-commit/selrotiUX-by-neupane#quick-start). For manual installation, download the installer and its matching checksum from [Releases](https://github.com/dont-commit/selrotiUX-by-neupane/releases).

In Termux install the prerequisites once. This step requires network access. Use Python 3.11 or newer with SQLite and venv. Git and Node are optional for projects that use them.

```sh
pkg install python python-pip termux-am util-linux openssl-tool
```

Optional Linux management uses [PRoot-Distro](https://github.com/termux/proot-distro) 5. Install it in Termux with `pkg install proot-distro` or use Packages. Downloading new images requires space and network access.

Transfer the installer and its trusted checksum to the Termux home folder. Keep at least 128 MiB free. Close SelrotiUX and stop its projects before upgrading. Setup includes the pinned Python GUI binding and runs offline.

```sh
cd ~
sha256sum -c selrotiux-0.35.0-install.sh.sha256 &&
  bash selrotiux-0.35.0-install.sh
```

Check the target before confirming. Then launch with `selrotiux`. Use `selrotiux --open files`, `--open home` (Projects), `--open terminal`, `--open commands` or `--open dashboard`. Add `--no-js` for Basic mode. Open a running launcher through Recents.

## Updates and repair

### Upgrade once from an alpha or 0.34.0

Close the app, save files and stop running projects. Use the quick-start command or verified installer once. Setup preserves the install location and checks the previous receipt. Local edits and custom shortcuts are protected. An intact recognized pre-updater installation can appear in Version history. After restoring an alpha, run `selrotiux --rollback` to return to stable. A fresh install has no earlier copy.

### After the first stable install

Open **Settings → System updates**. Select **Check now**, review the release notes and choose **Download**. Choose **Install and restart** or **Install on next launch**. Close terminal sessions before restarting. Active projects and scheduled jobs can defer installation.

- Daily checks run on launch after the first screen opens. Failed checks retry on a later launch after an hour. No updater service runs when closed.
- Wi-Fi downloads use Termux:API to check for a connection. If that check is unavailable, download manually. A connected Wi-Fi network may be metered.
- Installation on launch is opt-in. You can skip a version, mute reminders or disable daily checks. The default is three previous copies. Choose one to five under Update preferences. Cleaning old copies does not delete your projects or database backups.
- Offline, transfer the signed `.sux` file from Releases and enter its absolute path in System updates. Use `selrotiux --update /absolute/path/to/file.sux` in Termux for the same check. The ZIP is for source review.

### If something goes wrong

Use **Version history → Restore** or open **SelrotiUX Recovery** from Termux:Widget. Save work before switching. The launcher checks compatibility against copies of local databases. It never automatically replaces your current data with older backups. After a failed first startup the supervisor can return to the last working version. Permission waits, external kills and normal exits do not trigger rollback. A hang or a crash after the first screen may need manual recovery.

| Termux command | Action |
| --- | --- |
| `selrotiux --update` | Check the stable release and confirm installation |
| `selrotiux --versions` | List the current version followed by saved copies |
| `selrotiux --rollback` | Restore the previous copy and restart |
| `selrotiux --rollback VERSION` | Restore a specific saved copy |
| `selrotiux --safe-mode` | Open Settings without JavaScript or background updates |
| `selrotiux --repair` | Rebuild active app files from the saved signed bundle |
| `selrotiux --recovery` | Open the recovery menu outside the app |

For a missing command or damaged supervisor, rerun the matching official installer. Installer flags include `--check` for preflight, `--repair` to rebuild the environment, `--no-command` and `--no-shortcuts`. Installation backups live under `~/.local/share/selrotiux/installation-backups/`. These contain sensitive records. Keep independent backups of project folders and your profile. Restoring app code cannot reverse changes made by project scripts or package managers.

## Optional scheduling

Install [Termux:API](https://github.com/termux/termux-api) from the same signing source as Termux and run `pkg install termux-api`. No separate boot script is needed. The [Termux scheduler](https://github.com/termux/termux-api-package/blob/master/scripts/termux-job-scheduler.in) must support persisted periodic jobs. Use **Command library → Schedules → Check scheduler** to verify registration. You can inspect Android jobs from Termux with `termux-job-scheduler --pending`. Do not cancel unrelated jobs. Avoid force-stopping Termux and Termux:API. Pause all schedules before manually moving or restoring an installation.

## Accessibility and optional JavaScript

Under Settings choose Large to increase launcher text by 25% and enlarge the bottom tab labels. Select Reduced to disable launcher motion. Automatic respects WebView's reduced-motion media query. Use filter buttons as an alternative to swiping. Large libraries use Previous and Next, with a search dialog that checks every page of the current filter.

Termux:GUI can prompt each time a new WebView requests JavaScript. To skip the request without changing global permissions, run `.venv/bin/python -m selrotiux --no-js`. Tap Search for a native dialog and Refresh for a dashboard sample. Live filtering, swipe shortcuts, automatic updates of dashboard readings and Rang's brightness slider need JavaScript.

## Import and run

1. Tap Import project or the plus beside the search field. Choose GitHub repository for a public HTTPS URL with optional branch, display name, entry and port. Use a root entry such as app.py, server.js or index.html. Leave it blank to detect automatically.
2. For a ZIP, choose the Android picker with the matching [Termux:API plugin](https://github.com/termux/termux-api) and `pkg install termux-api`. Select a file and enter a display name. Android may copy asynchronously. Use Refresh inbox if necessary. Alternatively copy the ZIP to `~/.local/share/selrotiux/workspace/inbox/` and refresh. Advanced allows entry and port overrides. No shared-storage grant is required.
3. Review the compatibility warning, source folder, manifests and commands. Choose Install only for trusted projects. Installation can take several minutes. A cancelled review leaves the original ZIP intact.
4. Tap a project to launch, or Manage to inspect settings, logs, port, trust, stop and restart. Plain Python scripts may finish immediately. Refresh status or logs to see the result. Use Browser for JavaScript, forms, external resources or server routes.
5. Use Stop before changing a port or uninstalling. Uninstall removes the registration and retains files. The source path is displayed in Manage. Close the UI with Back at Home. Projects attempt to continue until stopped or reclaimed by Android.

## First use

The launcher requests JavaScript for its local WebView on each start. Approve to use the live editor. The plugin may prompt on every new WebView even with its global switch selected. Settings shows the result of the JavaScript handshake. Pick a security mode and optionally add Rang. Tap the sample to explore palettes. Swipe the illustration, adjust brightness or reset. Switching palettes or leaving the tool resets brightness. The palette selection persists.

## Launcher and dashboard

Open the menu to the left of selrotiUX. Folders lets you add, rename or remove a folder. Manage → Move assigns an imported project to one folder or clears its folder. Removing the folder leaves all its projects intact. Reorder projects uses up and down arrows. Recent uses last-opened time, while All, Running and Favourites keep your chosen order. The Rang sample is built in and lives outside the imported catalogue.

My space → yellow sliders provides width, position and visibility controls. Select Off, 15, 30, 60 or 120 seconds for automatic refresh. With JavaScript declined, tap Refresh. Battery readings may be cached for up to one minute. Memory reports used RAM based on MemAvailable, and the storage widget reports the Termux home filesystem. Some devices restrict device-wide CPU counters. Launcher CPU is the average Python launcher CPU time per elapsed second, expressed as a fraction of one core.

## Troubleshooting

- If a project says Check status, open Manage to see the record path. Check for running jobs in Termux before touching the record. Preserve a copy for diagnosis. Once a valid record is available, tap Refresh status. Never guess a process ID or delete a live owner's files.
- For an incomplete ZIP, wait for the copy to finish or choose a fresh archive. A failed inspection keeps the original inbox file. If the workspace is busy, close any other launcher sessions and retry.

- Port conflict or no preview: stop the project, set the port to match the server and relaunch. Prefer apps reading PORT and binding only to 127.0.0.1. Check Logs for errors. Unsupported native dependencies, disabled npm hooks, missing build steps and hardcoded server ports require project-specific work.
- The embedded preview is a read-only snapshot with limited local CSS and image support. The plugin may reject plain HTTP. Refresh requests a new snapshot. Watch repeats the check while visible. Live web opens the browser with automatic reload on static sites. Browser opens the plain loopback URL.

- For a missing module, check `.venv/bin/python -m pip show termuxgui`. Reinstall the pinned dependency in that environment.
- On connection errors, check `command -v termux-am`, app signing sources and plugin availability. Try `.venv/bin/python tools/probe.py` in the foreground. A start can take several seconds. Android may restrict background starts. The plugin README describes its optional display-over-other-apps permission. No overlay is used by the UI.
- For a blank or closed view, check Android System WebView and reopen the launcher. Declining JavaScript should only disable enhanced controls.
- For save failures, check storage and close other launcher sessions. With the app closed, preserve a copy of the entire `~/.local/share/selrotiux` directory before any recovery. Unknown schemas and corrupt preferences are left in place.

## Runtime and add-on setup

Settings → Runtimes shows local APT versions. Refresh package lists contacts configured Termux mirrors after review. Stop projects before changing package versions. The launcher requires Python. Node.js LTS can be added on demand. Upgrading a Python minor version can require rebuilding the app venv and reinstalling project dependencies from source exports. Keep working copies before an upgrade.

Use Settings → Termux add-ons for installation status, troubleshooting and links. Install only add-ons you need from the same signing source as Termux. Android package visibility may hide an existing installation.

- [API](https://github.com/termux/termux-api) needs the companion APK and `pkg install termux-api`. Test `termux-battery-status` and use the Android document chooser for individual imports.
- [Boot](https://github.com/termux/termux-boot) needs an initial launch. Check autostart restrictions before testing your own startup scripts.
- [Float](https://github.com/termux/termux-float) uses the Android overlay permission. [Styling](https://github.com/termux/termux-styling) is available from the Termux long-press menu.
- [Tasker](https://github.com/termux/termux-tasker) requires a compatible automation host. Review the command permission before enabling it. [Widget](https://github.com/termux/termux-widget) uses your shortcuts directory.

## Exports and updates

Stop the project. Choose Manage → Updates and export → Save source ZIP. The default excludes Git metadata, known caches, .venv and node_modules. Optional dependency exports include regular files from node_modules and the managed Python environment, subject to ZIP size limits. Links are omitted from dependency copies. Import rebuilds dependencies. Keep another copy of anything important outside Termux before clearing app data.

For project updates, inspect a new ZIP in the inbox or check the original public GitHub branch. Local edits remain in the previous folder. Merge them manually if needed. Source history is available through Review rollback and Settings → Recovery. Restoring an archive separately breaks its active rollback link.

For launcher updates use [System updates](#updates-and-repair). Other repositories can supply read-only notes only.

## Recovery

Daily checkpoints and Settings → Recovery → Create checkpoint save preferences and the catalogue in `~/.local/share/selrotiux/checkpoints`. They do not include source files, environments or logs. Retain an independent backup of your profile. Restore an uninstalled project in Settings → Recovery when its original folder is present.

If the launcher reports database damage, stop projects and close all launcher sessions. From the app directory run

```sh
.venv/bin/python -m selrotiux --list-backups
.venv/bin/python -m selrotiux --restore CHECKPOINT
```

Replace CHECKPOINT with the listed ID. Type RESTORE only after reviewing the choice. Both databases are checked before switching. The old copies are kept in a before-restore directory under the profile. Review Strict mode and reapply any desired stop rules. Newer project folders can remain outside the restored catalogue. Preserve them for manual reimport. If there is no valid checkpoint, keep the workspace intact and rebuild from source ZIPs using a fresh profile.

## One-tap startup

Open **Settings → Workspace tools → Launch shortcuts** to add, repair or remove entries for My space, Files, Projects, Terminal sessions, Command library, Basic mode and Recovery. Add the Termux widget to Android Home and refresh it. Tap **tasks/SelrotiUX** to open My space. Use [Create Shortcuts](https://github.com/termux/termux-widget#dynamic-shortcuts) in Termux:Widget to refresh the app menu. Android controls pinning and how many entries appear. Basic mode skips the JavaScript request.

For the default pair only, run `.venv/bin/python tools/start-widget.py` inside the installation directory. Keep custom scripts under distinct names.

# Changelog

## 0.36.1 · New sel roti icon

- Look for the golden sel roti and terminal prompt on mint in the Android app menu, Termux:Widget launcher shortcut and Local Connect browser tabs.
- Custom shortcut icons stay in place. If Android still shows the old image, refresh Termux:Widget and recreate the pinned shortcut.

## 0.36.0 · Always Connected

- Find Local Connect in My space or under Settings → Workspace tools. Sharing stays off by default.
- Keep one trusted Full browser connected for up to eight hours while Android is locked. Hold for five seconds on the phone to start. Use the notification to stop sharing. Network changes and Android power management can end access early.
- Full control allows terminal commands, file changes and AI tasks without further phone prompts. Limited AI asks before each command in the browser. Unrestricted AI can run commands and incur costs without further approval or a monthly cap. Only use a private browser profile you trust.
- Pairing and trust changes stay on the phone. Stop sharing before updating or rolling back.

## 0.35.0 · Local Connect

- Pair Edge or Chrome with your phone over trusted private Wi-Fi. Sharing starts off. Choose statistics only, share one folder with reviewed edits, or approve a separate shell.
- Open the full workspace from a trusted browser with phone approval. Work with projects, packages, services, diagnostics, AI tools and schedules. Full access can change files and run commands as Termux.
- Reduce idle dashboard, terminal and hidden tab activity. Background viewing is optional, time limited and restricted to statistics.
- Keep one stable update channel. Stop sharing before updating or restoring. Read the Local Connect guide before trusting a certificate in Windows.

## 0.34.1 · Stable download fix

- Verify the signed header separately from the update payload and report exact download progress.
- If you installed 0.34.0, run the quick-start installer once to update the recovery launcher as well.

## 0.34.0 · Stable updates and recovery

- Check for signed stable releases in Settings → System updates.
- Download over Wi-Fi, install on the next launch or choose when to restart.
- Restore a saved stable version offline and recover from a failed startup.
- Open the Recovery shortcut to repair app files or launch in safe mode.

## 0.33.0a2 · Performance update

- Start loading the interface while Termux:GUI connects. Retry a refused launch request promptly.
- Reuse screen styles, reduce work during scrolling and wait for Android events during background jobs.
- Read filtered projects one page at a time. Build paths for visible files and rescan older folders on Back when the history cache fills.
- Add repeatable file and navigation benchmarks and regression tests for page restoration.

## 0.33.0a1 · First public alpha

- Add one-command installation, public setup guidance, the MIT license and third-party notices.

## 0.32.0a1 · AI access levels

- Keep Normal as the default. Limited requires a three-second hold and approval per command. Unrestricted uses a five-second hold with no further prompts, command count, shell timeout or monthly request cap. Both grants end with the task.

## 0.31.0a1 · Android refinement

- Add optional single-task Full access with a six-second hold, visible Stop action and command results.
- Fetch and search model IDs, keep manual entry and attach notes to in-progress AI questions.
- Add recoverable long-press project removal, folder deletion and sample hiding. Limit the unfiltered project query to the visible page.

## 0.30.0a1 · Native feel, passes 5 and 6

- Add tactile press states, direction-aware tab transitions and reduced motion. Delay full-screen loading for brief tasks in the active launcher.
- Give Projects an illustrated start screen. Update Files, Settings, My space, the drawer, resource views, project management and imports. Group tools and search Settings locally.
- Align the AI, terminal, Linux and package screens with the rest of the launcher.

## 0.29.0a1 · Live task progress

- After ten seconds, move the progress summary up and reveal recent terminal activity or task steps.
- Use Summon AI to inspect a fixed excerpt and ask a read-only question while the task runs.

## 0.28.0a1 · Native feel, pass 4

- Use dismissible sheets for file operations, sorting, destination selection, project actions, quick shortcuts, session switching and short confirmations. Adapt inputs to the keyboard and keep API keys in a protected Android dialog.
- Disable browser link dragging without losing file selection, shortcut holds or copying logs.
- Show dependency names and version changes in Setup help. Check a fix through the configured AI provider or review a compatible guest update locally. Batch Linux package lookups.

## 0.27.0a1 · Native feel, passes 2 and 3

- Switch between four labelled destinations and tap the current tab to return to its start. Contextual app bars keep actions within reach while scrolling.
- Hold a tab for shortcuts, swipe the bar to switch tabs, swipe left to close the menu and pull down to refresh My space or a folder. Settings includes a gesture guide.
- Close menus, search and selection before leaving a screen. Back on My space checks for live terminal sessions. Closing Find or dismissing a discard prompt keeps the unsaved editor text.
- Share typography, spacing, rounded icons, settings rows and touch controls across the launcher. Preserve Basic mode, large text, reduced motion and independent light and dark palettes.

## 0.26.0a1 · Native feel, pass 1

- Keep the launcher document mounted between screens when JavaScript is allowed. Update controls in place and send compact edits on repeated updates. Keep the terminal and rich file previews separate.
- Restore scroll positions, file selection, live project search and the editor position during a session. Files keeps its browsing context when visiting Files settings or the storage analyzer. Changing visibility rules discards stale listings.
- Avoid sorting the same directory again after each selection. Limit native tab styling calls to changed controls. Fall back to a full page if a screen update stalls.

## 0.25.0a1 · Setup tasks, memory and mini-apps

- Select up to six supported tools together, review one installation plan and verify the requested versions. Recheck a paused or interrupted task without repeating completed work.
- View the current step, elapsed time and recent activity on the shared progress screen. Package operations report download, unpacking and configuration activity when available.
- Save local preferences, attach a single note for one question and use named recipes across Termux and Linux destinations.
- Generate and save offline counters, checklists, editable charts, converters and flash cards.

## 0.24.0a1 · Assisted setup and troubleshooting

- Added guided installation for Termux and Linux containers with APT, with 20 local choices and optional AI matching.
- Added package simulation, separate list refresh, one-use approval, version verification, local error guidance and reviewed AI troubleshooting.
- Added temporary Android lookup for common Debian and Ubuntu mirrors.

## 0.23.0a1 · Controlled AI terminal checks

- Added 15 read-only Termux checks with command previews, privacy explanations and one-use approval.
- Results stay local until a separate sharing review. Regular chat stays in advice mode.

## 0.22.0a1 · Read-only AI assistance

- Phase 17 introduces optional provider setup, session-only keys, test messages, chat, follow-ups, request limits and token reporting.
- Phase 18 adds local device, project and Linux summaries plus contextual help from diagnostics, imports, logs, terminals and file details.
- Review outgoing content and remove summaries or earlier messages before sending. Replies cannot invoke tools.

## 0.21.0a1 · Linux project destinations

- Choose Termux or an installed PRoot-Distro 5 container in Inspect project and Review import. Rebuild the command plan for that environment and keep the choice across launches.
- Review optional APT runtime installation, check the target in Projects and search by distro name.
- Skip the loading page for fast jobs. Longer jobs use a small standalone progress indicator that respects reduced motion.

## 0.20.0a1 · Linux distros and Files

- Manage PRoot-Distro 5 containers with command review, interactive shells, backups, rename and typed removal confirmation.
- Resume a terminal from My space and see installed distros and active schedules alongside existing widgets.
- Select files by long-press or button, see the size and count, and use contextual actions, including favourites and path copying. Existing Files write gates and recycling still apply.

## 0.19.0a1 · Persistent schedules

- Added opt-in Android background scheduling for saved routines, with approximate intervals, daily, weekdays, weekly and one-time targets.
- Added review, pause, removal, registration checks, duplicate prevention, bounded execution and status history.

## 0.18.0a1 · Phase 16

- Added nine editable command templates, a private routine library, step-by-step PTY runs, delays, bounded repeats and cancellation.
- Added optional My space widgets for project controls and saved commands, a Files folder entry point and a Termux:Widget shortcut to the library.

## 0.17.0a1 · Phase 15

- Added a private offline Termux installer, update checks, backups, binding repair and a launcher command.
- Added managed widget shortcuts to My space, Files, Projects, Terminal sessions and Basic mode.
- Enabled direct interactive Bash runs from Files with a review step, optional arguments and a check for changes.

## 0.16.0a1 · Phase 14

- Added Environment doctor to the drawer and Settings with local runtime, package, storage, workspace, port and background checks.
- Added project diagnostics to Manage and Logs with error explanations, review links and a text summary.

## 0.15.0a1 · Phase 13

- Added project Git status, colored diffs, reviewed staging and local commits, history, initialization and local branches.
- Added Watch and Pause to the embedded preview and Live web for interactive browser preview with opt-in static site reload.

## 0.14.0a1 · Phase 12

- Added Storage analyzer to Files, the folder menu and the storage dashboard. Added category charts, folder breakdowns and large file inspection.
- Added Smart Cleaner with age filters, explicit selection, permission checks, review, recycling, batch recovery and a separate permanent deletion step.

## 0.13.0a1 · Phase 11

- Added Services to My space, the drawer and project management. Added monitored launches, live status, pause, resume, restart, stop, reviewed bulk stop and log access.
- Added per-launch stop timers and limited failure retries. Existing project memory and close rules apply. Interactive terminal sessions are excluded from bulk stop.

## 0.12.0a1 · Phase 10

- Added a searchable Termux package catalogue, update filters, protected removals and reviewed APT transactions.
- Added project dependency inspection, version pins, upgrades, removal, manifest sync and checks for Python and Node.js. Linked folders remain read-only in Dependencies.

## 0.11.0a1 · Phase 9

- Added PTY sessions, folder shells, interactive Python and Node launches, input controls, session switching, live output and an exit warning.

## 0.10.0a1 · Phase 8

- Added a code editor with staged saves, syntax highlighting and search, local viewers, linked folders with reviewed launches and a Termux:Widget startup helper.

## 0.9.0a1 · File operations and discovery

- Added five persistent visibility filters under Files → ⋮ and Settings → Files. Excluded trees are skipped during search.
- Added selection, folder creation, copy, move, rename, recycling, restore and confirmed permanent deletion.

## 0.8.0a1 · Files

- Added the Files tab, search, categories, grid and list browsing, text preview, two levels of write access and reviewed saves.
- Added single-file project import and one-time arguments for Python and direct Node launches.

## 0.7.0a1 · Playful Grid across the launcher

- Added illustrated appearance, text, motion and security controls, import sources and project organization tiles.
- Grouped launch and live server controls by project state. Updated review, logs, onboarding, workspace tools and recovery screens. Android dialogs and user projects retain their own appearance.

## 0.6.0a1 · Playful Grid

- Adopted design A for the live My space dashboard and project grid. Added battery, memory, storage, activity and CPU detail views. Kept native tabs, project tools and the JavaScript-free fallback.
- Catalogue version 5 gives storage and CPU full width when upgrading the original default layout. Custom widget arrangements retain their sizes and order.

## 0.5.0a1 · private stabilization build

- Limited Home to 24 imported projects per page, added search across pages and cached encoding of bundled CSS and JavaScript.
- Added large text, reduced motion, clearer control names, focus restoration and a compact landscape launcher. Preferences migrate to version 2.
- Isolated broken process records, added actionable import errors and moved the manual dashboard sample to a worker.
- Added the optional --no-js launch flag, a disposable benchmark, 13 regression tests and an updated installation guide.

## 0.4.0a1 · private workspace tools

- Added reviewed Termux package operations, six optional add-on checks, project command history and a separate GitHub Releases checker.
- Added per-project CPU and memory readings, opt-in stops, log sizing, clearing and export.
- Added portable source ZIPs, reviewed updates in a new folder, rollback, archived project recovery and verified SQLite checkpoints.
- Upgraded the catalogue to version 4. Existing projects keep running on close by default. Fixed CPU readings on Android by using the boot clock.

## 0.3.0a1 · private launcher and dashboard

- Added live search with a native fallback, favourites, recent and running filters, swipe navigation, a drawer, custom ordering, logical folders and eight icon choices including the default.
- Grouped project details and commands in Manage. Updated previews with a native project title, snapshot timestamp, themed controls and a live-browser option.
- Added seven configurable widgets and refresh intervals. Refreshes pause off-screen. System-wide CPU is restricted on some devices, so CPU measures the launcher process.
- Migrated catalogue metadata in a transaction and preserved existing order. Fixed stale WebView content on return from another Android activity.

## 0.2.0a1 · private project engine

- Added public GitHub branch cloning, private ZIP inbox, Android file selection, entry and port overrides, detection and command review.
- Added project catalogue, Python environments, local Node dependencies, Strict launch approval and per-project Standard trust.
- Added detached process owners, launch, stop, restart, last-opened timestamps, port checks, rotating logs, retained-file uninstall and dashboard counts.
- Verified plain HTTP blocking in Termux:GUI. Added read-only snapshots in a separate connection and a live external browser action.
- Fixed Android keyboard capitalization of the GitHub host, and a race between the Android picker returning and its ZIP copy.

## 0.1.0a1 · private foundation

- Added a standalone WebView transport probe and native launcher with Android Back and bottom tabs.
- Added onboarding, versioned preferences, Strict downgrade confirmation, grid/list selection and light, dark and system modes.
- Added runtime and storage checks plus Rang, a bundled landscape palette tool with JavaScript swipes, live brightness and reset.
- Fixed native bar sizing after device testing. Verified settings across restarts.
- Added Windows and Termux tests, a device checklist and a private source packager.

Known limitation: Termux:GUI 0.1.6 can prompt again on a fresh WebView. Project execution remains pending.

# Using selrotiUX

For phone and Windows browser access, see [Local Connect](docs/local-connect-trust.md). Start with statistics only. Stop sharing from Android when finished.

Search Settings for a tool or preference. Choose Reduced under Motion to keep pressed states without the movement. The launcher also respects Android's reduced-motion preference when the WebView reports it.

Quick tasks keep the current screen visible. After ten seconds, a running task shows a time-stamped terminal or task log under Earlier. Scroll back or tap Latest to follow new lines. With JavaScript enabled, **Summon AI** previews the last eight entries. Tap **Add context or paste an error** to include up to 1,000 characters. Leave the question blank to ask “Is this stuck?” The note stays attached to follow-ups in that task until cleared. **Update snippet** refreshes the excerpt. **Ask** sends the excerpt, note and question to your provider for advice. You can keep reading when the task finishes and tap **View result** when ready.

In **Projects**, hold a project and choose **Delete project** to remove it from the list. Stop running projects first. Restore removed projects through Recovery in Settings. Linked originals remain intact. Hold a folder to delete only the grouping. Hold Rang to hide the built-in sample.

## Getting around

Use the four tabs for My space, Projects, Files and Settings. Tap the current tab again to go to the top or return to the start of that section. Android Back closes the current layer first. From a top-level tab it returns to My space. Back there exits, with a warning if interactive sessions are still open.

With JavaScript enabled, swipe along the bottom bar to switch tabs. Hold a tab for shortcuts, such as Terminal or Import project. Pull down at the top of My space or an open folder to refresh it. Swipe left in the side menu to dismiss it. **Settings → ?** lists the gestures. In Basic mode, use the visible buttons instead.

## Keep your place

Hold a project for favourite, folder, icon and log actions. In Files, tap the current sort order to choose another. Swipe a sheet handle down, tap outside or press Back to cancel. API keys stay in a protected Android dialog.

With JavaScript allowed, switch tabs and return to the same folder or project list. Open a file, review edits and press Back to return to the editor at the same position. A live Projects search survives tab switches. Press Android Back with the keyboard closed to clear it. Selection stays active until cancelled or invalidated by a change such as new visibility settings.

These positions live in memory for the current session. Save important edits before exiting. Basic mode and a declined JavaScript prompt use full page loads. Opening the dedicated terminal or a rich preview can clear temporary web controls such as a live search. Existing Python navigation state and recorded vertical scroll positions remain available.

## Ask Selroti AI · optional

Open **My space → Selroti AI** or use the drawer. **This phone** and **Project** prepare a local summary you can read without an AI account. For advice from an AI model, open **Settings → AI settings**, choose a provider and confirm the model. Supported profiles include OpenAI, Anthropic, NVIDIA, Google Gemini, OpenRouter, Local AI and a custom HTTPS chat completions server. Model IDs are editable examples and availability depends on your account.

1. Choose **API key** and paste your own key into the hidden field. The app forgets it on exit. For a local model, run a compatible server separately on this phone and enter its exact model ID and loopback chat URL. No model is bundled.
2. **Test connection** shows a short test message. Only **Send test** contacts the provider. The monthly request limit starts at 100 across providers. Set it to zero to pause requests outside Unrestricted tasks. This counter includes failed attempts and tests. It cannot cap provider charges.
3. Tap **Ask a question** or choose a local summary. You can also ask from project management, logs, import review, doctor reports, the Linux distro page, file details or the terminal. The terminal helper classifies recognizable errors locally. File help uses only type and size.
4. Check the provider, question, summary and any earlier messages. Edit or remove details, then tap **Send question**. **New chat** clears the conversation. The last six exchanges stay in memory. Follow-ups can include up to three previous exchanges. Opening a new topic with a summary starts fresh when sent.

### Model selection

In AI settings, tap **Model ID** to type it or choose **Get models** to fetch a searchable list using your current provider and session key. One lookup counts as one request. Select a model, then test the connection. Providers may omit models, list models that cannot chat or disable lookup. Custom connections can save the chat URL first and choose a model afterwards.

### AI access

Open **Selroti AI → AI access** and choose one level for the next task. Normal is the default. Release a hold early to cancel. Full access requires WebView JavaScript and resets to Normal when the task ends.

| Level | Start | What happens |
| --- | --- | --- |
| Normal | No hold | Ask for advice or review a supported read-only terminal check. |
| Full access · Limited | Hold 3 seconds | Review each Bash command before tapping Approve once. Up to eight commands, five minutes each, and nine model requests within your monthly budget. |
| Full access · Unrestricted | Hold 5 seconds | No further prompts, command count or command timeout. The monthly request cap is bypassed even when set to zero. Usage still counts. Charges can grow until stopped. |

**Both full access levels allow arbitrary shell commands with Termux permissions.** A single approved command can run multiple programs, change or delete files, install software or send data over the network. Files locks and Strict mode do not restrict shell commands. Your provider receives the task and recent output, which may contain secrets.

Each command starts in Termux Home. Tap **Stop AI task** or leave the app to revoke access. A pending provider request can take time to finish. External provider constraints and Android process limits still apply. Changes and detached processes may persist. Chat shows the last 32 command results. Summon AI stays read-only.

### Setup tasks and recipes

Open **My space → Selroti AI → Setup tasks**. Describe a goal such as “Set up Python, virtual environments and Git”, pick tools yourself or open a starter recipe. Review the selection of up to six supported tools. **Save recipe** keeps a named copy that works without an AI account.

1. **Choose destination** checks Termux or a trusted Ubuntu or Debian container. The app checks installed tools and previews the missing packages together. You can approve a package list refresh separately.
2. Review the changes before installation. Keep SelrotiUX open. The progress screen shows what is happening now, elapsed time, and up to two earlier steps. Some tools report only the current operation. During checks you can **Pause before changes**. Once the package manager starts changing files, let it finish.
3. Open **Recent tasks** and choose **Recheck and continue** after an interruption. SelrotiUX checks the original destination again, skips verified installations and asks for fresh approval before any remaining changes. It cannot undo changes made by a failed package script.

### Memory

Save a short preference in **Selroti AI → Memory**, for example “Use short steps and explain unfamiliar words”. Tap **Attach one memory** during question review to include it for that request. You can read and remove the note before sending. Tap a saved note to edit or delete it. Avoid private information. Saved items may also be present in older backups.

### Mini-apps

Try **Selroti AI → Mini-apps → Study break** offline. To create your own with a provider, choose **Describe a mini-app** and try “Track my study sessions with a goal of four, a break checklist and an editable chart of minutes by subject”. Review the request, generate a preview and tap **Save mini-app** to keep it. Saved tools open offline and remember your changes. Use **Manage** to reset values or remove a tool.

Each design can combine up to five counters, checklists, charts, linear converters or flash card decks. Check any generated content or formula. The phone builds the controls itself. Generated designs cannot run commands or open websites.

### Terminal check

Ordinary questions use **Advice only**. Tap **Terminal check** in Selroti AI, or switch modes on the question review screen. Try “Which Python version do I have?” or “How much space is free?” Tap **Suggest a check** to ask your provider to pick one of 15 supported Termux checks.

Read the exact command and what it reveals. **Command details** shows the executable and working folder. **Allow once** runs just that check. **Don’t run** and Back discard it. Each check needs fresh approval even in Standard mode. The permission expires after two minutes.

**Review for AI** prepares a separate question with a removable result summary. Only **Send question** shares it. Process names and IDs are excluded. The latest result is available in chat until another question, a reset or exit.

Checks cover tool versions, CPU, memory, storage, uptime and visible processes. They run outside projects and Linux guests. Checks cannot change files or install packages.

### Install a tool

Open **Selroti AI → Install a tool**, a Linux distro or an import review. Pick a tool without an AI account or tap **Describe the problem** and review a question such as “I get ffmpeg: command not found”. AI can suggest one of 20 tools. It cannot provide commands or add packages to the list.

1. Pick Termux or a trusted Linux container with APT. A Linux check starts the container. Stop running projects before changing packages.
2. Review the version, new dependencies, risk and command. **Refresh lists once** is a separate action if the local lists are missing. For Linux lookup failures, optional **Android lookup** uses the phone to resolve five Ubuntu and Debian mirror names for the approved operation.
3. Tap **Install … once**. SelrotiUX rechecks the plan and asks the package manager to verify the installed version. An existing installation is left alone. The check confirms package status only.
4. For problems, read the local explanation, retry or review a short summary with **Troubleshoot with AI**. The provider does not receive raw package logs. Return to setup help to continue.

For dependency changes, compare the installed and proposed versions in Setup help. **Solve by AI** asks your provider to choose a strategy. In Standard mode this tap also approves the displayed Linux plan once when explicitly indicated. Strict mode always asks for separate installation approval. **Review updates without AI** uses the local package lists. Removing packages, downgrades and changes to installed Termux packages are excluded from automatic repair. A smaller plan that skips blocked tools always requires review.

Use the existing project tools for Python and Node dependencies. Arbitrary GitHub installers and builds from source are outside guided installation.

## Install a project in Linux

1. Go to **Projects → + → GitHub**. Choose **Install in** on the **Inspect project** dialog, enter the public repository URL and continue. Swipe the destination row to see more distros. Termux is the default.
2. Confirm the destination on **Review import**. You can also choose it here for ZIP imports and supported files added to Projects. Linked folders keep their original location.
3. Review the project commands. If a runtime appears missing, supported APT distros offer **Include runtime packages**. This optional step updates the package index and installs the displayed shared packages in that distro. Use the Linux terminal for other package managers or custom versions. Check DNS and connectivity inside the distro if downloads fail.
4. Approve installation. The Projects tile identifies the distro. Launch uses that distro automatically after review. A Python script uses a per-project venv. Node apps run with npm hooks disabled. Static sites use the bundled preview server with Linux Python 3.

Files live under `/opt/selrotiux/<project-id>/app` inside the distro. Look under **Manage → Files and commands** for the path. Dependency inventory is read only for these projects. Use the Linux terminal for changes. Uninstalling a project retains its files. Export source before removing or renaming a distro. A missing or replaced distro prevents launch and removing a distro deletes its project files. The launcher still uses Termux for project records, logs and source inspection.

## My space shortcuts

- **Terminals** shows active SelrotiUX sessions. Tap to resume a single active shell or choose from the session list. Back leaves a running shell open while the app stays alive.
- **Linux distros** opens the PRoot-Distro manager. Choose **Install distro** to enter a Docker Hub image such as `debian:stable-slim` and a new container name. Tap an installed distro to open a terminal, log in as another user, back it up, rename it or remove it. Review the command and keep the app open until it finishes. Type `exit` to end a shell.
- **Schedules** shows the active count and next target. Tap it to manage scheduled commands.

Use the yellow sliders to reorder, resize or hide these widgets. Linux management needs PRoot-Distro 5. Close that distro’s sessions before backup, rename or removal. Backups go to `~/Selroti Backups`. Removing a distro requires typing its name and permanently erases the container outside the Files recycle bin. Use trusted images only.

## Commands, routines and widgets

Open **My space → Command library**, run `selrotiux --open commands` or choose **Commands** in a Files folder to use that folder for new routines. Try **Runtime versions** to check Python, Git and Node in sequence. The templates are editable. Some require extra packages such as FFmpeg.

1. Choose a template or **New routine**. Enter one executable and its arguments per line, up to eight steps. Quote spaces. The launcher passes arguments directly, without shell expansion, pipes or redirection. For a script, use a line like `bash "my script.sh"`.
2. Choose the working folder. Select **Now** or a delay, up to ten runs, and the wait after each completed run. A failed step stops the whole routine. **Save to library** stores the steps, working folder and timer on this device. **Save a copy** keeps the original intact.
3. Choose **Review run**. Check the executable paths, folder and timing before **Run in terminal**. Only run trusted commands. Files write locks do not limit terminal programs. Use Ctrl+C to interrupt a wait or process. Back leaves the session available under Terminal. Keep SelrotiUX running. Exiting ends interactive sessions, and Android may suspend or stop them. Manual sessions do not restart after interruption.

Under **Command library → My space widgets**, pin up to six projects and six saved commands. Tap a pinned command to edit or review it. Use **Launch**, **Open**, **Logs** and **Stop** on project widgets. Open the project name to manage it. Project cards follow dashboard refresh settings. Without JavaScript, use Refresh. To add an Android Home entry to the library itself, use **Settings → Workspace tools → Launch shortcuts → Command library** and refresh Termux:Widget.

## Run when the launcher is closed

Save a command and open **Command library → Schedules**. Choose a routine, select an interval, daily, weekdays, weekly or once, then check the folder and exact commands under **Review schedule**. Tap **Enable schedule** only for trusted steps that can run unattended. An interval starts after the selected duration. For a weekly schedule the first date determines the weekday. New routines have no schedule.

Android wakes one shared dispatcher through Termux:API approximately every 15 minutes while schedules are active. The registration requests persistence across reboots. A target is the earliest due time. Android may defer delivery for battery, idle or background restrictions. Multiple missed intervals produce a single catch-up attempt. The worker claims an occurrence before launching it and does not replay interrupted work. Protect against partial writes in your own scripts.

Background commands receive no input. The saved delay, repeats and gaps apply within each occurrence, with a ten-minute total limit. A failed step stops that occurrence. Check **Run history** for times and exit status. Standard output and errors are discarded. Use Terminal first for interactive testing. Keep long-running servers in Services.

Pause a schedule before changing a saved command. Saving changes clears the paused schedule and requires a fresh review. Pause and Remove request cancellation of a current background run. They cannot undo completed work or control detached programs. **Check scheduler** verifies the Android registration and can restore it after an interruption. Removing the last active schedule unregisters only the SelrotiUX job.

## Run a shell file

Open **Files → your .sh or .bash file → Run in terminal**. Check the working directory and preview, enter optional arguments and confirm. Interact with prompts in the terminal. The script runs in Bash from its own directory without importing it or changing its permissions. Use Unix line endings and a regular, nonempty text file up to 4 MiB. Only run trusted code. Scripts have Termux permissions even when the Files editor is read-only.

## Environment doctor

Open **Menu → Environment doctor** or **Settings → Workspace tools**. Review Termux and runtime availability, the GUI binding, package health, database integrity, storage access, free space, configured ports, widget and add-on detection, and Android background status.

**Blocked** identifies failed prerequisites. **Review** flags suspected problems. Expand **Passed** or **Notes** to see successful checks, optional features and limitations. Actions open the relevant tools for review. Scanning does not change packages, permissions or project files.

Choose **Check project**, **Manage → Project diagnostics** or **Diagnose this project** in Logs. The report compares the saved launch command with current files and checks dependencies and process status. If Python cannot import a module, open Review dependencies and verify the package name before installing anything. Recheck after repairs. Last-run hints reflect historical output until the next run.

**Original log** shows recent unfiltered output. Keep it private. **View diagnostic summary** gives you selectable check names and results without project names, paths, commands, ports or log contents.

### Coverage

- Package checks use local data and an APT simulation. Mirror availability and vendor-specific battery restrictions need separate verification. Free space below 512 MiB triggers a warning.
- The environment report tests fixed ports of stopped projects among the first 100 projects. Individual reports also test automatic allocation or an active preview port. Availability can change after a check.
- Python syntax checks use the launcher’s Python and UTF-8 entry text. Dependency checks cover direct declarations and exact pins. Global Python packages for linked projects are outside the inventory.
- Static sites check up to 64 local image, script and stylesheet references in an entry file up to 256 KiB. Custom base URLs are skipped. Log hints use known patterns in the latest 12,000 bytes and can miss other causes.

## Git

In **Projects → Manage → Git**, inspect a repository at the root of a managed or linked project. Changes separates staged and unstaged edits. Tap a file for its diff or an untracked file preview. History shows the latest 25 local commits. Tap a commit to inspect its patch. GitHub imports start with shallow history.

Stop the project and review both Files write permissions to change Git metadata. These permissions are app-wide and reset at restart. In a project without Git, Set up Git creates a local main branch and local exclusions for .env, node_modules, .venv and common Python caches. No files are staged automatically.

Review and stage whole files one at a time. To undo staging, open the staged entry and choose Unstage file. Review commit uses the staged contents and asks for a summary, author name and email. The identity becomes part of Git history. Nothing is published. Branches can create or switch local branches after a clean commit. Switching can replace tracked files in the original linked folder and resets launch trust. Close other editors and Git tools first.

File staging supports regular files up to 8 MiB. Diffs show up to 500 lines and 32 KiB. Large repositories, custom Git settings, worktrees, links, conflicts and advanced operations may require Terminal. GitHub updates still use the existing separate-copy review flow. Use Terminal for signed commits and remote operations.

## Live web preview

Launch a web project. In the snapshot toolbar, **Watch** checks the rendered page about every two seconds while visible. **Pause** stops automatic checks. Snapshots stay script-free. Watch repeats GET requests, so use it only for pages that are safe to refresh.

Choose **Live web** in the toolbar or **Manage → Live preview** for interactive JavaScript and forms in your Android browser. Static sites opened this way reload after changes to the entry page and up to 23 directly referenced local stylesheets, scripts and images. Reloading discards unsaved page input. The regular Browser button opens the unmodified page. A restrictive site policy, browser settings or navigation away from the live URL can prevent automatic reload. Python and Node servers use their own reload support.

## Storage analyzer and Smart Cleaner

Open Files → Storage analyzer, My space → Free storage → Storage analyzer, or a folder’s ⋮ menu → Analyze this folder. Select a location to compare file sizes by category, drill into the 15 largest folder groups and inspect up to 40 large files. Scans include hidden and filtered entries. They read metadata only and skip links, special files and inaccessible entries. The volume figure covers the whole filesystem. The chart sums logical file sizes within the scan, so it can differ from disk allocation. Scans stop at 120,000 entries or roughly 15 seconds and skip subfolders beyond depth 64.

Smart Cleaner searches Termux Home for older .tmp and .temp files in tmp or temp folders, CPython bytecode with a matching source file, recognized pytest indexes, npm debug logs and pip version checks. Choose 7, 30 or 90 days since last modification. Nothing starts selected. The largest 500 suggestions are retained, with up to 100 per batch. Dependencies, linked projects, managed data, shared storage and Termux system files are excluded from cleanup.

Review the paths and close tools using those files. Use the shield to enable normal writes. Hidden caches require the second permission. Moving files to the recycle bin does not free space. From Cleanup results you can restore the batch or review it again for permanent deletion. Leaving this screen keeps the files in the bin for individual recovery. Existing bin items are not part of the batch.

## Services

Tap the blue pulse icon on My space or open Services in the drawer. Choose a project, or use Projects → Manage → Background service. The list includes ordinary background launches and terminal projects. Standalone shells stay in Terminal sessions. Services only manages SelrotiUX project process groups.

Choose Keep running or Stop for a normal app exit. This preference persists and also applies to ordinary launches. For a service launch, optionally choose a stop timer or one or three retries after failure. Review the command and approve. The timer and retry budget apply to this launch only. Retries use the original command after 2, 5 and 15 seconds, even if files change. Linked folders cannot retry. Restart uses the default command without one-time arguments. Use Run in terminal for input.

The Services screen shows uptime, remaining time, assigned port, worker PID, memory and average CPU since worker launch. Readings cover the main worker and exclude descendants. JavaScript updates visible readings every four seconds. Use Refresh without JavaScript. Pause retains memory and open ports and the timer keeps counting. Stop cancels retries. Bulk stop shows the selected background projects before acting and excludes interactive sessions.

Android can reclaim processes or suspend timers. Keep running is best effort. A lost supervisor cannot enforce timers, retries or memory limits. SelrotiUX can still identify and stop a surviving worker if its process record matches. No boot jobs, wake locks or Android battery settings are changed.

## Packages and dependencies

Open **Packages** from the drawer or Settings. Search the Termux catalogue by name or description. Tap Installed or Updates to filter. Reload reads local indexes. Refresh lists from mirrors asks for approval before using the network. Select one package to review an APT simulation. Keep Termux open while applying changes. Stop running projects first.

For a project, open **Projects → Manage → Dependencies**. Inspect installed packages, declarations and flags for missing names or different exact versions. Tap a package to install a version, upgrade to latest or remove it. Add package takes a single registry name and an optional exact version. Python uses the managed virtual environment and records pins in simple requirements.txt files. Node uses local npm with install scripts disabled. Sync manifest installs declared dependencies and may prune unlisted Node packages. Run check uses pip check or npm ls at depth zero. See project Logs for output.

Linked folders, complex Python requirements, pyproject-only projects, custom npm configuration, workspaces and alternative lockfiles stay read-only here. The inventory reads Python dist-info and top-level Node packages. Flags do not resolve ranges or nested dependencies. Review each command. A failed operation can leave partial changes. Project package changes reset launch trust.

## Interactive terminal

Tap the mint terminal icon on My space or choose Terminal from the drawer. In a Files folder choose Terminal here. Approve a new shell to work in that folder. The shell starts without user startup scripts. Use the up and down arrows for session history.

To answer Python input or Node readline prompts, open Projects → Manage → Run in terminal. Review the command, optionally set arguments for a direct script and approve. Ordinary Launch keeps its background behavior. Stop an existing background process before starting it interactively.

Type in Line mode and press Send or Enter. Tap Line to switch to Keys for immediate input. Ctrl and Alt affect the next key. Ctrl+C interrupts and Ctrl+D sends EOF. Use Back to switch among up to six sessions. Close ended sessions to free slots. Exiting the launcher ends interactive sessions, even with Keep running selected. Android can also terminate the app.

JavaScript enables live output and special keys. Without it use Send line and Refresh. The launcher retains up to 128 KiB of output in memory per terminal. It records project lifecycle events in Logs. Avoid secrets.

## Editor and viewers

Choose a UTF-8 file in Files and tap Open editor. Enable writes with the shield before opening it. JavaScript enables highlighting, line numbers, find, replace, go to line, undo, redo, indentation and switching between up to six recent files. Review stages the draft in memory. Save checks the file identity and modification state before replacement. Unsaved work can be lost if Android closes the app. The editor accepts up to 128 KiB, preserves a UTF-8 BOM and uses a single line-ending style per file.

Viewers support basic Markdown, JSON, CSV, PNG, JPEG, WebP, ZIP listings and read-only SQLite snapshots. Text previews are limited to 128 KiB, images to 1 MiB and ZIP or database files to 8 MiB. Tables are sampled. HTML opens as source. SQLite previews exclude pending WAL changes.

## Linked folders

From Files open a dedicated project directory and tap Link folder. Choose a root entry or leave blank to detect. Review the command and tap Link folder again. Launch reads the original files. Python uses the folder's .venv/bin/python when available or base Termux Python. Node uses installed dependencies. No installers run while linking. Run setup separately when needed. Re-link after moving a folder or changing launch configuration. Selecting Unlink keeps the original files. Never expose private files in a linked site.

## Files

Browse Home, Workspace, Android shared storage, Downloads and the Termux prefix. Tap the search icon for recursive filename search. Scans stop at 20,000 entries or 4,000 matches. Files → ⋮ and Settings → Files offer independent hidden, development, cache, temporary and metadata filters. Known artifacts have priority over the general hidden switch. Enable parent categories to browse nested files. Filters do not remove data.

Long-press a row with JavaScript enabled or tap **Select items** in either mode. Tap additional rows or choose **All**. The summary totals selected file bytes and counts folders separately without scanning their contents. **More** offers details, copying paths with Termux:API, and up to 64 favourites. For a single item it also offers opening, renaming and a terminal in the folder. Bash scripts have a run action. Filtered or missing favourites can be removed without exposing their paths.

Selection works in read-only mode. For changes, review write access and go back to repeat the action. Choose **Recycle** or use **Copy** or **Move**, browse to a folder and tap **Paste here**. Move works within a single filesystem. Folder operations include filtered contents. Copy skips no data silently and stops on links or conflicts. Batch actions stop at the first error and keep already completed items.

Recycle bin stores items under .selroti-recycle in Termux Home or on shared storage, with an index in the app profile. Shared files remain accessible to other apps with storage access. Restore requires the original parent folder and a free original name. No automatic purging. Permanent deletion requires separate confirmation.

Select a Python, JavaScript or HTML file up to 256 KiB and tap Add to Projects. Review and install the single private copy. Use ZIP import instead for sibling files and manifests. Launch with arguments accepts quoted words for Python and direct Node launches. Arguments apply once. Do not pass secrets.

The shield opens session permissions. Enable normal writes for text changes. The simple editor and new file dialog accept 16 KiB. Protected paths require the second permission and every save needs review. Restart to reset both.

## My space

Playful Grid opens after setup on subsequent launches. Tap Workspace or Projects for your library. The yellow sliders edit widget order, width and visibility. Battery, Memory, Free storage and Launcher CPU open detailed measurements. The CPU line needs at least two readings. The storage graphic divides used plus reserved space from available space on the Termux home volume. Rang is outside the imported project count.

## Organize and monitor

In Settings, select Large for bigger text or Reduced to disable launcher animations. Automatic follows the WebView motion preference.

Search by project name, type or folder. Home displays up to 24 imported projects per page. Larger result sets use a native search dialog across all pages in the current filter. Tap the star beside a project to add it to Favourites. Tap a filter or swipe across the projects to switch views. In Manage, choose Move to create or select a folder, or Project icon to change the artwork. Use the menu beside the wordmark for folder management and custom order.

Open My space → sliders to move, resize, hide or restore widgets and select a refresh interval. Automatic refresh and live filtering of a single page use JavaScript. The native search dialog and manual refresh work without it. Launcher CPU measures this Python process only. Battery needs the optional Termux:API connection.

## Workspace tools

In **Settings**, open Runtimes to review Termux packages, Termux add-ons to check integrations, or Recovery to create a local checkpoint. System updates checks signed stable releases, lets you restart now or later and restores earlier versions offline. See [updates and repair](INSTALLATION.md#updates-and-repair). Command history records project and runtime commands.

Under **Manage → Resources and dependencies**, inspect the main process and choose what happens when the launcher closes. Memory limits are optional and take effect on the next launch. **Updates and export** saves a ZIP in the private inbox. Select an inbox ZIP or check a Git branch to review a replacement. Switching retains the previous folder and resets trust. Use Review rollback to return to it.

See [Recovery instructions](INSTALLATION.md#recovery) before restoring a database. Checkpoints cover metadata. Export your project files separately.

Projects share Termux permissions. Review sources before use. A Python venv separates dependencies only. Android may stop background jobs. Uninstall retains project files. Private Git authentication, general build pipelines and complete Android compatibility remain outside this alpha.

- [Installation and troubleshooting](INSTALLATION.md)
- [Architecture and sources](ARCHITECTURE.md)
- [Development](DEVELOPMENT.md) and [verification](TESTING.md)
- [Security](SECURITY.md), [roadmap](ROADMAP.md) and [changelog](CHANGELOG.md)

# selrotiUX · architecture

## Rendering and navigation · 0.35.0

Projects reads a count and one page in the same SQLite snapshot for All, Favourites, Recent and folder views. Text search and Running still evaluate the full candidate list. Long presses route through the current frame to explicit confirmations.

The launcher prepares static assets while connecting to Termux:GUI. Each live WebView reuses bundled styles until its document resets. The Android event loop waits on the binding's event socket when available and falls back to polling on other bindings.

Files shares parent paths across entries and builds full paths for visible rows and selected items. The folder history keeps up to 4,096 cached rows in addition to the active folder. Back rescans older folders and clamps the restored page if files have disappeared.

Full access is isolated from normal chat. The launcher and Python check a continuous foreground hold against the current frame. A one-use task runs on the job worker with its own database connection for the shared request budget. The worker accepts a single JSON command or answer per turn. Stop, pause and destruction signal a cancellation event. Limited access uses a three-second hold and a one-use command approval on the busy page. Unrestricted access uses a five-second hold. Its request loop keeps the original task and a rolling context, records usage without enforcing the cap and has no shell timeout. No authorization survives this task. Model discovery uses bounded same-origin GET requests. Summon AI accepts an optional note with its existing single-use question token.

The persistent launcher owns one motion controller. Cancel press feedback on drag, cancellation, visibility changes and navigation. Motion is optional. For an acknowledged foreground launcher, show a text-only task hint after 160 ms, then the existing progress view after 950 ms if still pending. Basic mode and unacknowledged frames use the original delayed progress view. The task state and ten-second terminal timer share the actual start time.

Short decisions use Python-rendered bottom sheets. The launcher can retain an inert backdrop for the duration of the sheet. A supported WebView announces input support for the current frame. Inputs travel through a one-use local route with bounded chunks and field validation. Native prompts remain available when JavaScript is unavailable and for secrets. Browser dragging is disabled independently of custom long presses.

The four destinations in navigation.py share an in-document bar. Standard tab and app-bar links work with scripting disabled. Each shortcut uses a registered callback that opens an existing view. Confirmation screens, the editor, dedicated terminal and file selection have their own controls. Selecting the current destination clears its nested browsing state and requests a one-time reset of that screen’s position. App-bar Up and Android Back share Session.back. The active frame can report an open shortcut menu or file selection menu using its token. This only changes which layer Back dismisses. Android still owns the keyboard and its edge gestures.

The Python session owns navigation, trusted action callbacks and permissions. render builds a Frame for every update. The first document loads the shared CSS and scripts under a nonce. After an acknowledgement, Display sends changes through evaluatejs. A new screen replaces the main contents. Repeated renders of one browsing context update matching DOM nodes. After a baseline transfer, the sender can replace only the changed range of markup. Offsets count UTF-16 units and the route prefix rotates on each render. A frame requires its predecessor token. The last frame is resent as a standalone document after a 1.5 second acknowledgement timeout, without executing the operation again.

The launcher disposes listeners and timers before mounting the next screen. State is bounded to 48 entries with session-specific keys for folders, queries, filters, projects and offsets. An anchor row compensates for height changes during selection. Live search, horizontal positions and editor coordinates remain in the WebView. Numeric vertical offsets also survive transitions to dedicated documents. An approval screen starts at the top. A missing JavaScript handshake leaves full document navigation in place.

## Assisted installation

assisted_ui drives the catalogue, AI classification, destination picker, APT plan and recovery pages. assisted uses the existing Termux package runner, command history and container identity. A single-tool suggestion selects one catalogue key. Setup tasks accept one to six different known keys. The local runner maps them to unique destination packages, skips verified versions and simulates one transaction. Guest checks use isolated PRoot login. A fresh simulation must match the approval, and dpkg-query checks completion. Only fixed status summaries are eligible for sharing.

## Task recovery, memory and mini-apps

ai_library stores four kinds of record in the preferences database. Each list holds up to 30 items. Only the oldest completed task may be evicted automatically. Task state is recorded before checking or applying and on return to the UI thread. On restart, unfinished work requires an explicit recheck. The saved destination identity must still match. Recipes contain only the display name and catalogue keys. Notes are attached individually at review.

mini validates typed JSON, renders local components with the existing action registry and checks saved values before reopening a tool. Each change to a saved design updates its state locally. No additional WebView permissions or dependencies are required.

progress.Status belongs to a single worker. A context variable lets nested operations report short labels. The UI reads a locked snapshot and updates the busy document in place where possible. Basic mode refreshes the small document at a slower interval. The last 60 events are retained in memory. Output reassembles split lines and extracts recognized package and Git progress. Android loads activity.js and activity.css after ten seconds. WorkHelp binds a fixed excerpt to a single-use request and runs the provider on a separate worker. A pause request is checked at safe boundaries before a package write, never by interrupting an active package transaction.

## Terminal checks

The AI controller opts a single question into classification. The provider can select one ID from ai_tools.CHECKS. Normal chat and probes never enter this path. ai_ui binds a one-use permission to the pending proposal. The worker compares executable identity again, then runs a fixed argument vector with no shell evaluation or terminal input. A separate review controls result sharing.

## Local diagnostics

The worker queue runs environment and project checks on demand. Results stay in the session. The Doctor reuses the launch detector, dependency inventory, process validation and database checks. Summary text includes fixed check titles and outcomes only. Android background hints use the current user's Termux standby bucket and the [Android bucket constants](https://developer.android.com/reference/android/app/usage/UsageStatsManager#STANDBY_BUCKET_RESTRICTED). Unrecognized values remain numeric. Vendor-specific restrictions require manual review.

## Scope and environment

The launcher runs in Termux on Android and uses Termux:GUI with a local WebView. No root access is required.

## Decision record

- Use the [official Python binding](https://github.com/tareksander/termux-gui-python-bindings/tree/a2a3203bbb7b0b293e38c22a035da53ebc7747b4) linked from [Termux:GUI](https://github.com/termux/termux-gui#language-bindings). Pin termuxgui 0.1.6. The binding starts the plugin with termux-am and checks the peer UID on its Unix sockets.
- Follow the [activity lifecycle](https://github.com/termux/termux-gui/blob/0.1.6/Developing.md), [JSON protocol](https://github.com/termux/termux-gui/blob/0.1.6/Protocol.md), [tutorial](https://github.com/tareksander/termux-gui-python-bindings/blob/main/TUTORIAL.md) and [WebView example](https://github.com/tareksander/termux-gui-python-bindings/blob/main/tutorial/webview.py). One native activity owns one trusted WebView per connection. Use native Android Back and native controls alongside HTML.
- Selected blocked navigation after an Android round trip. Python sends percent-encoded packaged HTML via setdata. A tap on an application link raises webviewNavigation. Python validates the entire URL against current actions, performs one operation and sends fresh state. Never open the URL. The Android WebView bridge needs no network listener. A full render can reset scroll position, so reserve this path for low-frequency transitions.
- Optional vanilla JS can enhance the local page. The plugin can ask for JS approval synchronously. The [binding](https://github.com/tareksander/termux-gui-python-bindings/blob/main/src/termuxgui/webview.py) discards the protocol boolean. Verify execution with an actual handshake. evaluatejs is one-way. Console events lack origin identity and must never authorize operations. Do not assume postMessage or a native JS interface exists.
- Optional [Local Connect](docs/local-connect-trust.md) binds a separate TLS 1.3 listener to the verified private Wi-Fi address. The controller checks the host, origin, peer, browser grant, session, request size and action permissions. Full app uses a dedicated worker, database connection and Android renderer. Preview snapshots never share its execution context.
- The [0.1.6 JSON implementation](https://github.com/termux/termux-gui/blob/0.1.6/app/src/main/java/com/termux/gui/protocol/json/v0/Create.kt) emits WebView navigation with a URL alone. Keep untrusted projects out of the control connection, including frames. Future previews need independent connections or an external browser. See [Android bridge risks](https://developer.android.com/privacy-and-security/risks/insecure-webview-native-bridges).

## Boundaries

Keep the platform adapter in selrotiux/android.py, application state and validation in Python, persisted preferences in private SQLite with schema versions, and presentation in a renderer and local web assets. Test service logic on Windows without importing Android modules. A minimal standalone probe in tools proves the transport independently of app logic.

The session rotates a random action prefix per render. Templates generate only the actions available on that screen. A successful action invalidates stale links on redraw. A separate CSP nonce authorizes the packaged scripts. The launcher WebView fills the activity. Shared controls and responsive spacing live in components.css. Configuration changes resample system night mode.

## Phase 2 project engine

The workspace is under ~/.local/share/selrotiux/workspace. Source trees, runtimes, inbox and records have separate directories. The records directory contains a versioned SQLite catalogue and per-project JSON settings, process state and logs. Stable random IDs avoid filename collisions. Failed installs retain diagnostic files. Uninstall hides a record without destroying its files.

The review flow uses [shallow Git clones](https://git-scm.com/docs/git-clone) or validates [ZIP entries](https://docs.python.org/3/library/zipfile.html) before extraction. Root entry and port overrides are optional. Python venv setup and requirements.txt installation, [npm install or ci](https://docs.npmjs.com/cli/v11/commands/npm-install/) and launch plans are reviewed before execution. Long tasks run on one worker, with event checks only while busy. The adapter uses native dialogs for input. Android StorageGet can return before the file arrives, so the UI checks the copy on resume.

An independent Python process owns each launched process group. A file lock prevents duplicate owners and a short SQLite transaction serializes launches. State files record boot ID, PID, Linux start ticks and port. Stop checks the Linux user, process and session group identifiers and start identity before signalling. The owner drains combined output into two 512 KiB segments. Manage shows the most recent 12,000 bytes. A child that creates its own separate session can escape group termination. Android may kill any process. See [Termux restrictions](https://github.com/termux/termux-app#installation).

Some plugin configurations refuse HTTP loopback with ERR_CLEARTEXT_NOT_PERMITTED. The preview therefore uses a second independent GUI connection and a read-only, script-free snapshot limited to ten requests and 512 KiB of input. HTML, common local images, simple styles and plain text are supported. The browser button launches termux-open-url for full interactivity. The preview does not override cleartext policy or start a management listener.

Watch schedules one snapshot at a time on the worker pool. It compares the result before repainting and suspends periodic reads while the preview is in the background. Static Live web requests opt into a browser script via the selroti-live query. It compares ETags from HEAD requests for the page and local assets. The normal browser URL is unchanged.

Git runs explicit local commands against Library.source_root. Git pages use session-scoped numbered actions and the existing single-worker job queue. Git mutations require a stopped project, both Files write permissions and review. Public GitHub update comparisons continue to use the separate project replacement path.

## Phase 3 launcher and dashboard

Catalogue version 2 adds position, favourite, folder membership, dashboard layout, interval and a bounded activity table. Version 3 adds the icon key. Both run inside the catalogue opening transaction. The first migration preserves Phase 2 last-opened order, then subsequent launches leave custom positions unchanged. Groups use integer IDs and never become filesystem paths. The newest 80 management events are kept. The activity widget shows up to five events, and the Running view separately checks process identity.

The launcher renders only matching collection and filter routes. JavaScript filters those rows locally and adds swipe navigation. Without it, a native dialog sends search text to Python. Android Back can clear the filter, leave the drawer or return to the parent page. After Android stops and resumes an activity, the adapter repaints the current Python page with a fresh action prefix to prevent an older WebView document being restored.

The dashboard samples enabled widgets on entry. Timed refresh uses document visibility and the Android foreground state. Only one timed sample can be in flight, and old results are discarded after navigation. It updates text and progress elements without redrawing the page. Automatic Termux:API battery reads are cached for 60 seconds. With JavaScript declined, manual Refresh includes a battery reading. Available memory comes from /proc/meminfo. CPU uses the launcher's process time divided by elapsed time. Device-wide /proc/stat access can be denied by Android.

## Phase 4

Catalogue version 4 adds the previous version link, exit rule, RSS limit, rotation size and a rolling 200-command history. The UI shows the latest 40 commands. Updates always install into a new project ID and runtime directory. Approval creates a source ZIP before installation. One SQLite transaction archives the old ID and activates its replacement. Switching back retains the newer ID. Existing folders, Git working trees and environments stay in place.

The process owner uses Linux start ticks and the boot clock for per-leader metrics. With a limit enabled, it checks resident memory at two-second intervals and terminates its owned group when the leader crosses that threshold. The default uses a blocking wait. A normal launcher exit applies the optional close rule. Android can still interrupt cleanup.

Settings keeps package transactions, [GitHub Releases](https://docs.github.com/en/rest/releases/releases) and project sources separate. Package changes compare the reviewed APT simulation with a second simulation before execution. The stable supervisor runs outside version directories. Downloads use a fixed GitHub release path, signed metadata and a verified ZIP. The launcher atomically selects a prepared slot after probing disposable database copies. The scheduler resolves the same slot and skips unconfirmed first launches. Project data and the compatible Python environment are shared. Other release sources provide read-only notes. Daily and manual checkpoints use the SQLite backup API with integrity checks. Recovery runs offline before the GUI opens.

## Phase 5

The version 2 preferences transaction adds text size and motion to version 1 profiles. The offline recovery reader accepts earlier checkpoints. Regular and Automatic preserve prior defaults. Application text and tab labels scale together.

Home applies filters and the native query before slicing results. It registers actions for the displayed rows and reads their process files on demand. Running must check every matching candidate. Only immutable local CSS and JavaScript assets use the shared encoding cache. Render errors discard any partially registered callbacks before the recovery view is built.

The optional --no-js path omits the script and the WebView permission request. Search and dashboard refresh have non-script paths. Manual dashboard work runs through the existing single-worker queue and returns through the foreground adapter.

## Terminal sessions

The launcher holds each PTY master. A worker drains output into a bounded buffer even while the screen is hidden. The project runner passes a slave to a separate session leader via tty_exec.py, preserving the existing project lock, approval, memory rule and stop path. The offline console bundles @xterm/xterm 5.5.0 under the MIT license in selrotiux/web/xterm.LICENSE. No npm installation is needed on Android.

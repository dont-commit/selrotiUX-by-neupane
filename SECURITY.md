# Security boundaries

## Stable updates

The initial installer trusts this repository and checks the offline installer against a pinned SHA-256 digest. After setup, the launcher verifies Ed25519 signatures with the installed public key and OpenSSL. The manifest covers the product, version, data compatibility, GUI binding, archive length and SHA-256 digest. Keep the signing key outside the repository. A new trust anchor or incompatible data format requires a reviewed installer.

Daily checks contact GitHub after launch. Automatic downloads require a confirmed Wi-Fi connection and a newer signed release. Installation on launch is off by default. Disable checks under System updates to avoid automatic network requests. Third-party release sources cannot provide executable updates. Earlier alpha copies are local snapshots verified against their existing receipt. They predate signed updates.

Processes sharing the Termux account can modify the launcher and its trust store. Avoid untrusted scripts. Code rollback preserves current data and is separate from restoring a checkpoint. The recovery supervisor can only handle failures it observes before the first screen is prepared.

## Local Connect

Sharing is off by default. When started on the phone, Local Connect listens on the private Wi-Fi address on TCP 8742 and supports local name discovery over multicast DNS. It requires TLS 1.3. See [setup and removal](docs/local-connect-trust.md). Do not forward the port to the internet. Verify the public certificate fingerprint on both devices. Installing a trusted root affects your Windows account. Remove that exact certificate when you stop using it.

One-time viewing starts with statistics only. Folder sharing and terminal requests require an explicit choice on the phone. One-time access cannot open the full app. A trusted browser profile can reconnect during sharing. Protect the whole profile and remove lost devices on Android. Background viewing allows statistics only. Regular terminal and full app access require phone approval. Always Connected authorizes a single Full profile on its enrolled address for up to eight hours, including when Android is locked. The five-second phone hold authorizes subsequent desktop and terminal requests without further holds. The notification stop action, expiry, a changed grant or a changed Wi-Fi network ends the visit. Full app can change files and start jobs without a second phone confirmation. Ending a connection does not undo changes, recall viewed information or guarantee that background jobs stop. Revoke access and check running jobs if the computer is lost.

The browser has its own session. An AI key entered there passes over the encrypted connection to the phone. Browser extensions, password managers, screen capture and other software on that computer can expose data. Full control includes AI execution without further phone prompts. Limited mode accepts browser approval only for the current task and exact pending command. Unrestricted mode bypasses command approvals and the monthly cap. Regular foreground sessions offer an optional phone-only approval setting. Browser pairing and trust changes stay on Android. The full browser session itself can already run ordinary terminal commands independently of the AI controls. Use only a trusted personal profile.

## Optional AI

Only requests for AI suggestions or generation need a provider. On Android, API keys are entered in a separate native dialog with screenshot protection, kept in process memory and sent only as authentication to the selected endpoint. A keyboard, password manager or clipboard may separately handle pasted secrets. Decline Android password saving if you want session-only use. Never put secrets in model IDs, URLs or chat. Nonsecret connection preferences, request counters and reported token counts are stored in preferences SQLite and can be included in backups.

Check the destination and all selected text. Remote providers, including any downstream provider used by a router, may retain content and charge for requests. Redaction is best effort. Changing provider or server drops the current key and history. Only connect to servers you trust. Local mode connects over HTTP to a numeric loopback address. It cannot verify what the local process does with a request. Remote profiles require HTTPS. Requests do not follow redirects. Get models uses the same origin and authorization as chat and sends no conversation.

**Full access is high risk.** In the Android AI interface, Limited access needs a three-second hold and one fresh approval per command. Each approval binds to a single pending command through a random token. Unrestricted access requires a five-second hold for one task and skips all later command prompts, command counts, command timeouts and the monthly request cap, even if set to zero. Provider charges can accumulate until stopped. Both levels count usage. Model-selected commands run in Bash with Termux’s permissions, bypassing Files write locks and Strict mode prompts. Commands can install software, erase files, read credentials, send data to arbitrary destinations or tamper with the app itself. Malicious content read by the model can influence its decisions. The provider automatically receives the task and up to 1,800 characters of recent output per command. Redaction, command counts and time limits cannot contain arbitrary code. Only use this with trusted models, inputs and a backup. Stop ends further steps and attempts to kill the running command group. It cannot undo changes, recall data or reliably stop detached children. No grant is saved.

Diagnostics supply selected status labels and metadata. No automatic source, file, environment variable, raw terminal output or log upload. Treat model advice as untrusted.

Summon AI uses a separate read-only question for each submission. Ask sends the previewed snippet, optional error note and question subject to the existing request budget. Review package names and other details before sending. Activity includes recent task steps, recognized output fields and, in Full access, command previews. The task history and answers stay in memory. Replies in this panel have no permission to run commands.

Only Terminal check mode accepts a single supported ID. The local catalogue defines every argument and disclosure. Each proposal needs fresh foreground approval. Back and denial discard it. The app checks the tool identity again before execution and rejects expired proposals. Checks use a new process with standard input closed, a minimal environment, fixed working directory and bounded output. They cannot write into an existing terminal. Sharing requires separate review. Process details stay on the phone.

These checks assume trustworthy Termux packages. Other programs with Termux privileges could tamper with executables or libraries. This feature does not create an Android sandbox. Do not approve checks on an installation you suspect has been modified.

## Saved AI items

Task records include tool IDs, the destination and container identity, state, issue category and available versions. Recovery never stores permission to run a command. A recipe saves the tool selection only. Always review the fresh plan for the selected destination. No provider can supply a shell command through this process.

Notes, named recipes, task records, saved mini-app designs and their inputs are plain text in the private preferences database. Other code running as Termux can read these files. Removing a record leaves existing backups intact. Clearing the session or changing providers preserves the library. A manually attached note is visible at review and sent only with that request. The response may repeat information from the note. Keep passwords, keys and sensitive personal details out of all saved items. Secret detection is best effort.

Mini-app generation accepts only a bounded set of structured controls. Text is escaped. Generated content cannot load scripts, contact external services, read files or call the terminal. Check formulas and answers independently.

## Workspace and Linux

Setup help shares a bounded report of tool names and parsed dependency facts on explicit request. A reply selects a local strategy. A model cannot supply shell commands, package names, versions or flags. A simulated upgrade plan is eligible only in the selected Linux container, without removal, purge, held changes or downgrades. The displayed Standard mode one-tap action authorizes that plan for at most five minutes. It must still match a fresh simulation in the foreground. Strict mode, changed plans and partial solutions require a new review.

Guided setup uses a local package map and a user-selected destination. Running a guest package check starts that container. Only use trusted containers, packages and configured sources. Installation runs package scripts with access to that environment. PRoot does not provide a security boundary. A partial install can require manual repair. The app checks the package plan again before starting, but concurrent changes remain possible. Avoid other package operations until setup finishes.

List refresh and installation have separate one-use approvals. The optional Android lookup binds a temporary hosts file for that Linux package transaction, with localhost and resolved addresses for five fixed official mirror names. The existing hosts file is hidden for that command. APT authentication remains enabled. Command history stores the reviewed command, including the destination and a placeholder for the temporary file.

Linux project review reads staged files and checks runtime paths without starting Linux. Approval can execute package managers and build steps in the selected distro. Shared runtime installation requires a separate selection. Launch requires review even in Standard mode. SelrotiUX checks the container and root filesystem identity and rejects symlinks in the managed project path. Keep trusted backups outside the container. Installation failures can leave partial files in the distro or packages already installed.

PRoot-Distro actions operate under the Termux account independently of Files write permissions. Isolated mounts reduce host exposure. PRoot cannot safely contain untrusted programs. Review image publishers and commands. Keep backups private. Removing a container bypasses the recycle bin.

Favourites record absolute paths in the private preferences database. Filters affect display only. Copy path sends the selected paths to the Android clipboard.

Command plans are plain text in `~/.local/share/selrotiux/routines.sqlite3`. Do not store passwords, keys or tokens in steps or arguments. Other processes with Termux access may read this file or process arguments. Setup backs up this database. Profile exports and daily project checkpoints omit routines. Review the steps before enabling a schedule. A schedule grants ongoing execution with Termux permissions until paused, removed or completed. It can run with the launcher closed. Never restore an untrusted routine database. The folder identity and resolved executable paths are checked before launch. The contents of programs, scripts and their dependencies can still change between runs. A pinned command opens its editor and cannot start a process on its own.

Verify the entire installer against a trusted checksum before executing it. Embedded hashes can detect corruption but cannot authenticate the publisher.

Files → Run in terminal launches the reviewed path in Bash with Termux permissions. Read-only file browsing does not confine child processes. Preview text is limited to the first 16 KiB. Inspect the complete script and any files it loads. The launcher checks for changes before starting Bash, but other processes with access can still replace files during execution.

The control UI is packaged locally. The plugin has file access off by default. The adapter disables content URIs and navigation and never follows emitted URLs. One connection owns one trusted WebView. Every render rotates the unpredictable route prefix and registers the current actions again. Each full document has an independent CSP nonce. Exact, bounded, page-specific actions are accepted. Console signals acknowledge display updates, toggle presentation flags or report bounded scroll positions under opaque screen IDs. They cannot trigger a command, write a file or approve an operation. The Android interface needs no port. Project servers are independent processes. Local Connect runs a separate, optional HTTPS service.

Only locally generated screen markup is passed to the persistent renderer. The update is a JSON argument to a packaged function. A missing acknowledgement causes the current frame to be resent without repeating the action. The current screen and up to 48 navigation positions live in memory. Only the Projects search box retains typed search text in the launcher document. The display history excludes editor contents, native prompts, permission grants, action links and terminal input. Full preview and terminal documents have separate lifetimes.

Automatic JavaScript requests are for the trusted UI. The optional global plugin switch affects other requesting programs and can expose data to untrusted content. This app never sets it. In [0.1.6 configuration code](https://github.com/termux/termux-gui/blob/0.1.6/app/src/main/java/com/termux/gui/GUIConfigActivity.kt), the switch is not copied into the saved settings. A native prompt can still appear after the switch is selected. Do not rely on it for unattended startup.

Preferences live under the Termux home with a restrictive umask. Processes sharing the Termux UID can access files there. SQLite uses transactional updates and rejects stale snapshots. No storage grants, SSH credentials or access tokens belong in source, artifacts or diagnostic logs.

## Files permissions

The file manager starts read only. The first grant allows normal text writes. The second permits protected locations including the Termux prefix, hidden paths, launcher installation and Android folder. Managed data stays locked. The browser blocks symlinks and special files. Replacement checks file identity and timestamps before renaming a temporary file. Concurrent changes by other processes are still possible. Only standard permission bits are carried over. Review system edits carefully.

Both grants are also required for Git changes. Project imports, runtimes and launched programs operate with Termux permissions. Custom arguments are passed directly and omitted from launcher history. They can appear in process listings and output.

## Git and live preview

The local Git tools use fixed argument lists, explicit project roots, literal pathspecs and validated local configuration. They disable hooks, system and global configuration and transport protocols. Use trusted repositories. External changes can race a review. Git mutations recheck status and the index, and staging checks the file again. Commit creation uses the reviewed staged tree and a conditional reference update. No push, signature or hooks run. Exclusions cannot guarantee that a staged file contains no secrets.

Watch runs repeated snapshot reads in a separate GUI connection. For static sites, the opt-in live URL appends a small script to HTML responses in the browser only. It polls same-origin file metadata. Files on disk and normal HTTP responses keep their original contents. The project gets no control channel into the launcher.

## Diagnostics

Checks run on request. They read local metadata and recent logs, inspect package data and test local sockets. Syntax checks compile text with the isolated launcher interpreter without executing the result. No package sync, automatic repair or report upload occurs. Project output is untrusted. A matched log pattern suggests a possible cause only. Verify package identities before installing.

## Imports and execution

Launcher folders are catalogue entries. Reordering, changing an icon or ungrouping a project does not change executable paths or trust. The bundled search checks local text only. The dashboard sends a bounded refresh action on its own page, and the native adapter discards results from previous pages. It writes values via textContent. Battery access uses the optional local termux-battery-status command with a three-second timeout, without requesting storage permissions.

- Public HTTPS GitHub URLs only. Clone with no interactive login, no submodules, shallow history, isolated Git configuration and restricted protocols. Git size and link checks occur after clone. A large repository can consume disk before rejection.
- ZIP inspection rejects traversal, links, special files, encrypted members, reserved filenames, duplicate paths and embedded Git metadata. Limits are 6,000 entries and 128 MiB. Extract only inside a new generated private directory. Original archives remain in the inbox.
- Both modes require approval for dependency installation. Strict requires approval on every Python and Node launch or restart. Standard skips launch review only for a project given explicit trust. File changes can affect what trusted code does. Port changes reset trust. Static launch uses the packaged server.
- Process calls use argument arrays. npm run intentionally invokes reviewed package scripts, which are executable commands. npm install hooks are disabled. pip may execute build code. Never treat detection, a Python venv or npm isolation as a sandbox. Untrusted code could read or change any Termux file, including the launcher and its state. Logs can contain sensitive project output.
- The packaged static server binds to 127.0.0.1. It blocks links, hidden paths, directory indexes without an entry file, and non-loopback Host headers. Check your project root for other private files. Other local apps may access local servers. Third-party programs can ignore HOST and PORT or expose their own network services.
- Project previews use a separate connection with JavaScript off. The Python snapshot reader fetches only from the selected loopback port, follows no redirects and applies an HTML allowlist and restrictive CSP. Use the browser for live content, which can access the network.

## Phase 4 boundaries

- The optional release token comes from SELROTI_RELEASE_TOKEN. Use a short-lived, read-only credential scoped to the intended private repository. Project environments, package commands and Git clones exclude it. Projects share Termux privileges, so avoid running untrusted code with credentials present.
- Reviewed package changes affect all of Termux. Python removal is blocked. Node removal is blocked while a registered Node project depends on it or APT proposes additional removals. Check external uses yourself before approval. The add-on assistant never installs APKs.
- Source ZIPs include hidden files such as .env. Inspect them before opening the Android share sheet. Logs, command history and local checkpoints can contain sensitive data. No automatic upload occurs. Imports validate settings and reconstruct launch plans. Portable archives cannot grant trust or set automatic stop rules.
- Automatic stops are off by default. A memory rule applies to the main process and signals the owned process group. Android force-stop can prevent close handling. Metadata recovery resets trust and stop rules, retains the displaced files, and never deletes project directories.

## Phase 5 safeguards

The --no-js option avoids requesting JavaScript for that launcher session. It leaves Android and Termux:GUI permissions unchanged. A broken, oversized or linked process record blocks normal management operations for that project. Check the process in Termux before manual recovery. A failed render replaces the page and its available actions. Only immutable local assets use the encoding cache.

Use [private vulnerability reporting](https://github.com/dont-commit/selrotiUX-by-neupane/security/advisories/new) to report a security issue. Include minimal reproduction steps with synthetic data. Never publish credentials, unredacted logs or private device captures.

## Linked folders and editor

The launcher checks a linked directory's device and inode on launch and asks for approval every time. Files can still be changed externally. Trust the entire directory including its interpreter and packages. Shared storage can be modified by other apps. Linked code has normal Termux permissions.

The editor uses page-scoped navigation messages for bounded base64 draft fragments. They enter memory only. The separate review page offers explicit save actions with the original metadata and session write gate. The local WebView treats file text as escaped content. Avoid editing secrets where device diagnostics may record WebView navigation.

## Terminal

Shell commands and interactive projects run under the Termux UID with Termux filesystem and network permissions. File manager write locks do not limit them. Shell startup requires an explicit confirmation and Run in terminal requires approval even for trusted projects. Shell history is in memory by default. Input and output may be exposed through Android input methods, system diagnostics, process arguments or programs that record their own activity. Do not use the terminal for passwords or tokens.

Ordinary Android PTYs have no network endpoint. Approved Local Connect sessions can start their own shells. Only the console's current random route prefix accepts bounded input or dimensions. Program output goes to the terminal renderer as encoded bytes. It cannot select a project or launch a new session. Back keeps sessions open within this app process. Programs that intentionally detach may outlive their session.

## Package operations

Browsing reads local metadata. Termux installs, updates and removals require an APT simulation and another matching plan on approval. Protected packages and removals that would also remove other packages are blocked. Shared changes affect the entire Termux environment. Only use trusted mirrors.

Project operations recheck the manifest hashes and detected package versions under the project lock before starting pip or npm. Mutations clear project trust before execution. File manager locks do not restrict approved package commands. Python startup files, builds and dependencies may execute with all Termux permissions. npm install scripts are disabled. Unpinned downloads, transitive packages and simultaneous changes outside selrotiUX can affect the result. No rollback is guaranteed. Keep source backups and review the command history and logs.

## Services

Services controls registered projects only. State records distinguish the supervisor from its worker and use Linux process identity checks before signalling groups. Service review binds a start or restart to the displayed launch plan and prior process identity. Automatic retries are opt-in for one launch. They can run changed files without a new prompt. Only enable them for trusted, repeatable jobs. Linked folders require manual review on each launch. Process groups cannot guarantee cleanup of programs that deliberately detach. Termux processes share a UID and can modify each other's files.

## Smart Cleaner

The analyzer includes hidden and filtered metadata. Only file-level suggestions from recognized paths within Termux Home can enter the cleaner. The scanner never follows symlinks. A review is required before moving a batch to the existing private bin. Write permissions, age, file identity, timestamps, size, link count, linked project paths and classification are checked again during cleanup. The review cannot determine whether a program still needs an older file. Close active tools before proceeding.

Batch restoration and separately confirmed permanent removal target only the identifiers returned by this recycle operation. A changed file or restore conflict can leave a partial batch. Check the bin before retrying. Other programs running as Termux can still race filesystem operations or alter the index.

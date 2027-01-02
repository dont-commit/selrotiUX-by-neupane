# Local Connect · trusted browsers

This guide covers the source build on main. For stable 0.35.0, use the [0.35.0 setup guide](https://github.com/dont-commit/selrotiUX-by-neupane/blob/v0.35.0/docs/local-connect-trust.md).

Open the **Local Connect** widget in **My space**, or choose **Settings → Workspace tools → Local Connect** on Android. Edge or Chrome on the same trusted private Wi-Fi can show the phone's battery, memory, free storage and number of running projects. Folder sharing is optional and starts read-only. Each proposed edit in shared-folder mode needs separate Android approval. A trusted profile with Full permission can also request [the full app](#open-the-full-app), which allows changes without per-file phone review. The optional Terminal opens a separate full-access shell with its own phone approval. Do not grant it to a browser that should only view or edit files. No desktop app is required.

## First setup

1. Select **Create certificate**. This requires Python with TLS 1.3 and the OpenSSL command on Termux. Local Connect uses the private address of wlan0. If Android cannot confirm that interface, subnet and default network, keep sharing off. Guest Wi-Fi with client isolation, some VPNs and unusual subnet configurations may prevent access.
2. Tap **Save public certificate**. Allow Termux access to shared storage if needed. Copy only the public selrotiUX .cer file from Downloads by USB. Keep the phone's private server key private.
3. In Windows PowerShell run the following with the actual copied filename.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath ".\selrotiUX-example.cer"
```

4. Compare all 64 hexadecimal characters against the phone screen. Letter case does not matter. Stop if any digit differs. Never accept a certificate suggested by an unverified web page.
5. Only on a PC you administer, open the verified .cer file. Note its full unique subject and thumbprint. Choose **Install Certificate → Current User → Place all certificates in the following store → Trusted Root Certification Authorities**. Check the exact identity again before accepting. Skip this feature on managed PCs if enrollment is restricted.

**Trust applies to your whole Windows user account.** A trusted root has broad signing authority. Local Connect generates certificates for one server and discards the issuer key before you can export anything. The issuer private key is never saved to disk by the app. This assumes trusted Termux tools, scripts and operating systems. Other programs running as Termux could read the server key or interfere with generation. Avoid this feature on untrusted devices.

## Pair a browser

1. On Android choose **Pair a browser**. Keep the app in the foreground. Open the exact HTTPS address shown, including port 8742. Never continue past a browser warning.
2. Prefer the displayed `.local` address. Use the IP fallback only if the phone shows it. These are separate browser identities. On a personal computer, check **Trust this browser until revoked** for future visits. Leave it unchecked for one-time access. Enter the eight digits shown on your phone within two minutes. The phone limits attempts and allows one pending request. Check the second number on both screens. If you did not request access or the numbers differ, tap **Deny and stop**.
3. For one-time access choose **Allow viewer**. For persistent trust, compare the browser identifier too, then hold **Trust viewer** on the phone for five seconds. This requires JavaScript in the phone interface. Other tabs in the same browser profile share the grant. Visible tabs check for new data every five seconds. A separate browser requires a new session.
4. Use **Disconnect** in Windows or **Stop sharing** on Android. A closed browser tab alone does not sign out. An idle session ends after 15 minutes. Reconnecting during an active session keeps the original two-hour deadline. Android sleep counts toward these limits. Leaving the app, starting an app job or losing the verified network stops foreground sharing. Already viewed data cannot be recalled. An unreachable tab may display its last values until the next poll times out.

## Return without a pairing code

On the phone choose **Connect trusted browser**. Open the saved HTTPS address in the same browser profile within 15 minutes. A fresh signed challenge can establish a new session after you restart the browser or clear session cookies. Use **Reconnect trusted browser** if needed. An already connected session can still use its session cookie. Only one browser can be connected at a time.

Disconnecting clears the open full app and terminal tabs in that profile. A suspended tab may take time to update. Close your browser windows when leaving the computer.

Your browser saves a non-exportable Ed25519 signing key using Web Crypto and IndexedDB. The phone remembers the public key and the address you used. Anyone able to use that browser profile could reconnect. There is no Windows Hello check. Clearing the site's data, changing profiles, switching from IP to hostname or resetting the phone identity requires pairing again. Revoke the old entry if the browser is lost. **Disconnect** and **Stop sharing** end a session but keep trusted browsers enrolled.

Under **Trusted browsers** match the 16-character browser ID to the one on your computer. Each new trusted browser starts as **Viewer**. Changes end sharing. Choose **Connect trusted browser** again after a change.

| Permission | Available in the foreground |
| --- | --- |
| Viewer | Phone statistics and running project count |
| Workspace | Viewer plus a folder chosen on the phone and individually reviewed edits |
| Full | Workspace plus requests for a separate terminal or the full app. Each needs phone approval. |

**Allow viewer** limits a one-time browser to statistics. For a folder choose **Allow folder sharing** instead. For a shell choose **Allow folder and terminal requests**. Neither choice opens a file or starts a command. You still choose the folder or approve each shell on the phone. One-time access cannot open the full app. Trust management stays on Android. **Revoke browser** removes a specific key. Up to ten profiles can be enrolled. Activity lists the latest 20 of up to 100 local events with time, identifier and action. It does not capture terminal input or file contents.

### Always Connected

Use this mode only on your own computer. **Anyone using that browser profile gets full Termux control even when your phone is locked.** This includes changing files, installing packages, running arbitrary commands, scheduling jobs and starting unrestricted AI tasks. Charges and data sharing can continue without another phone prompt.

1. Install Termux:API and enable notifications. Pair a browser using **Trust this browser until revoked**. Stop sharing and open **Trusted browsers**. Check the ID and select **Change to Full**.
2. Choose **Always Connected** for that profile. Check the ID and address again. Hold the button for five seconds. This approves one visit of up to eight hours. The browser cannot start or extend this visit.
3. Open the displayed address in the selected profile. Choose **Open full app** or **Terminal**. You can lock the phone or switch Android apps. Keep selrotiUX running. Reopen the address to reconnect within the visit. The dashboard widget shows whether a browser is connected. Use Edit dashboard to move, resize or hide the widget.
4. **End full app** ends the desktop window. The authorized profile can still reconnect. Use **Stop sharing** on Android or the notification to end the visit. Use **Revoke this browser** to remove trust as well. Disconnecting through the browser dashboard ends the visit.

Always Connected has no 15-minute viewer idle limit. The full app still closes after 30 seconds without browser contact. Closing a browser or losing Wi-Fi can interrupt work. Save changes first. Changing networks, ending the Android app, certificate expiry, Android power management or version changes can end access early. It never starts automatically after reboot. A detached process can survive disconnection. The following foreground instructions describe regular sessions.

### Background viewing

Choose **Allow background viewing · 8 hours** to let trusted profiles reconnect to the dashboard after you close the app or lock the phone. Even Full browsers are limited to statistics. Pairing, folders, terminal access and the full app are unavailable in this mode. Enable Termux:API notifications first. Use **Stop sharing** in the ongoing notification or **Stop background sharing** inside Local Connect. A dropped network, a network change, Android process restrictions, certificate expiry or a reboot can end the session early. It never starts automatically at boot. After a temporary interruption the open browser retries for a limited time. Start sharing again on the phone if it has stopped.

## Share and edit one folder

1. For editing, open **Files → shield → Normal files → Allow for this session** on Android. Protected writes are unnecessary. Leave the normal lock on if you only want to browse.
2. Pair using **Allow folder sharing** or a trusted Workspace or Full grant. On the phone, tap **Choose folder**, navigate under Termux Home and select **Share this folder read only**. Choose a dedicated subfolder containing only material you intend to share. Local Connect uses an isolated home directory. It does not expose your regular Termux home.
3. In the browser open **Files**. Use the folder list, parent arrow and refresh controls. Supported UTF-8 text and source files are displayed as plain text up to 256 KiB. Hidden names, common credential filenames, links, special files and development artifacts are filtered. Visible files can still contain secrets. Opening a page never runs project code.
4. To allow edits, select **Allow edit requests** on the phone. Stop any tasks that watch this tree. Local Connect blocks known running linked projects and active scheduled folders, but cannot detect every outside watcher. Editing source can cause automatic execution outside Connect.
5. Edit a file and press **Ctrl+S** or **Request save**. This submits a proposal. Within two minutes select **Review changes** on your phone and check the destination and every removed and added line. The preview displays escaped characters, including line endings. Choose **Save this change** or **Decline**. You can also cancel a pending request from Windows.
6. If the file changes elsewhere, copy any draft you need before choosing **Reopen**. A conflict keeps the newer phone file intact. **Undo last save** on the phone restores the previous bytes only while this share remains active, before another save, and if the file is unchanged. The undo copy is held in memory. Keep separate backups.
7. Select **Return to read only** to disable edits, **Stop sharing folder** to return to just the dashboard or **Stop sharing** to disconnect completely. Revoking access clears browser content at the next successful status check or timeout. Browser drafts are temporary and can be lost on disconnect or reload.

Local Connect allows one outstanding request per session and existing regular files up to 128 KiB for edits. It preserves consistent LF or CRLF line endings. Mixed line endings are view-only. Changes too large for a full phone review must be split. The workspace interface cannot create, upload, rename, delete, download archives or run code.

## Open the full app

**Only grant this to your own computer.** This session can use the Termux account, read secrets, edit files, install software, start background services and schedule tasks. The phone does not ask again for each operation. The limited workspace's per-save approval applies only in workspace mode. Choose Viewer or Workspace if that is all the computer needs.

1. Pair with **Trust this browser until revoked**. Stop sharing, then choose **Trusted browsers** on the phone. Match the browser ID and set its permission to **Full**.
2. Choose **Connect trusted browser**. Open the saved address in the same profile. End any shared folder or separate terminal session first.
3. Choose **Open full app** on the dashboard, then **Request full access**. Compare the six digits on the two screens and check the requesting computer. Deny any unexpected request. For a match, hold **Allow full app** for five seconds within one minute.
4. Keep Local Connect visible on Android. The browser opens My space in a separate session using the phone's files, projects and saved settings. It has its own navigation, shells and session-only AI credentials. It does not resume an already open Android shell.
5. Choose **End full app** on either screen to return to viewer access. **Stop sharing** on Android ends the connection. Revoke the browser to remove persistent trust. The app session lasts up to 30 minutes and expires after 30 seconds without contact. A suspended browser tab may lose access. Check the phone before retrying interrupted work. Saved edits, installed software and background jobs can persist.

### Browser differences

- Use Projects to upload a ZIP of up to 128 MiB from the computer. Review the import before installing it. Canceling review can leave the uploaded ZIP in the phone's inbox.
- Project previews show isolated snapshots. Use **Watch** to refresh every three seconds while visible, **Pause** to stop refreshes or **Phone width** to check the narrow layout. Project scripts do not run inside the connected browser page.
- Pairing, trust management and launcher updates stay on Android. Full control includes browser AI approvals. These interface restrictions do not isolate a Termux shell.
- For long operations, the progress panel shows recent activity after ten seconds when available. **Summon AI** lets you review the excerpt and ask about it. Check for sensitive information before sending it to your provider.

### Desktop tools

Choose **Tools** or press **Ctrl+K** on a main screen. Type a tool name and press Enter to open the first match. Wide screens show the tool list alongside the current page. Finish a review, editor or selection before switching. The browser and phone use the same projects and saved data.

| Area | Where to start |
| --- | --- |
| Linux and packages | **Linux distros** manages containers. **Packages** lists Termux packages. **Dependencies** offers active Python and Node.js projects. |
| Processes | **Services** shows live processes, logs and stop controls. **Terminals** starts a separate shell. |
| Project tools | **Git**, **Web preview** and **Project diagnostics** open a project picker. **Environment doctor** checks the phone environment. |
| Storage | **Storage & cleaner** scans a chosen location. Review suggestions before recycling anything. **Recycle bin** handles restores. |
| Tool installation | **Installation help** checks the chosen Termux or Linux destination. Review the plan before making changes. **Tasks & recipes** can save and reuse tool lists. |
| Automation | **Command library** saves routines. **Schedules** manages jobs on the phone. Scheduled work may run after sharing ends. |
| Selroti AI | **AI settings** selects a provider and model. **Chat** opens a composer. Enter opens review, Shift+Enter adds a line. **Memory** stores notes for explicit attachment. Saved **Mini-apps** work offline. |

### AI requests and shared progress

Browser chat uses its own session key. Review the recipient and content before sending. Normal access does not grant an open shell. For a command task, choose **Chat → AI access**. Describe the task, review it and choose **Run limited task** or **Run unrestricted task**. Full control includes browser AI access. For regular foreground sharing you can instead choose **Require AI approval on phone** before granting access. That option requires a separate phone hold within 90 seconds of each task request.

- **Limited** requires a separate approval for each command. Under full control, select **Approve once** in the browser. Up to eight commands can run, each with a five-minute limit.
- **Unrestricted** runs after you select the task in the browser under full control. It skips command approvals, command timeouts and the monthly request cap. The provider can charge for repeated requests. Both levels can read or modify files and send recent output to the selected provider. Prefer Limited.
- The phone shows progress for jobs started by the browser. Stop an AI task from either screen. For other operations, pause is available only at supported safe points. Ending browser control cancels the AI grant. An in-flight request or detached process may continue. AI returns to Normal for the next task.

## Interactive terminal

**Full account access.** The shell starts in Termux Home but uses the Termux account. It can access files outside that home, read credentials, install packages and change the app. The Files locks and individual workspace save approvals do not apply. Only use a trusted computer and browser. A separate test home does not isolate the account.

1. Pair using **Allow folder and terminal requests** or a trusted Full grant and keep **Settings → Local Connect** visible on Android. The phone needs WebView JavaScript for the hold gesture. Stop any folder share first.
2. On the dashboard select **Terminal**. A separate browser tab opens. Select **Request terminal**. This does not open a shell until the phone approves.
3. Verify the computer address and request on your phone. Choose **Deny terminal** if unexpected. Otherwise hold **Allow terminal** continuously for five seconds. Requests expire after one minute.
4. The new Bash shell starts without user profiles. Type commands and answer prompts in the terminal. Use **Ctrl + C** to interrupt a foreground program. **Clear view** clears the displayed terminal buffer. It does not undo commands.
5. Select **Stop terminal** on either device, close the terminal tab or leave the Local Connect screen on the phone. Stop sharing or disconnect to revoke the browser session too. A shell lasts at most 15 minutes. Another shell always requires a new request and hold.

The browser never attaches to existing phone shells or replays keystrokes after a disconnect. Brief network failures can take several seconds to detect. High output or a slow connection may close the stream when its bounded buffers fill. Stopping cannot reverse changes or guarantee that detached processes stop.

## Removing trust and changing networks

- Open `certmgr.msc` in Windows. Look under **Trusted Root Certification Authorities → Certificates**. Compare the full subject and thumbprint with the saved public certificate. Remove only the matching entry. If uncertain, leave other entries alone.
- On Android choose **Stop sharing → Reset trust → Confirm reset**. Remove any previously exported .cer copies. Reset and uninstall cannot remove a Windows trust entry for you.
- On a new private Wi-Fi network start sharing again. The randomized hostname is stable for this certificate set. Local DNS discovery uses IPv4 multicast on UDP 5353 and may be blocked. The IP fallback only works at the original address.
- A phone with compatible OpenSSL pre-signs four overlapping 90-day certificates for one key. Each start selects the current certificate automatically for up to 357 days. Older tools may provide only 90 days. If a session crosses a certificate boundary, start it again. At the final date shown on the phone, remove the old Windows trust entry and repeat setup. If the phone is lost or compromised, remove that root from every enrolled PC immediately.

<img src="selrotiux/web/selroti.png" alt="Golden sel roti around a terminal prompt" width="104" height="104">

# selrotiUX-by-neupane

**A touch-friendly workspace for Termux on Android.** Import a project, edit a file, start a local server and see its output from the same screen. The launcher works offline. AI help is optional.

[Stable 0.36.1](https://github.com/dont-commit/selrotiUX-by-neupane/releases/tag/v0.36.1) · [User guide](GUIDE.md) · [Troubleshooting](INSTALLATION.md#troubleshooting) · [MIT license](LICENSE)

## Try it in your browser

[**Open the interactive demo**](https://dont-commit.github.io/selrotiux-demo/) · [Android](https://dont-commit.github.io/selrotiux-demo/?view=mobile) · [Windows](https://dont-commit.github.io/selrotiux-demo/?view=windows) · [Side by side](https://dont-commit.github.io/selrotiux-demo/?view=both)

Try launching a project, editing a file or drawing in Pixelpress. Both views share a sample workspace in your browser. Terminal commands, AI replies and device access are simulated. No installation or phone connection is required.

## Quick start

Install [Termux](https://github.com/termux/termux-app#installation) and [Termux:GUI](https://github.com/termux/termux-gui) from the **same signing source**. Open Termux once and let it finish setup. Keep Android System WebView enabled.

Run this command in Termux. For an update, close selrotiUX and stop its projects first.

```sh
pkg install -y curl && curl -fsSL https://raw.githubusercontent.com/dont-commit/selrotiUX-by-neupane/v0.36.1/install.sh | bash
```
Press Y if asked to close selrotiUX.

This runs the [setup script](install.sh) from GitHub. It installs missing Termux packages, checks the downloaded release against a pinned SHA-256 digest and asks before installing the launcher. Prefer to review the download yourself? Follow the [offline installation steps](INSTALLATION.md).

Type **`selrotiux`** to launch. Choose **Strict** on first use and try the built-in **Rang** palette editor. No account, API key or shared storage access is needed. Run `selrotiux --no-js` for Basic mode with fewer touch features.

## Use your phone from a Windows browser

Open **Local Connect** in **My space** or **Settings → Workspace tools** to reach Termux from Edge or Chrome over private Wi-Fi. Start with **Allow viewer** for battery, memory, storage and running project counts. Share one folder with reviewed edits, request a separate terminal or open the full workspace from a trusted browser.

**Always Connected** gives one trusted browser with Full access up to eight hours of control while the phone is locked, including terminal and AI access. Stop sharing from the phone notification.

Sharing is off by default. [Follow the setup and removal guide](docs/local-connect-trust.md) before adding a certificate to Windows. Verify the full fingerprint over USB. A terminal or full workspace can run commands and change files as Termux. Use a personal computer you trust and never forward the port to the internet.

## Updates and recovery

Stop any Local Connect background session before changing versions. Already on the public alpha or the first 0.34.0 build? Close the app, stop running projects and run the quick-start command once. After that, open **Settings → System updates**. There is one stable release channel. Checks run after launch at most once a day after a successful check. You can turn them off. Installation requires a tap unless you turn on automatic installation.

To go back, choose **Version history → Restore**. If the app cannot open, run `selrotiux --rollback` in Termux or open **SelrotiUX Recovery** in Termux:Widget. [More recovery options](INSTALLATION.md#updates-and-repair).

## What you can do

| Start here | Try this |
| --- | --- |
| My space | Check battery, memory, storage, running projects and terminal sessions. Rearrange the widgets you use most. |
| Projects | Import a public GitHub repo or ZIP, or link an existing folder. Run supported Python, Node.js and static web projects. Preview a local site and inspect its logs. |
| Files | Search and filter folders, edit code, review storage use and restore items from the recycle bin. Writes start disabled. |
| Terminal and tools | Use interactive shells, manage packages and Linux distributions, review Git changes and save routines. |
| Selroti AI | Ask about a selected error or a running task. Review the excerpt and add context before sending it to your chosen provider. |

Optional add-ons include [Termux:Widget](https://github.com/termux/termux-widget) for shortcuts and [Termux:API](https://github.com/termux/termux-api) for device readings, file picking and schedules. See [setup and requirements](INSTALLATION.md).

## AI access

**Normal** is the default. Full access lasts for one task. You can stop the task or leave the app to end access.

| Level | How it starts | What it allows |
| --- | --- | --- |
| Normal | No hold | Advice and individually reviewed read-only checks |
| Full access · Limited | Hold 3 seconds | Approve each shell command. Up to eight calls, five minutes each, within your monthly request cap |
| Full access · Unrestricted | Hold 5 seconds | Arbitrary shell commands with no more prompts, command count limit or command timeout. Bypasses the monthly request cap, even at zero |

## About this project

Maintained by [@dont-commit](https://github.com/dont-commit). See [all contributors](https://github.com/dont-commit/selrotiUX-by-neupane/graphs/contributors).

This project was built with AI, including the code, interface and documentation. You can use the core app without enabling AI features.

The original project code is available under the [MIT License](LICENSE). Thanks to the Termux community, Tarek Sander for the Termux:GUI Python bindings, and the xterm.js contributors for the terminal emulator. See [credits and third-party licenses](THIRD_PARTY.md).

[Development](DEVELOPMENT.md) · [Testing](TESTING.md) · [Architecture](ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md)

## Support

If selrotiUX saves you time, you can support development with a one-time donation.

[![Support selrotiUX with a one-time gift on Patreon](assets/support.svg)](https://www.patreon.com/cw/neupane/shop)

## Risks and limitations

- **Back up important files first.** Recovery checkpoints cover app records. They do not include every project file. Editing a linked folder changes the original.
- **Run only code you trust.** Projects, package scripts, scheduled commands and both full-access AI levels can use Termux permissions to read, change, upload or delete files. The Files write locks do not constrain shell commands.
- **Keep secrets out of AI requests.** Full access automatically sends recent command output to the provider. Redaction can miss credentials. Untrusted output can mislead a model. Unrestricted tasks can incur ongoing charges.
- **Stopping does not undo changes.** Detached processes may continue. Android may delay scheduled work or interrupt a running task. Check logs before retrying.
- **Preview carefully.** A local web server may expose project files. Check its network settings. Enable WebView JavaScript only for content you trust.

Read the [security notes](SECURITY.md) before enabling automation or full access. Keep keys, logs and personal paths out of public issue reports.

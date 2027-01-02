# Roadmap

| Phase | Status | Scope |
| --- | --- | --- |
| 0 | Verified on target | Environment inventory, binding and protocol research, architecture, offline round trip |
| 1 | Working alpha | Native activity and navigation, WebView, validated actions, preferences, setup, dashboard and Rang |
| 2 | Device-tested alpha | Public GitHub and ZIP import, inspection, review and install, lifecycle, logs, snapshot and browser previews |
| 3 | Device-tested alpha | Launcher, search, folders, favourites, order, drawer, project icons, management, previews and configurable widgets |
| 4 | Device-tested alpha | Runtime management, optional integrations, resource rules, backup and restore, separate application/runtime/project updates |
| 5 | Device-tested alpha | Accessibility, resilience, regression coverage, performance, release qualification |
| 6 | Device-tested alpha | Files, search, session write controls, single-file imports and launch arguments |
| 7 | Device-tested alpha | File operations, recycle bin and visibility filters |
| 8 | Device-tested alpha | Editor, viewers, linked project folders and widget startup |
| 9 | Device-tested alpha | Interactive terminal, script input and session management |
| 10 | Device-tested alpha | Termux package browser, APT reviews and per-project Python and Node.js dependency management |
| 11 | Device-tested alpha | Background services, lifecycle controls, process monitoring, stop timers and bounded retries |
| 12 | Device-tested alpha | Storage analyzer, folder and file rankings, reviewed Smart Cleaner batches with recycle, restore and permanent removal |
| 13 | Device-tested alpha | Local Git management, watched snapshots and interactive live web preview with static reload |
| 14 | Device-tested alpha · High | Environment doctor and project diagnostics |
| 15 | Device-tested alpha · Critical | Installer, shortcuts and distribution |
| 16 | Device-tested alpha · Medium | Automation, command library and widgets |
| 17 | Device-tested alpha | AI providers, session keys, request limits and chat |
| 18 | Device-tested alpha | Local device understanding and contextual assistance |
| 19 | Device-tested alpha | Single-use permissions, risk explanations and controlled Termux checks |
| 20 | Device-tested alpha | Assisted installation and troubleshooting |
| 21 | Device-tested alpha | Autonomous setup tasks, progress and recovery |
| 22 | Device-tested alpha | Persistent memory and reusable installation recipes |
| 23 | Device-tested alpha | AI-generated graphical mini-apps |
| 24 | Planned | Voice and natural-language automation |

Native feel pass 1 in 0.26.0a1 covers rendering, persistent screens and in-session state preservation.

Native feel passes 2 and 3 in 0.27.0a1 cover navigation, app bars, Android Back, gestures, typography, rounded icons, spacing and shared controls.

Native feel pass 4 in 0.28.0a1 covers bottom sheets, dialogs, keyboard input and contextual actions. Setup help also identifies dependency changes and supports checked repair plans.

Native feel passes 5 and 6 in 0.30.0a1 cover press feedback, tab transitions, adaptive loading, Settings search and screen layouts across the launcher and workspace tools.

Native feel pass 7 in 0.31.0a1 covers Android performance measurements, bounded project loading, long-press removal and AI interaction refinements.

Background scheduling extends Phase 16 in 0.19.0a1. Reboot and extended doze delivery still need long-duration testing.

0.20.0a1 adds PRoot-Distro management, terminal, Linux and schedule widgets, and contextual Files selection.

The 0.35.0 release adds [Local Connect](docs/local-connect-trust.md) for Windows browsers, with separate phone grants for viewing, shared folders, terminals and the full workspace.

The 0.34 series introduced signed updates, recovery and one release channel. The first public alpha included three levels of AI access and an installer with a pinned release checksum. Further testing should cover TalkBack, large system fonts, renderer recovery, package changes on disposable installations and overnight background use across Android vendors.

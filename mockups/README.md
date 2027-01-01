# Selroti UX design studies

Open index.html directly in a modern browser. No server, build, permissions or network access are needed. Compare all keeps the three screens synchronized. Choose A, B or C to isolate a design without losing the current section. The URL fragment supports direct navigation, for example #b/memory. Use Reset samples to undo interactions.

## Existing product

Python starts at selrotiux/__main__.py. android.py owns the Termux:GUI activity, WebView, prompts, previews and native navigation. session.py controls actions. render.py builds the document using web/style.css, web/workspace.css and web/gestures.js. launcher.py and organize.py manage Home, folders, ordering and widgets.

Project import, inspection, trust, launch, logs, previews and management are working primary flows in projects.py and engine.py. The dashboard reads running projects, launcher CPU, RAM, free space, runtimes and history. Termux:API can supply battery readings and Android file selection. Settings and advanced tools cover recovery, exports, runtime packages, resource rules and optional add-ons. The Rang palette editor is an intentional interactive sample. No existing network monitor was found. Embedded previews are read-only snapshots. Live pages open externally.

## Prototype boundaries

The studies explore Home, Workspace, Battery, Memory and Storage plus a project detail. All values are examples, including health, estimates, category breakdowns and activity. Search, filtering, favourites and project state work in memory across designs. No project code runs. No personal files, native commands, Android APIs or production settings are accessed. Reloading restores sample data. JavaScript is required here.

## Design system

base.css defines shared spacing, typography, touch targets, layout utilities and color roles. Coral identifies projects, amber power, violet RAM, green storage and blue runtime information. Icons use a 24-unit rounded stroke. Screens use a 12px spacing rhythm, 44px minimum button height, keyboard focus styles and no animation. shared.js holds sample data, controls and SVG helpers. A, B and C each have their own renderer and scoped stylesheet. compare.js and compare.css control the host. The production release allowlist excludes this directory.

A uses illustrated tiles, an asymmetric resource grid and project tiles. B uses an app shelf, grouped rows, a charging ring and a segmented memory arc. C uses dark readouts, alternating chart alignment, numbered projects and high contrast typography.

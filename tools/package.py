"""Create an allowlisted source distribution from a Windows or Termux checkout."""
from hashlib import sha256
from pathlib import Path
import runpy
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = runpy.run_path(str(ROOT / "selrotiux" / "__init__.py"))["__version__"]
FILES = (
    "selrotiux/web/selroti.png tests/test_connect_hardening.py tests/test_connect_integration.py docs/local-connect-trust.md "
    "selrotiux/connect/tools.py selrotiux/connect/desktop.py selrotiux/web/desktop.html selrotiux/web/desktop.css selrotiux/web/desktop.js tests/test_connect_desktop.py "
    "selrotiux/web/local-connect.css selrotiux/connect/always.py selrotiux/connect/core.py selrotiux/web/trust.js selrotiux/connect/trust.py selrotiux/connect/background.py selrotiux/connect/discovery.py tests/test_connect_trust.py "
    "selrotiux/connect/terminal.py tests/test_connect_terminal.py "
    "selrotiux/web/console.js selrotiux/web/console.css selrotiux/web/console.html "
    "selrotiux/connect/wsproto/__init__.py selrotiux/connect/wsproto/connection.py "
    "selrotiux/connect/wsproto/events.py selrotiux/connect/wsproto/extensions.py "
    "selrotiux/connect/wsproto/frame_protocol.py selrotiux/connect/wsproto/handshake.py "
    "selrotiux/connect/wsproto/typing.py selrotiux/connect/wsproto/utilities.py selrotiux/connect/wsproto/LICENSE.txt "
    "selrotiux/connect/workspace.py tests/test_connect_workspace.py selrotiux/web/remote.js selrotiux/web/remote.css "
    "selrotiux/connect/__init__.py selrotiux/connect/auth.py selrotiux/connect/h11/LICENSE.txt "
    "selrotiux/connect/h11/__init__.py selrotiux/connect/h11/_abnf.py selrotiux/connect/h11/_connection.py "
    "selrotiux/connect/h11/_events.py selrotiux/connect/h11/_headers.py selrotiux/connect/h11/_readers.py "
    "selrotiux/connect/h11/_receivebuffer.py selrotiux/connect/h11/_state.py selrotiux/connect/h11/_util.py "
    "selrotiux/connect/h11/_version.py selrotiux/connect/h11/_writers.py selrotiux/connect/identity.py "
    "selrotiux/connect/platform.py selrotiux/connect/server.py selrotiux/connect/views.py "
    "selrotiux/connect_ui.py selrotiux/web/connect.css selrotiux/web/connect.html "
    "selrotiux/web/connect.js tests/test_connect.py tests/test_connect_http.py "
    "tests/test_connect_identity.py tests/test_connect_lifecycle.py tests/test_connect_ui.py "
    "tools/boot.py selrotiux/updater.py selrotiux/update_ui.py selrotiux/web/updates.css selrotiux/release.pub tests/test_updates.py "
    "LICENSE THIRD_PARTY.md GUIDE.md assets/support.svg "
    "selrotiux/full_access.py tests/test_refinement.py "
    "selrotiux/web/motion.css selrotiux/web/motion.js selrotiux/web/surfaces.css tests/test_finish.py "
    "selrotiux/work_help.py selrotiux/web/activity.js selrotiux/web/activity.css tests/test_activity.py "
    "selrotiux/conflicts.py selrotiux/web/sheets.js selrotiux/web/sheets.css tests/test_pass4.py "
    "selrotiux/screens.py selrotiux/web/shell.js tests/test_screens.py "
    "selrotiux/navigation.py selrotiux/web/components.css selrotiux/web/navigation.js tests/test_navigation.py "
    "selrotiux/progress.py selrotiux/ai_library.py selrotiux/mini.py tests/test_tasks.py "
    "selrotiux/assisted.py selrotiux/assisted_ui.py tests/test_assisted.py "
    "selrotiux/ai_tools.py tests/test_ai_tools.py "
    "selrotiux/ai.py selrotiux/ai_ui.py selrotiux/ai_context.py selrotiux/web/ai.css tests/test_ai.py "
    "selrotiux/guest.py selrotiux/web/busy.css tests/test_guest.py selrotiux/distros.py tests/test_tools20.py "
    "selrotiux/scheduler.py selrotiux/schedule_ui.py tests/test_scheduler.py "
    "selrotiux/automation.py selrotiux/automation_ui.py selrotiux/routine_exec.py selrotiux/web/automation.css tests/test_automation.py "
    "selrotiux/shortcuts.py tools/distribute.py tools/install.py tests/test_setup.py "
    "selrotiux/doctor.py selrotiux/doctor_ui.py selrotiux/web/doctor.css tests/test_doctor.py "
    "selrotiux/git_tools.py selrotiux/git_ui.py selrotiux/web/git.css selrotiux/web/live.js tests/test_git_live.py "
    "selrotiux/analyzer.py selrotiux/storage_ui.py tests/test_analyzer.py "
    "selrotiux/services.py selrotiux/web/services.css tests/test_services.py "
    "selrotiux/packages.py selrotiux/dependencies.py tests/test_packages.py "
    "selrotiux/terminal.py selrotiux/tty_exec.py tests/test_terminal.py "
    "selrotiux/web/xterm.js selrotiux/web/xterm.css selrotiux/web/xterm.LICENSE "
    "selrotiux/web/terminal.js selrotiux/web/terminal.css "
    "selrotiux/studio.py selrotiux/web/studio.css selrotiux/web/studio.js tests/test_studio.py tools/start-widget.py "
    "selrotiux/file_ops.py selrotiux/file_menu.py selrotiux/visibility.py tests/test_phase7.py "
    "selrotiux/web/files.css "
    "selrotiux/files.py selrotiux/file_access.py tests/test_files.py "
    "selrotiux/playful.py tests/test_playful.py "
    "README.md ARCHITECTURE.md ROADMAP.md DEVELOPMENT.md INSTALLATION.md "
    "TESTING.md SECURITY.md CHANGELOG.md requirements.txt tools/probe.py tools/package.py "
    "tools/benchmark.py tests/test_polish.py "
    "tests/test_foundation.py selrotiux/__init__.py selrotiux/__main__.py "
    "tests/test_engine.py tests/test_device.py selrotiux/engine.py selrotiux/imports.py "
    "tests/test_advanced.py selrotiux/advanced.py selrotiux/system_tools.py selrotiux/transfer.py selrotiux/recovery.py "
    "tests/test_workspace.py selrotiux/launcher.py selrotiux/dashboard.py selrotiux/organize.py selrotiux/web/workspace.css "
    "selrotiux/runner.py selrotiux/static_site.py selrotiux/projects.py selrotiux/preview.py "
    "selrotiux/android.py selrotiux/gui_boot.py selrotiux/metrics.py selrotiux/render.py selrotiux/session.py "
    "selrotiux/storage.py selrotiux/web/gestures.js selrotiux/web/hills.svg selrotiux/web/style.css"
).split()


def main():
    name = f"selrotiux-{VERSION}"
    archive = ROOT / "dist" / f"{name}.zip"
    archive.parent.mkdir(exist_ok=True)
    with ZipFile(archive, "w") as output:
        for entry in FILES:
            item = ZipInfo(f"{name}/{entry}")
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            output.writestr(item, (ROOT / entry).read_bytes(), compress_type=ZIP_DEFLATED)
    digest = sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive, digest)


if __name__ == "__main__":
    main()

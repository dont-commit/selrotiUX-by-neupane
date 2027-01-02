"""Create an allowlisted source distribution from a Windows or Termux checkout."""
from hashlib import sha256
from pathlib import Path
import runpy
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = runpy.run_path(str(ROOT / "selrotiux" / "__init__.py"))["__version__"]
FILES = (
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

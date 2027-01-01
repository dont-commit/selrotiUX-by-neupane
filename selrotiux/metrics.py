"""Read inexpensive, local facts only when the dashboard is visible."""
import platform
from pathlib import Path
import shutil
import sqlite3
from importlib.metadata import version, PackageNotFoundError


def snapshot():
    try:
        free = f"{shutil.disk_usage(Path.home()).free / 2**30:.1f} GiB"
    except OSError:
        free = "Unavailable"
    return [("Free storage", free), *runtimes()]


def runtimes():
    try:
        binding = version("termuxgui")
    except PackageNotFoundError:
        binding = "Unavailable"
    return [
        ("Python", platform.python_version()),
        ("SQLite", sqlite3.sqlite_version),
        ("GUI binding", binding),
        ("Git", "Available" if shutil.which("git") else "Missing"),
        ("Node.js", "Available" if shutil.which("node") else "Optional"),
    ]

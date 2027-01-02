"""One visibility class per entry. Specific artifacts take priority over dotfiles."""
import os
import stat

FILTERS = {
    "hidden": ("Hidden files", "Dotfiles and hidden folders"),
    "dev": ("Development files", "Git, dependencies, environments and builds"),
    "cache": ("Cache files", "Python bytecode and tool caches"),
    "temp": ("Temporary files", "Temporary and partial downloads"),
    "system": ("System / metadata", "OS indexes and desktop metadata"),
}
CACHE = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache",
         ".parcel-cache", ".npm", ".turbo", ".gradle-cache", ".eslintcache", ".vite"}
DEV = {"node_modules", ".git", ".venv", "venv", ".tox", ".nox", ".next", ".nuxt",
       ".hg", ".svn", ".yarn", ".angular", ".parcel", ".dart_tool"}
BUILD = {"build", "dist", "target", "out", "coverage"}
MARKERS = ("package.json", "pyproject.toml", "setup.py", "Cargo.toml", "pom.xml",
           "build.gradle", "build.gradle.kts", "CMakeLists.txt", "tsconfig.json")
META = {".ds_store", "thumbs.db", "desktop.ini", ".directory", ".nomedia",
        ".spotlight-v100", ".trashes", "__macosx", "lost+found"}


def project(fd):
    for marker in MARKERS:
        try:
            if stat.S_ISREG(os.stat(marker, dir_fd=fd, follow_symlinks=False).st_mode):
                return True
        except OSError:
            continue
    return False


def classify(name, directory, fd=None, *, lower=None, is_project=None):
    if lower is None:
        lower = name.casefold()
    if lower in META or lower.startswith("._"):
        return "system"
    if name == ".git" or name == ".eslintcache":
        return "dev" if name == ".git" else "cache"
    if directory:
        if name in CACHE:
            return "cache"
        if name in DEV or name.endswith(".egg-info"):
            return "dev"
        if name in BUILD and (is_project if is_project is not None else fd is not None and project(fd)):
            return "dev"
    elif lower.endswith((".pyc", ".pyo")):
        return "cache"
    elif lower.endswith((".tmp", ".temp", ".crdownload")) or name.startswith("~$"):
        return "temp"
    if name.startswith("."):
        return "hidden"


def enabled(db):
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS file_visibility (kind TEXT PRIMARY KEY)")
    return frozenset(row[0] for row in db.execute("SELECT kind FROM file_visibility"))


def toggle(db, key):
    with db:
        if not db.execute("DELETE FROM file_visibility WHERE kind=?", (key,)).rowcount:
            db.execute("INSERT INTO file_visibility VALUES (?)", (key,))
    return enabled(db)

"""Install the standard SelrotiUX shortcut pair, keeping custom files intact."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from selrotiux.shortcuts import configure

if __name__ == "__main__":
    try:
        for path in configure():
            print(path)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))

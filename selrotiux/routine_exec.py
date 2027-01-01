"""Run a finite sequence in a single Termux PTY, with the terminal's process group."""
import json
import subprocess
import sys
import time


def run(commands, delay, count, gap):
    for index in range(count):
        wait = delay if index == 0 else gap
        if wait:
            print(f"Waiting {wait}s · Ctrl+C to cancel", flush=True)
            time.sleep(wait)
        for number, argv in enumerate(commands, 1):
            print(f"Run {index+1}/{count} · Step {number}/{len(commands)}", flush=True)
            try:
                code = subprocess.run(argv).returncode
            except OSError as exc:
                print(f"Could not start step {number}: {exc}", flush=True)
                return 1
            if code:
                print(f"Stopped at step {number} · exit {code}", flush=True)
                return code if code > 0 else 1
    print("Completed", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run(*json.loads(sys.argv[1])))
    except KeyboardInterrupt:
        print("Cancelled", flush=True)
        sys.exit(130)

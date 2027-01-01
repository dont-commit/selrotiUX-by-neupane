# Verification

Run the host suite with Python 3.11 or newer in the repository root.

```sh
python -m unittest discover -s tests -v
python tools/benchmark.py
```

Some checks require Android, Unix process control or a real terminal. To exercise these, use a disposable Termux setup with the GUI binding, Git, Python, Node.js and the optional tools under test. Run the suite from the installed directory.

```sh
cd ~/selrotiux
SELROTI_DEVICE_TEST=1 .venv/bin/python -m unittest discover -s tests -v
```

Device tests start processes, bind local ports, access package metadata and clone a public GitHub example. A temporary home alone does not isolate system packages or Linux containers. Do not use credentials or real projects in fixtures.

## Release checks

- Test a clean install and a second run with a disposable home. Run the offline installer with `--check` first. Use `--no-command --no-shortcuts` to leave live shortcuts alone. Test a changed checksum and confirm setup stops.
- Try onboarding, Android Back, long presses, tab switching, text size, reduced motion and Basic mode. Run a sample, review its logs and stop it.
- Exercise Files with writes disabled. Verify that a folder removal leaves its projects intact. Check project recovery, a linked original and the recycle bin.
- Use a controlled local provider for AI testing. Confirm that an early release sends nothing. Verify that Limited asks before each command and that Unrestricted runs ten harmless print commands after a five-second hold. Check Stop and the return to Normal.
- Let a job run past ten seconds. Review the excerpt, add a test error and verify the read-only help reply. Keep private content out of reports.
- Test interrupted jobs, insufficient storage and a denied JavaScript request. Record any skipped cases and avoid publishing device identifiers or raw diagnostic logs.

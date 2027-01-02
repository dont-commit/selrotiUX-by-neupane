# Local Connect 0.35.0 verification

Read [setup and removal](local-connect-trust.md) and [security boundaries](../SECURITY.md) before pairing a computer. Sharing is optional and starts off.

## Permissions

One-time pairing starts with statistics only. Automated tests exercise the server-side checks for each phone-selected level, origin and session binding, stale actions, cross-session cleanup, approval expiry, interrupted prompts and revocation. A saved browser must still request full app access. Elevated AI operations have their own phone approvals. Background mode limits every saved level to the dashboard. A version change invalidates a background worker from the previous app slot.

## Device and browser checks

- Installed the offline package in a disposable Termux home without registering shortcuts or replacing the launcher. Tested a signed update from 0.34.1, rejection of a damaged download, startup recovery and manual rollback. The sample project and Strict preference survived both restore paths.
- Ran the packaged tests in that fresh installation. All 68 Local Connect tests passed, including 20 repeated HTTPS sessions. To repeat the focused checks from an extracted release, run `python -m unittest discover -s tests -p "test_connect*.py"` in a disposable Termux environment. Some checks need Unix sockets, private file permissions and OpenSSL.
- Exercised the phone server from Edge on Windows using a USB loopback transport with TLS 1.3 certificate verification in the test client. The harness supplied phone approval events in an isolated profile. It verified viewer restrictions, a trusted reconnect, full app approval, desktop navigation, the compact keyboard menu and revocation. Earlier interactive checks used private Wi-Fi and normal browser trust. The USB run does not measure Wi-Fi discovery or Windows certificate installation.
- Opened 21 destinations including projects, file browsing, terminals, distributions, packages, services, diagnostics, Git and preview project pickers, automation, AI tools and settings. Median click-to-view time was 250 ms and the slowest was about 1.4 seconds on this run. This measures navigation with instrumentation and concurrent tests. Opening a tool does not verify every operation in it.
- With no browser paired, a 16-second comparison on the same phone counted four scheduled samples in the previous development build and zero in the release. The network probe and statistics source were substituted for this measurement. An idle visible full app made two requests in a 14-second sample, returning 38 bytes of JSON before headers and encryption.

## Limits

These are functional checks and an internal review. Battery life, overnight sessions, switching physical networks, device-specific sleep behavior and unusual VPN configurations need longer tests on more devices. The checks do not establish independent security certification. No real provider charges, destructive system changes or background schedule registration are required for these tests.

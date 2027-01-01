"""Claim the slave in a new session before replacing this process."""
import os
import sys


if __name__ == "__main__":
    import fcntl
    import termios
    import signal
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    for sig in (signal.SIGPIPE,signal.SIGINT,signal.SIGQUIT,signal.SIGHUP,signal.SIGTERM,
                signal.SIGTSTP,signal.SIGTTIN,signal.SIGTTOU):
        signal.signal(sig, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_SETMASK, [])
    os.execvpe(sys.argv[1], sys.argv[1:], os.environ)

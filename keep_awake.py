"""Keep the Mac awake (lid closed included) while the server runs.

    with keep_awake():
        app.run(...)

On entry: `pmset -a disablesleep 1`. On exit (Ctrl-C, a crash, the terminal
closing, `kill`): put SleepDisabled back to whatever it was before, so a
stopped server never leaves the laptop unable to sleep in a bag.

`pmset` needs root. To avoid a password prompt (especially the one on Ctrl-C),
allow just this one command without a password, once:

    sudo visudo -f /etc/sudoers.d/pmset
        <your-username> ALL=(root) NOPASSWD: /usr/bin/pmset

Without that rule it still works: sudo asks for your password at start-up and,
if sudo's cached login has expired by then, again on Ctrl-C.

Only does anything on macOS. Set KEEP_AWAKE=0 to run without it.
Cannot survive `kill -9`, a hard power-off or a kernel panic. After one of those,
run `sudo pmset -a disablesleep 0` yourself (start-up warns if it finds sleep
already disabled).
"""
import contextlib
import os
import re
import signal
import subprocess
import sys

PMSET = '/usr/bin/pmset'


def _sleep_disabled():
    """Current SleepDisabled (True/False), or None if it can't be read."""
    try:
        out = subprocess.run([PMSET, '-g'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'SleepDisabled\s+(\d)', out)
    return (m.group(1) == '1') if m else False


def _on_battery():
    try:
        out = subprocess.run([PMSET, '-g', 'batt'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "'Battery Power'" in out


def _set(disabled):
    """sudo pmset -a disablesleep 0|1. Silent if no password is needed, prompts if
    one is and there's a terminal to ask on. Returns True on success."""
    cmd = [PMSET, '-a', 'disablesleep', '1' if disabled else '0']
    try:
        if subprocess.run(['sudo', '-n'] + cmd, capture_output=True, timeout=10).returncode == 0:
            return True
        if sys.stdin and sys.stdin.isatty():
            return subprocess.run(['sudo'] + cmd, timeout=120).returncode == 0
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def _is_reloader_child():
    # Flask's debug reloader runs this file twice: a watcher parent and the
    # serving child (marked WERKZEUG_RUN_MAIN=true). Only the parent lives for
    # the whole run and sees Ctrl-C last, so only it touches pmset.
    return os.environ.get('WERKZEUG_RUN_MAIN') == 'true'


@contextlib.contextmanager
def keep_awake():
    if (sys.platform != 'darwin' or os.environ.get('KEEP_AWAKE', '1') == '0'
            or _is_reloader_child()):
        yield
        return

    before = _sleep_disabled()
    if before:
        print(' * keep-awake: sleep was ALREADY disabled before start-up. '
              "Leaving it that way on exit (check `pmset -g | grep SleepDisabled`).")
    elif not _set(True):
        print(' * keep-awake: could not disable sleep (sudo refused). Running anyway; '
              'the Mac may sleep with the lid closed.')
        yield
        return
    else:
        print(' * keep-awake: sleep disabled; closing the lid will not stop the server. '
              'Ctrl-C turns sleep back on.')
        if _on_battery():
            print(' * keep-awake: on BATTERY. With sleep disabled a closed lid keeps '
                  'draining it. Plug in if you are leaving it.')

    # Closing the terminal sends SIGHUP and `kill` sends SIGTERM. Both would kill
    # Python without running `finally`, so turn them into a normal exit.
    def _exit(signum, _frame):
        raise SystemExit(128 + signum)
    for sig in (signal.SIGHUP, signal.SIGTERM):
        try:
            signal.signal(sig, _exit)
        except (ValueError, OSError):
            pass

    try:
        yield
    finally:
        if not before:
            # SIGINT during the restore would leave sleep disabled: ignore it.
            try:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
            except (ValueError, OSError):
                pass
            if _set(False):
                print('\n * keep-awake: sleep re-enabled.')
            else:
                print('\n * keep-awake: COULD NOT re-enable sleep. '
                      'Run:  sudo pmset -a disablesleep 0')

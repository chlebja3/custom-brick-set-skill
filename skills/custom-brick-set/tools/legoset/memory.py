"""A memory cap for heavy programs on Linux (systemd-run --user --scope), so a runaway job cannot freeze the computer.

Some Linux computers have systemd-run but no user session manager to make a scope (containers, WSL, ssh logins,
minimal desktops): there the program runs without the cap instead of failing.
"""
import functools
import os
import shutil
import subprocess
import sys


@functools.cache
def scopes_work() -> bool:
    """Whether `systemd-run --user --scope` really works here (asked once per process)."""
    if not sys.platform.startswith("linux") or not shutil.which("systemd-run"):
        return False
    try:
        done = subprocess.run(["systemd-run", "--user", "--scope", "-q", "true"], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=15)
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def memory_capped(cmd: list, share: float = 0.6) -> list:
    """cmd under a memory cap of `share` of the RAM where systemd scopes work, else cmd unchanged."""
    if not scopes_work():
        return cmd
    ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={int(ram * share)}", *cmd]

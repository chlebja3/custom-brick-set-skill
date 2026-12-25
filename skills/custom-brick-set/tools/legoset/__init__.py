"""Shared code of the tools. Importing it (every command-line tool does, directly or through another tool) switches
the console output to UTF-8, so names like "Café" print on Windows consoles too instead of crashing."""
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):        # None or a plain object when a host program replaced the stream
        _stream.reconfigure(encoding="utf-8", errors="replace")

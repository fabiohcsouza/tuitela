"""Pseudo-terminals: the child process, `PtyProcess`.

    proc = PtyProcess()
    proc.spawn(["/bin/sh"], env=env, cwd=None, size=(80, 24))
    proc.write(b"ls\\r")
    data = proc.read()            # never blocks: b"" when nothing arrived, None once the child side closed
    proc.resize(100, 30)          # TIOCSWINSZ: the child gets SIGWINCH
    proc.close()                  # SIGHUP, then SIGKILL if it lingers; reaps the child and closes the fd

`PtyProcess` is `PosixPty` here on Linux and macOS, and `WindowsPty` (`tuitela.core.conpty`, a pseudo-console) on
Windows 10 1809+; `SUPPORTED` is False on an older Windows.

It runs whatever it is given with the user's privileges, like any terminal: pass an argv list (never a
shell string built from untrusted input).

The screen it draws on is `tuitela.core.screen.TerminalScreen`.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import struct
import subprocess
from collections.abc import Callable, Mapping, Sequence

if os.name == "nt":
    from .conpty import SUPPORTED, WindowsPty
else:
    import fcntl
    import termios

    SUPPORTED = os.name == "posix"

READ_SIZE = 65536
HANGUP_GRACE = 0.5  # seconds a child gets to exit after SIGHUP before SIGKILL


def _take_terminal() -> None:
    """In the child, after setsid: make the pty its controlling terminal (job control, SIGWINCH, ctrl+c)."""
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def _set_size(fd: int, cols: int, rows: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


class PosixPty:
    """One child process attached to a pseudo-terminal. Mutable: the terminal state holds it."""

    def __init__(self) -> None:
        self.fd: int | None = None  # master side; non-blocking
        self._popen: subprocess.Popen | None = None
        self._out = bytearray()  # input the child did not take yet (its pty buffer was full)
        self._watched: tuple[asyncio.AbstractEventLoop, int] | None = None

    @property
    def pid(self) -> int | None:
        return self._popen.pid if self._popen is not None else None

    @property
    def started(self) -> bool:
        return self._popen is not None

    @property
    def running(self) -> bool:
        return self._popen is not None and self.fd is not None and self._popen.poll() is None

    @property
    def busy(self) -> bool:
        """A program that the child (a shell) started has the terminal now."""
        if self.fd is None or not self.running:
            return False
        try:
            return os.tcgetpgrp(self.fd) != self.pid
        except OSError:  # the child just ended
            return False

    @property
    def returncode(self) -> int | None:
        """Exit status once the child ended (negative: killed by that signal), else None."""
        return self._popen.poll() if self._popen is not None else None

    @property
    def pending(self) -> bool:
        """Input is waiting for the child to read (call `flush` when the fd is writable)."""
        return bool(self._out)

    def spawn(self, argv: Sequence[str], *, env: Mapping[str, str] | None = None, cwd: str | None = None,
              size: tuple[int, int] = (80, 24)) -> None:
        if not SUPPORTED:
            raise OSError("pseudo-terminals are not supported on this platform")
        if self._popen is not None:
            raise RuntimeError("PtyProcess.spawn: this process was already started")
        if not argv:
            raise ValueError("PtyProcess.spawn: argv is empty")
        master, slave = os.openpty()
        try:
            _set_size(slave, *size)
            # preexec_fn: the child must take the pty as its controlling terminal (no other stdlib way on 3.10)
            self._popen = subprocess.Popen(  # noqa: S603 - argv list from the app, no shell
                list(argv), stdin=slave, stdout=slave, stderr=slave, env=env, cwd=cwd,
                start_new_session=True, preexec_fn=_take_terminal,  # noqa: PLW1509 - one ioctl in the child, before exec
                close_fds=True)
        except BaseException:
            os.close(master)
            raise
        finally:
            os.close(slave)
        os.set_blocking(master, False)
        self.fd = master

    def watch(self, loop: asyncio.AbstractEventLoop, on_readable: Callable[[], object]) -> None:
        """Call `on_readable` on `loop` while there is something to `read` (the end included)."""
        if self.fd is None:
            raise RuntimeError("PtyProcess.watch: the process has no terminal to read")
        self._watched = loop, self.fd
        loop.add_reader(self.fd, on_readable)

    def unwatch(self) -> None:
        if self._watched is not None:
            loop, fd = self._watched
            self._watched = None
            loop.remove_reader(fd)

    def read(self) -> bytes | None:
        """What the child wrote so far, b"" when nothing arrived, None when its side of the pty closed."""
        if self.fd is None:
            return None
        try:
            data = os.read(self.fd, READ_SIZE)
        except BlockingIOError:
            return b""
        except OSError:  # EIO: every copy of the child side was closed (the child exited)
            return None
        return data or None

    def write(self, data: bytes) -> None:
        """Send input to the child. What does not fit in the pty buffer waits for `flush`."""
        if self.fd is None:
            return
        self._out += data
        self.flush()

    def flush(self) -> None:
        while self._out and self.fd is not None:
            try:
                n = os.write(self.fd, self._out)
            except BlockingIOError:
                return
            except OSError:  # the child is gone: drop its input
                self._out.clear()
                return
            del self._out[:n]

    def resize(self, cols: int, rows: int) -> None:
        if self.fd is None:
            return
        _set_size(self.fd, cols, rows)  # the kernel signals SIGWINCH to the foreground job
        self._signal(signal.SIGWINCH)  # and the child itself, in case it has no controlling terminal

    def hangup(self) -> None:
        """Ask the child to end, as a closed terminal window does (SIGHUP to its process group)."""
        self._signal(signal.SIGHUP)

    def _signal(self, sig: int) -> None:
        if self._popen is None or self._popen.poll() is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self._popen.pid, sig)

    def close(self) -> None:
        """Stop the child (SIGHUP, then SIGKILL after a grace period), reap it and close the fd."""
        popen = self._popen
        if popen is not None and popen.poll() is None:
            self.hangup()
            try:
                popen.wait(HANGUP_GRACE)
            except subprocess.TimeoutExpired:
                self._signal(signal.SIGKILL)
                popen.wait()
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self._out.clear()


PtyProcess = WindowsPty if os.name == "nt" else PosixPty

"""Entry point for the backend that ships inside the Windows desktop app.

PyInstaller freezes this file into ``core-track-backend.exe``; the Tauri shell
(``desktop/src-tauri/src/backend.rs``) starts it with::

    core-track-backend --port 47800 --data-dir <app data> --parent-pid <pid>

It differs from running ``uvicorn app.main:app`` by hand in three ways:

* It listens on ``127.0.0.1`` only, so nothing is exposed to the network and
  Windows Firewall has no reason to prompt.
* The database lives in the per-user data directory instead of next to the
  code, so updating or reinstalling the app never touches it.
* It stops by itself when the desktop app exits, even if the app crashed.
"""

import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path

HOST = "127.0.0.1"

#: How long to wait for the port, e.g. while a previous instance shuts down.
BIND_TIMEOUT_SECONDS = 10.0


def parse_args() -> argparse.Namespace:
    """Parse the command line passed by the desktop shell."""
    parser = argparse.ArgumentParser(description="Core-Track bundled backend")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--parent-pid", type=int, help="exit when this process exits")
    return parser.parse_args()


def bind_socket(port: int) -> socket.socket:
    """Bind the listening socket, retrying briefly while the port is busy."""
    deadline = time.monotonic() + BIND_TIMEOUT_SECONDS
    while True:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((HOST, port))
            return sock
        except OSError:
            sock.close()
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.25)


def wait_for_exit(pid: int) -> None:
    """Block until process ``pid`` has exited."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        synchronize = 0x00100000
        infinite = 0xFFFFFFFF
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

        handle = kernel32.OpenProcess(synchronize, False, pid)
        if handle:  # A null handle means the process is already gone.
            kernel32.WaitForSingleObject(handle, infinite)
            kernel32.CloseHandle(handle)
        return

    # POSIX: an orphaned process is re-parented, so its parent PID changes.
    while os.getppid() == pid:
        time.sleep(0.5)


def main() -> None:
    """Configure the app for the bundled layout and serve until told to stop."""
    args = parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)

    # Settings are read when `app` is imported, so this must come first.
    os.environ["CORE_TRACK_DATABASE_URL"] = f"sqlite:///{args.data_dir / 'core_track.db'}"

    import uvicorn

    from app.main import app

    server = uvicorn.Server(uvicorn.Config(app, use_colors=False, timeout_graceful_shutdown=3))

    if args.parent_pid is not None:

        def stop_with_parent() -> None:
            wait_for_exit(args.parent_pid)
            server.should_exit = True

        threading.Thread(target=stop_with_parent, daemon=True).start()

    server.run(sockets=[bind_socket(args.port)])


if __name__ == "__main__":
    main()

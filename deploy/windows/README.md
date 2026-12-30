# Core-Track on Windows

## Installing

1. Download `Core-Track_<version>_x64-setup.exe` from the
   [releases page](https://github.com/ffreyr/core-track/releases) and run it.
2. The installer is not code-signed, so Windows SmartScreen may warn about it.
   If you downloaded it from the page above, choose **More info → Run anyway**.
3. Open Core-Track from the Start menu.

The backend is part of the app: it starts and stops with it, and it is only
reachable from the same computer. Closing the window keeps Core-Track in the
notification area; right-click its icon and choose **Quit Core-Track** to exit.

Data is stored in `%APPDATA%\com.coretrack.desktop` (`core_track.db`, plus
`backend.log` for troubleshooting). Updating the app keeps it.

## Building

`.github/workflows/windows.yml` builds and smoke-tests the installer on every
push to a `windows/**` branch, and attaches it to every published release. The
same steps work on a Windows PC with Python 3.14, Node and Rust installed.

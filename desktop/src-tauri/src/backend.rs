//! Starts the FastAPI backend that is bundled with the Windows app.
//!
//! The Windows installer contains a frozen copy of the backend in the
//! `backend/` resource folder (see `tauri.windows.conf.json`). Builds without
//! that folder, such as the macOS app whose backend is a LaunchAgent, skip
//! all of this.
//!
//! The backend receives our process ID and exits by itself when we do, so
//! there is nothing to clean up here, even after a crash.

use std::{
    fs::{self, File},
    net::{Ipv4Addr, SocketAddr, TcpStream},
    process::{Command, Stdio},
    thread,
    time::Duration,
};

use tauri::{AppHandle, Emitter, Manager};

/// Port of the bundled backend. Must match `desktop/.env.windows`. It is
/// deliberately not 8000, which other development tools often occupy.
const BACKEND_PORT: u16 = 47800;

/// How many times, half a second apart, to check whether the backend is up.
/// Generous because antivirus scanning can slow down the very first launch.
const READY_ATTEMPTS: u32 = 240;

/// Start the bundled backend, if this build has one.
///
/// Data goes to the per-user app data folder: `core_track.db` and
/// `backend.log` (rewritten at every start).
pub fn start(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let executable = app
        .path()
        .resource_dir()?
        .join("backend")
        .join(format!("core-track-backend{}", std::env::consts::EXE_SUFFIX));
    if !executable.is_file() {
        return Ok(());
    }

    let data_dir = app.path().app_data_dir()?;
    fs::create_dir_all(&data_dir)?;
    let log = File::create(data_dir.join("backend.log"))?;

    let mut command = Command::new(executable);
    command
        .arg("--port")
        .arg(BACKEND_PORT.to_string())
        .arg("--data-dir")
        .arg(&data_dir)
        .arg("--parent-pid")
        .arg(std::process::id().to_string())
        .stdin(Stdio::null())
        .stdout(log.try_clone()?)
        .stderr(log);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        /// Keeps a console window from appearing next to the app.
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command.spawn()?;

    refresh_when_ready(app.clone());
    Ok(())
}

/// Tell the windows to refetch once the backend accepts connections.
///
/// The UI loads faster than the backend starts, so its first requests fail;
/// without this it would look offline until the next 30-second poll.
fn refresh_when_ready(app: AppHandle) {
    thread::spawn(move || {
        let address = SocketAddr::from((Ipv4Addr::LOCALHOST, BACKEND_PORT));
        for _ in 0..READY_ATTEMPTS {
            if TcpStream::connect_timeout(&address, Duration::from_secs(1)).is_ok() {
                // Same event the windows send each other (desktopBridge.ts).
                let payload = serde_json::json!({ "source": "backend" });
                let _ = app.emit("coretrack://data-changed", payload);
                return;
            }
            thread::sleep(Duration::from_millis(500));
        }
    });
}

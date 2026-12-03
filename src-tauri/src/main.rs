#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{
    image::Image,
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager, State, WindowEvent,
};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt as AutostartManagerExt};

#[tauri::command]
fn set_background_mode(enabled: bool, state: State<'_, AtomicBool>) {
    state.store(enabled, Ordering::Relaxed);
}

/// Shows a real OS notification and reports whether the OS API accepted it. The plugin hands it to
/// the system on a background task, so Ok means "handed to macOS/Windows", not "seen on screen".
#[tauri::command]
fn send_test_notification(app: AppHandle) -> Result<(), String> {
    use tauri_plugin_notification::NotificationExt;
    app.notification()
        .builder()
        .title("Folio test notification")
        .body("If you can read this, Folio can show notifications on this computer.")
        .show()
        .map_err(|error| error.to_string())
}

/// Facts the Settings screen shows next to the notification test. Plain strings, no secrets.
#[tauri::command]
fn desktop_info(app: AppHandle) -> HashMap<&'static str, String> {
    let mut info = HashMap::new();
    info.insert("os", std::env::consts::OS.to_owned());
    info.insert("version", app.package_info().version.to_string());
    // Windows only attributes toasts to Folio when it is installed; a dev build shows PowerShell.
    info.insert("dev_build", tauri::is_dev().to_string());
    if let Ok(dir) = app.path().app_log_dir() {
        info.insert("log_dir", dir.display().to_string());
    }
    info
}

/// Unread count on the tray/menu-bar icon: tooltip everywhere, a number beside the icon on macOS.
#[tauri::command]
fn set_tray_unread(app: AppHandle, count: u32) {
    if let Some(tray) = app.tray_by_id("folio-tray") {
        let tip = match count {
            0 => "Folio · market monitor".to_owned(),
            1 => "Folio · 1 unread alert".to_owned(),
            n => format!("Folio · {n} unread alerts"),
        };
        let _ = tray.set_tooltip(Some(tip));
        let _ = tray.set_title(if count == 0 { None } else { Some(count.to_string()) });
    }
}

/// Same folder as `app_log_dir()`, computable before the app exists (a panic may happen first).
fn crash_log_path() -> Option<PathBuf> {
    const ID: &str = "com.wright.folio";
    let home = std::env::var_os("HOME").map(PathBuf::from);
    let dir = if cfg!(target_os = "macos") {
        home?.join("Library/Logs").join(ID)
    } else if cfg!(windows) {
        PathBuf::from(std::env::var_os("LOCALAPPDATA")?).join(ID).join("logs")
    } else {
        home?.join(".local/share").join(ID).join("logs")
    };
    Some(dir.join("folio-desktop-crash.log"))
}

/// The release build has no console on Windows, so a startup panic would otherwise vanish.
fn install_crash_log() {
    let Some(path) = crash_log_path() else { return };
    let previous = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        use std::io::Write;
        if let Some(dir) = path.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        if let Ok(mut file) = std::fs::OpenOptions::new().create(true).append(true).open(&path) {
            let seconds = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_secs())
                .unwrap_or(0);
            let _ = writeln!(file, "[unix time {seconds}] {info}");
        }
        previous(info);
    }));
}

#[cfg(target_os = "macos")]
#[tauri::command]
async fn start_local_monitor(app: AppHandle) -> Result<(), String> {
    let launcher = app
        .path()
        .resource_dir()
        .map_err(|error| error.to_string())?
        .join("folio-monitor/scripts/Open Folio.command");
    // Development still uses the monitor started by the developer.
    if !launcher.is_file() {
        return Ok(());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let output = std::process::Command::new("/bin/sh")
            .arg(launcher)
            .arg("--service-only")
            .output()
            .map_err(|error| error.to_string())?;
        if output.status.success() {
            Ok(())
        } else {
            Err(String::from_utf8_lossy(&output.stderr).trim().to_owned())
        }
    })
    .await
    .map_err(|error| error.to_string())?
}

/// Windows: start the bundled service with the user's own Python 3.11+, or reuse one already on port 8766.
#[cfg(windows)]
#[tauri::command]
async fn start_local_monitor(app: AppHandle) -> Result<(), String> {
    let root = app.path().resource_dir().map_err(|error| error.to_string())?.join("folio-monitor");
    // Development still uses the monitor started by the developer.
    if !root.join("scripts/open_folio_mac.py").is_file() {
        return Ok(());
    }
    let data = app.path().app_data_dir().map_err(|error| error.to_string())?.join("data");
    tauri::async_runtime::spawn_blocking(move || {
        use std::os::windows::process::CommandExt;
        const NO_WINDOW: u32 = 0x0800_0000;
        let mut last = String::new();
        for (program, prefix) in [("py", Some("-3")), ("python", None), ("python3", None)] {
            let mut command = std::process::Command::new(program);
            command.args(prefix);
            command
                .arg(root.join("scripts/open_folio_mac.py"))
                .arg("--service-only")
                .arg("--data-dir")
                .arg(&data)
                .current_dir(&root)
                .env("PYTHONPATH", root.join("vendor"))
                .creation_flags(NO_WINDOW);
            match command.output() {
                Ok(output) if output.status.success() => return Ok(()),
                // The launcher itself answered (its messages start with "Folio"): another Python would fail the same way.
                // Anything else is "no usable Python" (py launcher, Microsoft Store stub), so try the next name.
                Ok(output) => {
                    let text = String::from_utf8_lossy(&output.stderr).trim().to_owned();
                    if text.starts_with("Folio") {
                        return Err(text);
                    }
                }
                Err(error) => last = error.to_string(),
            }
        }
        Err(format!("Folio needs Python 3.11 or newer (python.org). {last}").trim().to_owned())
    })
    .await
    .map_err(|error| error.to_string())?
}

#[cfg(not(any(target_os = "macos", windows)))]
#[tauri::command]
fn start_local_monitor() {}

fn show_main_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn main() {
    install_crash_log();
    tauri::Builder::default()
        // Must be the first plugin. A second launch only brings the first window forward; the
        // background flag from autostart must not pop the window open.
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            if !args.iter().any(|arg| arg == "--background") {
                show_main_window(app);
            }
        }))
        .manage(AtomicBool::new(false))
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_autostart::init(
            MacosLauncher::LaunchAgent,
            Some(vec!["--background"]),
        ))
        .setup(|app| {
            let launched_in_background = std::env::args().any(|arg| arg == "--background");
            let registered_for_autostart = app
                .autolaunch()
                .is_enabled()
                .unwrap_or(false);
            let background_mode = launched_in_background || registered_for_autostart;
            app.state::<AtomicBool>().store(background_mode, Ordering::Relaxed);

            let show_item = MenuItem::with_id(app, "show", "Show Folio", true, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit Folio", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show_item, &quit_item])?;
            let icon = Image::from_bytes(include_bytes!("../icons/32x32.png"))?;
            TrayIconBuilder::with_id("folio-tray")
                .icon(icon)
                .tooltip("Folio · market monitor")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .build(app)?;

            if launched_in_background {
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.hide();
                }
            }
            Ok(())
        })
        .on_menu_event(|app, event| match event.id().as_ref() {
            "show" => show_main_window(app),
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|app, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main_window(app);
            }
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let background_mode = window
                    .app_handle()
                    .state::<AtomicBool>()
                    .load(Ordering::Relaxed);
                if background_mode && window.label() == "main" {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            set_background_mode,
            start_local_monitor,
            send_test_notification,
            desktop_info,
            set_tray_unread
        ])
        .run(tauri::generate_context!())
        .expect("Folio could not open its desktop window");
}

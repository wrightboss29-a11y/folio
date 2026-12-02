#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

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

#[cfg(target_os = "macos")]
#[tauri::command]
async fn start_mac_monitor(app: AppHandle) -> Result<(), String> {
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

#[cfg(not(target_os = "macos"))]
#[tauri::command]
fn start_mac_monitor() {}

fn show_main_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn main() {
    tauri::Builder::default()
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
            TrayIconBuilder::new()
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
        .invoke_handler(tauri::generate_handler![set_background_mode, start_mac_monitor])
        .run(tauri::generate_context!())
        .expect("Folio could not open its desktop window");
}

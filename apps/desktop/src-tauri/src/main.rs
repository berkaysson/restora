// Release builds must not open a console window next to the app.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;

use backend::Backend;
use tauri::path::BaseDirectory;
use tauri::{Manager, RunEvent, State};

/// The backend's address; answers once it is ready to serve.
#[tauri::command(async)]
fn backend_url(backend: State<'_, Backend>) -> Result<String, String> {
    backend.wait_for_url()
}

fn main() {
    tauri::Builder::default()
        // Two instances would run two backends on the same database.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .setup(|app| {
            let exe = app
                .path()
                .resolve("restora-api/restora-api.exe", BaseDirectory::Resource)?;
            app.manage(Backend::start(&exe));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![backend_url])
        .build(tauri::generate_context!())
        .expect("error while building Restora")
        .run(|app, event| {
            if let RunEvent::Exit = event
                && let Some(backend) = app.try_state::<Backend>()
            {
                backend.stop();
            }
        });
}

// Release builds must not open a console window next to the app.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;

use std::path::Path;

use backend::{Backend, Folders, Ocr};
use tauri::path::BaseDirectory;
use tauri::{App, Manager, RunEvent, State};

/// The backend's address; answers once it is ready to serve.
#[tauri::command(async)]
fn backend_url(backend: State<'_, Backend>) -> Result<String, String> {
    backend.wait_for_url()
}

/// Debug builds use the repository's documents and the worker built there.
/// Installed ones use folders that `nsis/hooks.nsh` removes on uninstall.
fn folders(app: &App) -> tauri::Result<Folders> {
    if cfg!(debug_assertions) {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR"))
            .ancestors()
            .nth(3)
            .expect("src-tauri is three levels below the repository");
        return Ok(Folders {
            data: repo.join("backend"),
            ocr: Ocr::Worker(repo.join(r"workers\surya\dist\surya-worker\surya-worker.exe")),
        });
    }
    Ok(Folders {
        data: app.path().data_dir()?.join("Restora"),
        ocr: Ocr::Download(app.path().local_data_dir()?.join("Restora")),
    })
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
            app.manage(Backend::start(&exe, &folders(app)?));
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

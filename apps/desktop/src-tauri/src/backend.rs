//! Runs `restora-api.exe` as a child process for as long as the app is open.

use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex, OnceLock};
use std::thread;
use std::time::{Duration, Instant};

/// Stdout line the backend prints once it is ready (see `backend/server.py`).
const READY_PREFIX: &str = "RESTORA_API_READY port=";

/// The backend finishes open requests (5 s) and stops the OCR worker (10 s).
const STOP_TIMEOUT: Duration = Duration::from_secs(20);

/// Where the backend keeps its files.
pub struct Folders {
    /// Documents: `restora.db` and `uploads`.
    pub data: PathBuf,
    pub ocr: Ocr,
}

pub enum Ocr {
    /// Run this worker, with models from Surya's own cache.
    Worker(PathBuf),
    /// Download the worker for this machine and the models into this folder.
    Download(PathBuf),
}

pub struct Backend {
    /// Set once: the address when the backend is ready, or why it never was.
    url: Arc<OnceLock<Result<String, String>>>,
    process: Mutex<Option<Child>>,
}

impl Backend {
    /// Starts the backend. A failure is reported by [`Backend::wait_for_url`].
    pub fn start(exe: &Path, folders: &Folders) -> Self {
        let url = Arc::new(OnceLock::new());
        let process = match spawn(exe, folders) {
            Ok(mut child) => {
                let stdout = child.stdout.take().expect("stdout is piped");
                let stderr = child.stderr.take().expect("stderr is piped");
                let ready = Arc::clone(&url);
                thread::spawn(move || {
                    for_each_line(stdout, |line| match line.strip_prefix(READY_PREFIX) {
                        Some(port) => {
                            let _ = ready.set(Ok(format!("http://127.0.0.1:{port}")));
                        }
                        None => println!("{line}"),
                    });
                    // Ignored if the backend was ready before it exited.
                    let _ = ready.set(Err("restora-api exited during startup".into()));
                });
                thread::spawn(move || for_each_line(stderr, |line| eprintln!("{line}")));
                Some(child)
            }
            Err(error) => {
                let _ = url.set(Err(format!("{}: {error}", exe.display())));
                None
            }
        };
        Self {
            url,
            process: Mutex::new(process),
        }
    }

    /// Blocks until the backend serves requests or has failed. The OCR models
    /// load after that, in the background.
    pub fn wait_for_url(&self) -> Result<String, String> {
        self.url.wait().clone()
    }

    /// Closes the backend's stdin, which makes it shut down, and waits for it.
    pub fn stop(&self) {
        let Some(mut child) = self.process.lock().unwrap().take() else {
            return;
        };
        drop(child.stdin.take());
        let deadline = Instant::now() + STOP_TIMEOUT;
        while Instant::now() < deadline {
            if !matches!(child.try_wait(), Ok(None)) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = child.kill();
    }
}

fn spawn(exe: &Path, folders: &Folders) -> std::io::Result<Child> {
    let mut command = Command::new(exe);
    command.arg("--data-dir").arg(&folders.data);
    match &folders.ocr {
        Ocr::Worker(worker) => command.env("RESTORA_OCR_WORKER_EXE", worker),
        Ocr::Download(folder) => command.arg("--local-dir").arg(folder),
    };
    command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command.spawn()
}

fn for_each_line(pipe: impl Read, mut handle: impl FnMut(&str)) {
    let mut reader = BufReader::new(pipe);
    let mut line = Vec::new();
    // Bytes, not `lines()`: that stops at the first invalid UTF-8, and a pipe
    // nobody reads blocks the backend.
    while matches!(reader.read_until(b'\n', &mut line), Ok(n) if n > 0) {
        handle(String::from_utf8_lossy(&line).trim_end());
        line.clear();
    }
}

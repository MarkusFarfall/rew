#![windows_subsystem = "windows"]
use serde_json::{json, Value};
use std::{
    io::{BufRead, BufReader, Write},
    os::windows::process::CommandExt,
    process::{Child, ChildStdout, Command, Stdio},
    sync::{Arc, Mutex},
};
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager,
};

struct Engine {
    child: Child,
    output: BufReader<ChildStdout>,
}
impl Engine {
    fn run(&mut self, query: Value) -> Result<Value, String> {
        let error = |_| "Нет связи с модулем моста. Перезапустите приложение.".to_string();
        let input = self.child.stdin.as_mut().ok_or("Мост закрыт")?;
        writeln!(input, "{}", query).map_err(error)?;
        let mut response = String::new();
        self.output.read_line(&mut response).map_err(error)?;
        let data: Value = serde_json::from_str(&response).map_err(|_| "Модуль моста не ответил")?;
        if let Some(e) = data["error"].as_str() {
            return Err(e.to_string());
        }
        Ok(data["value"].clone())
    }
    fn close(&mut self) {
        drop(self.child.stdin.take());
        for _ in 0..60 {
            if let Ok(Some(_)) = self.child.try_wait() {
                return;
            }
            std::thread::sleep(std::time::Duration::from_millis(100));
        }
        let _ = self.child.kill();
    }
}
type Pipe = Arc<Mutex<Engine>>;
#[tauri::command]
async fn studio(app: AppHandle, query: Value, state: tauri::State<'_, Pipe>) -> Result<Value, String> {
    if query["action"] == "pick_output" {
        return tauri::async_runtime::spawn_blocking(|| {
            json!(rfd::FileDialog::new().set_title("Где сохранять новые результаты?").pick_folder())
        }).await.map_err(|_| "Не удалось открыть окно".to_string());
    }
    if query["action"] == "pick_search" {
        return tauri::async_runtime::spawn_blocking(|| {
            json!(rfd::FileDialog::new().set_title("Где искать файлы проекта?").pick_folder())
        }).await.map_err(|_| "Не удалось открыть окно".to_string());
    }
    if query["action"] == "pick_storage" {
        return tauri::async_runtime::spawn_blocking(|| {
            json!(rfd::FileDialog::new().set_title("Где хранить данные Studio?").pick_folder())
        }).await.map_err(|_| "Не удалось открыть окно".to_string());
    }
    if query["action"] == "pick_babylon" {
        return tauri::async_runtime::spawn_blocking(|| {
            json!(rfd::FileDialog::new().set_title("Выберите project.bjseditor")
                .add_filter("Babylon.js Editor", &["bjseditor"]).pick_file())
        }).await.map_err(|_| "Не удалось открыть окно".to_string());
    }
    if query["action"] == "pick" {
        return tauri::async_runtime::spawn_blocking(|| {
            let paths = rfd::FileDialog::new()
                .set_title("Добавить файлы в обменник")
                .pick_files()
                .unwrap_or_default();
            json!(paths)
        })
        .await
        .map_err(|_| "Не удалось открыть окно".to_string());
    }
    let relocate = query["action"] == "relocate";
    let upgrade = query["action"] == "upgrade";
    let p = state.inner().clone();
    let result = tauri::async_runtime::spawn_blocking(move || p.lock().map_err(|_| "Ошибка моста")?.run(query))
        .await
        .map_err(|_| "Ошибка приложения")?;
    if relocate && result.is_ok() { app.restart(); }
    if upgrade && result.is_ok() { app.exit(0); }
    result
}
fn reveal(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}
fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| reveal(app)))
        .invoke_handler(tauri::generate_handler![studio])
        .setup(|app| {
            let home = app.path().resource_dir()?;
            let data = if home.join("portable.flag").exists() {
                home.join("Workspace")
            } else {
                app.path().app_local_data_dir()?.join("Workspace")
            };
            let mut child = Command::new(home.join("binaries/engine/engine.exe"))
                .env("STUDIO_DATA", &data)
                .env("STUDIO_APP_EXE", std::env::current_exe()?.file_name().unwrap_or_default())
                .env(
                    "STUDIO_WINDOW",
                    (app.get_webview_window("main").unwrap().hwnd()?.0 as usize).to_string(),
                )
                .env(
                    "STUDIO_AGENT",
                    home.join("binaries/agent/mcp-agent-v12.14.zip"),
                )
                .env("PYTHONUTF8", "1")
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::null())
                .creation_flags(0x08000000)
                .spawn()?;
            let output = BufReader::new(child.stdout.take().unwrap());
            app.manage(Arc::new(Mutex::new(Engine { child, output })));
            let open = MenuItem::with_id(app, "open", "Открыть Bridge Studio", true, None::<&str>)?;
            let copy =
                MenuItem::with_id(app, "copy", "Скопировать подключение", true, None::<&str>)?;
            let files = MenuItem::with_id(app, "files", "Открыть обменник", true, None::<&str>)?;
            let quit = MenuItem::with_id(
                app,
                "quit",
                "Остановить свой мост и выйти",
                true,
                None::<&str>,
            )?;
            let menu = Menu::with_items(app, &[&open, &copy, &files, &quit])?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("Bridge Studio")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "quit" => app.exit(0),
                    "open" => reveal(app),
                    id => {
                        let q = if id == "copy" {
                            json!({"action":"copy"})
                        } else {
                            json!({"action":"open","group":""})
                        };
                        let handle = app.clone();
                        std::thread::spawn(move || {
                            if handle.state::<Pipe>().lock().unwrap().run(q).is_err() {
                                reveal(&handle)
                            }
                        });
                    }
                })
                .on_tray_icon_event(|tray, event| {
                    if matches!(
                        event,
                        TrayIconEvent::Click {
                            button: MouseButton::Left,
                            button_state: MouseButtonState::Up,
                            ..
                        }
                    ) {
                        reveal(tray.app_handle())
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|w, e| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = e {
                api.prevent_close();
                let _ = w.hide();
            }
        })
        .build(tauri::generate_context!())
        .expect("Bridge Studio startup");
    app.run(|handle, event| {
        if let tauri::RunEvent::Exit = event {
            if let Some(engine) = handle.try_state::<Pipe>() {
                if let Ok(mut p) = engine.lock() {
                    p.close();
                }
            }
        }
    });
}

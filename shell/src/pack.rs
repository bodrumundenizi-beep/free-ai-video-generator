// The app as it is installed: where its engine is, its taskbar name, the update that replaces it, and the test
// version that only uses the built-in graphics (a file "igpu-only.txt" beside the app; vidgen/igpu.py does the rest).
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;

const ENGINE: &str = "AIVideoStudioEngine.exe";
static IGPU: OnceLock<Option<String>> = OnceLock::new();   // Windows' own APPDATA, in the built-in graphics version

#[link(name = "shell32")]
unsafe extern "system" { fn SetCurrentProcessExplicitAppUserModelID(id: *const u16) -> i32; }

fn here() -> PathBuf { std::env::current_exe().ok().and_then(|p| p.parent().map(Path::to_path_buf)).unwrap_or_default() }

/// The icon, title and credits fonts by the names this Windows has. Windows 10 has neither "Segoe Fluent Icons" nor
/// "Segoe UI Variable", and without the right name every icon is empty. AVS_FONTS=10 shows the app as on Windows 10.
pub fn fonts() -> [&'static str; 3] {
    let folder = Path::new(&std::env::var("WINDIR").unwrap_or("C:\\Windows".into())).join("Fonts");
    let old = std::env::var("AVS_FONTS").is_ok_and(|v| v == "10");
    let pick = |file: &str, new, before| if !old && folder.join(file).is_file() { new } else { before };
    let names = [pick("SegoeIcons.ttf", "Segoe Fluent Icons", "Segoe MDL2 Assets"),
                 pick("SegUIVar.ttf", "Segoe UI Variable Display", "Segoe UI"),
                 pick("CascadiaMono.ttf", "Cascadia Mono", "Consolas")];
    if let Some(Some(data)) = IGPU.get() { note(data, &format!("fonts: {}", names.join(", "))); }
    names
}

// first thing in main(): nothing has read a setting yet
pub fn start() {
    let igpu = here().join("igpu-only.txt").is_file() || std::env::var("AVS_IGPU").is_ok();
    let windows = std::env::var("APPDATA").unwrap_or_default();
    if igpu && std::env::var("AVS_REAL_APPDATA").is_err() {   // its own settings folder (already set after a restart)
        unsafe {   // one thread so far
            std::env::set_var("AVS_IGPU", "1");
            std::env::set_var("AVS_REAL_APPDATA", &windows);
            std::env::set_var("APPDATA", format!("{windows}\\AI Video Studio iGPU Test"));
        }
    }
    let _ = IGPU.set(igpu.then(|| std::env::var("APPDATA").unwrap_or_default()));
    // the same name as the shortcuts have (packaging/installer.iss), so a pinned icon and the window are one
    let id = if igpu { "AIVideoStudio.Test.iGPU" } else { "AIVideoStudio.Desktop.3" };
    let wide: Vec<u16> = id.encode_utf16().chain(Some(0)).collect();
    unsafe { SetCurrentProcessExplicitAppUserModelID(wide.as_ptr()); }
}

fn igpu() -> Option<&'static str> { IGPU.get().and_then(|x| x.as_deref()) }

// the installed engine lies beside the app; from source it is engine.py, two folders above target/release
pub fn engine() -> Command {
    let beside = here().join(ENGINE);
    match std::env::var("AVS_ENGINE") {
        Err(_) if beside.is_file() => Command::new(beside),
        script => {
            let mut c = Command::new("python");
            c.arg(script.map(PathBuf::from).unwrap_or_else(|_| here().join("..").join("..").join("engine.py")));
            c
        }
    }
}

// Which chip draws the window. The built-in graphics version never stays on an NVIDIA card: Windows gives no way to
// choose without changing a setting, so it starts again and the processor draws. true: this start is over.
pub fn window_chip(api: &slint::GraphicsAPI) -> bool {
    let Some(data) = igpu() else { return false };
    let slint::GraphicsAPI::NativeOpenGL { get_proc_address } = api else { return false };
    let f = get_proc_address(c"glGetString");
    let name = if f.is_null() { "unknown".into() } else {
        let get: extern "system" fn(u32) -> *const std::ffi::c_char = unsafe { std::mem::transmute(f) };
        let p = get(0x1F01);   // GL_RENDERER
        if p.is_null() { "unknown".into() } else { unsafe { std::ffi::CStr::from_ptr(p) }.to_string_lossy().into_owned() }
    };
    let low = name.to_lowercase();
    let bad = low.contains("nvidia") || low.contains("geforce") || name == "unknown";
    note(data, &if bad { format!("Windows gave {name}: started again, now the processor draws it") } else { name });
    if !bad { return false; }
    Command::new(std::env::current_exe().unwrap_or_default()).env("SLINT_BACKEND", "winit-software").spawn().is_ok()
}

fn note(data: &str, text: &str) {
    use std::io::Write;
    let folder = format!("{data}\\AIVideoStudio");
    let _ = std::fs::create_dir_all(&folder);
    if let Ok(mut f) = std::fs::OpenOptions::new().append(true).create(true).open(format!("{folder}\\igpu-log.txt")) {
        let _ = writeln!(f, "the app's window: {text}");
    }
}

// The new version is here: the app and its engine end first, so no file is in use, then the installer (or the script
// of a portable copy, which waits for this program to be gone) takes over and opens the app again.
pub fn run_update(command: &serde_json::Value) {
    let words: Vec<String> = command.as_array().into_iter().flatten().filter_map(|w| w.as_str().map(String::from)).collect();
    let Some((program, args)) = words.split_first() else { return };
    crate::the_end();
    let mut c = Command::new(program);
    c.args(args).creation_flags(if program == "cmd" { 0x0800_0000 } else { 0x0000_0008 } | 0x200);   // no console window; its own group
    let _ = c.spawn();
    std::process::exit(0);
}

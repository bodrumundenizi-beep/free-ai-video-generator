// While a tutorial is recorded the app's one window is a small bar at the edge of the screen it records. Windows leaves
// it out of the recording, and it never takes the focus from the recorded app. Afterwards the window is as it was.
use crate::*;
use std::time::Duration;

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Rect { l: i32, t: i32, r: i32, b: i32 }
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Placement { len: u32, flags: u32, show: u32, min: [i32; 2], max: [i32; 2], normal: Rect }
#[repr(C)]
struct Monitor { size: u32, all: Rect, work: Rect, flags: u32 }

#[link(name = "user32")]
unsafe extern "system" {
    fn GetWindowPlacement(hwnd: isize, p: *mut Placement) -> i32;
    fn SetWindowPlacement(hwnd: isize, p: *const Placement) -> i32;
    fn SetWindowPos(hwnd: isize, after: isize, x: i32, y: i32, w: i32, h: i32, flags: u32) -> i32;
    fn GetWindowRect(hwnd: isize, r: *mut Rect) -> i32;
    fn MonitorFromWindow(hwnd: isize, flags: u32) -> isize;
    fn GetMonitorInfoW(monitor: isize, info: *mut Monitor) -> i32;
    fn GetDpiForWindow(hwnd: isize) -> u32;
    fn SetWindowDisplayAffinity(hwnd: isize, how: u32) -> i32;
    fn AllowSetForegroundWindow(pid: u32) -> i32;
    fn IsIconic(hwnd: isize) -> i32;
    fn BringWindowToTop(hwnd: isize) -> i32;
}

struct Now { tab: u32, target: isize, height: i32, bottom: bool, before: Placement, glass: bool, run: u32 }
thread_local! {
    static NOW: RefCell<Option<Now>> = const { RefCell::new(None) };
    static RUNS: std::cell::Cell<u32> = const { std::cell::Cell::new(0) };
}

fn later(ms: u64, f: impl FnOnce() + 'static) { slint::Timer::single_shot(Duration::from_millis(ms), f); }
fn cloak(hwnd: isize, on: bool) { let v = on as u32; unsafe { DwmSetWindowAttribute(hwnd, 13, &v, 4); } }   // DWMWA_CLOAK: not drawn while it changes

pub fn is_on() -> bool { NOW.with(|n| n.borrow().is_some()) }

// shrink into the bar; when it is in place, the engine is told where (tut_placed)
pub fn enter(ui: &StudioWindow, tab: u32, target: isize, height: i32) {
    let hwnd = own_window();
    if hwnd == 0 || is_on() { return; }
    let mut before = Placement { len: size_of::<Placement>() as u32, ..Default::default() };
    let glass = unsafe { GetWindowPlacement(hwnd, &mut before); GetWindowLongPtrW(hwnd, -20) & 0x80000 != 0 };
    let run = RUNS.with(|r| { r.set(r.get() + 1); r.get() });
    NOW.with(|n| *n.borrow_mut() = Some(Now { tab, target, height, bottom: false, before, glass, run }));
    let (size, scale) = (ui.window().size(), ui.window().scale_factor());
    ui.set_kept_w(size.width as f32 / scale);
    ui.set_kept_h(size.height as f32 / scale);
    cloak(hwnd, true);
    translucent(false);
    if before.show != 1 { unsafe { ShowWindow(hwnd, 9); } }   // SW_RESTORE: a maximized window can't be made small
    let b = ui.global::<Bar>();
    b.set_buttons(Default::default());
    b.set_text("".into());
    b.set_line("".into());
    b.set_head("".into());
    b.set_dot(false);
    b.set_tall(height > 70);
    b.set_on(true);
    let w = ui.as_weak();
    later(120, move || {   // Slint has taken the frame and the old smallest size away by now
        unsafe {
            let round: u32 = 2;
            DwmSetWindowAttribute(hwnd, 33, &round, 4);                              // rounded corners without a frame
            SetWindowLongPtrW(hwnd, -20, GetWindowLongPtrW(hwnd, -20) | 0x0800_0000);   // WS_EX_NOACTIVATE
            if SetWindowDisplayAffinity(hwnd, 0x11) == 0 { eprintln!("the bar can't be left out of the recording"); }
        }
        place(hwnd);
        later(80, move || {   // on another screen with another scale its size is another one: placed again
            place(hwnd);
            cloak(hwnd, false);
            unsafe {
                AllowSetForegroundWindow(u32::MAX);
                if target != 0 {   // 0: the page to record isn't open yet (a Windows tip)
                    if IsIconic(target) != 0 { ShowWindow(target, 9); }
                    SetForegroundWindow(target);
                }
            }
            let _ = w.upgrade_in_event_loop(|_| later(250, tell));
        });
    });
}

// the part of the screen without the taskbar: of the screen ``target`` is on, else of our own, else the main one
fn work_area(target: isize, hwnd: isize) -> Option<Rect> {
    let mut m = Monitor { size: size_of::<Monitor>() as u32, all: Rect::default(), work: Rect::default(), flags: 0 };
    unsafe {
        // The recorded window can be gone by now: then there is no screen to ask, and the bar once went to (0, -115).
        for monitor in [if target == 0 { 0 } else { MonitorFromWindow(target, 2) }, if target == 0 { 0 } else { MonitorFromWindow(hwnd, 2) }, MonitorFromWindow(0, 1)] {
            if monitor != 0 && GetMonitorInfoW(monitor, &mut m) != 0 && m.work.r > m.work.l { return Some(m.work); }
        }
    }
    None
}

// At the start: a window bigger than the screen, or reaching under the taskbar (1280 x 800 at 125 % on a Full HD
// laptop), is made to fit and put in the middle. One that fits stays where Windows put it.
pub fn fit(hwnd: isize) {
    let mut r = Rect::default();
    if unsafe { GetWindowRect(hwnd, &mut r) } == 0 { return; }
    let Some(work) = work_area(hwnd, hwnd) else { return };
    if r.l >= work.l - 8 && r.t >= work.t && r.r <= work.r + 8 && r.b <= work.b + 8 { return; }   // 8: Windows' unseen border
    let (w, h) = ((r.r - r.l).min(work.r - work.l), (r.b - r.t).min(work.b - work.t));
    unsafe { SetWindowPos(hwnd, 0, (work.l + work.r - w) / 2, (work.t + work.b - h) / 2, w, h, 0x4 | 0x10); }   // no z-order, not activated
}

fn place(hwnd: isize) {
    NOW.with(|n| {
        let n = n.borrow();
        let Some(n) = n.as_ref() else { return };
        let Some(work) = work_area(n.target, hwnd) else { return };
        unsafe {
            let scale = GetDpiForWindow(hwnd) as f32 / 96.0;
            let (w, h, gap) = (((760.0 * scale) as i32).min(work.r - work.l), (n.height as f32 * scale) as i32, (8.0 * scale) as i32);
            let y = if n.bottom { work.b - h - gap } else { work.t + gap };
            SetWindowPos(hwnd, -1, (work.l + work.r - w) / 2, y, w, h, 0x10 | 0x20);   // topmost, not activated, frame changed
        }
    });
}

// where the bar is, in real pixels: clicks there are left out
fn tell() {
    let Some(tab) = NOW.with(|n| n.borrow().as_ref().map(|n| n.tab)) else { return };
    let mut r = Rect::default();
    unsafe { GetWindowRect(own_window(), &mut r); }
    with(|s| { send(s, tab, "tut_placed", serde_json::json!({ "rect": [r.l, r.t, r.r - r.l, r.b - r.t] })); });
}

// the page to record is open: the bar goes to the screen it is on
pub fn over_window(target: isize) {
    NOW.with(|n| if let Some(n) = n.borrow_mut().as_mut() { n.target = target; });
    place(own_window());
    later(80, || { place(own_window()); later(60, tell); });   // that screen's scale may be another one
}

// a question while Windows' own page lies over the app: this window comes to the front once, and doesn't stay there
pub fn to_front() {
    let hwnd = own_window();
    unsafe {
        if IsIconic(hwnd) != 0 { ShowWindow(hwnd, 9); }
        for after in [-1, -2] { SetWindowPos(hwnd, after, 0, 0, 0, 0, 0x1 | 0x2 | 0x10); }   // topmost and not again: size and place stay
        BringWindowToTop(hwnd);
        SetForegroundWindow(hwnd);
    }
}

// to the other edge of the screen
pub fn move_over() {
    NOW.with(|n| if let Some(n) = n.borrow_mut().as_mut() { n.bottom = !n.bottom; });
    place(own_window());
    later(60, tell);
}

// the bar's clicks: the recorded app may be put in front by the engine right after one
pub fn pressed(ui: &StudioWindow, key: &str) {
    unsafe { AllowSetForegroundWindow(u32::MAX); }
    if key != "stop" && key != "cancel" { return; }
    let (w, run) = (ui.as_weak(), RUNS.with(|r| r.get()));
    later(25_000, move || {   // the engine gives the window back within a second or two; if it hangs, the window comes back anyway
        if NOW.with(|n| n.borrow().as_ref().is_some_and(|n| n.run == run)) { leave(&w.unwrap()); }
    });
}

pub fn leave(ui: &StudioWindow) {
    let Some(was) = NOW.with(|n| n.borrow_mut().take()) else { return };
    let hwnd = own_window();
    cloak(hwnd, true);
    unsafe {
        SetWindowDisplayAffinity(hwnd, 0);
        SetWindowLongPtrW(hwnd, -20, GetWindowLongPtrW(hwnd, -20) & !0x0800_0000);
        let corners: u32 = 0;
        DwmSetWindowAttribute(hwnd, 33, &corners, 4);
    }
    ui.global::<Bar>().set_on(false);
    let w = ui.as_weak();
    later(120, move || {
        let ui = w.unwrap();
        let mut back = was.before;
        if back.show == 2 { back.show = 1; }   // never back as a minimized window
        unsafe { SetWindowPlacement(hwnd, &back); }
        title_bar(hwnd, ui.global::<Theme>().get_dark());
        if was.glass { translucent(true); }
        later(60, move || {
            unsafe { SetWindowPlacement(hwnd, &back); }   // coming from a screen with another scale, its size changed once more
            cloak(hwnd, false);
            unsafe { SetForegroundWindow(hwnd); }
        });
    });
}

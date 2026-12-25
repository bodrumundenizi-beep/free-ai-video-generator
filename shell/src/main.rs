// AI Video Studio 5.8: the Rust + Slint app. ui/ draws it, engine.py does the work; this file holds the
// window, the tabs and the jobs, board.rs the Storyboard and thumb.rs its thumbnail editor.
#![windows_subsystem = "windows"]

use std::cell::RefCell;
use std::rc::Rc;
use slint::{Model, ModelRc, VecModel};

mod bar;
mod board;
mod features;
mod first;
mod gallery;
mod library;
mod made;
mod over;
mod pack;
mod photo;
mod prefs;
mod threed;
mod thumb;
mod tutorial;

slint::slint! { export * from "ui/app.slint"; }

const PAGE_TITLES: &[(&str, &str)] = &[
    ("home", "Home"), ("create", "Create"), ("dashboard", "Dashboard"), ("projects", "My videos"),
    ("thumbs", "Thumbnails"), ("photo", "Image editor"), ("board", "Storyboard"), ("settings", "Settings"),
];

// pages with no place of their own in the sidebar: opened by a button, a menu or a job
const SMALL: &[(&str, &str)] = &[
    ("questions", "A few questions"), ("script", "Your script"), ("result", "Your video is ready"), ("copy", "Make a copy"),
    ("translate", "Translate"), ("report", "Report a problem"), ("welcome", "Setup guide"), ("tour", "The tour"),
];
// one place in the app each: opening them again goes to the tab that has them
const ONCE: [&str; 8] = ["projects", "dashboard", "settings", "thumbs", "report", "welcome", "tour", "myvoice"];

// what one tab holds on its pages: kept until the tab closes, so going back shows it as left
#[derive(Default, Clone)]
struct TabPage {
    classic_text: String,
    template: i32,
    look: i32,            // Classic's Style: Normal, Blackboard, Drawing
    straight: bool,       // Classic: no questions, no Storyboard
    job: String,          // the job this tab's page started ("" = none)
    job_state: String,    // "", "waiting", "running", "done", "failed"
    stage: String,
    share: f32,
    spinning: bool,       // a step with no numbers: the bar moves instead of filling
    title: String,
    text: String,
    path: String,
    made_project: String, // the project its last finished job made (Classic: "Open in Storyboard")
    job_kind: String,
    board: board::BoardState,
    thumb: thumb::ThumbState,
    desk: thumb::ThumbState,      // the free thumbnail open on the Thumbnails page
    photo: photo::PhotoState,
    photos: [Vec<photo::Shot>; 2],   // the user's own photos: Classic's, Picture story's
    story: features::StoryTab,
    several: features::Batch,
    promo: features::PromoTab,
    topics: [threed::TopicTab; 2],   // 3D what-if, Explain a topic
    tut: tutorial::TutTab,
    draft: serde_json::Value,   // A few questions and Your script, as the engine last told them
    made: made::MadeTab,
    copy: made::CopyTab,
    words: made::WordsTab,
    tip: first::TipTab,
    need: serde_json::Value,    // what its job asks right now (null = nothing)
    need_pick: i32,
    need_hidden: bool,
    need_clips: Rc<VecModel<NeedClip>>,
}

// a new job in the tab: the job's own fields start over, the page's text and Storyboard stay
fn reset_job(p: &mut TabPage) {
    p.job.clear(); p.job_state.clear(); p.stage.clear(); p.share = 0.0; p.spinning = false;
    p.title.clear(); p.text.clear(); p.path.clear();
}

const TEMPLATES: [&str; 5] = ["None", "Tech tip", "Story", "Top 5", "Motivation"];
const LOOKS: [&str; 3] = ["Normal", "Blackboard", "Drawing"];

struct State {
    pages: Vec<TabPage>,
    history: Vec<Vec<String>>,   // per tab: the pages it went through; the last one is shown
    ids: Vec<u32>,               // per tab: a number that never changes; engine messages use it
    states: Vec<String>,         // per tab: "", "working 40%", "waiting, 2nd in line", "done", "failed"
    current: usize,
    next_tab: u32,
    next_job: u32,
    cards: Vec<Feature>,
    more: Vec<Feature>,
    engine: Option<std::process::ChildStdin>,
    child: Option<std::process::Child>,
    ready: bool,          // the engine said it is there
    file_for: String,            // what the file panel was opened for
    asked: over::Card,           // the card that is open
    asks: std::collections::VecDeque<over::Card>,   // the ones after it
    strip_act: String,
    strips: u32,
    key_at: std::time::Instant,  // the last key pressed: nothing opens by itself while somebody types
    first: first::Shared,
    videos: Rc<VecModel<VideoCard>>,
    recent: Rc<VecModel<VideoCard>>,
    prefs: prefs::PrefState,
    thumbs: [Rc<VecModel<ThumbCard>>; 2],   // the Thumbnails page: wide, tall
    last_board: u32,             // the tab whose Storyboard was opened last
    shared: features::Shared,
    topics: threed::Shared,
    tut_rows: Rc<VecModel<StepRow>>,
}

thread_local! { static STATE: RefCell<Option<State>> = const { RefCell::new(None) }; }

fn with<R>(f: impl FnOnce(&mut State) -> R) -> R {
    STATE.with(|s| f(s.borrow_mut().as_mut().expect("state is set before the window runs")))
}

fn title_of(key: &str, s: &State) -> String {
    if key == "thumbedit" { return "Thumbnail".into(); }
    PAGE_TITLES.iter().chain(SMALL).find(|(k, _)| *k == key).map(|(_, t)| t.to_string())
        .or_else(|| s.cards.iter().chain(&s.more).find(|f| f.key == key).map(|f| f.title.to_string()))
        .unwrap_or_else(|| key.to_string())
}

fn refresh(ui: &StudioWindow, s: &State) {
    let model: Vec<TabData> = s.history.iter().zip(&s.states).map(|(h, st)| TabData {
        title: title_of(h.last().unwrap(), s).into(), state: st.as_str().into(),
    }).collect();
    ui.set_tabs(ModelRc::new(VecModel::from(model)));
    ui.set_current_tab(s.current as i32);
    let h = &s.history[s.current];
    ui.set_page(h.last().unwrap().as_str().into());
    let back = if h.len() > 1 { title_of(&h[h.len() - 2], s) } else { "Create".to_string() };
    ui.set_back_label(back.into());
    let nav = h.iter().rev().find(|k| PAGE_TITLES.iter().any(|(p, _)| p == k)).map(String::as_str).unwrap_or("create");
    ui.set_nav_key(nav.into());
    library::push_states(ui, s);
    front(ui, s);
}

// Every change of the page in front goes through refresh(), so this is the one place that sees it: what belongs to the
// page before it ends, and the new one is filled
thread_local! { static FRONT: RefCell<(u32, String)> = const { RefCell::new((0, String::new())) }; }

fn front(ui: &StudioWindow, s: &State) {
    let now = (s.ids[s.current], s.history[s.current].last().cloned().unwrap_or_default());
    let before = FRONT.with(|f| std::mem::replace(&mut *f.borrow_mut(), now.clone()));
    if before == now { return; }
    let w = ui.as_weak();
    slint::Timer::single_shot(std::time::Duration::ZERO, move || {
        let Some(ui) = w.upgrade() else { return };
        with(|s| {
            made::hush(&ui);
            if before.1 == "myvoice" { let tab = s.ids[s.current]; send(s, tab, "voice_left", serde_json::json!({})); }
            if FRONT.with(|f| *f.borrow() != now) { return; }   // already another one: it has its own turn
            let c = s.current;
            if before.0 != now.0 && s.pages[c].need_hidden { s.pages[c].need_hidden = false; over::push_need(&ui, s); }
            made::shown_page(s, &now.1, if before.0 == now.0 { &before.1 } else { "" });
            first::shown_page(&ui, s, &now.1);
        });
    });
}

// the current tab's page state into the window (on tab change, and when its job reports)
fn push_page(ui: &StudioWindow, s: &State) {
    let p = &s.pages[s.current];
    if ui.get_classic_text() != p.classic_text.as_str() {
        ui.set_classic_text(p.classic_text.as_str().into());
    }
    ui.set_classic_template(p.template);
    ui.set_classic_look(p.look);
    ui.set_classic_straight(p.straight);
    // a job that runs shows on every page of its tab; how it ended only on the page it was started from
    // (and a made video in its own Storyboard)
    let page = s.history[s.current].last().map(String::as_str).unwrap_or("");
    let here = s.busy(s.current) || p.job_kind == page
        || (page == "board" && p.job_state != "written" && !p.made_project.is_empty() && p.board.project == p.made_project && p.job_kind != "several");
    let j = ui.global::<Job>();
    j.set_state(if here { p.job_state.as_str() } else { "" }.into());
    j.set_stage(p.stage.as_str().into());
    j.set_share(p.share);
    j.set_spinning(p.spinning);
    j.set_title(p.title.as_str().into());
    j.set_text(p.text.as_str().into());
    j.set_path(p.path.as_str().into());
    j.set_has_page(made::has_page(p));
    over::push_need(ui, s);
}

// another tab comes to the front
fn select(ui: &StudioWindow, s: &mut State, i: usize) {
    photo::keep(ui, s);
    if i < s.history.len() { s.current = i; }
    push_page(ui, s);
    board::push_all(ui, s);
    refresh(ui, s);
    shown(ui, s, "");
}

// open a page in this tab, or go to the tab that has it; "settings:images" opens that page of Settings
fn go(ui: &StudioWindow, s: &mut State, key: &str) {
    let (key, part) = match key {   // Create's rows whose place is somewhere else
        "aipics" => ("settings", "images"), "writer" => ("settings", "writer"), "both" => ("projects", ""),
        k => k.split_once(':').unwrap_or((k, "")),
    };
    let last = |s: &State, i: usize| s.history[i].last().map(String::as_str) == Some(key);
    if ONCE.contains(&key) && !last(s, s.current) {
        if let Some(i) = (0..s.history.len()).find(|&i| last(s, i)) { s.current = i; }
    }
    let c = s.current;
    photo::keep(ui, s);
    if key == "thumbs" { while s.on_desk(c) { s.history[c].pop(); } }   // from a free thumbnail back to the list
    if s.history[c].last().map(String::as_str) != Some(key) { s.history[c].push(key.into()); }
    if key == "board" && s.pages[c].board.view.is_empty() && !s.pages[c].made_project.is_empty() {
        let pid = s.pages[c].made_project.clone();
        board::show_project(ui, s, &pid);   // the video Classic just made in this tab
    }
    if key == "board" { s.last_board = s.ids[c]; }
    ui.global::<Library>().set_renaming("".into());
    push_page(ui, s);
    board::push_all(ui, s);
    refresh(ui, s);
    shown(ui, s, part);
}

// a page came into view (opened, back, another tab): what it shows is read again
fn shown(ui: &StudioWindow, s: &mut State, part: &str) {
    let (page, tab) = (s.history[s.current].last().cloned().unwrap_or_default(), s.ids[s.current]);
    ui.global::<Looks>().set_open("".into());   // a panel belongs to the page it was opened on
    features::shown(s, &page);
    threed::shown(s, &page);
    tutorial::shown(s, &page);
    match page.as_str() {
        "home" => { send(s, tab, "home", serde_json::json!({})); }
        "projects" => library::load(ui, s),
        "dashboard" => library::load_dash(s),
        "thumbs" => gallery::load(ui, s),
        "photo" => photo::shown(ui, s),
        "thumbedit" => {   // Back to a free thumbnail that was let go: opened again as it was kept
            let folder = s.pages[s.current].desk.folder.clone();
            if s.pages[s.current].desk.gen_no == 0 { send(s, tab, "thumb_desk", serde_json::json!({ "folder": folder })); }
        }
        "settings" => prefs::open(ui, s, part),
        _ => {}
    }
}

// a job was started from tab c's page
fn start_job(ui: &StudioWindow, s: &mut State, c: usize, id: String, kind: &str) {
    if kind != "board" { s.pages[c].made_project.clear(); }   // it makes another one
    let p = &mut s.pages[c];
    reset_job(p);
    p.job = id;
    p.job_kind = kind.into();
    p.job_state = "running".into();
    p.stage = "Starting...".into();
    p.need = serde_json::Value::Null;
    s.states[c] = "starting".into();
    push_page(ui, s);
    refresh(ui, s);
    if c == s.current { card_changed(ui); }
}

// the job's card appeared or grew under the button: the page moves it into view
fn card_changed(ui: &StudioWindow) { let j = ui.global::<Job>(); j.set_news(j.get_news() + 1); }

fn cancel(s: &mut State, job: &str) {
    if job.is_empty() { return; }
    if let Some(pipe) = s.engine.as_mut() {
        use std::io::Write;
        let _ = writeln!(pipe, "{}", serde_json::json!({ "id": job, "cmd": "cancel" })).and_then(|_| pipe.flush());
    }
}

fn close_tab(ui: &StudioWindow, s: &mut State, i: usize) {
    let (tab, job) = (s.ids[i], s.pages[i].job.clone());
    if s.busy(i) { cancel(s, &job); }
    if i == s.current { made::hush(ui); }
    send(s, tab, "board_close", serde_json::json!({}));   // what is open there is saved
    s.history.remove(i);
    s.pages.remove(i);
    s.ids.remove(i);
    s.states.remove(i);
    if s.history.is_empty() {
        add_tab(s, vec!["home".into()]);   // the last tab closed: a fresh Home, never no tab
    }
    if s.current >= i && s.current > 0 {
        s.current -= 1;
    }
    push_page(ui, s);
    board::push_all(ui, s);
    refresh(ui, s);
    shown(ui, s, "");
}

// Classic's Make video straight away; ``place``: the folder and name chosen for it, if any
fn make_classic(ui: &StudioWindow, s: &mut State, c: usize, mut place: serde_json::Value) {
    if s.busy(c) { return; }
    place["text"] = s.pages[c].classic_text.as_str().into();
    place["photos"] = photo::for_job(&s.pages[c].photos[0]);
    place["template"] = TEMPLATES[s.pages[c].template.clamp(0, 4) as usize].into();
    place["picks"] = serde_json::json!({ "style": LOOKS[s.pages[c].look.clamp(0, 2) as usize] });
    place["straight"] = true.into();
    let tab = s.ids[c];
    let id = send(s, tab, "classic", place);
    start_job(ui, s, c, id, "classic");
}

// Explorer with the file chosen: a folder is Windows' own, not a window of this app
fn show_file(path: &str) {
    if !path.is_empty() { let _ = std::process::Command::new("explorer").arg(format!("/select,{path}")).spawn(); }
}

impl State {
    // the page in front of tab i is a free thumbnail in the editor
    fn on_desk(&self, i: usize) -> bool { self.history[i].last().map(String::as_str) == Some("thumbedit") }
    fn thumb(&mut self) -> &mut thumb::ThumbState {
        let c = self.current;
        if self.on_desk(c) { &mut self.pages[c].desk } else { &mut self.pages[c].thumb }
    }
    fn thumb_now(&self) -> &thumb::ThumbState {
        let p = &self.pages[self.current];
        if self.on_desk(self.current) { &p.desk } else { &p.thumb }
    }
    fn busy(&self, i: usize) -> bool { matches!(self.pages[i].job_state.as_str(), "running" | "waiting") }
}

// the file panel's messages: a folder's contents, then the pictures' previews one by one
fn on_files(ui: &StudioWindow, v: &serde_json::Value, kind: &str) {
    let f = ui.global::<Files>();
    if !f.get_open() { return; }
    let list = |x: &serde_json::Value| -> Vec<FileItem> { x.as_array().map(|a| a.iter().map(|n| FileItem {
        name: n[0].as_str().unwrap_or("").into(), path: n[1].as_str().unwrap_or("").into(), ..Default::default() }).collect()).unwrap_or_default() };
    if kind == "files" {
        f.set_path(v["path"].as_str().unwrap_or("").into());
        f.set_up(v["up"].as_str().unwrap_or("").into());
        f.set_note(v["note"].as_str().unwrap_or("").into());
        f.set_places(ModelRc::new(VecModel::from(list(&v["places"]))));
        f.set_folders(ModelRc::new(VecModel::from(list(&v["folders"]))));
        f.set_files(ModelRc::new(VecModel::from(list(&v["files"]))));
        f.set_ticked(0);
    } else {
        let files = f.get_files();
        if let Some(i) = files.iter().position(|x| Some(x.path.as_str()) == v["path"].as_str()) {
            if let (Some(mut row), Some(pic)) = (files.row_data(i), board::picture(v["thumb"].as_str().unwrap_or(""))) {
                row.pic = pic;
                row.has_pic = true;
                files.set_row_data(i, row);
            }
        }
    }
}

fn add_tab(s: &mut State, pages: Vec<String>) {
    s.pages.push(TabPage::default());
    s.history.push(pages);
    s.ids.push(s.next_tab);
    s.states.push(String::new());
    s.next_tab += 1;
}

// one message to the engine: {"id": "j3", "tab": 2, "cmd": ...}; returns the job id
fn send(s: &mut State, tab: u32, cmd: &str, extra: serde_json::Value) -> String {
    s.next_job += 1;
    let id = format!("j{}", s.next_job);
    let mut msg = serde_json::json!({ "id": id, "tab": tab, "cmd": cmd });
    if let (Some(m), Some(x)) = (msg.as_object_mut(), extra.as_object()) {
        m.extend(x.clone());
    }
    if let Some(pipe) = s.engine.as_mut() {
        use std::io::Write;
        if writeln!(pipe, "{msg}").and_then(|_| pipe.flush()).is_err() {
            s.engine = None;   // the engine is gone; the app keeps working, jobs just don't start
        }
    }
    id
}

fn ordinal(n: u64) -> String {
    let end = match (n % 10, n % 100) { (1, x) if x != 11 => "st", (2, x) if x != 12 => "nd", (3, x) if x != 13 => "rd", _ => "th" };
    format!("{n}{end}")
}

// a message from the engine, on the UI thread
fn on_message(ui: &StudioWindow, v: serde_json::Value) {
    let kind = v["type"].as_str().unwrap_or("");
    if kind == "ready" { with(|s| s.ready = true); return; }
    if kind == "update_run" { pack::run_update(&v["command"]); return; }
    if over::on_message(ui, &v, kind) || made::on_message(ui, &v, kind) || first::on_message(ui, &v, kind) { return; }
    if tutorial::on_message(ui, &v, kind) || threed::on_message(ui, &v, kind) { return; }
    if features::on_message(ui, &v, kind) || gallery::on_message(ui, &v, kind) || photo::on_message(ui, &v, kind) { return; }
    if board::on_message(ui, &v, kind) || thumb::on_message(ui, &v, kind) { return; }
    if library::on_message(ui, &v, kind) || prefs::on_message(ui, &v, kind) { return; }
    if matches!(kind, "files" | "file_thumb") { on_files(ui, &v, kind); return; }
    if kind == "result" && v["data"]["greeting"].is_string() {
        let d = &v["data"];
        let home = ui.global::<Home>();
        home.set_greeting(d["greeting"].as_str().unwrap_or("").into());
        home.set_status(d["status"].as_str().unwrap_or("").into());
        let c = &d["continue"];
        home.set_has_continue(c.is_object());
        if c.is_object() {
            home.set_cont_title(c["title"].as_str().unwrap_or("").into());
            home.set_cont_when(c["when"].as_str().unwrap_or("").into());
            home.set_cont_tall(c["tall"].as_bool().unwrap_or(true));
            home.set_cont_project(c["project"].as_str().unwrap_or("").into());
            let pic = c["picture"].as_str().unwrap_or("");
            home.set_cont_pic(if pic.is_empty() { slint::Image::default() }
                              else { slint::Image::load_from_path(std::path::Path::new(pic)).unwrap_or_default() });
        }
        let n = &d["news"];
        home.set_has_news(n.is_object());
        if n.is_object() {
            home.set_news_title(format!("What's new in {}", n["version"].as_str().unwrap_or("")).into());
            home.set_news_line(n["line"].as_str().unwrap_or("").into());
        }
        return;
    }
    if let (Some(tab), Some(id)) = (v["tab"].as_u64(), v["id"].as_str()) {
        with(|s| {
            let Some(i) = s.ids.iter().position(|&t| t as u64 == tab) else { return };
            let p = &mut s.pages[i];
            if p.job != id { return; }
            match kind {
                "waiting" => { p.job_state = "waiting".into(); p.stage = format!("Waiting: {} in line", ordinal(v["place"].as_u64().unwrap_or(2))); }
                "stage" => { p.job_state = "running".into(); p.stage = v["text"].as_str().unwrap_or("").into(); }
                "progress" => { p.job_state = "running".into(); p.share = v["share"].as_f64().unwrap_or(0.0) as f32;
                                if p.share > 0.0 { p.spinning = false; } }
                "spinner" => { p.job_state = "running".into(); p.spinning = v["on"].as_bool().unwrap_or(false); }
                "done" => { p.job_state = "done".into(); p.path = v["paths"][0].as_str().unwrap_or("").into(); }
                "failed" => { p.job_state = "failed".into(); p.title = v["title"].as_str().unwrap_or("It didn't work").into();
                              p.text = v["text"].as_str().unwrap_or("").into(); }
                "cancelled" => reset_job(p),
                "project" => { p.made_project = v["project"].as_str().unwrap_or("").into(); }   // the Storyboard can open it
                _ => {}
            }
            if matches!(kind, "done" | "failed" | "cancelled") { s.pages[i].need = serde_json::Value::Null; features::ended(ui, s, i); }
            if i == s.current { push_page(ui, s); if matches!(kind, "done" | "failed") { card_changed(ui); } }
        });
    }
    let state = match kind {
        "progress" => format!("working {:.0}%", v["share"].as_f64().unwrap_or(0.0) * 100.0),
        "waiting" => format!("{} in line", ordinal(v["place"].as_u64().unwrap_or(1))),
        "done" if v["stopped"].as_bool() == Some(true) => String::new(),   // Several at once, stopped
        "done" => "done".into(),
        "failed" => "failed".into(),
        "cancelled" => String::new(),
        "stage" | "spinner" => "working".into(),   // only replaces "starting" (below): a % stays
        _ => return,
    };
    let Some(tab) = v["tab"].as_u64() else { return };
    with(|s| {
        if let Some(i) = s.ids.iter().position(|&id| id as u64 == tab) {   // the tab may be closed by now
            if s.pages[i].job != v["id"].as_str().unwrap_or("") { return; }   // a picture or a rewrite, not the tab's job
            if state == "working" && s.states[i] != "starting" { return; }
            s.states[i] = state;
            refresh(ui, s);
            let page = s.history[s.current].last().map(String::as_str);
            if matches!(kind, "done" | "failed" | "cancelled") && matches!(page, Some("projects" | "dashboard")) { shown(ui, s, ""); }
            if kind == "done" && v["stopped"].as_bool() != Some(true) { made::done(ui, s, i); }
            else if kind == "failed" && i != s.current {
                let (title, text, tab) = (s.pages[i].title.clone(), s.pages[i].text.clone(), s.ids[i]);
                over::strip(ui, s, false, &title, &text, "Show it", format!("tab:{tab}"));
            }
        }
    });
}

// the Python engine: started with no console window; its errors go to a log in the temp folder
fn start_engine(ui: &StudioWindow) -> Option<(std::process::Child, std::process::ChildStdin)> {
    use std::os::windows::process::CommandExt;
    use std::process::Stdio;
    let log = std::fs::File::create(std::env::temp_dir().join("avs-engine.log")).ok()?;
    let mut child = pack::engine()
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(log)
        .creation_flags(0x0800_0000)   // CREATE_NO_WINDOW: never a console window (hard rule: one window)
        .spawn().ok()?;
    let stdin = child.stdin.take()?;
    let stdout = child.stdout.take()?;
    let w = ui.as_weak();
    std::thread::spawn(move || {
        use std::io::BufRead;
        for line in std::io::BufReader::new(stdout).lines().map_while(Result::ok) {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) {
                let _ = w.upgrade_in_event_loop(move |ui| on_message(&ui, v));
            }
        }
        let _ = w.upgrade_in_event_loop(|ui| { tutorial::gone(&ui); no_engine(&ui); });   // the engine ended
    });
    Some((child, stdin))
}

// it never got as far as "ready": said, or the pages would just stay empty
fn no_engine(ui: &StudioWindow) {
    with(|s| if !s.ready {
        over::strip(ui, s, false, "The app didn't start completely", "The part that makes the videos is missing or was blocked, for example by an antivirus. Install AI Video Studio again.", "", String::new());
    });
}

// --- Windows: dark title bar in the sidebar's colour, and giving the focus back --------------------
#[link(name = "dwmapi")]
unsafe extern "system" { fn DwmSetWindowAttribute(hwnd: isize, attr: u32, value: *const u32, size: u32) -> i32; }
#[link(name = "kernel32")]
unsafe extern "system" { fn GetCurrentProcessId() -> u32; }
#[link(name = "advapi32")]
unsafe extern "system" {
    fn RegGetValueW(hkey: isize, sub: *const u16, value: *const u16, flags: u32, kind: *mut u32,
                    data: *mut std::ffi::c_void, size: *mut u32) -> i32;
}
#[link(name = "user32")]
unsafe extern "system" {
    fn FindWindowExW(parent: isize, after: isize, class: *const u16, title: *const u16) -> isize;
    fn GetWindowThreadProcessId(hwnd: isize, pid: *mut u32) -> u32;
    fn GetForegroundWindow() -> isize;
    fn SetForegroundWindow(hwnd: isize) -> i32;
    fn GetWindowLongPtrW(hwnd: isize, index: i32) -> isize;
    fn SetWindowLongPtrW(hwnd: isize, index: i32, value: isize) -> isize;
    fn SetLayeredWindowAttributes(hwnd: isize, key: u32, alpha: u8, flags: u32) -> i32;
    fn ShowWindow(hwnd: isize, how: i32) -> i32;
}

// our own window: found by title AND by this process, so the installed 5.7 app is never touched
fn own_window() -> isize {
    let wide: Vec<u16> = "AI Video Studio".encode_utf16().chain(Some(0)).collect();
    let mut hwnd = 0;
    loop {
        hwnd = unsafe { FindWindowExW(0, hwnd, std::ptr::null(), wide.as_ptr()) };
        if hwnd == 0 { return 0; }
        let mut pid = 0;
        unsafe { GetWindowThreadProcessId(hwnd, &mut pid); }
        if pid == unsafe { GetCurrentProcessId() } { return hwnd; }
    }
}

// Settings > App: dark or light, at once
fn set_theme(ui: &StudioWindow, dark: bool) {
    ui.global::<Theme>().set_dark(dark);
    title_bar(own_window(), dark);
}

// Settings > App: a little of what is behind the window shows through (5.7's 97%)
fn translucent(on: bool) {
    let hwnd = own_window();
    if hwnd == 0 { return; }
    unsafe {
        let style = GetWindowLongPtrW(hwnd, -20);                              // GWL_EXSTYLE
        if on {
            SetWindowLongPtrW(hwnd, -20, style | 0x80000);                     // WS_EX_LAYERED
            SetLayeredWindowAttributes(hwnd, 0, 247, 2);                       // LWA_ALPHA
        } else if style & 0x80000 != 0 {
            SetLayeredWindowAttributes(hwnd, 0, 255, 2);
            SetWindowLongPtrW(hwnd, -20, style & !0x80000);
        }
    }
}

fn title_bar(hwnd: isize, dark: bool) {
    unsafe {
        let on: u32 = dark as u32;
        DwmSetWindowAttribute(hwnd, 20, &on, 4);                       // DWMWA_USE_IMMERSIVE_DARK_MODE
        let caption: u32 = if dark { 0x00111010 } else { 0x00F0F0F0 }; // the sidebar (COLORREF is BGR)
        DwmSetWindowAttribute(hwnd, 35, &caption, 4);                  // DWMWA_CAPTION_COLOR
    }
}

fn main() -> Result<(), slint::PlatformError> {
    let started = std::time::Instant::now();
    let before = unsafe { GetForegroundWindow() };
    pack::start();
    let ui = StudioWindow::new()?;
    // AVS_THEME=light|dark|system for screenshots; otherwise the saved setting, dark by default
    let saved = std::env::var("APPDATA").ok()
        .and_then(|d| std::fs::read_to_string(format!("{d}\\AIVideoStudio\\settings.json")).ok())
        .and_then(|t| serde_json::from_str::<serde_json::Value>(&t).ok());
    let glass = saved.as_ref().and_then(|v| v["translucent"].as_bool()).unwrap_or(false);
    let saved = saved.and_then(|v| v["theme"].as_str().map(String::from));
    let theme = std::env::var("AVS_THEME").ok().or(saved).unwrap_or_default();
    let dark = match theme.as_str() {
        "light" => false,
        "system" => !windows_light_mode(),
        _ => true,
    };
    ui.global::<Theme>().set_dark(dark);
    let [icons, titles, mono] = pack::fonts();
    ui.global::<Theme>().set_icons(icons.into());
    ui.global::<Theme>().set_title_font(titles.into());
    ui.global::<Theme>().set_mono_font(mono.into());

    let mut state = State {
        pages: vec![], history: vec![], ids: vec![], states: vec![], current: 0, next_tab: 1, next_job: 0,
        cards: ui.get_cards().iter().collect(), more: ui.get_more().iter().collect(), engine: None, child: None, ready: false,
        file_for: String::new(), asked: Default::default(), asks: Default::default(), strip_act: String::new(), strips: 0,
        key_at: started.checked_sub(std::time::Duration::from_secs(9)).unwrap_or(started), first: Default::default(),
        videos: Default::default(), recent: Default::default(), prefs: Default::default(), thumbs: Default::default(), last_board: 0, shared: Default::default(), topics: Default::default(), tut_rows: Default::default(),
    };
    // AVS_TABS="home;create/whatif" opens tabs with these pages (for screenshots); default one Home tab
    let start = std::env::var("AVS_TABS").unwrap_or_else(|_| "home".into());
    for t in start.split(';') {
        add_tab(&mut state, t.split('/').map(String::from).collect());
    }
    refresh(&ui, &state);
    push_page(&ui, &state);
    STATE.with(|s| *s.borrow_mut() = Some(state));

    let w = ui.as_weak();
    ui.on_navigate(move |key| with(|s| go(&w.unwrap(), s, &key)));
    let w = ui.as_weak();
    ui.on_back(move || with(|s| {
        let cur = s.current;
        photo::keep(&w.unwrap(), s);
        if s.history[cur].len() > 1 {
            s.history[cur].pop();
        }
        push_page(&w.unwrap(), s);
        board::push_all(&w.unwrap(), s);
        refresh(&w.unwrap(), s);
        shown(&w.unwrap(), s, "");
    }));
    let w = ui.as_weak();
    ui.on_new_tab(move || with(|s| {
        photo::keep(&w.unwrap(), s);
        add_tab(s, vec!["create".into()]);   // "+" opens a new tab on Create
        s.current = s.history.len() - 1;
        push_page(&w.unwrap(), s);
        board::push_all(&w.unwrap(), s);
        refresh(&w.unwrap(), s);
    }));
    let w = ui.as_weak();
    ui.on_close_tab(move |i| with(|s| {
        let i = i as usize;
        if i >= s.history.len() { return; }
        let ui = w.unwrap();
        let question = format!("close-tab:{}", s.ids[i]);
        if s.busy(i) {
            let text = if matches!(s.pages[i].job_kind.as_str(), "promo" | "whatif" | "explain" | "tutorial") { "A video is being made in this tab. Closing the tab stops it." }
                       else { "A video is being made in this tab. Closing the tab stops it. The script stays in My videos." };
            over::sure(&ui, s, &question, "Stop making this video?", text, "Stop and close");
            return;
        }
        if s.pages[i].tut.unsaved() { over::sure(&ui, s, &question, "Close this tutorial?", "Its recording is deleted: no video was made of it yet.", "Close"); return; }
        if s.pages[i].photo.unsaved() { over::sure(&ui, s, &question, "Close the Image editor?", "The changed pictures you didn't save are let go.", "Close"); return; }
        close_tab(&ui, s, i);
    }));
    let w = ui.as_weak();
    ui.on_select_tab(move |i| with(|s| select(&w.unwrap(), s, i as usize)));
    ui.on_key_used(move || with(|s| s.key_at = std::time::Instant::now()));
    ui.on_classic_edited(move |t| with(|s| { let c = s.current; s.pages[c].classic_text = t.to_string(); }));
    let w = ui.as_weak();
    ui.on_template_picked(move |i| with(|s| {
        let c = s.current;
        s.pages[c].template = i;
        push_page(&w.unwrap(), s);
    }));
    let w = ui.as_weak();
    ui.on_look_picked(move |i| with(|s| { let c = s.current; s.pages[c].look = i; push_page(&w.unwrap(), s); }));
    let w = ui.as_weak();
    ui.on_straight_picked(move |v| with(|s| { let c = s.current; s.pages[c].straight = v; push_page(&w.unwrap(), s); }));
    let w = ui.as_weak();
    ui.on_make_classic(move || with(|s| {
        let c = s.current;
        if matches!(s.pages[c].job_state.as_str(), "running" | "waiting") { return; }
        let ui = w.unwrap();
        if !s.pages[c].straight {   // the questions first; the video is made from the Storyboard
            if s.pages[c].job_kind == "classic" { reset_job(&mut s.pages[c]); push_page(&ui, s); }   // "Can't make it yet" from before
            let p = &s.pages[c];
            let msg = serde_json::json!({ "text": p.classic_text, "photos": photo::for_job(&p.photos[0]),
                                          "template": TEMPLATES[p.template.clamp(0, 4) as usize], "style": LOOKS[p.look.clamp(0, 2) as usize] });
            let tab = s.ids[c];
            send(s, tab, "draft_open", msg);
        } else if s.prefs.ask_save && !s.pages[c].classic_text.trim().is_empty() {
            let (folder, tab) = (s.prefs.folder.clone(), s.ids[c]);
            board::choose_place(&ui, s, "save", &format!("make-classic:{tab}"), "Where should this video be saved?", &folder, "", "Named after what it says", "Make video");
        } else { make_classic(&ui, s, c, serde_json::json!({})); }
    }));
    ui.on_stop_job(move || with(|s| {
        let c = s.current;
        let job = s.pages[c].job.clone();
        cancel(s, &job);
    }));
    ui.on_show_in_folder(move || with(|s| {
        show_file(&s.pages[s.current].path);
    }));

    let w = ui.as_weak();
    ui.on_open_project(move |pid| with(|s| board::show_project(&w.unwrap(), s, &pid)));
    let w = ui.as_weak();
    ui.on_open_made(move || with(|s| {
        let pid = s.pages[s.current].made_project.clone();
        board::show_project(&w.unwrap(), s, &pid);
    }));
    board::connect(&ui);
    thumb::connect(&ui);
    library::connect(&ui);
    prefs::connect(&ui);
    gallery::connect(&ui);
    photo::connect(&ui);
    features::connect(&ui);
    threed::connect(&ui);
    tutorial::connect(&ui);
    over::connect(&ui);
    made::connect(&ui);
    first::connect(&ui);
    let w = ui.as_weak();
    ui.global::<Menu>().on_picked(move |key| with(|s| {
        let ui = w.unwrap();
        let _ = made::picked(&ui, s, &key) || first::picked(&ui, s, &key) || tutorial::picked(&ui, s, &key) || threed::picked(&ui, s, &key) || features::picked(&ui, s, &key) || gallery::picked(&ui, s, &key) || photo::picked(&ui, s, &key) || library::picked(&ui, s, &key) || prefs::picked(&ui, s, &key) || board::picked(&ui, s, &key) || thumb::picked(&ui, s, &key);
    }));
    let w = ui.as_weak();
    ui.global::<Ask>().on_answered(move |yes| with(|s| {
        let ui = w.unwrap();
        let card = std::mem::take(&mut s.asked);
        if yes && !card.copies.is_empty() { ui.invoke_copy_text(card.copies.as_str().into()); }
        let question = if yes { card.question } else { card.no_question };
        if let Some(tab) = question.strip_prefix("close-tab:").and_then(|t| t.parse::<u32>().ok()) {
            if let Some(i) = s.ids.iter().position(|&t| t == tab) { close_tab(&ui, s, i); }
        } else if !question.is_empty() && !over::run(&ui, s, &question) && !photo::answered(&ui, s, &question) { thumb::answered(&ui, s, &question); }
        over::next(&ui, s);
    }));
    let w = ui.as_weak();
    ui.global::<Files>().on_go(move |path| with(|s| {
        let kind = w.unwrap().global::<Files>().get_kind();
        board::ask(s, "files", serde_json::json!({ "kind": kind.as_str(), "path": path.as_str() }));
    }));
    let w = ui.as_weak();
    ui.global::<Files>().on_chosen(move |path, name| with(|s| {   // a folder, or a folder and a name
        let (ui, why) = (w.unwrap(), std::mem::take(&mut s.file_for));
        if features::chosen(s, &why, &path) || prefs::chosen(&ui, s, &why, &path, &name) || gallery::chosen(&ui, s, &why, &path, &name) || photo::chosen(s, &why, &path, &name) { return; }
        let Some((what, Ok(tab))) = why.split_once(':').map(|(a, t)| (a, t.parse::<u32>())) else { return };
        let Some(c) = s.ids.iter().position(|&t| t == tab) else { return };
        let place = serde_json::json!({ "save_to": path.as_str(), "save_name": name.trim() });
        match what { "make-board" => board::make_in(&ui, s, c, place), "make-classic" => make_classic(&ui, s, c, place),
                     "make-story" => features::make_story(&ui, s, c, place), "make-promo" => features::make_promo(&ui, s, c, place),
                     "make-whatif" => threed::make(&ui, s, c, 0, place), "make-explain" => threed::make(&ui, s, c, 1, place),
                     "make-tutorial" => tutorial::make(&ui, s, c, place), _ => {} }
    }));
    let w = ui.as_weak();
    ui.global::<Files>().on_picked(move |path| with(|s| {
        let (ui, why) = (w.unwrap(), s.file_for.clone());
        if features::files(s, &why, &[path.to_string()]) || photo::file(&ui, s, &why, &path) { return; }
        if why == "script" { board::ask(s, "read_script", serde_json::json!({ "path": path.as_str() })); }
        else if why == "pref-music" { prefs::chosen(&ui, s, "pref-music", &path, ""); }
        else { thumb::file(&ui, s, &why, &path); }
    }));
    let w = ui.as_weak();
    ui.global::<Files>().on_tick(move |i| {
        let ui = w.unwrap();
        let (f, i) = (ui.global::<Files>(), i as usize);
        let files = f.get_files();
        if let Some(mut row) = files.row_data(i) { row.on = !row.on; files.set_row_data(i, row); }
        f.set_ticked(files.iter().filter(|x| x.on).count() as i32);
    });
    let w = ui.as_weak();
    ui.global::<Files>().on_add_ticked(move || with(|s| {
        let paths: Vec<String> = w.unwrap().global::<Files>().get_files().iter().filter(|x| x.on).map(|x| x.path.to_string()).collect();
        let why = s.file_for.clone();
        if !paths.is_empty() { features::files(s, &why, &paths); }
    }));
    let w = ui.as_weak();
    ui.on_escape(move || {   // closes what is open over the page, the last one first
        let ui = w.unwrap();
        let l = ui.global::<Library>();
        let (q, m, f) = (ui.global::<Ask>(), ui.global::<Menu>(), ui.global::<Files>());
        if q.get_open() { q.set_open(false); q.invoke_answered(false); } else if m.get_open() { m.set_open(false); }
        else if f.get_open() { f.set_open(false); } else if over::escape(&ui) {} else if !l.get_renaming().is_empty() { l.set_renaming("".into()); } else { return false; }
        true
    });

    // AVS_POS=x,y,w,h places the window (screenshots on the second screen)
    if let Ok(pos) = std::env::var("AVS_POS") {
        let v: Vec<i32> = pos.split(',').filter_map(|s| s.trim().parse().ok()).collect();
        if v.len() == 4 {
            ui.window().set_position(slint::PhysicalPosition::new(v[0], v[1]));
            ui.window().set_size(slint::PhysicalSize::new(v[2] as u32, v[3] as u32));
        }
    }
    // the first frame on screen: how long the start took (AVS_TIMING=file)
    let timing = std::env::var("AVS_TIMING").ok();
    let first = Rc::new(std::cell::Cell::new(true));
    // the engine starts once the window is on screen, so Python never delays the first frame
    let begin: Rc<dyn Fn()> = Rc::new({ let w = ui.as_weak(); move || begin(&w.unwrap()) });
    // drawn by the processor (no OpenGL: a virtual PC, a remote one) there is no "first frame" to hear of
    slint::Timer::single_shot(std::time::Duration::from_millis(1500), { let (first, begin) = (first.clone(), begin.clone()); move || if first.replace(false) { begin(); } });
    ui.window().set_rendering_notifier(move |state, api| {
        if matches!(state, slint::RenderingState::RenderingSetup) && pack::window_chip(api) { std::process::exit(0); }
        if matches!(state, slint::RenderingState::AfterRendering) && first.replace(false) {
            if let Some(file) = &timing {
                let _ = std::fs::write(file, format!("first_frame_ms {}\n", started.elapsed().as_millis()));
            }
            let begin = begin.clone();
            slint::Timer::single_shot(std::time::Duration::ZERO, move || begin());
        }
    }).ok();

    ui.show()?;
    // the window only exists once the event loop runs: look for it until it's there. For screenshots
    // (AVS_GIVE_FOCUS_BACK) keep handing the focus back for 2 s: Windows gives a new program the focus.
    let timer = slint::Timer::default();
    let ticks = std::cell::Cell::new(0);
    let painted = std::cell::Cell::new(false);
    let give_back = std::env::var("AVS_GIVE_FOCUS_BACK").is_ok();
    timer.start(slint::TimerMode::Repeated, std::time::Duration::from_millis(20), {
        let timer_ptr: *const slint::Timer = &timer;
        move || {
            ticks.set(ticks.get() + 1);
            let hwnd = own_window();
            if hwnd != 0 && !painted.replace(true) {
                title_bar(hwnd, dark);
                if glass { translucent(true); }
                if std::env::var("AVS_POS").is_err() || std::env::var("AVS_FIT").is_ok() { bar::fit(hwnd); }   // placed by hand: only when asked
            }
            if give_back && before != 0 && hwnd != 0 && unsafe { GetForegroundWindow() } == hwnd {
                unsafe { SetForegroundWindow(before); }
            }
            if (painted.get() && !give_back) || ticks.get() > 150 {
                unsafe { (*timer_ptr).stop(); }
            }
        }
    });
    // AVS_STEPS="navigate:create,navigate:whatif,back,new-tab,close-tab:0,select-tab:1": the same calls a
    // click makes, one every 150 ms, so navigation can be checked without moving the mouse
    let steps: std::collections::VecDeque<String> = std::env::var("AVS_STEPS").unwrap_or_default()
        .split(',').filter(|x| !x.is_empty()).map(String::from).collect();
    let steps = RefCell::new(steps);
    let driver = slint::Timer::default();
    let w = ui.as_weak();
    driver.start(slint::TimerMode::Repeated, std::time::Duration::from_millis(150), move || {
        let Some(step) = steps.borrow_mut().pop_front() else { return };
        let ui = w.unwrap();
        // "free": the next step waits until the page is done with its work, however long that takes
        if step == "free" && (with(|s| s.busy(s.current)) || ui.global::<Tut>().get_busy() != "" || ui.global::<Draft>().get_busy() != ""
            || ui.global::<Words>().get_busy() || ui.global::<Voice>().get_busy() || ui.global::<Tip>().get_busy()) { steps.borrow_mut().push_front(step); return; }
        let (name, arg) = step.split_once(':').unwrap_or((step.as_str(), ""));
        match name {
            "navigate" => ui.invoke_navigate(arg.into()),
            "back" => ui.invoke_back(),
            "new-tab" => ui.invoke_new_tab(),
            "close-tab" => ui.invoke_close_tab(arg.parse().unwrap_or(0)),
            "select-tab" => ui.invoke_select_tab(arg.parse().unwrap_or(0)),
            "msg" => if let Some(v) = std::fs::read_to_string(arg).ok().and_then(|t| serde_json::from_str(&t).ok()) { on_message(&ui, v); },   // as if the engine said it
            "look" => ui.invoke_look_picked(arg.parse().unwrap_or(0)),
            "straight" => ui.invoke_straight_picked(arg == "on"),
            "small" => { let (k, v) = arg.split_once('=').unwrap_or((arg, "")); small_step(&ui, k, v); }
            "set-text" => { ui.set_classic_text(arg.into()); ui.invoke_classic_edited(arg.into()); }
            "template" => ui.invoke_template_picked(arg.parse().unwrap_or(0)),
            "make" => ui.invoke_make_classic(),
            "stop" => ui.invoke_stop_job(),
            "open" => ui.invoke_open_project(arg.into()),
            "scene" => ui.global::<Board>().invoke_select(arg.parse().unwrap_or(0)),
            "toggle" => ui.global::<Board>().invoke_toggle(arg.parse().unwrap_or(0)),
            "board-tab" => ui.global::<Board>().invoke_pick_tab(arg.parse().unwrap_or(0)),
            "prefs" => ui.global::<Prefs>().invoke_open(arg.into()),
            "update" => ui.set_update_text(arg.into()),
            "gallery" => { let k = format!("gallery:{arg}"); ui.global::<Menu>().invoke_picked(k.into()); }
            "pick" => ui.global::<Files>().invoke_picked(arg.into()),
            "photo-file" => ui.global::<Photo>().invoke_open_file(),
            "story-text" => { ui.global::<Story>().set_text(arg.into()); ui.global::<Story>().invoke_edited("text".into(), arg.into()); }
            "story" => { let (k, v) = arg.split_once('=').unwrap_or((arg, "")); match k {
                "must" | "ending" => { let g = ui.global::<Story>(); if k == "must" { g.set_must(v.into()); } else { g.set_ending(v.into()); } g.invoke_edited(k.into(), v.into()); g.invoke_left(k.into()); }
                "look" => ui.global::<Story>().invoke_pick_look(v.parse().unwrap_or(0)), "style" => ui.global::<Story>().invoke_pick_style(v.parse().unwrap_or(0)),
                "make" => ui.global::<Story>().invoke_make(), _ => ui.global::<Story>().invoke_flip(k.into(), v == "on") } }
            "several" => { let g = ui.global::<Several>(); if arg == "make" { g.invoke_make(); } else { let t = arg.replace('|', "\n\n"); g.set_text(t.as_str().into()); g.invoke_edited(t.into()); } }
            "promo" => ui.global::<Promo>().invoke_act(arg.into()),
            "promo-line" => { let (i, t) = arg.split_once('=').unwrap_or(("0", "")); let i = i.parse().unwrap_or(0); let m = ui.global::<Promo>().get_lines();
                if let Some(mut l) = m.row_data(i) { l.text = t.into(); m.set_row_data(i, l); } ui.global::<Promo>().invoke_edited(i as i32, false, t.into()); }
            "promo-pick" => { let (k, v) = arg.split_once('=').unwrap_or((arg, "0")); ui.global::<Promo>().invoke_pick(k.into(), v.parse().unwrap_or(0.0)); }
            "promo-make" => ui.global::<Promo>().invoke_make(),
            "topic" => { let (k, v) = arg.split_once('=').unwrap_or((arg, "")); let g = ui.global::<Topic>(); match k {
                "text" => g.invoke_example(v.into()), "write" => g.invoke_write(), "make" => g.invoke_make(), "open" => g.invoke_open(v.into()),
                _ => g.invoke_pick(k.into(), v.parse().unwrap_or(0)) } }
            "looks" => { let (k, v) = arg.split_once('=').unwrap_or((arg, "")); let g = ui.global::<Looks>(); match k {
                "search" => { g.set_query(v.into()); g.invoke_search(v.into()); } "pick" => g.invoke_pick(v.into()), "surface" => g.invoke_pick_surface(v.into()),
                "auto" => g.invoke_auto(), _ => g.invoke_use() } }
            "tut" => { let (k, v) = arg.split_once('=').unwrap_or((arg, "")); let g = ui.global::<Tut>(); match k {
                "title" | "steps" => { let v = v.replace('|', ", "); if k == "title" { g.set_title(v.as_str().into()); } else { g.set_steps(v.as_str().into()); } g.invoke_edited(k.into(), v.into()); }
                "make" => g.invoke_make(), "cursor" | "shape" | "voice" | "music" => g.invoke_pick(k.into(), v.parse().unwrap_or(0)),
                "app" => { let m = with(|s| tutorial::window_named(s, v)); ui.global::<Menu>().invoke_picked(m.into()); }
                "word" => { let r = g.get_rows().row_data(0).unwrap_or_default(); g.invoke_word(r.key, v.into()); }
                "delete" => { let r = g.get_rows().row_data(v.parse().unwrap_or(0)).unwrap_or_default(); g.invoke_delete(r.key); }
                _ => g.invoke_act(k.into()) } }
            "press" => ui.global::<Bar>().invoke_press(arg.into()),
            "bar-move" => ui.global::<Bar>().invoke_move(),
            "menu" => ui.global::<Menu>().invoke_picked(arg.into()),
            "tick" => ui.global::<Files>().invoke_tick(arg.parse().unwrap_or(0)),
            "add-ticked" => { ui.global::<Files>().set_open(false); ui.global::<Files>().invoke_add_ticked(); }
            "choose-folder" => { ui.global::<Files>().set_open(false); ui.global::<Files>().invoke_chosen(arg.into(), "".into()); }
            // the window draws itself into a file (width, height, pixels): works while the PC is locked
            "shot" => if let Ok(b) = ui.window().take_snapshot() {
                let mut raw = [b.width().to_le_bytes(), b.height().to_le_bytes()].concat();
                raw.extend(b.as_slice().iter().flat_map(|p| [p.r, p.g, p.b, p.a]));
                let _ = std::fs::write(arg, raw);
            },
            "own-change" => ui.global::<Own>().invoke_change(arg.parse().unwrap_or(0)),
            "photo-use" => ui.global::<Photo>().invoke_use_it(),
            "own-add" => ui.global::<Own>().invoke_add(),
            "close-files" => ui.global::<Files>().set_open(false),
            "try-save" => ui.global::<Prefs>().invoke_try_save(),
            "act" => ui.global::<Prefs>().invoke_act(arg.into()),
            "video" => ui.global::<Menu>().invoke_picked(format!("video:{arg}").into()),
            "ask-no" | "ask-yes" => { ui.global::<Ask>().set_open(false); ui.global::<Ask>().invoke_answered(name == "ask-yes"); }
            "board-make" => ui.global::<Board>().invoke_make(),
            "click" | "dbl" | "rclick" | "drag" | "wheel" | "hover" | "key" | "type" => real_input(&ui, name, arg),
            _ => {}
        }
    });
    // closing ends the app right here, not when the loop hears of it: a program that closes all of its windows also takes
    // the hidden one the loop is told through, and the app (and a recording) went on with no window
    ui.window().on_close_requested(|| { the_end(); std::process::exit(0) });
    slint::run_event_loop()?;
    the_end();
    Ok(())
}

// the window is there: now the engine, and what the first page shows
fn begin(ui: &StudioWindow) {
    let engine = start_engine(ui);
    if engine.is_none() { no_engine(ui); }
    with(|s| {
        if let Some((child, stdin)) = engine {
            s.engine = Some(stdin);
            s.child = Some(child);
        }
        let tab = s.ids[s.current];
        send(s, tab, "start", serde_json::json!({}));
        shown(ui, s, "");
        FRONT.with(|f| *f.borrow_mut() = Default::default());   // the first page asks again: nobody was there to answer
        front(ui, s);
        if std::env::var("AVS_TABS").is_err() { send(s, tab, "first", serde_json::json!({})); }   // the tour, What's new
        if s.history[s.current].last().map(String::as_str) != Some("home") { send(s, tab, "home", serde_json::json!({})); }
    });
}

fn the_end() {
    made::end_child();   // a video that plays
    unsafe { ShowWindow(own_window(), 0); }   // gone at once; the rest takes a moment
    with(features::keep);
    let child = STATE.with(|s| s.borrow_mut().take()).and_then(|s| s.child);   // drops the engine's input: it quits
    if let Some(mut c) = child {   // it saves what was typed last and stops its jobs; if it hangs, it goes: no python left behind
        for _ in 0..160 {
            if matches!(c.try_wait(), Ok(Some(_))) { return; }
            std::thread::sleep(std::time::Duration::from_millis(50));
        }
        let _ = c.kill();
    }
}

// for tests: the small pages' buttons, "small:draft=write"
fn small_step(ui: &StudioWindow, what: &str, v: &str) {
    let (a, n) = v.split_once('~').map(|(a, n)| (a, n.parse().unwrap_or(0))).unwrap_or((v, 0));
    match what {
        "draft" => ui.global::<Draft>().invoke_act(v.into()),
        "draft-pick" => ui.global::<Draft>().invoke_pick(a.into(), n),
        "draft-back" => ui.global::<Draft>().invoke_put_back(v.parse().unwrap_or(0)),
        "made" => ui.global::<Made>().invoke_act(v.into()),
        "made-pick" => ui.global::<Made>().invoke_pick(v.parse().unwrap_or(0)),
        "made-copy" => ui.global::<Made>().invoke_copy(v.into()),
        "wish" => { ui.global::<Made>().set_wish(v.into()); ui.global::<Made>().invoke_edited(v.into()); }
        "see" => ui.global::<Job>().invoke_see(),
        "result" => with(|s| {   // as if this tab had just made that video
            let c = s.current;
            let p = &mut s.pages[c];
            (p.job_kind, p.job_state, p.made_project) = ("classic".into(), "done".into(), v.into());
            made::open(ui, s, c);
        }),
        "report" => ui.global::<Job>().invoke_report(),
        "answer" => ui.global::<Job>().invoke_answer(),
        "shape" => ui.global::<Copy>().invoke_pick_shape(v.parse().unwrap_or(0)),
        "copy" => ui.global::<Copy>().invoke_make(v == "make"),
        "words" => if v == "stop" { ui.global::<Words>().invoke_stop() } else { ui.global::<Words>().invoke_go() },
        "key" => { let g = ui.global::<Keys>().get_rows(); if let Some(mut r) = g.row_data(n as usize) { r.value = a.into(); g.set_row_data(n as usize, r); } }
        "key-test" => ui.global::<Keys>().invoke_test(v.parse().unwrap_or(0)),
        "key-save" => ui.global::<Keys>().invoke_save(),
        "key-skip" => ui.global::<Keys>().invoke_skip(),
        "tour" => if v == "done" { ui.global::<Tour>().invoke_done() } else { ui.global::<Tour>().set_at(v.parse().unwrap_or(0)) },
        "voice" => ui.global::<Voice>().invoke_act(v.into()),
        "tip" => match v { "record" => ui.global::<Tip>().invoke_record(), "stop" => ui.global::<Tip>().invoke_stop(), "list" => ui.global::<Tip>().invoke_list(),
                           t => { ui.global::<Tip>().set_text(t.into()); ui.global::<Tip>().invoke_edited(t.into()); } },
        "tip-search" => { ui.global::<Tips>().set_query(v.into()); ui.global::<Tips>().invoke_search(v.into()); }
        "tip-pick" => { ui.global::<Tips>().set_open(false); ui.global::<Tips>().invoke_picked(v.into()); }
        "news" => ui.global::<News>().set_open(v != "off"),
        "need" => match a { "pick" => ui.global::<Need>().invoke_pick(n), "next" => ui.global::<Need>().invoke_next(n, 1), "hide" => ui.global::<Need>().invoke_hide(),
                            "done" => ui.global::<Need>().invoke_done(), _ => ui.global::<Need>().invoke_cancel() },
        "strip" => { ui.global::<Strip>().set_open(false); if v == "act" { ui.global::<Strip>().invoke_act(); } }
        "esc" => { ui.invoke_escape(); }
        _ => {}
    }
}

// for tests: the same events the mouse and keyboard give, so covered buttons and broken drags show.
// click:x;y  dbl:x;y  drag:x;y;x2;y2  wheel:x;y;dy  type:words  key:ctrl+z
fn real_input(ui: &StudioWindow, name: &str, arg: &str) {
    use slint::platform::{Key, PointerEventButton as B, WindowEvent as E};
    let go = |e| ui.window().dispatch_event(e);
    let n: Vec<f32> = arg.split(';').filter_map(|x| x.parse().ok()).collect();
    let at = |i: usize| slint::LogicalPosition::new(n.get(i).copied().unwrap_or(0.0), n.get(i + 1).copied().unwrap_or(0.0));
    let button = if name == "rclick" { B::Right } else { B::Left };
    match name {
        "click" | "rclick" | "dbl" => for _ in 0..if name == "dbl" { 2 } else { 1 } {
            go(E::PointerMoved { position: at(0) });
            go(E::PointerPressed { position: at(0), button });
            go(E::PointerReleased { position: at(0), button });
        },
        "hover" => go(E::PointerMoved { position: at(0) }),
        "drag" => {
            let (a, z) = (at(0), at(2));
            go(E::PointerMoved { position: a });
            go(E::PointerPressed { position: a, button });
            for i in 1..=8 {
                let t = i as f32 / 8.0;
                go(E::PointerMoved { position: slint::LogicalPosition::new(a.x + (z.x - a.x) * t, a.y + (z.y - a.y) * t) });
            }
            go(E::PointerReleased { position: z, button });
        }
        "wheel" => go(E::PointerScrolled { position: at(0), delta_x: 0.0, delta_y: n.get(2).copied().unwrap_or(0.0) }),
        "type" => for ch in arg.chars() { let t: slint::SharedString = ch.into(); go(E::KeyPressed { text: t.clone() }); go(E::KeyReleased { text: t }); },
        _ => {
            let keys: Vec<slint::SharedString> = arg.split('+').map(|k| match k {
                "ctrl" => Key::Control.into(), "shift" => Key::Shift.into(), "alt" => Key::Alt.into(), "enter" => Key::Return.into(),
                "esc" => Key::Escape.into(), "del" => Key::Delete.into(), "back" => Key::Backspace.into(), "tab" => Key::Tab.into(),
                "left" => Key::LeftArrow.into(), "right" => Key::RightArrow.into(), "up" => Key::UpArrow.into(), "down" => Key::DownArrow.into(), "home" => Key::Home.into(),
                other => other.into() }).collect();
            for k in &keys { go(E::KeyPressed { text: k.clone() }); }
            for k in keys.iter().rev() { go(E::KeyReleased { text: k.clone() }); }
        }
    }
}

// Windows' "app mode" (Settings > Personalisation > Colours): 1 = light. Read directly, no console.
fn windows_light_mode() -> bool {
    let key: Vec<u16> = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize".encode_utf16().chain(Some(0)).collect();
    let name: Vec<u16> = "AppsUseLightTheme".encode_utf16().chain(Some(0)).collect();
    let mut value: u32 = 0;
    let mut size: u32 = 4;
    let ok = unsafe {
        RegGetValueW(0x80000001u32 as i32 as isize /* HKEY_CURRENT_USER, sign-extended */, key.as_ptr(), name.as_ptr(), 0x10 /* RRF_RT_REG_DWORD */,
                     std::ptr::null_mut(), &mut value as *mut u32 as *mut _, &mut size)
    };
    ok == 0 && value == 1
}

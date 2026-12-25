// The Tutorial page on the app's side: what a tab holds, the recorded steps, and what the bar shows (bar.rs moves the
// window). The engine (tutorials.py) checks the app to show, records it and makes the video.
use crate::*;
use serde_json::{json, Value};

#[derive(Clone)]
pub struct TutTab {
    state: Value,          // the engine's words about the windows, the check and what it is doing
    title: String,
    steps: String,
    cursor: i32,
    shape: i32,
    voice: bool,
    music: bool,
    rows: Vec<StepRow>,
    recorded: bool,
    made: bool,
    info: String,
    ok: bool,
    words: String,
}
impl Default for TutTab {
    fn default() -> Self {
        TutTab { state: Value::Null, title: String::new(), steps: String::new(), cursor: 0, shape: 0, voice: true, music: true, rows: vec![],
                 recorded: false, made: false, info: String::new(), ok: false, words: String::new() }
    }
}
impl TutTab { pub fn unsaved(&self) -> bool { self.recorded && !self.made } }

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) -> String { let tab = s.ids[s.current]; send(s, tab, cmd, extra) }

pub fn push(ui: &StudioWindow, s: &State) {
    let (g, p) = (ui.global::<Tut>(), &s.pages[s.current].tut);
    let v = &p.state;
    let now = v["hwnd"].as_i64().unwrap_or(0).to_string();
    let app = v["windows"].as_array().into_iter().flatten().find(|w| text(&w[0]) == now).map(|w| text(&w[1]));
    let name = app.unwrap_or(if v.is_null() { "Looking..." } else { "No window found" });
    g.set_app(if name.chars().count() > 56 { name.chars().take(55).collect::<String>().trim_end().to_string() + "…" } else { name.into() }.into());
    g.set_has_app(app.is_some());
    g.set_busy(text(&v["busy"]).into());
    g.set_note(text(&v["note"]).into());
    g.set_tone(text(&v["tone"]).into());
    g.set_near(v["near"] == true);
    g.set_lines(ModelRc::new(VecModel::from(v["lines"].as_array().map(|a| a.iter().map(|l| CheckLine { kind: text(&l[0]).into(), text: text(&l[1]).into() })
        .collect::<Vec<_>>()).unwrap_or_default())));
    if g.get_title() != p.title.as_str() { g.set_title(p.title.as_str().into()); }
    if g.get_steps() != p.steps.as_str() { g.set_steps(p.steps.as_str().into()); }
    g.set_cursor(p.cursor);
    g.set_shape(p.shape);
    g.set_voice(p.voice);
    g.set_music(p.music);
    g.set_recorded(p.recorded);
    g.set_info(p.info.as_str().into());
    g.set_ok(p.ok);
    g.set_words(p.words.as_str().into());
    board::sync(&s.tut_rows, p.rows.clone());
}

pub fn shown(s: &mut State, page: &str) { if page == "tutorial" { tell(s, "tut_open", json!({ "pid": std::process::id() })); } }

fn picks(p: &TutTab) -> Value { json!({ "title": p.title, "cursor": p.cursor, "shape": p.shape, "voice": p.voice, "music": p.music }) }
fn look(s: &mut State) { let p = &s.pages[s.current].tut; if p.recorded { let m = picks(p); tell(s, "tut_look", m); } }

// --- from the engine -------------------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    if kind != "tut" && !kind.starts_with("tut_") { return false; }
    match kind {   // the bar: the window itself
        "tut_shrink" => { bar::enter(ui, v["tab"].as_u64().unwrap_or(0) as u32, text(&v["hwnd"]).parse().unwrap_or(0), v["height"].as_i64().unwrap_or(60) as i32); return true; }
        "tut_move" => { bar::move_over(); return true; }
        "tut_on" => { bar::over_window(text(&v["hwnd"]).parse().unwrap_or(0)); return true; }
        "tut_over" => { bar::leave(ui); return true; }
        "tut_bar" => {
            let g = ui.global::<Bar>();
            g.set_head(text(&v["head"]).into());
            g.set_text(text(&v["text"]).into());
            g.set_line(text(&v["line"]).into());
            g.set_dot(v["dot"].as_bool().unwrap_or(false));
            let new: Vec<BarButton> = v["buttons"].as_array().into_iter().flatten().map(|b| BarButton { key: text(&b[0]).into(), text: text(&b[1]).into(), kind: text(&b[2]).into() }).collect();
            if g.get_buttons().iter().collect::<Vec<_>>() != new { g.set_buttons(ModelRc::new(VecModel::from(new))); }   // the clock ticks: a button being pressed stays
            return true;
        }
        _ => {}
    }
    with(|s| {
        let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
        let mine = s.pages[i].job == text(&v["id"]);
        let p = &mut s.pages[i].tut;
        match kind {
            "tut" => {   // an answer at the end of the page is moved into view; one by the steps' links is in view
                let news = text(&v["tone"]) != "" && v["near"] != true && v["note"] != p.state["note"] && text(&v["note"]) != "";
                p.state = v.clone();
                if news && i == s.current { to_end(ui); }
            }
            "tut_voice" => {
                let (g, ok) = (ui.global::<Tut>(), v["ok"].as_bool().unwrap_or(false));
                g.set_voice_ok(ok);
                g.set_voice_why(text(&v["why"]).into());
            }
            "tut_suggested" => p.steps = text(&v["text"]).into(),
            "tut_steps" => {
                let new = v["new"].as_bool().unwrap_or(false);
                let old = if new { vec![] } else { std::mem::take(&mut p.rows) };
                p.rows = v["rows"].as_array().into_iter().flatten().map(|r| {
                    let was = old.iter().find(|o| o.key == text(&r[0]));
                    StepRow { key: text(&r[0]).into(), text: text(&r[1]).into(), guessed: r[2].as_bool().unwrap_or(false),
                              pic: was.map(|o| o.pic.clone()).unwrap_or_default(), has_pic: was.is_some_and(|o| o.has_pic) }
                }).collect();
                p.info = text(&v["info"]).into();
                p.ok = v["ok"].as_bool().unwrap_or(false);
                p.recorded = true;
                if new { p.made = false; p.words.clear(); }
            }
            "tut_thumb" => if let (Some(r), Some(pic)) = (p.rows.iter_mut().find(|r| r.key == text(&v["key"])), board::picture(text(&v["path"]))) { r.pic = pic; r.has_pic = true; },
            "tut_made" if mine => { p.words = text(&v["words"]).into(); p.made = true; }
            _ => return,
        }
        if i == s.current { push(ui, s); }
    });
    true
}

// the page goes to its end, where the note, the steps' last rows and the buttons are
pub fn to_end(ui: &StudioWindow) { let g = ui.global::<Tut>(); g.set_news(g.get_news() + 1); }

// the engine is gone: nothing is recorded or made any more. The window comes back, and what was going on says so
pub fn gone(ui: &StudioWindow) {
    const WHY: &str = "The part of the app that makes videos stopped. Close the app and open it again, then try once more.";
    bar::leave(ui);
    with(|s| {
        for i in 0..s.pages.len() {
            if s.busy(i) {
                let p = &mut s.pages[i];
                (p.job_state, p.title, p.text) = ("failed".into(), "It stopped before it was done".into(), WHY.into());
                s.states[i] = "failed".into();
            }
            let v = &mut s.pages[i].tut.state;
            if text(&v["busy"]) != "" { v["busy"] = "".into(); v["note"] = WHY.into(); v["tone"] = "bad".into(); v["near"] = false.into(); if i == s.current { to_end(ui); } }
        }
        made::gone(s, WHY);
        first::gone(s, WHY);
        refresh(ui, s);
        push_page(ui, s);
        board::push_all(ui, s);
        card_changed(ui);
    });
}

// a step being typed in counts too: pressing a button doesn't take the cursor out of its box
fn flush(s: &mut State) {
    let c = s.current;
    let typed: Vec<StepRow> = s.tut_rows.iter().filter(|r| s.pages[c].tut.rows.iter().any(|o| o.key == r.key && o.text != r.text)).collect();
    for r in typed {
        if let Some(o) = s.pages[c].tut.rows.iter_mut().find(|o| o.key == r.key) { o.text = r.text.clone(); }
        tell(s, "tut_word", json!({ "key": r.key.as_str(), "text": r.text.as_str() }));
    }
}

// for tests: the menu key of the window whose name has these words
pub fn window_named(s: &State, name: &str) -> String {
    s.pages[s.current].tut.state["windows"].as_array().into_iter().flatten().find(|w| text(&w[1]).contains(name)).map(|w| format!("tutwin:{}", text(&w[0]))).unwrap_or_default()
}

pub fn make(ui: &StudioWindow, s: &mut State, c: usize, mut place: Value) {
    if s.busy(c) { return; }
    let more = picks(&s.pages[c].tut);
    for (k, v) in more.as_object().unwrap() { place[k] = v.clone(); }
    s.pages[c].tut.words.clear();
    let tab = s.ids[c];
    let id = send(s, tab, "tutorial", place);
    start_job(ui, s, c, id, "tutorial");
    push(ui, s);
}

pub fn picked(_ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some(hwnd) = key.strip_prefix("tutwin:") else { return false };
    tell(s, "tut_pick", json!({ "hwnd": hwnd }));
    true
}

pub fn connect(ui: &StudioWindow) {
    macro_rules! on {
        ($g:ident, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    let g = ui.global::<Tut>();
    g.set_rows(ModelRc::from(with(|s| s.tut_rows.clone())));
    on!(g, on_act, |_ui, s, what| {
        let c = s.current;
        let p = &s.pages[c].tut;
        let pid = std::process::id();
        let steps = json!({ "title": p.title, "steps": p.steps, "pid": pid, "auto": what == "auto" });
        match what.as_str() {
            "refresh" => { tell(s, "tut_refresh", json!({ "pid": pid })); }
            "check" => { tell(s, "tut_check", json!({})); }
            "suggest" => { tell(s, "tut_suggest", steps); }
            "stop-suggest" => { tell(s, "tut_stop", json!({})); }
            "record" | "auto" => { tell(s, "tut_start", steps); }
            "play" => { let path = s.pages[c].path.clone(); tell(s, "play_file", json!({ "path": path })); }
            _ => {}
        }
    });
    on!(g, on_app_menu, |ui, s, x, y| {
        let v = &s.pages[s.current].tut.state;
        let now = v["hwnd"].as_i64().unwrap_or(0).to_string();
        let items: Vec<MenuItem> = v["windows"].as_array().into_iter().flatten().map(|w| {
            let pic = board::picture(text(&w[3]));
            MenuItem { key: format!("tutwin:{}", text(&w[0])).into(), text: text(&w[1]).into(), glyph: "\u{e737}".into(), checked: text(&w[0]) == now,
                       has_pic: pic.is_some(), pic: pic.unwrap_or_default(), ..Default::default() }
        }).collect();
        if !items.is_empty() { board::show_menu(ui, items, x, y, 420.0); }
    });
    on!(g, on_edited, |_ui, s, what, t| { let p = &mut s.pages[s.current].tut; if what == "title" { p.title = t.to_string(); } else { p.steps = t.to_string(); } });
    on!(g, on_left, |_ui, s| { look(s); });
    on!(g, on_pick, |ui, s, what, n| {
        let c = s.current;
        let p = &mut s.pages[c].tut;
        match what.as_str() { "cursor" => p.cursor = n, "shape" => p.shape = n, "voice" => p.voice = n == 1, _ => p.music = n == 1 }
        if matches!(what.as_str(), "cursor" | "shape") { look(s); }
        push(ui, s);
    });
    on!(g, on_word, |_ui, s, key, t| {
        let c = s.current;
        let Some(r) = s.pages[c].tut.rows.iter_mut().find(|r| r.key == key) else { return };
        if r.text == t { return; }   // left as it was
        r.text = t.clone();
        tell(s, "tut_word", json!({ "key": key.as_str(), "text": t.as_str() }));
    });
    on!(g, on_delete, |_ui, s, key| { flush(s); tell(s, "tut_delete", json!({ "key": key.as_str() })); });
    on!(g, on_make, |ui, s| {
        let c = s.current;
        if s.busy(c) { return; }
        flush(s);
        if s.prefs.ask_save {
            let (folder, tab, name) = (s.prefs.folder.clone(), s.ids[c], s.pages[c].tut.title.trim().chars().take(75).collect::<String>());
            let name = if name.is_empty() { String::new() } else { format!("{name} (tutorial)") };
            board::choose_place(ui, s, "save", &format!("make-tutorial:{tab}"), "Where should this video be saved?", &folder, &name, "Named after what it shows", "Make tutorial");
        } else { make(ui, s, c, json!({})); }
    });
    let b = ui.global::<Bar>();
    on!(b, on_press, |ui, s, key| { bar::pressed(ui, &key); tell(s, "tut_press", json!({ "key": key.as_str() })); });
    b.on_move(bar::move_over);
    with(|s| push(ui, s));
}

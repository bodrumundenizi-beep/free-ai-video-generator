// Settings on the app's side: the engine (prefs.py) sends each page as rows and saves every change.
use crate::*;
use serde_json::{json, Value};

#[derive(Default)]
pub struct PrefState {
    rows: Rc<VecModel<PrefRow>>,
    raw: Vec<Value>,             // the rows as they came: only a row that changed is written again
    page: String,
    try_path: String,
    of: u32,                     // Advanced: the tab whose video the text belongs to, and that video
    project: String,
    pub ask_save: bool,
    pub folder: String,
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) { let tab = s.ids[s.current]; send(s, tab, cmd, extra); }

fn row(v: &Value) -> PrefRow {
    let list = |x: &Value| -> Vec<slint::SharedString> { x.as_array().map(|a| a.iter().map(|t| text(t).into()).collect()).unwrap_or_default() };
    PrefRow {
        key: text(&v["key"]).into(), head: v["head"].is_boolean(), warn: v["warn"].is_boolean(), glyph: text(&v["glyph"]).into(),
        label: text(&v["label"]).into(), line: text(&v["line"]).into(), hint: text(&v["hint"]).into(),
        has_switch: v["on"].is_boolean(), on: v["on"].as_bool().unwrap_or(false),
        has_options: v["options"].is_array(), options: ModelRc::new(VecModel::from(list(&v["options"]))), pick: v["pick"].as_i64().unwrap_or(-1) as i32,
        has_choice: v["choice"].is_string(), choice: text(&v["choice"]).into(),
        has_field: v["value"].is_string(), value: text(&v["value"]).into(), placeholder: text(&v["placeholder"]).into(),
        field_key: v["value_key"].as_str().unwrap_or(text(&v["key"])).into(), secret: v["secret"].as_bool().unwrap_or(false),
        state: text(&v["state"]).into(), tone: text(&v["tone"]).into(),
        buttons: ModelRc::new(VecModel::from(v["buttons"].as_array().map(|a| a.iter().map(|b| PrefButton {
            act: text(&b[0]).into(), text: text(&b[1]).into(), enabled: b[2].as_bool().unwrap_or(true) }).collect::<Vec<_>>()).unwrap_or_default())),
    }
}

// Settings is shown (again), or another of its pages was chosen
pub fn open(ui: &StudioWindow, s: &mut State, page: &str) {
    let g = ui.global::<Prefs>();
    let page = if page.is_empty() { g.get_page().to_string() } else { page.to_string() };
    if g.get_page() != page.as_str() { g.set_scroll(0.0); g.set_page(page.as_str().into()); }
    if page == "advanced" { ask_script(s); }
    tell(s, "prefs_open", json!({ "page": page }));
}

// Advanced shows the video opened last in a Storyboard; none open: this tab makes a new one
fn ask_script(s: &mut State) {
    let open = |s: &State, i: usize| s.pages[i].board.view == "scenes";
    let i = s.ids.iter().position(|&t| t == s.last_board).filter(|&i| open(s, i))
        .or_else(|| (0..s.ids.len()).find(|&i| open(s, i))).unwrap_or(s.current);
    s.prefs.of = s.ids[i];
    let of = s.prefs.of;
    tell(s, "adv_script", json!({ "of": of }));
}

pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    let g = ui.global::<Prefs>();
    match kind {
        "prefs" => with(|s| {
            let page = text(&v["page"]);
            if g.get_page() != page { return; }   // another page was opened since
            g.set_intro(text(&v["intro"]).into());
            g.set_version(text(&v["version"]).into());
            g.set_update(text(&v["update"][0]).into());
            g.set_update_tone(text(&v["update"][1]).into());
            g.set_update_busy(v["update"][2].as_bool().unwrap_or(false));
            let t = &v["trying"];
            g.set_try_text(text(&t["text"]).into());
            g.set_try_tone(text(&t["tone"]).into());
            g.set_try_busy(t["busy"].as_bool().unwrap_or(false));
            g.set_try_able(t["able"].as_bool().unwrap_or(false));
            if s.prefs.try_path != text(&t["picture"]) {
                s.prefs.try_path = text(&t["picture"]).into();
                let pic = board::picture(&s.prefs.try_path);
                g.set_try_has(pic.is_some());
                g.set_try_pic(pic.unwrap_or_default());
            }
            let (new, empty) = (v["rows"].as_array().cloned().unwrap_or_default(), vec![]);
            let (fresh, full) = (s.prefs.page != page, v["full"].as_bool().unwrap_or(false));
            let old = if fresh { &empty } else { &s.prefs.raw };
            let model = &s.prefs.rows;
            if fresh { model.set_vec(vec![]); }
            while model.row_count() > new.len() { model.remove(model.row_count() - 1); }
            for (i, r) in new.iter().enumerate() {
                if i < model.row_count() {
                    if old.get(i) == Some(r) && !full { continue; }
                    let mut now = row(r);
                    let was = model.row_data(i).unwrap_or_default();
                    if !full && now.has_field && was.key == now.key { now.value = was.value; }   // the box keeps what is typed
                    model.set_row_data(i, now);
                } else { model.push(row(r)); }
            }
            s.prefs.raw = new;
            s.prefs.page = page.into();
        }),
        "prefs_basics" => with(|s| {
            s.prefs.ask_save = v["ask_save"].as_bool().unwrap_or(false);
            s.prefs.folder = text(&v["folder"]).into();
        }),
        "update" => {
            ui.set_update_text(text(&v["text"]).into());
            ui.set_update_act(text(&v["act"]).into());
            ui.set_update_button(text(&v["button"]).into());
            ui.set_update_busy(v["busy"].as_bool().unwrap_or(false));
        }
        "adv_script" => with(|s| {
            let project = text(&v["project"]);
            if !project.is_empty() || !s.prefs.project.is_empty() || g.get_script().is_empty() {   // a script pasted for a new video stays
                if g.get_script() != text(&v["text"]) { g.set_script(text(&v["text"]).into()); }
            }
            s.prefs.project = project.into();
            g.set_script_title(text(&v["title"]).into());
            g.set_script_mistake("".into());
            g.set_script_plain(false);
        }),
        "adv_mistake" => {
            g.set_script_mistake(text(&v["text"]).into());
            g.set_script_plain(v["plain"].as_bool().unwrap_or(false));
        }
        "adv_use" => {
            let ready = v["step"] == "ready";
            with(|s| {
                let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["of"].as_u64()) else { return };
                if ready { s.last_board = s.ids[i]; return; }
                if s.pages[i].board.view != "scenes" { s.pages[i].board.view = "opening".into(); }
                if s.prefs.project.is_empty() { g.set_script("".into()); }
                s.current = i;
                if s.history[i].last().map(String::as_str) != Some("board") { s.history[i].push("board".into()); }
                push_page(ui, s);
                board::push_all(ui, s);
                refresh(ui, s);
            });
            if ready && v["make"].as_bool() == Some(true) {
                let w = ui.as_weak();   // after this message is done with the state
                slint::Timer::single_shot(std::time::Duration::from_millis(30), move || w.unwrap().global::<Board>().invoke_make());
            }
        }
        _ => return false,
    }
    true
}

fn set(s: &mut State, key: &str, value: Value) { tell(s, "prefs_set", json!({ "key": key, "value": value })); }
fn find(s: &State, key: &str) -> Option<usize> { s.prefs.raw.iter().position(|r| r["key"] == key) }

// "pref:<setting>:<value>" from a list
pub fn picked(_ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some((what, value)) = key.strip_prefix("pref:").and_then(|k| k.split_once(':')) else { return false };
    set(s, what, json!(value));
    true
}

// a folder, a music file or a place to save was chosen in the panel
pub fn chosen(ui: &StudioWindow, s: &mut State, why: &str, path: &str, name: &str) -> bool {
    match why {
        "pref-output" => {
            if let Some(i) = find(s, "output_path") {
                if let Some(mut r) = s.prefs.rows.row_data(i) { r.value = path.into(); s.prefs.rows.set_row_data(i, r); }
            }
            set(s, "output_path", json!(path));
        }
        "pref-music" => set(s, "music_path", json!(path)),
        "pref-try" => tell(s, "prefs_do", json!({ "what": "save_try", "folder": path, "name": name })),
        _ => return false,
    }
    let _ = ui;
    true
}

fn act(ui: &StudioWindow, s: &mut State, what: &str) {
    if let Some(page) = what.strip_prefix("go:") { go(ui, s, page); return; }
    match what {
        "browse:output" => { let folder = s.prefs.folder.clone(); board::choose_place(ui, s, "folder", "pref-output", "Where new videos are saved", &folder, "", "", "Use this folder"); }
        "browse:music" => board::choose_file(ui, s, "music", "pref-music"),
        "try" => { let words = ui.global::<Prefs>().get_try_words(); tell(s, "prefs_do", json!({ "what": "try", "text": words.as_str() })); }
        _ => tell(s, "prefs_do", json!({ "what": what })),
    }
}

pub fn connect(ui: &StudioWindow) {
    let g = ui.global::<Prefs>();
    with(|s| g.set_rows(ModelRc::from(s.prefs.rows.clone())));
    let w = ui.as_weak();
    g.on_open(move |page| with(|s| open(&w.unwrap(), s, &page)));
    let w = ui.as_weak();
    g.on_flip(move |key, on| with(|s| {
        if let Some(i) = find(s, &key) {   // moves at once; the engine's answer is the same
            if let Some(mut r) = s.prefs.rows.row_data(i) { r.on = on; s.prefs.rows.set_row_data(i, r); }
            s.prefs.raw[i]["on"] = json!(on);
        }
        if key == "theme" { set_theme(&w.unwrap(), on); }
        if key == "translucent" { translucent(on); }
        set(s, &key, json!(on));
    }));
    g.on_pick(move |key, n| with(|s| {
        let Some(i) = find(s, &key) else { return };
        let value = s.prefs.raw[i]["options"][n as usize].clone();
        if let Some(mut r) = s.prefs.rows.row_data(i) { r.pick = n; s.prefs.rows.set_row_data(i, r); }
        s.prefs.raw[i]["pick"] = json!(n);
        set(s, &key, value);
    }));
    let w = ui.as_weak();
    g.on_choose(move |key, x, y| with(|s| {
        let Some(i) = find(s, &key) else { return };
        let r = &s.prefs.raw[i];
        let items: Vec<MenuItem> = r["choices"].as_array().map(|a| a.iter().map(|c| MenuItem {
            key: format!("pref:{key}:{}", text(&c[0])).into(), text: text(&c[1]).into(), checked: c[0] == r["now"], ..Default::default()
        }).collect()).unwrap_or_default();
        if !items.is_empty() { board::show_menu(&w.unwrap(), items, x, y, 300.0); }
    }));
    g.on_typed(move |key, t| with(|s| set(s, &key, json!(t.as_str()))));
    let w = ui.as_weak();
    g.on_act(move |what| with(|s| act(&w.unwrap(), s, &what)));
    let w = ui.as_weak();
    g.on_go(move |page| with(|s| go(&w.unwrap(), s, &page)));
    let w = ui.as_weak();
    g.on_try_save(move || with(|s| {
        let ui = w.unwrap();
        let name = ui.global::<Prefs>().get_try_words();
        board::choose_place(&ui, s, "save", "pref-try", "Save the picture", "", &name, "AI picture", "Save picture");
    }));
    g.on_script_typed(move |t| with(|s| {
        let (of, project) = (s.prefs.of, s.prefs.project.clone());
        tell(s, "adv_typed", json!({ "of": of, "project": project, "text": t.as_str() }));
    }));
    let w = ui.as_weak();
    g.on_script_use(move |make| with(|s| {
        let t = w.unwrap().global::<Prefs>().get_script();
        let (of, project) = (s.prefs.of, s.prefs.project.clone());
        tell(s, "adv_use", json!({ "of": of, "project": project, "text": t.as_str(), "make": make }));
    }));
    let w = ui.as_weak();
    g.on_script_as_text(move || with(|s| {
        let ui = w.unwrap();
        let c = s.current;
        s.pages[c].classic_text = ui.global::<Prefs>().get_script().to_string();
        ui.global::<Prefs>().set_script("".into());
        push_page(&ui, s);
        go(&ui, s, "classic");
    }));
}

// The Storyboard on the app's side: what each tab shows of its open video. The engine (storyboard.py)
// holds the video itself; every change goes there and comes back as a "board" message.
use crate::*;
use serde_json::{json, Value};

#[derive(Clone)]
pub struct BoardState {
    pub project: String,
    pub view: String,                 // "", "opening", "scenes", "script"
    pub note: String,
    pub gen_no: i64,
    seq: i64,                         // counts what was typed: an older answer never overwrites newer typing
    typed: bool,                      // something was typed since the last commit
    title: String,
    tall: bool,
    ai: bool,
    made: bool,
    undo: bool,
    redo: bool,
    pub scenes: Vec<SceneRow>,
    chapters: Vec<(i32, i32, String)>,
    open: Vec<i32>,                   // the chapters shown open (by their first scene)
    rows: Rc<VecModel<SceneRow>>,     // what the list shows; changed row by row, so it keeps its place
    strip: Rc<VecModel<SceneRow>>,
    pub selected: i32,
    pub tab: i32,
    pub wish: String,
    told: String,
    tone: String,
    revising: bool,
    sound: String,
    setup: Value,
    sample: Option<slint::Image>,
    pub script: String,
    script_title: String,
    script_project: String,           // whose script it is ("" = a new one)
    mistake: String,
    plain: bool,
    log: Vec<String>,
}

impl Default for BoardState {
    fn default() -> Self {
        BoardState {
            project: String::new(), view: String::new(), note: String::new(), gen_no: 0, seq: 0, typed: false,
            title: String::new(), tall: true, ai: false, made: false, undo: false, redo: false, scenes: vec![],
            chapters: vec![], open: vec![0], rows: Default::default(), strip: Default::default(), selected: 0, tab: 0,
            wish: String::new(), told: String::new(), tone: String::new(), revising: false, sound: String::new(),
            setup: Value::Null, sample: None, script: String::new(), script_title: String::new(),
            script_project: String::new(), mistake: String::new(), plain: false, log: vec![],
        }
    }
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }

fn mmss(secs: f32) -> String {
    let s = secs.round() as i64;
    format!("{}:{:02}", s / 60, s % 60)
}

pub fn picture(path: &str) -> Option<slint::Image> {
    if path.is_empty() { return None; }
    slint::Image::load_from_path(std::path::Path::new(path)).ok()
}

// change a list row by row (not all of it): what is typed in, and where the list is scrolled, stays
pub fn sync<T: Clone + PartialEq + 'static>(model: &VecModel<T>, new: Vec<T>) {
    while model.row_count() > new.len() { model.remove(model.row_count() - 1); }
    for (i, row) in new.into_iter().enumerate() {
        if i >= model.row_count() { model.push(row); }
        else if model.row_data(i).as_ref() != Some(&row) { model.set_row_data(i, row); }
    }
}

// the list: scenes, and for a long video each chapter's head with its scenes when it is open
fn visible_rows(b: &BoardState) -> Vec<SceneRow> {
    let mut out = vec![];
    let mut i = 0usize;
    while i < b.scenes.len() {
        if let Some((a, z, t)) = b.chapters.iter().find(|(a, _, _)| *a as usize == i) {
            let open = b.open.contains(a);
            let end = (*z as usize).clamp(i, b.scenes.len());
            let secs: f32 = b.scenes[i..end].iter().map(|r| r.length).sum();
            out.push(SceneRow { index: *a, chapter: true, note: if open { "open".into() } else { "".into() },
                head: format!("{}   ·   scenes {} to {}   ·   {}", t, a + 1, z, mmss(secs)).into(), ..Default::default() });
            if open { out.extend(b.scenes[i..end].iter().cloned()); }
            i = end.max(i + 1);
        } else {
            out.push(b.scenes[i].clone());
            i += 1;
        }
    }
    let mut top = 0.0;   // where each row begins (the chosen scene's extra height is added when drawn)
    for r in &mut out {
        r.top = top;
        top += if r.chapter { 48.0 } else if b.tall { 120.0 } else { 96.0 };
    }
    out
}

fn set_shows(row: &mut SceneRow) {
    let what = match row.kind.as_str() { "ai" => "AI picture", "local" => "Your file", _ => "Stock clip" };
    row.shows = format!("{what}: {}{}", row.shown, if row.card.is_empty() { String::new() } else { format!("   ·   Card: {}", row.card) }).into();
}

fn tag_of(busy: &str, changed: bool) -> &str { if !busy.is_empty() { busy } else if changed { "changed" } else { "" } }

// --- to the engine -----------------------------------------------------------------------------------
pub fn ask(s: &mut State, cmd: &str, mut extra: Value) -> String {
    let c = s.current;
    extra["seq"] = json!(s.pages[c].board.seq);
    let tab = s.ids[c];
    send(s, tab, cmd, extra)
}

// what was typed is finished: the engine cleans it and looks for the new picture
fn commit(s: &mut State) {
    let c = s.current;
    if std::mem::take(&mut s.pages[c].board.typed) { ask(s, "board_commit", json!({})); }
}

// open a video in this tab; the engine sends its scenes, then each picture
pub fn open(s: &mut State, c: usize, project: &str) {
    let keep_log = std::mem::take(&mut s.pages[c].board.log);
    let seq = s.pages[c].board.seq;
    s.pages[c].thumb = Default::default();
    s.pages[c].board = BoardState { project: project.into(), view: "opening".into(), log: keep_log, seq, ..Default::default() };
    let tab = s.ids[c];
    send(s, tab, "board_open", json!({ "project": project, "seq": seq }));
}

// one video is open in one tab only: two that save by themselves would overwrite each other
pub fn show_project(ui: &StudioWindow, s: &mut State, project: &str) {
    if project.is_empty() { return; }
    if let Some(other) = s.pages.iter().position(|p| p.board.project == project && !p.board.view.is_empty()) {
        s.current = other;
    } else {
        let c = s.current;
        open(s, c, project);
    }
    let c = s.current;
    s.last_board = s.ids[c];
    if s.history[c].last().map(String::as_str) != Some("board") { s.history[c].push("board".into()); }
    push_page(ui, s);
    push_all(ui, s);
    refresh(ui, s);
}

// --- to the window -----------------------------------------------------------------------------------
pub fn push(ui: &StudioWindow, s: &State) {
    let b = &s.pages[s.current].board;
    let g = ui.global::<Board>();
    g.set_view(b.view.as_str().into());
    g.set_note(b.note.as_str().into());
    g.set_title(b.title.as_str().into());
    let total: f32 = b.scenes.iter().map(|r| r.length).sum();
    g.set_meta(if b.scenes.is_empty() { "".into() } else {
        format!("{} scene{}  ·  {}  ·  {}", b.scenes.len(), if b.scenes.len() == 1 { "" } else { "s" }, mmss(total),
                if b.tall { "Tall (9:16)" } else { "Wide (16:9)" }).into()
    });
    g.set_tall(b.tall);
    g.set_rows(ModelRc::from(b.rows.clone()));
    g.set_strip(ModelRc::from(b.strip.clone()));
    push_height(ui, b);
    g.set_tab(b.tab);
    push_undo(ui, s);
    g.set_told(b.told.as_str().into());
    g.set_tone(b.tone.as_str().into());
    g.set_revising(b.revising);
    g.set_sound(b.sound.as_str().into());
    if g.get_wish() != b.wish.as_str() { g.set_wish(b.wish.as_str().into()); }
    if g.get_script() != b.script.as_str() { g.set_script(b.script.as_str().into()); }
    g.set_script_title(b.script_title.as_str().into());
    g.set_mistake(b.mistake.as_str().into());
    g.set_plain(b.plain);
    push_log(ui, b);
    push_selected(ui, b);
    push_setup(ui, s, true);
}

// after changing tab, page or video: the chosen scene's boxes are written too
pub fn push_all(ui: &StudioWindow, s: &mut State) {
    push(ui, s);
    crate::thumb::push(ui, s);
    crate::photo::push(ui, s);
    crate::photo::push_own(ui, s);
    crate::features::push_all(ui, s);
    threed::push(ui, s);
    tutorial::push(ui, s);
    made::push(ui, s);
    first::push(ui, s);
    fill(ui, &s.pages[s.current].board);
}

fn push_height(ui: &StudioWindow, b: &BoardState) {
    let n = b.rows.row_count();
    let last = n.checked_sub(1).and_then(|i| b.rows.row_data(i));
    ui.global::<Board>().set_list_height(last.map(|r| r.top + if r.chapter { 48.0 } else if b.tall { 120.0 } else { 96.0 }).unwrap_or(0.0));
}

// Undo and Redo are the thumbnail's own while its tab is open
pub fn push_undo(ui: &StudioWindow, s: &State) {
    let b = &s.pages[s.current].board;
    let (undo, redo) = if b.tab == 2 { crate::thumb::can(s) } else { (b.undo, b.redo) };
    let g = ui.global::<Board>();
    g.set_can_undo(undo);
    g.set_can_redo(redo);
}

fn push_log(ui: &StudioWindow, b: &BoardState) { ui.global::<Board>().set_log(b.log.join("\n").into()); }

fn push_selected(ui: &StudioWindow, b: &BoardState) {
    let g = ui.global::<Board>();
    g.set_selected(b.selected);
    let row = b.scenes.get(b.selected as usize).cloned().unwrap_or_default();
    g.set_line(row.voice);
    g.set_has_big(row.has_pic);
    g.set_big(row.pic);
}

fn fill(ui: &StudioWindow, b: &BoardState) {
    let g = ui.global::<Board>();
    let row = b.scenes.get(b.selected as usize).cloned().unwrap_or_default();
    if g.get_said() != row.voice { g.set_said(row.voice); }
    if g.get_shows() != row.shown { g.set_shows(row.shown); }
    if g.get_card() != row.card { g.set_card(row.card); }
}

// bring the chosen scene into view in the list
fn jump(ui: &StudioWindow, b: &BoardState) {
    let top = b.rows.iter().find(|r| !r.chapter && r.index == b.selected).map(|r| r.top).unwrap_or(0.0);
    let g = ui.global::<Board>();
    g.set_jump_top(top);
    g.set_jump(g.get_jump() + 1);
}

fn strings(v: &Value) -> Vec<slint::SharedString> {
    v.as_array().map(|a| a.iter().map(|x| text(x).into()).collect()).unwrap_or_default()
}
fn place(list: &Value, now: &Value) -> i32 {
    list.as_array().and_then(|a| a.iter().position(|x| x == now)).map(|i| i as i32).unwrap_or(-1)
}
pub fn colour(hex: &str) -> slint::Color {
    let n = u32::from_str_radix(hex.trim_start_matches('#'), 16).unwrap_or(0);
    slint::Color::from_rgb_u8((n >> 16) as u8, (n >> 8) as u8, n as u8)
}

fn push_setup(ui: &StudioWindow, s: &State, hero_too: bool) {
    let b = &s.pages[s.current].board;
    let (v, g) = (&b.setup, ui.global::<Setup>());
    g.set_has_sample(b.sample.is_some());
    g.set_sample(b.sample.clone().unwrap_or_default());
    if v.is_null() { return; }
    let list = |x: &Value| ModelRc::new(VecModel::from(strings(x)));
    g.set_shape(if v["tall"].as_bool().unwrap_or(true) { 0 } else { 1 });
    g.set_length(text(&v["length"]).into());
    g.set_styles(list(&v["styles"]));
    g.set_style(place(&v["styles"], &v["style"]));
    g.set_captions(v["captions"].as_bool().unwrap_or(false));
    g.set_cap_styles(list(&v["caption_styles"]));
    g.set_cap_style(place(&v["caption_styles"], &v["caption_style"]));
    g.set_cap_color(text(&v["caption_color"]).into());
    if let Some(hex) = v["caption_colors"].as_array().and_then(|a| a.iter().find(|c| c[0] == v["caption_color"])).map(|c| text(&c[1])) {
        g.set_cap_swatch(colour(hex));
    }
    g.set_cap_sizes(list(&v["caption_sizes"]));
    g.set_cap_size(place(&v["caption_sizes"], &v["caption_size"]));
    g.set_cap_places(list(&v["caption_positions"]));
    g.set_cap_place(place(&v["caption_positions"], &v["caption_position"]));
    g.set_voice(text(&v["voice_label"]).into());
    g.set_speeds(list(&v["speeds"]));
    g.set_speed(place(&v["speeds"], &v["speed"]));
    g.set_ai(v["ai"].as_bool().unwrap_or(false));
    if g.get_looks().row_count() == 0 {   // the seven example pictures: read once
        let looks: Vec<Look> = v["looks"].as_array().map(|a| a.iter().map(|l| Look {
            name: text(&l[0]).into(), pic: picture(text(&l[1])).unwrap_or_default() }).collect()).unwrap_or_default();
        g.set_looks(ModelRc::new(VecModel::from(looks)));
    }
    g.set_look(v["looks"].as_array().and_then(|a| a.iter().position(|l| l[0] == v["look"])).map(|i| i as i32).unwrap_or(-1));
    g.set_look_hint(text(&v["look_hint"]).into());
    g.set_quality(v["qualities"].as_array().and_then(|a| a.iter().find(|q| q[0] == v["quality"])).map(|q| text(&q[1])).unwrap_or("").into());
    g.set_versions(v["versions"].as_i64().unwrap_or(1) as i32);
    g.set_both(v["both"].as_bool().unwrap_or(false));
    g.set_estimate(text(&v["estimate"]).into());
    g.set_warning(v["warning"].as_bool().unwrap_or(false));
    let typed = g.get_hero().split_whitespace().collect::<Vec<_>>().join(" ");
    if hero_too && typed != text(&v["hero"]) { g.set_hero(text(&v["hero"]).into()); }
}

// --- from the engine -----------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    if !matches!(kind, "board" | "still" | "board_failed" | "board_say" | "board_say_clear" | "board_settings" | "board_sample"
                 | "board_sound" | "board_script" | "board_mistake" | "log") { return false; }
    let Some(tab) = v["tab"].as_u64() else { return true };
    with(|s| {
        let Some(i) = s.ids.iter().position(|&t| t as u64 == tab) else { return };
        let shown = i == s.current;
        let b = &mut s.pages[i].board;
        match kind {
            "board" => on_board(ui, s, i, v),
            "still" => on_still(ui, s, i, v),
            "board_failed" => {
                if v["project"].as_str() != Some(b.project.as_str()) { return; }
                let project = std::mem::take(&mut b.project);
                b.view = String::new();
                b.note = text(&v["text"]).into();
                if v["mistake"].as_bool() == Some(true) {   // its script can be put right here
                    b.view = "script".into();
                    b.note.clear();
                    b.script = text(&v["script"]).into();
                    b.script_title = if v["plain"].as_bool() == Some(true) { "This isn't a script yet" } else { "This script has a mistake" }.into();
                    b.script_project = project;
                    b.mistake = mistake(v);
                    b.plain = v["plain"].as_bool().unwrap_or(false);
                }
                if shown { push(ui, s); }
            }
            "board_script" => {
                b.script = text(&v["text"]).into();
                b.mistake.clear();
                b.plain = false;
                if shown { push(ui, s); }
            }
            "board_mistake" => {
                b.mistake = mistake(v);
                b.plain = v["plain"].as_bool().unwrap_or(false);
                if shown { push(ui, s); }
            }
            "board_say" => {
                b.told = text(&v["text"]).into();
                b.tone = text(&v["tone"]).into();
                b.revising = v["busy"].as_bool().unwrap_or(false);
                if shown { push(ui, s); }
            }
            "board_say_clear" => { b.wish.clear(); if shown { push(ui, s); } }
            "board_sound" => { b.sound = text(&v["state"]).into(); if shown { ui.global::<Board>().set_sound(b.sound.as_str().into()); } }
            "board_settings" => {
                if v["gen"].as_i64() != Some(b.gen_no) { return; }
                let newest = v["seq"].as_i64().unwrap_or(0) >= b.seq;
                b.setup = v.clone();
                if shown { push_setup(ui, s, newest); }
            }
            "board_sample" => {
                if v["gen"].as_i64() != Some(b.gen_no) { return; }
                b.sample = picture(text(&v["path"]));
                if shown { push_setup(ui, s, false); }
            }
            _ => {   // log
                b.log.push(format!("{}  {}", text(&v["at"]), text(&v["text"])));
                if b.log.len() > 3000 { b.log.drain(..500); }
                if shown { push_log(ui, b); }
            }
        }
    });
    true
}

fn mistake(v: &Value) -> String {
    if v["plain"].as_bool() == Some(true) { return "This is ordinary text, not a script yet. The app can write the script from it.".into(); }
    let t = text(&v["text"]);
    if t.ends_with(['.', '!', '?']) { t.into() } else { format!("{t}.") }
}

fn on_board(ui: &StudioWindow, s: &mut State, i: usize, v: &Value) {
    let shown = i == s.current;
    let b = &mut s.pages[i].board;
    let why = text(&v["why"]);
    let project = text(&v["project"]);
    if why == "open" {
        // the video asked for, or a new one just made from a script
        let new = b.project.is_empty() && b.view == "opening";   // Settings > Advanced made it
        if b.project != project && b.view != "script" && !new { return; }
        b.open = vec![0];   // as 5.7: the first part open, the others folded
        b.view = "scenes".into();
        b.project = project.into();
        b.script.clear();
        b.mistake.clear();
    } else if b.project != project || v["gen"].as_i64() != Some(b.gen_no) { return; }
    else if why == "do" && b.view == "script" { b.view = "scenes".into(); }   // the script was changed as text
    b.gen_no = v["gen"].as_i64().unwrap_or(0);
    b.title = text(&v["title"]).trim_end_matches(['.', ' ']).into();
    b.tall = v["tall"].as_bool().unwrap_or(true);
    b.ai = v["ai"].as_bool().unwrap_or(false);
    b.made = v["made"].as_bool().unwrap_or(false);
    b.undo = v["undo"].as_bool().unwrap_or(false);
    b.redo = v["redo"].as_bool().unwrap_or(false);
    let newest = v["seq"].as_i64().unwrap_or(0) >= b.seq;   // nothing was typed since the engine answered
    let list = v["scenes"].as_array().cloned().unwrap_or_default();
    let total = list.iter().map(|x| x["length"].as_f64().unwrap_or(0.0) as f32).sum::<f32>().max(0.1);
    let old: std::collections::HashMap<String, slint::Image> =
        b.scenes.iter().filter(|r| r.has_pic).map(|r| (r.pic_path.to_string(), r.pic.clone())).collect();
    let mut at = 0.0;
    let typing = b.scenes.get(b.selected as usize).cloned();
    let mut scenes: Vec<SceneRow> = list.iter().enumerate().map(|(n, x)| {
        let len = x["length"].as_f64().unwrap_or(0.0) as f32;
        let path = text(&x["path"]);
        let pic = old.get(path).cloned().or_else(|| picture(path));
        let busy = text(&x["busy"]);
        let mut row = SceneRow {
            index: n as i32, head: format!("Scene {}  ·  {:.1} s", n + 1, len).into(),
            tag: tag_of(busy, x["changed"].as_bool().unwrap_or(false)).into(), busy: !busy.is_empty(),
            voice: text(&x["voice"]).into(), shown: text(&x["shown"]).into(), card: text(&x["card"]).into(), kind: text(&x["kind"]).into(),
            note: text(&x["note"]).into(), key: text(&x["key"]).into(), pic_path: path.into(), has_pic: pic.is_some(), pic: pic.unwrap_or_default(),
            start: at / total, share: len / total, length: len, fixed: x["fixed"].as_bool().unwrap_or(false),
            cut: x["cut"].as_bool().unwrap_or(false), ..Default::default()
        };
        set_shows(&mut row);
        at += len;
        row
    }).collect();
    if !newest && let (Some(mine), Some(row)) = (typing, scenes.get_mut(b.selected as usize)) {
        row.voice = mine.voice; row.shown = mine.shown; row.card = mine.card;   // newer words are on their way
        set_shows(row);
    }
    b.scenes = scenes;
    b.chapters = v["chapters"].as_array().map(|a| a.iter().map(|c| (
        c[0].as_i64().unwrap_or(0) as i32, c[1].as_i64().unwrap_or(0) as i32, text(&c[2]).to_string())).collect()).unwrap_or_default();
    let moved = v["select"].as_i64();
    if let Some(n) = moved { b.selected = n as i32; }
    b.selected = b.selected.clamp(0, (b.scenes.len() as i32 - 1).max(0));
    open_chapter(b);
    sync(&b.strip, b.scenes.clone());
    sync(&b.rows, visible_rows(b));
    let fill_boxes = v["fill"].as_bool() == Some(true) && (newest || moved.is_some());
    if shown {
        push(ui, s);
        let b = &s.pages[i].board;
        if !matches!(why, "type" | "commit" | "picture" | "made") { ui.global::<Board>().set_drag(-1); }
        if fill_boxes { fill(ui, b); }
        if moved.is_some() { jump(ui, b); }
    }
}

fn open_chapter(b: &mut BoardState) {
    if let Some((a, _, _)) = b.chapters.iter().find(|(a, z, _)| (*a..*z).contains(&b.selected)) && !b.open.contains(a) {
        b.open.push(*a);
    }
}

fn on_still(ui: &StudioWindow, s: &mut State, i: usize, v: &Value) {
    let b = &mut s.pages[i].board;
    if v["gen"].as_i64() != Some(b.gen_no) { return; }   // a picture of a video opened before
    let key = text(&v["key"]).to_string();
    let img = v["path"].as_str().and_then(picture);
    let mut chosen = false;
    for n in 0..b.scenes.len() {
        if b.scenes[n].key != key.as_str() { continue; }
        let row = &mut b.scenes[n];
        if let Some(path) = v["path"].as_str() {
            row.has_pic = img.is_some();
            row.pic = img.clone().unwrap_or_default();
            row.pic_path = path.into();
            row.note = text(&v["note"]).into();
        }
        let busy = text(&v["busy"]);
        if !busy.is_empty() || row.busy { row.tag = busy.into(); }
        row.busy = !busy.is_empty();
        let row = row.clone();
        b.strip.set_row_data(n, row.clone());
        if let Some((at, old)) = b.rows.iter().enumerate().find(|(_, r)| !r.chapter && r.index == n as i32) {
            b.rows.set_row_data(at, SceneRow { top: old.top, ..row });   // it stays in its place
        }
        chosen |= n as i32 == b.selected;
    }
    if chosen && i == s.current { push_selected(ui, &s.pages[i].board); }
}

// --- menus -----------------------------------------------------------------------------------------------
fn item(key: String, glyph: &str, label: &str) -> MenuItem { MenuItem { key: key.into(), glyph: glyph.into(), text: label.into(), ..Default::default() } }

pub fn show_menu(ui: &StudioWindow, items: Vec<MenuItem>, x: f32, y: f32, width: f32) {
    let m = ui.global::<Menu>();
    m.set_dividers(items.iter().filter(|i| i.line_before).count() as i32);
    m.set_items(ModelRc::new(VecModel::from(items)));
    m.set_x(x);
    m.set_y(y);
    m.set_width(width);
    m.set_open(true);
}

fn scene_menu(ui: &StudioWindow, s: &State, n: i32, x: f32, y: f32) {
    let b = &s.pages[s.current].board;
    let Some(row) = b.scenes.get(n as usize) else { return };
    let key = |what: &str| format!("scene:{what}:{n}");
    let mut items = vec![];
    if row.kind == "ai" {
        items.push(if row.busy { item(key("picture"), "\u{e71a}", "Stop making the picture") }
                   else { item(key("picture"), if row.has_pic { "\u{e72c}" } else { "\u{eb9f}" }, if row.has_pic { "Make the picture again" } else { "Make the picture" }) });
        items.push(item(key("stock"), "\u{e714}", "Use a stock clip instead"));
    } else {
        if row.kind == "stock" { items.push(item(key("another"), "\u{e72c}", "Another clip")); }
        items.push(item(key("ai"), "\u{eb9f}", "Use an AI picture instead"));
    }
    if !row.voice.is_empty() { items.push(item(key("hear"), "\u{e768}", "Hear it")); }
    if n > 0 { items.push(item(key("up"), "\u{e74a}", "Move up")); }
    if (n as usize) + 1 < b.scenes.len() { items.push(item(key("down"), "\u{e74b}", "Move down")); }
    items.push(item(key("add"), "\u{e710}", "Add a scene after it"));
    if row.fixed { items.push(item(key("auto"), "\u{e916}", "Automatic length")); }
    if b.scenes.len() > 1 { items.push(MenuItem { danger: true, line_before: true, ..item(key("delete"), "\u{e74d}", "Delete scene") }); }
    show_menu(ui, items, x, y, 260.0);
}

fn choose(ui: &StudioWindow, s: &State, what: &str, x: f32, y: f32) {
    let v = &s.pages[s.current].board.setup;
    let one = |value: &str, label: &str, now: &Value| MenuItem { checked: now.as_str() == Some(value), ..item(format!("set:{what}:{value}"), "", label) };
    let empty = vec![];
    let list = |k: &str| v[k].as_array().unwrap_or(&empty).clone();
    let (items, width) = match what {
        "target_length" => (list("lengths").iter().map(|t| one(text(t), text(t), &v["length"])).collect(), 200.0),
        "caption_color" => (list("caption_colors").iter().map(|c| MenuItem { has_swatch: true, swatch: colour(text(&c[1])),
                            ..one(text(&c[0]), text(&c[0]), &v["caption_color"]) }).collect(), 200.0),
        "voice" => (list("voices").iter().map(|p| one(text(&p[0]), text(&p[1]), &v["voice"])).collect(), 390.0),
        "ai_images_speed" => (list("qualities").iter().map(|q| one(text(&q[0]), text(&q[1]), &v["quality"])).collect(), 260.0),
        _ => (vec![], 200.0),
    };
    if !items.is_empty() { show_menu(ui, items, x, y, width); }
}

fn set(s: &mut State, key: &str, value: Value) { ask(s, "board_set", json!({ "key": key, "value": value })); }

// what was picked in a menu; false: not one of the Storyboard's
pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let mut parts = key.splitn(3, ':');
    let (group, what, rest) = (parts.next().unwrap_or(""), parts.next().unwrap_or(""), parts.next().unwrap_or(""));
    match group {
        "scene" => {
            commit(s);
            let index = json!(rest.parse::<i32>().unwrap_or(-1));
            match what {
                "picture" => { ask(s, "board_picture", json!({ "index": index })); }
                "hear" => { ask(s, "board_hear", json!({ "index": index })); }
                "auto" => { ask(s, "board_do", json!({ "what": "length", "index": index, "seconds": null })); }
                _ => { ask(s, "board_do", json!({ "what": what, "index": index })); }
            }
        }
        "set" => set(s, what, json!(rest)),
        "head" => match what {
            "folder" => { ask(s, "board_folder", json!({})); }
            "text" => {
                commit(s);
                let b = &mut s.pages[s.current].board;
                b.view = "script".into();
                b.script_title = "The script as text".into();
                b.script_project = b.project.clone();
                b.mistake.clear();
                b.plain = false;
                ask(s, "board_script", json!({}));
                push(ui, s);
            }
            "open" => blank_script(ui, s),
            _ => {}
        },
        _ => return false,
    }
    true
}

// Make video in tab ``c``; ``place``: the folder and name chosen for it, if any
pub fn make_in(ui: &StudioWindow, s: &mut State, c: usize, place: Value) {
    if s.busy(c) { return; }
    let tab = s.ids[c];
    let id = send(s, tab, "board_make", place);
    s.pages[c].board.log.clear();
    start_job(ui, s, c, id, "board");
    if c == s.current { push_log(ui, &s.pages[c].board); }
}

// Make video, or first the panel for where it goes ("Ask where to save")
pub fn make_or_ask(ui: &StudioWindow, s: &mut State, c: usize) {
    if s.prefs.ask_save && c == s.current {
        let (folder, name, tab) = (s.prefs.folder.clone(), s.pages[c].board.title.clone(), s.ids[c]);
        choose_place(ui, s, "save", &format!("make-board:{tab}"), "Where should this video be saved?", &folder, &name, "Named after its title", "Make video");
    } else { make_in(ui, s, c, json!({})); }
}

// "Say what to change": the engine rewrites the script and says what is different
pub fn wish(ui: &StudioWindow, s: &mut State, t: &str) {
    let c = s.current;
    s.pages[c].board.wish = t.into();
    push(ui, s);
    ask(s, "board_revise", json!({ "text": t }));
}

fn blank_script(ui: &StudioWindow, s: &mut State) {
    commit(s);
    let b = &mut s.pages[s.current].board;
    b.view = "script".into();
    b.script_title = "Open a script".into();
    b.script_project.clear();
    b.script.clear();
    b.mistake.clear();
    b.plain = false;
    push(ui, s);
}

pub fn choose_file(ui: &StudioWindow, s: &mut State, kind: &str, why: &str) {
    let title = match kind { "scripts" => "Open a script", "music" => "Choose music", "readme" => "Choose a README file", _ => "Choose a picture" };
    choose_place(ui, s, kind, why, title, "", "", "", "");
}

// pictures, several at once
pub fn choose_many(ui: &StudioWindow, s: &mut State, why: &str) {
    choose_place(ui, s, "pictures", why, "Choose pictures", "", "", "", "");
    ui.global::<Files>().set_many(true);
}

// the same panel for a folder ("folder") or a place and a name ("save")
#[allow(clippy::too_many_arguments)]
pub fn choose_place(ui: &StudioWindow, s: &mut State, kind: &str, why: &str, title: &str, path: &str, name: &str, hint: &str, done: &str) {
    s.file_for = why.into();
    let f = ui.global::<Files>();
    f.set_kind(kind.into());
    f.set_title(title.into());
    f.set_name(name.into());
    f.set_name_hint(hint.into());
    f.set_done(done.into());
    f.set_path(path.into());
    f.set_folders(Default::default());
    f.set_files(Default::default());
    f.set_note("".into());
    f.set_many(false);
    f.set_ticked(0);
    f.set_open(true);
    ask(s, "files", json!({ "kind": kind, "path": path }));
}

// --- the window's calls -------------------------------------------------------------------------------------
pub fn connect(ui: &StudioWindow) {
    let g = ui.global::<Board>();
    macro_rules! on {   // a call from the window, with the window and the state at hand
        ($obj:expr, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $obj.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    on!(g, on_select, |ui, s, n| {
        let c = s.current;
        if s.pages[c].board.selected != n {
            commit(s);
            let b = &mut s.pages[c].board;
            b.selected = n;
            open_chapter(b);
            sync(&b.rows, visible_rows(b));
            push_height(ui, b);
            push_selected(ui, b);
            fill(ui, b);
            jump(ui, b);
        }
        // the box that had the cursor may be gone now: the keys belong to the page again
        let w = ui.as_weak();
        slint::Timer::single_shot(std::time::Duration::ZERO, move || w.unwrap().invoke_focus_page());
    });
    on!(g, on_toggle, |ui, s, a| {
        let c = s.current;
        let b = &mut s.pages[c].board;
        if let Some(at) = b.open.iter().position(|&x| x == a) { b.open.remove(at); } else { b.open.push(a); }
        sync(&b.rows, visible_rows(b));
        push_height(ui, b);
    });
    on!(g, on_edited, |_ui, s, field, value| {
        let c = s.current;
        let b = &mut s.pages[c].board;
        let n = b.selected;
        let Some(row) = b.scenes.get_mut(n as usize) else { return };
        match field.as_str() { "voice" => row.voice = value.clone(), "visual" => row.shown = value.clone(), _ => row.card = value.clone() }
        set_shows(row);
        b.seq += 1;
        b.typed = true;
        ask(s, "board_edit", json!({ "index": n, "field": field.as_str(), "value": value.as_str() }));
    });
    on!(g, on_commit, |_ui, s| { commit(s); });
    on!(g, on_undo, |ui, s, redo| {
        if s.pages[s.current].board.view != "scenes" || s.pages[s.current].board.revising { return; }
        if s.pages[s.current].board.tab == 2 { crate::thumb::undo(ui, s, redo); return; }
        commit(s);
        ask(s, "board_undo", json!({ "redo": redo }));
    });
    on!(g, on_scene_menu, |ui, s, n, x, y| { scene_menu(ui, s, n, x, y); });
    on!(g, on_head_menu, |ui, s, x, y| {
        let mut items = vec![];
        if s.pages[s.current].board.made { items.push(item("head:folder:".into(), "\u{e8b7}", "Show the video in its folder")); }
        items.push(item("head:text:".into(), "\u{e8a5}", "Edit the script as text"));
        items.push(item("head:open:".into(), "\u{e8e5}", "Open another script"));
        show_menu(ui, items, x, y, 280.0);
    });
    on!(g, on_length, |_ui, s, n, secs| {
        ask(s, "board_do", json!({ "what": "length", "index": n, "seconds": if secs > 0.0 { json!(secs) } else { Value::Null } }));
    });
    on!(g, on_hear, |_ui, s, n| { commit(s); ask(s, "board_hear", if n < 0 { json!({}) } else { json!({ "index": n }) }); });
    on!(g, on_revise, |ui, s, t| {
        commit(s);
        wish(ui, s, &t);
        ui.invoke_focus_page();
    });
    on!(g, on_stop_revise, |_ui, s| { ask(s, "board_stop_revise", json!({})); });
    on!(g, on_pick_tab, |ui, s, t| {
        commit(s);
        let c = s.current;
        s.pages[c].board.tab = t;
        push_all(ui, s);
        if t == 2 { crate::thumb::open(ui, s); }
        ui.invoke_focus_page();
    });
    on!(g, on_make, |ui, s| {
        let c = s.current;
        if matches!(s.pages[c].job_state.as_str(), "running" | "waiting") || s.pages[c].board.scenes.is_empty() { return; }
        commit(s);
        make_or_ask(ui, s, c);
    });
    on!(g, on_write_new, |ui, s| {
        let c = s.current;
        s.history[c].push("classic".into());
        refresh(ui, s);
    });
    on!(g, on_open_script, |ui, s| { blank_script(ui, s); choose_file(ui, s, "scripts", "script"); });
    on!(g, on_script_file, |ui, s| { choose_file(ui, s, "scripts", "script"); });
    on!(g, on_use_script, |_ui, s, t| {
        let c = s.current;
        s.pages[c].board.script = t.to_string();
        let project = s.pages[c].board.script_project.clone();
        ask(s, "board_script_in", json!({ "text": t.as_str(), "project": project }));
    });
    on!(g, on_use_as_text, |ui, s, t| {
        let c = s.current;
        s.pages[c].classic_text = t.to_string();
        s.pages[c].board = BoardState::default();
        s.history[c].push("classic".into());
        push_page(ui, s);
        push(ui, s);
        refresh(ui, s);
    });
    on!(g, on_leave_script, |ui, s| {
        let c = s.current;
        let b = &mut s.pages[c].board;
        b.view = if b.scenes.is_empty() { "".into() } else { "scenes".into() };
        b.script.clear();
        push(ui, s);
    });
    on!(g, on_clear_log, |ui, s| { let c = s.current; s.pages[c].board.log.clear(); push_log(ui, &s.pages[c].board); });

    let p = ui.global::<Setup>();
    on!(p, on_choose, |ui, s, what, x, y| { choose(ui, s, &what, x, y); });
    on!(p, on_pick, |_ui, s, key, n| {
        let v = &s.pages[s.current].board.setup;
        let n = n as usize;
        let value = match key.as_str() {
            "aspect" => json!(if n == 0 { "9:16" } else { "16:9" }),
            "versions" => json!(n + 1),
            "ai_images_look" => v["looks"][n][0].clone(),
            "style" => v["styles"][n].clone(),
            "voice_speed" => v["speeds"][n].clone(),
            k => v[format!("{k}s").as_str()][n].clone(),   // caption_style -> caption_styles
        };
        if !value.is_null() { set(s, &key, value); }
    });
    on!(p, on_flip, |_ui, s, key, on| { set(s, &key, json!(on)); });
    on!(p, on_hero_edited, |_ui, s, t| { let c = s.current; s.pages[c].board.seq += 1; set(s, "ai_hero", json!(t.as_str())); });
    on!(p, on_new_pictures, |_ui, s| { set(s, "new_pictures", json!(true)); });
}

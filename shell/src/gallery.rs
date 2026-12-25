// The Thumbnails page on the app's side (gallery.py reads the thumbnails). A video's thumbnail is edited in its
// Storyboard, so it has one editor only; a free one on the "thumbedit" page, in the same editor (thumb.rs).
use crate::*;
use serde_json::{json, Value};

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) { let tab = s.ids[s.current]; send(s, tab, cmd, extra); }

pub fn load(ui: &StudioWindow, s: &mut State) {
    let query = ui.global::<Gallery>().get_query();
    tell(s, "thumb_desk_close", json!({}));   // the free one open in this tab is kept first, so the list has it
    let c = s.current;
    let folder = std::mem::take(&mut s.pages[c].desk).folder;
    s.pages[c].desk.folder = folder;          // Back can open it again
    tell(s, "gallery", json!({ "query": query.as_str() }));
}

// a free thumbnail in this tab: its folder, or the shape of a new one
pub fn open_free(ui: &StudioWindow, s: &mut State, folder: &str, shape: &str) {
    if !folder.is_empty() && let Some(i) = (0..s.pages.len()).find(|&i| s.pages[i].desk.folder == folder && s.on_desk(i)) {
        s.current = i;
    }
    let c = s.current;
    if s.on_desk(c) && s.pages[c].desk.folder == folder && !folder.is_empty() { push_page(ui, s); board::push_all(ui, s); refresh(ui, s); return; }
    if !s.on_desk(c) { s.history[c].push("thumbedit".into()); }
    s.pages[c].desk = Default::default();
    ui.global::<Gallery>().set_told("".into());
    ui.global::<Thumb>().set_tool("select".into());
    board::push_all(ui, s);
    refresh(ui, s);
    tell(s, "thumb_desk", json!({ "folder": folder, "shape": shape }));
}

// a video's thumbnail: its Storyboard at the Thumbnail tab
fn open_video(ui: &StudioWindow, s: &mut State, project: &str, blank: bool) {
    board::show_project(ui, s, project);
    let c = s.current;
    s.pages[c].board.tab = 2;
    board::push_all(ui, s);
    thumb::open(ui, s);
    if blank { tell(s, "thumb_do", json!({ "what": "blank" })); }
}

fn edit(ui: &StudioWindow, s: &mut State, key: &str) {
    match key.strip_prefix("free/") { Some(folder) => open_free(ui, s, folder, ""), None => open_video(ui, s, key, false) }
}

fn cards(v: &Value) -> Vec<ThumbCard> {
    v.as_array().map(|a| a.iter().map(|c| ThumbCard { key: text(&c["key"]).into(), title: text(&c["title"]).into(), info: text(&c["info"]).into(),
        tag: text(&c["tag"]).into(), picture: text(&c["picture"]).into(), has: c["has"].as_bool().unwrap_or(false) }).collect()).unwrap_or_default()
}

pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    let g = ui.global::<Gallery>();
    match kind {
        "gallery" => with(|s| {
            if text(&v["query"]) != g.get_query().as_str() { return; }
            board::sync(&s.thumbs[0], cards(&v["wide"]));
            board::sync(&s.thumbs[1], cards(&v["tall"]));
            g.set_total(v["total"].as_i64().unwrap_or(0) as i32);
            g.set_loaded(true);
        }),
        "gallery_pic" => with(|s| for list in &s.thumbs {
            if let Some((n, mut row)) = list.iter().enumerate().find(|(_, r)| r.key == text(&v["key"])) {
                row.picture = text(&v["picture"]).into();
                list.set_row_data(n, row);
            }
        }),
        "gallery_told" => { g.set_told(text(&v["text"]).into()); g.set_tone(text(&v["tone"]).into()); }
        "thumb_desk" => with(|s| if let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) {
            s.pages[i].desk.folder = text(&v["folder"]).into();
            s.pages[i].desk.gen_no = v["gen"].as_i64().unwrap_or(0);
        }),
        "thumb_gone" => with(|s| {   // deleted, or a new one that was never changed: its page goes
            let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
            s.pages[i].desk = Default::default();
            let was = s.on_desk(i);
            s.history[i].retain(|p| p != "thumbedit");
            s.history[i].dedup();
            if s.history[i].is_empty() { s.history[i].push("thumbs".into()); }
            refresh(ui, s);
            if was && i == s.current { shown(ui, s, ""); }
        }),
        _ => return false,
    }
    true
}

fn save_items(what: &str) -> [MenuItem; 2] {
    ["PNG", "JPEG"].map(|k| MenuItem { key: format!("{what}{}", k.to_lowercase()).into(), glyph: "\u{e74e}".into(), text: format!("Save as {k}").into(), ..Default::default() })
}
pub fn save_menu(ui: &StudioWindow, what: &str, x: f32, y: f32) { board::show_menu(ui, save_items(what).to_vec(), x, y, 200.0); }

// the panel for a picture's place and name; ``why`` comes back to chosen()
pub fn save_place(ui: &StudioWindow, s: &mut State, why: &str, name: &str) {
    board::choose_place(ui, s, "save", why, "Save the picture", "@pictures", name, "picture", "Save picture");
}

pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some(key) = key.strip_prefix("gallery:") else { return false };
    let (what, key) = key.split_once(':').unwrap_or((key, ""));
    match what {
        "wide" => open_free(ui, s, "", "16:9"),
        "tall" => open_free(ui, s, "", "9:16"),
        "edit" => edit(ui, s, key),
        "blank" => open_video(ui, s, key, true),
        "delete" => { let q = ui.global::<Gallery>().get_query(); tell(s, "gallery_delete", json!({ "key": key, "query": q.as_str() })); }
        "png" | "jpeg" => {
            let name = s.thumbs.iter().flat_map(|l| l.iter()).find(|r| r.key == key).map(|r| r.title.to_string()).unwrap_or_default();
            let short: String = name.trim_end_matches("...").chars().take(60).collect();
            save_place(ui, s, &format!("gallery-{what}:{key}"), &format!("{} thumbnail", if short.trim().is_empty() { "My" } else { short.trim() }));
        }
        _ => {}
    }
    true
}

pub fn chosen(_ui: &StudioWindow, s: &mut State, why: &str, path: &str, name: &str) -> bool {
    let Some((kind, key)) = why.strip_prefix("gallery-").and_then(|w| w.split_once(':')) else { return false };
    tell(s, "gallery_save", json!({ "key": key, "folder": path, "name": name, "jpg": kind == "jpeg" }));
    true
}

pub fn connect(ui: &StudioWindow) {
    let g = ui.global::<Gallery>();
    with(|s| { g.set_wide(ModelRc::from(s.thumbs[0].clone())); g.set_tall(ModelRc::from(s.thumbs[1].clone())); });
    g.on_picture(|path| board::picture(&path).unwrap_or_default());
    let w = ui.as_weak();
    g.on_search(move |_| with(|s| { let ui = w.unwrap(); ui.global::<Gallery>().set_scroll(0.0); let q = ui.global::<Gallery>().get_query(); tell(s, "gallery", json!({ "query": q.as_str() })); }));
    let w = ui.as_weak();
    g.on_edit(move |key| with(|s| { let ui = w.unwrap(); ui.global::<Gallery>().set_told("".into()); edit(&ui, s, &key) }));
    let w = ui.as_weak();
    g.on_new(move |x, y| {
        let one = |key: &str, glyph: &str, text: &str| MenuItem { key: key.into(), glyph: glyph.into(), text: text.into(), ..Default::default() };
        board::show_menu(&w.unwrap(), vec![one("gallery:wide", "\u{e7f4}", "Wide 16:9, for YouTube"), one("gallery:tall", "\u{e8ea}", "Tall 9:16, for Shorts")], x, y, 230.0);
    });
    let w = ui.as_weak();
    g.on_menu(move |key, x, y| with(|s| {
        let Some(row) = s.thumbs.iter().flat_map(|l| l.iter()).find(|r| r.key == key) else { return };
        let free = key.starts_with("free/");
        let one = |what: &str, glyph: &str, text: &str| MenuItem { key: format!("gallery:{what}:{key}").into(), glyph: glyph.into(), text: text.into(), ..Default::default() };
        let mut items = vec![one("edit", "\u{e70f}", "Edit"), MenuItem { off: !row.has, ..one("png", "\u{e74e}", "Save as PNG") }, MenuItem { off: !row.has, ..one("jpeg", "\u{e74e}", "Save as JPEG") }];
        items.push(if free { MenuItem { danger: true, line_before: true, ..one("delete", "\u{e74d}", "Delete") } } else { one("blank", "\u{e7ad}", "Start over") });
        board::show_menu(&w.unwrap(), items, x, y, 230.0);
    }));
    let w = ui.as_weak();
    g.on_save_menu(move |x, y| with(|s| { let f = s.pages[s.current].desk.folder.clone(); let items = save_items("").map(|mut i| { i.key = format!("gallery:{}:free/{f}", i.key).into(); i });
        board::show_menu(&w.unwrap(), items.to_vec(), x, y, 200.0); }));
}

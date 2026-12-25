// The Storyboard's Thumbnail tab on the app's side; the engine (thumbs.py) holds the layers.
use crate::*;
use crate::board::{colour, picture, show_menu, sync};
use serde_json::{json, Value};

#[derive(Default, Clone)]
pub struct ThumbState {
    pub folder: String,                 // a free thumbnail's folder, and the number its messages carry
    pub gen_no: i64,
    state: Value,                       // the engine's last answer
    pic: Option<slint::Image>,
    pics: std::collections::HashMap<String, slint::Image>,   // the strip's and the photos' pictures
    photos: Vec<String>,
    note: String,
    told: String,
    tone: String,
    seq: i64,                           // words typed: an older answer never overwrites them
    waiting: bool,                      // a drag step is at the engine; the newest one after it waits here
    next: Option<(f32, f32, bool)>,
    dragging: bool,
    sliding: bool,                      // a slider step is at the engine; the newest one after it waits here
    slide: Option<(String, f32)>,
    points: Vec<(f32, f32)>,
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn one(v: &Value, key: &str) -> f32 { v[key].as_f64().unwrap_or(0.0) as f32 }

fn tell(s: &mut State, cmd: &str, mut extra: Value) {
    if let Some((key, v)) = s.thumb().slide.take() { slide(s, &key, v); }   // before anything else is done
    extra["seq"] = json!(s.thumb().seq);
    extra["desk"] = json!(s.on_desk(s.current));
    ask_raw(s, cmd, extra);
}
fn ask_raw(s: &mut State, cmd: &str, extra: Value) { let tab = s.ids[s.current]; send(s, tab, cmd, extra); }
fn act(s: &mut State, what: &str) { tell(s, "thumb_do", json!({ "what": what })); }

pub fn open(ui: &StudioWindow, s: &mut State) {
    let t = s.thumb();
    t.waiting = false;
    t.sliding = false;
    t.next = None;
    ui.global::<Thumb>().set_tool("select".into());
    push(ui, s);
    tell(s, "thumb_open", json!({}));
}

pub fn undo(_ui: &StudioWindow, s: &mut State, redo: bool) { act(s, if redo { "redo" } else { "undo" }); }
pub fn can(s: &State) -> (bool, bool) {
    let v = &s.thumb_now().state;
    (v["undo"].as_bool().unwrap_or(false), v["redo"].as_bool().unwrap_or(false))
}

fn pics(t: &mut ThumbState, path: &str) -> slint::Image {
    if let Some(p) = t.pics.get(path) { return p.clone(); }
    let p = picture(path).unwrap_or_default();
    t.pics.insert(path.into(), p.clone());
    p
}

pub fn push(ui: &StudioWindow, s: &mut State) {
    let on_desk = s.on_desk(s.current);
    let t = s.thumb();
    let g = ui.global::<Thumb>();
    let v = t.state.clone();
    g.set_desk(on_desk);
    g.set_can_undo(v["undo"].as_bool().unwrap_or(false));
    g.set_can_redo(v["redo"].as_bool().unwrap_or(false));
    let list = v["layers"].as_array().cloned().unwrap_or_default();
    g.set_layers(ModelRc::new(VecModel::from(list.iter().map(|l| Layer {
        at: l["at"].as_i64().unwrap_or(0) as i32, label: text(&l["label"]).into(), glyph: text(&l["glyph"]).into(),
        hidden: l["hidden"].as_bool().unwrap_or(false) }).collect::<Vec<_>>())));
    g.set_has_picture(t.pic.is_some());
    g.set_picture(t.pic.clone().unwrap_or_default());
    g.set_photo_note(t.note.as_str().into());
    g.set_told(t.told.as_str().into());
    g.set_tone(t.tone.as_str().into());
    let photos: Vec<Pic> = t.photos.clone().iter().map(|p| Pic { path: p.into(), pic: pics(t, p), chosen: false }).collect();
    g.set_photos(ModelRc::new(VecModel::from(photos)));
    if v.is_null() { return; }
    let l = &v["layer"];
    g.set_tall(v["tall"].as_bool().unwrap_or(true));
    g.set_selected(v["selected"].as_i64().unwrap_or(0) as i32);
    g.set_kind(text(&l["kind"]).into());
    g.set_has_box(v["box"].is_array());
    if let Some(b) = v["box"].as_array() {
        let n = |i: usize| b[i].as_f64().unwrap_or(0.0) as f32;
        g.set_left(n(0)); g.set_top(n(1)); g.set_right(n(2)); g.set_bottom(n(3));
    }
    g.set_snap_x(v["snap"][0].as_bool().unwrap_or(false));
    g.set_snap_y(v["snap"][1].as_bool().unwrap_or(false));
    g.set_edited(v["edited"].as_bool().unwrap_or(false));
    g.set_saved(if !v["edited"].as_bool().unwrap_or(false) { "Automatic" } else if v["saved"].as_bool().unwrap_or(true) { "Saved" } else { "Saving..." }.into());
    g.set_changing(!text(&v["busy"]).is_empty());
    if v["seq"].as_i64().unwrap_or(0) >= t.seq && g.get_words() != text(&l["text"]) { g.set_words(text(&l["text"]).into()); }
    g.set_font(text(&l["font"]).into());
    g.set_size(one(l, "size")); g.set_outline(one(l, "outline")); g.set_tilt(one(l, "tilt")); g.set_glow(one(l, "glow"));
    g.set_width(one(l, "width")); g.set_blur(one(l, "blur")); g.set_darken(one(l, "darken"));
    g.set_brightness(one(l, "brightness")); g.set_contrast(one(l, "contrast"));
    let shade = |key: &str, none: &str| -> slint::SharedString { l[key].as_str().unwrap_or(none).to_lowercase().into() };
    g.set_color(shade("color", "#ffffff"));
    g.set_outline_color(shade("outline_color", "#ffffff"));
    g.set_glow_color(shade("glow_color", "#ffffff"));
    g.set_shadow(l["shadow"].as_bool().unwrap_or(false));
    g.set_band(l["band"].as_bool().unwrap_or(false));
    g.set_credit(text(&l["credit"]).into());
    let empty = vec![];
    let backs: Vec<Pic> = v["backgrounds"].as_array().unwrap_or(&empty).iter().map(|b| Pic {
        path: text(&b[0]).into(), pic: pics(t, text(&b[1])), chosen: b[2].as_bool().unwrap_or(false) }).collect();
    match g.get_backgrounds().as_any().downcast_ref::<VecModel<Pic>>() {
        Some(m) => sync(m, backs),
        None => g.set_backgrounds(ModelRc::new(VecModel::from(backs))),
    }
    if g.get_stickers().row_count() == 0 {
        g.set_stickers(ModelRc::new(VecModel::from(v["stickers"].as_array().unwrap_or(&empty).iter()
            .map(|p| Pic { path: text(p).into(), pic: picture(text(p)).unwrap_or_default(), chosen: false }).collect::<Vec<_>>())));
    }
}

pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    if !kind.starts_with("thumb") { return false; }
    let Some(tab) = v["tab"].as_u64() else { return true };
    with(|s| {
        let Some(i) = s.ids.iter().position(|&t| t as u64 == tab) else { return };
        let gen_no = v["gen"].as_i64().unwrap_or(0);
        let desk = gen_no < 0;   // a free thumbnail (the Thumbnails page), not the Storyboard's
        if gen_no != if desk { s.pages[i].desk.gen_no } else { s.pages[i].board.gen_no } { return; }   // of a video opened before
        let shown = i == s.current && s.on_desk(i) == desk;
        let t = if desk { &mut s.pages[i].desk } else { &mut s.pages[i].thumb };
        match kind {
            "thumb" => {
                t.state = v.clone();
                if v["drag"].as_i64() == Some(1) {   // a drag step is done: the newest one after it goes now
                    t.waiting = false;
                    if let (Some((x, y, end)), true) = (t.next.take(), shown) { step(s, x, y, end); }
                }
                if v["drag"].as_i64() == Some(2) {
                    let t = if desk { &mut s.pages[i].desk } else { &mut s.pages[i].thumb };
                    t.sliding = false;
                    if let (Some((key, value)), true) = (t.slide.take(), shown) { slide(s, &key, value); }
                }
                if shown && v["focus"].as_bool() == Some(true) {   // new words: typed over at once
                    let w = ui.as_weak();
                    slint::Timer::single_shot(std::time::Duration::from_millis(60), move || {
                        let g = w.unwrap().global::<Thumb>().get_focus_words();
                        w.unwrap().global::<Thumb>().set_focus_words(g + 1);
                    });
                }
            }
            "thumb_pic" => {
                if let Some(p) = picture(text(&v["path"])) { t.pic = Some(p); }
                let _ = std::fs::remove_file(text(&v["path"]));   // read already; dragging makes many of them
                if shown {
                    let g = ui.global::<Thumb>();
                    g.set_has_picture(t.pic.is_some());
                    g.set_picture(t.pic.clone().unwrap_or_default());
                }
                return;
            }
            "thumb_saved" => { t.state["saved"] = json!(true); }
            "thumb_photos" => {
                t.note = text(&v["note"]).into();
                if let Some(found) = v["found"].as_array() { t.photos = found.iter().map(|p| text(p).to_string()).collect(); }
            }
            _ => { t.told = text(&v["text"]).into(); t.tone = text(&v["tone"]).into(); }
        }
        if shown { push(ui, s); board::push_undo(ui, s); }
    });
    true
}

// one drag step at a time at the engine: while it draws, only the newest place of the mouse is kept
fn step(s: &mut State, x: f32, y: f32, end: bool) {
    let t = s.thumb();
    if t.waiting { t.next = Some((x, y, end)); return; }
    t.waiting = true;
    tell(s, "thumb_drag", json!({ "x": x, "y": y, "end": end, "drag": 1 }));
}

fn slide(s: &mut State, key: &str, v: f32) {
    s.thumb().sliding = true;
    tell(s, "thumb_do", json!({ "what": "set", "key": key, "value": v, "drag": 2 }));
}

fn set(s: &mut State, key: &str, value: Value) { tell(s, "thumb_do", json!({ "what": "set", "key": key, "value": value })); }

pub fn picked(_ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some(font) = key.strip_prefix("font:") else { return false };
    set(s, "font", json!(font));
    true
}

pub fn answered(_ui: &StudioWindow, s: &mut State, question: &str) { if question == "thumb-reset" { act(s, "reset"); } }

pub fn file(_ui: &StudioWindow, s: &mut State, what: &str, path: &str) {
    if !matches!(what, "background" | "picture") { return; }
    tell(s, "thumb_do", json!({ "what": what, "path": path }));
}

pub fn connect(ui: &StudioWindow) {
    let g = ui.global::<Thumb>();
    g.on_colour(|c| colour(&c));
    macro_rules! on {
        ($name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    on!(on_pick_tool, |ui, s, tool| {
        let g = ui.global::<Thumb>();
        g.set_tool(if matches!(tool.as_str(), "text" | "picture") { "select".into() } else { tool.clone() });
        match tool.as_str() {
            "text" => act(s, "text"),
            "picture" => board::choose_file(ui, s, "pictures", "picture"),
            _ => {}
        }
        if tool != "text" { ui.invoke_focus_page(); }
    });
    on!(on_press, |ui, s, x, y, unit| {
        let t = s.thumb();
        t.dragging = true;
        t.waiting = false;
        t.next = None;
        tell(s, "thumb_press", json!({ "x": x, "y": y, "unit": unit }));
        let g = ui.global::<Thumb>();
        if g.get_tool() != "select" { g.set_tool("select".into()); }
        ui.invoke_focus_page();
    });
    on!(on_drag, |_ui, s, x, y| { if s.thumb().dragging { step(s, x, y, false); } });
    on!(on_release, |_ui, s, x, y| {
        let t = s.thumb();
        if !std::mem::take(&mut t.dragging) { return; }
        // the last place the mouse was dragged to counts; a plain click moves nothing
        let moved = t.waiting || t.next.is_some();
        if moved { step(s, x, y, true); } else { tell(s, "thumb_drag", json!({ "still": true, "end": true })); }
    });
    on!(on_shape, |ui, s, tool, a, b, c, d| {
        tell(s, "thumb_do", json!({ "what": "shape", "tool": tool.as_str(), "x1": a, "y1": b, "x2": c, "y2": d }));
        ui.global::<Thumb>().set_tool("select".into());
    });
    on!(on_brush, |ui, s, x, y, phase| {
        let t = s.thumb();
        if phase == 0 { t.points.clear(); }
        t.points.push((x, y));
        let line: String = t.points.iter().enumerate().map(|(i, (x, y))| format!("{} {x} {y} ", if i == 0 { "M" } else { "L" })).collect();
        ui.global::<Thumb>().set_stroke(if phase == 2 { "".into() } else { line.into() });
        if phase == 2 {
            let points: Vec<_> = std::mem::take(&mut t.points).iter().map(|(x, y)| json!([x, y])).collect();
            if points.len() > 2 { tell(s, "thumb_do", json!({ "what": "brush", "points": points })); }
        }
    });
    on!(on_select, |ui, s, at| {
        ui.global::<Thumb>().set_tool("select".into());
        tell(s, "thumb_do", json!({ "what": "select", "at": at }));
        ui.invoke_focus_page();
    });
    on!(on_hide, |_ui, s, at| { tell(s, "thumb_do", json!({ "what": "hide", "at": at })); });
    on!(on_act, |_ui, s, what| { act(s, &what); });
    on!(on_set_number, |_ui, s, key, v| {
        let t = s.thumb();
        if t.sliding && t.slide.as_ref().is_none_or(|(k, _)| *k == key.as_str()) { t.slide = Some((key.to_string(), v)); } else { slide(s, &key, v); }
    });
    on!(on_set_color, |_ui, s, key, v| {
        let v = if v.starts_with('#') { v.to_string() } else { format!("#{v}") };
        set(s, &key, json!(v));
    });
    on!(on_set_flag, |_ui, s, key, v| { set(s, &key, json!(v)); });
    on!(on_typed, |_ui, s, t| { s.thumb().seq += 1; set(s, "text", json!(t.as_str())); });
    on!(on_choose_font, |ui, s, x, y| {
        let v = &s.thumb_now().state;
        let items = v["fonts"].as_array().map(|a| a.iter().map(|f| MenuItem { key: format!("font:{}", text(f)).into(), text: text(f).into(),
            checked: f == &v["layer"]["font"], ..Default::default() }).collect()).unwrap_or_default();
        show_menu(ui, items, x, y, 220.0);
    });
    on!(on_add_sticker, |ui, s, n| { ui.global::<Thumb>().set_tool("select".into()); tell(s, "thumb_do", json!({ "what": "sticker", "n": n })); });
    on!(on_add_photo, |ui, s, n| { ui.global::<Thumb>().set_tool("select".into()); tell(s, "thumb_photo", json!({ "n": n })); });
    on!(on_find_photos, |_ui, s, q| { tell(s, "thumb_photos", json!({ "query": q.as_str() })); });
    on!(on_background, |_ui, s, path| { tell(s, "thumb_do", json!({ "what": "background", "path": path.as_str() })); });
    on!(on_background_file, |ui, s| { board::choose_file(ui, s, "pictures", "background"); });
    on!(on_change_words, |_ui, s, t| { tell(s, "thumb_change", json!({ "text": t.as_str() })); });
    on!(on_reset, |ui, s| {
        over::sure(ui, s, "thumb-reset", "Reset to automatic?", "Your changes to this thumbnail are removed, and the app makes it from the scenes again.", "Reset");
    });
    on!(on_nudge, |_ui, s, dx, dy| { tell(s, "thumb_do", json!({ "what": "nudge", "dx": dx, "dy": dy })); });
}

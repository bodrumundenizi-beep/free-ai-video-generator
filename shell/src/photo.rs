// The Image editor on the app's side: the brush line while the mouse moves, and what the engine (photo.py) says.
// Classic's own photos are here too: the editor hands its pictures to them.
use crate::*;
use serde_json::{json, Value};

const TOOLS: [&str; 3] = ["Change", "Erase", "Remove background"];
const AMOUNTS: [&str; 3] = ["Little", "Some", "A lot"];

#[derive(Default, Clone)]
pub struct PhotoState {
    state: Value,
    pic: Option<slint::Image>,
    tries: Vec<(String, slint::Image)>,
    failed: String,
    tool: i32,
    rub: i32,
    amount: Option<i32>,
    words: String,
    quiet: bool,                 // another tool was picked: its help is shown, not the last answer
    points: Vec<(f32, f32)>,
    stroke: String,
    stale: String,               // let go, not in the picture yet
    strokes: i64,
    row: Option<(usize, usize)>, // the photo that is changed here: whose list, and which one
}

impl PhotoState {
    pub fn unsaved(&self) -> bool { self.state["changed"].as_bool().unwrap_or(false) && self.state["kept"].as_bool() == Some(false) }
    fn busy(&self) -> bool { self.state["busy"].as_str().is_some_and(|b| !b.is_empty()) }
}

#[derive(Default, Clone)]
pub struct Shot { pub path: String, pub about: String, pub show: bool, pic: slint::Image }

// what the Smart writer saw in them, beside the ones that had no words yet
pub fn told(shots: &mut [Shot], found: &Value) {
    for f in found.as_array().into_iter().flatten() {
        if let Some(p) = shots.iter_mut().find(|p| p.path == text(&f[0]) && p.about.trim().is_empty()) { p.about = text(&f[1]).into(); }
    }
}

// the photos as a job gets them
pub fn for_job(shots: &[Shot]) -> Value { shots.iter().map(|p| json!({ "path": p.path, "about": p.about, "show": p.show })).collect() }

// whose photos this tab shows and changes: 1 = Picture story's, if that page was the last of the two
fn whose(s: &State, i: usize) -> usize {
    s.history[i].iter().rev().find(|p| matches!(p.as_str(), "classic" | "story")).map_or(0, |p| (p == "story") as usize)
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) { let tab = s.ids[s.current]; send(s, tab, cmd, extra); }

pub fn push(ui: &StudioWindow, s: &State) {
    let p = &s.pages[s.current].photo;
    let (g, v) = (ui.global::<Photo>(), &p.state);
    g.set_open(!v.is_null());
    g.set_failed(p.failed.as_str().into());
    g.set_for_row(p.row.is_some());
    g.set_tool(p.tool);
    g.set_rub(p.rub);
    g.set_amount(p.amount.unwrap_or(1));
    if g.get_words() != p.words.as_str() { g.set_words(p.words.as_str().into()); }
    g.set_has_picture(p.pic.is_some());
    g.set_picture(p.pic.clone().unwrap_or_default());
    g.set_stroke(p.stroke.as_str().into());
    g.set_stale(p.stale.as_str().into());
    g.set_name(text(&v["name"]).into());
    g.set_shape(v["shape"].as_f64().unwrap_or(1.0).max(0.01) as f32);
    g.set_at(v["at"].as_i64().unwrap_or(0) as i32);
    g.set_cut(v["cut"].as_bool().unwrap_or(false));
    g.set_busy(p.busy());
    g.set_again(v["again"].as_bool().unwrap_or(false));
    g.set_text(if p.quiet && !p.busy() { "" } else { text(&v["text"]) }.into());
    g.set_tone(text(&v["tone"]).into());
    g.set_tries(ModelRc::new(VecModel::from(p.tries.iter().map(|(_, pic)| Try { pic: pic.clone() }).collect::<Vec<_>>())));
}

pub fn push_own(ui: &StudioWindow, s: &State) {
    ui.global::<Own>().set_photos(ModelRc::new(VecModel::from(s.pages[s.current].photos[whose(s, s.current)].iter().map(|p| OwnPhoto {
        pic: p.pic.clone(), about: p.about.as_str().into(), show: p.show }).collect::<Vec<_>>())));
}

pub fn shown(ui: &StudioWindow, s: &mut State) {
    push(ui, s);
    if s.pages[s.current].photo.state.is_null() { tell(s, "photo_recent", json!({})); }
}

// open a photo in this tab's editor; results that aren't saved are asked about first
fn open(ui: &StudioWindow, s: &mut State, path: &str, about: &str, row: Option<usize>, sure: bool) {
    let c = s.current;
    if s.pages[c].photo.busy() { if !on_page(s) { go(ui, s, "photo"); } return; }
    if s.pages[c].photo.unsaved() && !sure {
        let question = format!("photo-open:{}", json!({ "path": path, "about": about, "row": row }));
        over::sure(ui, s, &question, "Open another photo?", "The changed pictures you didn't save are let go.", "Open it");
        return;
    }
    let row = row.map(|n| (whose(s, c), n));
    let old = std::mem::take(&mut s.pages[c].photo);
    s.pages[c].photo = PhotoState { tool: old.tool, amount: old.amount, row, state: old.state, pic: old.pic, tries: old.tries, quiet: true, ..Default::default() };
    tell(s, "photo_open", json!({ "path": path, "about": about }));
    if !on_page(s) { go(ui, s, "photo"); } else { push(ui, s); }
}
fn on_page(s: &State) -> bool { s.history[s.current].last().map(String::as_str) == Some("photo") }

pub fn answered(ui: &StudioWindow, s: &mut State, question: &str) -> bool {
    let Some(v) = question.strip_prefix("photo-open:").and_then(|t| serde_json::from_str::<Value>(t).ok()) else { return false };
    open(ui, s, text(&v["path"]), text(&v["about"]), v["row"].as_u64().map(|n| n as usize), true);
    true
}

pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    if !kind.starts_with("photo") { return false; }
    with(|s| {
        let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
        let shown = i == s.current;
        let p = &mut s.pages[i].photo;
        match kind {
            "photo" => {
                if p.state["gen"] != v["gen"] { p.pic = None; p.stale.clear(); p.failed.clear(); }
                if p.state["text"] != v["text"] || v["at"] != p.state["at"] { p.quiet = false; }
                let old = std::mem::take(&mut p.tries);
                p.tries = v["tries"].as_array().map(|a| a.iter().map(|t| {
                    let t = text(t);
                    (t.to_string(), old.iter().find(|(o, _)| o == t).map(|(_, pic)| pic.clone()).or_else(|| board::picture(t)).unwrap_or_default())
                }).collect()).unwrap_or_default();
                p.state = v.clone();
            }
            "photo_pic" => {
                if v["gen"] != p.state["gen"] { return; }
                if let Some(pic) = board::picture(text(&v["path"])) { p.pic = Some(pic); }
                let _ = std::fs::remove_file(text(&v["path"]));   // read already; painting makes many of them
                if v["stroke"].as_i64().unwrap_or(0) >= p.strokes { p.stale.clear(); }
            }
            "photo_failed" => p.failed = text(&v["text"]).into(),
            "photo_recent" => {
                let found: Vec<Recent> = v["found"].as_array().map(|a| a.iter().map(|r| Recent { path: text(&r[0]).into(),
                    pic: board::picture(text(&r[1])).unwrap_or_default(), title: text(&r[2]).into() }).collect()).unwrap_or_default();
                ui.global::<Photo>().set_recent(ModelRc::new(VecModel::from(found)));
                return;
            }
            "photo_used" => {   // a picture for Classic or a story: a new one, or instead of the one that was changed
                let changed = v["row"].as_u64().and(s.pages[i].photo.row);
                let own = changed.map_or_else(|| whose(s, i), |(list, _)| list);
                let back = ["classic", "story"][own];
                let shot = Shot { path: text(&v["path"]).into(), about: text(&v["about"]).into(), show: true, pic: board::picture(text(&v["small"])).unwrap_or_default() };
                let list = &mut s.pages[i].photos[own];
                match v["row"].as_u64().map(|n| n as usize).filter(|&n| n < list.len()) {
                    Some(n) => { list[n].path = shot.path; list[n].pic = shot.pic; }
                    None => if list.len() < 10 && !list.iter().any(|p| p.path == shot.path) { list.push(shot); },
                }
                if v["stay"].as_bool() != Some(true) { s.pages[i].photo.row = None; }   // stay: a photo was only added
                if v["stay"].as_bool() != Some(true) && shown {
                    let h = &mut s.history[i];
                    if h.len() > 1 && h[h.len() - 2] == back { h.pop(); push_page(ui, s); refresh(ui, s); } else { go(ui, s, back); }
                }
                if shown { push_own(ui, s); }
            }
            _ => return,
        }
        if shown { push(ui, s); }
    });
    true
}

pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some(kind) = key.strip_prefix("photo-save-") else { return false };
    let v = &s.pages[s.current].photo.state;
    let name = text(&v["name"]);
    let name = format!("{} {}", name.rsplit_once('.').map(|(a, _)| a).unwrap_or(name), if v["cut"] == true { "cut out" } else { "changed" });
    gallery::save_place(ui, s, &format!("photo-{kind}"), &name);
    true
}

// from the file panel
pub fn chosen(s: &mut State, why: &str, path: &str, name: &str) -> bool {
    let Some(kind) = why.strip_prefix("photo-") else { return false };
    tell(s, "photo_save", json!({ "folder": path, "name": name, "jpg": kind == "jpeg" }));
    true
}
pub fn file(ui: &StudioWindow, s: &mut State, why: &str, path: &str) -> bool {
    match why {
        "photo-file" => open(ui, s, path, "", None, false),
        _ => return false,
    }
    true
}

pub fn connect(ui: &StudioWindow) {
    let g = ui.global::<Photo>();
    macro_rules! on {
        ($g:ident, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    on!(g, on_open_file, |ui, s| { board::choose_file(ui, s, "pictures", "photo-file"); });
    on!(g, on_open_recent, |ui, s, path| { open(ui, s, &path, "", None, false); });
    on!(g, on_line, |ui, s, x, y, phase, size| {
        let g = ui.global::<Photo>();
        let c = s.current;
        let p = &mut s.pages[c].photo;
        let shape = p.state["shape"].as_f64().unwrap_or(1.0).max(0.01) as f32;
        if phase == 0 { p.points.clear(); p.stroke.clear(); }
        use std::fmt::Write;
        let (px, py) = (x * 1000.0, y * 1000.0 / shape);
        if p.points.is_empty() { let _ = write!(p.stroke, "M {px} {py} L {} {py} ", px + 0.5); } else { let _ = write!(p.stroke, "L {px} {py} "); }
        p.points.push((x, y));
        if phase == 2 {
            p.strokes += 1;
            let line = std::mem::take(&mut p.stroke);
            p.stale.push_str(&line);
            let points: Vec<Value> = std::mem::take(&mut p.points).iter().map(|(x, y)| json!([x, y])).collect();
            let (rub, fix, n) = (g.get_rub() == 1, p.tool == 2 && p.state["cut"] == true, p.strokes);
            tell(s, "photo_stroke", json!({ "points": points, "size": size, "out": rub, "fix": fix, "n": n }));
            ui.invoke_focus_page();
        }
        let p = &s.pages[c].photo;
        g.set_stroke(p.stroke.as_str().into());
        g.set_stale(p.stale.as_str().into());
    });
    on!(g, on_act, |_ui, s, what| { tell(s, "photo_do", json!({ "what": what.as_str() })); });
    on!(g, on_pick, |_ui, s, n| { tell(s, "photo_do", json!({ "what": "pick", "n": n })); });
    on!(g, on_pick_tool, |ui, s, n| { let c = s.current; keep(ui, s); s.pages[c].photo.tool = n; s.pages[c].photo.quiet = true; push(ui, s); });
    on!(g, on_run, |ui, s, again| {
        keep(ui, s);
        let c = s.current;
        let p = &mut s.pages[c].photo;
        p.quiet = false;
        let v = json!({ "mode": TOOLS[p.tool.clamp(0, 2) as usize], "words": p.words, "amount": AMOUNTS[p.amount.unwrap_or(1).clamp(0, 2) as usize], "again": again });
        tell(s, "photo_run", v);
    });
    let w = ui.as_weak();
    g.on_save(move |x, y| gallery::save_menu(&w.unwrap(), "photo-save-", x, y));
    on!(g, on_use_it, |_ui, s| { let row = s.pages[s.current].photo.row.map(|(_, n)| n as i64).unwrap_or(-1); tell(s, "photo_use", json!({ "row": row })); });

    let o = ui.global::<Own>();
    on!(o, on_add, |ui, s| { board::choose_many(ui, s, "own-photo"); });
    on!(o, on_remove, |ui, s, i| { let c = s.current; let own = whose(s, c); if (i as usize) < s.pages[c].photos[own].len() {
        s.pages[c].photos[own].remove(i as usize);
        let row = &mut s.pages[c].photo.row;   // the one being changed keeps its place; removed: the picture is a new one
        *row = match *row { Some((l, n)) if l == own && n == i as usize => None, Some((l, n)) if l == own && n > i as usize => Some((l, n - 1)), r => r };
        push_own(ui, s); push(ui, s);
    } });
    on!(o, on_about, |_ui, s, i, t| { let c = s.current; let own = whose(s, c); if let Some(p) = s.pages[c].photos[own].get_mut(i as usize) { p.about = t.to_string(); } });
    on!(o, on_show, |ui, s, i, v| { let c = s.current; let own = whose(s, c); if let Some(p) = s.pages[c].photos[own].get_mut(i as usize) { p.show = v; push_own(ui, s); } });
    on!(o, on_change, |ui, s, i| {
        let c = s.current;
        let own = whose(s, c);
        if let Some(p) = s.pages[c].photos[own].get(i as usize).cloned() { open(ui, s, &p.path, &p.about, Some(i as usize), false); }
    });
}

// what was typed and chosen on the page stays with its tab
pub fn keep(ui: &StudioWindow, s: &mut State) {
    if !on_page(s) { return; }
    let (g, c) = (ui.global::<Photo>(), s.current);
    let p = &mut s.pages[c].photo;
    p.words = g.get_words().to_string();
    p.rub = g.get_rub();
    p.amount = Some(g.get_amount());
}

// 3D what-if and Explain a topic on the app's side: what each tab's two pages hold, and the panels for the place and
// the textures. The engine (whatifs.py) writes the story and makes the video.
use crate::*;
use serde_json::{json, Value};

pub const PAGES: [&str; 2] = ["whatif", "explain"];

#[derive(Clone)]
pub struct TopicTab {
    text: String,
    long: i32,
    shape: i32,
    place: String,      // "" = Auto
    person: String,     // its folder; "" = anyone
    looks: Value,       // {place: {surface: texture, or "" for drawn}}
    music: bool,
    short: bool,
    asked: String,      // what the written story answers
    story: Value,
    credits: String,
}
impl Default for TopicTab {
    fn default() -> Self {
        TopicTab { text: String::new(), long: 0, shape: 0, place: String::new(), person: String::new(), looks: json!({}), music: true, short: false,
                   asked: String::new(), story: Value::Null, credits: String::new() }
    }
}

// the same in every tab, and the panel that is open
#[derive(Default)]
pub struct Shared {
    people: Vec<(String, String)>,
    photo: Vec<(String, String, Vec<String>, Option<slint::Image>)>,   // key, name, the words it is found by, its picture
    drawn: Vec<(String, String)>,
    credit: String,
    place: String,                   // picked in the panel, not used yet
    looks: Value,
    panel: Value,                    // the engine's answer about the textures
    thumbs: std::collections::HashMap<String, slint::Image>,
    tiles: Rc<VecModel<LookTile>>,
    surfaces: Rc<VecModel<LookTile>>,
    rows: Rc<VecModel<StoryRow>>,
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) -> String { let tab = s.ids[s.current]; send(s, tab, cmd, extra) }
pub fn big(t: &str) -> String { let mut c = t.chars(); c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default() }
fn squeeze(t: &str) -> String { t.split_whitespace().collect::<Vec<_>>().join(" ") }
// which of the tab's two pages is in front; the what-if one when neither is
fn which(s: &State) -> usize { (s.history[s.current].last().map(String::as_str) == Some("explain")) as usize }
fn page(s: &mut State) -> &mut TopicTab { let (c, w) = (s.current, which(s)); &mut s.pages[c].topics[w] }

// the place whose surfaces can be changed: the picked one, or the first of the written story
fn where_(p: &TopicTab) -> String { if p.place.is_empty() { text(&p.story["places"][0]).into() } else { p.place.clone() } }

pub fn push(ui: &StudioWindow, s: &State) {
    let (g, p) = (ui.global::<Topic>(), &s.pages[s.current].topics[which(s)]);
    if g.get_text() != p.text.as_str() { g.set_text(p.text.as_str().into()); }
    g.set_long(p.long);
    g.set_shape(p.shape);
    let first = text(&p.story["places"][0]);
    g.set_place(if !p.place.is_empty() { big(&p.place) } else if first.is_empty() { "Auto".into() } else { format!("Auto ({})", big(first)) }.into());
    g.set_person(s.topics.people.iter().find(|(_, who)| *who == p.person && !who.is_empty()).map(|(n, _)| n.as_str()).unwrap_or("Anyone").into());
    let at = where_(p);
    g.set_can_textures(!at.is_empty());
    g.set_textures(if p.looks[&at].as_object().is_some_and(|o| !o.is_empty()) { "Your own" } else { "Auto" }.into());
    g.set_music(p.music);
    g.set_short(p.short);
    let v = &p.story;
    g.set_written(v.is_object());
    g.set_asked(if v.is_object() && !p.text.trim().is_empty() && squeeze(&p.text) != p.asked { p.asked.as_str() } else { "" }.into());
    board::sync(&s.topics.rows, v["rows"].as_array().map(|a| a.iter().map(|r| StoryRow { head: text(&r["head"]).into(), n: r["n"].as_i64().unwrap_or(0) as i32,
        text: text(&r["text"]).into(), note: text(&r["note"]).into(), tone: text(&r["tone"]).into(), board: text(&r["board"]).into(),
        wrong: r["wrong"].as_bool().unwrap_or(false), facts: text(&r["facts"]).into() }).collect()).unwrap_or_default());
    g.set_status(text(&v["status"]).into());
    g.set_warn(text(&v["warn"]).into());
    g.set_thin(text(&v["thin"]).into());
    g.set_sources(text(&v["sources"]).into());
    g.set_writer(text(&v["writer"]).into());
    g.set_writer_amber(v["writer_amber"].as_bool().unwrap_or(false));
    g.set_credits(p.credits.as_str().into());
}

pub fn shown(s: &mut State, page: &str) { if PAGES.contains(&page) { tell(s, "whatif_open", json!({ "page": page })); } }

// --- the panel -----------------------------------------------------------------------------------------------
fn push_panel(ui: &StudioWindow, s: &State) {
    let (g, t) = (ui.global::<Looks>(), &s.topics);
    let empty = ModelRc::new(VecModel::from(Vec::<LookTile>::new()));
    let query = g.get_query().to_lowercase();
    if g.get_open() == "place" {
        // as 5.7: every typed word is part of the place's name or of one of its words
        let fits = |words: &[String]| query.split_whitespace().all(|q| words.iter().any(|w| w.to_lowercase().contains(q)));
        let tile = |key: &str, name: &str, pic: Option<&slint::Image>| LookTile { key: key.into(), name: name.into(), line: "".into(),
            pic: pic.cloned().unwrap_or_default(), has_pic: pic.is_some(), on: key == t.place };
        board::sync(&t.tiles, t.photo.iter().filter(|p| fits(&p.2)).map(|p| tile(&p.0, &p.1, p.3.as_ref())).collect());
        g.set_drawn(ModelRc::new(VecModel::from(t.drawn.iter().filter(|p| fits(std::slice::from_ref(&p.0))).map(|p| tile(&p.0, &p.1, None)).collect::<Vec<_>>())));
        g.set_chosen(big(&t.place).into());
        g.set_busy(t.photo.is_empty());
        g.set_credit(t.credit.as_str().into());
        return;
    }
    let v = &t.panel;
    let surface = text(&v["surface"]);
    let pic = |id: &str| t.thumbs.get(id);
    let surfaces = v["surfaces"].as_array().cloned().unwrap_or_default();
    let now = surfaces.iter().find(|x| text(&x[0]) == surface).map(|x| text(&x[3]).to_string()).unwrap_or_default();
    board::sync(&t.surfaces, surfaces.iter().map(|x| LookTile { key: text(&x[0]).into(), name: text(&x[1]).into(), line: text(&x[2]).into(),
        pic: pic(text(&x[3])).cloned().unwrap_or_default(), has_pic: pic(text(&x[3])).is_some(), on: false }).collect());
    let mut tiles = vec![];
    if !surface.is_empty() && query.trim().is_empty() { tiles.push(LookTile { key: "".into(), name: "Drawn".into(), on: now.is_empty(), ..Default::default() }); }
    tiles.extend(v["hits"].as_array().into_iter().flatten().map(|h| LookTile { key: text(&h[0]).into(), name: text(&h[1]).into(), line: "".into(),
        pic: pic(text(&h[0])).cloned().unwrap_or_default(), has_pic: pic(text(&h[0])).is_some(), on: !now.is_empty() && now == text(&h[0]) }));
    board::sync(&t.tiles, tiles);
    g.set_drawn(empty);
    g.set_busy(v.is_null());
    g.set_surface(surface.into());
    g.set_credit(text(&v["credit"]).into());
}

fn ask_textures(ui: &StudioWindow, s: &mut State, surface: &str) {
    let g = ui.global::<Looks>();
    let place = where_(page(s));
    let msg = json!({ "place": place, "looks": s.topics.looks, "surface": surface, "text": g.get_query().as_str() });
    tell(s, "whatif_textures", msg);
}

fn open_panel(ui: &StudioWindow, s: &mut State, what: &str) {
    let g = ui.global::<Looks>();
    let p = page(s).clone();
    g.set_query("".into());
    g.set_explain(which(s) == 1);
    s.topics.place = p.place.clone();
    s.topics.looks = p.looks.clone();
    s.topics.panel = Value::Null;
    g.set_where(big(&where_(&p)).into());
    g.set_open(what.into());
    if what == "textures" { ask_textures(ui, s, ""); } else if s.topics.photo.is_empty() { tell(s, "whatif_places", json!({})); }
    push_panel(ui, s);
}

// --- from the engine -------------------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    if !kind.starts_with("whatif_") { return false; }
    with(|s| {
        let list = |k: &str| v[k].as_array().cloned().unwrap_or_default();
        match kind {
            "whatif_people" => s.topics.people = list("people").iter().map(|p| (text(&p[0]).into(), text(&p[1]).into())).collect(),
            "whatif_places" => {
                s.topics.photo = list("photo").iter().map(|p| (text(&p[0]).into(), text(&p[1]).into(),
                    p[3].as_array().map(|w| w.iter().map(|x| text(x).to_string()).collect()).unwrap_or_default(), board::picture(text(&p[2])))).collect();
                s.topics.drawn = list("drawn").iter().map(|p| (text(&p[0]).into(), text(&p[1]).into())).collect();
                s.topics.credit = text(&v["credit"]).into();
                push_panel(ui, s);
            }
            "whatif_textures" => { s.topics.panel = v.clone(); if ui.global::<Looks>().get_open() == "textures" { push_panel(ui, s); } }
            "whatif_thumb" => {
                if let Some(pic) = board::picture(text(&v["path"])) { s.topics.thumbs.insert(text(&v["tid"]).into(), pic); }
                if ui.global::<Looks>().get_open() == "textures" { push_panel(ui, s); }
            }
            "whatif_story" | "whatif_made" => {
                let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
                if s.pages[i].job != text(&v["id"]) { return; }
                let w = (text(&v["page"]) == "explain") as usize;
                let p = &mut s.pages[i];
                if kind == "whatif_made" {
                    p.topics[w].credits = text(&v["credits"]).into();
                    if i == s.current && !text(&v["credits"]).is_empty() {
                        over::ask(ui, s, over::Card { title: "Credits needed".into(), copies: text(&v["credits"]).into(), yes: "Copy credits".into(), no: "Close".into(),
                            text: "This video uses parts whose makers must be credited. Paste these lines into the video's description when you upload it (they are also saved next to the video). Giving these credits is your responsibility.".into(), ..Default::default() });
                    }
                }
                else {
                    let t = &mut p.topics[w];
                    t.story = v.clone();
                    t.asked = text(&v["question"]).into();
                    t.credits.clear();
                    reset_job(p);   // written, nothing is being made
                    s.states[i] = if i == s.current { "" } else { "written" }.into();
                    refresh(ui, s);
                    if i == s.current { push_page(ui, s); card_changed(ui); }
                }
            }
            _ => return,
        }
        push(ui, s);
    });
    true
}

// --- the page's buttons -------------------------------------------------------------------------------------------
fn write(ui: &StudioWindow, s: &mut State) {
    let (c, w) = (s.current, which(s));
    if s.busy(c) { return; }
    let p = &s.pages[c].topics[w];
    let msg = json!({ "page": PAGES[w], "text": p.text, "long": p.long == 1 && w == 0, "place": p.place });
    let id = tell(s, "whatif_write", msg);
    start_job(ui, s, c, id, PAGES[w]);
}

pub fn make(ui: &StudioWindow, s: &mut State, c: usize, w: usize, mut place: Value) {
    if s.busy(c) { return; }
    let p = &mut s.pages[c].topics[w];
    p.credits.clear();
    for (k, v) in [("page", json!(PAGES[w])), ("place", json!(p.place)), ("person", json!(p.person)), ("looks", p.looks.clone()),
                   ("shape", json!(p.shape)), ("music", json!(p.music)), ("short", json!(p.short))] { place[k] = v; }
    let tab = s.ids[c];
    let id = send(s, tab, "whatif_make", place);
    start_job(ui, s, c, id, PAGES[w]);
    push(ui, s);
}

pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some(who) = key.strip_prefix("person:") else { return false };
    page(s).person = who.into();
    push(ui, s);
    true
}

pub fn connect(ui: &StudioWindow) {
    macro_rules! on {
        ($g:ident, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    let g = ui.global::<Topic>();
    g.set_rows(ModelRc::from(with(|s| s.topics.rows.clone())));
    on!(g, on_edited, |ui, s, t| { page(s).text = t.to_string(); push(ui, s); });
    on!(g, on_example, |ui, s, t| { page(s).text = t.to_string(); push(ui, s); });
    on!(g, on_pick, |ui, s, what, n| {
        let p = page(s);
        match what.as_str() {
            "long" => { p.long = n; p.shape = n; }   // a long video is for normal YouTube, a short one for Shorts; it can be changed
            "shape" => p.shape = n, "music" => p.music = n == 1, _ => p.short = n == 1,
        }
        push(ui, s);
    });
    on!(g, on_person_menu, |ui, s, x, y| {
        let now = page(s).person.clone();
        board::show_menu(ui, s.topics.people.iter().map(|(name, who)| MenuItem { key: format!("person:{who}").into(),
            text: if who.is_empty() { "Anyone" } else { name.as_str() }.into(), checked: *who == now, ..Default::default() }).collect(), x, y, 250.0);
    });
    on!(g, on_open, |ui, s, what| { open_panel(ui, s, &what); });
    on!(g, on_write, |ui, s| { write(ui, s); });
    on!(g, on_make, |ui, s| {
        let (c, w) = (s.current, which(s));
        if s.busy(c) { return; }
        if s.prefs.ask_save {
            let (folder, tab, name) = (s.prefs.folder.clone(), s.ids[c], s.pages[c].topics[w].asked.trim_matches([' ', '?', '.']).to_string());
            board::choose_place(ui, s, "save", &format!("make-{}:{tab}", PAGES[w]), "Where should this video be saved?", &folder, &name, "", "Make video");
        } else { make(ui, s, c, w, json!({})); }
    });
    on!(g, on_play, |_ui, s| { let path = s.pages[s.current].path.clone(); tell(s, "play_file", json!({ "path": path })); });

    let g = ui.global::<Looks>();
    g.set_tiles(ModelRc::from(with(|s| s.topics.tiles.clone())));
    g.set_surfaces(ModelRc::from(with(|s| s.topics.surfaces.clone())));
    on!(g, on_search, |ui, s, _t| {
        if ui.global::<Looks>().get_open() == "place" { push_panel(ui, s); }
        else { let now = text(&s.topics.panel["surface"]).to_string(); ask_textures(ui, s, &now); }
    });
    on!(g, on_pick, |ui, s, key| {
        if ui.global::<Looks>().get_open() == "place" { s.topics.place = key.to_string(); push_panel(ui, s); return; }
        let (at, surface) = (where_(page(s)), text(&s.topics.panel["surface"]).to_string());
        if s.topics.looks[&at].is_null() { s.topics.looks[&at] = json!({}); }
        s.topics.looks[&at][&surface] = key.as_str().into();
        ask_textures(ui, s, &surface);
    });
    on!(g, on_pick_surface, |ui, s, key| { ui.global::<Looks>().set_query("".into()); ask_textures(ui, s, &key); });
    on!(g, on_auto, |ui, s| {
        let at = where_(page(s));
        if ui.global::<Looks>().get_open() == "place" { page(s).place.clear(); }
        else if let Some(all) = page(s).looks.as_object_mut() { all.remove(&at); }
        ui.global::<Looks>().set_open("".into());
        push(ui, s);
    });
    on!(g, on_use, |ui, s| {
        if ui.global::<Looks>().get_open() == "place" { page(s).place = s.topics.place.clone(); } else { page(s).looks = s.topics.looks.clone(); }
        ui.global::<Looks>().set_open("".into());
        push(ui, s);
    });
    with(|s| push(ui, s));
}

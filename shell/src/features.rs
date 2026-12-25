// Picture story, Several at once and Promo video on the app's side: what each tab's page holds, and what the
// engine (story.py, promos.py, engine.several) says about it.
use crate::*;
use serde_json::{json, Value};

const STYLES: [&str; 3] = ["Normal", "Blackboard", "Drawing"];
const BATCH: [&str; 7] = ["None", "Tech tip", "Story", "Top 5", "Motivation", "Picture story", "Explainer"];
const MAX_BATCH: usize = 20;
const LINES: [(&str, &str, &str, &str); 9] = [   // key, label, hint, the second box's hint
    ("name", "Name", "AI Video Studio", ""), ("link", "Link", "yourapp.com", ""), ("hook", "First line", "Paste text. Get a finished video.", ""),
    ("what", "What it does", "One line about it", ""), ("result", "Result", "What you get, e.g. Your video is ready", ""),
    ("feature", "Feature 1", "Short title", "A few words more (optional)"), ("feature", "Feature 2", "Short title", "A few words more (optional)"),
    ("feature", "Feature 3", "Short title", "A few words more (optional)"), ("claim", "One true claim", "Optional: a fact, e.g. Nothing is uploaded", ""),
];

// --- what a tab holds ---------------------------------------------------------------------------------------
#[derive(Default, Clone)]
pub struct StoryTab {
    text: String,
    look: i32,
    style: i32,
    straight: bool,
    asked: Vec<(String, String, Vec<String>)>,   // "What did you mean?": which line, what it said, the readings
    ok: Vec<String>,                             // short lines asked about once already
}

#[derive(Default, Clone)]
pub struct Batch {
    text: String,
    template: i32,
    shape: Option<i32>,
    rows: Vec<BatchRow>,
    summary: String,
}

#[derive(Clone)]
pub struct PromoTab {
    state: Value,
    pics: Vec<(String, slint::Image)>,
    lines: Vec<(String, String)>,
    link: String,
    tone: String,
    shape: i32,
    seconds: i32,
    volume: f32,
    effects: f32,
    music: bool,
    words: String,
    poster: Option<slint::Image>,
}
impl Default for PromoTab {
    fn default() -> Self {
        PromoTab { state: Value::Null, pics: vec![], lines: vec![Default::default(); LINES.len()], link: String::new(), tone: "default".into(),
                   shape: 0, seconds: 1, volume: 100.0, effects: 100.0, music: true, words: String::new(), poster: None }
    }
}

// the same in every tab: remembered in the settings, and the lists the engine gives
#[derive(Default)]
pub struct Shared {
    real: bool,
    own: bool,
    fewer: bool,
    must: String,
    ending: String,
    loaded: bool,                // the two lines were read once; from then on what is typed here counts
    typed: Vec<String>,          // which of the two were changed and not saved yet
    looks: Vec<String>,
    wide: bool,
    tones: Vec<(String, String, String)>,
    lines: Rc<VecModel<PromoLine>>,
    shots: Rc<VecModel<PromoShot>>,
    rows: Rc<VecModel<BatchRow>>,
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) -> String { let tab = s.ids[s.current]; send(s, tab, cmd, extra) }
fn page(s: &State) -> &str { s.history[s.current].last().map(String::as_str).unwrap_or("") }
fn squeeze(t: &str) -> String { t.split_whitespace().collect::<Vec<_>>().join(" ") }

// as draft.batch_texts: one video per block of text, an empty line between them
fn blocks(t: &str) -> Vec<String> {
    let mut all = vec![String::new()];
    for line in t.lines() {
        if line.trim().is_empty() { all.push(String::new()); } else { let b = all.last_mut().unwrap(); b.push(' '); b.push_str(line); }
    }
    all.iter().map(|b| squeeze(b)).filter(|b| !b.is_empty()).collect()
}

// --- into the window ------------------------------------------------------------------------------------------
pub fn push_all(ui: &StudioWindow, s: &State) {
    push_story(ui, s);
    push_several(ui, s);
    push_promo(ui, s);
}

fn push_story(ui: &StudioWindow, s: &State) {
    let (g, p, all) = (ui.global::<Story>(), &s.pages[s.current].story, &s.shared);
    if g.get_text() != p.text.as_str() { g.set_text(p.text.as_str().into()); }
    if g.get_must() != all.must.as_str() { g.set_must(all.must.as_str().into()); }
    if g.get_ending() != all.ending.as_str() { g.set_ending(all.ending.as_str().into()); }
    g.set_look(p.look);
    g.set_style(p.style);
    g.set_straight(p.straight);
    g.set_real(all.real);
    g.set_own(all.own);
    g.set_fewer(all.fewer);
    let asked = |key: &str| p.asked.iter().find(|a| a.0 == key);
    let list = |key: &str| -> ModelRc<slint::SharedString> {
        ModelRc::new(VecModel::from(asked(key).map(|a| a.2.iter().map(|o| o.as_str().into()).collect::<Vec<_>>()).unwrap_or_default()))
    };
    g.set_must_asked(asked("must").is_some());
    g.set_ending_asked(asked("ending").is_some());
    g.set_must_options(list("must"));
    g.set_ending_options(list("ending"));
}

fn push_several(ui: &StudioWindow, s: &State) {
    let (g, p) = (ui.global::<Several>(), &s.pages[s.current].several);
    if g.get_text() != p.text.as_str() { g.set_text(p.text.as_str().into()); }
    let n = blocks(&p.text).len();
    g.set_count(n.min(MAX_BATCH) as i32);
    g.set_count_line(match n {
        0 => "Put an empty line between two videos.".to_string(),
        1 => "1 video".into(),
        n if n > MAX_BATCH => format!("{n} texts: only the first {MAX_BATCH} are made"),
        n => format!("{n} videos"),
    }.into());
    g.set_template(p.template);
    g.set_shape(p.shape.unwrap_or(s.shared.wide as i32));
    g.set_summary(p.summary.as_str().into());
    board::sync(&s.shared.rows, p.rows.clone());
}

fn push_promo(ui: &StudioWindow, s: &State) {
    let (g, p, v) = (ui.global::<Promo>(), &s.pages[s.current].promo, &s.pages[s.current].promo.state);
    let pic = |path: &str| p.pics.iter().find(|(o, _)| o == path).map(|(_, i)| i.clone()).unwrap_or_default();
    board::sync(&s.shared.shots, v["items"].as_array().map(|a| a.iter().map(|i| PromoShot { path: text(&i[0]).into(), pic: pic(text(&i[1])),
        name: text(&i[2]).into(), on: i[3].as_bool().unwrap_or(false) }).collect()).unwrap_or_default());
    board::sync(&s.shared.lines, LINES.iter().zip(&p.lines).map(|(l, (a, b))| PromoLine { label: l.1.into(), hint: l.2.into(), text: a.as_str().into(),
        two: !l.3.is_empty(), hint2: l.3.into(), text2: b.as_str().into() }).collect());
    let logo = text(&v["logo"]);
    g.set_has_logo(!logo.is_empty());
    g.set_logo(pic(logo));
    g.set_count(text(&v["count"]).into());
    g.set_source(text(&v["source"]).into());
    g.set_note(text(&v["note"]).into());
    g.set_bad(v["bad"].as_bool().unwrap_or(false));
    g.set_told(text(&v["told"]).into());
    g.set_told_bad(v["told_bad"].as_bool().unwrap_or(false));
    g.set_busy(text(&v["busy"]).into());
    if g.get_link() != p.link.as_str() { g.set_link(p.link.as_str().into()); }
    let tone = s.shared.tones.iter().find(|t| t.0 == p.tone);
    g.set_tone(tone.map(|t| t.1.as_str()).unwrap_or("Playful").into());
    g.set_tone_line(tone.map(|t| t.2.as_str()).unwrap_or("").into());
    g.set_shape(p.shape);
    g.set_seconds(p.seconds);
    g.set_volume(p.volume);
    g.set_effects(p.effects);
    g.set_music(p.music);
    g.set_words(p.words.as_str().into());
    g.set_has_poster(p.poster.is_some());
    g.set_poster(p.poster.clone().unwrap_or_default());
}

// a page came into view: what it needs from the engine
pub fn shown(s: &mut State, page: &str) {
    keep(s);
    match page {
        "story" | "several" => { tell(s, "story_page", json!({})); }
        "promo" => { tell(s, "promo_open", json!({})); }
        _ => {}
    }
}

// --- from the engine --------------------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    let row = v["n"].as_u64().filter(|_| matches!(kind, "waiting" | "stage" | "spinner" | "progress" | "project" | "done" | "failed" | "cancelled"));
    if row.is_none() && !kind.starts_with("story_") && !kind.starts_with("promo") && kind != "written" { return false; }
    with(|s| {
        let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
        let mine = s.pages[i].job == text(&v["id"]);
        if let Some(n) = row {
            if mine { on_row(ui, s, i, n as usize, v, kind); }
            return;
        }
        match kind {
            "story_page" => {
                let all = &mut s.shared;
                all.real = v["real"].as_bool().unwrap_or(true);
                all.own = v["own"].as_bool().unwrap_or(false);
                all.fewer = v["fewer"].as_bool().unwrap_or(false);
                all.wide = v["wide"].as_bool().unwrap_or(false);
                if !all.loaded { all.must = text(&v["must"]).into(); all.ending = text(&v["ending"]).into(); }
                all.loaded = true;
                let g = ui.global::<Story>();
                if all.looks.is_empty() {
                    let looks = v["looks"].as_array().cloned().unwrap_or_default();
                    all.looks = looks.iter().map(|l| text(&l[0]).to_string()).collect();
                    g.set_looks(ModelRc::new(VecModel::from(looks.iter().map(|l| StoryLook { name: text(&l[0]).into(),
                        pic: board::picture(text(&l[1])).unwrap_or_default() }).collect::<Vec<_>>())));
                }
                g.set_notes(ModelRc::new(VecModel::from(v["notes"].as_array().map(|a| a.iter().map(|n| Note { text: text(&n[0]).into(),
                    page: text(&n[1]).into() }).collect::<Vec<_>>()).unwrap_or_default())));
            }
            "story_meaning" => {
                let p = &mut s.pages[i].story;
                p.asked = v["lines"].as_array().map(|a| a.iter().map(|l| (text(&l[0]).to_string(), text(&l[1]).to_string(),
                    l[2].as_array().map(|o| o.iter().map(|x| text(x).to_string()).collect()).unwrap_or_default())).collect()).unwrap_or_default();
                p.ok.extend(p.asked.iter().map(|a| a.1.clone()));
            }
            "story_line" => { let line = text(&v["line"]).to_string(); meant(s, i, text(&v["key"]), &line); }
            "written" if mine => {   // the story isn't made yet: its Storyboard opens, if its page is still the one in front
                let p = &mut s.pages[i];
                p.job_state = "written".into();
                p.title = text(&v["title"]).into();
                p.made_project = text(&v["project"]).into();
                let pid = p.made_project.clone();
                if i == s.current && page(s) == "story" { s.states[i].clear(); board::show_project(ui, s, &pid); }
                else { s.states[i] = "written".into(); refresh(ui, s); if i == s.current { push_page(ui, s); } }
            }
            "promo_tones" => s.shared.tones = v["tones"].as_array().map(|a| a.iter().map(|t| (text(&t[0]).to_string(), text(&t[1]).to_string(),
                text(&t[2]).to_string())).collect()).unwrap_or_default(),
            "promo" => {
                let p = &mut s.pages[i].promo;
                let mut wanted: Vec<&str> = v["items"].as_array().map(|a| a.iter().map(|x| text(&x[1])).collect()).unwrap_or_default();
                wanted.push(text(&v["logo"]));
                p.pics.retain(|(path, _)| wanted.contains(&path.as_str()));
                for path in wanted {
                    if !path.is_empty() && !p.pics.iter().any(|(o, _)| o == path) { if let Some(pic) = board::picture(path) { p.pics.push((path.into(), pic)); } }
                }
                p.state = v.clone();
            }
            "promo_filled" => {
                let p = &mut s.pages[i].promo;
                let mut feature = 0;
                for (l, box_) in LINES.iter().zip(p.lines.iter_mut()) {
                    match l.0 {
                        "name" => if box_.0.trim().is_empty() { box_.0 = text(&v["name"]).into(); },   // the user's own name stays
                        "hook" | "what" | "result" => box_.0 = text(&v[l.0]).into(),
                        "feature" => { let f = &v["features"][feature]; *box_ = (text(&f[0]).into(), text(&f[1]).into()); feature += 1; }
                        _ => {}
                    }
                }
            }
            "promo_made" if mine => {
                let p = &mut s.pages[i].promo;
                p.words = text(&v["words"]).into();
                p.poster = board::picture(text(&v["poster"]));
            }
            _ => return,
        }
        if i == s.current { push_all(ui, s); }
    });
    true
}

// one of several videos
fn on_row(ui: &StudioWindow, s: &mut State, i: usize, n: usize, v: &Value, kind: &str) {
    let p = &mut s.pages[i];
    let total = p.several.rows.len();
    let Some(row) = p.several.rows.get_mut(n) else { return };
    let place = ordinal(v["place"].as_u64().unwrap_or(2));
    match kind {
        "waiting" => { row.state = "waiting".into(); row.line = format!("Waiting: {place} in line").into(); }
        "stage" => { row.state = "making".into(); row.line = text(&v["text"]).into(); }
        "progress" => { row.state = "making".into(); row.share = v["share"].as_f64().unwrap_or(0.0) as f32; }
        "project" => { row.project = text(&v["project"]).into(); p.made_project = text(&v["project"]).into(); }
        "done" => { row.state = "done".into(); row.line = "Ready".into(); row.path = text(&v["paths"][0]).into(); }
        "failed" => { row.state = "failed".into(); row.line = text(&v["text"]).into(); }
        "cancelled" => { row.state = "stopped".into(); row.line = "Stopped".into(); }
        _ => return,
    }
    let (over, share, line) = (matches!(row.state.as_str(), "done" | "failed" | "stopped"), row.share, row.line.to_string());
    let label = format!("{} of {total}", n + 1);
    p.job_state = if kind == "waiting" { "waiting" } else { "running" }.into();
    p.stage = if total > 1 { format!("Video {label}: {line}") } else { line };
    p.share = (n as f32 + if over { 1.0 } else { share }) / total as f32;
    p.spinning = !over && share == 0.0;
    if s.states[i] != label { s.states[i] = label; refresh(ui, s); }
    if i == s.current { push_page(ui, s); push_several(ui, s); }
}

// the tab's own job ended (main.rs has set its state)
pub fn ended(ui: &StudioWindow, s: &mut State, i: usize) {
    if s.pages[i].job_kind != "several" { return; }
    let b = &mut s.pages[i].several;
    if b.rows.iter().all(|r| r.state == "waiting" && r.line == "Waiting") { b.rows.clear(); }   // refused before the first one
    for row in &mut b.rows { if matches!(row.state.as_str(), "waiting" | "making") { row.state = "stopped".into(); row.line = "Not made".into(); } }
    let made = b.rows.iter().filter(|r| r.state == "done").count();
    b.summary = format!("{made} of {} video{} made", b.rows.len(), if b.rows.len() == 1 { "" } else { "s" });
    if i == s.current { push_several(ui, s); }
}

// --- the pages' buttons ------------------------------------------------------------------------------------------
fn meant(s: &mut State, i: usize, key: &str, line: &str) {
    let p = &mut s.pages[i].story;
    p.asked.retain(|a| a.0 != key);
    p.ok.push(squeeze(line));
    if key == "must" { s.shared.must = line.into(); } else { s.shared.ending = line.into(); }
    keep_line(s, key);
}

// what was typed under My own story is remembered: when its box is left, the page changes, or the app closes
pub fn keep(s: &mut State) { for key in std::mem::take(&mut s.shared.typed) { keep_line(s, &key); } }

fn keep_line(s: &mut State, key: &str) {
    let value = if key == "must" { s.shared.must.clone() } else { s.shared.ending.clone() };
    tell(s, "story_set", json!({ "key": format!("story_{key}"), "value": value }));
}

pub fn make_story(ui: &StudioWindow, s: &mut State, c: usize, mut place: Value) {
    if s.busy(c) { return; }
    keep(s);
    let all = &s.shared;
    let (must, ending) = if all.own { (squeeze(&all.must), squeeze(&all.ending)) } else { Default::default() };
    let p = &s.pages[c].story;
    let mut picks = json!({ "style": STYLES[p.style.clamp(0, 2) as usize] });
    if p.look > 0 { if let Some(look) = all.looks.get(p.look as usize - 1) { picks["ai_images_look"] = look.as_str().into(); } }
    place["template"] = "Picture story".into();
    place["text"] = p.text.as_str().into();
    place["real"] = all.real.into();
    place["fewer"] = all.fewer.into();
    place["straight"] = (p.straight && !all.own).into();
    place["must"] = must.into();
    place["ending"] = ending.into();
    place["ok"] = json!(p.ok);
    place["picks"] = picks;
    place["photos"] = photo::for_job(&s.pages[c].photos[1]);
    s.pages[c].story.asked.clear();
    let tab = s.ids[c];
    let id = send(s, tab, "story", place);
    start_job(ui, s, c, id, "story");
    push_story(ui, s);
}

fn make_several(ui: &StudioWindow, s: &mut State) {
    let c = s.current;
    if s.busy(c) { return; }
    let shape = s.pages[c].several.shape.unwrap_or(s.shared.wide as i32);
    let b = &mut s.pages[c].several;
    b.rows = blocks(&b.text).into_iter().take(MAX_BATCH).map(|t| BatchRow { title: t.chars().take(160).collect::<String>().into(),
        line: "Waiting".into(), state: "waiting".into(), ..Default::default() }).collect();
    b.summary = if b.rows.len() == 1 { "Your video".into() } else { "Your videos".into() };
    let msg = json!({ "text": b.text, "template": BATCH[b.template.clamp(0, 6) as usize], "picks": { "aspect": if shape == 1 { "16:9" } else { "9:16" } } });
    let id = tell(s, "several", msg);
    start_job(ui, s, c, id, "several");
    push_several(ui, s);
}

pub fn make_promo(ui: &StudioWindow, s: &mut State, c: usize, mut place: Value) {
    if s.busy(c) { return; }
    let p = &mut s.pages[c].promo;
    p.words.clear();
    p.poster = None;
    let mut features = vec![];
    for (l, (a, b)) in LINES.iter().zip(&p.lines) { if l.0 == "feature" { features.push(json!([a, b])); } else { place[l.0] = a.as_str().into(); } }
    place["features"] = features.into();
    place["tone"] = p.tone.as_str().into();
    place["aspect"] = ["16:9", "9:16", "1:1"][p.shape.clamp(0, 2) as usize].into();
    place["seconds"] = [15, 20, 25][p.seconds.clamp(0, 2) as usize].into();
    place["volume"] = (p.volume as f64 / 100.0).into();
    place["effects"] = (p.effects as f64 / 100.0).into();
    place["music"] = p.music.into();
    let tab = s.ids[c];
    let id = send(s, tab, "promo", place);
    start_job(ui, s, c, id, "promo");
    push_promo(ui, s);
}

// from the file panel: a folder or a place to save; a file; several pictures
pub fn chosen(s: &mut State, why: &str, path: &str) -> bool {
    if why != "promo-folder" { return false; }
    tell(s, "promo_source", json!({ "path": path }));
    true
}
pub fn files(s: &mut State, why: &str, paths: &[String]) -> bool {
    match why {
        "promo-shots" => { tell(s, "promo_add", json!({ "paths": paths })); }
        "promo-logo" => { tell(s, "promo_logo", json!({ "path": paths[0] })); }
        "promo-readme" => { tell(s, "promo_source", json!({ "path": paths[0] })); }
        "own-photo" => for p in paths { tell(s, "photo_added", json!({ "path": p })); },
        _ => return false,
    }
    true
}

pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let c = s.current;
    if let Some(tone) = key.strip_prefix("tone:") { s.pages[c].promo.tone = tone.into(); push_promo(ui, s); return true; }
    if let Some(n) = key.strip_prefix("batch:").and_then(|n| n.parse().ok()) { s.pages[c].several.template = n; push_several(ui, s); return true; }
    false
}

pub fn connect(ui: &StudioWindow) {
    macro_rules! on {
        ($g:ident, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    let g = ui.global::<Story>();
    on!(g, on_edited, |ui, s, what, t| {
        let c = s.current;
        match what.as_str() { "text" => s.pages[c].story.text = t.to_string(), "must" => s.shared.must = t.to_string(), _ => s.shared.ending = t.to_string() }
        if what != "text" && !s.shared.typed.iter().any(|k| *k == what.as_str()) { s.shared.typed.push(what.to_string()); }
        let asked = &mut s.pages[c].story.asked;   // written in more detail: the question is answered
        if asked.iter().any(|a| a.0 == what.as_str() && t.split_whitespace().count() >= 12) { asked.retain(|a| a.0 != what.as_str()); push_story(ui, s); }
    });
    on!(g, on_left, |_ui, s, _what| { keep(s); });
    on!(g, on_pick_look, |ui, s, n| { let c = s.current; s.pages[c].story.look = n; push_story(ui, s); });
    on!(g, on_pick_style, |ui, s, n| { let c = s.current; s.pages[c].story.style = n; push_story(ui, s); });
    on!(g, on_flip, |ui, s, what, on| {
        let c = s.current;
        match what.as_str() { "straight" => s.pages[c].story.straight = on, "real" => s.shared.real = on, "own" => s.shared.own = on, _ => s.shared.fewer = on }
        if what != "straight" { tell(s, "story_set", json!({ "key": format!("story_{what}"), "value": on })); }
        push_story(ui, s);
    });
    on!(g, on_meant, |ui, s, key, line| { let c = s.current; meant(s, c, &key, &line); push_story(ui, s); });
    on!(g, on_detail, |_ui, s, key, who, whom, how| {
        tell(s, "story_merge", json!({ "key": key.as_str(), "who": who.as_str(), "whom": whom.as_str(), "how": how.as_str() }));
    });
    on!(g, on_make, |ui, s| {
        let c = s.current;
        if s.busy(c) { return; }
        if s.pages[c].story.straight && !s.shared.own && s.prefs.ask_save && !s.pages[c].story.text.trim().is_empty() {
            let (folder, tab) = (s.prefs.folder.clone(), s.ids[c]);
            board::choose_place(ui, s, "save", &format!("make-story:{tab}"), "Where should this video be saved?", &folder, "", "Named after what it says", "Make video");
        } else { make_story(ui, s, c, json!({})); }
    });

    let g = ui.global::<Several>();
    g.set_rows(ModelRc::from(with(|s| s.shared.rows.clone())));
    g.set_templates(ModelRc::new(VecModel::from(BATCH.iter().map(|t| (*t).into()).collect::<Vec<slint::SharedString>>())));
    on!(g, on_edited, |ui, s, t| { let c = s.current; s.pages[c].several.text = t.to_string(); push_several(ui, s); });
    on!(g, on_pick_template, |ui, s, n| { let c = s.current; s.pages[c].several.template = n; push_several(ui, s); });
    on!(g, on_template_menu, |ui, s, x, y| {
        let now = s.pages[s.current].several.template;
        board::show_menu(ui, BATCH.iter().enumerate().map(|(i, t)| MenuItem { key: format!("batch:{i}").into(), text: (*t).into(), checked: i as i32 == now,
            ..Default::default() }).collect(), x, y, 220.0);
    });
    on!(g, on_pick_shape, |ui, s, n| { let c = s.current; s.pages[c].several.shape = Some(n); push_several(ui, s); });
    on!(g, on_make, |ui, s| { make_several(ui, s); });
    on!(g, on_folder, |_ui, s, n| { if let Some(r) = s.pages[s.current].several.rows.get(n as usize) { show_file(&r.path); } });
    on!(g, on_open, |ui, s, n| { if let Some(pid) = s.pages[s.current].several.rows.get(n as usize).map(|r| r.project.to_string()) { board::show_project(ui, s, &pid); } });

    let g = ui.global::<Promo>();
    g.set_shots(ModelRc::from(with(|s| s.shared.shots.clone())));
    g.set_lines(ModelRc::from(with(|s| s.shared.lines.clone())));
    on!(g, on_act, |ui, s, what| {
        match what.as_str() {
            "folder" => board::choose_place(ui, s, "folder", "promo-folder", "Your app's folder", "", "", "", "Use this folder"),
            "readme" => board::choose_file(ui, s, "readme", "promo-readme"),
            "add" => board::choose_many(ui, s, "promo-shots"),
            "logo" => board::choose_file(ui, s, "pictures", "promo-logo"),
            "no-logo" => { tell(s, "promo_logo", json!({ "path": "" })); }
            "clear" => { tell(s, "promo_clear", json!({})); }
            "github" => { let link = s.pages[s.current].promo.link.clone(); tell(s, "promo_github", json!({ "link": link })); }
            "fill" => { tell(s, "promo_fill", json!({})); }
            "stop-fill" => { tell(s, "promo_stop", json!({})); }
            "play" => { let path = s.pages[s.current].path.clone(); tell(s, "play_file", json!({ "path": path })); }
            _ => {}
        }
    });
    on!(g, on_tick, |_ui, s, i, on| {
        if let Some(shot) = s.shared.shots.row_data(i as usize) { tell(s, "promo_tick", json!({ "path": shot.path.as_str(), "on": on })); }
    });
    on!(g, on_link_edited, |_ui, s, t| { let c = s.current; s.pages[c].promo.link = t.to_string(); });
    on!(g, on_edited, |_ui, s, i, second, t| {
        let c = s.current;
        if let Some(l) = s.pages[c].promo.lines.get_mut(i as usize) { if second { l.1 = t.to_string(); } else { l.0 = t.to_string(); } }
    });
    on!(g, on_tone_menu, |ui, s, x, y| {
        let now = &s.pages[s.current].promo.tone;
        board::show_menu(ui, s.shared.tones.iter().map(|t| MenuItem { key: format!("tone:{}", t.0).into(), text: t.1.as_str().into(), checked: t.0 == *now,
            ..Default::default() }).collect(), x, y, 220.0);
    });
    on!(g, on_pick, |ui, s, what, v| {
        let c = s.current;
        let p = &mut s.pages[c].promo;
        match what.as_str() { "shape" => p.shape = v as i32, "seconds" => p.seconds = v as i32, "volume" => p.volume = v, "effects" => p.effects = v, _ => p.music = v > 0.5 }
        push_promo(ui, s);
    });
    on!(g, on_make, |ui, s| {
        let c = s.current;
        if s.busy(c) { return; }
        let line = |k: &str| LINES.iter().position(|l| l.0 == k).map(|i| s.pages[c].promo.lines[i].0.trim().to_string()).unwrap_or_default();
        let name = line("name");
        if s.prefs.ask_save && !name.is_empty() && !line("hook").is_empty() {
            let (folder, tab, tone) = (s.prefs.folder.clone(), s.ids[c], ui.global::<Promo>().get_tone());
            board::choose_place(ui, s, "save", &format!("make-promo:{tab}"), "Where should this video be saved?", &folder, &format!("{name} promo ({tone})"), "", "Make promo video");
        } else { make_promo(ui, s, c, json!({})); }
    });
    with(|s| { s.shared.real = true; push_all(ui, s); });
}

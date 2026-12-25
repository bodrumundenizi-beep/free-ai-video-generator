// What opens over a page: the card in the middle (a question, a problem), the strip at the top, the question a job
// asks while it works, What's new. All inside the one window.
use crate::*;
use serde_json::{json, Value};

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }

#[derive(Default, Clone)]
pub struct Card {
    pub title: String,
    pub text: String,
    pub yes: String,
    pub no: String,          // "" = only one button
    pub danger: bool,
    pub bad: bool,           // a problem, not a question
    pub copies: String,      // lines to copy: yes copies them
    pub report: String,      // with "Report it": what goes into the report
    pub question: String,    // what yes and no mean (main.rs reads them)
    pub no_question: String,
}

// put the card up; while one is open the next one waits
pub fn ask(ui: &StudioWindow, s: &mut State, card: Card) {
    if ui.global::<Ask>().get_open() { s.asks.push_back(card); return; }
    let q = ui.global::<Ask>();
    q.set_title(card.title.as_str().into());
    q.set_text(card.text.as_str().into());
    q.set_yes(if card.yes.is_empty() { "OK" } else { card.yes.as_str() }.into());
    q.set_no(card.no.as_str().into());
    q.set_danger(card.danger);
    q.set_bad(card.bad);
    q.set_copies(card.copies.as_str().into());
    q.set_reports(!card.report.is_empty());
    s.asked = card;
    q.set_open(true);
}

// "Delete this?" with Cancel
pub fn sure(ui: &StudioWindow, s: &mut State, question: &str, title: &str, text: &str, yes: &str) {
    ask(ui, s, Card { title: title.into(), text: text.into(), yes: yes.into(), no: "Cancel".into(), danger: true, question: question.into(), ..Default::default() });
}

pub fn next(ui: &StudioWindow, s: &mut State) { if let Some(card) = s.asks.pop_front() { ask(ui, s, card); } }

fn order(cmd: &Value, args: &Value, tab: &Value) -> String {
    if text(cmd).is_empty() { String::new() } else { format!("send:{}", json!({ "cmd": cmd, "args": args, "tab": tab })) }
}

// --- the strip ----------------------------------------------------------------------------------------------------
// good news goes by itself after 6 s; a problem stays until it is closed. ``act``: "see:<tab>" or "tab:<tab>"
pub fn strip(ui: &StudioWindow, s: &mut State, good: bool, title: &str, text: &str, action: &str, act: String) {
    let g = ui.global::<Strip>();
    if good && g.get_open() && !g.get_good() { return; }   // a problem stays until it is closed; the tabs say the rest
    g.set_good(good);
    g.set_title(title.into());
    g.set_text(text.into());
    g.set_action(action.into());
    g.set_open(true);
    s.strip_act = act;
    s.strips += 1;
    if !good { return; }
    let (w, n) = (ui.as_weak(), s.strips);
    slint::Timer::single_shot(std::time::Duration::from_secs(6), move || {
        let _ = w.upgrade_in_event_loop(move |ui| if with(|s| s.strips) == n { ui.global::<Strip>().set_open(false); });
    });
}

// --- the question of a job --------------------------------------------------------------------------------------------
pub fn push_need(ui: &StudioWindow, s: &State) {
    let (g, p) = (ui.global::<Need>(), &s.pages[s.current]);
    ui.global::<Job>().set_asks(!p.need.is_null());
    if p.need.is_null() { g.set_open(false); return; }
    let v = &p.need;
    g.set_kind(text(&v["kind"]).into());
    g.set_title(text(&v["title"]).into());
    g.set_text(text(&v["text"]).into());
    g.set_picked(p.need_pick);
    if v["kind"] == "slow" {
        g.set_options(ModelRc::new(VecModel::from(v["options"].as_array().into_iter().flatten().map(|o| NeedOption {
            text: text(&o[1]).into(), line: threed::big(text(&o[2])).into() }).collect::<Vec<_>>())));
    } else { g.set_clips(ModelRc::from(p.need_clips.clone())); }
    g.set_open(!p.need_hidden);
}

fn answer(ui: &StudioWindow, s: &mut State, value: Value) {
    let (c, tab) = (s.current, s.ids[s.current]);
    if s.pages[c].need.is_null() { return; }
    let job = s.pages[c].job.clone();
    s.pages[c].need = Value::Null;
    s.states[c] = "working".into();
    send(s, tab, "answer", json!({ "job": job, "value": value }));
    push_need(ui, s);
    refresh(ui, s);
}

// --- from the engine ------------------------------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    match kind {
        "ask" => with(|s| {
            let danger = v["danger"].as_bool().unwrap_or(false);
            let no = v["no"].as_str().unwrap_or(if text(&v["cmd"]).is_empty() { "" } else { "Cancel" });
            ask(ui, s, Card { title: text(&v["title"]).into(), text: text(&v["text"]).into(), yes: text(&v["yes"]).into(), no: no.into(), danger,
                              bad: text(&v["cmd"]).is_empty(), question: order(&v["cmd"], &v["args"], &v["tab"]),
                              no_question: if v["no_args"].is_object() { order(&v["cmd"], &v["no_args"], &v["tab"]) } else { String::new() }, ..Default::default() });
        }),
        "problem" => with(|s| ask(ui, s, Card { title: text(&v["title"]).into(), text: text(&v["text"]).into(), bad: true,
                                               report: v["detail"].as_str().unwrap_or(text(&v["text"])).into(), ..Default::default() })),
        "strip" => with(|s| strip(ui, s, v["good"].as_bool().unwrap_or(true), text(&v["title"]), text(&v["text"]), "", String::new())),
        "need" | "needed" => with(|s| {
            let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
            if s.pages[i].job != text(&v["id"]) { return; }
            let p = &mut s.pages[i];
            if kind == "needed" {
                if !p.need.is_null() { p.need = Value::Null; s.states[i] = "working".into(); }
            } else {
                p.need = v.clone();
                (p.need_pick, p.need_hidden) = (0, false);
                p.need_clips = Rc::new(VecModel::from(v["rows"].as_array().into_iter().flatten().map(|r| {
                    let pic = board::picture(text(&r["still"]));
                    NeedClip { head: format!("Scene {}", r["scene"]).into(), line: text(&r["voice"]).into(), shows: format!("Looked for: {}", text(&r["visual"])).into(),
                               has_pic: pic.is_some(), pic: pic.unwrap_or_default(), next: 0 }
                }).collect::<Vec<_>>()));
                s.states[i] = "needs you".into();
                if i != s.current { let tab = s.ids[i]; strip(ui, s, true, "A video has a question for you", text(&v["title"]), "Answer", format!("tab:{tab}")); }
            }
            if i == s.current { push_need(ui, s); }
            refresh(ui, s);
        }),
        _ => return false,
    }
    true
}

// what a card's answer does: "send:{cmd, args, tab}"
pub fn run(ui: &StudioWindow, s: &mut State, question: &str) -> bool {
    let Some(v) = question.strip_prefix("send:").and_then(|t| serde_json::from_str::<Value>(t).ok()) else { return false };
    let tab = v["tab"].as_u64().map(|t| t as u32).filter(|t| s.ids.contains(t)).unwrap_or(s.ids[s.current]);
    let mut args = v["args"].clone();
    let cmd = text(&v["cmd"]);
    if cmd.starts_with("video_") { args["query"] = ui.global::<Library>().get_query().as_str().into(); }
    send(s, tab, cmd, args);
    true
}

// something lies over the page: nothing else opens by itself on top of it
pub fn covered(ui: &StudioWindow) -> bool {
    ui.global::<Ask>().get_open() || ui.global::<Menu>().get_open() || ui.global::<Files>().get_open() || ui.global::<News>().get_open()
        || ui.global::<Tips>().get_open() || ui.global::<Need>().get_open() || !ui.global::<Looks>().get_open().is_empty() || bar::is_on()
}

// Esc: the panels of this file. True when one was closed
pub fn escape(ui: &StudioWindow) -> bool {
    if ui.global::<Tips>().get_open() { ui.global::<Tips>().set_open(false); }
    else if ui.global::<News>().get_open() { ui.global::<News>().set_open(false); ui.global::<News>().invoke_read(false); }
    else if ui.global::<Need>().get_open() { ui.global::<Need>().invoke_hide(); }
    else if !ui.global::<Looks>().get_open().is_empty() { ui.global::<Looks>().set_open("".into()); }
    else if ui.global::<Strip>().get_open() { ui.global::<Strip>().set_open(false); }
    else { return false; }
    true
}

pub fn connect(ui: &StudioWindow) {
    macro_rules! on {
        ($g:expr, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    let g = ui.global::<Need>();
    on!(g, on_pick, |ui, s, n| { let c = s.current; s.pages[c].need_pick = n; push_need(ui, s); });
    on!(g, on_next, |_ui, s, i, n| {
        let rows = &s.pages[s.current].need_clips;
        if let Some(mut row) = rows.row_data(i as usize) { row.next = n; rows.set_row_data(i as usize, row); }
    });
    on!(g, on_done, |ui, s| {
        let p = &s.pages[s.current];
        let value = if p.need["kind"] == "slow" { p.need["options"][p.need_pick.max(0) as usize][0].clone() }
                    else { p.need_clips.iter().map(|r| Value::from(r.next == 1)).collect() };
        answer(ui, s, value);
    });
    on!(g, on_cancel, |ui, s| { answer(ui, s, Value::Null); });
    on!(g, on_hide, |ui, s| { let c = s.current; s.pages[c].need_hidden = true; push_need(ui, s); });
    let j = ui.global::<Job>();
    on!(j, on_answer, |ui, s| { let c = s.current; s.pages[c].need_hidden = false; push_need(ui, s); });
    on!(j, on_see, |ui, s| { let c = s.current; made::open(ui, s, c); });
    on!(j, on_report, |ui, s| {
        let p = &s.pages[s.current];
        let words = format!("{}\n{}", p.title, p.text);
        first::report(ui, s, &words);
    });
    let a = ui.global::<Ask>();
    on!(a, on_report, |ui, s| {
        let words = std::mem::take(&mut s.asked).report;
        first::report(ui, s, &words);
        next(ui, s);
    });
    on!(ui.global::<Strip>(), on_act, |ui, s| {
        let act = std::mem::take(&mut s.strip_act);
        let Some((what, tab)) = act.split_once(':') else { return };
        let Some(i) = s.ids.iter().position(|t| tab.parse() == Ok(*t)) else { return };
        select(ui, s, i);
        if what == "see" { made::open(ui, s, i); }
    });
}

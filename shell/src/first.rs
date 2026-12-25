// The setup guide, the tour, What's new, Report a problem, My voice and Windows tip on the app's side.
// The engine: firstrun.py, myvoicepage.py and tippage.py.
use crate::*;
use serde_json::{json, Value};

#[derive(Clone)]
pub struct TipTab { text: String, hook: bool, wide: bool, v: Value }
impl Default for TipTab { fn default() -> Self { TipTab { text: String::new(), hook: true, wide: false, v: Value::Null } } }

// the same in every tab
#[derive(Default)]
pub struct Shared {
    keys: Rc<VecModel<KeyRow>>,
    voice: Value,
    tips: Vec<(String, Vec<String>)>,
    report: Option<String>,      // the page is opened: what went wrong goes in; None once it is filled
}

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) -> String { let tab = s.ids[s.current]; send(s, tab, cmd, extra) }

// "Report it" somewhere: the page with what went wrong already in it
pub fn report(ui: &StudioWindow, s: &mut State, error: &str) {
    let there = last(s) == "report";
    ui.global::<Report>().set_what("".into());
    s.first.report = Some(error.into());
    go(ui, s, "report");
    if there { shown_page(ui, s, "report"); }
}

pub fn shown_page(ui: &StudioWindow, s: &mut State, page: &str) {
    match page {
        "welcome" => { tell(s, "keys", json!({})); }
        "tour" => ui.global::<Tour>().set_at(0),
        "myvoice" => { tell(s, "voice_page", json!({})); }
        "tip" if s.first.tips.is_empty() => { tell(s, "tip_open", json!({})); }
        "report" => {
            let g = ui.global::<Report>();
            if s.first.report.is_none() && !g.get_text().is_empty() { return; }   // as it was left
            let error = s.first.report.take().unwrap_or_default();
            g.set_text("".into());
            g.set_said("".into());
            tell(s, "report", json!({ "error": error }));
        }
        _ => {}
    }
}

// --- to the window -----------------------------------------------------------------------------------------------
pub fn push(ui: &StudioWindow, s: &State) { push_voice(ui, s); push_tip(ui, s); }

fn push_tip(ui: &StudioWindow, s: &State) {
    let (g, p) = (ui.global::<Tip>(), &s.pages[s.current].tip);
    if g.get_text() != p.text.as_str() { g.set_text(p.text.as_str().into()); }
    g.set_hook(p.hook);
    g.set_shape(p.wide as i32);
    g.set_note(text(&p.v["note"]).into());
    g.set_tone(text(&p.v["tone"]).into());
    g.set_busy(p.v["busy"] == true);
    let plan: Vec<slint::SharedString> = p.v["plan"].as_array().into_iter().flatten().map(|x| text(x).into()).collect();
    if g.get_plan().iter().collect::<Vec<_>>() != plan { g.set_plan(ModelRc::new(VecModel::from(plan))); }
}

fn push_voice(ui: &StudioWindow, s: &State) {
    let (g, v) = (ui.global::<Voice>(), &s.first.voice);
    if v.is_null() { return; }
    let lines: Vec<slint::SharedString> = v["sentences"].as_array().into_iter().flatten().map(|x| text(x).into()).collect();
    if g.get_sentences().row_count() != lines.len() { g.set_sentences(ModelRc::new(VecModel::from(lines))); }
    let mic = v["mic"].as_i64().unwrap_or(-1);
    let none = v["mics"].as_array().is_none_or(|a| a.is_empty());
    g.set_mic(if none { "No microphone found" } else if mic < 0 { "Default" } else { text(&v["mics"][mic as usize]) }.into());
    g.set_why(text(&v["why"]).into());
    g.set_recording(v["recording"] == true);
    let seconds = v["seconds"].as_i64().unwrap_or(0);
    g.set_clock(format!("{}:{:02}", seconds / 60, seconds % 60).into());
    g.set_has(v["has"] == true);
    g.set_installed(v["installed"] == true);
    g.set_made(v["made"] == true);
    g.set_busy(v["busy"] == true);
    g.set_share(v["share"].as_f64().unwrap_or(-1.0) as f32);
    g.set_pack(text(&v["pack"]).into());
    g.set_said(text(&v["said"]).into());
    g.set_tone(text(&v["tone"]).into());
    g.set_loaded(true);
}

fn push_tips(ui: &StudioWindow, s: &State) {
    let g = ui.global::<Tips>();
    let query = g.get_query().to_lowercase();
    let words: Vec<&str> = query.split_whitespace().collect();
    let found: Vec<(String, Vec<slint::SharedString>)> = s.first.tips.iter().map(|(name, tips)| {
        let hits = tips.iter().filter(|t| { let all = format!("{} {}", name, t).to_lowercase(); words.iter().all(|w| all.contains(w)) }).map(|t| t.as_str().into()).collect();
        (name.clone(), hits)
    }).filter(|(_, hits): &(_, Vec<_>)| !hits.is_empty()).collect();
    g.set_count(found.iter().map(|f| f.1.len()).sum::<usize>() as i32);
    g.set_groups(ModelRc::new(VecModel::from(found.into_iter().map(|(name, hits)| TipGroup { name: name.into(), tips: ModelRc::new(VecModel::from(hits)) }).collect::<Vec<_>>())));
}

// --- from the engine -----------------------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    match kind {
        "first" => with(|s| {   // what opens by itself after the start; not over what somebody already began
            if last(s) != "home" || s.history[s.current].len() > 1 || s.history.len() > 1 || over::covered(ui) { return; }
            match text(&v["show"]) {
                "news" => ui.global::<News>().set_open(true),
                "tour" => { ui.global::<Tour>().set_lead(true); go(ui, s, "tour"); }
                page => go(ui, s, page),
            }
        }),
        "open_page" => with(|s| {
            let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
            if i == s.current { go(ui, s, text(&v["page"])); }
        }),
        "keys" => with(|s| {
            let rows = v["rows"].as_array().into_iter().flatten().map(|r| KeyRow { name: text(&r[0]).into(), hint: text(&r[1]).into(), value: text(&r[2]).into(), ..Default::default() }).collect::<Vec<_>>();
            s.first.keys.set_vec(rows);
        }),
        "key_told" => with(|s| {
            let at = v["at"].as_u64().unwrap_or(0) as usize;
            if let Some(mut r) = s.first.keys.row_data(at) {
                (r.told, r.good, r.busy) = (text(&v["text"]).into(), v["good"] == true, v["busy"] == true);
                s.first.keys.set_row_data(at, r);
            }
        }),
        "keys_saved" => with(|s| {
            for p in &mut s.pages { if p.title == "Can't make it yet" { reset_job(p); } }   // now it can
            finish(ui, s, "welcome"); over::strip(ui, s, true, "Your key is saved", "The app can find stock clips now.", "", String::new()); }),
        "report" => { let g = ui.global::<Report>(); g.set_text(v["text"].as_str().unwrap_or("").into()); }
        "clip" => {
            ui.invoke_copy_text(text(&v["text"]).into());
            ui.global::<Report>().set_said(if v["why"] == "issue" { "GitHub opened in your browser. Press \"Submit new issue\" there to send it (you need a GitHub account). The report is also on your clipboard." }
                                           else { "Copied. Paste it into an email or a message." }.into());
        }
        "voice_page" => with(|s| { s.first.voice = v.clone(); push_voice(ui, s); }),
        "tip_list" => with(|s| {
            s.first.tips = v["groups"].as_array().into_iter().flatten().map(|g| (text(&g[0]).to_string(), g[1].as_array().into_iter().flatten().map(|t| text(t).to_string()).collect())).collect();
            push_tips(ui, s);
        }),
        "tip" | "tip_front" | "tip_made" => with(|s| {
            let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
            match kind {
                "tip" => {
                    s.pages[i].tip.v = v.clone();
                    if i == s.current { push_tip(ui, s); if v["busy"] != true && text(&v["note"]) != "" { tutorial::to_end(ui); } }
                }
                "tip_front" => { select(ui, s, i); bar::to_front(); }
                _ => {
                    s.pages[i].tip.v = Value::Null;
                    made::to_board(ui, s, i, text(&v["project"]), "Your tip is recorded");
                }
            }
        }),
        _ => return false,
    }
    true
}

fn last(s: &State) -> &str { s.history[s.current].last().map(String::as_str).unwrap_or("") }

// a page that was read is done: back to where it was opened, or Home
fn finish(ui: &StudioWindow, s: &mut State, page: &str) {
    if last(s) != page { return; }
    let c = s.current;
    s.history[c].pop();
    while matches!(s.history[c].last().map(String::as_str), Some("tour" | "welcome")) { s.history[c].pop(); }
    if s.history[c].is_empty() { s.history[c].push("home".into()); }
    made::arrived(ui, s);
}

pub fn gone(s: &mut State, why: &str) {
    for p in &mut s.pages { if p.tip.v["busy"] == true { p.tip.v = json!({ "note": why, "tone": "bad", "busy": false, "plan": [] }); } }
    let v = &mut s.first.voice;
    if v["busy"] == true || v["recording"] == true { v["busy"] = false.into(); v["recording"] = false.into(); v["said"] = why.into(); v["tone"] = "bad".into(); }
}

pub fn picked(_ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some(at) = key.strip_prefix("mic:").and_then(|n| n.parse::<i32>().ok()) else { return false };
    tell(s, "voice_mic", json!({ "at": at }));
    true
}

pub fn connect(ui: &StudioWindow) {
    macro_rules! on {
        ($g:expr, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    let g = ui.global::<Keys>();
    g.set_rows(ModelRc::from(with(|s| s.first.keys.clone())));
    on!(g, on_get, |_ui, s, i| { tell(s, "key_page", json!({ "at": i })); });
    on!(g, on_test, |_ui, s, i| {
        let value = s.first.keys.row_data(i as usize).map(|r| r.value.to_string()).unwrap_or_default();
        tell(s, "key_test", json!({ "at": i, "value": value }));
    });
    on!(g, on_changed_one, |_ui, s, i| {   // another key than the one that was tested
        if let Some(mut r) = s.first.keys.row_data(i as usize) && !r.told.is_empty() { r.told = "".into(); s.first.keys.set_row_data(i as usize, r); }
    });
    on!(g, on_save, |_ui, s| {
        let values: Vec<String> = s.first.keys.iter().map(|r| r.value.to_string()).collect();
        tell(s, "key_save", json!({ "values": values }));
    });
    on!(g, on_skip, |ui, s| { tell(s, "seen", json!({ "what": "welcome" })); finish(ui, s, "welcome"); });

    let g = ui.global::<Tour>();
    on!(g, on_done, |ui, s| {
        let lead = ui.global::<Tour>().get_lead();
        ui.global::<Tour>().set_lead(false);
        finish(ui, s, "tour");
        tell(s, "seen", json!({ "what": "tour", "lead": lead }));
    });
    on!(ui.global::<News>(), on_read, |_ui, s, off| { tell(s, "seen", json!({ "what": "news", "off": off })); });

    let g = ui.global::<Report>();
    on!(g, on_copy, |ui, s| { let g = ui.global::<Report>(); tell(s, "report_copy", json!({ "what": g.get_what().as_str(), "text": g.get_text().as_str() })); });
    on!(g, on_send, |ui, s| { let g = ui.global::<Report>(); tell(s, "report_open", json!({ "what": g.get_what().as_str(), "text": g.get_text().as_str() })); });

    let g = ui.global::<Voice>();
    on!(g, on_act, |_ui, s, what| {
        match what.as_str() {
            "mine" | "sample" => tell(s, "voice_hear", json!({ "what": what.as_str() })),
            what => tell(s, &format!("voice_{what}"), json!({})),   // record, make, stop, remove
        };
    });
    on!(g, on_mic_menu, |ui, s, x, y| {
        let now = s.first.voice["mic"].as_i64().unwrap_or(-1);
        let one = |at: i64, name: &str| MenuItem { key: format!("mic:{at}").into(), text: name.into(), glyph: "\u{e720}".into(), checked: at == now, ..Default::default() };
        let mut items = vec![one(-1, "Default")];
        items.extend(s.first.voice["mics"].as_array().into_iter().flatten().enumerate().map(|(n, m)| one(n as i64, text(m))));
        board::show_menu(ui, items, x, y, 330.0);
    });

    let g = ui.global::<Tip>();
    on!(g, on_edited, |_ui, s, t| { let c = s.current; s.pages[c].tip.text = t.to_string(); });
    on!(g, on_pick, |ui, s, what, n| {
        let c = s.current;
        let p = &mut s.pages[c].tip;
        if what == "hook" { p.hook = n == 1; } else { p.wide = n == 1; }
        push_tip(ui, s);
    });
    on!(g, on_record, |_ui, s| {
        let p = &s.pages[s.current].tip;
        let msg = json!({ "text": p.text, "hook": p.hook, "wide": p.wide });
        tell(s, "tip_record", msg);
    });
    on!(g, on_stop, |_ui, s| { tell(s, "tip_stop", json!({})); });
    on!(g, on_list, |ui, s| { ui.global::<Tips>().set_query("".into()); push_tips(ui, s); ui.global::<Tips>().set_open(true); });
    let g = ui.global::<Tips>();
    on!(g, on_search, |ui, s, _t| { push_tips(ui, s); });
    on!(g, on_picked, |ui, s, t| { let c = s.current; s.pages[c].tip.text = t.to_string(); push_tip(ui, s); });
}

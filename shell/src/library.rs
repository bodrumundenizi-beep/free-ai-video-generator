// My videos and the Dashboard on the app's side: the engine (library.py) reads the projects and makes the
// card pictures, this puts them on the page.
use crate::*;
use serde_json::{json, Value};

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }

fn card(v: &Value) -> VideoCard {
    VideoCard {
        id: text(&v["id"]).into(), title: text(&v["title"]).into(), info: text(&v["info"]).into(), words: text(&v["words"]).into(),
        picture: text(&v["picture"]).into(), state: "".into(), draft: v["draft"].as_bool().unwrap_or(false),
        missing: v["missing"].as_bool().unwrap_or(false), has_video: !text(&v["video"]).is_empty(),
    }
}
fn cards(v: &Value) -> Vec<VideoCard> { v.as_array().map(|a| a.iter().map(card).collect()).unwrap_or_default() }

fn tell(s: &mut State, cmd: &str, extra: Value) { let tab = s.ids[s.current]; send(s, tab, cmd, extra); }

// the page is shown: what is on it is read again (it may have changed in another tab)
pub fn load(ui: &StudioWindow, s: &mut State) {
    let query = ui.global::<Library>().get_query();
    tell(s, "videos", json!({ "query": query.as_str() }));
}
pub fn load_dash(s: &mut State) { tell(s, "dash", json!({})); }

// "working 40%" on the card of a video that is being made in a tab
pub fn push_states(ui: &StudioWindow, s: &State) {
    for list in [&s.videos, &s.recent] {
        for (n, mut row) in list.iter().enumerate() {
            let tab = (0..s.pages.len()).find(|&i| s.busy(i) && {
                let p = &s.pages[i];
                (if p.job_kind == "board" { &p.board.project } else { &p.made_project }) == row.id.as_str()
            });
            let state = tab.map(|i| s.states[i].as_str()).unwrap_or("");
            if row.state != state { row.state = state.into(); list.set_row_data(n, row); }
        }
    }
    let _ = ui;
}

pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    let (g, d) = (ui.global::<Library>(), ui.global::<Dash>());
    match kind {
        "videos" => with(|s| {
            if text(&v["query"]) != g.get_query().as_str() { return; }   // an older search
            board::sync(&s.videos, cards(&v["items"]));
            g.set_total(v["total"].as_i64().unwrap_or(0) as i32);
            g.set_loaded(true);
            push_states(ui, s);
        }),
        "video_pic" => with(|s| for list in [&s.videos, &s.recent] {
            if let Some((n, mut row)) = list.iter().enumerate().find(|(_, r)| r.id == text(&v["project"])) {
                row.picture = text(&v["picture"]).into();
                list.set_row_data(n, row);
            }
        }),
        "board_gone" => with(|s| {   // deleted: the tab that had it open is empty now
            let tab = v["tab"].as_u64();
            for i in 0..s.pages.len() {
                let p = &mut s.pages[i];
                if p.made_project == text(&v["project"]) { p.made_project.clear(); }
                if tab == Some(s.ids[i] as u64) {
                    s.pages[i].board = Default::default();
                    s.pages[i].thumb = Default::default();
                    if i == s.current { board::push_all(ui, s); }
                }
            }
        }),
        "dash" => with(|s| {
            let pairs = |x: &Value| ModelRc::new(VecModel::from(x.as_array().map(|a| a.iter().map(|p| Pair {
                name: text(&p[0]).into(), value: text(&p[1]).into() }).collect::<Vec<_>>()).unwrap_or_default()));
            d.set_made(v["made"].as_i64().unwrap_or(0) as i32);
            d.set_tiles(pairs(&v["tiles"]));
            d.set_most(pairs(&v["most"]));
            let weeks: Vec<i32> = v["weeks"].as_array().map(|a| a.iter().map(|n| n.as_i64().unwrap_or(0) as i32).collect()).unwrap_or_default();
            d.set_top(weeks.iter().copied().max().unwrap_or(1).max(1));
            d.set_weeks(ModelRc::new(VecModel::from(weeks)));
            board::sync(&s.recent, cards(&v["recent"]));
            push_states(ui, s);
            d.set_loaded(true);
        }),
        "dash_more" => {
            d.set_setup(ModelRc::new(VecModel::from(v["setup"].as_array().map(|a| a.iter().map(|l| SetupLine {
                name: text(&l[0]).into(), ready: l[1].as_bool().unwrap_or(false), button: text(&l[2]).into(), go: text(&l[3]).into(),
            }).collect::<Vec<_>>()).unwrap_or_default())));
            d.set_used(text(&v["used"]).into());
            d.set_sizes(ModelRc::new(VecModel::from(v["sizes"].as_array().map(|a| a.iter().map(|l| SizeLine {
                name: text(&l[0]).into(), value: text(&l[1]).into(), share: l[2].as_f64().unwrap_or(0.0) as f32,
            }).collect::<Vec<_>>()).unwrap_or_default())));
            d.set_more(true);
        }
        "dash_told" => d.set_told(text(&v["text"]).into()),
        _ => return false,
    }
    true
}

// what was picked in a video's menu: "video:<what>:<project>"
pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let Some((what, pid)) = key.strip_prefix("video:").and_then(|k| k.split_once(':')) else { return false };
    match what {
        "open" => board::show_project(ui, s, pid),
        "change" => {
            board::show_project(ui, s, pid);
            let c = s.current;
            s.pages[c].board.tab = 0;
            board::push_all(ui, s);
            ui.global::<Board>().set_wants_wish(true);
        }
        "rename" => ui.global::<Library>().set_renaming(pid.into()),
        "copy" | "translate" => made::of_video(ui, s, what, pid),
        _ => tell(s, &format!("video_{what}"), json!({ "project": pid })),   // play, show, delete
    }
    true
}

pub fn connect(ui: &StudioWindow) {
    let g = ui.global::<Library>();
    with(|s| {
        g.set_items(ModelRc::from(s.videos.clone()));
        ui.global::<Dash>().set_recent(ModelRc::from(s.recent.clone()));
    });
    g.on_picture(|path| board::picture(&path).unwrap_or_default());
    let w = ui.as_weak();
    g.on_open(move |pid| with(|s| board::show_project(&w.unwrap(), s, &pid)));
    let w = ui.as_weak();
    g.on_search(move |_| with(|s| { let ui = w.unwrap(); ui.global::<Library>().set_scroll(0.0); load(&ui, s); }));
    let w = ui.as_weak();
    g.on_start(move || with(|s| go(&w.unwrap(), s, "create")));
    let w = ui.as_weak();
    g.on_rename(move |pid, title| {
        let ui = w.unwrap();
        ui.global::<Library>().set_renaming("".into());
        with(|s| {
            for list in [&s.videos, &s.recent] {   // at once; the engine's answer follows
                if let Some((n, mut row)) = list.iter().enumerate().find(|(_, r)| r.id == pid) {
                    if !title.trim().is_empty() { row.title = title.trim().into(); list.set_row_data(n, row); }
                }
            }
            tell(s, "video_rename", json!({ "project": pid.as_str(), "title": title.as_str(), "query": ui.global::<Library>().get_query().as_str() }));
        });
    });
    let w = ui.as_weak();
    g.on_menu(move |pid, x, y| with(|s| {
        let Some(row) = s.videos.iter().chain(s.recent.iter()).find(|r| r.id == pid) else { return };
        let one = |what: &str, glyph: &str, label: &str| MenuItem { key: format!("video:{what}:{pid}").into(), glyph: glyph.into(), text: label.into(), ..Default::default() };
        let mut items = vec![
            one("open", "\u{e8fd}", "Open in Storyboard"),
            MenuItem { off: !row.has_video, ..one("play", "\u{e768}", "Play") },
            MenuItem { off: !row.has_video, ..one("show", "\u{e8b7}", "Show in folder") },
            MenuItem { line_before: true, ..one("change", "\u{e70f}", "Change it...") },
            one("copy", "\u{e8c8}", "Make a copy"),
            one("translate", "\u{f2b7}", "Translate"),
        ];
        let ui = w.unwrap();
        if ui.get_page() == "projects" { items.push(one("rename", "\u{e8ac}", "Rename")); }   // it is typed on the card
        items.push(MenuItem { danger: true, line_before: true, ..one("delete", "\u{e74d}", "Delete") });
        board::show_menu(&ui, items, x, y, 250.0);
    }));
    let d = ui.global::<Dash>();
    let w = ui.as_weak();
    d.on_go(move |key| with(|s| go(&w.unwrap(), s, &key)));
    let w = ui.as_weak();
    d.on_clear(move || { w.unwrap().global::<Dash>().set_told("Clearing...".into()); with(|s| tell(s, "dash_clear", json!({}))) });
}

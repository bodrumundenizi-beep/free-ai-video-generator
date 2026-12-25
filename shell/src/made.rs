// Before and after a Classic video on the app's side: A few questions, Your script, Your video is ready (it plays in
// the window: ffmpeg's frames are read here), Make a copy, Translate. The engine: draftpage.py and results.py.
use crate::*;
use serde_json::{json, Value};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

#[derive(Default, Clone)]
pub struct MadeTab {
    pub project: String,
    v: Value,
    at: usize,
    posters: Vec<Option<slint::Image>>,
    wish: String,
    copied: String,
    trouble: String,
}
#[derive(Default, Clone)]
pub struct CopyTab { pub project: String, v: Value, wide: bool, voice: String, failed: String, asked: bool }   // asked: the copy is on its way
#[derive(Default, Clone)]
pub struct WordsTab { pub project: String, v: Value, language: String, voice: String, said: Value }

fn text(v: &Value) -> &str { v.as_str().unwrap_or("") }
fn tell(s: &mut State, cmd: &str, extra: Value) -> String { let tab = s.ids[s.current]; send(s, tab, cmd, extra) }
fn strings(v: &Value) -> Vec<slint::SharedString> { v.as_array().into_iter().flatten().map(|x| text(x).into()).collect() }
fn at(list: &Value, now: &Value) -> i32 { list.as_array().and_then(|a| a.iter().position(|x| x == now)).unwrap_or(0) as i32 }
fn last(s: &State, i: usize) -> &str { s.history[i].last().map(String::as_str).unwrap_or("") }

// --- to the window -----------------------------------------------------------------------------------------------
pub fn push(ui: &StudioWindow, s: &State) { push_draft(ui, s); push_made(ui, s); push_copy(ui, s); push_words(ui, s); }

fn push_draft(ui: &StudioWindow, s: &State) {
    let (g, v) = (ui.global::<Draft>(), &s.pages[s.current].draft);
    g.set_reason(text(&v["reason"]).into());
    g.set_count(text(&v["count"]).into());
    g.set_kinds(strings(&v["kinds"]).join(", ").into());
    g.set_content(text(&v["content"]).into());
    g.set_ages(ModelRc::new(VecModel::from(strings(&v["ages"]))));
    g.set_age(at(&v["ages"], &v["age"]));
    g.set_platform(text(&v["platform"]).into());
    g.set_length(text(&v["length"]).into());
    g.set_shape((v["aspect"] == "16:9") as i32);
    g.set_writer((v["mode"] == "Quick split") as i32);
    g.set_hint(text(&v["hint"]).into());
    g.set_button(text(&v["button"]).into());
    g.set_busy(text(&v["busy"]).into());
    g.set_share(v["share"].as_f64().unwrap_or(-1.0) as f32);
    g.set_doing(text(&v["doing"]).into());
    g.set_error(text(&v["error"]).into());
    g.set_bad(v["bad"] == true);
    let x = &v["script"];
    g.set_written(x.is_object());
    if !x.is_object() { return; }
    g.set_by(text(&x["by"]).into());
    g.set_smart(x["smart"] == true);
    g.set_line(text(&x["line"]).into());
    g.set_note(text(&x["note"]).into());
    g.set_left(text(&x["left"]).into());
    g.set_longer(text(&x["longer"]).into());
    // the rows are new only when the script is: a busy note comes several times a second
    let lines: Vec<ScriptLine> = x["scenes"].as_array().into_iter().flatten().map(|l| ScriptLine { voice: text(&l[0]).into(), shows: text(&l[1]).into() }).collect();
    if g.get_lines().iter().collect::<Vec<_>>() != lines { g.set_lines(ModelRc::new(VecModel::from(lines))); }
    let gone: Vec<LeftLine> = x["dropped"].as_array().into_iter().flatten().map(|l| LeftLine { index: l[0].as_i64().unwrap_or(0) as i32, text: text(&l[1]).into() }).collect();
    if g.get_dropped().iter().collect::<Vec<_>>() != gone { g.set_dropped(ModelRc::new(VecModel::from(gone))); }
}

fn push_made(ui: &StudioWindow, s: &State) {
    let (g, p) = (ui.global::<Made>(), &s.pages[s.current].made);
    let v = &p.v;
    g.set_loaded(!v.is_null());
    g.set_gone(v["gone"] == true);
    if g.get_wish() != p.wish.as_str() { g.set_wish(p.wish.as_str().into()); }
    g.set_copied(p.copied.as_str().into());
    g.set_trouble(p.trouble.as_str().into());
    let one = &v["videos"][p.at];
    let wide = one["wide"] == true;
    let length = text(&one["length"]);
    g.set_info(format!("{}{}  ·  {}  ·  saved in {}", text(&v["title"]).trim_end_matches(['.', ' ']), if length.is_empty() { String::new() } else { format!("  ·  {length}") },
                       if wide { "Wide" } else { "Tall" }, text(&one["folder"])).into());
    let (w, h) = (one["w"].as_f64().unwrap_or(9.0), one["h"].as_f64().unwrap_or(16.0));
    g.set_ratio(if h > 0.0 { (w / h) as f32 } else { 0.5625 });
    let pic = p.posters.get(p.at).cloned().flatten();
    g.set_has_poster(pic.is_some());
    g.set_poster(pic.unwrap_or_default());
    let names = strings(&v["names"]);
    if g.get_names().iter().collect::<Vec<_>>() != names { g.set_names(ModelRc::new(VecModel::from(names))); }
    g.set_at(p.at as i32);
    g.set_both(if v["both"] == true { "Both shapes were made" } else { "Two were made: keep the one you like" }.into());
    let post = strings(&v["post"]);
    let rows: Vec<Posting> = ["Title", "Description", "Tags"].iter().zip(post).filter(|(_, t)| !t.trim().is_empty()).map(|(n, t)| Posting { name: (*n).into(), text: t }).collect();
    if g.get_post().iter().collect::<Vec<_>>() != rows { g.set_post(ModelRc::new(VecModel::from(rows))); }
    g.set_writing(v["writing"] == true);
    g.set_has_thumb(one["thumb"] == true);
    g.set_tip(v["tip"] == true);
}

fn push_copy(ui: &StudioWindow, s: &State) {
    let (g, page) = (ui.global::<Copy>(), last(s, s.current));
    let p = &s.pages[s.current];
    let c = &p.copy;
    // the head of both pages: the video's own picture and name
    let (project, title) = if page == "translate" { (&p.words.project, text(&p.words.v["title"])) } else { (&c.project, text(&c.v["title"])) };
    let row = s.videos.iter().chain(s.recent.iter()).find(|r| r.id == project.as_str());
    let path = row.as_ref().map(|r| r.picture.to_string()).unwrap_or_default();
    let pic = board::picture(&path);
    g.set_has_pic(pic.is_some());
    g.set_wide_pic(pic.as_ref().is_some_and(|i| i.size().width > i.size().height));
    g.set_pic(pic.unwrap_or_default());
    g.set_title(if title.is_empty() { row.map(|r| r.title.to_string()).unwrap_or_default() } else { title.to_string() }.into());
    g.set_loaded(!c.v.is_null());
    g.set_gone(c.v["gone"] == true);
    g.set_shape(c.wide as i32);
    g.set_voice(voice_name(&c.v["voices"], &c.voice).into());
    g.set_note(text(if (c.v["wide"] == true) == c.wide { &c.v["same"] } else { &c.v["other"] }).into());
    g.set_failed(c.failed.as_str().into());
}

fn voice_name<'a>(voices: &'a Value, id: &str) -> &'a str { voices.as_array().into_iter().flatten().find(|x| text(&x[0]) == id).map(|x| text(&x[1])).unwrap_or("") }

fn language(w: &WordsTab) -> &Value { w.v["languages"].as_array().into_iter().flatten().find(|l| text(&l[0]) == w.language).unwrap_or(&Value::Null) }

fn push_words(ui: &StudioWindow, s: &State) {
    let (g, w) = (ui.global::<Words>(), &s.pages[s.current].words);
    g.set_loaded(!w.v.is_null());
    g.set_gone(w.v["gone"] == true);
    g.set_language(w.language.as_str().into());
    let l = language(w);
    g.set_voice(if w.voice.is_empty() { format!("Auto ({})", text(&l[1])) } else { voice_name(&l[2], &w.voice).to_string() }.into());
    g.set_note(text(&w.v["note"]).into());
    g.set_said(text(&w.said["text"]).into());
    g.set_tone(text(&w.said["tone"]).into());
    g.set_busy(w.said["busy"] == true);
}

// --- playing it ------------------------------------------------------------------------------------------------------
#[link(name = "winmm")]
unsafe extern "system" { fn PlaySoundW(name: *const u16, module: isize, flags: u32) -> i32; }

static RUN: AtomicU32 = AtomicU32::new(0);   // which playing is the one that counts
thread_local! { static CHILD: RefCell<Option<std::process::Child>> = const { RefCell::new(None) }; }

pub fn hush(ui: &StudioWindow) {
    RUN.fetch_add(1, Ordering::SeqCst);
    end_child();
    let g = ui.global::<Made>();
    if g.get_state() != "" { g.set_state("".into()); g.set_frame(Default::default()); }
}

pub fn end_child() {
    if let Some(mut c) = CHILD.with(|c| c.borrow_mut().take()) {
        let _ = c.kill();
        let _ = c.wait();
        unsafe { PlaySoundW(std::ptr::null(), 0, 0); }
    }
}

fn start(ui: &StudioWindow, v: &Value) -> bool {
    use std::io::Read;
    use std::os::windows::process::CommandExt;
    use std::process::{Command, Stdio};
    let run = RUN.fetch_add(1, Ordering::SeqCst) + 1;
    end_child();
    let (w, h, fps) = (v["w"].as_u64().unwrap_or(0) as u32, v["h"].as_u64().unwrap_or(0) as u32, v["fps"].as_f64().unwrap_or(24.0));
    let Ok(mut child) = Command::new(text(&v["ffmpeg"])).args(["-hide_banner", "-nostdin", "-loglevel", "error", "-i", text(&v["path"]), "-an", "-vf"])
        .arg(format!("fps={fps},scale={w}:{h}")).args(["-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).creation_flags(0x0800_0000).spawn() else { return false };
    let Some(mut out) = child.stdout.take() else { return false };
    CHILD.with(|c| *c.borrow_mut() = Some(child));
    let sound: Vec<u16> = text(&v["sound"]).encode_utf16().chain(Some(0)).collect();
    let weak = ui.as_weak();
    std::thread::spawn(move || {
        let mut frame = vec![0u8; w as usize * h as usize * 3];
        let shown = Arc::new(AtomicBool::new(true));   // the window has taken the last frame
        let (mut began, mut n) = (None, 0u32);
        while out.read_exact(&mut frame).is_ok() {
            if RUN.load(Ordering::SeqCst) != run { return; }
            let began = *began.get_or_insert_with(|| {   // sound and pictures start together, at the first frame
                if sound.len() > 1 { unsafe { PlaySoundW(sound.as_ptr(), 0, 0x20000 | 1 | 2); } }   // a file, at once, no beep if it's gone
                Instant::now()
            });
            let due = began + Duration::from_secs_f64(n as f64 / fps);
            n += 1;
            let now = Instant::now();
            if due > now { std::thread::sleep(due - now); }
            else if now - due > Duration::from_millis(80) { continue; }   // late: this one is left out, the sound goes on
            if !shown.swap(false, Ordering::SeqCst) { continue; }
            let pixels = slint::SharedPixelBuffer::<slint::Rgb8Pixel>::clone_from_slice(&frame, w, h);
            let taken = shown.clone();
            let _ = weak.upgrade_in_event_loop(move |ui| {
                if RUN.load(Ordering::SeqCst) == run {
                    let g = ui.global::<Made>();
                    g.set_frame(slint::Image::from_rgb8(pixels));
                    if g.get_state() != "playing" { g.set_state("playing".into()); }
                }
                taken.store(true, Ordering::SeqCst);
            });
        }
        std::thread::sleep(Duration::from_millis(250));   // the last frame is seen
        let _ = weak.upgrade_in_event_loop(move |ui| if RUN.load(Ordering::SeqCst) == run { hush(&ui); });
    });
    true
}

// --- the pages open ------------------------------------------------------------------------------------------------------
fn project_of(p: &TabPage) -> &str {
    match p.job_kind.as_str() { "board" => &p.board.project, "classic" | "story" => &p.made_project, _ => "" }
}
// the tab's last job made a video that has a page of its own
pub fn has_page(p: &TabPage) -> bool { p.job_state == "done" && !project_of(p).is_empty() }

pub fn open(ui: &StudioWindow, s: &mut State, i: usize) {
    let project = project_of(&s.pages[i]).to_string();
    if project.is_empty() { return; }
    if s.pages[i].made.project != project { s.pages[i].made = Default::default(); }
    let p = &mut s.pages[i].made;
    (p.project, p.at) = (project, 0);
    if last(s, i) != "result" { s.history[i].push("result".into()); }
    s.states[i].clear();   // seen
    if i == s.current { arrived(ui, s); } else { refresh(ui, s); }
}

// the tab in front shows another page now
pub fn arrived(ui: &StudioWindow, s: &mut State) {
    push_page(ui, s);
    board::push_all(ui, s);
    refresh(ui, s);
    shown(ui, s, "");
}

// a job ended well. A project's video opens its page by itself when that surprises nobody; else a strip says so
pub fn done(ui: &StudioWindow, s: &mut State, i: usize) {
    let p = &s.pages[i];
    let (kind, tab, name) = (p.job_kind.clone(), s.ids[i], title_of(last(s, i), s));
    let file = std::path::Path::new(&p.path).file_stem().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    if has_page(p) {
        if i == s.current && last(s, i) == kind && s.key_at.elapsed() > Duration::from_secs(8) && !over::covered(ui) { open(ui, s, i); }
        else { over::strip(ui, s, true, "Your video is ready", &file, "See it", format!("see:{tab}")); }
    } else if i != s.current || last(s, i) != kind {
        let (title, line) = if kind == "several" { ("Your videos are made", "They are in My videos.".to_string()) } else { ("Your video is ready", if file.is_empty() { name } else { file }) };
        over::strip(ui, s, true, title, &line, "Show it", format!("tab:{tab}"));
    }
}

// a video in the Storyboard of tab i, whichever tab is in front
pub fn to_board(ui: &StudioWindow, s: &mut State, i: usize, project: &str, title: &str) {
    if i == s.current { board::show_project(ui, s, project); return; }
    board::open(s, i, project);
    if last(s, i) != "board" { s.history[i].push("board".into()); }
    refresh(ui, s);
    let tab = s.ids[i];
    over::strip(ui, s, true, title, "It is open in its tab's Storyboard.", "Show it", format!("tab:{tab}"));
}

// the page in front changed: what plays stops, and a page that came into view is filled
pub fn shown_page(s: &mut State, page: &str, before: &str) {
    let c = s.current;
    match page {
        "questions" if before == "script" => { s.pages[c].draft["view"] = "questions".into(); tell(s, "draft_view", json!({ "view": "questions" })); }
        "result" => { let project = s.pages[c].made.project.clone(); tell(s, "made_open", json!({ "project": project })); }
        "copy" => { let project = s.pages[c].copy.project.clone(); tell(s, "copy_page", json!({ "project": project })); }
        "translate" => { let project = s.pages[c].words.project.clone(); tell(s, "translate_page", json!({ "project": project })); }
        _ => {}
    }
}

// My videos' "Make a copy" and "Translate"
pub fn of_video(ui: &StudioWindow, s: &mut State, what: &str, project: &str) {
    let p = &mut s.pages[s.current];
    if what == "copy" { if p.copy.project != project { p.copy = CopyTab { project: project.into(), ..Default::default() }; } }
    else if p.words.project != project {
        if p.words.said["busy"] == true { let _ = tell(s, "translate_stop", json!({})); }
        let c = s.current;
        s.pages[c].words = WordsTab { project: project.into(), ..Default::default() };
    }
    go(ui, s, what);
}

// --- from the engine ----------------------------------------------------------------------------------------------------------
pub fn on_message(ui: &StudioWindow, v: &Value, kind: &str) -> bool {
    if !matches!(kind, "draft" | "draft_refused" | "draft_saved" | "photos_about" | "made" | "made_gone" | "made_play" | "post_text" | "copy_page" | "copy_made"
                 | "copy_failed" | "translate_page" | "translate_say" | "translated") { return false; }
    with(|s| {
        if kind == "post_text" {   // whichever tab shows this video
            for p in &mut s.pages { if p.made.project == text(&v["project"]) && p.made.v.is_object() { p.made.v["post"] = v["post"].clone(); p.made.v["writing"] = false.into(); } }
            push_made(ui, s);
            return;
        }
        let Some(i) = s.ids.iter().position(|&t| Some(t as u64) == v["tab"].as_u64()) else { return };
        let front = i == s.current;
        match kind {
            "draft" => {
                let p = &mut s.pages[i];
                let new = p.draft["gen"] != v["gen"];
                let turned = !new && p.draft["view"] == "questions" && v["view"] == "script";
                p.draft = v.clone();
                let page = last(s, i);
                let to = if new && page == "classic" { "questions" } else if turned && page == "questions" { "script" } else { "" };
                if !to.is_empty() {
                    s.history[i].push(to.into());
                    if front { arrived(ui, s); } else { refresh(ui, s); }
                } else if front { push_draft(ui, s); }
            }
            "draft_refused" => {
                let p = &mut s.pages[i];
                reset_job(p);
                (p.job_state, p.job_kind, p.title, p.text) = ("failed".into(), "classic".into(), "Can't make it yet".into(), text(&v["text"]).into());
                if front { push_page(ui, s); card_changed(ui); }
            }
            "draft_saved" => to_board(ui, s, i, text(&v["project"]), "Your script is written"),
            "photos_about" => {
                photo::told(&mut s.pages[i].photos[0], &v["found"]);
                if front { photo::push_own(ui, s); }
            }
            "made" | "made_gone" => {
                let p = &mut s.pages[i].made;
                if p.project != text(&v["project"]) { return; }
                p.v = v.clone();
                p.v["gone"] = (kind == "made_gone").into();
                p.posters = v["videos"].as_array().into_iter().flatten().map(|x| board::picture(text(&x["poster"]))).collect();
                if p.at >= p.posters.len() { p.at = 0; }
                if front { push_made(ui, s); }
            }
            "made_play" => {
                if !front || last(s, i) != "result" || ui.global::<Made>().get_state() != "loading" { return; }
                let p = &mut s.pages[i].made;
                if text(&p.v["videos"][p.at]["path"]) != text(&v["path"]) { return; }
                p.trouble = text(&v["error"]).into();
                if p.trouble.is_empty() && !start(ui, v) { p.trouble = "It can't be played here. Try Open in player.".into(); }
                if !p.trouble.is_empty() { hush(ui); push_made(ui, s); }
            }
            "copy_page" => {
                let p = &mut s.pages[i].copy;
                if p.project != text(&v["project"]) { return; }
                if p.v.is_null() || p.v["gone"] == true { p.wide = v["wide"] == true; p.voice = text(&v["voice"]).into(); }
                (p.v, p.asked) = (v.clone(), false);
                if front { push_copy(ui, s); }
            }
            "copy_failed" => { (s.pages[i].copy.failed, s.pages[i].copy.asked) = (text(&v["text"]).into(), false); if front { push_copy(ui, s); } }
            "copy_made" => {
                let project = text(&v["project"]).to_string();
                s.pages[i].copy = Default::default();
                leave(s, i, "copy");
                to_board(ui, s, i, &project, "Your copy is ready to look at");
                if v["make"] == true { board::make_or_ask(ui, s, i); }
            }
            "translate_page" => {
                let p = &mut s.pages[i].words;
                if p.project != text(&v["project"]) { return; }
                p.v = v.clone();
                if p.language.is_empty() || language(p).is_null() {
                    let all = v["languages"].as_array().cloned().unwrap_or_default();
                    p.language = all.iter().find(|l| l[0] == "Spanish").or(all.first()).map(|l| text(&l[0]).to_string()).unwrap_or_default();
                }
                if front { push_copy(ui, s); push_words(ui, s); }
            }
            "translate_say" => {
                if s.pages[i].words.project != text(&v["project"]) { return; }
                s.pages[i].words.said = v.clone();
                if front { push_words(ui, s); }
            }
            _ => {   // translated: a copy to read first
                let project = text(&v["project"]).to_string();
                s.pages[i].words = Default::default();
                leave(s, i, "translate");
                to_board(ui, s, i, &project, "Your video is translated");
                let tab = s.ids[i];
                send(s, tab, "translated_note", json!({}));
            }
        }
    });
    true
}

// its work is done: Back doesn't lead to this page any more
fn leave(s: &mut State, i: usize, page: &str) { if last(s, i) == page && s.history[i].len() > 1 { s.history[i].pop(); } }

// the engine is gone: nothing is written or translated any more
pub fn gone(s: &mut State, why: &str) {
    for (p, state) in s.pages.iter_mut().zip(&mut s.states) {
        if state == "needs you" { state.clear(); }
        if text(&p.draft["busy"]) != "" { for k in ["busy", "doing"] { p.draft[k] = "".into(); } p.draft["error"] = why.into(); p.draft["bad"] = true.into(); }
        if p.words.said["busy"] == true { p.words.said = json!({ "text": why, "tone": "bad" }); }
        if p.made.v["writing"] == true { p.made.v["writing"] = false.into(); }
        p.need = Value::Null;
        p.copy.asked = false;
    }
}

// --- the pages' buttons ---------------------------------------------------------------------------------------------------------
pub fn picked(ui: &StudioWindow, s: &mut State, key: &str) -> bool {
    let c = s.current;
    if let Some((what, value)) = key.strip_prefix("draft:").and_then(|k| k.split_once(':')) { tell(s, "draft_set", json!({ "key": what, "value": value })); }
    else if let Some(id) = key.strip_prefix("copy-voice:") { s.pages[c].copy.voice = id.into(); push_copy(ui, s); }
    else if let Some(l) = key.strip_prefix("words-language:") { (s.pages[c].words.language, s.pages[c].words.voice) = (l.into(), String::new()); push_words(ui, s); }
    else if let Some(id) = key.strip_prefix("words-voice:") { s.pages[c].words.voice = id.into(); push_words(ui, s); }
    else { return false; }
    true
}

fn list(prefix: &str, all: impl Iterator<Item = (String, String)>, now: &str) -> Vec<MenuItem> {
    all.map(|(id, name)| MenuItem { key: format!("{prefix}{id}").into(), text: name.into(), checked: id == now, ..Default::default() }).collect()
}
fn pairs(v: &Value) -> impl Iterator<Item = (String, String)> + '_ { v.as_array().into_iter().flatten().map(|x| (text(&x[0]).to_string(), text(&x[1]).to_string())) }

pub fn connect(ui: &StudioWindow) {
    macro_rules! on {
        ($g:expr, $name:ident, |$ui:ident, $s:ident $(, $a:ident)*| $body:block) => {{
            let w = ui.as_weak();
            $g.$name(move |$($a),*| with(|$s| { let $ui = &w.unwrap(); $body }));
        }};
    }
    let g = ui.global::<Draft>();
    on!(g, on_menu, |ui, s, what, x, y| {
        let v = &s.pages[s.current].draft;
        let all = &v[match what.as_str() { "content" => "kinds", "platform" => "platforms", _ => "lengths" }];
        let items = list(&format!("draft:{what}:"), strings(all).into_iter().map(|t| (t.to_string(), t.to_string())), text(&v[what.as_str()]));
        board::show_menu(ui, items, x, y, 240.0);
    });
    on!(g, on_pick, |_ui, s, what, n| {
        let v = &s.pages[s.current].draft;
        let value = match what.as_str() { "age" => v["ages"][n as usize].clone(), "aspect" => ["9:16", "16:9"][n.clamp(0, 1) as usize].into(), _ => ["Smart writer", "Quick split"][n.clamp(0, 1) as usize].into() };
        tell(s, "draft_set", json!({ "key": what.as_str(), "value": value }));
    });
    on!(g, on_act, |ui, s, what| {
        let c = s.current;
        match what.as_str() {
            "script" => { s.pages[c].draft["view"] = "script".into(); tell(s, "draft_view", json!({ "view": "script" })); s.history[c].push("script".into()); arrived(ui, s); }
            what => { tell(s, &format!("draft_{what}"), json!({})); }   // write, stop, longer, use
        }
    });
    on!(g, on_put_back, |_ui, s, n| { tell(s, "draft_back", json!({ "index": n })); });

    let g = ui.global::<Made>();
    on!(g, on_pick, |ui, s, n| { hush(ui); let c = s.current; (s.pages[c].made.at, s.pages[c].made.trouble) = (n.max(0) as usize, String::new()); push_made(ui, s); });
    on!(g, on_edited, |_ui, s, t| { let c = s.current; s.pages[c].made.wish = t.to_string(); });
    on!(g, on_copy, |ui, s, name| {
        let words = ui.global::<Made>().get_post().iter().find(|p| p.name == name).map(|p| p.text).unwrap_or_default();
        ui.invoke_copy_text(words);
        let c = s.current;
        s.pages[c].made.copied = name.to_string();
        push_made(ui, s);
    });
    on!(g, on_act, |ui, s, what| {
        let c = s.current;
        let p = &s.pages[c].made;
        let (path, project) = (text(&p.v["videos"][p.at]["path"]).to_string(), p.project.clone());
        match what.as_str() {
            "play" => {
                let g = ui.global::<Made>();
                if g.get_state() != "" { hush(ui); return; }
                g.set_state("loading".into());
                s.pages[c].made.trouble.clear();
                push_made(ui, s);
                tell(s, "made_sound", json!({ "path": path }));
            }
            "player" => { hush(ui); tell(s, "play_file", json!({ "path": path })); }
            "folder" => show_file(&path),
            "thumb" => { tell(s, "made_thumb", json!({ "path": path })); }
            "board" => board::show_project(ui, s, &project),
            "translate" => of_video(ui, s, "translate", &project),
            "change" => {   // the Storyboard rewrites it and shows what changed
                let wish = s.pages[c].made.wish.trim().to_string();
                if wish.is_empty() { return; }
                s.pages[c].made.wish.clear();
                board::show_project(ui, s, &project);
                board::wish(ui, s, &wish);
            }
            "key" => go(ui, s, "welcome"),
            _ => { s.pages[c].made.v["tip"] = false.into(); push_made(ui, s); tell(s, "made_no_tip", json!({})); }
        }
    });

    let g = ui.global::<Copy>();
    on!(g, on_pick_shape, |ui, s, n| { let c = s.current; s.pages[c].copy.wide = n == 1; push_copy(ui, s); });
    on!(g, on_voice_menu, |ui, s, x, y| {
        let p = &s.pages[s.current].copy;
        board::show_menu(ui, list("copy-voice:", pairs(&p.v["voices"]), &p.voice), x, y, 300.0);
    });
    on!(g, on_make, |ui, s, make| {
        let c = s.current;
        let p = &mut s.pages[c].copy;
        if p.asked { return; }   // pressed twice: one copy
        p.asked = true;
        p.failed.clear();
        let msg = json!({ "project": p.project, "wide": p.wide, "voice": p.voice, "make": make });
        push_copy(ui, s);
        tell(s, "copy_make", msg);
    });

    let g = ui.global::<Words>();
    on!(g, on_language_menu, |ui, s, x, y| {
        let p = &s.pages[s.current].words;
        let all = p.v["languages"].as_array().into_iter().flatten().map(|l| (text(&l[0]).to_string(), text(&l[0]).to_string()));
        board::show_menu(ui, list("words-language:", all, &p.language), x, y, 220.0);
    });
    on!(g, on_voice_menu, |ui, s, x, y| {
        let p = &s.pages[s.current].words;
        let l = language(p);
        let auto = std::iter::once((String::new(), format!("Auto ({})", text(&l[1]))));
        board::show_menu(ui, list("words-voice:", auto.chain(pairs(&l[2])), &p.voice), x, y, 300.0);
    });
    on!(g, on_go, |ui, s| {
        let c = s.current;
        let p = &mut s.pages[c].words;
        p.said = Value::Null;
        let msg = json!({ "project": p.project, "language": p.language, "voice": p.voice });
        push_words(ui, s);
        tell(s, "translate", msg);
    });
    on!(g, on_stop, |_ui, s| { tell(s, "translate_stop", json!({})); });
    on!(g, on_set_up, |ui, s| { go(ui, s, "settings:writer"); });
}

"""My videos and the Dashboard behind the Rust app (5.8). Reading many projects and folders has its own
threads; what changes a project goes through storyboard's worker, so an open Storyboard is never overtaken."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import storyboard as sb

_pool = ThreadPoolExecutor(2, thread_name_prefix="card")
_asked = 0        # the newest list asked for: older answers are dropped


def _thread(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 - shown in the engine log, the page keeps what it has
            import traceback
            traceback.print_exc()
    threading.Thread(target=run, daemon=True).start()


# --- the cards -------------------------------------------------------------------------------------
def _sources(project):
    """What the card's picture is made from: the video's own thumbnail, else the project's small one."""
    from vidgen import projects

    out = [os.path.splitext(v)[0] + ".thumbnail.jpg" for v in (project.get("videos") or [])[:1]]
    return [p for p in out + [os.path.join(projects.folder(project["id"]), projects.THUMB)] if os.path.isfile(p)]


def _card_file(project, source):
    import hashlib
    import gui.base as base

    name = hashlib.sha1(f"{source}|{os.path.getmtime(source)}".encode(), usedforsecurity=False).hexdigest()[:16]
    return os.path.join(base.THUMB_DIR, f"card_{project['id']}_{name}.jpg")


def _paint(msg, project, source, out):
    """The whole thumbnail on a soft, blurred copy of itself, so tall and wide videos fill the same card."""
    from PIL import Image, ImageFilter, ImageOps
    import gui.base as base

    try:
        with Image.open(source) as image:
            image.draft("RGB", (840, 1120))
            image = image.convert("RGB")
        size = (420, 560)
        back = ImageOps.fit(image, (42, 56)).filter(ImageFilter.GaussianBlur(3)).resize(size, Image.BICUBIC)
        back = Image.blend(back, Image.new("RGB", size, "#141415"), 0.35)
        front = ImageOps.contain(image, size, Image.LANCZOS)
        back.paste(front, ((size[0] - front.width) // 2, (size[1] - front.height) // 2))
        os.makedirs(base.THUMB_DIR, exist_ok=True)
        part = f"{out}.{threading.get_ident()}.part"
        back.save(part, "JPEG", quality=88)
        os.replace(part, out)
        sb.core.send(msg, type="video_pic", project=project["id"], picture=out)
    except Exception as exc:  # noqa: BLE001 - it keeps its icon
        print("card picture:", project["id"], repr(exc))


def when(project):
    """The day it was last changed and, when it is made, how long it is."""
    at = time.localtime(project.get("updated") or 0)
    text = time.strftime("%d %b" if at.tm_year == time.localtime().tm_year else "%d %b %Y", at)
    length = int(round(project.get("length") or 0))
    there = any(os.path.isfile(v) for v in project.get("videos") or [])
    return text + (f"  ·  {length // 60}:{length % 60:02d}" if there and length else "")


def card(msg, project):
    """One video as the app shows it; its picture follows when it isn't made yet."""
    settings, videos = project.get("settings") or {}, project.get("videos") or []
    there = [v for v in videos if os.path.isfile(v)]
    info = when(project)
    if videos and not there:
        info += "  ·  video file not found"
    picture, source = "", next(iter(_sources(project)), None)
    if source:
        out = _card_file(project, source)
        if os.path.isfile(out):
            picture = out
        else:
            _pool.submit(_paint, msg, project, source, out)
    lines = [line.split(":", 1)[1].strip() for line in (project.get("script") or "").splitlines()
             if line.strip().lower().startswith("voice:")]
    words = " ".join(lines) or " ".join((project.get("script") or "").split())
    return {"id": project["id"], "title": project.get("title") or "Untitled video", "info": info,
            "draft": not videos, "missing": bool(videos and not there), "video": there[0] if there else "",
            "words": words if len(words) <= 260 else words[:260].rsplit(" ", 1)[0].rstrip(",.;:") + "...", "picture": picture, "shape": settings.get("aspect", "9:16"),
            "took": project.get("took") or 0}


def videos(msg):
    """Every video, or the ones a search finds: {query}. The newest question wins."""
    global _asked
    _asked += 1
    _thread(_videos, msg, _asked)


def _videos(msg, number):
    from vidgen import projects

    every = projects.all_projects()
    found = [p for p in every if projects.matches(p, msg.get("query") or "")]
    if number != _asked:
        return
    sb.core.send(msg, type="videos", total=len(every), items=[card(msg, p) for p in found], query=msg.get("query") or "")


# --- one video ---------------------------------------------------------------------------------------
def _file_of(pid):
    from vidgen import projects

    data = projects.load(pid) or {}
    return next((v for v in data.get("videos") or [] if os.path.isfile(v)), "")


def play(msg):
    """In the PC's own video player."""
    path = _file_of(msg.get("project") or "")
    if path:
        os.startfile(path)


def show(msg):
    import subprocess

    path = _file_of(msg.get("project") or "")
    if path:
        subprocess.Popen(["explorer", f"/select,{os.path.normpath(path)}"])


def rename(msg):
    """{project, title}. It keeps its place in the list, as in 5.7."""
    pid, title = msg.get("project") or "", " ".join((msg.get("title") or "").split())[:200]
    if title and sb.update_project(pid, lambda data: data.update(title=title), touch=False):
        for entry in sb.boards_.values():
            if entry["project"] == pid:
                entry["data"]["title"] = title
                sb.push({"tab": entry["tab"]}, entry, "made", fill=False)
    videos(msg)


def _being_made(pid):
    core = sb.core
    with core._heavy:
        return any(pid in (job.get("project"), job.get("_project")) and not job.get("_after") for job in core._jobs.values())


def delete(msg):
    """{project}: asked first; {project, sure}: gone from My videos. The video file is never touched."""
    from vidgen import projects

    pid = msg.get("project") or ""
    data = projects.load(pid)
    if data is None:
        videos(msg)
        return
    title = data.get("title") or "Untitled video"
    if _being_made(pid):
        sb.core.send(msg, type="ask", title="This video is being made", yes="OK", danger=False, cmd="", args={},
                     text="Stop it first, or wait until it is ready. Then it can be deleted.")
        return
    if not msg.get("sure"):
        sb.core.send(msg, type="ask", title="Delete this video?", yes="Delete", danger=True, cmd="video_delete",
                     args={"project": pid, "sure": True},
                     text=f"\"{title}\" is removed from My videos, with its saved AI pictures. "
                          + ("Your video file is kept." if data.get("videos") else "It has no finished video yet."))
        return
    for tab in [t for t, e in sb.boards_.items() if e["project"] == pid]:   # what is open can't save it back
        entry = sb.boards_.pop(tab)
        entry["dirty"] = False
        for timer in (entry["save_timer"], entry["look_timer"]):
            if timer:
                timer.cancel()
        sb.core.send({"id": msg.get("id"), "tab": tab}, type="board_gone", project=pid)
    with sb._save_lock:
        projects.delete(pid)
    videos(msg)


# --- the Dashboard -------------------------------------------------------------------------------------
def dash(msg):
    _thread(_dash, msg)


def _folder_size(folder):
    total = 0
    for where, _dirs, names in os.walk(folder):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(where, name))
            except OSError:
                pass
    return total


def amount(size):
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB"


def _dash(msg):
    import gui.base as base
    from vidgen import cache, imagegen, myvoice, projects, started, voices, writer

    every, now = projects.all_projects(), time.time()
    numbers = started.summary(every, now)
    voice = started.most_used(every, "voice")
    usual = numbers["usual"]
    sb.core.send(msg, type="dash", made=numbers["made"], tiles=[
        [str(numbers["made"]), "videos made"], [f"{started.minutes(every):.1f}", "minutes of video"],
        [str(numbers["week"]), "made this week"],
        [(f"{usual} s" if usual < 90 else f"{round(usual / 60)} min") if usual else "–", "usual make time"]],
        weeks=started.per_week(every, now),
        most=[["Voice", voices.persona(voice).short if voice else "–"], ["Shape", started.most_used(every, "aspect") or "–"],
              ["Style", started.most_used(every, "style") or "–"],
              ["Captions", started.most_used(every, "caption_style") or "–"]],
        recent=[card(msg, p) for p in every[:6]])
    saved = base.load_settings()
    setup = [["Footage key", bool(saved.get("api_key") or saved.get("pixabay_key")), "Add key", "settings:footage"],
             ["Smart writer", writer.installed(), "Set up", "settings:writer"],
             ["AI pictures", imagegen.installed(), "Get them", "settings:images"]]
    if not myvoice.available():
        setup.append(["My voice", myvoice.installed(), "Make it", "myvoice"])
    sizes = [["Kept clips and voices", cache.size(base.CACHE_ROOT)], ["AI pictures and scripts", _folder_size(projects.ROOT)],
             ["Recordings", _folder_size(base.RECORDINGS_DIR)]]
    total = sum(size for _name, size in sizes)
    sb.core.send(msg, type="dash_more", setup=setup, used=amount(total) + " used" if total else "Nothing kept yet",
                 sizes=[[name, amount(size), size / total if total else 0] for name, size in sizes])


def clear(msg):
    """Clear kept clips and voices, from the Dashboard."""
    import prefs

    text = prefs.clear_kept()
    sb.core.send(msg, type="dash_told", text=text)
    _dash_after(msg)


def _dash_after(msg):
    _thread(_dash, msg)


sb.COMMANDS.update(videos=videos, video_play=play, video_show=show, video_rename=rename, video_delete=delete,
                   dash=dash, dash_clear=clear)

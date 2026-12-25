"""The Thumbnails page behind the Rust app (5.8): every video's thumbnail and the free ones. Editing one
happens in thumbs.py (a video's in its Storyboard, a free one on this page)."""
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor

import library
import storyboard as sb

_pool = ThreadPoolExecutor(2, thread_name_prefix="gallery")
_asked = 0


def of_video(project):
    """(picture, edited) of a video's thumbnail now: the editor's, else the made video's, else its first
    picture; "" when there is none yet (5.7's _video_thumb)."""
    from vidgen import projects, thumbedit

    folder = projects.folder(project["id"])
    edited = thumbedit.edited(folder, _tall(project))
    if edited:
        return edited, True
    places = [os.path.splitext(v)[0] + ".thumbnail.jpg" for v in project.get("videos") or []] + [os.path.join(folder, projects.THUMB)]
    return next((p for p in places if os.path.isfile(p)), ""), False


def _tall(project):
    return (project.get("settings") or {}).get("aspect", "9:16") == "9:16"


def free():
    """(folder's name, layers, size) of every free thumbnail, the newest first."""
    from vidgen import thumbedit
    import gui.base as base

    found = []
    try:
        names = os.listdir(base.FREE_THUMBS_DIR)
    except OSError:
        return []
    for name in names:
        folder = os.path.join(base.FREE_THUMBS_DIR, name)
        loaded = thumbedit.load(folder)
        if loaded:
            found.append((os.path.getmtime(os.path.join(folder, thumbedit.EDIT_FILE)), name, *loaded))
    return [x[1:] for x in sorted(found, key=lambda x: x[0], reverse=True)]


def _card_picture(msg, key, source):
    """The card's copy of a thumbnail when it is there already; else it is made and sent after."""
    import hashlib
    import gui.base as base

    if not source:
        return ""
    try:
        name = hashlib.sha1(f"{source}|{os.path.getmtime(source)}".encode(), usedforsecurity=False).hexdigest()[:16]
    except OSError:
        return ""
    out = os.path.join(base.THUMB_DIR, f"gallery_{name}.jpg")
    if os.path.isfile(out):
        return out
    _pool.submit(_shrink, msg, key, source, out)
    return ""


def _shrink(msg, key, source, out):
    import threading
    from PIL import Image

    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with Image.open(source) as image:
            image = image.convert("RGB")
        image.thumbnail((640, 640), Image.LANCZOS)
        part = f"{out}.{threading.get_ident()}.part"
        image.save(part, "JPEG", quality=88)
        os.replace(part, out)
        sb.core.send(msg, type="gallery_pic", key=key, picture=out)
    except Exception as exc:  # noqa: BLE001 - it keeps its icon
        print("thumbnail card:", key, repr(exc))


def show(msg):
    """Every thumbnail, or the ones a search finds: {query}. The newest question wins."""
    import thumbs

    global _asked
    _asked += 1
    thumbs.flush_all()   # what was changed a moment ago is in the list
    library._thread(_show, msg, _asked)


def _show(msg, number):
    from vidgen import projects, thumbedit

    query = msg.get("query") or ""
    every = projects.all_projects()
    wide, tall = [], []
    for name, layers, size in free():
        words = next((thumbedit.label(x) for x in layers if x["kind"] == "text"), "Free thumbnail")
        if query.strip() and query.strip().lower() not in words.lower():
            continue
        picture = os.path.join(_free_folder(name), thumbedit.PICTURE_FILE)
        (tall if size[1] > size[0] else wide).append(
            {"key": "free/" + name, "title": words, "info": f"{size[0]} x {size[1]}", "tag": "Free", "has": os.path.isfile(picture),
             "picture": _card_picture(msg, "free/" + name, picture if os.path.isfile(picture) else "")})
    for project in every:
        if not projects.matches(project, query):
            continue
        source, edited = of_video(project)
        (tall if _tall(project) else wide).append(
            {"key": project["id"], "title": project.get("title") or "Untitled video", "info": library.when(project),
             "tag": "Edited" if edited else "Automatic", "has": bool(source), "picture": _card_picture(msg, project["id"], source)})
    if number == _asked:
        sb.core.send(msg, type="gallery", wide=wide, tall=tall, query=query, total=len(every) + len(free()))


def _free_folder(name):
    import gui.base as base

    return os.path.join(base.FREE_THUMBS_DIR, os.path.basename(name))


def delete(msg):
    """A free thumbnail {key}: asked first, gone with {sure}."""
    import thumbs

    kind, _, name = (msg.get("key") or "").partition("/")
    if kind != "free" or name not in [x[0] for x in free()]:   # only a folder the page itself lists, never another path
        return
    if not msg.get("sure"):
        sb.core.send(msg, type="ask", title="Delete this thumbnail?", yes="Delete", danger=True, cmd="gallery_delete",
                     text="It is removed from the Thumbnails page. Pictures you saved from it stay.",
                     args={"key": msg["key"], "sure": True, "query": msg.get("query") or ""})
        return
    for tab, entry in list(thumbs._desks.items()):
        if os.path.basename(entry["folder"]) == name:   # open in a tab: let go without saving
            entry["thumb"]["dirty"] = False
            thumbs.close_desk(tab)
            sb.core.send({"tab": tab}, type="thumb_gone", folder=name)
    shutil.rmtree(_free_folder(name), ignore_errors=True)
    show(msg)


def save(msg):
    """A copy of a thumbnail where the user wants it: {key, folder, name, jpg}."""
    from vidgen import projects, thumbedit
    import thumbs

    thumbs.flush_all()
    key = msg.get("key") or ""
    if key.startswith("free/"):
        source = os.path.join(_free_folder(key[5:]), thumbedit.PICTURE_FILE)
    else:
        data = projects.load(key)
        source = of_video(dict(data, id=key))[0] if data else ""
    text, good = keep_as(source, msg)
    sb.core.send(msg, type="gallery_told", text=text, tone="good" if good else "bad")


def keep_as(source, msg):
    """``source`` saved at {folder, name, jpg}, never over another file. (what happened, whether it worked)"""
    from vidgen import paths, thumbedit

    if not source or not os.path.isfile(source):
        return "This video has no picture yet: make the video or edit its thumbnail first.", False
    name = re.sub(r'[\\/:*?"<>|]+', " ", str(msg.get("name") or "")).strip(" .")[:80] or "picture"
    ending = ".jpg" if msg.get("jpg") else ".png"
    if os.path.splitext(name)[1].lower() in (".png", ".jpg", ".jpeg"):
        name, ending = os.path.splitext(name)
    try:
        dest, moved = paths.usable_output(os.path.join(msg.get("folder") or "", name + ending), paths.safe_folders())
        dest = paths.next_free_path(dest)
        thumbedit.export(source, dest)
    except (OSError, paths.SaveError) as exc:
        return f"Couldn't save the picture: {exc}", False
    return ("That folder is protected, so it was saved to " if moved else "Saved to ") + dest, True


sb.COMMANDS.update(gallery=show, gallery_delete=delete, gallery_save=save)

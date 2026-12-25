"""Questions in the middle of a job (5.8): its own tab shows them, never another one, and the job waits for the
answer. A slow PC is asked before a long wait for AI pictures; clips that may not fit are asked about once."""
import os
import threading

import storyboard as sb

_waiting = {}      # job id -> {"done": Event, "value"} while its question is open
_fine = set()      # scripts whose long wait was agreed to: not asked again


def ask(msg, stop, **what):
    """Show ``what`` in the job's tab and wait. The answer, or None: stopped, or the video is cancelled."""
    if stop.is_set():
        return None
    got = _waiting[msg["id"]] = {"done": threading.Event(), "value": None}
    sb.core.send(msg, type="need", **what)
    try:
        while not got["done"].wait(0.2):
            if stop.is_set():
                return None
        return got["value"]
    finally:
        _waiting.pop(msg["id"], None)
        sb.core.send(msg, type="needed")


def answer(msg):
    """{job, value}: from the app. An answer that comes after the job was stopped is nobody's."""
    got = _waiting.get(msg.get("job"))
    if got:
        got["value"] = msg.get("value")
        got["done"].set()


# --- a slow PC (5.7's "This will take a while") -------------------------------------------------------------
def seconds_each(st, speed=None):
    from vidgen import imagegen

    fast = sb.learnt.get("fast") or st.get("ai_fast_seconds") or (270.0 if sb.ai_slow(st) else 8.0)
    return fast * imagegen.cost(speed or sb.ai_speed(st))


def minutes(seconds):
    return f"about {max(1, round(seconds / 60))} min"


def slow(msg, stop, st, scenes, ready=()):
    """Before a long wait for AI pictures: how long, and quicker ways. What to change for this video only
    ({} = as it is), or None when it is not made after all."""
    from vidgen import imagegen
    import gui.base as base

    if not imagegen.installed() or not sb.ai_slow(st):
        return {}
    keyless = not (st.get("api_key") or st.get("pixabay_key"))
    count = sum(1 for i, s in enumerate(scenes) if i not in ready and (s.is_ai or (keyless and not s.is_local)))
    each = seconds_each(st)
    text = "\n".join(f"{s.visual}|{s.voice}" for s in scenes)
    if not count or each * count < 180 or text in _fine:
        return {}
    few = base.SLOW_AI_SCENES
    options = [["all", f"Make all {count}", minutes(each * count)]]
    if count > few:
        options.append(["reuse", f"Make {few} and use them again for the other scenes", minutes(each * few)])
    if sb.ai_speed(st) != imagegen.FAST:
        options.append(["fast", "Use the Fast size", minutes(seconds_each(st, imagegen.FAST) * count)])
    measured = "measured on this PC" if sb.learnt.get("fast") or st.get("ai_fast_seconds") else "a guess until the first one"
    picked = ask(msg, stop, kind="slow", title=f"{count} AI pictures: {minutes(each * count)}",
                 text=f"This PC makes an AI picture in {minutes(each)} ({measured}). The rest of the video takes a few minutes more. "
                      "Closing other busy programs, like a game or many browser tabs, helps.", options=options)
    if picked not in [o[0] for o in options]:
        return None
    _fine.add(text)
    return {"all": {}, "reuse": {"ai_reuse": few}, "fast": {"ai_images_speed": imagegen.FAST}}[picked]


# --- clips that may not fit (vidgen.clipcheck) ----------------------------------------------------------------
def clips(msg, stop, items):
    """For the render: {scene: "use" | "next"}, or None when the video is cancelled."""
    rows = [{"scene": item["index"] + 1, "visual": item["visual"], "voice": item.get("voice") or "",
             "still": item["still"] if item.get("still") and os.path.isfile(item["still"]) else ""} for item in items]
    picked = ask(msg, stop, kind="clips", title="These clips may not show what the scene says",
                 text="Pick what each scene uses, then the video is made.", rows=rows)
    if not isinstance(picked, list) or len(picked) != len(items):
        return None
    return {item["index"]: "next" if nxt else "use" for item, nxt in zip(items, picked)}


sb.COMMANDS.update(answer=answer)

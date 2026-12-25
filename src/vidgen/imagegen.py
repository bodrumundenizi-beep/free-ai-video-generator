"""AI pictures, on this PC, for the scenes stock footage has nothing for.

Optional: nothing here is installed with the app. The "AI images" tab downloads
three files once - the picture model (Z-Image Turbo), its decoder, and
stable-diffusion.cpp, the program that runs them - and the model reads the
prompt with the Smart writer's Qwen file, which the app already has.

A scene asks for a picture with ``Visual: ai: <description>``. make() runs the
program once per picture, as a separate process that is stopped the moment the
user cancels, and the renderer treats the result like any still image.

It wants a graphics card: about 20 seconds a picture on an RTX 4060, minutes
without one. If the card cannot make the picture (issue #4: an Intel laptop
chip with 16 GB) it is tried again on the processor, smaller. Every ordinary
failure raises ImageError with a sentence for the user and the program's own
words in ``detail``, so the renderer can fall back to stock footage, say why,
and leave something in the Log to diagnose it by.

Pure of Tk. The download and the program can both be replaced in tests.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import random
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass

from . import igpu, writer
from .cutout import flatten   # a see-through photo goes on white, not on what is hidden
from .footage import Stopped
from .writer import Model

__all__ = ["CPU", "FILES", "GPU", "LOOKS", "ImageError", "Made", "Stopped", "download",
           "installed", "make", "ready", "redraw", "remove", "size_for"]


class ImageError(Exception):
    """An AI picture could not be made. The message is for the user.

    ``detail`` is what the program itself said, scrubbed, for the Log and a bug report.
    """

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


@dataclass(frozen=True)
class Made:
    """How a picture was made, for the Log and for remembering what works on this PC."""
    seconds: float
    backend: str  # GPU or CPU
    size: tuple[int, int]


# Chosen on 2026-10-10: the best pictures of the open models that fit an 8 GB card,
# free for any use, and it shares the Smart writer's text model.
MODEL = Model(
    name="Z-Image Turbo",
    file="z_image_turbo-Q4_K.gguf",
    url="https://huggingface.co/leejet/Z-Image-Turbo-GGUF/resolve/main/z_image_turbo-Q4_K.gguf",
    size=3_864_250_304,
    sha256="14b375ab4f226bc5378f68f37e899ef3c2242b8541e61e2bc1aff40976086fbd",
    licence="Apache 2.0",
)
DECODER = Model(
    name="Z-Image decoder",
    file="z_image_ae.safetensors",
    url="https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/"
        "ae.safetensors",
    size=335_304_388,
    sha256="afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38",
    licence="Apache 2.0",
)
# The Vulkan build: one program for NVIDIA, AMD and Intel cards, and it still runs
# (slowly) with none. To move to a newer one, change all four values together and
# make a picture before releasing.
PROGRAM = Model(
    name="stable-diffusion.cpp",
    file="sd-master-05845fd-bin-win-vulkan-x64.zip",
    url="https://github.com/leejet/stable-diffusion.cpp/releases/download/"
        "master-954-05845fd/sd-master-05845fd-bin-win-vulkan-x64.zip",
    size=30_120_425,
    sha256="9333f82ad437c445b51053dec4ffa548a9c94d8001dc26dd7416de7b98f49de1",
    licence="MIT",
)
FILES = (PROGRAM, DECODER, MODEL)  # smallest first
SIZE = sum(m.size for m in FILES)

EXE = "sd-cli.exe"
GPU, CPU = "gpu", "cpu"  # the graphics card (whichever the program picks), or the processor
STEPS = 8  # what this model is distilled for
# Speed settings: the picture's size (portrait; turned for 16:9) and steps. The app enlarges
# the picture to the video's size once, carefully, before the zoom (motion.load_image).
FAST, BALANCED, BEST = "Fast", "Balanced", "Best"
SPEEDS = {FAST: ((384, 672), 4), BALANCED: ((480, 848), 6), BEST: ((576, 1024), 8)}
# Time per picture relative to Fast, measured 2026-10-14 on an RTX 4060 (7.8, 12.5, 24.3 s);
# on the processor Balanced was 2.3 times Fast (288 against 127 s), but it never runs there.
SPEED_COST = {FAST: 1.0, BALANCED: 1.6, BEST: 3.1}
# Free memory needed, measured on 2026-10-13 with the weights kept on disk: the program's
# peak was 3.1 GB at full size on a graphics card and 4.2 GB small on the processor. On a
# laptop chip the "graphics memory" is ordinary RAM too, hence the room above the 3.1.
FULL_MEMORY = 5_000_000_000  # at or above this: the full size
SMALL_MEMORY = 3_500_000_000  # down to this: a smaller picture; below it, none
CPU_MEMORY = 4_500_000_000
TIMEOUT = 900.0  # seconds for one picture before the PC is judged too slow
BENCH_SIZE, BENCH_STEPS = (256, 448), 2   # "Test speed": tiny, but every part of a real run
DETAIL_LINES = 15  # of the program's output kept when it fails
MAX_PROMPT = 400  # characters; the model's text limit is far above what a scene needs
SIZES = {"9:16": (576, 1024), "16:9": (1024, 576)}
# One look for a whole video, so its pictures match each other.
LOOKS = {
    "Realistic photo": "realistic photo, natural light, sharp focus",
    "3D render": "3D render, soft studio lighting, clean and colourful",
    "Illustration": "flat digital illustration, bold colours, clean lines",
    # Story looks (5.5), tuned 2026-11-15 on a person, a crowd, a place and a face.
    "Anime film": "2D anime film still, cel shaded, clean line art, soft painted background, "
                  "warm cinematic light",
    "Dark comic": "dark graphic novel comic art, bold black ink outlines, cel shading, "
                  "dramatic lighting, high contrast",
    "Painted history": "oil painting on canvas, visible brush strokes, painterly, dramatic "
                       "chiaroscuro light, classical painting, rich warm colours",
    "TV cartoon": "2D adult animated sitcom style, adult proportions, flat colours, thick black "
                  "outlines, detailed backgrounds, hand-drawn cartoon",
}
STORY_LOOKS = ("Anime film", "Dark comic", "Painted history", "TV cartoon")
DEFAULT_LOOK = "Realistic photo"
# Changing a photo with words (redraw): how much of it is drawn again. The amount works in
# steps of 1/steps, so a change takes half as many steps again: at 8, 0.7 to 0.85 all came out
# alike and 0.95 drew a new picture. Tested 2026-11-04 at 12 on a cake made chocolate: 0.6
# tints it, 0.67 changes most of it, 0.75 all of it, each keeping the photo's layout.
LITTLE, SOME, A_LOT = "Little", "Some", "A lot"
AMOUNTS = {LITTLE: 0.6, SOME: 0.67, A_LOT: 0.75}


# --- the files ---------------------------------------------------------------------

def program_dir() -> str:
    """Beside the models, outside the install folder, so an app update keeps it."""
    return os.path.join(os.path.dirname(writer.models_dir()), "sd")


SHARPENER = "realesrgan-ncnn-vulkan.exe"   # bundled, see packaging/fetch_esrgan.py
SHARP_MODEL = "realesr-animevideov3"
SHARP_LONG = 2560   # long side kept of the 4x picture: a 1080p frame plus room for the zoom
# The drawn-art model made skin waxy on photos (2026-11-21); every other look came out cleaner.
NOT_SHARPENED = ("Realistic photo",)
# How much of the sharpened picture is kept per speed (Deniz, 2026-11-22): Fast is drawn small
# and needs it; Balanced gets half, mixed with the plain picture; Best is big enough without.
SHARP_STRENGTH = {"Fast": 1.0, "Balanced": 0.5, "Best": 0.0}


def sharpen(path: str, look: str, strength: float = 1.0, run=subprocess.run) -> bool:
    """``path`` drawn again 4 times bigger with clean lines (Real-ESRGAN), in place. The
    pictures are drawn small (384x672 on Fast) and looked blurry stretched to 1080p. Below
    ``strength`` 1 it is mixed with the plain picture enlarged. False, with the picture
    untouched, when it is not done: a photo look, the program missing, or no graphics it can
    run on."""
    exe = writer.bundled("realesrgan", SHARPENER)
    if look in NOT_SHARPENED or exe is None:
        return False
    from PIL import Image

    big = path + ".x4.png"
    try:
        run([exe, "-i", path, "-o", big, "-n", SHARP_MODEL, "-s", "4"], cwd=os.path.dirname(exe),
            capture_output=True, timeout=120, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with Image.open(big) as image:
            image.load()
            scale = SHARP_LONG / max(image.size)
            if scale < 1:
                image = image.resize((round(image.width * scale), round(image.height * scale)),
                                     Image.LANCZOS)
            if strength < 1:
                with Image.open(path) as plain:
                    plain = plain.convert("RGB").resize(image.size, Image.LANCZOS)
                image = Image.blend(plain, image.convert("RGB"), strength)
            image.save(path)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        try:
            os.remove(big)
        except OSError:
            pass


def program_path() -> str | None:
    """The unpacked program, if it is the pinned one."""
    exe, stamp = os.path.join(program_dir(), EXE), os.path.join(program_dir(), ".version")
    try:
        with open(stamp, encoding="utf-8") as fh:
            pinned = fh.read().strip() == PROGRAM.sha256
    except OSError:
        return None
    return exe if pinned and os.path.isfile(exe) else None


def installed() -> bool:
    return program_path() is not None and writer.installed(DECODER) and writer.installed(MODEL)


def _unpack() -> None:
    """Unzip the (already checked) program. Names only: no path in the zip is trusted."""
    target = program_dir()
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    with zipfile.ZipFile(writer.model_path(PROGRAM)) as archive:
        for member in archive.infolist():
            name = os.path.basename(member.filename)
            if member.is_dir() or not name:
                continue
            with archive.open(member) as source, open(os.path.join(target, name), "wb") as out:
                shutil.copyfileobj(source, out)
    if not os.path.isfile(os.path.join(target, EXE)):
        raise ImageError("The AI pictures download did not contain its program.")
    with open(os.path.join(target, ".version"), "w", encoding="utf-8") as fh:
        fh.write(PROGRAM.sha256)


def needed_files() -> tuple[Model, ...]:
    """What download() will fetch: the three files, and Qwen3 4B (their text part) if it is
    missing. The new Smart writer (Qwen3-VL) can't stand in for it: its pictures came out glitchy."""
    return FILES + (() if writer.installed(writer.MODEL) else (writer.MODEL,))


def download(progress=None, should_stop=None, session=None) -> None:
    """Fetch everything AI images need (resumable, checked). ``progress(done, total)``."""
    files = needed_files()
    total, before = sum(m.size for m in files), 0
    for model in files:
        def report(done, _total, base=before):
            if progress is not None:
                progress(base + done, total)
        try:
            writer.download(report, should_stop, session, model)
        except writer.WriterError as exc:
            raise ImageError(str(exc).replace("The Smart writer", "AI pictures")) from exc
        before += model.size
    if program_path() is None:
        try:
            _unpack()
        except (OSError, zipfile.BadZipFile) as exc:
            raise ImageError(f"AI pictures could not be unpacked: {exc}") from exc


def remove() -> None:
    """Delete the three files and the unpacked program. The Smart writer's file stays."""
    for model in FILES:
        writer.remove(model)
    shutil.rmtree(program_dir(), ignore_errors=True)


def ready(memory=writer.free_memory) -> tuple[bool, str]:
    """(whether a picture can be made now, and if not, why - in words for the user)."""
    if not installed():
        return False, "AI pictures are not downloaded yet. Open Settings > AI pictures to get them."
    if not writer.installed(writer.MODEL):
        return False, ("AI pictures need the Smart writer's file, which is missing. "
                       "Download it in Settings.")
    free = memory()
    if free is not None and free < SMALL_MEMORY:
        return False, _too_little(SMALL_MEMORY)
    return True, ""


def _too_little(needed: int) -> str:
    return ("This PC doesn't have enough free memory for an AI picture right now "
            f"(it needs about {needed / 1e9:.1f} GB). Closing other programs may help.")


# --- making a picture ----------------------------------------------------------------

def size_for(aspect: str) -> tuple[int, int]:
    return SIZES.get(aspect, SIZES["9:16"])


HERO = "{hero}"   # where a scene's picture shows the video's main character
NO_HERO = "a person"


def picture_key(prompt, look, aspect, hero="", seed=0) -> str:
    """What a kept picture was made from. Videos from before 5.5 (no seed) keep their
    old keys, so their pictures are not drawn again."""
    key = f"{prompt}|{look}|{aspect}"
    return f"{key}|{' '.join((hero or '').split())}|{seed}" if seed else key


def new_seed() -> int:
    return random.randrange(1, 2**31)


def full_prompt(prompt: str, look: str = DEFAULT_LOOK, hero: str = "") -> str:
    """One line for the model: what to show, then the video's look.

    ``{hero}`` in the scene becomes the main character's description. The whole line stays
    within MAX_PROMPT: the scene's own words are cut from the end, never the character's, so
    the same person is drawn in every scene (the same words and the same seed, tested
    2026-11-15)."""
    hero = " ".join((hero or "").split()).rstrip(" ,.") or NO_HERO
    words = " ".join((prompt or "").split())
    look_words = LOOKS.get(look, LOOKS[DEFAULT_LOOK])
    # A story look is said first too: at the end of a long scene only, 2 of 11 Dark comic
    # pictures came out as photos; said first as well, all 11 kept it (2026-11-15).
    first = f"{look_words}: " if look in STORY_LOOKS else ""
    if HERO not in words:
        words = words[:MAX_PROMPT - len(first)].rstrip(" ,.")
        if not words:
            raise ImageError("The picture has no description.")
        return f"{first}{words}, {look_words}"
    parts = words.split(HERO)
    room = (MAX_PROMPT - len(first) - len(look_words) - 2
            - len(hero) * (len(parts) - 1))
    while sum(map(len, parts)) > max(room, 0):
        too_many = sum(map(len, parts)) - max(room, 0)
        last = max(i for i, part in enumerate(parts) if part)   # cut the scene from its end
        parts[last] = parts[last][:max(len(parts[last]) - too_many, 0)]
    words = hero.join(parts).strip().rstrip(" ,.")
    return f"{first}{words}, {look_words}"


def smaller(size) -> tuple[int, int]:
    """The reduced size for a PC short of memory: the same shape."""
    width, height = size
    return (384, 672) if height >= width else (672, 384)


def _shaped(portrait, size) -> tuple[int, int]:
    """``portrait`` (width, height) turned to the shape of ``size``."""
    width, height = portrait
    return (width, height) if size[1] >= size[0] else (height, width)


def fit(size, backend: str, free: int | None, speed: str = BEST) -> tuple[tuple[int, int], int]:
    """(size, steps) this PC can manage now on ``backend``; ImageError if it cannot.

    The speed setting and the free memory each allow a size; the smaller wins. The
    processor never goes above Fast: anything more takes many minutes a picture.
    """
    if backend == CPU:
        if free is not None and free < CPU_MEMORY:
            raise ImageError(_too_little(CPU_MEMORY))
        speed = FAST if SPEEDS.get(speed, SPEEDS[BEST])[0][0] > SPEEDS[FAST][0][0] else speed
    portrait, steps = SPEEDS.get(speed, SPEEDS[BEST])
    wanted = _shaped(portrait, size)
    if backend == CPU or free is None or free >= FULL_MEMORY:
        allowed = tuple(size)
    elif free >= SMALL_MEMORY:
        allowed = smaller(size)
    else:
        raise ImageError(_too_little(SMALL_MEMORY))
    return min(wanted, allowed, key=lambda s: s[0] * s[1]), steps


def cost(speed: str) -> float:
    """How long a picture at ``speed`` takes, relative to Fast (measured, see SPEEDS)."""
    return SPEED_COST.get(speed, 1.0)


def shaped_like(photo_size, size) -> tuple[int, int]:
    """About as many pixels as ``size``, in the shape of ``photo_size``, in steps of 16."""
    width, height = photo_size
    scale = ((size[0] * size[1]) / max(1, width * height)) ** 0.5
    return (max(256, round(width * scale / 16) * 16), max(256, round(height * scale / 16) * 16))


TINY_DECODER = "taef1.safetensors"   # bundled, see packaging/fetch_taef1.py


def tiny_decoder() -> list[str]:
    """TAEF1 finishes a picture 3x faster than the full decoder and looked the same on every
    look (2026-11-22). Not bundled (run from source without vendor/taef1): the full one."""
    path = writer.bundled("taef1", TINY_DECODER)
    return ["--taesd", path] if path else []


def command(exe: str, prompt: str, size, out_path: str, seed: int, backend: str = GPU,
            steps: int = STEPS, threads: int = 0, init: tuple[str, float] | None = None,
            mask: str | None = None) -> list[str]:
    """``init``: (a photo at ``size``, how much of it to draw again) for redraw; ``mask``: a
    black and white picture at ``size``, white where the photo may change."""
    width, height = size
    return [exe, "--diffusion-model", writer.model_path(MODEL),
            "--vae", writer.model_path(DECODER), "--llm", writer.model_path(writer.MODEL),
            "-p", prompt, "--cfg-scale", "1.0", "--steps", str(steps),
            "-W", str(width), "-H", str(height), "-s", str(seed),
            # Leaves the weights in their files and reads each model in when its turn comes:
            # a third of the memory of holding them all in RAM, at the same speed.
            "--params-backend", "disk", "--diffusion-fa", "-o", out_path,
            # With nothing said the program takes the first graphics card it finds.
            *(["--backend", "cpu"] if backend == CPU else []),
            *(["-t", str(threads)] if threads and backend == CPU else []),
            # A redrawn photo is also read in by the decoder: the full one, untested otherwise.
            *(["-i", init[0], "--strength", f"{init[1]:.2f}"] if init else tiny_decoder()),
            *(["--mask", mask] if mask and init else [])]


# --- the processor's cores ----------------------------------------------------------
# Laptop chips mix fast "performance" cores with slower "efficiency" ones. A picture is
# made in parallel steps that each wait for their slowest thread, so where the threads
# run matters. Windows says which core is which (its "efficiency class": higher is faster).

def parse_cores(buffer: bytes) -> list[tuple[int, int, bool]]:
    """(efficiency class, affinity mask, has two threads) for each core, from the bytes of
    GetLogicalProcessorInformationEx(RelationProcessorCore). Group 0 only: a PC with more
    than 64 logical processors keeps the program on its first 64."""
    import struct

    cores, at = [], 0
    while at + 48 <= len(buffer):
        relation, size = struct.unpack_from("<II", buffer, at)
        if size <= 0:
            break
        if relation == 0:   # RelationProcessorCore
            flags, efficiency = struct.unpack_from("<BB", buffer, at + 8)
            mask, group = struct.unpack_from("<QH", buffer, at + 32)
            if group == 0:
                cores.append((efficiency, mask, bool(flags & 1)))
        at += size
    return cores


def cpu_cores() -> list[tuple[int, int, bool]]:
    """This PC's cores (see parse_cores), or [] where Windows can't say."""
    try:
        kernel = ctypes.windll.kernel32
        length = ctypes.c_ulong(0)
        kernel.GetLogicalProcessorInformationEx(0, None, ctypes.byref(length))
        buffer = ctypes.create_string_buffer(length.value)
        if not kernel.GetLogicalProcessorInformationEx(0, buffer, ctypes.byref(length)):
            return []
        return parse_cores(buffer.raw[:length.value])
    except (AttributeError, OSError, ValueError):
        return []


def performance_mask(cores) -> int:
    """The logical processors of the fastest kind of core; 0 if all cores are one kind."""
    classes = {efficiency for efficiency, _mask, _smt in cores}
    if len(classes) < 2:
        return 0
    best = max(classes)
    mask = 0
    for efficiency, core_mask, _smt in cores:
        if efficiency == best:
            mask |= core_mask
    return mask


def thread_choices(cores) -> list[tuple[str, int, int]]:
    """(label, threads, affinity) worth timing on this PC: the program's own choice, the
    performance cores alone (on a mixed chip), and every logical processor."""
    logical = sum(2 if smt else 1 for _e, _m, smt in cores) or os.cpu_count() or 4
    choices = [("program's default", 0, 0)]
    fast = performance_mask(cores)
    if fast:
        choices.append(("performance cores only", bin(fast).count("1"), fast))
    choices.append((f"all {logical} threads", logical, 0))
    return choices


def benchmark(choices, folder: str, launch=None, should_stop=None, log=None):
    """Time one tiny picture on the processor for each (label, threads, affinity).

    Returns [(label, threads, affinity, seconds or None)]. Tiny, so the whole test takes a
    few minutes even on a slow laptop; the fastest choice is what "Auto" then uses.
    """
    say = log or (lambda _line: None)
    os.makedirs(folder, exist_ok=True)
    results = []
    for label, threads, affinity in choices:
        out = os.path.join(folder, f"speed_test_{threads}_{affinity}.png")
        args = command(program_path() or EXE, full_prompt("a red apple on a wooden table"),
                       BENCH_SIZE, out, 7, CPU, BENCH_STEPS, threads)
        start = launch or (lambda a, p, m=affinity: _launch(a, p, m))
        began = time.monotonic()
        code = _run(args, out + ".log", should_stop, start, began)
        took = time.monotonic() - began if code == 0 and os.path.isfile(out) else None
        say(f"⏱️ {label}: " + (f"{took:.0f} s" if took is not None else "failed"))
        results.append((label, threads, affinity, took))
    return results


def graphics(run=subprocess.run) -> str:
    """"dedicated", "integrated" or "none": the best graphics the picture program can use.

    It lists its devices and marks a chip that shares the PC's memory with "uma: 1".
    "" when the program could not be asked.
    """
    exe = program_path()
    if exe is None:
        return ""
    try:
        listed = run([exe, "--list-devices"], capture_output=True, timeout=60,
                     cwd=os.path.dirname(exe),
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    text = (listed.stdout or b"").decode("utf-8", "replace") + \
        (listed.stderr or b"").decode("utf-8", "replace")
    shared = re.findall(r"ggml_vulkan: \d+ = .*?\| uma: (\d)", text)
    if not shared:
        return "none"
    return "dedicated" if "0" in shared else "integrated"


def _launch(args, log_path, affinity: int = 0):
    """Start the program with no window of its own; what it says goes to ``log_path``."""
    if igpu.ON:   # the built-in graphics test version
        igpu.check_program(args[0], "AI pictures")
    with open(log_path, "wb") as log:
        process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, cwd=os.path.dirname(args[0]),
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if affinity:
        # Keep its threads on the chosen cores. If Windows refuses, it simply runs anywhere.
        ctypes.windll.kernel32.SetProcessAffinityMask(int(process._handle),
                                                      ctypes.c_size_t(affinity))
    return process


def _output(log_path) -> list[str]:
    """What the program printed, one entry per line; progress bars are dropped."""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return []
    lines = [line.strip() for line in text.replace("\r", "\n").split("\n")]
    return [line for line in lines if line and not line.startswith("|")]


def _scrub(text: str) -> str:
    """``text`` without this PC's user name: the program prints full paths. Whole words only
    (it used to turn "available" into "avai<user>le" for the user "Lab")."""
    from .diagnostics import scrub_user

    return scrub_user(text, os.path.basename(os.path.expanduser("~")))


def device_name(lines) -> str:
    """The graphics card the program picked, as it named it, or ""."""
    for line in lines:
        found = re.match(r"ggml_vulkan: 0 = (.+?) \|", line)
        if found:
            return found.group(1).strip()
    return ""


def _gigabytes(count) -> str:
    return "?" if count is None else f"{count / 1e9:.1f}"


def _file_sizes() -> str:
    def size(model):
        try:
            return f"{os.path.getsize(writer.model_path(model)) / 1e9:.2f} GB"
        except OSError:
            return "missing"

    return f"picture model {size(MODEL)}, decoder {size(DECODER)}, text model {size(writer.MODEL)}"


def damaged_files(should_stop=None) -> list[str]:
    """Names of model files whose contents no longer match their SHA-256. Slow: reads them all."""
    bad = []
    for model in (DECODER, MODEL, writer.MODEL):
        try:
            if writer._hash_file(writer.model_path(model), should_stop).hexdigest() != model.sha256:
                bad.append(model.name)
                writer.remove(model)
        except OSError:
            bad.append(model.name)
    return bad


def _run(args, log_path, should_stop, launch, began, timeout: float | None = None):
    """Run the program to its end. Returns its exit code; Stopped or ImageError otherwise."""
    try:
        process = launch(args, log_path)
    except OSError as exc:
        raise ImageError(f"The AI pictures program could not start ({exc}).") from exc
    try:
        while process.poll() is None:
            if should_stop is not None and should_stop():
                raise Stopped()
            if time.monotonic() - began > (timeout or TIMEOUT):
                raise ImageError("The AI picture took too long on this PC.")
            time.sleep(0.2)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    return process.returncode


# --- one picture program for a whole render ---------------------------------------------
# sd-cli loads the models from disk for every picture: 3 of a Fast picture's 6.35 s on an
# RTX 4060. sd-server stays running and, with only the text reader and decoder read from disk,
# keeps the drawing part (3.7 GB) loaded: 4.3 s a picture, pixel-identical (2026-11-22).
SERVER = "sd-server.exe"
KEEP_MEMORY = 16 * 2 ** 30   # more RAM than this keeps the drawing part loaded (Deniz's rule)
SERVER_START = 120.0         # seconds for the server to answer before it is given up
_serve = {"on": False, "server": None, "broken": False, "no_keep": False}
_serve_lock = threading.Lock()


class _Server:
    """sd-server.exe on a free local port, asked for one picture at a time."""

    def __init__(self, exe: str, keep: bool, say, launch=_launch):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.log = os.path.join(tempfile.gettempdir(), "AIVideoStudio-sd-server.log")
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        self.process = launch([
            exe, "--diffusion-model", writer.model_path(MODEL), "--vae", writer.model_path(DECODER),
            "--llm", writer.model_path(writer.MODEL), "--diffusion-fa",
            "--listen-ip", "127.0.0.1", "--listen-port", str(self.port),
            "--params-backend", "te=disk,vae=disk" if keep else "disk", *tiny_decoder()],
            self.log)
        began = time.monotonic()
        try:
            while True:
                if self.process.poll() is not None:
                    raise ImageError(f"it stopped at the start (exit code {self.process.returncode})")
                try:
                    self._open(self._url("/sdapi/v1/samplers"), timeout=2).close()
                    break
                except OSError:
                    if time.monotonic() - began > SERVER_START:
                        raise ImageError("it didn't answer") from None
                    time.sleep(0.2)
        except BaseException:
            self.close()
            raise
        device = device_name(_output(self.log))
        say(f"🎨 Picture server started ({'drawing part kept loaded' if keep else 'models read '
            'from disk each time'}){f' on {device}' if device else ''}")

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def draw(self, text, size, steps, seed, out_path, should_stop, began):
        body = json.dumps({"prompt": text, "steps": steps, "cfg_scale": 1.0, "width": size[0],
                           "height": size[1], "seed": seed}).encode()
        result = {}

        def ask():
            try:
                request = urllib.request.Request(self._url("/sdapi/v1/txt2img"), body,
                                                 {"Content-Type": "application/json"})
                with self._open(request, timeout=TIMEOUT) as answer:
                    result["png"] = base64.b64decode(json.load(answer)["images"][0])
            except Exception as exc:  # noqa: BLE001 - handed to the caller below
                result["error"] = exc

        asking = threading.Thread(target=ask, daemon=True)
        asking.start()
        while asking.is_alive():
            if should_stop is not None and should_stop():
                raise Stopped()
            if time.monotonic() - began > TIMEOUT:
                raise ImageError("The AI picture took too long on this PC.")
            asking.join(0.2)
        if "error" in result:
            raise result["error"]
        with open(out_path, "wb") as fh:
            fh.write(result["png"])

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()


def serve(on: bool = True):
    """On: pictures made from now share one picture server, started by the first of them.
    Off: it stops. A render turns it on for its pictures and off in a ``finally``."""
    if not on or not _serve["on"]:   # a new render starts fresh; turning it on again keeps it
        _serve["broken"] = _serve["no_keep"] = False
    _serve["on"] = on
    if not on:
        close_server()


def close_server():
    """Stop the picture server, e.g. before a moving picture needs the graphics memory."""
    with _serve_lock:
        server, _serve["server"] = _serve["server"], None
    if server is not None:
        server.close()


def _by_server(text, size, steps, seed, out_path, should_stop, began, say,
               launch=_launch) -> bool:
    """Make the picture through the picture server: True if it did. Any trouble: False, said
    once, and the rest of the render goes back to one program per picture."""
    if not _serve["on"] or _serve["broken"]:
        return False
    exe = program_path()
    exe = os.path.join(os.path.dirname(exe), SERVER) if exe else ""
    if not os.path.isfile(exe):
        _serve["broken"] = True
        return False
    keep = False
    try:
        with _serve_lock:
            if _serve["server"] is None:
                keep = (writer.total_memory() or 0) > KEEP_MEMORY and not _serve["no_keep"]
                _serve["server"] = _Server(exe, keep, say, launch)
                _serve["server"].keep = keep
            keep = getattr(_serve["server"], "keep", False)
            _serve["server"].draw(text, size, steps, seed, out_path, should_stop, began)
        return True
    except Stopped:
        close_server()
        raise
    except Exception as exc:  # noqa: BLE001 - the one-program way still works
        close_server()
        if keep:
            # Kept loaded, the drawing part needs ~6.5 GB of the card at the prompt; a browser
            # and a second screen left 150 MB (HTTP 500, 2026-11-23). Read from disk instead.
            _serve["no_keep"] = True
            say(f"🎨 The graphics card ran short of memory ({_scrub(str(exc))}); the picture "
                "server now reads the models from disk for each picture.")
            return False
        _serve["broken"] = True
        say(f"🎨 The picture server didn't work ({_scrub(str(exc))}); making pictures one at a "
            "time instead.")
        return False


def make(prompt: str, size, out_path: str, look: str = DEFAULT_LOOK, seed: int | None = None,
         should_stop=None, launch=_launch, check=ready, backend: str = "", log=None,
         memory=writer.free_memory, verify=damaged_files, speed: str = BEST,
         threads: tuple[int, int] = (0, 0), init: tuple[str, float] | None = None,
         mask: str | None = None, hero: str = "") -> Made:
    """Make one picture at ``out_path`` (a .png) and say how it was made.

    The graphics card is tried first, then the processor: a card can start
    cleanly and still fail part-way (issue #4). ``backend=CPU`` goes straight
    to the processor, for a PC where the card is known not to work. Short of
    memory, the picture is made smaller rather than not at all. ``log`` is
    told what is being tried and, on failure, what the program said.

    Raises Stopped when ``should_stop`` says so (the program is killed at
    once) and ImageError when no attempt produced a picture. ``init`` (a photo, how much
    to draw again): the picture is that photo changed, in its shape (see redraw). ``mask``
    (with ``init``): white where it may change, any size (see redraw).
    """
    say = log or (lambda _line: None)
    count, affinity = threads
    if affinity and launch is _launch:
        launch = lambda args, path: _launch(args, path, affinity)  # noqa: E731
    ok, why = check()
    if not ok:
        raise ImageError(why)
    text = full_prompt(prompt, look, hero)
    seed = new_seed() if not seed else seed
    log_path = out_path + ".log"
    failure, ran = None, False
    # GPU: the graphics card only (the user chose it); CPU: the processor only; "": the
    # card first, then the processor if the card fails.
    for attempt in {CPU: [CPU], GPU: [GPU]}.get(backend, [GPU, CPU]):
        where = "processor" if attempt == CPU else "graphics card"
        free = memory()
        try:
            fitted, steps = fit(size, attempt, free, speed)
        except ImageError as exc:
            failure = failure or exc
            say(f"🎨 Not trying the {where}: {_gigabytes(free)} GB of memory free.")
            continue
        start, area = None, None
        if init:
            steps = steps * 3 // 2   # finer amounts (see AMOUNTS)   # the photo's shape, at the size this PC can make, given at that size
            from PIL import Image, ImageOps

            try:
                with Image.open(init[0]) as image:
                    image = flatten(ImageOps.exif_transpose(image))
                    fitted = shaped_like(image.size, fitted)
                    start = (out_path + ".start.png", init[1])
                    image.resize(fitted, Image.LANCZOS).save(start[0])
                if mask:
                    with Image.open(mask) as painted:
                        area = out_path + ".area.png"
                        painted.convert("L").resize(fitted, Image.BILINEAR).save(area)
            except OSError as exc:
                raise ImageError(f"The photo could not be read ({exc}).") from exc
        say(f"🎨 AI picture on the {where}: {fitted[0]}x{fitted[1]}, {steps} steps · memory "
            f"{_gigabytes(free)} of {_gigabytes(writer.total_memory())} GB free · {_file_sizes()}"
            + (f" · {count or 'all'} threads{' on the performance cores' if affinity else ''}"
               if attempt == CPU else ""))
        began, ran = time.monotonic(), True
        if os.path.isfile(out_path):
            os.remove(out_path)   # a picture left by an earlier try must not pass for this one
        if attempt == GPU and not init and _by_server(text, fitted, steps, seed, out_path,
                                                      should_stop, began, say, launch):
            code, lines = 0, []
        else:
            try:
                code = _run(command(program_path() or EXE, text, fitted, out_path, seed, attempt,
                                    steps, count, start, area), log_path, should_stop, launch,
                            began)
            finally:
                for leftover in (start and start[0], area):
                    if leftover:
                        try:
                            os.remove(leftover)
                        except OSError:
                            pass
            lines = _output(log_path)
        device = device_name(lines) if attempt == GPU else ""
        if device:
            say(f"🎨 Graphics card used: {device}")
        if code == 0 and os.path.isfile(out_path) and os.path.getsize(out_path):
            seconds = time.monotonic() - began
            # A changed photo (init) keeps its size: it is laid back over the photo.
            strength = SHARP_STRENGTH.get(FAST if attempt == CPU else speed, 0.0)
            if not init and strength and sharpen(out_path, look, strength):
                say(f"🎨 Sharpened in {time.monotonic() - began - seconds:.1f} s")
            return Made(seconds, attempt, fitted)
        detail = _scrub("\n".join(
            [f"AI picture failed on the {where} after {time.monotonic() - began:.0f} s: exit "
             f"code {code}, {_gigabytes(memory())} GB free at that moment"]
            + lines[-DETAIL_LINES:]))
        for line in detail.split("\n"):
            say("   " + line)
        failure = ImageError(f"The AI picture could not be made on the {where}.", detail)
    if ran:
        bad = verify(should_stop)
        if bad:
            raise ImageError(f"An AI pictures file was damaged and has been removed "
                             f"({', '.join(bad)}). Download it again in Settings > AI pictures.",
                             failure.detail)
    raise failure


def redraw_prompt(change: str, about: str = "", rewrite=None) -> str:
    """What to draw: the change on its own, or with ``rewrite(about, change)`` (the Smart
    writer) one description of the photo as changed, when the photo's ``about`` is known."""
    change = " ".join((change or "").split())
    if not change:
        raise ImageError("Say what to change first.")
    if rewrite is not None and about:
        try:
            return rewrite(about, change) or change
        except (writer.WriterError, OSError):
            pass   # the words as typed still work
    return change


# A painted area: the rest of the photo is kept, so more of the area can be drawn again.
# Erase's touch-up (vidgen.eraser): light, or Z-Image draws new things in the hole (tested).
TOUCH_UP = "Touch up"
AREA_AMOUNTS = {LITTLE: 0.65, SOME: 0.75, A_LOT: 0.85, TOUCH_UP: 0.3}
# Z-Image keeps an area's colours however it is asked (a white ball stayed white at 0.95,
# tested 2026-11-07), so the area is first tinted the colour asked for; then it draws well.
COLOURS = {"red": (215, 35, 35), "orange": (240, 130, 30), "yellow": (245, 215, 40),
           "green": (50, 165, 60), "blue": (40, 110, 235), "purple": (130, 60, 190),
           "violet": (140, 80, 210), "pink": (240, 120, 175), "brown": (130, 80, 45),
           "gold": (225, 180, 60), "golden": (225, 180, 60), "silver": (195, 200, 205),
           "white": (250, 250, 250), "grey": (140, 140, 140), "gray": (140, 140, 140),
           "black": (60, 60, 60), "cyan": (40, 200, 220), "turquoise": (50, 200, 190),
           "teal": (30, 140, 140), "navy": (30, 45, 120), "beige": (225, 205, 170)}


def colour_in(change: str) -> tuple[int, int, int] | None:
    """The first colour named in ``change`` ("make the ball blue" -> blue), or None."""
    for word in re.findall(r"[a-z]+", (change or "").lower()):
        if word in COLOURS:
            return COLOURS[word]
    return None


def painted_area(photo_size, mask_path: str):
    """(hard, soft) masks at ``photo_size`` from the painted ``mask_path``: hard is the
    painting grown a little (what the model may change), soft is that with a feathered edge
    (how much of the change is kept). Raises ImageError when nothing is painted."""
    from PIL import Image, ImageFilter

    try:
        with Image.open(mask_path) as painted:
            mask = painted.convert("L").resize(photo_size, Image.NEAREST)
    except OSError as exc:
        raise ImageError(f"The painted area could not be read ({exc}).") from exc
    if not mask.point(lambda v: 255 if v > 127 else 0).getbbox():
        raise ImageError("Paint the part to change first.")
    edge = max(2, min(photo_size) // 100)
    # A brush rarely reaches the very edge of a thing; a rim of the old colour shows there.
    hard = mask.filter(ImageFilter.GaussianBlur(edge)).point(lambda v: 255 if v > 16 else 0)
    return hard, hard.filter(ImageFilter.GaussianBlur(edge))


def redraw(photo: str, change: str, out_path: str, amount: str = SOME, about: str = "",
           rewrite=None, seed: int | None = None, mask: str | None = None, **kwargs) -> Made:
    """``photo`` changed the way ``change`` says ("make it a chocolate cake"), as a .png at
    ``out_path`` in the photo's shape. ``amount`` is one of AMOUNTS. ``mask``: a black and
    white picture, white where the photo may change; the rest stays pixel for pixel and the
    picture is the photo's own size. Everything else is make()'s: the graphics card then the
    processor, Stopped and ImageError."""
    prompt = redraw_prompt(change, about, rewrite)
    if not mask:
        return make(prompt, SIZES["16:9"], out_path, seed=seed,
                    init=(photo, AMOUNTS.get(amount, AMOUNTS[SOME])), **kwargs)
    from PIL import Image, ImageOps

    try:
        with Image.open(photo) as image:
            original = flatten(ImageOps.exif_transpose(image))
    except OSError as exc:
        raise ImageError(f"The photo could not be read ({exc}).") from exc
    hard, soft = painted_area(original.size, mask)
    hint, area = out_path + ".hint.png", out_path + ".mask.png"
    colour = None if amount == TOUCH_UP else colour_in(change)   # a touch-up, never a tint
    start = original
    if colour:
        tinted = ImageOps.colorize(original.convert("L"), (0, 0, 0), colour)
        start = Image.composite(tinted, original, soft)
    try:
        start.save(hint)
        hard.save(area)
        made = make(prompt, SIZES["16:9"], out_path, seed=seed, mask=area,
                    init=(hint, AREA_AMOUNTS.get(amount, AREA_AMOUNTS[SOME])), **kwargs)
        try:
            with Image.open(out_path) as drawn:
                drawn = drawn.convert("RGB").resize(original.size, Image.LANCZOS)
        except OSError as exc:
            raise ImageError(f"The changed picture could not be read ({exc}).") from exc
        Image.composite(drawn, original, soft).save(out_path)
    finally:
        for leftover in (hint, area):
            try:
                os.remove(leftover)
            except OSError:
                pass
    return Made(made.seconds, made.backend, original.size)


def auto_threads(cores) -> tuple[int, int]:
    """(threads, affinity) before "Test speed" has run: the program's own choice."""
    return 0, 0

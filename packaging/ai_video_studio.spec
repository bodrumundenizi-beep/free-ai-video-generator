# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for AI Video Studio.

Build:  cargo build --release  (in shell/, first: the app itself)
        pyinstaller --noconfirm --clean packaging/ai_video_studio.spec
Output: dist/AIVideoStudio/AIVideoStudio.exe        the app (Rust + Slint, shell/)
                           AIVideoStudioEngine.exe  its Python engine (+ _internal/)

The app keeps the name AIVideoStudio.exe: 5.7's own updater, its portable script and people's
shortcuts all start that file.

onedir, not onefile: the bundle is ~150 MB, most of it ffmpeg. onefile would
re-extract all of it into %TEMP% on every single launch - seconds of delay each
time, a fresh antivirus scan of ffmpeg each time, and a leaked temp folder if
the process is killed. Both delivery channels want a directory anyway: Inno
copies a tree, and the portable ZIP is that tree.
"""

import importlib.util
import os
import shutil

from PyInstaller.utils.hooks import copy_metadata
from PyInstaller.utils.win32 import icon, versioninfo

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
SHELL = os.path.join(ROOT, "shell")
ICON = os.path.join(ROOT, "assets", "icon.ico")
VERSION = os.path.join(ROOT, "packaging", "version_info.txt")

# The app: built by cargo, then given its icon and version details here (PyInstaller's own
# tools for it), so the Rust side needs no resource compiler.
APP_BUILT = os.path.join(SHELL, "target", "release", "ai-video-studio.exe")
if not os.path.isfile(APP_BUILT):
    raise SystemExit("Build the app first: cargo build --release, in shell/")

# Royalty-free tracks placed in assets/music ship inside the app and show up in
# Settings > Background music. Only audio files - not the folder's README.
MUSIC_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")
MUSIC_SRC = os.path.join(ROOT, "assets", "music")
MUSIC = [
    (os.path.join(MUSIC_SRC, name), os.path.join("assets", "music"))
    for name in (os.listdir(MUSIC_SRC) if os.path.isdir(MUSIC_SRC) else [])
    if name.lower().endswith(MUSIC_EXTS)
]

# Promo videos (5.3): the page every frame is drawn from, and its fonts (OFL), read at
# runtime from _internal/vidgen/promo by vidgen.promo.here().
PROMO_SRC = os.path.join(ROOT, "src", "vidgen", "promo")
PROMO = [(os.path.join(PROMO_SRC, "scene.html"), os.path.join("vidgen", "promo"))] + [
    (os.path.join(PROMO_SRC, "fonts", name), os.path.join("vidgen", "promo", "fonts"))
    for name in os.listdir(os.path.join(PROMO_SRC, "fonts")) if name.endswith((".woff2", ".md"))
]

# Tutorial videos (5.4): their page, read from _internal/vidgen/tutorial by vidgen.tutorial.here().
TUTORIAL = [(os.path.join(ROOT, "src", "vidgen", "tutorial", "scene.html"), os.path.join("vidgen", "tutorial"))]

# 3D what-if videos (5.7): the page, the 3D kit and three.js (MIT), read from
# _internal/vidgen/explainer by vidgen.explainer.HERE.
EXPLAINER_SRC = os.path.join(ROOT, "src", "vidgen", "explainer")
# textures.json: the Poly Haven texture list (CC0), so the picker can browse before anything downloads
EXPLAINER = [(os.path.join(EXPLAINER_SRC, f), os.path.join("vidgen", "explainer")) for f in ("page.html", "textures.json", "places.json")] + [
    (os.path.join(EXPLAINER_SRC, sub, name), os.path.join("vidgen", "explainer", sub))
    for sub in ("kit", "lib") for name in os.listdir(os.path.join(EXPLAINER_SRC, sub)) if name.endswith(".js")
] + [(os.path.join(EXPLAINER_SRC, "people", name), os.path.join("vidgen", "explainer", "people"))   # 5.8: Microsoft Rocketbox (MIT)
     for name in os.listdir(os.path.join(EXPLAINER_SRC, "people")) if name.endswith((".glb", ".md"))
] + [(os.path.join(EXPLAINER_SRC, "place_thumbs", name), os.path.join("vidgen", "explainer", "place_thumbs"))   # 5.8: the photo places' previews
     for name in os.listdir(os.path.join(EXPLAINER_SRC, "place_thumbs"))]

# Example pictures of the AI looks (made with our own picture model), for the look picker.
LOOKS_SRC = os.path.join(ROOT, "assets", "looks")
LOOKS = [(os.path.join(LOOKS_SRC, name), os.path.join("assets", "looks"))
         for name in sorted(os.listdir(LOOKS_SRC)) if name.endswith(".jpg")]
# The promo videos' sound effects (CC0, assets/sfx), looked up by asset_path().
SFX_SRC = os.path.join(ROOT, "assets", "sfx")
SFX = [(os.path.join(SFX_SRC, name), os.path.join("assets", "sfx"))
       for name in os.listdir(SFX_SRC) if name.lower().endswith((".ogg", ".wav", ".md"))]

# llama.cpp runs the Smart writer's model as a separate program. Its server and
# the libraries it loads are copied as plain data into _internal/llama, where
# vidgen.writer.runtime_path() looks: as data, not binaries, so PyInstaller
# neither analyses nor rearranges them and llama.cpp finds its DLLs beside it.
# The model itself (2.5 GB) is never bundled; the installer or the app fetches it.
_fetch = importlib.util.spec_from_file_location(
    "fetch_llama", os.path.join(ROOT, "packaging", "fetch_llama.py"))
fetch_llama = importlib.util.module_from_spec(_fetch)
_fetch.loader.exec_module(fetch_llama)
LLAMA = [(path, "llama") for path in fetch_llama.bundle_files()]

# espeak-ng tells the offline voice how words sound. Like llama.cpp it is a separate
# program copied as plain data, into _internal/espeak with its data folder beside it.
# (It is GPL software: run as a program, never imported. See THIRD-PARTY-LICENSES.md.)
_fetch = importlib.util.spec_from_file_location(
    "fetch_espeak", os.path.join(ROOT, "packaging", "fetch_espeak.py"))
fetch_espeak = importlib.util.module_from_spec(_fetch)
_fetch.loader.exec_module(fetch_espeak)
ESPEAK = fetch_espeak.bundle_files()

# Real-ESRGAN sharpens each AI picture after it is drawn (vidgen.imagegen.sharpen): a
# separate program with its 1.2 MB model, copied as plain data into _internal/realesrgan.
_fetch = importlib.util.spec_from_file_location(
    "fetch_esrgan", os.path.join(ROOT, "packaging", "fetch_esrgan.py"))
fetch_esrgan = importlib.util.module_from_spec(_fetch)
_fetch.loader.exec_module(fetch_esrgan)
ESRGAN = fetch_esrgan.bundle_files()

# TAEF1, the tiny decoder: the AI pictures program finishes each picture 3x faster with it
# (vidgen.imagegen.command). 9.8 MB, copied as plain data into _internal/taef1.
_fetch = importlib.util.spec_from_file_location(
    "fetch_taef1", os.path.join(ROOT, "packaging", "fetch_taef1.py"))
fetch_taef1 = importlib.util.module_from_spec(_fetch)
_fetch.loader.exec_module(fetch_taef1)
TAEF1 = fetch_taef1.bundle_files()

# The Image editor's background remover (BiRefNet lite, MIT) and eraser (LaMa, Apache 2.0) are
# downloaded the first time they're used (vidgen.cutout, vidgen.eraser), from the release the
# workflow uploads them to. Only their licences ship inside the app.
_fetch = importlib.util.spec_from_file_location(
    "fetch_birefnet", os.path.join(ROOT, "packaging", "fetch_birefnet.py"))
fetch_birefnet = importlib.util.module_from_spec(_fetch)
_fetch.loader.exec_module(fetch_birefnet)
BIREFNET = [f for f in fetch_birefnet.bundle_files() if not f[0].endswith(".onnx")]

_fetch = importlib.util.spec_from_file_location(
    "fetch_lama", os.path.join(ROOT, "packaging", "fetch_lama.py"))
fetch_lama = importlib.util.module_from_spec(_fetch)
_fetch.loader.exec_module(fetch_lama)
LAMA = [f for f in fetch_lama.bundle_files() if not f[0].endswith(".onnx")]

a = Analysis(
    [os.path.join(SHELL, "engine.py")],
    pathex=[SHELL, os.path.join(ROOT, "src")],
    binaries=[],
    # The window icon, and any bundled music, looked up at runtime by asset_path().
    # imageio reads its own version from package metadata when imported (the
    # only bundled library that does); without it the frozen app fails every
    # render with "No package metadata was found for imageio".
    datas=[(ICON, "assets")] + MUSIC + PROMO + TUTORIAL + EXPLAINER + LOOKS + SFX + LLAMA + ESPEAK + ESRGAN + TAEF1 + BIREFNET + LAMA + copy_metadata("imageio"),
    hiddenimports=[
        # Imported inside a try/except in apply_window_effects(); PyInstaller's
        # scan does find it, but being explicit costs nothing.
        "pywinstyles",
        # The promo videos' WebView2 helper (vidgen/promo/webhost.py): imported only when run.
        "webview", "webview.platforms.edgechromium", "webview.platforms.winforms", "clr",
        # edge_tts and moviepy are imported lazily inside functions.
        "edge_tts",
        # The engine's heavy half is imported lazily by vidgen.render.
        "vidgen", "vidgen.audio", "vidgen.footage", "vidgen.formats",
        "vidgen.motion", "vidgen.render", "vidgen.script", "vidgen.timeline",
        "vidgen.voice", "vidgen.voices", "vidgen.mastering",
        "vidgen.draft", "vidgen.writer", "vidgen.localvoice", "vidgen.cards",
        "vidgen.imagegen", "vidgen.board", "vidgen.cutout", "vidgen.eraser",
        # Runs the offline voice's model and the background remover; imported when needed.
        "onnxruntime",
        # The what-if fact checker (vidgen.factcheck, 5.7) reads its word list with it: 8 MB.
        "tokenizers",
        # Voice preview playback; imported only when Preview is clicked.
        "winsound",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # None of these are used; excluding them saves ~40 MB.
        "matplotlib", "scipy", "pandas", "IPython", "jupyter", "notebook",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
        "pytest", "sphinx",
        # onnxruntime only runs the voice model here. Its optional tools reach for
        # whatever machine-learning libraries the build PC happens to have
        # (torch alone is 370 MB); none of them are used.
        "onnxruntime.transformers", "onnxruntime.quantization", "onnxruntime.tools",
        "onnxruntime.training", "onnx", "torch", "transformers",
        "bitsandbytes", "numba", "llvmlite", "sympy", "huggingface_hub", "hf_xet",
        # moviepy.config calls find_dotenv() at import time, which walks the
        # filesystem upward for no benefit inside a bundle. It handles the
        # ImportError gracefully.
        "dotenv",
    ],
    noarchive=False,
    optimize=0,
)

# Deliberately NOT collected by hand:
#   - ffmpeg       : pyinstaller-hooks-contrib's hook-imageio_ffmpeg.py already
#                    does collect_data_files('imageio_ffmpeg', subdir="binaries")
#   - ctk themes   : hook-customtkinter.py already does collect_data_files()
# If you ever downgrade pyinstaller-hooks-contrib, re-add them here.

# The helper programs above are copied as data into their own folders, where they load their
# DLLs from. PyInstaller's dependency scan also put a second copy of each of those DLLs at the
# top of the bundle (llama.cpp's and espeak's, 24.5 MB in 5.2.0); nothing loads them there.
VENDOR = os.path.join(ROOT, "vendor") + os.sep
a.binaries = [entry for entry in a.binaries
              if not (os.sep not in entry[0] and "/" not in entry[0]
                      and os.path.abspath(entry[1]).startswith(VENDOR))]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AIVideoStudioEngine",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX is off on purpose. Packing ffmpeg.exe, python313.dll and the numpy
    # DLLs is the fastest route to a Defender/SmartScreen flag, and it costs
    # startup time on every launch. Not worth trading reputation for ~40 MB.
    upx=False,
    # The app talks to it through its standard input and output, and starts it with
    # CREATE_NO_WINDOW: a console program with no console window, as when run from source.
    console=True,
    hide_console="hide-early",
    disable_windowed_traceback=False,
    icon=ICON,
    version=VERSION,
    contents_directory="_internal",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="AIVideoStudio",
)

APP = os.path.join(coll.name, "AIVideoStudio.exe")
shutil.copyfile(APP_BUILT, APP)
icon.CopyIcons(APP, [ICON])
versioninfo.write_version_info_to_executable(APP, versioninfo.load_version_info_from_text_file(VERSION))

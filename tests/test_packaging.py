"""The pins the build relies on: they are written in more than one place, so check they agree."""
import importlib.util
import os
import re

import pytest

from vidgen import writer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def fetch_llama():
    spec = importlib.util.spec_from_file_location(
        "fetch_llama", os.path.join(ROOT, "packaging", "fetch_llama.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_installer_downloads_exactly_the_model_the_app_accepts():
    from vidgen import cutout, eraser, factcheck, localvoice

    defines = dict(re.findall(r'#define (\w+) "([^"]*)"', read("packaging", "model.iss")))
    expected = {}
    expected |= {"OldModelFile": writer.MODEL.file, "OldModelSize": str(writer.MODEL.size)}
    for prefix, model in (("Model", writer.NEW), ("Proj", writer.NEW_PROJ),
                          ("Voice", localvoice.MODEL),
                          ("Speakers", localvoice.SPEAKERS), ("Cutout", cutout.WEIGHTS),
                          ("Eraser", eraser.WEIGHTS), ("Checker", factcheck.WEIGHTS),
                          ("CheckerWords", factcheck.WORDS)):
        expected |= {prefix + "File": model.file, prefix + "Url": model.url,
                     prefix + "Size": str(model.size), prefix + "Sha256": model.sha256}
    assert defines == expected


def test_the_installer_puts_the_model_where_the_app_looks(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\me\AppData\Local")
    assert writer.models_dir() == r"C:\Users\me\AppData\Local\AIVideoStudio\models"
    assert r"{localappdata}\AIVideoStudio\models" in read("packaging", "installer.iss")


def test_the_pinned_llama_build_is_a_full_checksum_of_a_tagged_release():
    pins = fetch_llama()
    assert re.fullmatch(r"[0-9a-f]{64}", pins.SHA256)
    assert pins.TAG in pins.URL and pins.URL.startswith(
        "https://github.com/ggml-org/llama.cpp/releases/download/")


def test_the_bundle_takes_the_server_and_its_libraries_only():
    needed = fetch_llama().needed
    for name in ("llama-server.exe", "llama-server-impl.dll", "llama.dll", "ggml-cpu-haswell.dll",
                 "ggml-vulkan.dll", "libomp.dll", "LICENSE-LLVM-OpenMP"):
        assert needed(name), name
    for name in ("llama-cli.exe", "llama-cli-impl.dll", "llama-bench.exe", ".version"):
        assert not needed(name), name
    assert fetch_llama().SERVER == writer.SERVER_EXE


def test_the_readme_and_the_app_agree_on_the_version():
    version = re.search(r'APP_VERSION = "([^"]+)"', read("src", "gui", "base.py")).group(1)
    assert f"AIVideoStudio-{version}-setup.exe" in read("README.md")
    assert f"'ProductVersion', '{version}'" in read("packaging", "version_info.txt")


def fetch_espeak():
    spec = importlib.util.spec_from_file_location(
        "fetch_espeak", os.path.join(ROOT, "packaging", "fetch_espeak.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_pinned_espeak_build_is_a_full_checksum_of_a_tagged_release():
    pins = fetch_espeak()
    assert re.fullmatch(r"[0-9a-f]{64}", pins.SHA256)
    assert pins.URL.startswith(
        f"https://github.com/espeak-ng/espeak-ng/releases/download/{pins.TAG}/")


def test_only_the_languages_the_app_speaks_go_into_the_app():
    from vidgen import localvoice

    needed = fetch_espeak().needed
    for name in ("espeak-ng.exe", "libespeak-ng.dll", "espeak-ng-data/phondata",
                 "espeak-ng-data/en_dict", "espeak-ng-data\\lang\\gmw\\en-US",
                 "espeak-ng-data/voices/!v/f1", "espeak-ng-data/es_dict",
                 "espeak-ng-data/lang/roa/fr", "espeak-ng-data/lang/roa/pt-BR",
                 "espeak-ng-data/lang/inc/hi"):
        assert needed(name), name
    for name in ("espeak-ng-data/de_dict", "README.md", "espeak-ng-data/lang/gmw/de",
                 "espeak-ng-data/lang/zle/ru"):
        assert not needed(name), name
    assert fetch_espeak().EXE == localvoice.ESPEAK_EXE


def fetch_birefnet():
    spec = importlib.util.spec_from_file_location(
        "fetch_birefnet", os.path.join(ROOT, "packaging", "fetch_birefnet.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_background_remover_is_pinned_bundled_and_licensed():
    from vidgen import cutout

    pins = fetch_birefnet()
    assert re.fullmatch(r"[0-9a-f]{64}", pins.SHA256)
    assert re.fullmatch(r"[0-9a-f]{40}", pins.COMMIT) and pins.COMMIT in pins.URL
    assert pins.MODEL == cutout.MODEL and pins.URL.endswith("/onnx/model.onnx")
    assert re.fullmatch(r"[0-9a-f]{64}", pins.MODEL_SHA256)
    spec = read("packaging", "ai_video_studio.spec")
    assert "+ BIREFNET +" in spec and '"vidgen.cutout"' in spec
    assert "python packaging/fetch_birefnet.py" in read(".github", "workflows", "release.yml")
    licences = read("THIRD-PARTY-LICENSES.md")
    assert "BiRefNet" in licences and pins.LICENCE_NAME in licences
    assert "Copyright (c) 2024 ZhengPeng" in pins.LICENCE


def fetch_lama():
    spec = importlib.util.spec_from_file_location(
        "fetch_lama", os.path.join(ROOT, "packaging", "fetch_lama.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_eraser_is_pinned_bundled_and_licensed():
    from vidgen import eraser

    pins = fetch_lama()
    for pin in (pins.SHA256, pins.MODEL_SHA256, pins.LICENCE_SHA256):
        assert re.fullmatch(r"[0-9a-f]{64}", pin)
    assert re.fullmatch(r"[0-9a-f]{40}", pins.COMMIT) and pins.COMMIT in pins.URL
    assert pins.MODEL == eraser.MODEL
    spec = read("packaging", "ai_video_studio.spec")
    assert "+ LAMA +" in spec and '"vidgen.eraser"' in spec
    assert "python packaging/fetch_lama.py" in read(".github", "workflows", "release.yml")
    assert re.search(r"^onnx==", read("requirements-build.txt"), re.M)
    licences = read("THIRD-PARTY-LICENSES.md")
    assert "LaMa" in licences and pins.LICENCE_NAME in licences


def test_the_editor_models_are_downloaded_from_the_release_the_workflow_fills():
    from vidgen import cutout, eraser

    workflow = read(".github", "workflows", "release.yml")
    for module, pins in ((cutout, fetch_birefnet()), (eraser, fetch_lama())):
        weights = module.WEIGHTS
        assert weights.file == pins.MODEL and weights.sha256 == pins.MODEL_SHA256
        assert weights.url == cutout.RELEASE + weights.file
        assert weights.file in workflow                   # uploaded with the release
    version = re.search(r'APP_VERSION = "([^"]+)"', read("src", "gui", "base.py")).group(1)
    assert cutout.RELEASE.endswith("/v5.2.0/") and version >= "5.2.0"
    spec = read("packaging", "ai_video_studio.spec")
    assert 'not f[0].endswith(".onnx")' in spec           # the models stay out of the installer


def test_the_fact_checkers_tokenizers_are_pinned_and_checked_in_the_build():
    # 5.7.0 shipped without it: the spec named it, but nothing installed it
    assert re.search(r"^tokenizers==", read("requirements.txt"), re.M)
    assert "_internal/tokenizers" in read(".github/workflows/release.yml")


def test_the_app_keeps_the_name_that_older_versions_start():
    from vidgen import updates

    spec = read("packaging", "ai_video_studio.spec")
    assert f'APP = os.path.join(coll.name, "{updates.APP_EXE}")' in spec and 'name="AIVideoStudio",' in spec
    assert f'#define MyAppExeName   "{updates.APP_EXE}"' in read("packaging", "installer.iss")
    assert 'const ENGINE: &str = "AIVideoStudioEngine.exe";' in read("shell", "src", "pack.rs")
    assert 'name="AIVideoStudioEngine"' in spec


def test_the_taskbar_name_is_the_same_in_the_app_and_its_shortcuts():
    app, setup = read("shell", "src", "pack.rs"), read("packaging", "installer.iss")
    for name in ("AIVideoStudio.Desktop.3", "AIVideoStudio.Test.iGPU"):
        assert f'"{name}"' in app and f'#define Taskbar      "{name}"' in setup
    assert setup.count('AppUserModelID: "{#Taskbar}"') == 2


def test_the_app_needs_no_c_runtime_on_the_pc():
    assert "+crt-static" in read("shell", ".cargo", "config.toml")
    assert "cargo build --release --locked" in read(".github", "workflows", "release.yml")


def test_an_update_clears_the_old_engine_and_test_builds_leave_the_real_app_alone():
    setup = read("packaging", "installer.iss")
    assert 'Type: filesandordirs; Name: "{app}\\_internal"' in setup.split("[InstallDelete]")[1].split("[Files]")[0]
    ids = re.findall(r'#define MyAppId\s+"\{\{([0-9A-F-]{36})\}"', setup)
    assert len(ids) == len(set(ids)) == 3 and "B109BA40-FBF4-4475-852D-8CE0284DC108" in ids
    for part in ("Name: \"{localappdata}\\AIVideoStudio\\models\"", "Name: \"{localappdata}\\Temp\\AIVideoStudio\""):
        before = setup.split(part)[0]
        assert before.rstrip().splitlines()[-1].startswith(("#ifndef TestBuild", "Type:")), part


def test_the_test_build_files_stay_out_of_the_release():
    spec, workflow = read("packaging", "ai_video_studio.spec"), read(".github", "workflows", "release.yml")
    for name in ("igpu-only.txt", "test-build.txt"):
        assert name not in spec and f"(Test-Path dist/AIVideoStudio/{name}) {{ throw" in workflow
    assert "IgpuOnly" not in workflow and "TestBuild" not in workflow


# Every icon the app shows, looked up in both of Windows' icon fonts. The first test build for Windows 10 had none:
# it only asked for the font of Windows 11.
def _characters(font):
    import struct

    with open(font, "rb") as fh:
        d = fh.read()
    tables = {d[12 + 16 * i:16 + 16 * i]: struct.unpack(">I", d[20 + 16 * i:24 + 16 * i])[0]
              for i in range(struct.unpack(">H", d[4:6])[0])}
    top, found = tables[b"cmap"], set()
    for i in range(struct.unpack(">H", d[top + 2:top + 4])[0]):
        s = top + struct.unpack(">I", d[top + 8 + 8 * i:top + 12 + 8 * i])[0]
        if struct.unpack(">H", d[s:s + 2])[0] != 4:
            continue
        n = struct.unpack(">H", d[s + 6:s + 8])[0] // 2
        ends, starts = (struct.unpack(f">{n}H", d[o:o + 2 * n]) for o in (s + 14, s + 16 + 2 * n))
        for first, last in zip(starts, ends, strict=True):
            found.update(range(first, last + 1))
    return found


def test_the_app_asks_for_the_icon_font_this_windows_has():
    ui = "".join(read("shell", "ui", f) for f in os.listdir(os.path.join(ROOT, "shell", "ui")))
    for name in ("Segoe Fluent Icons", "Segoe UI Variable Display", "Cascadia Mono"):
        assert ui.count(f'"{name}"') == 1, name                          # only as the start value in Theme
        assert f'"{name}"' in read("shell", "src", "pack.rs")
    assert "Segoe MDL2 Assets" in read("shell", "src", "pack.rs")


@pytest.mark.parametrize("font", ["SegoeIcons.ttf", "segmdl2.ttf"])
def test_every_icon_is_in_the_icon_fonts_of_windows_10_and_11(font):
    path = os.path.join(os.environ.get("WINDIR", ""), "Fonts", font)
    if not os.path.isfile(path):
        pytest.skip("not on this Windows")
    has, folder = _characters(path), os.path.join(ROOT, "shell")
    files = [os.path.join(folder, d, f) for d in ("ui", "src", "") for f in os.listdir(os.path.join(folder, d))
             if f.endswith((".slint", ".rs", ".py"))]
    used = set()
    for file in files:
        text = read(file)
        used |= {int(x, 16) for x in re.findall(r"\\u\{?([0-9a-fA-F]{4})\}?", text)} | set(map(ord, text))
    used = {c for c in used if 0xE000 <= c <= 0xF8FF}
    assert len(used) > 50 and not {hex(c) for c in used - has}

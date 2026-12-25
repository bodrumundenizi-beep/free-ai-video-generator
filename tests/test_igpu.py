"""The built-in graphics test version (vidgen.igpu): the right chip, never the NVIDIA card, and never on in the app."""
import os
import types

import pytest

from vidgen import igpu, render, voicepack
from vidgen.promo import browser

NV = igpu.Chip("NVIDIA GeForce RTX 3050 Ti Laptop GPU", 0x10DE, 4 << 30, (0, 1))
INTEL = igpu.Chip("Intel(R) Iris(R) Xe Graphics", 0x8086, 128 << 20, (0, 2))
AMD = igpu.Chip("AMD Radeon(TM) Graphics", 0x1002, 512 << 20, (0, 3))
BIG_AMD = igpu.Chip("AMD Radeon RX 6600M", 0x1002, 8 << 30, (0, 4))
BASIC = igpu.Chip("Microsoft Basic Render Driver", 0x1414, 0, (0, 5))


@pytest.fixture
def on(monkeypatch, tmp_path):
    monkeypatch.setattr(igpu, "ON", True)
    monkeypatch.setattr(igpu, "LOG", str(tmp_path / "igpu-log.txt"))
    monkeypatch.setattr(igpu, "chips", lambda: [NV, INTEL, BASIC])
    return lambda: (tmp_path / "igpu-log.txt").read_text(encoding="utf-8")


def test_it_is_off_in_the_app():
    assert igpu.ON is False and "AVS_IGPU" not in os.environ


def test_the_built_in_chip_is_picked_and_nothing_else():
    assert igpu.pick([NV, INTEL, BASIC]) is INTEL
    assert igpu.pick([NV, AMD, BASIC]) is AMD
    assert igpu.pick([BIG_AMD, AMD]) is AMD          # two AMD chips: the one without memory of its own
    assert igpu.pick([NV, BASIC]) is None and igpu.pick([]) is None


def test_no_built_in_graphics_stops_the_job(on, monkeypatch):
    monkeypatch.setattr(igpu, "chips", lambda: [NV, BASIC])
    with pytest.raises(igpu.NoBuiltIn, match="shows none"):
        igpu.need()
    assert "no built-in graphics" in on()


def listing(text):
    return lambda *a, **k: types.SimpleNamespace(stdout=text.encode(), stderr=b"")


@pytest.mark.parametrize("text", [
    "Available devices:\n  Vulkan0: Intel(R) Iris(R) Xe Graphics (8020 MiB, 7600 MiB free)\n",      # llama.cpp
    "ggml_vulkan: 0 = Intel(R) Iris(R) Xe Graphics (Intel Corporation) | uma: 1 | fp16: 1\n"])       # sd.cpp
def test_a_program_that_sees_only_the_built_in_chip_may_start(on, text):
    igpu.check_program("x.exe", "Smart writer", listing(text))
    assert "Smart writer: Intel(R) Iris(R) Xe Graphics" in on()


@pytest.mark.parametrize("text", [
    "Available devices:\n  (none)\n", "",
    "Available devices:\n  Vulkan0: Intel(R) Iris(R) Xe Graphics (1 MiB, 1 MiB free)\n  Vulkan1: NVIDIA GeForce RTX 3050 Ti (1 MiB, 1 MiB free)\n",
    "ggml_vulkan: 0 = NVIDIA GeForce RTX 3050 Ti Laptop GPU (NVIDIA) | uma: 0 |\n"])
def test_a_program_that_sees_the_nvidia_card_or_nothing_does_not_start(on, text):
    with pytest.raises(igpu.NoBuiltIn):
        igpu.check_program("x.exe", "AI pictures", listing(text))
    assert "STOPPED" in on()


def test_the_browser_is_told_the_chip_and_checked(on):
    assert igpu.browser_args() == ["--use-adapter-luid=0,2"]
    igpu.check_browser("ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11)")
    for wrong in ("ANGLE (NVIDIA, NVIDIA GeForce RTX 3050 Ti Laptop GPU Direct3D11)", "", None):
        with pytest.raises(igpu.NoBuiltIn):
            igpu.check_browser(wrong)


def test_the_browser_starts_with_that_chip_only(on, monkeypatch):
    started = []

    def popen(args, **_kw):
        started.append(args)
        raise OSError("not in a test")
    monkeypatch.setattr(browser.subprocess, "Popen", popen)
    with pytest.raises(browser.BrowserError):
        browser.Browser(100, 100, "chrome.exe", gpu=True).__enter__()
    assert "--use-adapter-luid=0,2" in started[0] and "--force_high_performance_gpu" not in started[0]
    monkeypatch.setattr(igpu, "ON", False)
    with pytest.raises(browser.BrowserError):
        browser.Browser(100, 100, "chrome.exe", gpu=True).__enter__()
    assert "--force_high_performance_gpu" in started[1] and not any("luid" in a for a in started[1])


def test_the_video_is_never_saved_by_the_nvidia_chip(on, monkeypatch):
    asked = []
    monkeypatch.setattr(render, "hardware_works", lambda codec: asked.append(codec) or codec != render.QSV)
    assert render.encoder({}) == render.AMF and render.NVENC not in asked
    monkeypatch.setattr(render, "hardware_works", lambda codec: False)
    assert render.encoder({}) == render.X264 and "the processor (x264), not the built-in graphics" in on()


def test_my_voice_is_off(on):
    assert voicepack.graphics(run=lambda *a, **k: pytest.fail("nvidia-smi asked")) is None


def test_the_programs_get_the_drivers_without_nvidia(on, monkeypatch):
    monkeypatch.setattr(os, "environ", dict(os.environ))
    igpu.prepare()
    assert os.environ["VK_LOADER_DRIVERS_DISABLE"] == "*nv*" and os.environ["CUDA_VISIBLE_DEVICES"] == "-1"
    import fnmatch
    assert fnmatch.fnmatch("nv-vk64.json", "*nv*")
    assert not any(fnmatch.fnmatch(own, "*nv*") for own in ("igvk64.json", "amd-vulkan64.json"))


@pytest.mark.skipif(os.name != "nt", reason="Windows")
def test_windows_lists_its_chips():
    assert isinstance(igpu.chips(), list) and all(c.name and c.vendor for c in igpu.chips())

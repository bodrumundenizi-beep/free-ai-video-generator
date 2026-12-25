"""The test version that only uses the graphics built into the processor (5.8, never published).

``ON`` is set by the app when the file ``igpu-only.txt`` lies beside it (only that test build has it). Then every
part that can use graphics is kept off the NVIDIA card: the AI programs can't see it (their Vulkan driver list leaves
it out), the browser is told which chip to draw with, videos are only encoded by an Intel or AMD chip, and My voice
(CUDA) is off. It never falls back to the NVIDIA card: with no built-in graphics the job stops and says so. Which
chip did what is written to igpu-log.txt in the test version's own settings folder. No Windows or driver setting is
changed. In the normal app ON is False and nothing here runs.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass

ON = bool(os.environ.get("AVS_IGPU"))
LOG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "AIVideoStudio", "igpu-log.txt")
NVIDIA, INTEL, AMD, SOFTWARE = 0x10DE, 0x8086, (0x1002, 0x1022), 0x1414
_lock = threading.Lock()


class NoBuiltIn(RuntimeError):
    """The job can't be kept on the built-in graphics. The message is for the user."""


@dataclass(frozen=True)
class Chip:
    name: str
    vendor: int
    memory: int          # its own memory in bytes: small for a chip that shares the PC's
    luid: tuple          # (high, low): Windows' number for it, until the next restart


def note(what: str, how: str) -> None:
    """A line in the log: which chip did what."""
    try:
        with _lock:
            os.makedirs(os.path.dirname(LOG), exist_ok=True)
            with open(LOG, "a", encoding="utf-8") as fh:
                fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {what}: {how}\n")
    except OSError:
        pass


def chips() -> list[Chip]:
    """The graphics chips Windows lists (DXGI)."""
    from ctypes import wintypes as w

    class Luid(ctypes.Structure):
        _fields_ = [("low", w.DWORD), ("high", ctypes.c_long)]

    class Desc(ctypes.Structure):
        _fields_ = [("name", ctypes.c_wchar * 128), ("vendor", ctypes.c_uint), ("device", ctypes.c_uint),
                    ("sub", ctypes.c_uint), ("revision", ctypes.c_uint), ("memory", ctypes.c_size_t),
                    ("system", ctypes.c_size_t), ("shared", ctypes.c_size_t), ("luid", Luid), ("flags", ctypes.c_uint)]

    def method(obj, index, *types):
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[index])

    # IID_IDXGIFactory1
    iid = (ctypes.c_ubyte * 16).from_buffer_copy(bytes.fromhex("78ae0a776ff2ba4da829253c83d1b387"))
    factory, found = ctypes.c_void_p(), []
    if ctypes.WinDLL("dxgi").CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)):
        return found
    while True:
        adapter, desc = ctypes.c_void_p(), Desc()
        if method(factory, 12, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(factory, len(found), ctypes.byref(adapter)):
            break                                                    # EnumAdapters1: no more
        method(adapter, 10, ctypes.POINTER(Desc))(adapter, ctypes.byref(desc))   # GetDesc1
        method(adapter, 2)(adapter)                                  # Release
        found.append(Chip(desc.name, desc.vendor, desc.memory, (desc.luid.high, desc.luid.low)))
    method(factory, 2)(factory)
    return found


def pick(found) -> Chip | None:
    """The built-in one: Intel or AMD, the one with the least memory of its own."""
    own = [c for c in found if c.vendor == INTEL or c.vendor in AMD]
    return min(own, key=lambda c: c.memory) if own else None


def need() -> Chip:
    """The built-in chip, or NoBuiltIn."""
    chip = pick(chips())
    if chip is None:
        names = ", ".join(c.name for c in chips() if c.vendor != SOFTWARE) or "none"
        note("stopped", f"no built-in graphics on this PC (found: {names})")
        raise NoBuiltIn("This test version only uses the graphics built into the processor, and this PC shows none "
                        f"(found: {names}). Nothing was made, and the NVIDIA card was not used.")
    return chip


def prepare() -> None:
    """At the start, before any program runs: what the AI programs may see (they inherit it)."""
    os.environ["VK_LOADER_DRIVERS_DISABLE"] = "*nv*"   # Vulkan: the NVIDIA driver (nv-vk64.json) is left out
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    note("start", "chips: " + "; ".join(f"{c.name} ({c.memory >> 20} MB)" for c in chips()))
    chip = pick(chips())
    note("start", f"built-in graphics: {chip.name}" if chip else "no built-in graphics found: every job will stop")


def check_program(exe: str, what: str, run=subprocess.run) -> None:
    """Right before an AI program starts: it must see the built-in chip and no NVIDIA card."""
    need()
    try:
        listed = run([exe, "--list-devices"], capture_output=True, timeout=60, cwd=os.path.dirname(exe),
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        text = ((listed.stdout or b"") + b"\n" + (listed.stderr or b"")).decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as exc:
        text = f"could not be asked: {exc}"
    seen = re.findall(r"^\s*(?:Vulkan\d+:|ggml_vulkan: \d+ =) *(.+?)\s*(?:\(\d+ MiB.*|\|.*)?$", text, re.M)
    if not seen or any("nvidia" in s.lower() or "geforce" in s.lower() for s in seen):
        note(what, f"STOPPED, it would see: {', '.join(seen) or 'no graphics'}")
        raise NoBuiltIn(f"This test version stopped: the {what} could not be kept on the built-in graphics "
                        f"(it sees: {', '.join(seen) or 'none'}). The NVIDIA card was not used.")
    note(what, ", ".join(dict.fromkeys(seen)))


def browser_args() -> list[str]:
    """Which chip the browser must draw with."""
    high, low = need().luid
    return [f"--use-adapter-luid={high},{low}"]


def check_browser(renderer: str) -> None:
    """What the browser says it draws with, right after it started."""
    if re.search(r"nvidia|geforce", renderer or "", re.I) or not renderer:
        note("3D browser", f"STOPPED, it draws with: {renderer or 'nothing'}")
        raise NoBuiltIn("This test version stopped: the browser could not be kept on the built-in graphics "
                        f"(it draws with: {renderer or 'nothing'}).")
    note("3D browser", renderer)

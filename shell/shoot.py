"""Screenshots of the Rust shell on the ASUS screen (x=-1920), taken from the window itself
(PrintWindow), focus handed back. Also start time and memory. shoot.py <out_dir>"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "target", "release", "ai-video-studio.exe")
OUT = sys.argv[1] if len(sys.argv) > 1 else "shots"
ctypes.windll.shcore.SetProcessDpiAwareness(2)   # real pixels, not scaled ones
user32, gdi = ctypes.windll.user32, ctypes.windll.gdi32
# (name, tabs at start, steps the app runs itself: the same calls clicks make)
SHOTS = [("home", "home;create", ""), ("create", "create;home", ""), ("whatif", "home/create/whatif;create", ""),
         ("myvoice", "home/create/myvoice", ""), ("tabs4", "home/create/classic;create/whatif;home;create/explain", ""),
         # expect: tabs "Explain a topic" (chosen, back link "Create") and "My videos"
         ("steps1", "home", "navigate:create,navigate:whatif,back,navigate:explain,new-tab,navigate:projects,select-tab:0"),
         # expect: tabs "Create" and "Classic video", the Classic video page chosen
         ("steps2", "home;create;create/classic", "select-tab:2,close-tab:0")]
SHOTS += [
    # expect: first tab "working NN%", second tab "waiting, 2nd in line"
    ("jobs", "home;create;create/whatif", "job,select-tab:1,job,select-tab:2,job,select-tab:0"),
    ("tabs1", "home", ""),
    ("tabs8", "home;create;create/classic;create/whatif;create/explain;create/tip;create/promo;create/story", ""),
]
SHOTS += [
    ("classic", "home/create/classic", ""),
    # expect: tab 2's Classic is empty with template None
    ("classic_tab2", "create/classic;create/classic", "set-text:Cats sleep up to sixteen hours a day. Here is why.,template:2,select-tab:1"),
    # expect: back on tab 1, the text and the Story template are still there
    ("classic_tab1", "create/classic;create/classic", "set-text:Cats sleep up to sixteen hours a day. Here is why.,template:2,select-tab:1,select-tab:0"),
    # expect: the red card "Paste or type some text first."
    ("classic_empty", "create/classic", "make"),
]
WAIT = ",wait" * 40   # 6 s more: the engine starts, opens the video and sends the pictures
SHOTS += [
    # (run with APPDATA set to a scratch copy: these open copies of real projects)
    # expect: the girl story, 11 scenes with their pictures, scene 1 chosen and big on the right
    ("board_girl", "home", "wait,wait,wait,wait,open:20261117-233811-4a26" + WAIT),
    # expect: scene 4 chosen (mint bar, frame on the strip, big picture)
    ("board_scene4", "home", "wait,wait,wait,wait,open:20261117-233811-4a26" + WAIT + ",scene:3"),
    # expect: the honey video (stock clips, found over the network with the saved keys)
    ("board_honey", "home", "wait,wait,wait,wait,open:20261217-204742-cc37" + WAIT + WAIT),
    # expect: the sidebar's Storyboard in a fresh tab: "No video open"
    ("board_empty", "home", "navigate:board"),
    # expect: 140 scenes: "How it started" open (47 scenes), the other two chapters folded
    ("board_long", "home", "wait,wait,wait,wait,open:20261220-120000-long" + WAIT),
    # expect: "The long middle" open too, after its head was clicked
    ("board_long_open", "home", "wait,wait,wait,wait,open:20261220-120000-long" + WAIT + ",toggle:47,toggle:0"),
    # expect: Video settings tab: "comes in step B3.3c"
    ("board_tab", "home", "wait,wait,wait,wait,open:20261117-233811-4a26" + WAIT + ",board-tab:1"),
]
ONLY = os.environ.get("ONLY", "").split(",") if os.environ.get("ONLY") else None
MODES = sys.argv[2:] or ["dark", "light"]


def find(pid):
    found = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        p = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        title = ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, title, 64)
        if p.value == pid and user32.IsWindowVisible(hwnd) and title.value == "AI Video Studio":
            found.append(hwnd)
        return True
    user32.EnumWindows(proc(each), 0)
    return found[0] if found else None


def grab(hwnd):
    rect, origin, client = wintypes.RECT(), wintypes.POINT(0, 0), wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    user32.GetClientRect(hwnd, ctypes.byref(client))
    W, H = rect.right - rect.left, rect.bottom - rect.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi.CreateCompatibleDC(hdc)
    bmp = gdi.CreateCompatibleBitmap(hdc, W, H)
    gdi.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, 2)
    header = (ctypes.c_uint32 * 10)(40, W, (-H) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(W * H * 4)
    gdi.GetDIBits(mem, bmp, 0, H, buf, header, 0)
    gdi.DeleteObject(bmp)
    gdi.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    im = Image.frombuffer("RGB", (W, H), buf, "raw", "BGRX", 0, 1)
    left, top = origin.x - rect.left, origin.y - rect.top
    return im.crop((left, top, left + client.right, top + client.bottom))


def memory_mb(pid):
    out = subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/fo", "csv", "/nh"], capture_output=True,
                         text=True).stdout
    return int(out.strip().split('","')[-1].strip('" K').replace(",", "").replace(".", "")) // 1024


if __name__ == "__main__":
  os.makedirs(OUT, exist_ok=True)
  for mode in MODES:
    for name, tabs, steps in SHOTS:
        if ONLY and name not in ONLY:
            continue
        before = user32.GetForegroundWindow()
        timing = os.path.join(OUT, "timing.txt")
        env = dict(os.environ, AVS_TABS=tabs, AVS_STEPS=steps, AVS_POS="-1920,443,1904,990",
                   AVS_GIVE_FOCUS_BACK="1", AVS_TIMING=timing)
        if mode != "system":   # "system": the app reads Windows' own light/dark setting
            env["AVS_THEME"] = mode
        t0 = time.perf_counter()
        p = subprocess.Popen([EXE], env=env)
        try:
            hwnd = None
            for _ in range(200):
                hwnd = find(p.pid)
                if hwnd:
                    break
                time.sleep(0.01)
            shown_ms = round((time.perf_counter() - t0) * 1000)
            time.sleep(1.2 + 0.15 * len(steps.split(",")) if steps else 1.2)
            kept = user32.GetForegroundWindow() == before
            img = grab(hwnd)
            img.save(os.path.join(OUT, f"{mode}_{name}.png"))
            ms = open(timing).read().split()[-1] if os.path.exists(timing) else "?"
            import psutil
            kids = psutil.Process(p.pid).children()
            engine_mb = sum(k.memory_info().rss for k in kids) // 2**20
            print(mode, name, f"engine {len(kids)} process(es) {engine_mb} MB,", f"window {shown_ms} ms from start, first frame {ms} ms after main(),",
                  memory_mb(p.pid), "MB,", "focus kept" if kept else "FOCUS TAKEN", flush=True)
        finally:
            p.kill()
            p.wait(5)

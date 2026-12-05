"""Space Man bot - window app.

    python app.py

Left: the phone's screen, live. Right: Connect, Begin, Autoplay toggle.
"""
from __future__ import annotations

import os
import queue
import threading
import time
from tkinter import filedialog

import customtkinter as ctk
import cv2
from PIL import Image

import vision
from bot import Settings, SpaceManBot
from phone import Phone

# PC key -> HID keyboard usage (for typing on the phone)
KEYS = {chr(ord("a") + i): 4 + i for i in range(26)}
KEYS.update({str(d): 30 + (d - 1) % 10 for d in range(1, 10)}); KEYS["0"] = 39
KEYS.update({"Return": 40, "Escape": 41, "BackSpace": 42, "Tab": 43, "space": 44, "minus": 45, "equal": 46,
             "bracketleft": 47, "bracketright": 48, "backslash": 49, "semicolon": 51, "apostrophe": 52,
             "grave": 53, "comma": 54, "period": 55, "slash": 56, "Right": 79, "Left": 80, "Down": 81, "Up": 82})
SHIFT = 225

START_BTN = (0.5, 0.875)   # "Tap to start" on the game's start screen (normalised)


class VideoSource:
    """Plays a recording as if it were the phone (for trying the bot without one)."""

    def __init__(self, path: str):
        self.cap = cv2.VideoCapture(path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 60
        self.frame_id = 0
        self.latest = None
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        t0 = time.monotonic()
        while not self._stop.is_set():
            ok, f = self.cap.read()
            if not ok:
                break
            self.latest = f
            self.frame_id += 1
            delay = t0 + self.frame_id / self.fps - time.monotonic()
            if delay > 0:
                time.sleep(delay)

    def frame(self):
        return self.frame_id, self.latest

    def tap_button(self, which):
        pass

    def tap_norm(self, x, y):
        pass

    def stop(self):
        self._stop.set()


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        import version
        self.title(f"Space Man Bot v{version.VERSION}")
        self.geometry("1000x860")
        self.minsize(900, 700)

        self.logq: queue.Queue[str] = queue.Queue()
        self.settings = Settings()
        self.source = None
        self.bot = SpaceManBot(tap=self._tap, settings=self.settings, log=self.log)
        self._loop_stop = threading.Event()
        self._last_view = None
        self._view_h = 780
        self._overlay = ctk.BooleanVar(value=False)
        self._autoplay = ctk.BooleanVar(value=False)

        # ---- left: live phone screen
        left = ctk.CTkFrame(self)
        left.pack(side="left", fill="both", padx=10, pady=10)
        self.view = ctk.CTkLabel(left, text="Phone screen shows here\nafter Connect",
                                 width=int(self._view_h * vision.REF_W / vision.REF_H), height=self._view_h)
        self.view.pack(padx=8, pady=(8, 4))
        # control the phone through the view: click = tap, drag = swipe, wheel = scroll, type to type
        self.view.bind("<ButtonPress-1>", self._m_down)
        self.view.bind("<B1-Motion>", self._m_move)
        self.view.bind("<ButtonRelease-1>", self._m_up)
        self.view.bind("<MouseWheel>", self._m_wheel)
        self.bind("<KeyPress>", self._key)
        self.view.configure(cursor="hand2")
        self._touchq: queue.Queue = queue.Queue()
        self._last_move = 0.0
        threading.Thread(target=self._touch_worker, daemon=True).start()
        btns = ctk.CTkFrame(left, fg_color="transparent")
        btns.pack(fill="x", padx=8, pady=(0, 4))
        for label, name in (("Home", "home"), ("Lock", "lock"), ("Vol −", "volume-down"), ("Vol +", "volume-up")):
            ctk.CTkButton(btns, text=label, width=70, height=28, fg_color="gray30",
                          command=lambda n=name: self._touchq.put(("button", n))).pack(side="left", padx=(0, 6))
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(0, 8))
        self.stats = ctk.CTkLabel(row, text="", font=("Consolas", 12))
        self.stats.pack(side="left")
        ctk.CTkCheckBox(row, text="Show what the bot sees", variable=self._overlay).pack(side="right")

        # ---- right: controls
        right = ctk.CTkFrame(self)
        right.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)

        top = ctk.CTkFrame(right, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(12, 6))
        self.status = ctk.CTkLabel(top, text="Not connected", font=("Segoe UI", 15, "bold"), text_color="#e0a030")
        self.status.pack(side="left")
        ctk.CTkLabel(top, text=f"v{version.VERSION}", text_color="gray60").pack(side="right")
        self.update_btn = ctk.CTkButton(right, text="", height=30, fg_color="#c47a12", hover_color="#a06410",
                                        command=self._do_update)
        self._update_anchor = top
        self.after(1500, lambda: threading.Thread(target=self._check_update, daemon=True).start())

        self.connect_btn = ctk.CTkButton(right, text="Connect iPhone", height=36, command=self.connect)
        self.connect_btn.pack(fill="x", padx=12, pady=4)
        ctk.CTkButton(right, text="⬇  Set up this PC (download everything)", height=30, fg_color="#1f6fbf",
                      command=self._setup).pack(fill="x", padx=12, pady=(0, 4))

        self.begin_btn = ctk.CTkButton(right, text="▶  Begin", height=48, font=("Segoe UI", 16, "bold"),
                                       fg_color="#1f8f4e", hover_color="#187040", command=self.begin)
        self.begin_btn.pack(fill="x", padx=12, pady=(14, 4))
        ctk.CTkLabel(right, text="Taps \"Tap to start\" and turns Autoplay on.\nHave the game's start screen open.",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12)

        self.auto_switch = ctk.CTkSwitch(right, text="Autoplay", font=("Segoe UI", 16, "bold"),
                                         variable=self._autoplay, command=self._autoplay_changed,
                                         switch_width=56, switch_height=28)
        self.auto_switch.pack(anchor="w", padx=12, pady=(18, 4))
        ctk.CTkLabel(right, text="On: the bot plays whatever game is on screen.\nOff: you play.",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12)

        ctk.CTkLabel(right, text="Tuning", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=(18, 2))
        self._slider(right, "Gap between taps (ms)", 20, 200, self.settings.tap_gap * 1000,
                     lambda v: setattr(self.settings, "tap_gap", v / 1000))
        self._slider(right, "Safe room (px) - lower = take nearer columns", 360, 460, self.settings.safe_room,
                     lambda v: setattr(self.settings, "safe_room", int(v)))

        row = ctk.CTkFrame(right, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(12, 0))
        ctk.CTkButton(row, text="◀ test", width=80, fg_color="gray30", command=lambda: self._tap("left")).pack(side="left")
        ctk.CTkButton(row, text="test ▶", width=80, fg_color="gray30", command=lambda: self._tap("right")).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Use recording…", fg_color="gray30", command=self.use_recording).pack(side="right")

        ctk.CTkLabel(right, text="Log", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=(14, 2))
        self.logbox = ctk.CTkTextbox(right, font=("Consolas", 11))
        self.logbox.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        threading.Thread(target=self._frame_loop, daemon=True).start()
        self.after(33, self._ui_tick)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._logfile = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_log.txt"),
                             "w", encoding="utf-8", buffering=1)
        self.log("connecting to the iPhone…")
        self.after(300, self.connect)

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Controlling the phone with the mouse / keyboard
    def _norm(self, e) -> tuple:
        h = self._view_h
        w = int(h * vision.REF_W / vision.REF_H)
        ox = (e.widget.winfo_width() - w) / 2
        oy = (e.widget.winfo_height() - h) / 2
        nx = min(1.0, max(0.0, (e.x - ox) / w))
        ny = min(1.0, max(0.0, (e.y - oy) / h))
        return round(nx * 65535), round(ny * 65535)

    def _key(self, e) -> None:
        k = e.keysym if e.keysym in KEYS else e.char.lower() if e.char else ""
        if k in KEYS:
            mods = [SHIFT] if (e.char and e.char.isupper()) or e.char in '!@#$%^&*()_+{}|:"<>?~' else []
            self._touchq.put(("key", mods + [KEYS[k]]))

    def _m_down(self, e) -> None:
        x, y = self._norm(e)
        self._touchq.put(("touch", {"type": "contact", "x": x, "y": y}))

    def _m_move(self, e) -> None:
        now = time.monotonic()
        if now - self._last_move < 0.016:
            return
        self._last_move = now
        x, y = self._norm(e)
        self._touchq.put(("touch", {"type": "contact", "x": x, "y": y}))

    def _m_up(self, e) -> None:
        x, y = self._norm(e)
        self._touchq.put(("touch", {"type": "release", "x": x, "y": y}))

    def _m_wheel(self, e) -> None:
        x, y = self._norm(e)
        dy = int(65535 * 0.18) * (1 if e.delta > 0 else -1)
        self._touchq.put(("swipe", (x, y, x, max(0, min(65535, y + dy)))))

    def _touch_worker(self) -> None:
        import http.client
        import json as _json

        def post(path, body):
            try:
                c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=3)
                c.request("POST", path, _json.dumps(body), {"Content-Type": "application/json"})
                c.getresponse().read()
                c.close()
            except OSError as ex:
                self.log(f"phone control: {ex}")

        warmed = False
        while True:
            kind, arg = self._touchq.get()
            if not warmed:                              # the phone drops the very first touches
                for _ in range(3):
                    post("/touch", {"type": "release", "x": 0, "y": 0})
                warmed = True
            if kind == "touch":
                if arg["type"] == "contact":            # skip stale drag points
                    while not self._touchq.empty():
                        k2, a2 = self._touchq.queue[0]
                        if k2 == "touch" and a2["type"] == "contact":
                            arg = self._touchq.get()[1]
                        else:
                            break
                post("/touch", arg)
            elif kind == "swipe":
                x0, y0, x1, y1 = arg
                post("/touch", {"type": "contact", "x": x0, "y": y0})
                for i in range(1, 9):
                    post("/touch", {"type": "contact", "x": x0, "y": round(y0 + (y1 - y0) * i / 8)})
                    time.sleep(0.012)
                post("/touch", {"type": "release", "x": x1, "y": y1})
            elif kind == "button":
                post("/button", {"name": arg})
            elif kind == "key":
                post("/key", {"usages": arg})
                time.sleep(0.03)
                post("/key", {"usages": []})

    def _slider(self, parent, label, lo, hi, val, setter):
        lab = ctk.CTkLabel(parent, text=f"{label}: {int(val)}")
        lab.pack(anchor="w", padx=12)

        def changed(v):
            lab.configure(text=f"{label}: {int(v)}")
            setter(v)
        s = ctk.CTkSlider(parent, from_=lo, to=hi, command=changed)
        s.set(val)
        s.pack(fill="x", padx=12)

    def log(self, msg: str):
        self.logq.put(time.strftime("%H:%M:%S ") + msg)

    def _check_update(self) -> None:
        import version
        v = version.newer_available()
        if v:
            def show():
                self.update_btn.configure(text=f"⬆  Update to v{v} (you have v{version.VERSION}) - click, it installs itself")
                self.update_btn.pack(fill="x", padx=12, pady=(0, 6), after=self._update_anchor)
            self.after(0, show)
            self.log(f"update available: v{v} - press the orange button (you have v{version.VERSION})")

    def _do_update(self) -> None:
        import updater
        import version
        if not updater.can_update():
            __import__("webbrowser").open(version.RELEASES)
            return
        self.update_btn.configure(state="disabled")
        self.bot.running = False
        self._autoplay.set(False)

        def say(msg: str) -> None:
            self.after(0, lambda: self.update_btn.configure(text=msg))

        def work() -> None:
            try:
                updater.update(say)
            except Exception as e:               # noqa: BLE001
                self.log(f"update failed: {e}")
                say("Update failed - click to try again")
                self.after(0, lambda: self.update_btn.configure(state="normal"))
        threading.Thread(target=work, daemon=True).start()

    def _setup(self) -> None:
        import setup_pc
        setup_pc.open_window(self)

    def _tap(self, which: str):
        if self.source is not None:
            threading.Thread(target=self.source.tap_button, args=(which,), daemon=True).start()

    # ------------------------------------------------------------------
    def connect(self):
        if isinstance(self.source, Phone) and self.source.live():
            self.log("already connected")
            return
        if isinstance(self.source, Phone) and self.source.connecting:
            self.log("still connecting - wait for it")
            return
        self._close_source()
        phone = Phone(log=self.log)
        self.source = phone
        self.status.configure(text="Connecting…", text_color="#e0a030")
        self.connect_btn.configure(state="disabled")

        def go():
            try:
                phone.connect()
                self.after(0, lambda: self.status.configure(text="Connected", text_color="#3cc46a"))
            except Exception as e:
                self.log(f"connect failed: {e}")
                self.after(0, lambda: self.status.configure(text="Connect failed - see log", text_color="#e05050"))
            finally:
                self.after(0, lambda: self.connect_btn.configure(state="normal"))
        threading.Thread(target=go, daemon=True).start()

    def begin(self):
        if self.source is None:
            self.log("connect first")
            return
        self.bot = SpaceManBot(tap=self._tap_sync, settings=self.settings, log=self.log)  # fresh round count
        self.log("Begin: tapping \"Tap to start\"")
        threading.Thread(target=self.source.tap_norm, args=START_BTN, daemon=True).start()
        self._autoplay.set(True)
        self._autoplay_changed()

    def _tap_sync(self, which: str):
        if self.source is not None:
            self.source.tap_button(which)

    def _autoplay_changed(self):
        on = self._autoplay.get()
        self.bot.tap = self._tap_sync
        self.bot.running = on
        self.log("Autoplay ON" if on else "Autoplay OFF")

    def use_recording(self):
        path = filedialog.askopenfilename(title="Pick a Space Man recording",
                                          filetypes=[("Video", "*.mp4 *.mov *.mkv"), ("All", "*.*")])
        if not path:
            return
        self._close_source()
        self.source = VideoSource(path)
        self.status.configure(text="Playing a recording (taps go nowhere)", text_color="#8888ff")
        self.log(f"playing recording {path}")

    def _close_source(self):
        if self.source is not None:
            self.source.stop()
        self.source = None

    # ------------------------------------------------------------------
    def _frame_loop(self):
        """Runs the bot on every new frame, as fast as frames arrive."""
        last_id = -1
        while not self._loop_stop.is_set():
            src = self.source
            if src is None:
                time.sleep(0.05)
                continue
            fid, img = src.frame()
            if img is None or fid == last_id:
                time.sleep(0.003)
                continue
            last_id = fid
            b = self.bot.on_frame(img)
            self._last_view = (img, b)
            if b.game_over and self._autoplay.get():
                self.after(0, self._game_over)

    def _game_over(self):
        if self._autoplay.get():
            self._autoplay.set(False)
            self.bot.running = False
            self.log(f"game over after {self.bot.rounds} rounds - Autoplay off. "
                     f"Get back to the start screen and press Begin.")

    def _ui_tick(self):
        while not self.logq.empty():
            line = self.logq.get()
            self.logbox.insert("end", line + "\n")
            self.logbox.see("end")
            try:
                self._logfile.write(line + "\n")
            except Exception:
                pass
        if self._last_view is not None and not getattr(self, "_logged_view", False):
            self._logged_view = True
            self.log("phone screen is showing")
        lv = self._last_view
        if lv is not None:
            img, b = lv
            shown = vision.draw(img, b) if self._overlay.get() else vision.normalize(img)
            h = self._view_h
            w = int(h * vision.REF_W / vision.REF_H)
            rgb = cv2.cvtColor(cv2.resize(shown, (w, h)), cv2.COLOR_BGR2RGB)
            self.view.configure(image=ctk.CTkImage(Image.fromarray(rgb), size=(w, h)), text="")
            fps = getattr(self.source, "fps", 0) or 0
            lat = f"{self.bot.latency*1000:.0f} ms" if self.bot.latency else "-"
            self.stats.configure(text=f"round {self.bot.rounds}  |  tap delay {lat}  |  {fps:4.1f} fps")
        self.after(33, self._ui_tick)

    def on_close(self):
        self._loop_stop.set()
        self.bot.running = False
        self._close_source()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
